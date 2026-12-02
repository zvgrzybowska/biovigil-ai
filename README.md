# BioVigil AI

**Clinical Pharmacist Triage & Pharmacovigilance Signal Monitor for autoimmune biologics**

**Live demo:** https://biovigil-ai.streamlit.app/ (no install needed; the first load can take a minute while the app wakes up)

BioVigil AI is an open-source project for the *AI for Medicine* student hackathon. It uses only free,
public openFDA data (FAERS adverse event reports and FDA SPL drug labels) to help clinical pharmacists:

1. **Triage** incoming adverse-event reports. The goal is to estimate, from intake-time information
   only, how likely a report is to involve a *severe outcome* (hospitalization, life-threatening event
   or death).
2. **Monitor pharmacovigilance signals**, using disproportionality statistics (PRR / ROR / IC) of
   MedDRA reaction terms across the cohort, with the official label warnings as reference.

Everything is free, runs locally and is reproducible. There are no paid APIs and no API keys.

> **Disclaimer.** This is a research and education project. FAERS is a spontaneous-reporting system:
> report counts reflect reporting behaviour, not incidence, and a report does not prove that a drug
> caused an event. Nothing here is medical advice or a validated clinical tool.

## Clinical scope

The cohort is 8 major biologics used in autoimmune and inflammatory disease:

| Biologic | Class | Primary route | Originator (examples of biosimilars) |
|---|---|---|---|
| ADALIMUMAB | Anti-TNF mAb | SC | Humira (Amjevita, Hyrimoz, Hadlima, Yuflyma, ...) |
| INFLIXIMAB | Anti-TNF chimeric mAb | IV/SC | Remicade (Inflectra, Renflexis, Avsola, Zymfentra) |
| ETANERCEPT | TNF receptor-Fc fusion | SC | Enbrel (Erelzi, Eticovo) |
| RITUXIMAB | Anti-CD20 | IV/SC | Rituxan (Truxima, Ruxience, Riabni) |
| TOCILIZUMAB | Anti-IL-6R | IV/SC | Actemra (Tofidence, Tyenne, Avtozma) |
| USTEKINUMAB | Anti-IL-12/23 p40 | SC/IV | Stelara (Wezlana, Selarsdi, Pyzchiva, ...) |
| SECUKINUMAB | Anti-IL-17A | SC | Cosentyx |
| DUPILUMAB | Anti-IL-4Rα | SC | Dupixent |

Curated pharmacy dictionaries in [`src/biovigil/config.py`](src/biovigil/config.py) flag these
concomitant drug classes:

- systemic corticosteroids (topical, inhaled and nasal routes excluded)
- csDMARDs and immunosuppressants
- JAK/TYK2 inhibitors
- NSAIDs
- PPIs
- anticoagulants and antiplatelets
- systemic anti-infectives (antibiotics, anti-TB drugs, antivirals, antifungals)
- other biologics and targeted immunomodulators
- antineoplastics

From these flags the pipeline derives an **immunosuppression burden** score: the number of
immunosuppressive classes present.

Free-text indications (MedDRA PTs) are normalized into 8 groups:

- Rheumatoid Arthritis / JIA
- Psoriasis / Psoriatic Arthritis
- IBD (Crohn's / UC)
- Atopic Dermatitis / Asthma / Eosinophilic
- Ankylosing Spondylitis / Axial SpA
- Vasculitis / SLE / Autoimmune Cytopenias
- Oncology / Lymphoma
- Other / Unknown

The Oncology / Lymphoma group is checked first because it is the key confounder for rituximab.

## Launch the web app

```bash
uv sync
uv run streamlit run app.py      # opens http://localhost:8501
```

The app reads the committed pipeline artifacts (`models/`, `data/processed/`, `reports/`), so it runs
offline without re-fetching or re-training. If they are missing, run `scripts/fetch_data.py`,
`scripts/train_models.py` and `scripts/compute_signals.py` first.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/) (it downloads Python 3.12 automatically).

```bash
cd biovigil-ai
uv sync                       # creates .venv (Python 3.12) and installs the package in editable mode
uv run pytest                 # unit tests (offline, no network)
```

macOS note: LightGBM, which later milestones use, needs the OpenMP runtime: `brew install libomp`.
Milestone 1 does not import LightGBM.

## Running Milestone 1

```bash
# 1. Fetch FAERS (8 drugs x 20 quarters = 160 slices) + SPL labels, then build the processed dataset.
uv run python scripts/fetch_data.py --per-quarter-limit 200

# 2. Exploratory data analysis -> reports/eda_summary.md and reports/eda_metrics.json
uv run python scripts/run_eda.py
```

`fetch_data.py` options:

| Option | Default | Meaning |
|---|---|---|
| `--per-quarter-limit N` | 250 | reports per drug-quarter slice (1-1000) |
| `--years 2021-2025` | 2021-2025 | years to fetch (`2021-2023`, `2024,2025`, ...) |
| `--drugs A,B` | all 8 | subset of the cohort |
| `--blocks-per-slice K` | 4 | evenly spaced blocks per slice (see *Sampling design*) |
| `--min-interval S` | 1.75 | seconds between requests (≤ ~34 req/min) |
| `--force-refresh` | off | ignore the raw cache and re-download |
| `--skip-labels` | off | do not fetch SPL labels |

The fetch can be resumed. Every slice is cached in `data/raw/faers/<DRUG>/<YEAR>Q<q>.json.gz`, so
an interrupted run continues where it stopped. With the defaults, a full run makes about 650
requests and takes about 20-25 minutes. This stays within openFDA's no-key limits of 240
requests/min and 1,000 requests/day per IP.

### Outputs

| Path | Content |
|---|---|
| `data/processed/faers_reports.parquet` | 1 row per unique `safetyreportid`: baseline features + outcome labels |
| `data/processed/faers_reactions.parquet` | `safetyreportid, receive_year, target_biologic, severe_outcome, reaction_pt` (for Module 2 PRR/ROR/IC) |
| `data/processed/drug_labels.json` | boxed warning, warnings & precautions, indications, adverse reactions, brand names per biologic |
| `data/processed/dataset_manifest.json` | fetch timestamp, parameters, per-slice totals, row/year counts, prevalence, SHA-256 checksums |
| `reports/eda_summary.md`, `reports/eda_metrics.json` | EDA tables and pharmacovigilance observations |

## Data pipeline design

**Query.** Each slice filters on `patient.drug.openfda.generic_name.exact:"<DRUG>"` and
`receivedate:[start TO end]` for one calendar quarter. The query also ORs in the FDA biosimilar
suffixed names (for example `INFLIXIMAB-DYYB`). Without them it would miss biosimilar-only reports:
openFDA's harmonized `generic_name` for an Inflectra report can list only `INFLIXIMAB-DYYB`.

**Sampling design.** openFDA returns matches in ascending `receivedate` order. Taking the first 200
results would therefore cover only the first 3-7 days of each quarter. Each slice is instead drawn
as *K* contiguous blocks at evenly spaced offsets (0, ¼, ½ and ¾ of the slice's total). This is
deterministic systematic sampling, so slices cover the whole quarter. The per-slice population
totals are stored in the manifest, so you can recover sampling fractions and reweight.

**Deduplication.** The pipeline keeps one row per `safetyreportid`: the highest
`safetyreportversion`, compared as an integer. A report can match several cohort biologics, for
example after a switch or when it lists previously failed biologics. Such a report stays **one
row**, and its primary `target_biologic` is chosen in this order:

1. strongest reported role (suspect > interacting > concomitant)
2. the slice that returned it
3. first listed

`n_target_biologics` and `target_biologics_all` record the dual exposure. No `safetyreportid` can
appear in more than one train/val/test split.

**Leakage guard.** Reaction terms live **only** in `faers_reactions.parquet`. The triage table also
excludes outcome-derived administrative fields such as `fulfillexpeditecriteria`, which is set
*because* a case is serious. `config.BASELINE_FEATURE_COLUMNS`, `OUTCOME_COLUMNS` and `LEAKY_FIELDS`
define the contract, and the tests enforce it.

**Other normalizations:**

- **Age:** `patientonsetage` is converted with `patientonsetageunit` (decade ×10, year, month /12,
  week /52.1775, day /365.25, hour /8766). Ages outside 0-115 years become NaN.
- **Weight:** values outside 0.5-350 kg become NaN.
- **Case variants:** variants such as "PSORIASIS" and "Psoriasis" are merged.

**Temporal split:** train 2021-2023, validation 2024, test 2025, by FDA receive date.

## Current state

- ✅ **Milestone 1:** resilient openFDA client, stratified FAERS and label ingestion,
  leak-free preprocessing, EDA report, unit tests.
- ✅ **Milestone 2:** leak-free severe-outcome triage model and classical
  disproportionality engine (see below).
- ✅ **Milestone 4 (this release):** Streamlit + Plotly triage app for pharmacists (see below).

### Milestone 2 at a glance

```bash
uv run python scripts/train_models.py    # ~35 s: models/, reports/modeling_summary.md
uv run python scripts/compute_signals.py # ~10 s: data/processed/pv_signals.parquet, reports/signals_summary.md
uv run pytest                            # 197 tests (incl. M4 app tests)
```

**Triage model (Part A).** Primary model is LightGBM on `clinical_core`: intake-time patient and regimen
features only. Excluded by design: `cm_anti_infective` (protopathic bias), reporter qualification/country
(reporting shortcuts), calendar time, leaky fields and outcomes. The preprocessor raises `LeakageError` if
it is fit on anything other than `train` 2021-2023. Early stopping, calibration (chosen by 5-fold CV
inside val) and tier thresholds use `val` 2024. Held-out `test` 2025 results:

| model | test AUROC | AUPRC | Brier | ECE |
|---|---|---|---|---|
| LR, drug only | 0.637 | 0.408 | 0.204 | 0.032 |
| LR, clinical_core | 0.759 | 0.613 | 0.174 | 0.031 |
| HistGB, clinical_core | 0.786 | 0.659 | 0.165 | 0.021 |
| **LightGBM, clinical_core (isotonic)** | **0.787** | **0.656** | **0.164** | **0.022** |

Risk tiers on test: Moderate+High catches 81% of severe reports (flag rate 54%); the High tier has
PPV 0.59. Ablations: adding reporter/country adds +0.026 AUROC (a shortcut, so excluded); adding
anti-infectives adds +0.001 AUROC and +0.024 AUPRC. AUROC is 0.733 once the long-history cluster is
excluded. `biovigil.models.explain.explain_patient(patient_dict, bundle)` returns the calibrated
probability, tier and grouped TreeSHAP contributions for the UI.

**Signals (Part B).** Report-level PRR / ROR (95% CI), Yates chi-squared, IC/IC025 (BCPNN shrinkage)
for every `(biologic, PT)` pair, compared within the cohort (against the other 7 biologics). Three cohorts:
`full`, `autoimmune_only`, `no_long_history`. PTs are classified as clinical / product-process /
inefficacy, and each one is cross-checked against the openFDA label (`boxed_warning`, `warnings_or_ar`,
`unmatched_review`). 12/15 headline Boxed Warning concepts are recovered. The misses are anti-TNF
TB/malignancy for adalimumab and etanercept: these risks are shared by the comparator drugs.

### Milestone 4: the triage app (Streamlit)

`uv run streamlit run app.py` opens the app. The triage report is the product; safety signals, model
evidence and data & methods are reference pages in the sidebar. The intended use is stated at the end of
every page: a pharmacovigilance report-triage and signal-monitoring aid on FAERS spontaneous reports, not a
diagnostic or bedside prognostic tool, with no causal or incidence claims.

| Page | What it does |
|---|---|
| **Triage report** | Left, one compact form with every `clinical_core` input; the four required facts are marked and nothing is assumed. Right, the report follows the form live: the Low / Moderate / High review tier (<22.5% / 22.5–36.2% / ≥36.2%) with the calibrated estimate, how similar 2025 reports turned out, and the estimate on the tier scale. Tabs hold the label-based checklist with the FDA Boxed Warning, the TreeSHAP factors behind the score, and the 2025 reference rates. The top bar tracks progress (details, tier, checklist) and exports the report as Markdown or printable HTML |
| **Safety signals** | Biologic × cohort view (`full` / `autoimmune_only` / `no_long_history`) with label-status, strong-only, min-report and PT search filters. Tabs: a log2(PRR) vs IC025 bubble landscape beside the openFDA label panel with Boxed Warning recovery, the PRR (95% CI) / IC025 table, and the cross-cohort IC025 comparison |
| **Model evidence** | Five headline figures on the 2025 test set, then tabs: tier outcomes and calibration, comparison with baselines, the subgroup and fairness audit, and further diagnostics (PR, decision curve, ablations, global TreeSHAP) |
| **Data & methods** | Data provenance, the 6 methodological safeguards, FAERS limitations, responsible use and AI disclosure |

The sidebar holds New report, the four pages, the four synthetic teaching cases (71F rituximab vasculitis →
High, 29M dupilumab AD → Low, 48F infliximab Crohn's + AZA → Moderate, 64M tocilizumab RA polypharmacy →
High) and a short how-it-works. It collapses to a rail of icons and starts collapsed on windows narrower
than 1200px.

Code lives in `src/biovigil/app/` and `views/`:

- `app.py`: entry point; draws the shell (sidebar, top bar) once so it stays put when the page changes
- `views/`: `triage.py`, `signals.py`, `model.py`, `methods.py`
- `intake.py`: form state and the pipeline rules the form mirrors (oncology context, a second cohort biologic)
- `components.py`: HTML builders for the result panel, checklist, factors and evidence table
- `triage_report.py`: 2025 reference numbers for a score, factor phrases, and the exported report
- `presets.py`: vignettes, label extraction and the checklist engine
- `charts.py`: pure Plotly builders, unit-testable without Streamlit
- `data_loader.py`: cached artifact loaders and `filter_signals`
- `theme.py`, `icons.py`: the stylesheet and the one icon set (Lucide outlines)
- Type: Geist, self-hosted in `static/fonts/`, so the app stays offline after setup

`tests/test_app.py` covers the loaders, every chart builder, every vignette's tier, the HTML builders and
the form rules, and drives the app headlessly with `AppTest`: live rescoring, required facts, contradicting
drug counts, undo, export and navigation.

Milestone 1 dataset snapshot: openFDA data last updated 2026-10-28; built with
`--per-quarter-limit 200`.

- 30,049 unique reports (32,000 fetched, 1,951 duplicates across slices removed)
- 210,921 reaction rows
- 8 labels
- severe_outcome prevalence 26.8%, from 6.8% for dupilumab to 46.2% for rituximab
- split: train 18,322 / val 5,914 / test 5,813
- 0 `safetyreportid`s shared between splits

See `reports/eda_summary.md` for the details.

Known limitations and openFDA quirks:

- FAERS has reporting bias, duplicates across manufacturers that carry different
  `safetyreportid`s, missing ages and weights, and stimulated reporting.
- Systematic block sampling is not a simple random sample.
- openFDA refuses `skip` above 25,000. A few very large slices (dupilumab 2025: about 29k reports per
  quarter) therefore have their last block clamped to that offset.
- About 9.6% of reports list 4 or more cohort biologics. More than 90% of them are from Canada, with a
  median of 35 concomitant drugs. These long treatment-history reports have a much higher severe
  rate and must be flagged (`n_target_biologics`) or down-weighted downstream.
- The secukinumab SPL label currently has no `openfda` block, so the fetcher falls back to a
  `spl_product_data_elements` full-text search.

## Project layout

```
biovigil-ai/
├── pyproject.toml, uv.lock, .python-version
├── src/biovigil/
│   ├── config.py            # cohort, pharmacy dictionaries, indication rules, code tables, column contracts
│   ├── eda.py               # EDA metrics + Markdown rendering
│   ├── models/              # features.py (leak-free sets, preprocessor), train.py, explain.py (SHAP), report.py
│   ├── pharmacovigilance/   # signals.py (PRR/ROR/IC, PT classes, label cross-check), report.py
│   └── data/
│       ├── openfda.py       # throttled/retrying client, stratified FAERS + label fetchers
│       └── preprocess.py    # dedup, normalization, feature extraction, Parquet + manifest
├── scripts/fetch_data.py    # CLI: fetch + preprocess
├── scripts/run_eda.py       # CLI: EDA report
├── scripts/train_models.py  # CLI: M2 triage models, calibration, tiers, ablations, SHAP
├── scripts/compute_signals.py # CLI: M2 disproportionality signals + label cross-check
├── app.py                   # M4 Streamlit entry point (uv run streamlit run app.py)
├── views/                   # M4 pages: triage.py, signals.py, model.py, methods.py
├── src/biovigil/app/        # M4 shell.py, theme.py, icons.py, intake.py, components.py, triage_report.py,
│                            #    presets.py, charts.py, data_loader.py
├── .streamlit/config.toml   # theme tokens, self-hosted font, static serving
├── static/fonts/            # Geist (WOFF2)
├── assets/                  # biovigil_icon.png, biovigil_logo.png
├── tests/                   # test_ingestion.py, test_models.py, test_signals.py, test_app.py (offline)
├── models/                  # generated triage bundle, metadata, test predictions
├── data/{raw,processed}/    # generated (raw cache is git-ignored)
└── reports/                 # generated EDA report
```

## Data sources & license

- [openFDA Drug Adverse Event API](https://open.fda.gov/apis/drug/event/) (`/drug/event.json`)
- [openFDA Drug Label API](https://open.fda.gov/apis/drug/label/) (`/drug/label.json`)

openFDA data is public domain ([terms](https://open.fda.gov/terms/)). Project code: MIT.

## AI-assistance disclosure

In line with the hackathon rules, we disclose that this project was developed with AI coding
assistants (Anthropic Claude via Claude Code). The AI helped:

- scaffold the project structure
- draft the openFDA client, preprocessing, EDA and test code
- compile the first versions of the pharmacy drug-class dictionaries and indication rules

The team directs the clinical scope and design decisions: the cohort, the severe-outcome
definition, the leakage rules and the temporal split. The team also reviews the generated code and
the curated dictionaries. Every reported number comes from scripts in this repository run on public
openFDA data; none was produced by an AI model. The pharmacy dictionaries should still be reviewed
by a clinical pharmacist before any clinical use.
