"""TreeSHAP explanations for the primary LightGBM triage model.

SHAP values are computed on the *raw* LightGBM margin (log-odds). The
post-hoc calibrator is a monotone map applied afterwards, so it preserves the
ranking and the direction of every contribution; the reported calibrated
probability is what a pharmacist should read, while contributions explain
which intake facts pushed the raw risk score up or down.

One-hot columns are regrouped back to their clinical source feature (e.g. all
``target_biologic__*`` columns become one ``target_biologic = RITUXIMAB``
contribution), which is what the M4 Streamlit UI displays.
"""

from __future__ import annotations

import warnings
from typing import Any, Mapping

import numpy as np
import pandas as pd
import shap

from biovigil.models.features import TriagePreprocessor, prepare_patient_record

#: Human-readable labels for the UI.
FEATURE_LABELS: dict[str, str] = {
    "target_biologic": "Target biologic",
    "biologic_class": "Biologic class",
    "target_route": "Route",
    "target_drug_role": "Drug role in report",
    "indication_group": "Indication group",
    "sex": "Sex",
    "age_years": "Age (years)",
    "age_missing": "Age not reported",
    "weight_kg": "Weight (kg)",
    "weight_missing": "Weight not reported",
    "n_concomitant_drugs": "No. of concomitant drugs",
    "n_target_biologics": "No. of cohort biologics listed",
    "is_long_history_cluster": "Long multi-biologic history (>= 4)",
    "immunosuppression_burden": "Immunosuppression burden",
    "oncology_context": "Oncology context",
    "cm_systemic_corticosteroid": "Systemic corticosteroid",
    "cm_csdmard_immunosuppressant": "csDMARD / immunosuppressant",
    "cm_jak_inhibitor": "JAK / TYK2 inhibitor",
    "cm_nsaid": "NSAID",
    "cm_ppi": "Proton pump inhibitor",
    "cm_anticoagulant_antiplatelet": "Anticoagulant / antiplatelet",
    "cm_anti_infective": "Anti-infective",
    "cm_other_biologic_targeted": "Other biologic / targeted agent",
    "cm_antineoplastic": "Antineoplastic",
    "reporter_qualification": "Reporter qualification",
    "reporter_country": "Reporter country",
}


def _explainer(bundle: dict[str, Any]) -> shap.TreeExplainer:
    exp = bundle.get("_explainer")
    if exp is None:
        exp = shap.TreeExplainer(bundle["model"])
        bundle["_explainer"] = exp
    return exp


def _shap_matrix(explainer: shap.TreeExplainer, X: pd.DataFrame) -> tuple[np.ndarray, float]:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*shap values output has changed.*")
        sv = explainer.shap_values(X)
    if isinstance(sv, list):  # older shap: [neg, pos]
        sv = sv[1]
    sv = np.asarray(sv)
    if sv.ndim == 3:
        sv = sv[..., 1]
    base = explainer.expected_value
    base = float(np.ravel(base)[-1])
    return sv, base


def group_contributions(pre: TriagePreprocessor, shap_row: np.ndarray) -> dict[str, float]:
    """Sum one-hot SHAP columns back into their source feature."""
    out: dict[str, float] = {}
    for name, val in zip(pre.feature_names_out_, shap_row):
        src = pre.feature_sources_[name][0]
        out[src] = out.get(src, 0.0) + float(val)
    return out


def global_importance(bundle: dict[str, Any], df: pd.DataFrame, max_rows: int | None = None,
                      seed: int = 0) -> pd.DataFrame:
    """Mean |SHAP| per source feature (one-hot columns grouped) and per encoded column."""
    pre: TriagePreprocessor = bundle["preprocessor"]
    if max_rows is not None and len(df) > max_rows:
        df = df.sample(max_rows, random_state=seed)
    X = pre.transform(df)
    sv, _ = _shap_matrix(_explainer(bundle), X)
    sources = [pre.feature_sources_[c][0] for c in X.columns]
    grouped = pd.DataFrame(sv, columns=X.columns).T.groupby(sources).sum().T  # per-row grouped SHAP
    imp = grouped.abs().mean().sort_values(ascending=False)
    signed = grouped.mean()
    res = pd.DataFrame({"feature": imp.index, "label": [FEATURE_LABELS.get(f, f) for f in imp.index],
                        "mean_abs_shap": imp.values, "mean_shap": signed[imp.index].values})
    res["share"] = res["mean_abs_shap"] / res["mean_abs_shap"].sum()
    return res.reset_index(drop=True)


def column_importance(bundle: dict[str, Any], df: pd.DataFrame, top: int = 20) -> pd.DataFrame:
    pre: TriagePreprocessor = bundle["preprocessor"]
    X = pre.transform(df)
    sv, _ = _shap_matrix(_explainer(bundle), X)
    imp = pd.Series(np.abs(sv).mean(axis=0), index=X.columns).sort_values(ascending=False).head(top)
    return pd.DataFrame({"column": imp.index, "mean_abs_shap": imp.values})


def _display_value(rec: Mapping[str, Any], pre: TriagePreprocessor, feature: str, X_row: pd.Series) -> Any:
    if feature in pre.categories_:
        for name, (src, cat) in pre.feature_sources_.items():
            if src == feature and X_row[name] == 1.0:
                return cat
        return None
    raw = rec.get(feature)
    if raw is None or (isinstance(raw, float) and np.isnan(raw)):
        if feature in pre.medians_:
            return f"missing (imputed {X_row[feature]:g})"
        return int(X_row[feature])
    return raw


def explain_patient(patient: Mapping[str, Any], bundle: dict[str, Any], top_k: int = 5) -> dict[str, Any]:
    """Explain one intake record.

    Returns calibrated probability, risk tier, base value (log-odds), and the
    top positive / negative grouped SHAP contributions.
    """
    pre: TriagePreprocessor = bundle["preprocessor"]
    rec = prepare_patient_record(patient)
    X = pre.transform_records(rec)
    p_raw = float(bundle["model"].predict_proba(X)[:, 1][0])
    p_cal = float(bundle["calibrator"].transform(np.array([p_raw]))[0])
    tier = str(bundle["tiers"].assign(p_cal)[0])
    sv, base = _shap_matrix(_explainer(bundle), X)
    grouped = group_contributions(pre, sv[0])
    rows = [{"feature": f, "label": FEATURE_LABELS.get(f, f),
             "value": _display_value(rec, pre, f, X.iloc[0]), "shap_logodds": v}
            for f, v in grouped.items()]
    pos = sorted((r for r in rows if r["shap_logodds"] > 0), key=lambda r: -r["shap_logodds"])[:top_k]
    neg = sorted((r for r in rows if r["shap_logodds"] < 0), key=lambda r: r["shap_logodds"])[:top_k]
    return {
        "probability_calibrated": p_cal,
        "probability_raw": p_raw,
        "risk_tier": tier,
        "tier_thresholds": {"low_moderate": bundle["tiers"].low_moderate,
                            "moderate_high": bundle["tiers"].moderate_high},
        "base_value_logodds": base,
        "raw_logodds": float(base + sv[0].sum()),
        "top_positive": pos,
        "top_negative": neg,
        "all_contributions": sorted(rows, key=lambda r: -abs(r["shap_logodds"])),
    }
