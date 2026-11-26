"""Summaries and markdown rendering for the disproportionality signal table."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from biovigil.config import BIOLOGICS, COHORT
from biovigil.pharmacovigilance.signals import (
    CHI2_NOTE,
    COHORT_DEFS,
    COMPARATOR_NOTE,
    IC_NOTE,
    LabelIndex,
)

#: Curated headline Boxed Warning concepts (from the label headers), used for
#: the recovery check. Drugs without a Boxed Warning are omitted.
EXPECTED_BOXED_CONCEPTS: dict[str, tuple[str, ...]] = {
    "ADALIMUMAB": ("serious_infection", "tuberculosis", "malignancy"),
    "INFLIXIMAB": ("serious_infection", "tuberculosis", "malignancy"),
    "ETANERCEPT": ("serious_infection", "tuberculosis", "malignancy"),
    "TOCILIZUMAB": ("serious_infection", "tuberculosis"),
    "RITUXIMAB": ("infusion_reaction", "mucocutaneous", "hepatitis_b", "pml"),
}

#: Known class / label effects used as a clinical sanity check (drug, label, PT regex).
EXPECTED_SIGNAL_CHECKS: tuple[tuple[str, str, str], ...] = (
    ("DUPILUMAB", "Conjunctivitis / keratitis", r"conjunctivitis|keratitis"),
    ("INFLIXIMAB", "Infusion related reaction", r"infusion related reaction"),
    ("RITUXIMAB", "Infusion related reaction", r"infusion related reaction"),
    ("RITUXIMAB", "PML", r"progressive multifocal|^pml$|jc virus"),
    ("RITUXIMAB", "Hepatitis B reactivation", r"hepatitis b"),
    ("RITUXIMAB", "Serious infections (pneumonia / sepsis)", r"^pneumonia$|^sepsis$|septic shock"),
    ("RITUXIMAB", "Hypogammaglobulinaemia", r"hypogammaglobulin"),
    ("ADALIMUMAB", "Tuberculosis", r"tubercul"),
    ("INFLIXIMAB", "Tuberculosis", r"tubercul"),
    ("ETANERCEPT", "Tuberculosis", r"tubercul"),
    ("ADALIMUMAB", "Serious infections", r"^pneumonia$|^sepsis$|serious infection"),
    ("INFLIXIMAB", "Serious infections", r"^pneumonia$|^sepsis$|serious infection"),
    ("SECUKINUMAB", "IBD (Crohn's / colitis)", r"crohn|colitis|inflammatory bowel"),
    ("SECUKINUMAB", "Candidiasis", r"candid"),
    ("TOCILIZUMAB", "Serious infections", r"^pneumonia$|^sepsis$|serious infection|cellulitis"),
    ("TOCILIZUMAB", "Neutropenia / lipids", r"neutropeni|lipid|cholesterol"),
)

_COLS = ["reaction_pt", "a", "prr", "prr_lcl", "prr_ucl", "ror", "ror_lcl", "ror_ucl", "chi2_yates", "ic", "ic025",
         "signal_evans", "signal_ic", "signal_strong", "label_tag", "label_concept"]


def _rec(df: pd.DataFrame, cols: list[str] = _COLS) -> list[dict[str, Any]]:
    out = []
    for r in df[cols].to_dict("records"):
        out.append({k: (None if isinstance(v, float) and pd.isna(v) else
                        (bool(v) if isinstance(v, (bool,)) or str(type(v)).endswith("bool_'>") else v))
                    for k, v in r.items()})
    return out


def top_signals(sig: pd.DataFrame, cohort: str = "full", n: int = 10) -> dict[str, list[dict[str, Any]]]:
    f = sig[(sig["cohort"] == cohort) & sig["signal_strong"] & sig["is_reportable_clinical"]]
    return {d: _rec(f[f["target_biologic"] == d].sort_values(["ic025", "a"], ascending=False).head(n))
            for d in COHORT}


def signal_counts(sig: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for c, g in sig.groupby("cohort"):
        clin = g[g["is_reportable_clinical"]]
        out[c] = {
            "n_reports": int(g["n_reports_cohort"].iloc[0]),
            "n_pairs": int(len(g)),
            "n_pairs_clinical": int(len(clin)),
            "by_drug": {d: {"evans": int(x["signal_evans"].sum()), "ic025": int(x["signal_ic"].sum()),
                            "strong": int(x["signal_strong"].sum()),
                            "strong_boxed": int((x["signal_strong"] & (x["label_tag"] == "boxed_warning")).sum()),
                            "strong_warnings_or_ar": int((x["signal_strong"] & (x["label_tag"] == "warnings_or_ar")).sum()),
                            "strong_unmatched": int((x["signal_strong"] & (x["label_tag"] == "unmatched_review")).sum())}
                        for d, x in clin.groupby("target_biologic")},
            "pt_category_pairs": g["pt_category"].value_counts().to_dict(),
        }
    return out


def boxed_recovery(sig: pd.DataFrame, labels: LabelIndex, cohort: str = "full") -> list[dict[str, Any]]:
    f = sig[(sig["cohort"] == cohort) & sig["is_clinical"]]
    rows = []
    for drug, concepts in EXPECTED_BOXED_CONCEPTS.items():
        auto = set(labels.boxed_concepts(drug))
        for c in concepts:
            g = f[(f["target_biologic"] == drug) & (f["label_concept"] == c)]
            sigs = g[g["signal_evans"] | g["signal_ic"]].sort_values("ic025", ascending=False)
            top = sigs.iloc[0] if len(sigs) else (g.sort_values("a", ascending=False).iloc[0] if len(g) else None)
            rows.append({
                "drug": drug, "concept": c, "in_boxed_text": c in auto,
                "n_pts_reported": int(len(g)), "n_reports_any_pt": int(g["a"].sum()),
                "n_pts_signal": int(len(sigs)), "n_pts_strong": int(g["signal_strong"].sum()),
                "recovered": bool(len(sigs) > 0),
                "top_pt": None if top is None else top["reaction_pt"],
                "top_pt_a": None if top is None else int(top["a"]),
                "top_pt_prr": None if top is None else float(top["prr"]),
                "top_pt_ic025": None if top is None else float(top["ic025"]),
                "signal_pts": sigs["reaction_pt"].head(6).tolist(),
            })
    return rows


def expected_checks(sig: pd.DataFrame, cohort: str = "full") -> list[dict[str, Any]]:
    f = sig[sig["cohort"] == cohort]
    rows = []
    for drug, label, pat in EXPECTED_SIGNAL_CHECKS:
        rx = re.compile(pat, re.I)
        g = f[(f["target_biologic"] == drug) & f["reaction_pt"].str.replace("^", "'").str.lower().map(lambda t: bool(rx.search(t)))]
        g = g.sort_values(["signal_strong", "ic025"], ascending=False)
        rows.append({"drug": drug, "check": label, "n_pts": int(len(g)),
                     "any_evans": bool(g["signal_evans"].any()), "any_ic025": bool(g["signal_ic"].any()),
                     "any_strong": bool(g["signal_strong"].any()),
                     "pts": _rec(g.head(4), ["reaction_pt", "a", "prr", "ror", "ic025", "signal_evans", "signal_ic",
                                             "label_tag"])})
    return rows


def sensitivity_comparison(sig: pd.DataFrame, drug: str = "RITUXIMAB", n: int = 15) -> dict[str, Any]:
    full = sig[(sig["cohort"] == "full") & (sig["target_biologic"] == drug) & sig["is_reportable_clinical"]]
    top = full[full["signal_strong"]].sort_values("ic025", ascending=False).head(n)["reaction_pt"].tolist()
    extra = [p for p in ("Progressive multifocal leukoencephalopathy", "Hepatitis B reactivation",
                         "Infusion related reaction", "Pneumonia", "COVID-19", "Hypogammaglobulinaemia",
                         "Febrile neutropenia")
             if p in set(full["reaction_pt"]) and p not in top]
    pts = top + extra
    table = []
    for pt in pts:
        row: dict[str, Any] = {"reaction_pt": pt}
        for c in COHORT_DEFS:
            r = sig[(sig["cohort"] == c) & (sig["target_biologic"] == drug) & (sig["reaction_pt"] == pt)]
            if len(r):
                r0 = r.iloc[0]
                row[c] = {"a": int(r0["a"]), "prr": float(r0["prr"]), "ic025": float(r0["ic025"]),
                          "strong": bool(r0["signal_strong"])}
            else:
                row[c] = None
        table.append(row)
    # overlap of strong clinical signal sets vs full, per drug
    overlap = {}
    for d in COHORT:
        base = set(sig[(sig["cohort"] == "full") & (sig["target_biologic"] == d) & sig["signal_strong"]
                       & sig["is_reportable_clinical"]]["reaction_pt"])
        overlap[d] = {}
        for c in ("autoimmune_only", "no_long_history"):
            other = set(sig[(sig["cohort"] == c) & (sig["target_biologic"] == d) & sig["signal_strong"]
                            & sig["is_reportable_clinical"]]["reaction_pt"])
            union = base | other
            overlap[d][c] = {"n_full": len(base), "n_subset": len(other), "n_shared": len(base & other),
                             "jaccard": (len(base & other) / len(union)) if union else None,
                             "lost": sorted(base - other)[:8], "gained": sorted(other - base)[:8]}
    return {"drug": drug, "table": table, "overlap_vs_full": overlap}


def build_metrics(sig: pd.DataFrame, labels: LabelIndex) -> dict[str, Any]:
    return {
        "method": {"comparator": COMPARATOR_NOTE, "chi2": CHI2_NOTE, "ic": IC_NOTE,
                   "prr_ror_ci": "95% Wald CI on log scale; Haldane-Anscombe +0.5 on all cells if any cell is 0.",
                   "evans": "a >= 3 and PRR >= 2 and chi2_yates >= 4", "ic_signal": "IC025 > 0",
                   "strong": "Evans AND IC025 > 0",
                   "unit": "report-level unique (safetyreportid, reaction_pt); report attributed to its primary "
                           "target_biologic",
                   "reportable_clinical": "pt_category == clinical and the PT is not the drug's own dominant "
                                          "indication (confounding by indication)",
                   "cohorts": COHORT_DEFS,
                   "label_tags": {"boxed_warning": "PT matched in Boxed Warning",
                                  "warnings_or_ar": "matched in Warnings & Precautions or Adverse Reactions",
                                  "unmatched_review": "clinical PT not found in label - needs pharmacist review",
                                  "not_clinical": "product/process or inefficacy PT"}},
        "labels": labels.meta,
        "counts": signal_counts(sig),
        "top_signals_full": top_signals(sig, "full"),
        "boxed_warning_recovery": boxed_recovery(sig, labels),
        "expected_signal_checks": expected_checks(sig),
        "expected_signal_checks_by_cohort": {c: expected_checks(sig, c) for c in COHORT_DEFS},
        "sensitivity_rituximab": sensitivity_comparison(sig, "RITUXIMAB"),
        "sensitivity_comparison_all_drugs": {d: sensitivity_comparison(sig, d)["overlap_vs_full"][d] for d in COHORT},
    }


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------


def _t(headers: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _n(x: Any, nd: int = 2) -> str:
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def render_markdown(m: dict[str, Any]) -> str:
    L: list[str] = []
    L.append("# BioVigil AI - Milestone 2B: disproportionality signals\n")
    L.append(f"_Generated {m.get('generated_at', '')}. Disproportionality measures reporting association in "
             "spontaneous reports; it is hypothesis-generating and does not establish causality or incidence._\n")
    me = m["method"]
    L.append("## Method\n")
    L.append(f"- **Comparator**: {me['comparator']}")
    L.append(f"- **Unit**: {me['unit']}.")
    L.append("- **PRR** = [a/(a+b)] / [c/(c+d)], **ROR** = ad/bc; " + me["prr_ror_ci"])
    L.append(f"- **chi2**: {me['chi2']}")
    L.append(f"- **IC**: {me['ic']}")
    L.append(f"- **Flags**: Evans = {me['evans']}; IC = {me['ic_signal']}; strong = {me['strong']}.")
    L.append(f"- **Reportable clinical PT**: {me['reportable_clinical']}.")
    L.append("- **Cohorts**: " + "; ".join(f"`{k}` = {v}" for k, v in me["cohorts"].items()) + ".")
    L.append("- **FDA label tags**: " + "; ".join(f"`{k}` = {v}" for k, v in me["label_tags"].items()) + ".\n")

    L.append("## Signal counts (reportable clinical PTs)\n")
    rows = []
    for d in COHORT:
        r = [d]
        for c in COHORT_DEFS:
            x = m["counts"][c]["by_drug"].get(d, {})
            r.append(f"{x.get('strong', 0)} ({x.get('strong_boxed', 0)}/{x.get('strong_warnings_or_ar', 0)}/"
                     f"{x.get('strong_unmatched', 0)})")
        rows.append(r)
    L.append(_t(["drug", *[f"{c} strong (boxed/W&P-AR/unmatched)" for c in COHORT_DEFS]], rows))
    L.append("\nCohort sizes: " + ", ".join(f"{c} = {m['counts'][c]['n_reports']:,} reports" for c in COHORT_DEFS) + ".\n")

    L.append("## Clinical sanity checks\n")
    L.append("Best-matching PT per expected label / class effect (full cohort), plus whether any matching PT is a "
             "strong signal in each cohort.\n")
    rows = []
    byc = m["expected_signal_checks_by_cohort"]
    for i, r in enumerate(m["expected_signal_checks"]):
        best = r["pts"][0] if r["pts"] else None
        rows.append([r["drug"], r["check"], r["n_pts"],
                     "-" if best is None else best["reaction_pt"], "-" if best is None else best["a"],
                     "-" if best is None else _n(best["prr"]), "-" if best is None else _n(best["ic025"]),
                     "-" if best is None else best["label_tag"],
                     *[_n(byc[c][i]["any_strong"]) for c in COHORT_DEFS]])
    L.append(_t(["drug", "expected effect", "PTs seen", "best PT", "a", "PRR", "IC025", "label tag",
                 *[f"strong: {c}" for c in COHORT_DEFS]], rows))
    L.append("\nA known effect can fail to signal against an intra-cohort comparator when it is shared by the "
             "other biologics (e.g. serious infections / TB for every anti-TNF and tocilizumab): the background "
             "already carries the same risk. Infusion-related reactions are a second, data-quality case: the CA "
             "long-history cluster lists infusion reactions under SC drugs (etanercept, adalimumab, secukinumab), "
             "which inflates the comparator; once the cluster is removed (`no_long_history`) the expected "
             "infliximab and rituximab infusion-reaction signals appear.\n")

    L.append("## Boxed Warning recovery check (full cohort)\n")
    L.append(_t(["drug", "boxed concept", "in boxed text", "PTs reported", "reports", "PTs signalling",
                 "recovered", "top PT", "a", "PRR", "IC025", "signalling PTs"], [
        [r["drug"], r["concept"], _n(r["in_boxed_text"]), r["n_pts_reported"], r["n_reports_any_pt"],
         r["n_pts_signal"], _n(r["recovered"]), r["top_pt"] or "-", _n(r["top_pt_a"]), _n(r["top_pt_prr"]),
         _n(r["top_pt_ic025"]), ", ".join(r["signal_pts"]) or "-"] for r in m["boxed_warning_recovery"]]))
    rec = m["boxed_warning_recovery"]
    L.append(f"\nRecovered {sum(r['recovered'] for r in rec)}/{len(rec)} headline Boxed Warning concepts "
             "(Evans or IC025 > 0 on at least one mapped PT).\n")

    L.append("## Top clinical signals per biologic (full cohort, strong, excluding the drug's own indication)\n")
    for d in COHORT:
        b = BIOLOGICS[d]
        rows = [[r["reaction_pt"], r["a"], f"{r['prr']:.2f} ({r['prr_lcl']:.2f}-{r['prr_ucl']:.2f})",
                 f"{r['ror']:.2f} ({r['ror_lcl']:.2f}-{r['ror_ucl']:.2f})", _n(r["chi2_yates"], 1), _n(r["ic025"]),
                 r["label_tag"], r["label_concept"] or "-"] for r in m["top_signals_full"][d]]
        L.append(f"### {d} ({b.biologic_class}; {b.originator_brand})\n")
        L.append(_t(["PT", "a", "PRR (95% CI)", "ROR (95% CI)", "chi2", "IC025", "label", "concept"], rows)
                 if rows else "_No strong clinical signals._")
        L.append("")

    s = m["sensitivity_rituximab"]
    L.append("## Sensitivity: rituximab across cohorts\n")
    L.append("`a / PRR / IC025` per cohort; **bold** = strong signal.\n")
    rows = []
    for r in s["table"]:
        cells = [r["reaction_pt"]]
        for c in COHORT_DEFS:
            x = r[c]
            if x is None:
                cells.append("-")
            else:
                txt = f"{x['a']} / {x['prr']:.1f} / {x['ic025']:.2f}"
                cells.append(f"**{txt}**" if x["strong"] else txt)
        rows.append(cells)
    L.append(_t(["PT", *COHORT_DEFS], rows))
    lost = [r["reaction_pt"] for r in s["table"]
            if r["full"] and r["full"]["strong"] and not (r["autoimmune_only"] and r["autoimmune_only"]["strong"])]
    kept = [r["reaction_pt"] for r in s["table"]
            if r["full"] and r["full"]["strong"] and r["autoimmune_only"] and r["autoimmune_only"]["strong"]]
    gained = [r["reaction_pt"] for r in s["table"]
              if not (r["full"] and r["full"]["strong"]) and r["no_long_history"] and r["no_long_history"]["strong"]]
    L.append(f"\n- Strong in `full` but not in `autoimmune_only` (oncology-driven confounding): {', '.join(lost) or '-'}.")
    L.append(f"- Strong in both (consistent with B-cell depletion itself): {', '.join(kept) or '-'}.")
    L.append(f"- Become strong only after removing the long-history cluster: {', '.join(gained) or '-'}.\n")
    L.append("### Strong-signal overlap with the full cohort (all drugs)\n")
    rows = []
    for d, o in m["sensitivity_comparison_all_drugs"].items():
        for c, x in o.items():
            rows.append([d, c, x["n_full"], x["n_subset"], x["n_shared"], _n(x["jaccard"]),
                         ", ".join(x["lost"][:5]) or "-"])
    L.append(_t(["drug", "cohort", "n full", "n subset", "shared", "Jaccard", "examples lost"], rows))
    L.append("")

    L.append("## Caveats\n")
    L.append("- Intra-cohort comparator: class effects common to all 8 biologics are attenuated; a missing "
             "signal is not evidence of safety.")
    L.append("- The sample is capped per drug-quarter (EDA obs. 12), so the background mix is balanced by design "
             "and does not reflect FAERS-wide volumes.")
    L.append("- Indication-related PTs (e.g. Crohn's disease for infliximab) are kept in the parquet but excluded "
             "from 'reportable' tables; disease-manifestation PTs not mapped to an indication group "
             "(e.g. anal fissure, skin plaque) can still appear and need clinical review.")
    L.append("- `unmatched_review` means the PT text/synonym was not found in the openFDA label sections - it is a "
             "prompt for pharmacist review, not a confirmed unlabelled reaction.")
    L.append("")
    return "\n".join(L)
