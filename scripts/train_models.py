#!/usr/bin/env python3
"""Train, calibrate, ablate and explain the Milestone 2 severe-outcome triage model.

    uv run python scripts/train_models.py

Writes:
  models/triage_bundle.joblib       production bundle (preprocessor, LightGBM, calibrator, tiers)
  models/model_metadata.json        compact metadata for the UI
  models/test_predictions.parquet   per-report test (2025) predictions
  reports/modeling_metrics.json     full metrics
  reports/modeling_summary.md       human-readable summary
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from biovigil.config import FAERS_REPORTS_PATH, PROJECT_ROOT, REPORTS_DIR
from biovigil.models.explain import explain_patient, global_importance
from biovigil.models.report import render_markdown
from biovigil.models.train import build_bundle, run_training

MODELS_DIR = PROJECT_ROOT / "models"

EXAMPLE_PATIENT = {
    "target_biologic": "RITUXIMAB",
    "target_route": "IV",
    "target_drug_role": "suspect",
    "indication_group": "Vasculitis / SLE / Autoimmune Cytopenias",
    "oncology_context": 0,
    "age_years": 71,
    "sex": "F",
    "weight_kg": None,
    "n_concomitant_drugs": 6,
    "n_target_biologics": 1,
    "cm_systemic_corticosteroid": 1,
    "cm_csdmard_immunosuppressant": 1,
    "cm_ppi": 1,
}


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def _interpretation(m: dict) -> list[str]:
    mt = m["models"]
    p = mt["lgbm_clinical_core"]["test_calibrated"]
    d = mt["lr_drug_only"]["test_calibrated"]
    lr = mt["lr_clinical_core"]["test_calibrated"]
    hgb = mt["hgb_clinical_core"]["test_calibrated"]
    tt = m["risk_tiers"]["test"]
    sub = m["sensitivity_subsets"]
    top = [r["label"] for r in m["shap_global"][:5]]
    return [
        f"Drug identity alone reaches test AUROC {d['auroc']:.3f}; intake clinical features lift the primary "
        f"LightGBM to {p['auroc']:.3f} (regularized LR {lr['auroc']:.3f}, HistGB {hgb['auroc']:.3f}). The two "
        "tree models are statistically indistinguishable; LightGBM is kept as primary for native TreeSHAP and "
        "val-based early stopping.",
        f"AUROC falls from val 2024 ({mt['lgbm_clinical_core']['val_raw']['auroc']:.3f}) to test 2025 "
        f"({p['auroc']:.3f}): expected temporal drift, which is why the model is evaluated only forward in time.",
        f"After val-fitted calibration the mean predicted risk on test is {p['mean_predicted']:.1%} vs observed "
        f"{p['prevalence']:.1%} (ECE {p['ece']:.3f}); uncalibrated train-prevalence probabilities would "
        "under-call risk in 2025.",
        f"Tiers on 2025: Moderate+High catches {tt['moderate_or_high']['sensitivity']:.1%} of severe reports "
        f"while flagging {tt['moderate_or_high']['flag_rate']:.1%}; the High tier has PPV "
        f"{tt['high']['ppv']:.1%}. Low-tier reports still carry a {tt['tiers']['Low']['observed_severe_rate']:.1%} "
        "severe rate, so Low means 'routine review', never 'safe to ignore'.",
        f"Top SHAP drivers: {', '.join(top)}. These are reporting associations in FAERS (confounded by "
        "indication and treatment history), not causal effects of the drug.",
        f"Autoimmune-only test AUROC {sub['autoimmune_only']['primary']['auroc']:.3f} vs all test "
        f"{sub['all_test']['primary']['auroc']:.3f}: the model is not leaning on the rituximab oncology context. "
        f"Excluding the CA multi-biologic long-history cluster AUROC is "
        f"{sub['excluding_long_history']['primary']['auroc']:.3f} (prevalence "
        f"{sub['excluding_long_history']['primary']['prevalence']:.1%}): part of the headline discrimination comes "
        "from that easy-to-rank cluster (many concomitant drugs, high severe rate), which also explains why "
        "the concomitant-drug count is the top SHAP feature. The no-long-history figure is the more honest "
        "estimate for a typical new intake.",
        "Caveats: FAERS has no denominator and heavy missingness (age 43%, weight 82%); sampling was capped "
        "per drug-quarter, so drug-level base rates reflect this sample. The model is a report-triage aid "
        "for pharmacovigilance work queues, not a validated bedside prognostic tool.",
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n-boot", type=int, default=1000, help="bootstrap resamples for test AUROC CIs")
    ap.add_argument("--reports-dir", default=str(REPORTS_DIR))
    ap.add_argument("--models-dir", default=str(MODELS_DIR))
    args = ap.parse_args(argv)

    if not FAERS_REPORTS_PATH.exists():
        print(f"Missing {FAERS_REPORTS_PATH}; run scripts/fetch_data.py first.", file=sys.stderr)
        return 1
    reports = pd.read_parquet(FAERS_REPORTS_PATH)
    assert reports["safetyreportid"].is_unique, "duplicate safetyreportid"

    result = run_training(reports, n_boot=args.n_boot, progress=lambda s: print(f"[train] {s}"))
    bundle = build_bundle(result)

    print("[train] SHAP global importance on test 2025")
    test = reports[reports["temporal_split"] == "test"]
    imp = global_importance(bundle, test)
    m = result.metrics
    m["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    m["shap_global"] = imp.to_dict(orient="records")
    ex = explain_patient(EXAMPLE_PATIENT, bundle)
    m["example_explanation"] = {"input": EXAMPLE_PATIENT, **{k: v for k, v in ex.items() if k != "all_contributions"}}
    m["interpretation"] = _interpretation(m)

    models_dir = Path(args.models_dir); models_dir.mkdir(parents=True, exist_ok=True)
    reports_dir = Path(args.reports_dir); reports_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump({k: v for k, v in bundle.items() if not k.startswith("_")}, models_dir / "triage_bundle.joblib")
    result.test_predictions.to_parquet(models_dir / "test_predictions.parquet", index=False)
    meta = {
        "generated_at": m["generated_at"],
        "model_name": bundle["model_name"],
        "feature_set": bundle["feature_set"],
        "feature_columns": bundle["feature_columns"],
        "encoded_columns": list(bundle["preprocessor"].feature_names_out_),
        "categories": bundle["preprocessor"].categories_,
        "imputation_medians": bundle["preprocessor"].medians_,
        "calibration": result.calibrator.method,
        "risk_tiers": result.tiers.to_dict(),
        "lightgbm": result.primary.info,
        "protocol": m["protocol"],
        "test_metrics_calibrated": m["models"][bundle["model_name"]]["test_calibrated"],
        "versions": {"lightgbm": __import__("lightgbm").__version__, "shap": __import__("shap").__version__,
                     "sklearn": __import__("sklearn").__version__},
    }
    (models_dir / "model_metadata.json").write_text(json.dumps(meta, indent=2, default=_json_default))
    (reports_dir / "modeling_metrics.json").write_text(json.dumps(m, indent=2, default=_json_default))
    (reports_dir / "modeling_summary.md").write_text(render_markdown(m))

    p = m["models"][bundle["model_name"]]["test_calibrated"]
    print(f"[train] primary {bundle['model_name']}: test AUROC={p['auroc']:.3f} AUPRC={p['auprc']:.3f} "
          f"Brier={p['brier']:.4f} ECE={p['ece']:.4f} calibration={result.calibrator.method}")
    print(f"[train] wrote {models_dir}/triage_bundle.joblib, {reports_dir}/modeling_summary.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
