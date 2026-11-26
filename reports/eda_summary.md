# BioVigil AI - Milestone 1 EDA summary

_Generated 2026-11-26T17:36:41+00:00 from openFDA FAERS (data last updated 2026-10-28). FAERS is a spontaneous-reporting system: counts reflect reporting, not incidence, and no causal relationship between drug and event is implied._

## Dataset overview

| metric | value |
|---|---|
| n_reports | 30,049 |
| n_unique_safetyreportid | 30,049 |
| n_reaction_rows | 210,921 |
| n_unique_reaction_pts | 5,381 |
| mean_reactions_per_report | 7.02 |
| receivedate_min | 20210101 |
| receivedate_max | 20251218 |
| n_dual_biologic_reports | 5,374 |
| pct_dual_biologic_reports | 0.18 |
| n_labels | 8 |
| openfda_last_updated | 2026-10-28 |
| per_quarter_limit | 200 |


Deduplication: n_raw_records=32000, n_unique_reports=30049, n_duplicates_removed=1951, n_missing_id=0, n_dual_biologic_reports=5374


## Key pharmacovigilance observations

1. Severe-outcome (hospitalization/life-threatening/death) prevalence is 26.8% overall, ranging from 6.8% (DUPILUMAB) to 46.2% (RITUXIMAB): the target biologic is a strong baseline predictor and its effect is entangled with indication and reporter mix.
2. Rituximab confounding: oncology-indication reports (35.7% of rituximab reports) have severe rate 52.8% and death rate 19.7% vs 44.2% / 15.6% for autoimmune indications. Models and PRR/ROR signals for rituximab must be stratified by indication group / oncology_context.
3. 26.7% of rituximab reports have no usable indication, so the oncology/autoimmune split is only partially observable (residual confounding).
4. Reporter bias: consumers file 34.4% of reports with severe rate 18.7% vs 30.8% for health professionals; reporter_qualification is a reporting-process feature, not a patient-risk factor.
5. Missingness is substantial: age 42.8%, weight 82.0%, sex 17.0%, unknown/other indication 32.5%, unknown route 33.0%. Missingness indicators should be model features and imputation must be fit on the training split only.
6. Concomitant anti-infectives are associated with severe rate 60.2% vs 22.7% without; many are likely given to TREAT the reported infection (reverse causality), so this flag needs clinical review before use as a triage feature.
7. Severe rate by immunosuppression burden: 0 -> 16.5% (n=17838), 1 -> 31.8% (n=4708), 2 -> 39.8% (n=2827), 3 -> 43.0% (n=2320), 4 -> 62.9% (n=2331), 5 -> 80.0% (n=25).
8. 11.8% of reaction rows are product/process PTs (e.g. 'Drug ineffective', 'Product dose omission issue', 'Off label use'); Module 2 disproportionality should report clinical PTs separately.
9. 5374 reports (17.9%) mention 2+ cohort biologics (switching / prior-failure histories); each is kept once with a primary target_biologic and n_target_biologics > 1, so no safetyreportid spans two splits (overlap = 0).
10. Long-history cluster: 2873 reports (9.6%) list >= 4 cohort biologics, 92.1% from CA, median 35.0 concomitant drugs, severe rate 56.5% vs 23.6% for the rest. These look like repeatedly reported treatment histories; they inflate polypharmacy/immunosuppression-burden associations and should be flagged (n_target_biologics) or down-weighted in modelling and disproportionality analysis.
11. Severe rate by receive year: 2021: 24.6%, 2022: 22.4%, 2023: 25.5%, 2024: 29.9%, 2025: 31.8%. Temporal drift between train (2021-2023) and test (2025) should be monitored.
12. Sampling: a fixed per-quarter cap gives very different sampling fractions per drug (ADALIMUMAB 1.8%, INFLIXIMAB 4.5%, ETANERCEPT 5.9%, RITUXIMAB 3.6%, TOCILIZUMAB 7.4%, USTEKINUMAB 9.0%, SECUKINUMAB 5.6%, DUPILUMAB 1.1%); the dataset is balanced across drugs by design, so absolute report volumes must be taken from population_coverage_by_drug, not row counts.

## Reports by drug and receive year

| drug | 2021 | 2022 | 2023 | 2024 | 2025 | total |
|---|---|---|---|---|---|---|
| ADALIMUMAB | 764 | 748 | 804 | 789 | 758 | 3,863 |
| INFLIXIMAB | 749 | 747 | 768 | 711 | 714 | 3,689 |
| ETANERCEPT | 719 | 711 | 764 | 691 | 676 | 3,561 |
| RITUXIMAB | 750 | 761 | 795 | 773 | 741 | 3,820 |
| TOCILIZUMAB | 733 | 775 | 772 | 728 | 709 | 3,717 |
| USTEKINUMAB | 733 | 730 | 708 | 675 | 672 | 3,518 |
| SECUKINUMAB | 798 | 769 | 802 | 723 | 723 | 3,815 |
| DUPILUMAB | 803 | 808 | 811 | 824 | 820 | 4,066 |


### Population coverage (all FAERS reports available in openFDA for the same slices)

| drug | available | fetched | sampling_fraction |
|---|---|---|---|
| ADALIMUMAB | 219,724 | 4,000 | 1.8% |
| INFLIXIMAB | 89,846 | 4,000 | 4.5% |
| ETANERCEPT | 67,531 | 4,000 | 5.9% |
| RITUXIMAB | 111,532 | 4,000 | 3.6% |
| TOCILIZUMAB | 53,804 | 4,000 | 7.4% |
| USTEKINUMAB | 44,415 | 4,000 | 9.0% |
| SECUKINUMAB | 71,706 | 4,000 | 5.6% |
| DUPILUMAB | 368,891 | 4,000 | 1.1% |


## Severe-outcome rate by drug and year

severe_outcome = hospitalization OR life-threatening OR death.


| drug | 2021 | 2022 | 2023 | 2024 | 2025 | all_years |
|---|---|---|---|---|---|---|
| ADALIMUMAB | 29.2% | 19.9% | 27.9% | 31.7% | 29.5% | 27.7% |
| INFLIXIMAB | 28.8% | 25.4% | 27.3% | 37.1% | 38.5% | 31.3% |
| ETANERCEPT | 19.8% | 17.3% | 20.0% | 28.5% | 35.6% | 24.0% |
| RITUXIMAB | 44.8% | 47.4% | 48.5% | 43.5% | 46.8% | 46.2% |
| TOCILIZUMAB | 32.1% | 32.0% | 39.5% | 42.4% | 41.2% | 37.4% |
| USTEKINUMAB | 20.1% | 17.0% | 16.2% | 22.8% | 27.1% | 20.5% |
| SECUKINUMAB | 16.5% | 14.9% | 16.3% | 26.0% | 34.0% | 21.3% |
| DUPILUMAB | 6.7% | 5.3% | 7.8% | 8.9% | 5.1% | 6.8% |


## Individual outcome rates by drug

| drug | severe_outcome | hosp | life_threatening | death | disability | serious |
|---|---|---|---|---|---|---|
| ADALIMUMAB | 27.7% | 23.1% | 3.1% | 6.1% | 3.9% | 66.5% |
| INFLIXIMAB | 31.3% | 27.9% | 5.1% | 6.0% | 5.4% | 90.5% |
| ETANERCEPT | 24.0% | 18.2% | 6.0% | 9.1% | 6.8% | 56.3% |
| RITUXIMAB | 46.2% | 34.5% | 8.2% | 16.5% | 5.0% | 90.1% |
| TOCILIZUMAB | 37.4% | 28.1% | 9.7% | 15.3% | 10.7% | 72.0% |
| USTEKINUMAB | 20.5% | 16.9% | 5.0% | 5.2% | 5.6% | 47.6% |
| SECUKINUMAB | 21.3% | 17.8% | 7.9% | 8.3% | 7.5% | 48.0% |
| DUPILUMAB | 6.8% | 6.1% | 0.2% | 0.7% | 0.5% | 15.4% |


## Temporal split (train 2021-2023 / val 2024 / test 2025)

| split | n | severe_rate | death_rate | share |
|---|---|---|---|---|
| train | 18,322 | 24.1% | 6.0% | 61.0% |
| val | 5,914 | 29.9% | 11.2% | 19.7% |
| test | 5,813 | 31.8% | 12.9% | 19.4% |



| drug | train | val | test |
|---|---|---|---|
| ADALIMUMAB | 2,316 | 789 | 758 |
| INFLIXIMAB | 2,264 | 711 | 714 |
| ETANERCEPT | 2,194 | 691 | 676 |
| RITUXIMAB | 2,306 | 773 | 741 |
| TOCILIZUMAB | 2,280 | 728 | 709 |
| USTEKINUMAB | 2,171 | 675 | 672 |
| SECUKINUMAB | 2,369 | 723 | 723 |
| DUPILUMAB | 2,422 | 824 | 820 |


safetyreportids present in more than one split: **0**


## Missingness

| field | missing |
|---|---|
| age_years | 42.8% |
| sex | 17.0% |
| weight_kg | 82.0% |
| reporter_qualification | 0.7% |
| reporter_country | 1.6% |
| target_drug_role | 0.0% |
| indication_raw | 4.8% |
| indication_unknown_or_other | 32.5% |
| target_route_unknown | 33.0% |



| drug | age_years | sex | weight_kg | indication_unknown_or_other |
|---|---|---|---|---|
| ADALIMUMAB | 48.2% | 11.0% | 81.8% | 30.1% |
| INFLIXIMAB | 46.3% | 37.1% | 72.0% | 22.9% |
| ETANERCEPT | 33.5% | 13.8% | 85.3% | 38.0% |
| RITUXIMAB | 37.6% | 27.7% | 81.9% | 26.7% |
| TOCILIZUMAB | 42.5% | 13.8% | 75.7% | 38.7% |
| USTEKINUMAB | 46.4% | 20.5% | 86.6% | 46.7% |
| SECUKINUMAB | 56.5% | 9.6% | 84.9% | 36.1% |
| DUPILUMAB | 31.8% | 3.7% | 87.6% | 22.9% |


## Demographics and reporters

| age_years | value |
|---|---|
| n | 17,188 |
| mean | 51.55 |
| median | 54.00 |
| p05 | 15.00 |
| p95 | 80.00 |
| pct_pediatric_lt18 | 0.07 |



| sex | share |
|---|---|
| F | 55.1% |
| M | 27.9% |
| nan | 17.0% |



| reporter | n | severe_rate | share |
|---|---|---|---|
| Other health professional | 11,212 | 32.2% | 37.3% |
| Consumer/non-HCP | 10,349 | 18.7% | 34.4% |
| Physician | 7,315 | 29.2% | 24.3% |
| Pharmacist | 939 | 25.4% | 3.1% |
| Missing | 223 | 50.7% | 0.7% |
| Lawyer | 11 | 54.5% | 0.0% |



| country | n |
|---|---|
| US | 15,794 |
| CA | 6,829 |
| GB | 923 |
| JP | 629 |
| DE | 580 |
| FR | 520 |
| EU | 496 |
| AU | 379 |
| IT | 306 |
| BR | 299 |


### Reported route of the target biologic

| drug | IM | IV | Oral | Other | SC | Unknown |
|---|---|---|---|---|---|---|
| ADALIMUMAB | 4 | 5 | 9 | 25 | 3,126 | 694 |
| INFLIXIMAB | 0 | 2,675 | 6 | 39 | 94 | 875 |
| ETANERCEPT | 1 | 6 | 10 | 28 | 1,495 | 2,021 |
| RITUXIMAB | 1 | 1,625 | 4 | 58 | 56 | 2,076 |
| TOCILIZUMAB | 0 | 845 | 34 | 114 | 1,430 | 1,294 |
| USTEKINUMAB | 5 | 315 | 0 | 38 | 2,629 | 531 |
| SECUKINUMAB | 13 | 42 | 13 | 133 | 1,790 | 1,824 |
| DUPILUMAB | 3 | 2 | 0 | 8 | 3,454 | 599 |


## Indication groups by drug (row share)

| drug | Ankylosing Spondylitis / Axial SpA | Atopic Dermatitis / Asthma / Eosinophilic | IBD (Crohn's / UC) | Oncology / Lymphoma | Other / Unknown | Psoriasis / Psoriatic Arthritis | Rheumatoid Arthritis / JIA | Vasculitis / SLE / Autoimmune Cytopenias |
|---|---|---|---|---|---|---|---|---|
| ADALIMUMAB | 5.3% | 0.2% | 21.7% | 0.0% | 30.1% | 14.3% | 27.9% | 0.5% |
| INFLIXIMAB | 3.1% | 0.0% | 56.3% | 0.0% | 22.9% | 2.7% | 13.9% | 1.2% |
| ETANERCEPT | 3.9% | 0.1% | 0.0% | 0.1% | 38.0% | 8.6% | 49.0% | 0.4% |
| RITUXIMAB | 0.0% | 0.6% | 0.1% | 35.7% | 26.7% | 0.1% | 18.0% | 19.0% |
| TOCILIZUMAB | 0.1% | 0.1% | 0.1% | 2.7% | 38.7% | 0.3% | 46.9% | 11.3% |
| USTEKINUMAB | 0.1% | 0.1% | 37.5% | 0.0% | 46.7% | 13.2% | 2.4% | 0.1% |
| SECUKINUMAB | 9.4% | 0.0% | 0.0% | 0.0% | 36.1% | 51.1% | 3.4% | 0.1% |
| DUPILUMAB | 0.0% | 75.7% | 0.0% | 0.0% | 22.9% | 1.1% | 0.2% | 0.1% |


### Top raw indications (MedDRA PT)

| indication | n |
|---|---|
| Product used for unknown indication | 5,799 |
| Rheumatoid arthritis | 5,771 |
| Crohn^s disease | 2,825 |
| Psoriasis | 1,907 |
| Dermatitis atopic | 1,762 |
| Psoriatic arthropathy | 1,486 |
| Colitis ulcerative | 1,245 |
| Ankylosing spondylitis | 695 |
| Asthma | 586 |
| Diffuse large B-cell lymphoma | 551 |
| Hidradenitis | 356 |
| Giant cell arteritis | 315 |
| Eczema | 256 |
| COVID-19 | 225 |
| Nasal polyps | 222 |
| Juvenile idiopathic arthritis | 185 |
| Eosinophilic oesophagitis | 130 |
| Inflammatory bowel disease | 113 |
| Still^s disease | 112 |
| COVID-19 pneumonia | 105 |


## Rituximab: oncology vs autoimmune confounding

| context | n | severe_rate | death_rate | mean_age | antineoplastic_rate | share |
|---|---|---|---|---|---|---|
| autoimmune | 1,439 | 44.2% | 15.6% | 54.14 | 1.5% | 37.7% |
| oncology | 1,363 | 52.8% | 19.7% | 61.35 | 84.2% | 35.7% |
| unknown/other | 1,018 | 40.4% | 13.7% | 51.31 | 26.6% | 26.7% |



| oncology_context | n | severe_rate | death_rate |
|---|---|---|---|
| 0 | 2,140 | 42.0% | 14.7% |
| 1 | 1,680 | 51.6% | 18.9% |


## Multi-biologic long-history cluster

| metric | value |
|---|---|
| definition | reports listing >= 4 cohort biologics |
| n | 2,873 |
| share | 0.10 |
| top_countries | {'CA': 2647, 'US': 58, 'FR': 23} |
| median_concomitant_drugs | 35.00 |
| severe_rate | 0.56 |
| severe_rate_rest | 0.24 |


## Concomitant drug classes

| class | prevalence |
|---|---|
| csDMARDs / immunosuppressants | 27.3% |
| Systemic corticosteroids | 25.5% |
| Other biologics / targeted immunomodulators | 21.1% |
| NSAIDs | 15.0% |
| Anticoagulants / antiplatelets | 12.1% |
| Systemic antibiotics / antivirals / antifungals | 10.9% |
| Proton pump inhibitors | 10.8% |
| JAK / TYK2 inhibitors | 9.5% |
| Antineoplastic chemotherapy / targeted oncology | 5.6% |


### Prevalence by drug

| drug | systemic_corticosteroid | csdmard_immunosuppressant | jak_inhibitor | nsaid | ppi | anticoagulant_antiplatelet | anti_infective | other_biologic_targeted | antineoplastic |
|---|---|---|---|---|---|---|---|---|---|
| ADALIMUMAB | 13.5% | 19.2% | 6.5% | 10.0% | 7.4% | 6.8% | 5.5% | 18.2% | 0.3% |
| INFLIXIMAB | 33.4% | 33.7% | 10.5% | 15.2% | 11.8% | 11.6% | 11.1% | 25.5% | 1.3% |
| ETANERCEPT | 20.4% | 31.3% | 14.3% | 18.1% | 11.7% | 11.9% | 9.8% | 26.5% | 0.5% |
| RITUXIMAB | 58.1% | 54.2% | 7.5% | 22.2% | 14.9% | 23.0% | 19.9% | 18.4% | 37.7% |
| TOCILIZUMAB | 42.7% | 43.6% | 20.8% | 27.0% | 20.3% | 23.3% | 22.6% | 39.1% | 4.6% |
| USTEKINUMAB | 13.9% | 14.6% | 9.0% | 8.6% | 7.8% | 8.5% | 6.7% | 18.0% | 0.1% |
| SECUKINUMAB | 16.2% | 21.6% | 7.7% | 16.9% | 9.9% | 9.4% | 8.5% | 21.6% | 0.0% |
| DUPILUMAB | 6.8% | 2.2% | 1.0% | 2.5% | 3.6% | 2.7% | 3.4% | 3.4% | 0.1% |


### Severe rate with vs without each class

| class | with | without | n_with |
|---|---|---|---|
| systemic_corticosteroid | 47.1% | 19.8% | 7,667 |
| csdmard_immunosuppressant | 45.4% | 19.8% | 8,215 |
| jak_inhibitor | 56.3% | 23.7% | 2,855 |
| nsaid | 52.9% | 22.2% | 4,495 |
| ppi | 58.6% | 22.9% | 3,259 |
| anticoagulant_antiplatelet | 58.7% | 22.4% | 3,625 |
| anti_infective | 60.2% | 22.7% | 3,271 |
| other_biologic_targeted | 44.9% | 21.9% | 6,339 |
| antineoplastic | 53.9% | 25.1% | 1,695 |


### Severe rate by immunosuppression burden

| burden | n | severe_rate |
|---|---|---|
| 0 | 17,838 | 16.5% |
| 1 | 4,708 | 31.8% |
| 2 | 2,827 | 39.8% |
| 3 | 2,320 | 43.0% |
| 4 | 2,331 | 62.9% |
| 5 | 25 | 80.0% |


### Top concomitant drugs

| drug | n |
|---|---|
| METHOTREXATE | 4,954 |
| PREDNISONE | 4,948 |
| ADALIMUMAB | 3,685 |
| ACETAMINOPHEN | 3,083 |
| LEFLUNOMIDE | 3,079 |
| ABATACEPT | 2,874 |
| FOLIC ACID | 2,865 |
| ETANERCEPT | 2,807 |
| SULFASALAZINE | 2,719 |
| RITUXIMAB | 2,655 |
| INFLIXIMAB | 2,623 |
| GOLIMUMAB | 2,507 |
| CETIRIZINE HYDROCHLORIDE | 2,425 |
| CERTOLIZUMAB PEGOL | 2,392 |
| HYDROXYCHLOROQUINE SULFATE | 2,323 |
| TOFACITINIB CITRATE | 2,310 |
| ALENDRONATE SODIUM | 2,258 |
| TOCILIZUMAB | 2,069 |
| DESOXIMETASONE | 2,037 |
| HYDROXYCHLOROQUINE | 1,892 |
| PHTHALYLSULFATHIAZOLE | 1,815 |
| CHOLECALCIFEROL | 1,596 |
| CORTISONE ACETATE | 1,509 |
| USTEKINUMAB | 1,482 |
| DICLOFENAC SODIUM | 1,467 |


Concomitant drugs per report: mean 6.34, median 0.0, none reported in 50.8%.


## Top MedDRA reactions per drug


### ADALIMUMAB (Anti-TNF; HUMIRA)

| reaction_pt | n | pct_reports |
|---|---|---|
| Drug ineffective | 469 | 12.1% |
| Pain | 314 | 8.1% |
| Arthralgia | 292 | 7.6% |
| Off label use | 291 | 7.5% |
| Rheumatoid arthritis | 224 | 5.8% |
| Fatigue | 222 | 5.8% |
| Rash | 166 | 4.3% |
| Crohn^s disease | 159 | 4.1% |
| Condition aggravated | 152 | 3.9% |
| Headache | 152 | 3.9% |


### INFLIXIMAB (Anti-TNF; REMICADE)

| reaction_pt | n | pct_reports |
|---|---|---|
| Off label use | 1,347 | 36.5% |
| Condition aggravated | 770 | 20.9% |
| Drug ineffective | 657 | 17.8% |
| Intentional product use issue | 551 | 14.9% |
| Arthralgia | 460 | 12.5% |
| Pain | 421 | 11.4% |
| Fatigue | 407 | 11.0% |
| Inappropriate schedule of product administration | 371 | 10.1% |
| Rheumatoid arthritis | 315 | 8.5% |
| Infusion related reaction | 290 | 7.9% |


### ETANERCEPT (Anti-TNF; ENBREL)

| reaction_pt | n | pct_reports |
|---|---|---|
| Drug ineffective | 590 | 16.6% |
| Pain | 467 | 13.1% |
| Rheumatoid arthritis | 395 | 11.1% |
| Off label use | 393 | 11.0% |
| Arthralgia | 339 | 9.5% |
| Fatigue | 332 | 9.3% |
| Joint swelling | 311 | 8.7% |
| Rash | 301 | 8.5% |
| Abdominal discomfort | 250 | 7.0% |
| Alopecia | 249 | 7.0% |


### RITUXIMAB (Anti-CD20; RITUXAN)

| reaction_pt | n | pct_reports |
|---|---|---|
| Off label use | 1,116 | 29.2% |
| Drug ineffective | 492 | 12.9% |
| Fatigue | 310 | 8.1% |
| Pain | 308 | 8.1% |
| Rheumatoid arthritis | 276 | 7.2% |
| Pneumonia | 271 | 7.1% |
| COVID-19 | 269 | 7.0% |
| Disease progression | 228 | 6.0% |
| Rash | 224 | 5.9% |
| Infusion related reaction | 220 | 5.8% |


### TOCILIZUMAB (Anti-IL-6R; ACTEMRA)

| reaction_pt | n | pct_reports |
|---|---|---|
| Off label use | 890 | 23.9% |
| Drug ineffective | 786 | 21.1% |
| Pain | 640 | 17.2% |
| Rheumatoid arthritis | 605 | 16.3% |
| Fatigue | 565 | 15.2% |
| Arthralgia | 541 | 14.5% |
| Joint swelling | 533 | 14.3% |
| Rash | 459 | 12.3% |
| Alopecia | 444 | 11.9% |
| Abdominal discomfort | 434 | 11.7% |


### USTEKINUMAB (Anti-IL-12/23; STELARA)

| reaction_pt | n | pct_reports |
|---|---|---|
| Product dose omission issue | 838 | 23.8% |
| Drug ineffective | 484 | 13.8% |
| Off label use | 463 | 13.2% |
| Fatigue | 251 | 7.1% |
| Crohn^s disease | 235 | 6.7% |
| Rash | 235 | 6.7% |
| Infusion related reaction | 223 | 6.3% |
| Pain | 220 | 6.2% |
| Condition aggravated | 217 | 6.2% |
| Arthralgia | 200 | 5.7% |


### SECUKINUMAB (Anti-IL-17A; COSENTYX)

| reaction_pt | n | pct_reports |
|---|---|---|
| Drug ineffective | 652 | 17.1% |
| Psoriasis | 499 | 13.1% |
| Pain | 497 | 13.0% |
| Arthralgia | 424 | 11.1% |
| Fatigue | 320 | 8.4% |
| Psoriatic arthropathy | 312 | 8.2% |
| Condition aggravated | 307 | 8.1% |
| Rash | 274 | 7.2% |
| Pruritus | 252 | 6.6% |
| Malaise | 248 | 6.5% |


### DUPILUMAB (Anti-IL-4Ra; DUPIXENT)

| reaction_pt | n | pct_reports |
|---|---|---|
| Pruritus | 468 | 11.5% |
| Product use in unapproved indication | 369 | 9.1% |
| Dermatitis atopic | 346 | 8.5% |
| Rash | 302 | 7.4% |
| Injection site pain | 289 | 7.1% |
| Drug ineffective | 276 | 6.8% |
| Product dose omission issue | 264 | 6.5% |
| Eczema | 234 | 5.8% |
| Dry skin | 210 | 5.2% |
| Arthralgia | 176 | 4.3% |


Product/process PTs make up 11.8% of reaction rows; 10.6% of reports carry only such PTs.

