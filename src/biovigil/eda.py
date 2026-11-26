"""Exploratory data analysis for the processed BioVigil AI dataset.

``compute_metrics`` returns a JSON-serialisable dict; ``render_markdown`` turns
it into a human-readable report. Both are used by ``scripts/run_eda.py``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from biovigil.config import (
    BIOLOGICS,
    COHORT,
    DRUG_CLASSES,
    IND_ONC,
    IND_OTHER,
    TEMPORAL_SPLITS,
)

OUTCOMES = ["severe_outcome", "hosp", "life_threatening", "death", "disability", "serious"]
MISSINGNESS_COLUMNS = [
    "age_years", "sex", "weight_kg", "reporter_qualification", "reporter_country",
    "target_drug_role", "indication_raw",
]
#: MedDRA PTs describing product/process issues rather than clinical harm.
NON_CLINICAL_PT_HINTS = ("drug ineffective", "product", "off label", "dose omission", "incorrect",
                         "no adverse event", "inappropriate schedule", "device", "intentional",
                         "treatment noncompliance", "therapy interrupted", "therapy cessation")


def _r(x: float, nd: int = 4) -> float | None:
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), nd)


def _scalar(v: Any) -> Any:
    if v is None or v is pd.NA:
        return None
    if isinstance(v, (bool, np.bool_)):
        return int(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return _r(float(v))
    return str(v)


def _nested(df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """DataFrame -> {row: {col: value}} keeping each column's own dtype."""
    return {str(i): {str(c): _scalar(df.at[i, c]) for c in df.columns} for i in df.index}


def _ordered_drugs(series: pd.Series) -> list[str]:
    present = set(series.dropna())
    return [d for d in COHORT if d in present]


def compute_metrics(reports: pd.DataFrame, reactions: pd.DataFrame,
                    manifest: dict[str, Any] | None = None,
                    labels: dict[str, Any] | None = None) -> dict[str, Any]:
    manifest = manifest or {}
    drugs = _ordered_drugs(reports["target_biologic"])
    m: dict[str, Any] = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    # --- dataset overview -------------------------------------------------
    m["dataset"] = {
        "n_reports": int(len(reports)),
        "n_unique_safetyreportid": int(reports["safetyreportid"].nunique()),
        "n_reaction_rows": int(len(reactions)),
        "n_unique_reaction_pts": int(reactions["reaction_pt"].nunique()),
        "mean_reactions_per_report": _r(len(reactions) / max(len(reports), 1), 2),
        "receivedate_min": str(reports["receivedate"].min()),
        "receivedate_max": str(reports["receivedate"].max()),
        "n_dual_biologic_reports": int((reports["n_target_biologics"] > 1).sum()),
        "pct_dual_biologic_reports": _r((reports["n_target_biologics"] > 1).mean()),
        "n_labels": len(labels or {}),
        "openfda_last_updated": (manifest.get("fetch") or {}).get("openfda_last_updated"),
        "per_quarter_limit": (manifest.get("parameters") or {}).get("per_quarter_limit"),
        "dedup": manifest.get("dedup"),
    }

    # --- counts & outcome rates ------------------------------------------
    cy = pd.crosstab(reports["target_biologic"], reports["receive_year"]).reindex(drugs)
    cy["total"] = cy.sum(axis=1)
    m["counts_by_drug_year"] = _nested(cy)
    sy = reports.pivot_table(index="target_biologic", columns="receive_year", values="severe_outcome",
                             aggfunc="mean").reindex(drugs)
    sy["all_years"] = reports.groupby("target_biologic")["severe_outcome"].mean().reindex(drugs)
    m["severe_rate_by_drug_year"] = _nested(sy)
    m["severe_rate_by_year"] = {str(k): _r(v) for k, v in reports.groupby("receive_year")["severe_outcome"].mean().items()}
    m["outcome_rates_overall"] = {o: _r(reports[o].mean()) for o in OUTCOMES}
    m["outcome_rates_by_drug"] = _nested(reports.groupby("target_biologic")[OUTCOMES].mean().reindex(drugs))

    # --- population coverage (from fetch log slices) ---------------------
    slices = manifest.get("slices") or []
    if slices:
        sl = pd.DataFrame(slices)
        cov = sl.groupby("drug").agg(available=("total_available", "sum"), fetched=("n_fetched", "sum"))
        cov["sampling_fraction"] = cov["fetched"] / cov["available"].replace(0, np.nan)
        m["population_coverage_by_drug"] = _nested(cov.reindex([d for d in COHORT if d in cov.index]))

    # --- missingness -----------------------------------------------------
    miss = {c: _r(reports[c].isna().mean()) for c in MISSINGNESS_COLUMNS}
    miss["indication_unknown_or_other"] = _r((reports["indication_group"] == IND_OTHER).mean())
    miss["target_route_unknown"] = _r((reports["target_route"] == "Unknown").mean())
    m["missingness_overall"] = miss
    by = reports.groupby("target_biologic")
    mb = pd.DataFrame({c: by[c].apply(lambda s: s.isna().mean()) for c in ("age_years", "sex", "weight_kg")})
    mb["indication_unknown_or_other"] = by["indication_group"].apply(lambda s: (s == IND_OTHER).mean())
    m["missingness_by_drug"] = _nested(mb.reindex(drugs))

    # --- demographics & reporters ----------------------------------------
    age = reports["age_years"].dropna()
    m["age_years"] = {"n": int(age.size), "mean": _r(age.mean(), 2), "median": _r(age.median(), 2),
                      "p05": _r(age.quantile(0.05), 2), "p95": _r(age.quantile(0.95), 2),
                      "pct_pediatric_lt18": _r((age < 18).mean())}
    m["sex_distribution"] = {str(k): _r(v) for k, v in reports["sex"].value_counts(normalize=True, dropna=False).items()}
    rq = reports.groupby(reports["reporter_qualification"].fillna("Missing")).agg(
        n=("safetyreportid", "size"), severe_rate=("severe_outcome", "mean"))
    rq["share"] = rq["n"] / rq["n"].sum()
    m["reporter_qualification"] = _nested(rq.sort_values("n", ascending=False))
    m["top_reporter_countries"] = {str(k): int(v) for k, v in reports["reporter_country"].value_counts().head(10).items()}
    m["target_drug_role"] = {str(k): int(v) for k, v in reports["target_drug_role"].value_counts(dropna=False).items()}
    m["target_route_by_drug"] = _nested(pd.crosstab(reports["target_biologic"], reports["target_route"]).reindex(drugs))

    # --- indications -----------------------------------------------------
    ind = pd.crosstab(reports["target_biologic"], reports["indication_group"], normalize="index").reindex(drugs)
    m["indication_group_share_by_drug"] = _nested(ind)
    m["top_indications_raw"] = {str(k): int(v) for k, v in reports["indication_raw"].value_counts().head(20).items()}

    # --- concomitant drugs -----------------------------------------------
    cm_cols = [f"cm_{k}" for k in DRUG_CLASSES]
    cm_overall = {DRUG_CLASSES[c[3:]]["label"]: _r(reports[c].mean()) for c in cm_cols}
    m["concomitant_class_prevalence_overall"] = dict(sorted(cm_overall.items(), key=lambda kv: -kv[1]))
    cmd = reports.groupby("target_biologic")[cm_cols].mean().reindex(drugs)
    cmd.columns = [c[3:] for c in cmd.columns]
    m["concomitant_class_prevalence_by_drug"] = _nested(cmd)
    sev_by_cls = {}
    for c in cm_cols:
        g = reports.groupby(c)["severe_outcome"].mean()
        sev_by_cls[c[3:]] = {"with": _r(g.get(1, np.nan)), "without": _r(g.get(0, np.nan)),
                             "n_with": int(reports[c].sum())}
    m["severe_rate_by_concomitant_class"] = sev_by_cls
    burden = reports.groupby("immunosuppression_burden").agg(n=("safetyreportid", "size"),
                                                             severe_rate=("severe_outcome", "mean"))
    m["severe_rate_by_immunosuppression_burden"] = _nested(burden)
    exploded = reports["concomitant_drugs_list"].explode().dropna()
    m["top_concomitant_drugs"] = {str(k): int(v) for k, v in exploded.value_counts().head(25).items()}
    m["n_concomitant_drugs"] = {"mean": _r(reports["n_concomitant_drugs"].mean(), 2),
                                "median": _r(reports["n_concomitant_drugs"].median(), 1),
                                "pct_zero": _r((reports["n_concomitant_drugs"] == 0).mean())}

    # --- reactions -------------------------------------------------------
    n_by_drug = reports["target_biologic"].value_counts()
    top_rx = {}
    for d in drugs:
        vc = reactions.loc[reactions["target_biologic"] == d, "reaction_pt"].value_counts().head(10)
        top_rx[d] = [{"pt": str(k), "n": int(v), "pct_reports": _r(v / n_by_drug[d])} for k, v in vc.items()]
    m["top_reactions_by_drug"] = top_rx
    m["top_reactions_overall"] = {str(k): int(v) for k, v in reactions["reaction_pt"].value_counts().head(20).items()}
    is_nc = reactions["reaction_pt"].str.lower().str.contains("|".join(NON_CLINICAL_PT_HINTS), regex=True)
    m["non_clinical_pt_share"] = _r(is_nc.mean())
    m["reports_with_only_non_clinical_pts"] = _r(
        reactions.assign(nc=is_nc).groupby("safetyreportid")["nc"].all().mean())

    # --- temporal splits -------------------------------------------------
    sp = reports.groupby("temporal_split").agg(n=("safetyreportid", "size"),
                                               severe_rate=("severe_outcome", "mean"),
                                               death_rate=("death", "mean"))
    sp = sp.reindex([s for s in TEMPORAL_SPLITS if s in sp.index])
    sp["share"] = sp["n"] / sp["n"].sum()
    m["temporal_splits"] = {
        "definition": {k: list(v) for k, v in TEMPORAL_SPLITS.items()},
        "summary": _nested(sp),
        "counts_by_drug": _nested(pd.crosstab(reports["target_biologic"], reports["temporal_split"])
                                  .reindex(drugs)[[s for s in TEMPORAL_SPLITS if s in sp.index]]),
        "id_overlap_between_splits": int(reports.groupby("safetyreportid")["temporal_split"].nunique().gt(1).sum()),
    }

    # --- rituximab oncology vs autoimmune confounding ---------------------
    rtx = reports[reports["target_biologic"] == "RITUXIMAB"].copy()
    if len(rtx):
        rtx["context"] = np.where(rtx["indication_group"] == IND_ONC, "oncology",
                                  np.where(rtx["indication_group"] == IND_OTHER, "unknown/other", "autoimmune"))
        g = rtx.groupby("context").agg(n=("safetyreportid", "size"), severe_rate=("severe_outcome", "mean"),
                                       death_rate=("death", "mean"), mean_age=("age_years", "mean"),
                                       antineoplastic_rate=("cm_antineoplastic", "mean"))
        g["share"] = g["n"] / g["n"].sum()
        oc = rtx.groupby("oncology_context").agg(n=("safetyreportid", "size"),
                                                 severe_rate=("severe_outcome", "mean"),
                                                 death_rate=("death", "mean"))
        m["rituximab_confounding"] = {"by_indication_context": _nested(g),
                                      "by_oncology_context_flag": _nested(oc)}

    # --- multi-biologic "long history" cluster ------------------------------
    multi = reports[reports["n_target_biologics"] >= 4]
    if len(multi):
        m["multi_biologic_cluster"] = {
            "definition": "reports listing >= 4 cohort biologics",
            "n": int(len(multi)), "share": _r(len(multi) / len(reports)),
            "top_countries": {str(k): int(v) for k, v in multi["reporter_country"].value_counts().head(3).items()},
            "median_concomitant_drugs": _r(multi["n_concomitant_drugs"].median(), 1),
            "severe_rate": _r(multi["severe_outcome"].mean()),
            "severe_rate_rest": _r(reports.loc[reports["n_target_biologics"] < 4, "severe_outcome"].mean()),
        }

    # --- automated observations ------------------------------------------
    m["observations"] = _observations(m, reports)
    return m


def _fmt_pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def _observations(m: dict[str, Any], reports: pd.DataFrame) -> list[str]:
    obs: list[str] = []
    sev = {d: v["all_years"] for d, v in m["severe_rate_by_drug_year"].items()}
    hi, lo = max(sev, key=sev.get), min(sev, key=sev.get)
    obs.append(f"Severe-outcome (hospitalization/life-threatening/death) prevalence is "
               f"{_fmt_pct(m['outcome_rates_overall']['severe_outcome'])} overall, ranging from "
               f"{_fmt_pct(sev[lo])} ({lo}) to {_fmt_pct(sev[hi])} ({hi}): the target biologic is a strong "
               "baseline predictor and its effect is entangled with indication and reporter mix.")
    rc = m.get("rituximab_confounding")
    if rc:
        ctx = rc["by_indication_context"]
        onc, auto = ctx.get("oncology"), ctx.get("autoimmune")
        if onc and auto:
            obs.append(f"Rituximab confounding: oncology-indication reports ({_fmt_pct(onc['share'])} of rituximab "
                       f"reports) have severe rate {_fmt_pct(onc['severe_rate'])} and death rate "
                       f"{_fmt_pct(onc['death_rate'])} vs {_fmt_pct(auto['severe_rate'])} / "
                       f"{_fmt_pct(auto['death_rate'])} for autoimmune indications. Models and PRR/ROR "
                       "signals for rituximab must be stratified by indication group / oncology_context.")
        unk = ctx.get("unknown/other")
        if unk:
            obs.append(f"{_fmt_pct(unk['share'])} of rituximab reports have no usable indication, so the "
                       "oncology/autoimmune split is only partially observable (residual confounding).")
    rq = m["reporter_qualification"]
    cons = rq.get("Consumer/non-HCP")
    hcp = [v for k, v in rq.items() if k in ("Physician", "Pharmacist", "Other health professional")]
    if cons and hcp:
        hcp_n = sum(v["n"] for v in hcp)
        hcp_rate = sum(v["n"] * v["severe_rate"] for v in hcp) / hcp_n
        obs.append(f"Reporter bias: consumers file {_fmt_pct(cons['share'])} of reports with severe rate "
                   f"{_fmt_pct(cons['severe_rate'])} vs {_fmt_pct(hcp_rate)} for health professionals; "
                   "reporter_qualification is a reporting-process feature, not a patient-risk factor.")
    miss = m["missingness_overall"]
    obs.append(f"Missingness is substantial: age {_fmt_pct(miss['age_years'])}, weight "
               f"{_fmt_pct(miss['weight_kg'])}, sex {_fmt_pct(miss['sex'])}, unknown/other indication "
               f"{_fmt_pct(miss['indication_unknown_or_other'])}, unknown route "
               f"{_fmt_pct(miss['target_route_unknown'])}. Missingness indicators should be model features "
               "and imputation must be fit on the training split only.")
    sc = m["severe_rate_by_concomitant_class"]
    ai = sc.get("anti_infective")
    if ai and ai["with"] is not None:
        obs.append(f"Concomitant anti-infectives are associated with severe rate {_fmt_pct(ai['with'])} vs "
                   f"{_fmt_pct(ai['without'])} without; many are likely given to TREAT the reported infection "
                   "(reverse causality), so this flag needs clinical review before use as a triage feature.")
    burden = m["severe_rate_by_immunosuppression_burden"]
    if burden:
        ks = sorted(burden, key=int)
        obs.append("Severe rate by immunosuppression burden: " + ", ".join(
            f"{k} -> {_fmt_pct(burden[k]['severe_rate'])} (n={burden[k]['n']})" for k in ks) + ".")
    obs.append(f"{_fmt_pct(m['non_clinical_pt_share'])} of reaction rows are product/process PTs "
               "(e.g. 'Drug ineffective', 'Product dose omission issue', 'Off label use'); Module 2 "
               "disproportionality should report clinical PTs separately.")
    d = m["dataset"]
    obs.append(f"{d['n_dual_biologic_reports']} reports ({_fmt_pct(d['pct_dual_biologic_reports'])}) mention 2+ "
               "cohort biologics (switching / prior-failure histories); each is kept once with a primary "
               "target_biologic and n_target_biologics > 1, so no safetyreportid spans two splits "
               f"(overlap = {m['temporal_splits']['id_overlap_between_splits']}).")
    mc = m.get("multi_biologic_cluster")
    if mc:
        top = next(iter(mc["top_countries"].items()), ("?", 0))
        obs.append(f"Long-history cluster: {mc['n']} reports ({_fmt_pct(mc['share'])}) list >= 4 cohort biologics, "
                   f"{_fmt_pct(top[1] / mc['n'])} from {top[0]}, median {mc['median_concomitant_drugs']} "
                   f"concomitant drugs, severe rate {_fmt_pct(mc['severe_rate'])} vs {_fmt_pct(mc['severe_rate_rest'])} "
                   "for the rest. These look like repeatedly reported treatment histories; they inflate "
                   "polypharmacy/immunosuppression-burden associations and should be flagged (n_target_biologics) "
                   "or down-weighted in modelling and disproportionality analysis.")
    yr = m["severe_rate_by_year"]
    if yr:
        obs.append("Severe rate by receive year: " + ", ".join(f"{k}: {_fmt_pct(v)}" for k, v in yr.items())
                   + ". Temporal drift between train (2021-2023) and test (2025) should be monitored.")
    cov = m.get("population_coverage_by_drug")
    if cov:
        fr = {k: v["sampling_fraction"] for k, v in cov.items() if v["sampling_fraction"] is not None}
        obs.append("Sampling: a fixed per-quarter cap gives very different sampling fractions per drug ("
                   + ", ".join(f"{k} {_fmt_pct(v)}" for k, v in fr.items())
                   + "); the dataset is balanced across drugs by design, so absolute report volumes must be "
                   "taken from population_coverage_by_drug, not row counts.")
    return obs


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------


def _cell(v: Any, pct: bool) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    if isinstance(v, float):
        return f"{100 * v:.1f}%" if pct else f"{v:,.2f}"
    if isinstance(v, (int, np.integer)):
        return f"{v:,}"
    return str(v)


def md_table(data: dict[str, dict[str, Any]], index_name: str = "", pct: bool | set[str] = False) -> str:
    """Render ``{row: {col: value}}`` as a GitHub Markdown table."""
    if not data:
        return "_no data_\n"
    cols: list[str] = []
    for row in data.values():
        cols.extend(c for c in row if c not in cols)
    lines = ["| " + " | ".join([index_name, *cols]) + " |", "|" + "---|" * (len(cols) + 1)]
    for idx, row in data.items():
        cells = [_cell(row.get(c), pct if isinstance(pct, bool) else c in pct) for c in cols]
        lines.append("| " + " | ".join([str(idx), *cells]) + " |")
    return "\n".join(lines) + "\n"


def render_markdown(m: dict[str, Any]) -> str:
    d = m["dataset"]
    out: list[str] = []
    w = out.append
    w("# BioVigil AI - Milestone 1 EDA summary\n")
    w(f"_Generated {m['generated_at']} from openFDA FAERS (data last updated {d['openfda_last_updated']}). "
      "FAERS is a spontaneous-reporting system: counts reflect reporting, not incidence, and no causal "
      "relationship between drug and event is implied._\n")
    w("## Dataset overview\n")
    w(md_table({k: {"value": v} for k, v in d.items() if k != "dedup"}, "metric"))
    if d.get("dedup"):
        w("\nDeduplication: " + ", ".join(f"{k}={v}" for k, v in d["dedup"].items()) + "\n")
    w("\n## Key pharmacovigilance observations\n")
    out.extend(f"{i}. {o}" for i, o in enumerate(m["observations"], 1))
    w("\n## Reports by drug and receive year\n")
    w(md_table(m["counts_by_drug_year"], "drug"))
    if m.get("population_coverage_by_drug"):
        w("\n### Population coverage (all FAERS reports available in openFDA for the same slices)\n")
        w(md_table(m["population_coverage_by_drug"], "drug", pct={"sampling_fraction"}))
    w("\n## Severe-outcome rate by drug and year\n")
    w("severe_outcome = hospitalization OR life-threatening OR death.\n\n")
    w(md_table(m["severe_rate_by_drug_year"], "drug", pct=True))
    w("\n## Individual outcome rates by drug\n")
    w(md_table(m["outcome_rates_by_drug"], "drug", pct=True))
    w("\n## Temporal split (train 2021-2023 / val 2024 / test 2025)\n")
    w(md_table(m["temporal_splits"]["summary"], "split", pct={"severe_rate", "death_rate", "share"}))
    w("\n")
    w(md_table(m["temporal_splits"]["counts_by_drug"], "drug"))
    w(f"\nsafetyreportids present in more than one split: "
      f"**{m['temporal_splits']['id_overlap_between_splits']}**\n")
    w("\n## Missingness\n")
    w(md_table({k: {"missing": v} for k, v in m["missingness_overall"].items()}, "field", pct=True))
    w("\n")
    w(md_table(m["missingness_by_drug"], "drug", pct=True))
    w("\n## Demographics and reporters\n")
    w(md_table({k: {"value": v} for k, v in m["age_years"].items()}, "age_years"))
    w("\n")
    w(md_table({k: {"share": v} for k, v in m["sex_distribution"].items()}, "sex", pct=True))
    w("\n")
    w(md_table(m["reporter_qualification"], "reporter", pct={"severe_rate", "share"}))
    w("\n")
    w(md_table({k: {"n": v} for k, v in m["top_reporter_countries"].items()}, "country"))
    w("\n### Reported route of the target biologic\n")
    w(md_table(m["target_route_by_drug"], "drug"))
    w("\n## Indication groups by drug (row share)\n")
    w(md_table(m["indication_group_share_by_drug"], "drug", pct=True))
    w("\n### Top raw indications (MedDRA PT)\n")
    w(md_table({k: {"n": v} for k, v in m["top_indications_raw"].items()}, "indication"))
    if m.get("rituximab_confounding"):
        rc = m["rituximab_confounding"]
        w("\n## Rituximab: oncology vs autoimmune confounding\n")
        w(md_table(rc["by_indication_context"], "context",
                   pct={"severe_rate", "death_rate", "antineoplastic_rate", "share"}))
        w("\n")
        w(md_table(rc["by_oncology_context_flag"], "oncology_context", pct={"severe_rate", "death_rate"}))
    if m.get("multi_biologic_cluster"):
        w("\n## Multi-biologic long-history cluster\n")
        w(md_table({k: {"value": (str(v) if isinstance(v, dict) else v)}
                    for k, v in m["multi_biologic_cluster"].items()}, "metric"))
    w("\n## Concomitant drug classes\n")
    w(md_table({k: {"prevalence": v} for k, v in m["concomitant_class_prevalence_overall"].items()},
               "class", pct=True))
    w("\n### Prevalence by drug\n")
    w(md_table(m["concomitant_class_prevalence_by_drug"], "drug", pct=True))
    w("\n### Severe rate with vs without each class\n")
    w(md_table(m["severe_rate_by_concomitant_class"], "class", pct={"with", "without"}))
    w("\n### Severe rate by immunosuppression burden\n")
    w(md_table(m["severe_rate_by_immunosuppression_burden"], "burden", pct={"severe_rate"}))
    w("\n### Top concomitant drugs\n")
    w(md_table({k: {"n": v} for k, v in m["top_concomitant_drugs"].items()}, "drug"))
    w(f"\nConcomitant drugs per report: mean {m['n_concomitant_drugs']['mean']}, median "
      f"{m['n_concomitant_drugs']['median']}, none reported in {_fmt_pct(m['n_concomitant_drugs']['pct_zero'])}.\n")
    w("\n## Top MedDRA reactions per drug\n")
    for drug, rows in m["top_reactions_by_drug"].items():
        bio = BIOLOGICS[drug]
        w(f"\n### {drug} ({bio.biologic_class}; {bio.originator_brand})\n")
        w(md_table({r["pt"]: {"n": r["n"], "pct_reports": r["pct_reports"]} for r in rows}, "reaction_pt",
                   pct={"pct_reports"}))
    w(f"\nProduct/process PTs make up {_fmt_pct(m['non_clinical_pt_share'])} of reaction rows; "
      f"{_fmt_pct(m['reports_with_only_non_clinical_pts'])} of reports carry only such PTs.\n")
    return "\n".join(out) + "\n"
