"""Classical disproportionality analysis (PRR / ROR / IC) with FDA label cross-check.

Design
------
* **Unit of analysis**: the report. ``(safetyreportid, reaction_pt)`` pairs are
  de-duplicated so one report counts a PT once.
* **Drug attribution**: each report is attributed to its *primary*
  ``target_biologic`` (the M1 dedup assigns exactly one), so the drug margins
  partition the cohort and a+b+c+d = N for every pair.
* **Comparator**: INTRA-COHORT - the other 7 autoimmune biologics in this
  dataset, *not* all of FAERS. This controls for "being a sick autoimmune
  patient on a biologic" (a strength) but means class-wide effects (e.g. serious
  infections shared by all immunosuppressants) are attenuated, and the
  sampling cap per drug-quarter (EDA obs. 12) shapes the background.

2x2 table for drug D and event E::

                    E      not E
        D           a        b
        other D     c        d

Statistics
----------
* ``PRR = [a/(a+b)] / [c/(c+d)]``; 95% CI ``exp(ln PRR +/- 1.96 sqrt(1/a - 1/(a+b) + 1/c - 1/(c+d)))``.
* ``ROR = (a d) / (b c)``; 95% CI ``exp(ln ROR +/- 1.96 sqrt(1/a + 1/b + 1/c + 1/d))``.
  When any cell is 0, PRR/ROR and their CIs use the Haldane-Anscombe +0.5
  correction on all four cells (``zero_cell_corrected = True``).
* ``chi2``: Pearson chi-squared **with Yates continuity correction** (as in
  Evans et al., 2001): ``N (max(0, |ad - bc| - N/2))^2 / ((a+b)(c+d)(a+c)(b+d))``.
* ``IC`` (BCPNN information component, WHO-UMC shrinkage, Noren et al. 2006/2013):
  ``IC = log2((a + 0.5) / (E + 0.5))`` with ``E = (a+b)(a+c)/N``; credibility
  bounds by the analytical approximation
  ``IC025 = IC - 3.3 (a+0.5)^-1/2 - 2 (a+0.5)^-3/2`` and
  ``IC975 = IC + 2.4 (a+0.5)^-1/2 - 0.5 (a+0.5)^-3/2``.

Signal flags
------------
* ``signal_evans``: ``a >= 3 and PRR >= 2 and chi2 >= 4`` (Evans 2001).
* ``signal_ic``: ``IC025 > 0``.
* ``signal_strong``: both.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from biovigil.config import COHORT, IND_ONC, IND_OTHER, normalize_indication
from biovigil.eda import NON_CLINICAL_PT_HINTS

COMPARATOR_NOTE = (
    "Intra-cohort comparator: each biologic is compared with the other 7 autoimmune biologics in this "
    "BioVigil FAERS sample, not with all of FAERS. Reports are attributed to their primary target_biologic."
)
CHI2_NOTE = "Pearson chi-squared with Yates continuity correction (Evans et al., 2001)."
IC_NOTE = ("IC = log2((a+0.5)/(E+0.5)), E=(a+b)(a+c)/N; IC025 = IC - 3.3(a+0.5)^-0.5 - 2(a+0.5)^-1.5 "
           "(Noren et al. analytical approximation, WHO-UMC shrinkage).")

EVANS_MIN_A = 3
EVANS_MIN_PRR = 2.0
EVANS_MIN_CHI2 = 4.0
Z95 = 1.959963984540054

# ---------------------------------------------------------------------------
# PT classification
# ---------------------------------------------------------------------------

#: Product-quality / medication-process / administrative PTs (extends the EDA list).
PRODUCT_PROCESS_HINTS: tuple[str, ...] = (
    *[h for h in NON_CLINICAL_PT_HINTS if h != "drug ineffective"],
    "medication error", "wrong technique", "wrong drug", "wrong patient", "underdose",
    "accidental exposure", "expired", "prescribed", "insurance", "drug dispensing",
    "dose calculation", "treatment delay", "drug administration error", "circumstance or information",
    "exposure during pregnancy", "maternal exposure", "paternal exposure", "exposure via",
    "transcription", "needle issue", "syringe issue", "illegible", "drug delivery system",
    "no adverse reaction", "adverse event", "drug level", "unevaluable event",
    "inability to afford", "intercepted", "therapy change", "unapproved indication",
    "drug effective for", "extra dose", "overdose", "exposure to",
    "therapy partial", "drug titration",
)
#: Lack-of-effect / disease-course PTs (inefficacy, not drug-induced harm).
INEFFICACY_HINTS: tuple[str, ...] = (
    "drug ineffective", "drug effect decreased", "drug effect less than expected",
    "drug effect incomplete", "therapeutic response decreased", "therapeutic response unexpected",
    "therapeutic product effect", "treatment failure", "loss of therapeutic response",
    "therapy non-responder", "drug resistance", "condition aggravated", "disease progression",
    "disease recurrence", "disease complication", "therapeutic response shortened",
    "drug effect delayed", "primary treatment failure", "secondary treatment failure",
    "inadequate response", "drug tolerance",
)
#: Clinical PTs that would otherwise be caught by a broad hint ("dose" in "overdose" is fine).
CLINICAL_OVERRIDES: tuple[str, ...] = ("infusion related reaction",)

PT_CATEGORIES = ("clinical", "product_process", "inefficacy")


def _norm_pt(pt: str) -> str:
    return re.sub(r"\s+", " ", str(pt).replace("^", "'").lower()).strip()


def classify_pt(pt: str) -> str:
    """Return ``clinical``, ``product_process`` or ``inefficacy`` for a MedDRA PT."""
    t = _norm_pt(pt)
    if any(o in t for o in CLINICAL_OVERRIDES):
        return "clinical"
    if any(h in t for h in INEFFICACY_HINTS):
        return "inefficacy"
    if any(h in t for h in PRODUCT_PROCESS_HINTS):
        return "product_process"
    return "clinical"


def drug_indication_groups(reports: pd.DataFrame, min_share: float = 0.05) -> dict[str, set[str]]:
    """Indication groups (excluding Other/Oncology) that make up >= min_share of a drug's reports."""
    out: dict[str, set[str]] = {}
    for drug, g in reports.groupby("target_biologic"):
        share = g["indication_group"].value_counts(normalize=True)
        out[drug] = {k for k, v in share.items() if v >= min_share and k not in (IND_OTHER, IND_ONC)}
    return out


def pt_indication_group(pt: str) -> str | None:
    """Map a reaction PT onto an indication group when it names an autoimmune disease."""
    g = normalize_indication(str(pt).replace("^", "'"))
    return None if g in (IND_OTHER, IND_ONC) else g


# ---------------------------------------------------------------------------
# 2x2 statistics
# ---------------------------------------------------------------------------


def disproportionality(a: Any, b: Any, c: Any, d: Any) -> pd.DataFrame:
    """Vectorized PRR / ROR / chi2 / IC for 2x2 cell counts (scalars or arrays)."""
    a, b, c, d = (np.atleast_1d(np.asarray(x, dtype=float)) for x in (a, b, c, d))
    n = a + b + c + d
    zero = (a == 0) | (b == 0) | (c == 0) | (d == 0)
    ac, bc_, cc, dc = (np.where(zero, x + 0.5, x) for x in (a, b, c, d))

    with np.errstate(divide="ignore", invalid="ignore"):
        prr = (ac / (ac + bc_)) / (cc / (cc + dc))
        se_prr = np.sqrt(1 / ac - 1 / (ac + bc_) + 1 / cc - 1 / (cc + dc))
        ror = (ac * dc) / (bc_ * cc)
        se_ror = np.sqrt(1 / ac + 1 / bc_ + 1 / cc + 1 / dc)
        num = np.maximum(0.0, np.abs(a * d - b * c) - n / 2)
        den = (a + b) * (c + d) * (a + c) * (b + d)
        chi2 = np.where(den > 0, n * num**2 / den, 0.0)
        expected = (a + b) * (a + c) / n
        ic = np.log2((a + 0.5) / (expected + 0.5))
        ic025 = ic - 3.3 * (a + 0.5) ** -0.5 - 2.0 * (a + 0.5) ** -1.5
        ic975 = ic + 2.4 * (a + 0.5) ** -0.5 - 0.5 * (a + 0.5) ** -1.5

    out = pd.DataFrame({
        "a": a.astype(int), "b": b.astype(int), "c": c.astype(int), "d": d.astype(int), "n": n.astype(int),
        "expected": expected,
        "prr": prr, "prr_lcl": np.exp(np.log(prr) - Z95 * se_prr), "prr_ucl": np.exp(np.log(prr) + Z95 * se_prr),
        "ror": ror, "ror_lcl": np.exp(np.log(ror) - Z95 * se_ror), "ror_ucl": np.exp(np.log(ror) + Z95 * se_ror),
        "chi2_yates": chi2, "ic": ic, "ic025": ic025, "ic975": ic975,
        "zero_cell_corrected": zero,
    })
    out["signal_evans"] = (out["a"] >= EVANS_MIN_A) & (out["prr"] >= EVANS_MIN_PRR) & (out["chi2_yates"] >= EVANS_MIN_CHI2)
    out["signal_ic"] = out["ic025"] > 0
    out["signal_strong"] = out["signal_evans"] & out["signal_ic"]
    return out


def compute_cohort_signals(reports: pd.DataFrame, reactions: pd.DataFrame, cohort: str = "full",
                           drugs: Iterable[str] = COHORT) -> pd.DataFrame:
    """All (drug, PT) pairs with a >= 1 in the given report subset."""
    rep = reports[["safetyreportid", "target_biologic"]].drop_duplicates("safetyreportid")
    rx = (reactions[["safetyreportid", "reaction_pt"]].dropna()
          .drop_duplicates(["safetyreportid", "reaction_pt"]))
    rx = rx.merge(rep, on="safetyreportid", how="inner")
    n_total = len(rep)
    n_drug = rep["target_biologic"].value_counts()
    n_pt = rx.groupby("reaction_pt")["safetyreportid"].nunique()
    pairs = rx.groupby(["target_biologic", "reaction_pt"])["safetyreportid"].nunique().rename("a").reset_index()
    pairs = pairs[pairs["target_biologic"].isin(list(drugs))]
    a = pairs["a"].to_numpy()
    nd = pairs["target_biologic"].map(n_drug).to_numpy()
    ne = pairs["reaction_pt"].map(n_pt).to_numpy()
    b = nd - a
    c = ne - a
    d = n_total - a - b - c
    stats = disproportionality(a, b, c, d)
    out = pd.concat([pairs[["target_biologic", "reaction_pt"]].reset_index(drop=True), stats], axis=1)
    out.insert(0, "cohort", cohort)
    out["n_reports_drug"] = nd
    out["n_reports_pt"] = ne
    out["n_reports_cohort"] = n_total
    return out


# ---------------------------------------------------------------------------
# FDA label cross-check
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LabelConcept:
    name: str
    pt_pattern: str  # regex on normalized PT
    label_pattern: str  # regex on normalized label text
    #: label sections this concept may match (IBD is mentioned in anti-TNF boxed
    #: warnings only as the HSTCL population, not as an adverse reaction).
    sections: tuple[str, ...] = ("boxed_warning", "warnings_and_cautions", "adverse_reactions")


#: Synonym / stem concepts linking MedDRA PTs to label prose. Order matters:
#: the first concept whose PT pattern matches is used (specific before generic).
LABEL_CONCEPTS: tuple[LabelConcept, ...] = (
    LabelConcept("tuberculosis", r"tubercul|\btb\b|mycobacter", r"tubercul|\btb\b"),
    LabelConcept("pml", r"progressive multifocal|\bpml\b|jc virus|john cunningham",
                 r"progressive multifocal leukoencephalopathy|\bpml\b"),
    LabelConcept("hepatitis_b", r"hepatitis b|\bhbv\b", r"hepatitis b|\bhbv\b"),
    LabelConcept("infusion_reaction", r"infusion related|infusion reaction|infusion site|cytokine release",
                 r"infusion[ -]?related reaction|infusion reaction|infusion[ -]?related"),
    LabelConcept("injection_site", r"injection site", r"injection site"),
    LabelConcept("hypersensitivity", r"hypersensitivity|anaphyla|angioedema|serum sickness",
                 r"hypersensitivity|anaphyla|angioedema"),
    LabelConcept("conjunctivitis_keratitis",
                 r"conjunctivitis|keratitis|blepharitis|eye pruritus|dry eye|ocular hyperaemia|eye irritation",
                 r"conjunctivitis|keratitis"),
    LabelConcept("candidiasis", r"candid|thrush|oral fungal|fungal infection", r"candid"),
    LabelConcept("malignancy",
                 r"lymphoma|malignan|neoplasm|cancer|carcinoma|leuka?emia|melanoma|sarcoma|myeloma",
                 r"lymphoma|malignan|cancer|neoplasm"),
    LabelConcept("ibd", r"crohn|colitis|inflammatory bowel", r"inflammatory bowel|crohn|colitis",
                 ("warnings_and_cautions", "adverse_reactions")),
    LabelConcept("gi_perforation", r"perforation|diverticulitis", r"perforation"),
    LabelConcept("herpes_zoster", r"herpes|zoster|varicella", r"herpes|zoster"),
    LabelConcept("serious_infection",
                 r"infection|sepsis|septic|pneumonia|cellulitis|abscess|bacteraemia|influenza|covid|"
                 r"opportunistic|listeri|histoplasm|pneumocystis|aspergill|cytomegalovirus|bronchitis|"
                 r"nasopharyngitis|sinusitis|pharyngitis|infective",
                 r"serious infections?|sepsis|pneumonia|opportunistic|\binfections\b"),
    LabelConcept("hepatotoxicity",
                 r"hepatotox|hepatic (failure|enzyme|function)|liver (injury|disorder|function)|"
                 r"transaminase|alanine aminotransferase|aspartate aminotransferase|hyperbilirubin|jaundice|"
                 r"drug induced liver",
                 r"hepatotoxicity|hepatic|liver|transaminase"),
    LabelConcept("cytopenia",
                 r"neutropeni|thrombocytopeni|leukopeni|pancytopeni|agranulocyt|lymphopeni|"
                 r"neutrophil count decreased|platelet count decreased|white blood cell count decreased|"
                 r"^anaemia$|cytopeni",
                 r"neutropeni|thrombocytopeni|cytopeni|leukopeni|pancytopeni|lymphopeni"),
    LabelConcept("hypogammaglobulinaemia", r"hypogammaglobulin|immunoglobulins decreased|blood immunoglobulin",
                 r"hypogammaglobulin|immunoglobulin"),
    LabelConcept("lipids", r"lipid|cholesterol|triglycerid|hyperlipid", r"lipid|cholesterol"),
    LabelConcept("demyelination", r"demyelinat|multiple sclerosis|optic neuritis|guillain|transverse myelitis",
                 r"demyelinat"),
    LabelConcept("heart_failure", r"cardiac failure|heart failure", r"heart failure"),
    LabelConcept("lupus_like", r"lupus", r"lupus"),
    LabelConcept("mucocutaneous", r"stevens|toxic epidermal|pemphig|mucocutaneous|bullous|lichenoid",
                 r"mucocutaneous|stevens|toxic epidermal"),
    LabelConcept("tumour_lysis", r"tumou?r lysis", r"tumou?r lysis"),
    LabelConcept("cardiac_arrhythmia",
                 r"arrhythmi|atrial fibrillation|ventricular|cardiac arrest|angina|myocardial infarction",
                 r"arrhythmi|angina|myocardial infarction|ventricular fibrillation"),
    LabelConcept("renal", r"renal failure|acute kidney|renal impairment|kidney injury", r"renal|kidney"),
    LabelConcept("bowel_obstruction", r"(bowel|intestinal|small intestinal) obstruction|ileus",
                 r"bowel obstruction|obstruction"),
    LabelConcept("psoriasis", r"psoria", r"psoria"),
    LabelConcept("eczema", r"eczema|eczematous|dermatitis atopic", r"eczema"),
    LabelConcept("eosinophilia", r"eosinophil|churg|polyangiitis", r"eosinophil"),
    LabelConcept("arthralgia", r"arthralgia|joint pain", r"arthralgia"),
    LabelConcept("vaccine", r"vaccin", r"vaccin"),
)
LABEL_SECTIONS = ("boxed_warning", "warnings_and_cautions", "adverse_reactions")
#: Non-specific PTs that must never be "label matched" by exact phrase
#: (every boxed warning mentions death; "adverse reaction" is a section title).
GENERIC_PTS: frozenset[str] = frozenset({
    "death", "adverse reaction", "adverse drug reaction", "illness", "necrosis", "pain", "malaise",
    "fatigue", "hospitalisation", "infection", "disease", "general physical health deterioration",
    "inflammation", "sudden death", "condition aggravated",
})
LABEL_TAGS = ("boxed_warning", "warnings_or_ar", "unmatched_review", "not_clinical")


def _norm_text(text: str | None) -> str:
    t = (text or "").lower().replace("^", "'")
    t = re.sub(r"[-‐-―]", " ", t)
    return re.sub(r"\s+", " ", t)


#: Label text is normalized (hyphens -> spaces) before matching, so patterns use spaces.
_COMPILED_CONCEPTS = tuple((c, re.compile(c.pt_pattern), re.compile(c.label_pattern)) for c in LABEL_CONCEPTS)


def pt_concept(pt: str) -> LabelConcept | None:
    t = _norm_text(pt)
    for c, ptre, _ in _COMPILED_CONCEPTS:
        if ptre.search(t):
            return c
    return None


def _phrase_regex(pt: str) -> re.Pattern[str]:
    t = _norm_text(pt)
    return re.compile(r"\b" + re.escape(t) + r"(s|es)?\b")


class LabelIndex:
    """Normalized label sections for the 8 biologics, with PT matching."""

    def __init__(self, labels: dict[str, dict[str, Any]]):
        self.sections = {drug: {s: _norm_text(lab.get(s)) for s in LABEL_SECTIONS}
                         for drug, lab in labels.items()}
        self.meta = {drug: {k: lab.get(k) for k in ("selected_brand", "set_id", "effective_time")}
                     for drug, lab in labels.items()}
        self._cache: dict[tuple[str, str], dict[str, Any]] = {}

    @classmethod
    def from_path(cls, path: str | Path) -> "LabelIndex":
        return cls(json.loads(Path(path).read_text()))

    def match(self, drug: str, pt: str) -> dict[str, Any]:
        key = (drug, pt)
        if key in self._cache:
            return self._cache[key]
        secs = self.sections.get(drug)
        res = {"label_concept": None, "label_boxed": False, "label_warnings": False, "label_ar": False,
               "label_match_method": None}
        if secs is not None:
            concept = pt_concept(pt)
            phrase = None if _norm_text(pt) in GENERIC_PTS else _phrase_regex(pt)
            concept_re = next((lre for c, _, lre in _COMPILED_CONCEPTS if concept is not None and c.name == concept.name), None)
            hits = {}
            method = None
            for s in LABEL_SECTIONS:
                if concept is not None and s not in concept.sections:
                    hits[s] = False
                    continue
                hit = bool(phrase is not None and phrase.search(secs[s]))
                if hit:
                    method = method or "exact_phrase"
                elif concept_re is not None and concept_re.search(secs[s]):
                    hit = True
                    method = method or "concept"
                hits[s] = hit
            res.update(label_concept=concept.name if concept else None, label_boxed=hits["boxed_warning"],
                       label_warnings=hits["warnings_and_cautions"], label_ar=hits["adverse_reactions"],
                       label_match_method=method)
        self._cache[key] = res
        return res

    def boxed_concepts(self, drug: str) -> list[str]:
        txt = self.sections.get(drug, {}).get("boxed_warning", "")
        return [c.name for c, _, lre in _COMPILED_CONCEPTS
                if txt and "boxed_warning" in c.sections and lre.search(txt)]


def label_tag(row: dict[str, Any] | pd.Series, category: str) -> str:
    if category != "clinical":
        return "not_clinical"
    if row["label_boxed"]:
        return "boxed_warning"
    if row["label_warnings"] or row["label_ar"]:
        return "warnings_or_ar"
    return "unmatched_review"


def annotate(signals: pd.DataFrame, labels: LabelIndex, indication_groups: dict[str, set[str]]) -> pd.DataFrame:
    out = signals.copy()
    uniq = out["reaction_pt"].drop_duplicates()
    cat = dict(zip(uniq, uniq.map(classify_pt)))
    ind = dict(zip(uniq, uniq.map(pt_indication_group)))
    out["pt_category"] = out["reaction_pt"].map(cat)
    out["pt_indication_group"] = out["reaction_pt"].map(ind)
    out["pt_matches_drug_indication"] = [
        g is not None and g in indication_groups.get(d, set())
        for d, g in zip(out["target_biologic"], out["pt_indication_group"])]
    m = pd.DataFrame([labels.match(d, p) for d, p in zip(out["target_biologic"], out["reaction_pt"])],
                     index=out.index)
    out = pd.concat([out, m], axis=1)
    out["label_tag"] = [label_tag(r, c) for r, c in zip(m.to_dict("records"), out["pt_category"])]
    out["is_clinical"] = out["pt_category"].eq("clinical")
    # Clinical PT that is not just the treated disease itself (confounding by indication).
    out["is_reportable_clinical"] = out["is_clinical"] & ~out["pt_matches_drug_indication"]
    return out


# ---------------------------------------------------------------------------
# Cohorts
# ---------------------------------------------------------------------------

COHORT_DEFS: dict[str, str] = {
    "full": "All reports",
    "autoimmune_only": "oncology_context == 0 (controls rituximab oncology confounding)",
    "no_long_history": "n_target_biologics < 4 (removes the CA multi-biologic long-history cluster)",
}


def cohort_reports(reports: pd.DataFrame, cohort: str) -> pd.DataFrame:
    if cohort == "full":
        return reports
    if cohort == "autoimmune_only":
        return reports[reports["oncology_context"] == 0]
    if cohort == "no_long_history":
        return reports[reports["n_target_biologics"] < 4]
    raise KeyError(cohort)


def compute_all_signals(reports: pd.DataFrame, reactions: pd.DataFrame, labels: LabelIndex,
                        cohorts: Iterable[str] = tuple(COHORT_DEFS)) -> pd.DataFrame:
    ind = drug_indication_groups(reports)
    frames = []
    for c in cohorts:
        rep = cohort_reports(reports, c)
        rx = reactions[reactions["safetyreportid"].isin(set(rep["safetyreportid"]))]
        frames.append(compute_cohort_signals(rep, rx, cohort=c))
    sig = pd.concat(frames, ignore_index=True)
    sig = annotate(sig, labels, ind)
    return sig.sort_values(["cohort", "target_biologic", "signal_strong", "ic025"],
                           ascending=[True, True, False, False]).reset_index(drop=True)
