"""Tests for the disproportionality engine and FDA label cross-check."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from biovigil.config import DRUG_LABELS_PATH, FAERS_REACTIONS_PATH, FAERS_REPORTS_PATH
from biovigil.pharmacovigilance.signals import (
    LabelIndex,
    annotate,
    classify_pt,
    cohort_reports,
    compute_all_signals,
    compute_cohort_signals,
    disproportionality,
    drug_indication_groups,
    pt_concept,
)

# --------------------------------------------------------------------------- 2x2 math


def test_hand_computed_2x2():
    # a=10, b=90, c=20, d=880 (N=1000)
    r = disproportionality(10, 90, 20, 880).iloc[0]
    assert r["prr"] == pytest.approx(4.5)
    assert r["ror"] == pytest.approx(8800 / 1800)
    se = math.sqrt(1 / 10 - 1 / 100 + 1 / 20 - 1 / 900)
    assert r["prr_lcl"] == pytest.approx(math.exp(math.log(4.5) - 1.959964 * se), rel=1e-5)
    assert r["prr_ucl"] == pytest.approx(math.exp(math.log(4.5) + 1.959964 * se), rel=1e-5)
    se_r = math.sqrt(1 / 10 + 1 / 90 + 1 / 20 + 1 / 880)
    assert r["ror_lcl"] == pytest.approx(math.exp(math.log(8800 / 1800) - 1.959964 * se_r), rel=1e-5)
    # Yates: N(|ad-bc| - N/2)^2 / ((a+b)(c+d)(a+c)(b+d)) = 1000*6500^2 / (100*900*30*970)
    assert r["chi2_yates"] == pytest.approx(1000 * 6500**2 / (100 * 900 * 30 * 970))
    assert r["chi2_yates"] == pytest.approx(16.1321, abs=1e-3)
    # IC: E = 100*30/1000 = 3 -> log2(10.5/3.5) = log2(3)
    assert r["expected"] == pytest.approx(3.0)
    assert r["ic"] == pytest.approx(math.log2(3))
    assert r["ic025"] == pytest.approx(math.log2(3) - 3.3 / math.sqrt(10.5) - 2 * 10.5**-1.5)
    assert r["ic025"] == pytest.approx(0.5078, abs=1e-3)
    assert r["ic975"] == pytest.approx(math.log2(3) + 2.4 / math.sqrt(10.5) - 0.5 * 10.5**-1.5)
    assert bool(r["signal_evans"]) and bool(r["signal_ic"]) and bool(r["signal_strong"])
    assert not bool(r["zero_cell_corrected"])


def test_no_disproportionality_null():
    r = disproportionality(10, 90, 100, 900).iloc[0]
    assert r["prr"] == pytest.approx(1.0) and r["ror"] == pytest.approx(1.0)
    assert r["chi2_yates"] == pytest.approx(0.0)
    assert not bool(r["signal_evans"]) and not bool(r["signal_ic"])


def test_evans_requires_three_cases():
    r = disproportionality(2, 8, 1, 989).iloc[0]
    assert r["prr"] > 2 and not bool(r["signal_evans"])


def test_zero_cell_haldane_correction():
    r = disproportionality(5, 95, 0, 900).iloc[0]
    assert bool(r["zero_cell_corrected"])
    assert np.isfinite(r["prr"]) and np.isfinite(r["ror"]) and np.isfinite(r["prr_ucl"])
    assert r["prr"] == pytest.approx((5.5 / 101) / (0.5 / 901))
    # IC is defined without correction (shrinkage handles a=0 / c=0)
    assert r["ic"] == pytest.approx(math.log2(5.5 / (100 * 5 / 1000 + 0.5)))


def test_vectorized_matches_scalar():
    a, b, c, d = np.array([3, 10]), np.array([97, 90]), np.array([10, 20]), np.array([890, 880])
    v = disproportionality(a, b, c, d)
    for i in range(2):
        s = disproportionality(a[i], b[i], c[i], d[i]).iloc[0]
        assert v.iloc[i]["prr"] == pytest.approx(s["prr"])
        assert v.iloc[i]["ic025"] == pytest.approx(s["ic025"])


# --------------------------------------------------------------------------- cohort table


def _toy():
    reports = pd.DataFrame({
        "safetyreportid": ["1", "2", "3", "4", "5"],
        "target_biologic": ["ADALIMUMAB"] * 3 + ["DUPILUMAB"] * 2,
        "oncology_context": [0, 0, 1, 0, 0],
        "n_target_biologics": [1, 5, 1, 1, 1],
        "indication_group": ["Rheumatoid Arthritis / JIA"] * 3 + ["Atopic Dermatitis / Asthma / Eosinophilic"] * 2,
    })
    reactions = pd.DataFrame({
        "safetyreportid": ["1", "1", "2", "4", "5", "3"],
        "reaction_pt": ["Pneumonia", "Pneumonia", "Pneumonia", "Pneumonia", "Conjunctivitis", "Rash"],
    })
    return reports, reactions


def test_cohort_counts_and_dedup():
    reports, reactions = _toy()
    s = compute_cohort_signals(reports, reactions).set_index(["target_biologic", "reaction_pt"])
    r = s.loc[("ADALIMUMAB", "Pneumonia")]
    # report 1 lists Pneumonia twice -> counted once
    assert (r["a"], r["b"], r["c"], r["d"]) == (2, 1, 1, 1)
    assert (s["a"] + s["b"] + s["c"] + s["d"] == 5).all()
    assert ("DUPILUMAB", "Rash") not in s.index  # only a >= 1 pairs are emitted


def test_sensitivity_cohorts():
    reports, _ = _toy()
    assert set(cohort_reports(reports, "autoimmune_only")["safetyreportid"]) == {"1", "2", "4", "5"}
    assert set(cohort_reports(reports, "no_long_history")["safetyreportid"]) == {"1", "3", "4", "5"}
    with pytest.raises(KeyError):
        cohort_reports(reports, "nope")


# --------------------------------------------------------------------------- PT classification


@pytest.mark.parametrize("pt,cat", [
    ("Drug ineffective", "inefficacy"),
    ("Condition aggravated", "inefficacy"),
    ("Off label use", "product_process"),
    ("Product dose omission issue", "product_process"),
    ("Inappropriate schedule of product administration", "product_process"),
    ("Drug effective for unapproved indication", "product_process"),
    ("Infusion related reaction", "clinical"),
    ("Pneumonia", "clinical"),
    ("Conjunctivitis", "clinical"),
    ("Progressive multifocal leukoencephalopathy", "clinical"),
])
def test_classify_pt(pt, cat):
    assert classify_pt(pt) == cat


def test_indication_like_pts_are_drug_specific():
    reports, reactions = _toy()
    ind = drug_indication_groups(reports)
    sig = compute_cohort_signals(reports, pd.concat([reactions, pd.DataFrame(
        {"safetyreportid": ["1", "5"], "reaction_pt": ["Rheumatoid arthritis", "Rheumatoid arthritis"]})]))
    ann = annotate(sig, LabelIndex({}), ind).set_index(["target_biologic", "reaction_pt"])
    assert bool(ann.loc[("ADALIMUMAB", "Rheumatoid arthritis"), "pt_matches_drug_indication"])
    assert not bool(ann.loc[("DUPILUMAB", "Rheumatoid arthritis"), "pt_matches_drug_indication"])
    assert not bool(ann.loc[("ADALIMUMAB", "Rheumatoid arthritis"), "is_reportable_clinical"])


# --------------------------------------------------------------------------- label matching

FAKE_LABELS = {
    "RITUXIMAB": {
        "boxed_warning": "WARNING: FATAL INFUSION-RELATED REACTIONS, HEPATITIS B VIRUS (HBV) REACTIVATION and "
                         "PROGRESSIVE MULTIFOCAL LEUKOENCEPHALOPATHY resulting in death.",
        "warnings_and_cautions": "Serious infections, including fatal bacterial, fungal and viral infections.",
        "adverse_reactions": "Neutropenia, lymphopenia, nausea.",
    },
    "ADALIMUMAB": {
        "boxed_warning": "SERIOUS INFECTIONS AND MALIGNANCY. Active tuberculosis (TB). Lymphoma. Hepatosplenic "
                         "T-cell lymphoma in adolescents with Crohn's disease or ulcerative colitis.",
        "warnings_and_cautions": "Hypersensitivity reactions including anaphylaxis.",
        "adverse_reactions": "Injection site reactions, upper respiratory infections, headache.",
    },
    "DUPILUMAB": {
        "boxed_warning": None,
        "warnings_and_cautions": "Conjunctivitis and keratitis occurred more frequently.",
        "adverse_reactions": "Injection site reactions, oral herpes, eosinophilia.",
    },
}


@pytest.fixture
def labels():
    return LabelIndex(FAKE_LABELS)


@pytest.mark.parametrize("drug,pt,boxed,warn_or_ar", [
    ("RITUXIMAB", "Infusion related reaction", True, False),
    ("RITUXIMAB", "Hepatitis B reactivation", True, False),
    ("RITUXIMAB", "Progressive multifocal leukoencephalopathy", True, False),
    ("RITUXIMAB", "Pneumonia", False, True),  # serious infections (W&P), not boxed
    ("RITUXIMAB", "Neutropenia", False, True),
    ("ADALIMUMAB", "Latent tuberculosis", True, False),
    ("ADALIMUMAB", "Diffuse large B-cell lymphoma", True, False),
    ("ADALIMUMAB", "Anaphylactic reaction", False, True),
    ("ADALIMUMAB", "Injection site erythema", False, True),
    ("DUPILUMAB", "Conjunctivitis allergic", False, True),
    ("DUPILUMAB", "Oral herpes", False, True),
])
def test_label_matching(labels, drug, pt, boxed, warn_or_ar):
    m = labels.match(drug, pt)
    assert m["label_boxed"] is boxed
    assert (m["label_warnings"] or m["label_ar"]) is warn_or_ar


def test_generic_pts_never_match(labels):
    m = labels.match("RITUXIMAB", "Death")
    assert not (m["label_boxed"] or m["label_warnings"] or m["label_ar"])


def test_ibd_not_matched_to_anti_tnf_boxed(labels):
    # Crohn's appears in the HSTCL population sentence, not as an adverse reaction.
    m = labels.match("ADALIMUMAB", "Colitis")
    assert m["label_concept"] == "ibd" and not m["label_boxed"]


def test_unmatched_and_concepts(labels):
    m = labels.match("DUPILUMAB", "Macular degeneration")
    assert m["label_concept"] is None and not (m["label_boxed"] or m["label_warnings"] or m["label_ar"])
    assert pt_concept("Pulmonary tuberculosis").name == "tuberculosis"
    assert pt_concept("Oral candidiasis").name == "candidiasis"
    assert pt_concept("JC virus infection").name == "pml"
    assert set(labels.boxed_concepts("RITUXIMAB")) >= {"infusion_reaction", "hepatitis_b", "pml"}
    assert labels.boxed_concepts("DUPILUMAB") == []


def test_label_tags_on_annotated_table(labels):
    reports, reactions = _toy()
    reactions = pd.concat([reactions, pd.DataFrame({"safetyreportid": ["1"], "reaction_pt": ["Off label use"]})])
    ann = annotate(compute_cohort_signals(reports, reactions), labels, drug_indication_groups(reports))
    tags = dict(zip(zip(ann["target_biologic"], ann["reaction_pt"]), ann["label_tag"]))
    assert tags[("ADALIMUMAB", "Pneumonia")] == "boxed_warning"  # "SERIOUS INFECTIONS" boxed concept
    assert tags[("DUPILUMAB", "Pneumonia")] == "unmatched_review"
    assert tags[("ADALIMUMAB", "Off label use")] == "not_clinical"
    assert tags[("DUPILUMAB", "Conjunctivitis")] == "warnings_or_ar"
    assert tags[("ADALIMUMAB", "Rash")] == "unmatched_review"


# --------------------------------------------------------------------------- real data (optional)

_HAVE_DATA = FAERS_REPORTS_PATH.exists() and FAERS_REACTIONS_PATH.exists() and DRUG_LABELS_PATH.exists()


@pytest.fixture(scope="module")
def real_signals():
    reports = pd.read_parquet(FAERS_REPORTS_PATH)
    reactions = pd.read_parquet(FAERS_REACTIONS_PATH)
    return reports, compute_all_signals(reports, reactions, LabelIndex.from_path(DRUG_LABELS_PATH))


@pytest.mark.skipif(not _HAVE_DATA, reason="processed data not available")
def test_real_data_margins_and_known_signals(real_signals):
    reports, sig = real_signals
    full = sig[sig["cohort"] == "full"]
    assert (full["n"] == len(reports)).all()
    assert full.duplicated(["target_biologic", "reaction_pt"]).sum() == 0
    def strong(drug, pt, cohort="full"):
        r = sig[(sig["cohort"] == cohort) & (sig["target_biologic"] == drug) & (sig["reaction_pt"] == pt)]
        return bool(len(r)) and bool(r["signal_strong"].iloc[0])
    assert strong("DUPILUMAB", "Conjunctivitis")
    assert strong("RITUXIMAB", "Progressive multifocal leukoencephalopathy")
    assert strong("RITUXIMAB", "Hypogammaglobulinaemia")
    assert strong("INFLIXIMAB", "Infusion related reaction", "no_long_history")
    # oncology confounding: DLBCL signals for rituximab disappear in autoimmune-only
    assert strong("RITUXIMAB", "Diffuse large B-cell lymphoma")
    assert not strong("RITUXIMAB", "Diffuse large B-cell lymphoma", "autoimmune_only")
