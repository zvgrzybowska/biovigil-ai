# BioVigil AI — Hackathon Submission

**Clinical Pharmacist Triage & Pharmacovigilance Signal Monitor for Autoimmune Biologics**

- **Live demo (no install):** https://biovigil-ai.streamlit.app/ *(free Streamlit Community Cloud instance; first load after inactivity can take ~1 minute while it wakes up)*
- **Source repository:** https://github.com/zvgrzybowska/biovigil-ai
- **Demo video:** _[add YouTube URL before Devpost submission]_

---

## 1. Problem and who has it

Clinical pharmacists and pharmacovigilance specialists review queues of spontaneous adverse-event reports for patients receiving immunomodulatory and immunosuppressive biologics—drugs such as adalimumab, infliximab, etanercept, rituximab, tocilizumab, ustekinumab, secukinumab, and dupilumab. These reports arrive in high volume (over 1.02 million drug-level FAERS query matches across these eight biologics in 2021–2025 before cross-drug deduplication) with wildly uneven clinical urgency: some describe an injection-site rash or a missed dose, while others involve hospitalization, opportunistic infection, cytokine release, or death.

At intake—before a full case narrative is abstracted or follow-up labs are requested—a reviewer must decide two things under time pressure:

1. **Queue prioritization:** Which incoming reports most urgently need expedited pharmacist review?
2. **Structured verification & signal context:** Which class-specific risks from the FDA prescribing information (including Boxed Warnings) should be checked first, and which reaction terms stand out disproportionately for a given biologic compared with peer therapies?

BioVigil AI addresses both jobs in an open-source, locally reproducible workbench built exclusively on free public openFDA data. It is explicitly a **pharmacovigilance report-triage and signal-monitoring aid**—not a diagnostic tool, not a bedside prognostic calculator, and not a substitute for clinical judgment or full prescribing information.

---

## 2. Method

### Data ingestion & leak-free preprocessing
- **Sources:** Public [openFDA Drug Adverse Event API](https://open.fda.gov/apis/drug/event/) (FAERS) and [openFDA Drug Label API](https://open.fda.gov/apis/drug/label/) (SPL), snapshot last updated `2026-10-28`.
- **Cohort:** 8 major biologics used in autoimmune and inflammatory disease spanning 6 mechanisms (anti-TNF: adalimumab, infliximab, etanercept; anti-CD20: rituximab; anti-IL-6R: tocilizumab; anti-IL-12/23 p40: ustekinumab; anti-IL-17A: secukinumab; anti-IL-4Rα: dupilumab), queried with **FDA biosimilar suffixes** (e.g., `INFLIXIMAB-DYYB`) so biosimilar-only reports are not missed.
- **Deterministic systematic block sampling:** Across 160 drug-quarter slices (8 biologics × 20 quarters, 2021–2025), up to 200 reports per slice are fetched in 4 evenly spaced blocks across each quarter's ascending-date result list, avoiding early-quarter truncation. Population totals per slice are saved in `data/processed/dataset_manifest.json`.
- **Deduplication & normalization:** Keeping the latest `safetyreportversion` per `safetyreportid` yields **30,049 unique reports** (1,951 cross-slice duplicates removed), **210,921 reaction rows** (5,381 unique MedDRA Preferred Terms), and **8 official FDA SPL labels**. Multi-biologic reports stay a single row assigned to one primary `target_biologic` (suspect > interacting > concomitant) with `n_target_biologics` preserved; zero `safetyreportid`s cross splits.
- **Curated clinical features (`clinical_core`, 23 intake-time inputs → 58 encoded columns):** target biologic, class, route, drug role, normalized indication group (8 groups, with Oncology/Lymphoma checked first to isolate rituximab confounding), binary `oncology_context` flag, age, sex, weight, missingness indicators (`age_missing`, `weight_missing`), total concomitant drug count, cohort biologics count, long-history flag (`>= 4` cohort biologics), immunosuppression burden, and 8 concomitant drug-class flags (systemic corticosteroids excluding topical/inhaled/nasal, csDMARDs/immunosuppressants, JAK/TYK2 inhibitors, NSAIDs, PPIs, anticoagulants/antiplatelets, other biologics/targeted agents, antineoplastics).
- **Strict leakage and shortcut guards:**
  - Reaction terms live only in `faers_reactions.parquet` and are never fed to the triage model.
  - Outcome-derived administrative fields (e.g., `fulfillexpeditecriteria`) are explicitly blocked (`LEAKY_FIELDS`).
  - `cm_anti_infective` is excluded from `clinical_core` to prevent **protopathic bias** (antibiotics/antifungals are often prescribed to *treat* the reported infection).
  - `reporter_qualification` and `reporter_country` are excluded as **reporting-process shortcuts** that would not transfer to clinical intake.
  - `TriagePreprocessor.fit` raises `LeakageError` if called on anything other than the training split.

### Module 1 — Severe-outcome triage model
- **Target:** `severe_outcome` = hospitalization OR life-threatening event OR death (overall prevalence 26.8%; 24.2% train → 29.9% val → 31.8% test).
- **Temporal split (no random splitting):** Train on **2021–2023** (`n = 18,322`), tune/calibrate/threshold on **2024** (`n = 5,914`), evaluate once on held-out **2025** (`n = 5,813`).
- **Model & calibration:** Regularized **LightGBM** (`num_leaves=15`, `max_depth=5`, `min_child_samples=60`, L1/L2 regularization, early stopping on 2024 val, `RANDOM_STATE = 42`), compared against Logistic Regression (drug-only and full `clinical_core`) and `HistGradientBoostingClassifier`. Because severe-outcome prevalence drifts upward over time, probability calibration (none vs. sigmoid vs. isotonic) is selected via 5-fold CV inside 2024 val and refit on 2024 val (**isotonic** selected).
- **Operating tiers (fixed on 2024 val):**
  - **Low → Moderate (`p >= 0.225`):** largest cutoff achieving val sensitivity ≥ 0.80 (safety-net threshold).
  - **Moderate → High (`p >= 0.362`):** smallest cutoff achieving val PPV ≥ 0.60 (expedited escalation queue).
- **Explainability & clinical checklist:** Native **TreeSHAP** values in log-odds are summed back from one-hot columns into their clinical source features. In the Streamlit workbench, each report displays its calibrated estimate, observed 2025 outcome rates for similar scores and for the assigned tier, top SHAP drivers framed strictly as FAERS reporting associations, an FDA label-based pharmacist checklist (with verbatim Boxed Warning), and Markdown / printable HTML export.

### Module 2 — Disproportionality signal monitor
- Computes report-level **PRR**, **ROR** (95% Wald CI, Haldane–Anscombe +0.5 continuity correction when any cell is zero), Yates-corrected **χ²** (Evans et al., 2001), and Bayesian **IC / IC025** (WHO-UMC BCPNN analytical shrinkage approximation, Norén et al.) for every `(biologic, MedDRA PT)` pair using an **intra-cohort comparator** (each biologic vs. the other 7 biologics).
- A **strong signal** requires both Evans criteria (`a >= 3`, `PRR >= 2`, `χ²_Yates >= 4`) AND `IC025 > 0`.
- Runs across **3 sensitivity cohorts** to make confounding visible: `full` (`n = 30,049`), `autoimmune_only` (`n = 28,016`, removing oncology reports), and `no_long_history` (`n = 27,176`, removing reports with `>= 4` cohort biologics).
- Classifies PTs into clinical vs. product-process/inefficacy terms and cross-checks every clinical PT against the official openFDA SPL label (`boxed_warning`, `warnings_or_ar`, `unmatched_review`).

---

## 3. Evaluation

All triage metrics below are measured once on the **held-out 2025 temporal test set (`n = 5,813`; 1,849 severe reports, 31.8% prevalence)** using calibrators and thresholds fixed on 2024 validation. AUROC 95% confidence intervals use 1,000 percentile bootstrap resamples.

### Discrimination and calibration vs. baselines (held-out 2025 test)

| Model | Features | Val 2024 AUROC | Test 2025 AUROC (95% CI) | Test AUPRC | Test Brier | Test ECE | Calibration |
|---|---|---:|---:|---:|---:|---:|---|
| Baseline 1: Logistic Regression (drug only) | 10 cols | 0.642 | 0.637 (0.621–0.649) | 0.408 | 0.204 | 0.032 | isotonic |
| Baseline 2: Regularized LR (`clinical_core`) | 58 cols | 0.783 | 0.759 (0.747–0.773) | 0.613 | 0.174 | 0.031 | isotonic |
| Baseline 3: HistGradientBoosting (`clinical_core`) | 58 cols | 0.807 | 0.786 (0.776–0.799) | 0.659 | 0.165 | 0.021 | isotonic |
| **Primary: LightGBM (`clinical_core`)** | **58 cols** | **0.807** | **0.787 (0.775–0.798)** | **0.656** | **0.164** | **0.022** | **isotonic** |

- Adding intake clinical features lifts calibrated test AUROC from **0.637** to **0.787** (paired bootstrap ΔAUROC on raw test scores: **+0.152**, 95% CI: +0.139 to +0.166), and LightGBM outperforms regularized linear regression by **+0.027** (95% CI: +0.020 to +0.033; raw test scores).
- Val-fitted isotonic calibration reduces test ECE from **0.0295** (uncalibrated) to **0.0219**, aligning mean predicted risk (**30.6%**) closely with observed 2025 prevalence (**31.8%**) despite prevalence drift from 24.2% in 2021–2023.

### Results in clinical / workflow units (held-out 2025 test)

| Triage rule | Threshold | Queue flagged | Sensitivity (severe caught) | Precision / PPV | NPV | Net benefit (vs. treat-all) |
|---|---:|---:|---:|---:|---:|---:|
| **Moderate + High** | `p >= 0.225` | 54.4% (3,165 / 5,813) | **81.0%** (1,498 / 1,849) | 47.3% | 86.7% | **+0.1745** (vs. +0.1202) |
| **High only (expedited)** | `p >= 0.362` | 32.2% (1,872 / 5,813) | **59.7%** (1,103 / 1,849) | **58.9%** | 81.1% | **+0.1146** (vs. -0.0694) |
| Low (routine review) | `p < 0.225` | 45.6% (2,648 / 5,813) | — | 13.3% severe rate (351 FN) | — | — |

In plain queue terms on unseen 2025 reports:
- **Per 100 severe reports**, flagging Moderate + High captures **81 severe reports** while requiring priority review of **54% of incoming reports**.
- **In the High-tier expedited queue**, **59 of every 100 reports** involve hospitalization, a life-threatening event, or death (nearly double the 32-per-100 baseline rate in an unprioritized queue).
- **Safety floor:** **13 of every 100 Low-tier reports** (19 of every 100 severe reports overall) are still severe—quantifying directly why Low means *routine review*, never *skip*.

### Ablations & sensitivity checks (held-out 2025 test)
- **Shortcut ablation (`+ reporter_qualification / country`):** +0.0262 AUROC (95% CI: +0.0190 to +0.0333; AUPRC 0.656 → 0.703). Intentionally **excluded** because this gain comes from reporting channel and geography rather than patient profile.
- **Protopathic-bias ablation (`+ cm_anti_infective`):** +0.0013 AUROC (95% CI: +0.0001 to +0.0027; AUPRC 0.656 → 0.680). Intentionally **excluded** so the model does not reward patients already receiving treatment for an infection.
- **Autoimmune-only sensitivity (`n = 5,396`, excluding oncology):** AUROC **0.788** (vs. 0.787 overall)—confirming performance is not driven by rituximab oncology cases.
- **Excluding the Canadian multi-biologic long-history cluster (`n = 5,188`, `n_target_biologics < 4`):** AUROC **0.733** (prevalence 25.4%, vs. drug-only 0.661; Moderate+High sensitivity 75.0%, High PPV 46.9%). This figure is reported prominently alongside 0.787 as the more realistic estimate for a typical single-biologic intake.

### Subgroup & fairness audit (held-out 2025 test)
- **By biologic:** AUROC ranges from **0.615** (rituximab, 46.8% severe) and **0.634** (adalimumab) to **0.863** (secukinumab). Etanercept shows the largest per-drug calibration gap (ECE 0.084: observed 35.7% vs. predicted 27.8%) following a sharp 2025 severity jump.
- **By sex:** Female AUROC **0.819** (`n = 3,184`, ECE 0.024) vs. Male **0.752** (`n = 1,468`, ECE 0.030) vs. Missing sex **0.721** (`n = 1,161`, ECE 0.053).
- **By age:** 40–64 **0.850** and `<18` **0.845**, dropping to **0.724** (18–39), **0.741** (missing age), and **0.711** (`65+`, `n = 1,080`, 35.9% severe).
- **By reporter:** Health professionals **0.761–0.825** vs. Consumer/non-HCP **0.681** (`n = 1,839`). Missing-reporter reports (`n = 57`) are substantially under-predicted (52.6% observed vs. 20.9% predicted, ECE 0.327).

### Pharmacovigilance signal recovery (Module 2)
- **Boxed Warning benchmark:** Recovers **12 of 15** headline FDA Boxed Warning concepts across the 8 biologics (Evans criteria or `IC025 > 0` on at least one mapped PT), including rituximab PML (`PRR 13.05`, `IC025 1.45`), rituximab hepatitis B reactivation (`PRR 12.21`, `IC025 1.32`), infliximab disseminated tuberculosis (`PRR 17.86`, `IC025 1.17`), and tocilizumab serious infections (e.g., bronchopulmonary aspergillosis `PRR 9.61`, `IC025 1.32`).
- **Explained misses (3/15):** Adalimumab tuberculosis, adalimumab malignancy, and etanercept tuberculosis do not exceed threshold against the intra-cohort comparator because peer immunosuppressants carry the same class risks.
- **Cohort sensitivity checks:** Removing the long-history cluster (`no_long_history`) unmasks expected infliximab (`PRR 1.65 → 3.34`, `IC025 0.42 → 1.06`, strong) and rituximab (`PRR 1.14 → 2.13`, `IC025 -0.06 → 0.53`, strong) infusion-related reaction signals; restricting to `autoimmune_only` separates rituximab B-cell depletion risks (hypogammaglobulinaemia, neutropenia, PML) from oncology confounding (tumour lysis syndrome, lymphoma progression).

### Reproducibility
Processed datasets are committed in `data/processed/`, seeds are fixed (`RANDOM_STATE = 42`), and the full test suite (`202` tests including leakage guards and headless Streamlit `AppTest` checks) runs offline:
```bash
uv sync
uv run pytest
uv run python scripts/train_models.py
uv run python scripts/compute_signals.py
```

---

## 4. Who benefits, and who could be harmed

### Who benefits
- **Clinical pharmacists & pharmacovigilance reviewers:** Faster queue ordering backed by calibrated probabilities, transparent TreeSHAP drivers, and structured FDA label checklists that surface Boxed Warnings at review time.
- **Patients with severe adverse events:** Severe reports (especially complex polypharmacy or high-risk biologic presentations) are concentrated into the High tier (59% PPV) so follow-up, root-cause review, and safety escalation happen sooner.
- **Safety analysts & pharmacy trainees:** Interactive cohort toggles (`full`, `autoimmune_only`, `no_long_history`) make real-world pharmacovigilance pitfalls—concomitant-drug confounding, oncology confounding, protopathic bias, and comparator masking—directly inspectable rather than hidden inside a black box.

### Who could be harmed—and how
- **Patients whose severe reports are misclassified into the Low tier (false negatives):** On the 2025 test set, **351 of 1,849 severe reports (19.0%)** fell in the Low tier (13.3% severe rate within Low). If a busy reviewer treated "Low" as "skip" rather than "routine review," serious hospitalizations or deaths—particularly on lower-base-rate drugs such as dupilumab or atypical presentations with sparse intake data—could be delayed or missed.
- **Underperforming or under-represented subgroups:** Discrimination is lower for **older adults (`65+`, AUROC 0.711)**, **consumer-submitted reports (AUROC 0.681)**, **male patients (0.752 vs. 0.819 female)**, **reports with missing age/sex/reporter fields**, and within-drug ranking for **rituximab (0.615)** and **adalimumab (0.634)**. Under-prediction also occurs when a drug's severe-report rate shifts upward (e.g., etanercept 2025: 35.7% observed vs. 27.8% predicted) or when reporter metadata is missing. Relying blindly on raw scores could systematically deprioritize these patients.
- **Harm from automation bias or clinical misuse:** Because FAERS lacks exposed-patient denominators, a high score or strong PRR/IC025 **does not mean the drug caused the event** and **does not represent a patient's bedside risk**. Misusing BioVigil AI to withhold, discontinue, or switch an effective biologic without full clinical assessment could directly harm patients through autoimmune disease flares. Conversely, treating the absence of a disproportionality signal (e.g., anti-TNF tuberculosis masked by an intra-cohort comparator) as evidence of safety could cause dangerous false reassurance.

**Mitigations built into the interface:** Every page states the intended-use boundary; the result card shows observed 2025 severe rates alongside the score (including the 13.3% Low-tier severe rate); required intake fields cannot be silently defaulted; and the subgroup audit is exposed directly in the **Model evidence** tab.

---

## 5. Limitations

1. **Inherent FAERS spontaneous-reporting biases:** No exposed-patient denominator (counts reflect reporting behaviour, not incidence), under-reporting, stimulated/media/litigation reporting, inability to establish causality, and duplicate cases filed by multiple manufacturers under different `safetyreportid`s.
2. **Severe missingness in intake fields:** Age is missing in **42.8%** of reports, weight in **82.0%**, sex in **17.0%**, route in **33.0%**, and indication is Other/Unknown in **32.5%** (including 26.7% of rituximab reports, leaving residual oncology/autoimmune confounding).
3. **Capped systematic sampling:** Fetching up to 200 reports per drug-quarter balances the 8 drugs by design (sampling fractions range from **1.1%** for dupilumab to **9.0%** for ustekinumab), and openFDA caps `skip` at 25,000 (clamping the final block for very high-volume 2025 dupilumab quarters). Drug-level base rates reflect this sample, not FAERS-wide volume.
4. **Canadian multi-biologic long-history cluster:** **9.6%** of reports (`2,873` reports, 92.1% from Canada, median 35 concomitant drugs, 56.5% severe rate) list `>= 4` cohort biologics. This cluster lifts headline AUROC from **0.733** to **0.787** and explains why concomitant drug count is the top SHAP driver; excluding it gives the cleaner estimate for routine intake.
5. **Intra-cohort comparator dilution:** Comparing each biologic against 7 other immunomodulatory/immunosuppressive biologics attenuates shared class risks (e.g., anti-TNF serious infections and TB).
6. **Narrow scope & no prospective clinical validation:** Covers only 8 biologics, uses no free-text narratives or lab values, relies on rule-based pharmacy dictionaries that require ongoing pharmacist review, and has **not** been validated prospectively on hospital pharmacovigilance queues or EHR data. All four demo vignettes are synthetic teaching cases.

---

## 6. With another month

1. **External & cross-database validation:** Validate both triage calibration and disproportionality signals against independent spontaneous-reporting systems (e.g., **EudraVigilance** / **WHO VigiBase** public dashboards) and test recalibration protocols under ongoing year-over-year drift (such as etanercept's 2025 shift).
2. **Probabilistic case deduplication & full-FAERS background comparator:** Implement multi-field probabilistic deduplication across age/sex/event-date/drug-list signatures to catch cross-manufacturer duplicates with distinct `safetyreportid`s, and add an **all-FAERS background comparator** alongside the intra-cohort comparator to eliminate shared-class masking (recovering anti-TNF TB and malignancy signals).
3. **Clinical pharmacist reader study:** Run a structured blinded evaluation with clinical pharmacists comparing triage ordering, review time, and Boxed Warning checklist adherence with vs. without BioVigil AI, plus a formal pharmacist audit of the drug-class dictionaries and indication mapping in `src/biovigil/config.py`.
4. **Broader formulary & longitudinal safety features:** Expand beyond 8 biologics to newer biologics (e.g., risankizumab, vedolizumab, anifrolumab) and targeted synthetic DMARDs such as JAK inhibitors (e.g., upadacitinib, tofacitinib), incorporate time-to-onset (`event_date - drug_start_date`) where available, and add structured MedDRA SOC/HLGT hierarchy aggregation for cleaner signal grouping.

---

## Attribution & AI-assistance disclosure

- **Data:** Public domain data from the U.S. Food and Drug Administration via [openFDA Drug Adverse Event API (FAERS)](https://open.fda.gov/apis/drug/event/) and [openFDA Drug Label API (SPL)](https://open.fda.gov/apis/drug/label/) ([openFDA terms](https://open.fda.gov/terms/)). MedDRA Preferred Terms and FDA label text appear verbatim as provided by openFDA.
- **Open-source libraries & models:** LightGBM (Microsoft, MIT), scikit-learn (BSD-3-Clause), SHAP (MIT), pandas (BSD-3-Clause), NumPy (BSD-3-Clause), PyArrow (Apache-2.0), httpx (BSD-3-Clause), Streamlit (Apache-2.0), Plotly (MIT), pytest (MIT).
- **Statistical pharmacovigilance references:** Evans SJW, Waller PC, Davis S (*Pharmacoepidemiol Drug Saf*, 2001) for PRR and Yates χ² criteria; Norén GN, Hopstadius J, Bate A (*Stat Methods Med Res*, 2013) for WHO-UMC BCPNN IC / IC025 shrinkage.
- **Typography & icons:** [Geist](https://vercel.com/font) font (Vercel, SIL Open Font License 1.1, self-hosted in `static/fonts/`); [Lucide](https://lucide.dev) icon paths (ISC license).
- **AI-assistance disclosure:** Developed solo with AI coding assistants (Anthropic Claude via Claude Code, and Google Gemini via T3 Code) for project scaffolding, openFDA client / preprocessing / UI / test implementation, initial pharmacy dictionary drafts, and documentation editing. All clinical scope choices (8-biologic cohort, severe-outcome definition, leakage/protopathic/shortcut guards, temporal split, sensitivity cohorts) were directed and reviewed by the author, and **every reported number is generated by scripts in this repository running on public openFDA data (fixed seed `RANDOM_STATE = 42`)**.
