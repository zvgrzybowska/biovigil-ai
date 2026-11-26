# BioVigil AI - Milestone 2A: severe-outcome triage model

_Generated 2026-11-26T18:01:18+00:00. Target: `severe_outcome` (hospitalization OR life-threatening OR death). FAERS is spontaneous reporting: the model ranks which incoming reports describe a severe outcome; it does not estimate a patient's absolute clinical risk._

## Protocol

| split | years / role | n | severe prevalence |
|---|---|---|---|
| train | 2021-2023 (fit) | 18,322 | 24.2% |
| val | 2024 (early stopping, LR penalty, calibration, tier thresholds) | 5,914 | 29.9% |
| test | 2025 (held-out, reported once) | 5,813 | 31.8% |

No random splitting. Preprocessors (category vocabularies, imputation medians) are fit on `train` only - `TriagePreprocessor.fit` raises `LeakageError` on any other split. Early stopping, the LR penalty, calibration and tier thresholds use `val` 2024; `test` 2025 is touched once.

## Feature sets

- **drug_only** - Target biologic only (drug-identity baseline). (1 inputs)
- **clinical_core** - PRIMARY: patient/regimen features known at pharmacist intake. (23 inputs)
- **clinical_plus_anti_infective** - Ablation: clinical_core + concomitant anti-infective (protopathic bias). (24 inputs)
- **clinical_plus_reporter_geo** - Ablation: clinical_core + reporter qualification/country (reporting shortcut). (25 inputs)

`clinical_core` inputs: `target_biologic`, `biologic_class`, `target_route`, `target_drug_role`, `indication_group`, `sex`, `age_years`, `weight_kg`, `n_concomitant_drugs`, `n_target_biologics`, `immunosuppression_burden`, `age_missing`, `weight_missing`, `oncology_context`, `is_long_history_cluster`, `cm_systemic_corticosteroid`, `cm_csdmard_immunosuppressant`, `cm_jak_inhibitor`, `cm_nsaid`, `cm_ppi`, `cm_anticoagulant_antiplatelet`, `cm_other_biologic_targeted`, `cm_antineoplastic`.

Excluded from `clinical_core` by design: `cm_anti_infective` (protopathic bias - often given to treat the reported infection), `reporter_qualification` / `reporter_country` (reporting-process shortcuts), `receive_year` / `receive_quarter`, all `LEAKY_FIELDS` (reaction terms, `fulfillexpeditecriteria`, ...) and all outcome columns.

## Model comparison on held-out test (2025)

| model | n cols | val AUROC | test AUROC (95% CI) | test AUPRC | test Brier | test ECE | calibration |
|---|---|---|---|---|---|---|---|
| Baseline 1 - LR, drug only | 10 | 0.642 | 0.637 (0.621-0.649) | 0.408 | 0.204 | 0.032 | isotonic |
| Baseline 2 - regularized LR, clinical_core | 58 | 0.783 | 0.759 (0.747-0.773) | 0.613 | 0.174 | 0.031 | isotonic |
| Baseline 3 - HistGradientBoosting, clinical_core | 58 | 0.807 | 0.786 (0.776-0.799) | 0.659 | 0.165 | 0.021 | isotonic |
| **PRIMARY - LightGBM, clinical_core** | 58 | 0.807 | 0.787 (0.775-0.798) | 0.656 | 0.164 | 0.022 | isotonic |
| Ablation - LightGBM + anti-infective | 59 | 0.809 | 0.788 (0.777-0.800) | 0.680 | 0.163 | 0.026 | sigmoid |
| Ablation - LightGBM + reporter/country | 91 | 0.835 | 0.813 (0.802-0.824) | 0.703 | 0.156 | 0.014 | none |

Test metrics use each model's val-fitted calibrator; AUROC CIs are 1,000-sample percentile bootstraps of the test set.

## Probability calibration (primary model)

Calibrators are fit on `val` 2024 only to absorb the prevalence drift (24.2% train -> 29.9% val -> 31.8% test). The method is chosen by 5-fold CV inside val (an in-sample isotonic fit would always win), then refit on all of val.

| method | val CV Brier | val CV ECE | test Brier | test ECE | test mean predicted |
|---|---|---|---|---|---|
| none | 0.1501 | 0.0141 | 0.1645 | 0.0295 | 29.9% |
| sigmoid | 0.1500 | 0.0131 | 0.1641 | 0.0258 | 30.6% |
| isotonic **(selected)** | 0.1500 | 0.0079 | 0.1640 | 0.0219 | 30.6% |

Observed test prevalence: 31.8%.

## Triage risk tiers (thresholds chosen on val 2024)

- **Low -> Moderate** at calibrated p >= 0.225: largest cut-off with val sensitivity >= 0.80 (safety net: few severe cases left in Low).
- **Moderate -> High** at calibrated p >= 0.362: smallest cut-off with val PPV >= 0.60 (escalation queue).

**val**

| tier | n | share | observed severe rate | mean predicted | share of all severe |
|---|---|---|---|---|---|
| Low | 2,836 | 48.0% | 11.4% | 11.4% | 18.3% |
| Moderate | 1,243 | 21.0% | 27.8% | 27.8% | 19.5% |
| High | 1,835 | 31.0% | 60.0% | 60.0% | 62.2% |

**test**

| tier | n | share | observed severe rate | mean predicted | share of all severe |
|---|---|---|---|---|---|
| Low | 2,648 | 45.6% | 13.3% | 11.8% | 19.0% |
| Moderate | 1,293 | 22.2% | 30.5% | 27.9% | 21.4% |
| High | 1,872 | 32.2% | 58.9% | 59.0% | 59.7% |

Test 2025 operating points:

| rule | p >= | TP | FP | FN | TN | sens | spec | PPV | NPV | flag rate | net benefit | NB treat-all |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Moderate+High flagged | 0.225 | 1498 | 1667 | 351 | 2297 | 0.810 | 0.579 | 0.473 | 0.867 | 54.4% | 0.1745 | 0.1202 |
| High only | 0.362 | 1103 | 769 | 746 | 3195 | 0.597 | 0.806 | 0.589 | 0.811 | 32.2% | 0.1146 | -0.0694 |

Net benefit = TP/n - FP/n x p_t/(1-p_t) (decision-curve analysis); positive values above treat-all/treat-none mean the tier adds clinical utility at that threshold.

## Ablations on held-out test (paired bootstrap delta AUROC)

| ablation | comparison | delta AUROC (95% CI) | other |
|---|---|---|---|
| protopathic_bias_anti_infective | lgbm_clinical_plus_anti_infective - lgbm_clinical_core | +0.0013 (+0.0001 to +0.0027) | AUPRC 0.656 -> 0.680 |
| reporter_geo_shortcut | lgbm_clinical_plus_reporter_geo - lgbm_clinical_core | +0.0262 (+0.0190 to +0.0333) | AUPRC 0.656 -> 0.703 |
| primary_vs_drug_only | lgbm_clinical_core - lr_drug_only | +0.1520 (+0.1387 to +0.1660) |  |
| primary_vs_lr_clinical_core | lgbm_clinical_core - lr_clinical_core | +0.0272 (+0.0202 to +0.0333) |  |

- Adding `cm_anti_infective` changes AUROC by +0.0013 but AUPRC by +0.023: the flag sharpens the top of the ranking, consistent with the anti-infective being a *consequence* of the reported infection (protopathic bias). It is kept out of the triage model - at intake it would reward 'already being treated for the event'.
- Adding reporter qualification + country changes AUROC by +0.0262: this is the largest 'free' gain and it comes from who filed the report (HCP vs consumer) and the CA long-history cluster, not from the patient. It would not transfer to a pharmacist's intake and is excluded.

## Sensitivity subsets on test (primary model)

| subset | n | prevalence | AUROC | drug-only AUROC | AUPRC | Brier | ECE | sens (Mod+High) | PPV (High) |
|---|---|---|---|---|---|---|---|---|---|
| all_test | 5,813 | 31.8% | 0.787 | 0.637 | 0.656 | 0.164 | 0.022 | 0.810 | 0.589 |
| autoimmune_only | 5,396 | 30.3% | 0.788 | 0.629 | 0.654 | 0.158 | 0.024 | 0.785 | 0.606 |
| excluding_long_history | 5,188 | 25.4% | 0.733 | 0.661 | 0.458 | 0.165 | 0.017 | 0.750 | 0.469 |

## Subgroup metrics on test (primary model, groups with n >= 50)

**target_biologic**

| group | n | prevalence | mean predicted | AUROC | AUPRC | Brier | ECE |
|---|---|---|---|---|---|---|---|
| ADALIMUMAB | 758 | 29.6% | 30.8% | 0.634 | 0.480 | 0.192 | 0.050 |
| DUPILUMAB | 820 | 5.1% | 7.6% | 0.659 | 0.097 | 0.050 | 0.027 |
| ETANERCEPT | 676 | 35.7% | 27.8% | 0.767 | 0.705 | 0.177 | 0.084 |
| INFLIXIMAB | 714 | 38.5% | 33.4% | 0.706 | 0.647 | 0.204 | 0.064 |
| RITUXIMAB | 741 | 46.8% | 49.2% | 0.615 | 0.594 | 0.234 | 0.043 |
| SECUKINUMAB | 723 | 34.0% | 29.4% | 0.863 | 0.801 | 0.137 | 0.054 |
| TOCILIZUMAB | 709 | 41.2% | 44.4% | 0.792 | 0.738 | 0.183 | 0.055 |
| USTEKINUMAB | 672 | 27.1% | 24.3% | 0.786 | 0.633 | 0.148 | 0.030 |

**biologic_class**

| group | n | prevalence | mean predicted | AUROC | AUPRC | Brier | ECE |
|---|---|---|---|---|---|---|---|
| Anti-CD20 | 741 | 46.8% | 49.2% | 0.615 | 0.594 | 0.234 | 0.043 |
| Anti-IL-12/23 | 672 | 27.1% | 24.3% | 0.786 | 0.633 | 0.148 | 0.030 |
| Anti-IL-17A | 723 | 34.0% | 29.4% | 0.863 | 0.801 | 0.137 | 0.054 |
| Anti-IL-4Ra | 820 | 5.1% | 7.6% | 0.659 | 0.097 | 0.050 | 0.027 |
| Anti-IL-6R | 709 | 41.2% | 44.4% | 0.792 | 0.738 | 0.183 | 0.055 |
| Anti-TNF | 2,148 | 34.5% | 30.7% | 0.702 | 0.610 | 0.191 | 0.044 |

**sex**

| group | n | prevalence | mean predicted | AUROC | AUPRC | Brier | ECE |
|---|---|---|---|---|---|---|---|
| F | 3,184 | 33.8% | 31.5% | 0.819 | 0.742 | 0.151 | 0.024 |
| M | 1,468 | 30.9% | 29.6% | 0.752 | 0.532 | 0.181 | 0.030 |
| Missing | 1,161 | 27.6% | 29.2% | 0.721 | 0.482 | 0.179 | 0.053 |

**age_group**

| group | n | prevalence | mean predicted | AUROC | AUPRC | Brier | ECE |
|---|---|---|---|---|---|---|---|
| 18-39 | 580 | 23.1% | 22.3% | 0.724 | 0.394 | 0.159 | 0.028 |
| 40-64 | 1,764 | 42.0% | 39.6% | 0.850 | 0.821 | 0.152 | 0.027 |
| 65+ | 1,080 | 35.9% | 36.6% | 0.711 | 0.591 | 0.197 | 0.024 |
| <18 | 235 | 23.8% | 23.5% | 0.845 | 0.631 | 0.129 | 0.042 |
| Missing | 2,154 | 24.6% | 23.2% | 0.741 | 0.471 | 0.163 | 0.042 |

**reporter_qualification**

| group | n | prevalence | mean predicted | AUROC | AUPRC | Brier | ECE |
|---|---|---|---|---|---|---|---|
| Consumer/non-HCP | 1,839 | 20.7% | 22.8% | 0.681 | 0.367 | 0.153 | 0.031 |
| Missing | 57 | 52.6% | 20.9% | 0.741 | 0.730 | 0.321 | 0.327 |
| Other health professional | 2,690 | 38.0% | 36.1% | 0.825 | 0.757 | 0.160 | 0.033 |
| Pharmacist | 206 | 23.8% | 22.5% | 0.786 | 0.486 | 0.150 | 0.039 |
| Physician | 1,019 | 35.9% | 32.3% | 0.761 | 0.624 | 0.188 | 0.053 |

## SHAP global importance (TreeSHAP, primary model, test 2025)

Mean |SHAP| in log-odds of the raw LightGBM margin; one-hot columns are summed back into their clinical source feature. `mean SHAP` > 0 means the feature pushes risk up on average.

| rank | feature | mean abs SHAP | share | mean SHAP |
|---|---|---|---|---|
| 1 | No. of concomitant drugs | 0.5233 | 24.5% | +0.2001 |
| 2 | Target biologic | 0.3430 | 16.1% | +0.0181 |
| 3 | Age (years) | 0.1942 | 9.1% | +0.0336 |
| 4 | Age not reported | 0.1586 | 7.4% | +0.0278 |
| 5 | Indication group | 0.1522 | 7.1% | -0.0064 |
| 6 | Sex | 0.1180 | 5.5% | -0.0137 |
| 7 | Biologic class | 0.0795 | 3.7% | +0.0027 |
| 8 | No. of cohort biologics listed | 0.0702 | 3.3% | +0.0289 |
| 9 | Weight (kg) | 0.0702 | 3.3% | +0.0137 |
| 10 | Anticoagulant / antiplatelet | 0.0635 | 3.0% | +0.0130 |
| 11 | Route | 0.0543 | 2.5% | -0.0006 |
| 12 | Oncology context | 0.0537 | 2.5% | -0.0045 |
| 13 | Immunosuppression burden | 0.0529 | 2.5% | +0.0189 |
| 14 | Proton pump inhibitor | 0.0478 | 2.2% | +0.0052 |
| 15 | Weight not reported | 0.0271 | 1.3% | +0.0051 |
| 16 | Other biologic / targeted agent | 0.0253 | 1.2% | +0.0070 |
| 17 | NSAID | 0.0224 | 1.0% | -0.0018 |
| 18 | Systemic corticosteroid | 0.0204 | 1.0% | +0.0020 |
| 19 | csDMARD / immunosuppressant | 0.0202 | 0.9% | +0.0040 |
| 20 | Antineoplastic | 0.0130 | 0.6% | +0.0028 |
| 21 | JAK / TYK2 inhibitor | 0.0127 | 0.6% | -0.0073 |
| 22 | Drug role in report | 0.0073 | 0.3% | +0.0029 |
| 23 | Long multi-biologic history (>= 4) | 0.0041 | 0.2% | +0.0000 |

### Example single-patient explanation (`explain_patient`)

Input: `{'target_biologic': 'RITUXIMAB', 'target_route': 'IV', 'target_drug_role': 'suspect', 'indication_group': 'Vasculitis / SLE / Autoimmune Cytopenias', 'oncology_context': 0, 'age_years': 71, 'sex': 'F', 'weight_kg': None, 'n_concomitant_drugs': 6, 'n_target_biologics': 1, 'cm_systemic_corticosteroid': 1, 'cm_csdmard_immunosuppressant': 1, 'cm_ppi': 1}`

Calibrated probability **41.0%** -> tier **High** (base value -1.403 log-odds).

| direction | feature | value | SHAP (log-odds) |
|---|---|---|---|
| + | Target biologic | RITUXIMAB | +0.488 |
| + | Age not reported | 0 | +0.187 |
| + | Age (years) | 71 | +0.186 |
| + | Proton pump inhibitor | 1 | +0.180 |
| + | Biologic class | Anti-CD20 | +0.168 |
| - | Indication group | Vasculitis / SLE / Autoimmune Cytopenias | -0.188 |
| - | Sex | F | -0.106 |
| - | csDMARD / immunosuppressant | 1 | -0.059 |
| - | Oncology context | 0 | -0.054 |
| - | Anticoagulant / antiplatelet | 0 | -0.019 |

## Clinical interpretation and caveats

- Drug identity alone reaches test AUROC 0.637; intake clinical features lift the primary LightGBM to 0.787 (regularized LR 0.759, HistGB 0.786). The two tree models are statistically indistinguishable; LightGBM is kept as primary for native TreeSHAP and val-based early stopping.
- AUROC falls from val 2024 (0.807) to test 2025 (0.787): expected temporal drift, which is why the model is evaluated only forward in time.
- After val-fitted calibration the mean predicted risk on test is 30.6% vs observed 31.8% (ECE 0.022); uncalibrated train-prevalence probabilities would under-call risk in 2025.
- Tiers on 2025: Moderate+High catches 81.0% of severe reports while flagging 54.4%; the High tier has PPV 58.9%. Low-tier reports still carry a 13.3% severe rate, so Low means 'routine review', never 'safe to ignore'.
- Top SHAP drivers: No. of concomitant drugs, Target biologic, Age (years), Age not reported, Indication group. These are reporting associations in FAERS (confounded by indication and treatment history), not causal effects of the drug.
- Autoimmune-only test AUROC 0.788 vs all test 0.787: the model is not leaning on the rituximab oncology context. Excluding the CA multi-biologic long-history cluster AUROC is 0.733 (prevalence 25.4%): part of the headline discrimination comes from that easy-to-rank cluster (many concomitant drugs, high severe rate), which also explains why the concomitant-drug count is the top SHAP feature. The no-long-history figure is the more honest estimate for a typical new intake.
- Caveats: FAERS has no denominator and heavy missingness (age 43%, weight 82%); sampling was capped per drug-quarter, so drug-level base rates reflect this sample. The model is a report-triage aid for pharmacovigilance work queues, not a validated bedside prognostic tool.
