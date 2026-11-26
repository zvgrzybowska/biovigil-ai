"""Markdown rendering of the modelling metrics (``reports/modeling_summary.md``)."""

from __future__ import annotations

from typing import Any


def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def _pct(x: Any) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


MODEL_LABELS = {
    "lr_drug_only": "Baseline 1 - LR, drug only",
    "lr_clinical_core": "Baseline 2 - regularized LR, clinical_core",
    "hgb_clinical_core": "Baseline 3 - HistGradientBoosting, clinical_core",
    "lgbm_clinical_core": "**PRIMARY - LightGBM, clinical_core**",
    "lgbm_clinical_plus_anti_infective": "Ablation - LightGBM + anti-infective",
    "lgbm_clinical_plus_reporter_geo": "Ablation - LightGBM + reporter/country",
}


def render_markdown(m: dict[str, Any]) -> str:
    pr = m["protocol"]
    primary = pr["primary_model"]
    L: list[str] = []
    L.append("# BioVigil AI - Milestone 2A: severe-outcome triage model\n")
    L.append(f"_Generated {m.get('generated_at', '')}. Target: `{pr['target']}` (hospitalization OR "
             "life-threatening OR death). FAERS is spontaneous reporting: the model ranks which incoming "
             "reports describe a severe outcome; it does not estimate a patient's absolute clinical risk._\n")
    L.append("## Protocol\n")
    L.append(_table(["split", "years / role", "n", "severe prevalence"], [
        [s, pr[s], f"{pr['split_sizes'][s]:,}", _pct(pr["split_prevalence"][s])] for s in ("train", "val", "test")]))
    L.append("\nNo random splitting. Preprocessors (category vocabularies, imputation medians) are fit on "
             "`train` only - `TriagePreprocessor.fit` raises `LeakageError` on any other split. Early stopping, "
             "the LR penalty, calibration and tier thresholds use `val` 2024; `test` 2025 is touched once.\n")

    L.append("## Feature sets\n")
    for k, v in m["feature_sets"].items():
        L.append(f"- **{k}** - {v['description']} ({len(v['columns'])} inputs)")
    core = m["feature_sets"]["clinical_core"]["columns"]
    L.append(f"\n`clinical_core` inputs: {', '.join(f'`{c}`' for c in core)}.")
    L.append("\nExcluded from `clinical_core` by design: `cm_anti_infective` (protopathic bias - often given to treat "
             "the reported infection), `reporter_qualification` / `reporter_country` (reporting-process shortcuts), "
             "`receive_year` / `receive_quarter`, all `LEAKY_FIELDS` (reaction terms, `fulfillexpeditecriteria`, ...) "
             "and all outcome columns.\n")

    L.append("## Model comparison on held-out test (2025)\n")
    rows = []
    for name, v in m["models"].items():
        t = v["test_calibrated"]; ci = m["test_auroc_ci"][name]
        rows.append([MODEL_LABELS.get(name, name), v["n_features"], f"{_f(v['val_raw']['auroc'])}",
                     f"{_f(t['auroc'])} ({_f(ci['ci_low'])}-{_f(ci['ci_high'])})", _f(t["auprc"]),
                     _f(t["brier"]), _f(t["ece"]), v["calibration"]])
    L.append(_table(["model", "n cols", "val AUROC", "test AUROC (95% CI)", "test AUPRC", "test Brier",
                     "test ECE", "calibration"], rows))
    L.append("\nTest metrics use each model's val-fitted calibrator; AUROC CIs are 1,000-sample percentile "
             "bootstraps of the test set.\n")

    c = m["calibration"][primary]
    L.append("## Probability calibration (primary model)\n")
    L.append("Calibrators are fit on `val` 2024 only to absorb the prevalence drift "
             f"({_pct(pr['split_prevalence']['train'])} train -> {_pct(pr['split_prevalence']['val'])} val -> "
             f"{_pct(pr['split_prevalence']['test'])} test). The method is chosen by 5-fold CV inside val "
             "(an in-sample isotonic fit would always win), then refit on all of val.\n")
    L.append(_table(["method", "val CV Brier", "val CV ECE", "test Brier", "test ECE", "test mean predicted"], [
        [k + (" **(selected)**" if k == c["selected"] else ""), _f(c["val_cv"][k]["brier"], 4), _f(c["val_cv"][k]["ece"], 4),
         _f(c["test"][k]["brier"], 4), _f(c["test"][k]["ece"], 4), _pct(c["test"][k]["mean_predicted"])]
        for k in ("none", "sigmoid", "isotonic")]))
    L.append(f"\nObserved test prevalence: {_pct(pr['split_prevalence']['test'])}.\n")

    rt = m["risk_tiers"]; th = rt["thresholds"]
    L.append("## Triage risk tiers (thresholds chosen on val 2024)\n")
    L.append(f"- **Low -> Moderate** at calibrated p >= {th['low_moderate']:.3f}: largest cut-off with val "
             f"sensitivity >= {th['sensitivity_target']:.2f} (safety net: few severe cases left in Low).")
    L.append(f"- **Moderate -> High** at calibrated p >= {th['moderate_high']:.3f}: smallest cut-off with val "
             f"PPV >= {th['precision_target']:.2f} (escalation queue).")
    for n in th["notes"]:
        L.append(f"- Note: {n}")
    L.append("")
    for split in ("val", "test"):
        tr = rt[split]["tiers"]
        L.append(f"**{split}**\n")
        L.append(_table(["tier", "n", "share", "observed severe rate", "mean predicted", "share of all severe"], [
            [k, f"{v['n']:,}", _pct(v["share"]), _pct(v["observed_severe_rate"]), _pct(v["mean_predicted"]),
             _pct(v["share_of_all_severe"])] for k, v in tr.items()]))
        L.append("")
    rows = []
    for key, lab in (("moderate_or_high", "Moderate+High flagged"), ("high", "High only")):
        t = rt["test"][key]
        rows.append([lab, _f(t["threshold"]), t["tp"], t["fp"], t["fn"], t["tn"], _f(t["sensitivity"]),
                     _f(t["specificity"]), _f(t["ppv"]), _f(t["npv"]), _pct(t["flag_rate"]),
                     _f(t["net_benefit"], 4), _f(t["net_benefit_treat_all"], 4)])
    L.append("Test 2025 operating points:\n")
    L.append(_table(["rule", "p >=", "TP", "FP", "FN", "TN", "sens", "spec", "PPV", "NPV", "flag rate",
                     "net benefit", "NB treat-all"], rows))
    L.append("\nNet benefit = TP/n - FP/n x p_t/(1-p_t) (decision-curve analysis); positive values above "
             "treat-all/treat-none mean the tier adds clinical utility at that threshold.\n")

    L.append("## Ablations on held-out test (paired bootstrap delta AUROC)\n")
    rows = []
    for k, v in m["ablations"].items():
        d = v["delta_auroc"]
        extra = ""
        if "core" in v:
            extra = f"AUPRC {_f(v['core']['auprc'])} -> {_f(v['ablation']['auprc'])}"
        rows.append([k, v["comparison"], f"{d['estimate']:+.4f} ({d['ci_low']:+.4f} to {d['ci_high']:+.4f})", extra])
    L.append(_table(["ablation", "comparison", "delta AUROC (95% CI)", "other"], rows))
    a_ai = m["ablations"]["protopathic_bias_anti_infective"]["delta_auroc"]["estimate"]
    a_rg = m["ablations"]["reporter_geo_shortcut"]["delta_auroc"]["estimate"]
    L.append("")
    ab = m["ablations"]["protopathic_bias_anti_infective"]
    L.append(f"- Adding `cm_anti_infective` changes AUROC by {a_ai:+.4f} but AUPRC by "
             f"{ab['ablation']['auprc'] - ab['core']['auprc']:+.3f}: the flag sharpens the top of the ranking, "
             "consistent with the anti-infective being a *consequence* of the reported infection (protopathic "
             "bias). It is kept out of the triage model - at intake it would reward 'already being treated for "
             "the event'.")
    L.append(f"- Adding reporter qualification + country changes AUROC by {a_rg:+.4f}: this is the largest "
             "'free' gain and it comes from who filed the report (HCP vs consumer) and the CA long-history "
             "cluster, not from the patient. It would not transfer to a pharmacist's intake and is excluded.\n")

    L.append("## Sensitivity subsets on test (primary model)\n")
    rows = []
    for k, v in m["sensitivity_subsets"].items():
        p = v["primary"]; b = v["lr_drug_only"]; t = v["tiers"]["moderate_or_high"]
        rows.append([k, f"{p['n']:,}", _pct(p["prevalence"]), _f(p["auroc"]), _f(b["auroc"]), _f(p["auprc"]),
                     _f(p["brier"]), _f(p["ece"]), _f(t["sensitivity"]), _f(v["tiers"]["high"]["ppv"])])
    L.append(_table(["subset", "n", "prevalence", "AUROC", "drug-only AUROC", "AUPRC", "Brier", "ECE",
                     "sens (Mod+High)", "PPV (High)"], rows))
    L.append("")

    L.append("## Subgroup metrics on test (primary model, groups with n >= 50)\n")
    for by, groups in m["subgroups"].items():
        L.append(f"**{by}**\n")
        L.append(_table(["group", "n", "prevalence", "mean predicted", "AUROC", "AUPRC", "Brier", "ECE"], [
            [g, f"{v['n']:,}", _pct(v["prevalence"]), _pct(v["mean_predicted"]), _f(v["auroc"]), _f(v["auprc"]),
             _f(v["brier"]), _f(v["ece"])] for g, v in groups.items()]))
        L.append("")

    if "shap_global" in m:
        L.append("## SHAP global importance (TreeSHAP, primary model, test 2025)\n")
        L.append("Mean |SHAP| in log-odds of the raw LightGBM margin; one-hot columns are summed back into their "
                 "clinical source feature. `mean SHAP` > 0 means the feature pushes risk up on average.\n")
        L.append(_table(["rank", "feature", "mean abs SHAP", "share", "mean SHAP"], [
            [i + 1, r["label"], _f(r["mean_abs_shap"], 4), _pct(r["share"]), f"{r['mean_shap']:+.4f}"]
            for i, r in enumerate(m["shap_global"])]))
        L.append("")
    if "example_explanation" in m:
        e = m["example_explanation"]
        L.append("### Example single-patient explanation (`explain_patient`)\n")
        L.append(f"Input: `{e['input']}`\n")
        L.append(f"Calibrated probability **{_pct(e['probability_calibrated'])}** -> tier **{e['risk_tier']}** "
                 f"(base value {e['base_value_logodds']:+.3f} log-odds).\n")
        L.append(_table(["direction", "feature", "value", "SHAP (log-odds)"],
                        [["+", r["label"], r["value"], f"{r['shap_logodds']:+.3f}"] for r in e["top_positive"]]
                        + [["-", r["label"], r["value"], f"{r['shap_logodds']:+.3f}"] for r in e["top_negative"]]))
        L.append("")

    L.append("## Clinical interpretation and caveats\n")
    for line in m.get("interpretation", []):
        L.append(f"- {line}")
    L.append("")
    return "\n".join(L)
