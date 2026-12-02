# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary:** clinical pharmacists and physicians doing pharmacovigilance work on autoimmune biologics. They read an incoming adverse-event report and decide how fast it needs expert review and what to check first.
- **Secondary:** the *AI for Medicine* hackathon jury. They open the app cold and must understand within seconds what it is for, how to use it, and what the numbers mean, without a walkthrough.

## Product Purpose

BioVigil AI helps a pharmacist triage incoming FAERS adverse-event reports for 8 autoimmune biologics. From intake-time facts only (drug, indication, age, sex, weight, co-medication), it estimates how likely the report is to describe a severe outcome (hospitalization, life-threatening event or death), places it in a Low / Moderate / High review tier, explains the score, and builds a label-based review checklist. A second module screens disproportionality safety signals (PRR / ROR / IC) against the FDA label.

The triage report is the product's main job. Signals, model evaluation, data and methods support it and must not compete with it.

Success: a pharmacist can enter a report, read a result whose numbers they can act on and defend, and take away an exportable triage report. A juror can tell what the tool does and why its numbers are trustworthy.

## Positioning

Leak-free, temporally validated severe-outcome triage on public openFDA data: trained 2021-2023, calibrated and tiered on 2024, reported once on unseen 2025 reports. Calibrated probabilities are checked against observed outcome rates per tier, and every explanation is a reporting association, never a causal claim.

## Operating Context

- Used at a desk while processing a queue of spontaneous reports; a report is entered field by field from the intake form or one of four synthetic teaching vignettes.
- Output is read on screen and exported as a triage report (Markdown / printable HTML) for the case file or a presentation.
- Runs locally: `uv run streamlit run app.py` (http://localhost:8501). Offline after setup; no API keys.

## Capabilities and Constraints

- Stack: Streamlit (>= 1.67) + Plotly + custom HTML/CSS injected through `st.markdown`. LightGBM + TreeSHAP model bundle in `models/`. Stays on Streamlit. Fonts are self-hosted in `static/fonts/` (served by Streamlit's static serving), so the app needs no network after setup.
- Interface language: English. MedDRA terms and FDA label quotes are verbatim.
- Model inputs (`clinical_core`): biologic, route, drug role, indication group, oncology context, age, sex, weight, concomitant drug count, cohort biologics listed, 8 concomitant class flags.
- Tier cutoffs: Low < 22.5%, Moderate 22.5-36.2%, High >= 36.2% (fitted on 2024 validation).
- Held-out 2025 test: AUROC 0.787, AUPRC 0.656, Brier 0.164, ECE 0.022; Moderate+High flags 54% of reports and catches 81% of severe ones; High tier PPV 0.59.
- Intended use: prioritizing pharmacovigilance work queues and structuring review. Not diagnostic, not bedside prognosis, no causal or incidence claims. A Low tier never means "safe to ignore".

## Brand Commitments

- Name: BioVigil AI. Logo and icon in `assets/biovigil_logo.png`, `assets/biovigil_icon.png` (cobalt and cyan mark).
- Voice: plain clinical English, precise, no hype; every figure states what it was measured on.

## Evidence on Hand

- Real artifacts: `models/model_metadata.json`, `models/test_predictions.parquet`, `reports/modeling_metrics.json`, `reports/signals_metrics.json`, `reports/eda_metrics.json`, `data/processed/` (30,049 deduplicated FAERS reports 2021-2025, 8 FDA SPL labels).
- Four synthetic vignettes in `src/biovigil/app/presets.py`; they must stay labelled synthetic.
- No real patients, customers, testimonials or clinical validation exist; never imply any.

## Product Principles

1. Triage first: the report panel is the product; everything else is supporting evidence one step away.
2. Every number answers "compared with what?": a rate, its reference population and its source.
3. Honest uncertainty: calibrated probabilities with observed outcome rates, associations not causes, limits stated where the number is shown.
4. Explain the job before asking for input: purpose and next step are visible without reading documentation.
5. Clinical calm: precise, legible, no alarmism; colour carries tier and state meaning only.

## Accessibility & Inclusion

WCAG 2.1 AA contrast; tier meaning never carried by colour alone; keyboard-operable controls; respects reduced motion.
