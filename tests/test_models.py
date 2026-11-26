"""Tests for the Milestone 2 triage models (synthetic data, no network)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from biovigil.config import COHORT, BIOLOGICS, FAERS_REPORTS_PATH, LEAKY_FIELDS, OUTCOME_COLUMNS, PROJECT_ROOT
from biovigil.models import features as F
from biovigil.models.explain import explain_patient, global_importance
from biovigil.models.features import (
    FEATURE_SETS,
    FORBIDDEN_FEATURES,
    FeatureSet,
    LeakageError,
    TriagePreprocessor,
    add_derived_columns,
    age_group,
    assert_no_leakage,
)
from biovigil.models.train import (
    ProbabilityCalibrator,
    RiskTiers,
    bootstrap_auroc,
    build_bundle,
    choose_tier_thresholds,
    expected_calibration_error,
    fit_lightgbm,
    run_training,
    select_calibrator,
    split_frames,
    tier_report,
)

YEARS = {"train": (2021, 2022, 2023), "val": (2024,), "test": (2025,)}


def make_reports(n_per_year: int = 220, seed: int = 0) -> pd.DataFrame:
    """Synthetic report table with the M1 column contract and a learnable signal."""
    rng = np.random.default_rng(seed)
    rows = []
    rid = 0
    for split, years in YEARS.items():
        for year in years:
            for _ in range(n_per_year):
                rid += 1
                drug = COHORT[rng.integers(len(COHORT))]
                cm = {f"cm_{c}": int(rng.random() < 0.2) for c in
                      ("systemic_corticosteroid", "csdmard_immunosuppressant", "jak_inhibitor", "nsaid", "ppi",
                       "anticoagulant_antiplatelet", "anti_infective", "other_biologic_targeted", "antineoplastic")}
                burden = sum(cm[f"cm_{c}"] for c in ("systemic_corticosteroid", "csdmard_immunosuppressant",
                                                     "jak_inhibitor", "other_biologic_targeted", "antineoplastic"))
                age = float(rng.integers(18, 90)) if rng.random() > 0.4 else np.nan
                ncm = int(rng.poisson(4))
                logit = -1.5 + 0.6 * burden + 0.08 * ncm + (0.9 if drug == "RITUXIMAB" else 0) \
                    - (1.2 if drug == "DUPILUMAB" else 0) + (0.02 * (age - 50) if not np.isnan(age) else 0.2)
                y = int(rng.random() < 1 / (1 + math.exp(-logit)))
                rows.append({
                    "safetyreportid": str(100000 + rid), "safetyreportversion": 1,
                    "receivedate": f"{year}0101", "receive_year": year, "receive_quarter": 1,
                    "temporal_split": split, "age_years": age,
                    "sex": rng.choice(["F", "M", None]), "weight_kg": float(rng.normal(75, 15)) if rng.random() > 0.8 else np.nan,
                    "reporter_qualification": rng.choice(["Physician", "Consumer/non-HCP", "Pharmacist"]),
                    "reporter_country": rng.choice(["US", "CA", "GB"]),
                    "target_biologic": drug, "biologic_class": BIOLOGICS[drug].biologic_class,
                    "target_biologics_all": drug, "n_target_biologics": int(rng.choice([1, 1, 1, 2, 5])),
                    "target_drug_role": "suspect", "target_route": rng.choice(["SC", "IV", "Unknown"]),
                    "indication_raw": "x", "indication_group": rng.choice(["Rheumatoid Arthritis / JIA", "Other / Unknown"]),
                    "n_total_drugs": ncm + 1, "n_concomitant_drugs": ncm, "concomitant_drugs_list": [],
                    **cm, "immunosuppression_burden": burden, "oncology_context": int(rng.random() < 0.1),
                    "severe_outcome": y, "hosp": y, "life_threatening": 0, "death": 0, "disability": 0, "serious": 1,
                })
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def reports() -> pd.DataFrame:
    return make_reports()


@pytest.fixture(scope="module")
def frames(reports) -> dict[str, pd.DataFrame]:
    return split_frames(reports)


@pytest.fixture(scope="module")
def trained(reports):
    return run_training(reports, n_boot=50)


# --------------------------------------------------------------------------- feature sets / leakage


def test_clinical_core_excludes_shortcuts_and_leaky_fields():
    cols = set(FEATURE_SETS["clinical_core"].columns)
    for bad in ("cm_anti_infective", "reporter_qualification", "reporter_country", "receive_year", "receive_quarter"):
        assert bad not in cols
    assert not cols & set(LEAKY_FIELDS)
    assert not cols & set(OUTCOME_COLUMNS)
    for need in ("target_biologic", "age_missing", "weight_missing", "is_long_history_cluster",
                 "immunosuppression_burden", "oncology_context", "cm_systemic_corticosteroid"):
        assert need in cols


def test_ablation_sets_add_exactly_the_shortcut():
    core = set(FEATURE_SETS["clinical_core"].columns)
    assert set(FEATURE_SETS["clinical_plus_anti_infective"].columns) - core == {"cm_anti_infective"}
    assert set(FEATURE_SETS["clinical_plus_reporter_geo"].columns) - core == {"reporter_qualification", "reporter_country"}
    assert FEATURE_SETS["drug_only"].columns == ("target_biologic",)


@pytest.mark.parametrize("bad", ["severe_outcome", "death", "reaction_pt", "fulfillexpeditecriteria", "receive_year",
                                 "temporal_split", "safetyreportid"])
def test_forbidden_feature_raises(bad):
    with pytest.raises(LeakageError):
        assert_no_leakage(FeatureSet("custom", (), (), (bad,)))


def test_clinical_core_guard_rejects_anti_infective():
    with pytest.raises(LeakageError):
        assert_no_leakage(FeatureSet("clinical_core", (), (), ("cm_anti_infective",)))


def test_preprocessor_refuses_non_train_fit(frames, reports):
    with pytest.raises(LeakageError):
        TriagePreprocessor().fit(frames["val"])
    with pytest.raises(LeakageError):
        TriagePreprocessor().fit(reports)  # mixed splits
    with pytest.raises(LeakageError):
        TriagePreprocessor().fit(frames["train"].drop(columns="temporal_split"))


def test_preprocessor_train_only_state(frames):
    pre = TriagePreprocessor().fit(frames["train"])
    tr = add_derived_columns(frames["train"])
    assert pre.medians_["age_years"] == pytest.approx(float(np.nanmedian(tr["age_years"])))
    X = pre.transform(frames["test"])
    assert list(X.columns) == pre.feature_names_out_
    assert not set(X.columns) & FORBIDDEN_FEATURES
    assert X.notna().all().all()
    assert np.isfinite(X.to_numpy()).all()
    # every categorical block is a proper one-hot
    for col, cats in pre.categories_.items():
        block = X[[f"{col}__{F._slug(c)}" for c in cats]]
        assert (block.sum(axis=1) == 1).all()


def test_missingness_indicators_and_long_history():
    df = add_derived_columns(pd.DataFrame({"age_years": [50, None], "weight_kg": [None, 80], "n_target_biologics": [4, 1]}))
    assert df["age_missing"].tolist() == [0, 1]
    assert df["weight_missing"].tolist() == [1, 0]
    assert df["is_long_history_cluster"].tolist() == [1, 0]


def test_unseen_category_and_missing_sex(frames):
    pre = TriagePreprocessor().fit(frames["train"])
    X = pre.transform_records({"target_biologic": "NOT_A_DRUG", "sex": None})
    assert X["target_biologic__other"].iloc[0] == 1.0
    assert X["sex__missing"].iloc[0] == 1.0
    assert X["age_missing"].iloc[0] == 1.0
    assert X["age_years"].iloc[0] == pre.medians_["age_years"]


def test_transform_records_rejects_outcomes(frames):
    pre = TriagePreprocessor().fit(frames["train"])
    with pytest.raises(LeakageError):
        pre.transform_records({"target_biologic": "ADALIMUMAB", "death": 1})
    with pytest.raises(LeakageError):
        pre.transform_records({"target_biologic": "ADALIMUMAB", "reaction_pt": "Pneumonia"})


def test_age_group_bands():
    g = age_group(pd.Series([5, 18, 39.9, 40, 64, 65, None]))
    assert g.tolist() == ["<18", "18-39", "18-39", "40-64", "40-64", "65+", "Missing"]


# --------------------------------------------------------------------------- temporal split integrity


def test_split_frames_integrity(frames):
    assert set(frames) == {"train", "val", "test"}
    assert set(frames["train"]["receive_year"]) == {2021, 2022, 2023}
    assert set(frames["val"]["receive_year"]) == {2024}
    assert set(frames["test"]["receive_year"]) == {2025}


def test_split_frames_detects_overlap(reports):
    bad = reports.copy()
    bad.loc[bad.index[-1], "safetyreportid"] = bad["safetyreportid"].iloc[0]
    with pytest.raises(LeakageError):
        split_frames(bad)


def test_split_frames_detects_year_inversion(reports):
    bad = reports.copy()
    bad.loc[bad["temporal_split"] == "train", "receive_year"] = 2025
    with pytest.raises(LeakageError):
        split_frames(bad)


# --------------------------------------------------------------------------- calibration and metrics


def test_ece_perfect_and_bad():
    y = np.array([0, 1] * 50)
    assert expected_calibration_error(y, np.full(100, 0.5)) == pytest.approx(0.0)
    assert expected_calibration_error(y, np.full(100, 0.9)) == pytest.approx(0.4)


@pytest.mark.parametrize("method", ProbabilityCalibrator.METHODS)
def test_calibrator_bounds_and_monotone(method):
    rng = np.random.default_rng(1)
    p = rng.uniform(0.01, 0.6, 2000)
    y = (rng.random(2000) < np.clip(p * 1.3, 0, 1)).astype(int)
    cal = ProbabilityCalibrator(method).fit(p, y)
    grid = np.linspace(0, 1, 101)
    out = cal.transform(grid)
    assert ((out >= 0) & (out <= 1)).all()
    assert (np.diff(out) >= -1e-12).all()


def test_calibration_corrects_prevalence_shift():
    rng = np.random.default_rng(2)
    p = rng.uniform(0.05, 0.5, 4000)  # model trained at lower prevalence
    y = (rng.random(4000) < np.clip(p + 0.08, 0, 1)).astype(int)
    cal, info = select_calibrator(p, y)
    assert info["selected"] in ("sigmoid", "isotonic")
    assert abs(cal.transform(p).mean() - y.mean()) < 0.01
    assert set(info["val_cv"]) == {"none", "sigmoid", "isotonic"}


def test_risk_tiers_thresholds_meet_targets_on_fit_data():
    rng = np.random.default_rng(3)
    p = rng.uniform(0, 1, 3000)
    y = (rng.random(3000) < p).astype(int)
    tiers = choose_tier_thresholds(y, p, 0.8, 0.6)
    assert tiers.low_moderate <= tiers.moderate_high
    rep = tier_report(y, p, tiers)
    assert rep["moderate_or_high"]["sensitivity"] >= 0.8
    assert rep["high"]["ppv"] >= 0.6
    assert sum(t["n"] for t in rep["tiers"].values()) == 3000
    assert list(RiskTiers(0.2, 0.5).assign([0.1, 0.2, 0.49, 0.5])) == ["Low", "Moderate", "Moderate", "High"]


def test_bootstrap_delta_zero_for_identical_models():
    rng = np.random.default_rng(4)
    y = rng.integers(0, 2, 300)
    p = rng.random(300)
    r = bootstrap_auroc(y, p, p, n_boot=50)
    assert r["estimate"] == 0 and r["ci_low"] == 0 and r["ci_high"] == 0


# --------------------------------------------------------------------------- end-to-end + SHAP


def test_run_training_outputs(trained):
    m = trained.metrics
    assert set(m["models"]) == {"lr_drug_only", "lr_clinical_core", "hgb_clinical_core", "lgbm_clinical_core",
                                "lgbm_clinical_plus_anti_infective", "lgbm_clinical_plus_reporter_geo"}
    assert m["models"]["lgbm_clinical_core"]["feature_set"] == "clinical_core"
    for name, v in m["models"].items():
        assert 0.5 <= v["test_calibrated"]["auroc"] <= 1.0, name
    prim = trained.primary.preprocessor.feature_names_out_
    assert not any(c.startswith(("reporter_", "cm_anti_infective")) for c in prim)
    preds = trained.test_predictions
    assert len(preds) == 220 and preds["p_calibrated"].between(0, 1).all()
    assert set(preds["risk_tier"]) <= {"Low", "Moderate", "High"}
    assert set(m["sensitivity_subsets"]) == {"all_test", "autoimmune_only", "excluding_long_history"}
    assert set(m["subgroups"]) == {"target_biologic", "biologic_class", "sex", "age_group", "reporter_qualification"}
    assert "delta_auroc" in m["ablations"]["protopathic_bias_anti_infective"]


def test_lightgbm_early_stops_on_val(frames):
    fm = fit_lightgbm(frames)
    assert fm.info["best_iteration"] < fm.info["params"]["n_estimators"]


def test_explain_patient_contract_and_additivity(trained, frames):
    bundle = build_bundle(trained)
    patient = {"target_biologic": "RITUXIMAB", "age_years": 70, "sex": "F", "n_concomitant_drugs": 8,
               "cm_systemic_corticosteroid": 1, "cm_csdmard_immunosuppressant": 1}
    e = explain_patient(patient, bundle, top_k=3)
    assert 0 <= e["probability_calibrated"] <= 1
    assert e["risk_tier"] in ("Low", "Moderate", "High")
    assert len(e["top_positive"]) <= 3 and len(e["top_negative"]) <= 3
    assert all(r["shap_logodds"] > 0 for r in e["top_positive"])
    assert all(r["shap_logodds"] < 0 for r in e["top_negative"])
    # SHAP additivity: base + sum(contributions) == raw model log-odds
    raw_logit = math.log(e["probability_raw"] / (1 - e["probability_raw"]))
    total = e["base_value_logodds"] + sum(r["shap_logodds"] for r in e["all_contributions"])
    assert total == pytest.approx(raw_logit, abs=1e-4)
    # grouped by clinical source feature, not one-hot columns
    feats = {r["feature"] for r in e["all_contributions"]}
    assert "target_biologic" in feats and not any("__" in f for f in feats)
    # derived defaults: biologic_class filled from target_biologic
    tb = next(r for r in e["all_contributions"] if r["feature"] == "biologic_class")
    assert tb["value"] == "Anti-CD20"


def test_global_importance_shares_sum_to_one(trained, frames):
    imp = global_importance(build_bundle(trained), frames["test"])
    assert imp["share"].sum() == pytest.approx(1.0)
    assert set(imp["feature"]) <= set(FEATURE_SETS["clinical_core"].columns)


BUNDLE_PATH = PROJECT_ROOT / "models" / "triage_bundle.joblib"


@pytest.mark.skipif(not BUNDLE_PATH.exists(), reason="production bundle not trained yet")
def test_saved_bundle_round_trip():
    import joblib

    bundle = joblib.load(BUNDLE_PATH)
    assert bundle["feature_set"] == "clinical_core"
    e = explain_patient({"target_biologic": "DUPILUMAB", "age_years": 30, "sex": "F"}, bundle)
    e2 = explain_patient({"target_biologic": "RITUXIMAB", "age_years": 75, "sex": "M", "n_concomitant_drugs": 10,
                          "cm_systemic_corticosteroid": 1, "oncology_context": 1}, bundle)
    assert e["probability_calibrated"] < e2["probability_calibrated"]


@pytest.mark.skipif(not FAERS_REPORTS_PATH.exists(), reason="processed data not available")
def test_real_data_temporal_splits():
    r = pd.read_parquet(FAERS_REPORTS_PATH)
    fr = split_frames(r)
    assert {s: len(v) for s, v in fr.items()} == {"train": 18322, "val": 5914, "test": 5813}
