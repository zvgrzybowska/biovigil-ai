"""Reference numbers and the exportable triage report (no Streamlit import).

A calibrated probability alone ("41%") does not tell a pharmacist what to do
with it. Every figure the triage report shows is therefore paired with a
reference population from the held-out 2025 test set:

* :func:`score_context` - how reports that scored like this one actually turned
  out (observed severe rate with a Wilson 95% interval), where the score sits
  among all 2025 reports, and how it compares with the average report and with
  reports for the same biologic.
* :func:`factor_rows` - TreeSHAP contributions rewritten as plain clinical
  phrases with an odds multiplier (``exp(SHAP)``), which a clinician reads like
  an odds ratio, instead of raw log-odds.
* :func:`report_markdown` / :func:`report_html` - the exportable triage report.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from html import escape
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

#: Number of nearest 2025 reports (by calibrated score) used as the "reports like this" reference.
NEIGHBOURS = 300

#: Checklist priority names, the same on screen and in the export.
PRIORITY_NAMES: dict[str, str] = {"critical": "Resolve first", "important": "Check during this review",
                                  "routine": "Routine"}

#: What each tier means for the review queue.
TIER_ACTION: dict[str, str] = {
    "Low": "Routine review queue",
    "Moderate": "Prioritised pharmacist review",
    "High": "Expedited pharmacist review",
}

_YES_NO_FLAGS: dict[str, str] = {
    "cm_systemic_corticosteroid": "systemic corticosteroid",
    "cm_csdmard_immunosuppressant": "csDMARD / immunosuppressant",
    "cm_jak_inhibitor": "JAK / TYK2 inhibitor",
    "cm_nsaid": "NSAID",
    "cm_ppi": "proton pump inhibitor",
    "cm_anticoagulant_antiplatelet": "anticoagulant / antiplatelet",
    "cm_other_biologic_targeted": "other biologic / targeted agent",
    "cm_antineoplastic": "antineoplastic",
    "cm_anti_infective": "anti-infective",
}


def pct(x: float, nd: int = 0) -> str:
    return f"{x * 100:.{nd}f}%"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


@dataclass(frozen=True)
class ScoreContext:
    probability: float
    tier: str
    #: reports in the 2025 reference window around this score
    n_similar: int
    severe_similar: int
    observed_similar: float
    observed_ci: tuple[float, float]
    score_low: float
    score_high: float
    #: share of 2025 reports that scored lower than this one
    percentile: float
    prevalence: float
    n_test: int
    #: same-biologic 2025 reference
    drug_rate: float
    drug_n: int
    #: tier reference on 2025
    tier_rate: float
    tier_n: int
    tier_share_of_severe: float
    #: how many of the similar-score reports were for the same biologic, and how they turned out
    n_similar_same_drug: int = 0
    severe_similar_same_drug: int = 0

    @property
    def relative_to_average(self) -> float:
        return self.probability / self.prevalence if self.prevalence else float("nan")

    @property
    def per_100(self) -> int:
        return int(round(self.observed_similar * 100))


def score_context(probability: float, tier: str, biologic: str, preds: pd.DataFrame,
                  tier_stats: Mapping[str, Mapping[str, Any]], k: int = NEIGHBOURS) -> ScoreContext:
    """Reference numbers for one calibrated score from the held-out 2025 predictions.

    The "similar reports" are the ``k`` 2025 reports in the same tier whose scores are nearest to this one, so the
    comparison never mixes reports from both sides of a tier cutoff.
    """
    p = float(probability)
    all_scores = preds["p_calibrated"].to_numpy(dtype=float)
    y_all = preds["severe_outcome"].to_numpy(dtype=int)
    in_tier = preds["risk_tier"].to_numpy() == tier
    scores = np.where(in_tier, all_scores, np.inf)
    dist = np.abs(scores - p)
    k = max(1, min(k, int(in_tier.sum())))
    cutoff = np.partition(dist, k - 1)[k - 1]
    window = in_tier & (dist <= cutoff + 1e-12)  # ties at the edge stay in: isotonic scores come in plateaus
    y = y_all
    n_sim = int(window.sum())
    sev_sim = int(y[window].sum())
    drug = preds["target_biologic"] == biologic
    ts = tier_stats[tier]
    return ScoreContext(
        probability=p,
        tier=tier,
        n_similar=n_sim,
        severe_similar=sev_sim,
        observed_similar=sev_sim / n_sim if n_sim else float("nan"),
        observed_ci=wilson(sev_sim, n_sim),
        score_low=float(all_scores[window].min()),
        score_high=float(all_scores[window].max()),
        percentile=float((all_scores < p - 1e-9).mean()),
        prevalence=float(y.mean()),
        n_test=int(len(y)),
        drug_rate=float(preds.loc[drug, "severe_outcome"].mean()) if drug.any() else float("nan"),
        drug_n=int(drug.sum()),
        tier_rate=float(ts["observed_severe_rate"]),
        tier_n=int(ts["n"]),
        tier_share_of_severe=float(ts.get("share_of_all_severe", float("nan"))),
        n_similar_same_drug=int((window & drug.to_numpy()).sum()),
        severe_similar_same_drug=int(y[window & drug.to_numpy()].sum()),
    )


# ---------------------------------------------------------------------------
# Explanation rows
# ---------------------------------------------------------------------------


def _is_missing(v: Any) -> bool:
    return v is None or (isinstance(v, str) and v.startswith("missing")) or (isinstance(v, float) and math.isnan(v))


def factor_phrase(row: Mapping[str, Any]) -> str:
    """One intake fact in plain clinical words, e.g. 'Age 71' or 'No NSAID listed'."""
    f, v = row["feature"], row.get("value")
    if f in _YES_NO_FLAGS:
        name = _YES_NO_FLAGS[f]
        cap = name if name.startswith("cs") else f"{name[0].upper()}{name[1:]}"
        return f"{cap} listed" if int(v or 0) else f"No {name} listed"
    if f == "age_missing":
        return "Age not supplied" if int(v or 0) else "Age was supplied"
    if f == "weight_missing":
        return "Weight not supplied" if int(v or 0) else "Weight was supplied"
    if f == "age_years":
        return "Age not reported (median imputed)" if _is_missing(v) else f"Age {float(v):g}"
    if f == "weight_kg":
        return "Weight not reported (median imputed)" if _is_missing(v) else f"Weight {float(v):g} kg"
    if f == "n_concomitant_drugs":
        n = int(v or 0)
        return "No concomitant drugs" if n == 0 else f"{n} concomitant drug{'s' if n != 1 else ''}"
    if f == "n_target_biologics":
        n = int(v or 1)
        return f"{n} cohort biologic{'s' if n != 1 else ''} listed"
    if f == "is_long_history_cluster":
        return "Long multi-biologic history (4 or more)" if int(v or 0) else "No long multi-biologic history"
    if f == "immunosuppression_burden":
        n = int(v or 0)
        return f"Immunosuppression burden {n} class{'es' if n != 1 else ''}"
    if f == "oncology_context":
        return "Oncology context" if int(v or 0) else "No oncology context"
    if f == "target_biologic":
        return f"{str(v).title()} as the target biologic"
    if f == "biologic_class":
        return f"{v} class"
    if f == "target_route":
        return f"Route {v}" if v and v != "Unknown" else "Route not reported"
    if f == "target_drug_role":
        return f"Biologic reported as {v}"
    if f == "indication_group":
        return f"Indication: {v}"
    if f == "sex":
        return {"F": "Female", "M": "Male"}.get(str(v), "Sex not reported")
    return f"{row.get('label', f)}: {v}"


_SHORT_FLAGS: dict[str, str] = {
    "cm_systemic_corticosteroid": "corticosteroid",
    "cm_csdmard_immunosuppressant": "csDMARD",
    "cm_jak_inhibitor": "JAK inhibitor",
    "cm_nsaid": "NSAID",
    "cm_ppi": "PPI",
    "cm_anticoagulant_antiplatelet": "antithrombotic",
    "cm_other_biologic_targeted": "other biologic",
    "cm_antineoplastic": "antineoplastic",
    "cm_anti_infective": "anti-infective",
}


def factor_short(row: Mapping[str, Any]) -> str:
    """The same fact in a few words, for the one-line summary under the result."""
    f, v = row["feature"], row.get("value")
    if f in _SHORT_FLAGS:
        name = _SHORT_FLAGS[f]
        return (name if name[:2] in ("cs", "JA", "NS", "PP") else name.capitalize()) if int(v or 0) else f"No {name}"
    if f == "age_missing":
        return "Age not supplied" if int(v or 0) else "Age was supplied"
    if f == "weight_missing":
        return "Weight not supplied" if int(v or 0) else "Weight was supplied"
    if f == "age_years":
        return "Age not reported" if _is_missing(v) else f"Age {float(v):g}"
    if f == "weight_kg":
        return "Weight not reported" if _is_missing(v) else f"Weight {float(v):g} kg"
    if f == "target_biologic":
        return str(v).title()
    if f == "indication_group":
        return str(v)
    if f == "is_long_history_cluster":
        return "Long biologic history" if int(v or 0) else "No long biologic history"
    return factor_phrase(row)


def factor_rows(explanation: Mapping[str, Any], top_n: int = 6) -> list[dict[str, Any]]:
    """Largest grouped contributions as phrase + odds multiplier, strongest first."""
    rows = sorted(explanation["all_contributions"], key=lambda r: -abs(r["shap_logodds"]))[:top_n]
    out = []
    for r in rows:
        s = float(r["shap_logodds"])
        out.append({"phrase": factor_phrase(r), "short": factor_short(r), "logodds": s, "odds": math.exp(s),
                    "direction": "up" if s > 0 else "down"})
    return out


def strength(logodds: float) -> str:
    a = abs(float(logodds))
    return "strongly" if a >= 0.35 else "moderately" if a >= 0.15 else "slightly"


def odds_text(odds: float) -> str:
    return f"×{odds:.2f}" if odds < 10 else f"×{odds:.0f}"


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def _patient_lines(patient: Mapping[str, Any], concomitant_labels: Mapping[str, str]) -> list[tuple[str, str]]:
    age = patient.get("age_years")
    wt = patient.get("weight_kg")
    classes = [concomitant_labels[f] for f in concomitant_labels if int(patient.get(f) or 0)]
    return [
        ("Biologic", f"{str(patient['target_biologic']).title()} ({patient.get('target_route')}, "
                     f"{patient.get('target_drug_role')})"),
        ("Indication group", str(patient.get("indication_group"))),
        ("Age / sex", f"{'not reported' if age is None else f'{float(age):g} y'} / "
                      f"{ {'F': 'female', 'M': 'male'}.get(str(patient.get('sex')), 'not reported') }"),
        ("Weight", "not reported" if wt is None else f"{float(wt):g} kg"),
        ("Concomitant drugs", f"{int(patient.get('n_concomitant_drugs') or 0)}"),
        ("Co-medication classes", ", ".join(classes) if classes else "none flagged"),
        ("Cohort biologics listed", f"{int(patient.get('n_target_biologics') or 1)}"),
        ("Oncology context", "yes" if int(patient.get("oncology_context") or 0) else "no"),
    ]


def report_markdown(*, patient: Mapping[str, Any], ctx: ScoreContext, factors: Sequence[Mapping[str, Any]],
                    checklist: Iterable[Any], boxed_headline: str | None, case_label: str,
                    concomitant_labels: Mapping[str, str], model_line: str, snapshot: str,
                    today: date | None = None, checked: Iterable[str] = (), estimate_text: str | None = None,
                    cutoffs_text: str | None = None) -> str:
    """``estimate_text`` and ``cutoffs_text`` carry the app's cutoff-aware formatting (as many decimals as keep the
    estimate and the cutoffs apart), so the export never prints a number that contradicts the tier."""
    today = today or date.today()
    checked = set(checked)
    lo, hi = ctx.observed_ci
    lines = [
        f"# BioVigil AI triage report: {str(patient['target_biologic']).title()}",
        "",
        f"*{case_label}. Generated {today.isoformat()}. openFDA snapshot {snapshot}.*",
        "",
        "## Result",
        "",
        f"- **Model estimate of a severe outcome: {estimate_text or pct(ctx.probability, 1)}**. {ctx.tier} tier: "
        f"{TIER_ACTION[ctx.tier]}." + (f" Tier cutoffs: {cutoffs_text}." if cutoffs_text else ""),
        f"- 2025 reports with similar model scores in the same tier, across the eight biologics: {ctx.severe_similar} "
        f"of {ctx.n_similar} were severe ({pct(ctx.observed_similar)}; 95% CI of this observed rate {pct(lo)} to "
        f"{pct(hi)}; scores {pct(ctx.score_low, 1)} to {pct(ctx.score_high, 1)}; {ctx.n_similar_same_drug} of them "
        f"{str(patient['target_biologic']).title()} reports).",
        f"- All {ctx.tier}-tier 2025 reports: {pct(ctx.tier_rate, 1)} severe (n = {ctx.tier_n:,}).",
        f"- All {str(patient['target_biologic']).title()} 2025 reports: {pct(ctx.drug_rate, 1)} severe "
        f"(n = {ctx.drug_n:,}).",
        f"- All 2025 reports: {pct(ctx.prevalence, 1)} severe (n = {ctx.n_test:,}). The sample was retrieved in "
        "queries of up to 200 FAERS reports per drug and quarter, then deduplicated and assigned to one primary "
        "biologic, so these rates describe the sample, not all treated patients.",
        "",
        "## Report details",
        "",
        *[f"- {k}: {v}" for k, v in _patient_lines(patient, concomitant_labels)],
        "",
        "## Facts that pushed the model score up or down",
        "",
        "TreeSHAP contributions to the raw model score, before calibration; the multiplier applies to the raw model "
        "odds against the average report's baseline. Reporting associations, not causes.",
        "",
        *[f"- {f['phrase']}: {strength(f['logodds'])} {'raises' if f['direction'] == 'up' else 'lowers'} "
          f"(raw odds {odds_text(f['odds'])})" for f in factors],
        "",
    ]
    if boxed_headline:
        lines += ["## FDA boxed warning", "", f"{boxed_headline}.", ""]
    lines += ["## Review checklist", ""]
    for it in checklist:
        box = "[x]" if it.text in checked else "[ ]"
        lines.append(f"- {box} **{PRIORITY_NAMES[it.priority]}**: {it.text} _({it.source})_")
    lines += [
        "",
        "## Model and limits",
        "",
        model_line,
        "",
        "FAERS is a spontaneous-reporting system: the score describes the report, not the patient's prognosis, and "
        "does not establish causality. A Low tier never means safe to ignore. Research and education prototype; "
        "not a diagnostic or bedside prognostic tool.",
        "",
    ]
    return "\n".join(lines)


def report_html(markdown_text: str, title: str) -> str:
    """Minimal printable HTML wrapper (the Markdown is rendered as preformatted-free simple HTML)."""
    body: list[str] = []
    in_list = False
    for raw in markdown_text.splitlines():
        line = escape(raw)
        line = _inline(line)
        if raw.startswith("- "):
            if not in_list:
                body.append("<ul>")
                in_list = True
            body.append(f"<li>{line[2:]}</li>")
            continue
        if in_list:
            body.append("</ul>")
            in_list = False
        if raw.startswith("# "):
            body.append(f"<h1>{line[2:]}</h1>")
        elif raw.startswith("## "):
            body.append(f"<h2>{line[3:]}</h2>")
        elif raw.strip():
            body.append(f"<p>{line}</p>")
    if in_list:
        body.append("</ul>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>
body{{font-family:'Public Sans',system-ui,sans-serif;color:#17212B;max-width:72ch;margin:40px auto;padding:0 24px;line-height:1.5}}
h1{{font-size:1.5rem;border-bottom:2px solid #17212B;padding-bottom:6px}}
h2{{font-size:.95rem;font-variant:small-caps;letter-spacing:.06em;color:#1E3A8A;margin-top:1.6em;border-bottom:1px solid #D9DED6}}
li{{margin:.25em 0}} em{{color:#475569}}
@media print{{body{{margin:0}}}}
</style></head><body>{''.join(body)}</body></html>"""


def _inline(line: str) -> str:
    import re

    line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
    line = re.sub(r"(?<![\w*])\*(.+?)\*(?![\w*])", r"<em>\1</em>", line)
    line = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<em>\1</em>", line)
    line = line.replace("[x]", '<input type="checkbox" checked disabled aria-label="done">')
    return line.replace("[ ]", '<input type="checkbox" disabled aria-label="open">')
