"""Reference page: data provenance, safeguards, limitations and responsible use."""

from __future__ import annotations

import streamlit as st

from biovigil.app.shell import DATA, footer, html, page_head

manifest = DATA.manifest

SECTIONS = (
    ("data", "Data"),
    ("triage-model", "Triage model"),
    ("signal-detection", "Signal detection"),
    ("methodological-safeguards", "Methodological safeguards"),
    ("faers-limitations", "FAERS limitations"),
    ("responsible-use-and-ai-disclosure", "Responsible use and AI disclosure"),
)

with st.container(key="page"):
    page_head("Where the data comes from and what it cannot tell you",
              "Data provenance, the methodological safeguards behind every number, the limits of spontaneous "
              "reporting, and how the tool should and should not be used.")

    with st.container(key="methods"):
        nav, content = st.columns([1, 3.6], gap="large")
        with nav:
            links = "".join(f'<li><a href="#{anchor}" target="_self">{name}</a></li>' for anchor, name in SECTIONS)
            html(f'<nav class="bv-toc" aria-label="On this page"><ol>{links}</ol></nav>')
        with content:
            st.markdown(f"""
## Data
- **30,049 deduplicated openFDA FAERS reports** received 2021–2025 for 8 autoimmune biologics
  (adalimumab, infliximab, etanercept, rituximab, tocilizumab, ustekinumab, secukinumab, dupilumab).
- **Systematic block sampling** across **160 drug-quarters** (8 drugs × 20 quarters): each query retrieved up to
  200 reports in 4 evenly spaced blocks, so a sample covers the whole quarter, not its first days. Deduplication
  and assigning each report to one primary biologic make the final counts per drug and quarter vary.
- Queries include **FDA biosimilar suffixes** (e.g. `INFLIXIMAB-DYYB`), since biosimilar-only reports may
  omit the bare generic name.
- **8 official openFDA Drug Labels** (SPL): Boxed Warning, Warnings & Precautions, Adverse Reactions.
- openFDA snapshot {manifest.get('fetch', {}).get('openfda_last_updated', 'n/a')}; one row per
  `safetyreportid` (latest version).

## Triage model
- Target: **severe outcome report** (hospitalization, life-threatening or death).
- **Temporal split**: train 2021–23 (18,322), val 2024 (5,914), test 2025 (5,813), reported once.
- LightGBM on `clinical_core` intake features; early stopping, isotonic calibration and tier
  thresholds all fitted on 2024 val. TreeSHAP explanations, regrouped per clinical feature.

## Signal detection
- Report-level **PRR / ROR (95% CI), Yates chi², IC / IC025** (BCPNN shrinkage) for every
  biologic × MedDRA PT pair; strong = Evans criteria AND IC025 > 0.
- Every PT is cross-checked against the label (Boxed Warning / Warnings or Adverse Reactions / unmatched).
  12 of 15 headline Boxed Warning concepts are recovered.

## Methodological safeguards
1. **Zero target leakage**: preprocessing fitted on train only (enforced by `LeakageError`); reaction PTs
   and expedited-report flags kept out of the triage table.
2. **Protopathic bias**: `cm_anti_infective` excluded (antibiotics often treat the reported infection).
3. **Reporting shortcuts**: `reporter_qualification` and `reporter_country` excluded (+0.026 AUROC
   shortcut).
4. **Rituximab oncology vs autoimmune confounding**: stratified No oncology context (`autoimmune_only`) signal cohort and
   oncology-context feature.
5. **Canadian long-history cluster** (`n_target_biologics >= 4`, ~9.6% of reports): sensitivity AUROC
   0.733 without it; removing it unmasks infliximab / rituximab infusion-reaction signals.
6. **Intra-cohort comparator masking**: shared anti-TNF TB / infection risks are diluted when compared
   against other immunosuppressive biologics.

## FAERS limitations
- Spontaneous reports have **no denominator**: counts reflect reporting behaviour, not incidence.
- A report **does not establish causality**; disproportionality is a hypothesis-generating screen.
- Heavy missingness (age 43%, weight 82%), duplicates across manufacturers, stimulated and
  litigation-driven reporting, and sampling capped per drug-quarter.
- Drug-level base rates reflect this sample, not the population of treated patients.

## Responsible use and AI disclosure
- Intended for **prioritizing pharmacovigilance work queues** and structuring pharmacist review, not for
  diagnosis, prognosis, prescribing or withholding therapy.
- A Low tier never means "safe to ignore"; every report still needs review.
- Vignettes are synthetic teaching cases. Checklists summarize label class warnings and do not replace
  the full prescribing information.
- Built solo with AI coding assistants (Anthropic Claude via Claude Code, and Google Gemini via T3 Code)
  under author direction; every reported number comes from scripts in this repository run on public
  openFDA data.
""")

    footer()
