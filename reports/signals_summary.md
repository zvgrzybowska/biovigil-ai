# BioVigil AI - Milestone 2B: disproportionality signals

_Generated 2026-11-26T18:01:25+00:00. Disproportionality measures reporting association in spontaneous reports; it is hypothesis-generating and does not establish causality or incidence._

## Method

- **Comparator**: Intra-cohort comparator: each biologic is compared with the other 7 autoimmune biologics in this BioVigil FAERS sample, not with all of FAERS. Reports are attributed to their primary target_biologic.
- **Unit**: report-level unique (safetyreportid, reaction_pt); report attributed to its primary target_biologic.
- **PRR** = [a/(a+b)] / [c/(c+d)], **ROR** = ad/bc; 95% Wald CI on log scale; Haldane-Anscombe +0.5 on all cells if any cell is 0.
- **chi2**: Pearson chi-squared with Yates continuity correction (Evans et al., 2001).
- **IC**: IC = log2((a+0.5)/(E+0.5)), E=(a+b)(a+c)/N; IC025 = IC - 3.3(a+0.5)^-0.5 - 2(a+0.5)^-1.5 (Noren et al. analytical approximation, WHO-UMC shrinkage).
- **Flags**: Evans = a >= 3 and PRR >= 2 and chi2_yates >= 4; IC = IC025 > 0; strong = Evans AND IC025 > 0.
- **Reportable clinical PT**: pt_category == clinical and the PT is not the drug's own dominant indication (confounding by indication).
- **Cohorts**: `full` = All reports; `autoimmune_only` = oncology_context == 0 (controls rituximab oncology confounding); `no_long_history` = n_target_biologics < 4 (removes the CA multi-biologic long-history cluster).
- **FDA label tags**: `boxed_warning` = PT matched in Boxed Warning; `warnings_or_ar` = matched in Warnings & Precautions or Adverse Reactions; `unmatched_review` = clinical PT not found in label - needs pharmacist review; `not_clinical` = product/process or inefficacy PT.

## Signal counts (reportable clinical PTs)

| drug | full strong (boxed/W&P-AR/unmatched) | autoimmune_only strong (boxed/W&P-AR/unmatched) | no_long_history strong (boxed/W&P-AR/unmatched) |
|---|---|---|---|
| ADALIMUMAB | 68 (1/10/57) | 66 (2/10/54) | 77 (1/10/66) |
| INFLIXIMAB | 148 (24/14/110) | 137 (24/15/98) | 162 (26/18/118) |
| ETANERCEPT | 50 (5/5/40) | 42 (5/3/34) | 58 (4/8/46) |
| RITUXIMAB | 196 (9/78/109) | 173 (4/56/113) | 198 (10/81/107) |
| TOCILIZUMAB | 245 (20/44/181) | 242 (22/44/176) | 225 (29/35/161) |
| USTEKINUMAB | 16 (0/3/13) | 13 (0/2/11) | 12 (0/2/10) |
| SECUKINUMAB | 115 (0/8/107) | 107 (0/8/99) | 102 (0/8/94) |
| DUPILUMAB | 63 (0/22/41) | 60 (0/21/39) | 67 (0/23/44) |

Cohort sizes: full = 30,049 reports, autoimmune_only = 28,016 reports, no_long_history = 27,176 reports.

## Clinical sanity checks

Best-matching PT per expected label / class effect (full cohort), plus whether any matching PT is a strong signal in each cohort.

| drug | expected effect | PTs seen | best PT | a | PRR | IC025 | label tag | strong: full | strong: autoimmune_only | strong: no_long_history |
|---|---|---|---|---|---|---|---|---|---|---|
| DUPILUMAB | Conjunctivitis / keratitis | 5 | Conjunctivitis | 40 | 7.75 | 1.44 | warnings_or_ar | yes | yes | yes |
| INFLIXIMAB | Infusion related reaction | 1 | Infusion related reaction | 290 | 1.65 | 0.42 | warnings_or_ar | no | no | yes |
| RITUXIMAB | Infusion related reaction | 1 | Infusion related reaction | 220 | 1.14 | -0.06 | boxed_warning | no | no | yes |
| RITUXIMAB | PML | 2 | Progressive multifocal leukoencephalopathy | 19 | 13.05 | 1.45 | boxed_warning | yes | yes | yes |
| RITUXIMAB | Hepatitis B reactivation | 4 | Hepatitis B reactivation | 16 | 12.21 | 1.32 | boxed_warning | yes | no | yes |
| RITUXIMAB | Serious infections (pneumonia / sepsis) | 3 | Septic shock | 50 | 5.05 | 1.23 | warnings_or_ar | yes | yes | yes |
| RITUXIMAB | Hypogammaglobulinaemia | 1 | Hypogammaglobulinaemia | 41 | 40.22 | 2.13 | warnings_or_ar | yes | yes | yes |
| ADALIMUMAB | Tuberculosis | 9 | Latent tuberculosis | 5 | 2.26 | -0.72 | boxed_warning | no | no | no |
| INFLIXIMAB | Tuberculosis | 8 | Disseminated tuberculosis | 10 | 17.86 | 1.17 | boxed_warning | yes | yes | yes |
| ETANERCEPT | Tuberculosis | 8 | Tuberculin test positive | 3 | 2.48 | -1.20 | boxed_warning | no | no | no |
| ADALIMUMAB | Serious infections | 2 | Pneumonia | 114 | 0.70 | -0.76 | boxed_warning | no | no | no |
| INFLIXIMAB | Serious infections | 2 | Pneumonia | 164 | 1.12 | -0.12 | boxed_warning | no | no | no |
| SECUKINUMAB | IBD (Crohn's / colitis) | 9 | Inflammatory bowel disease | 14 | 2.75 | 0.21 | warnings_or_ar | yes | yes | yes |
| SECUKINUMAB | Candidiasis | 4 | Oral candidiasis | 9 | 2.06 | -0.34 | warnings_or_ar | no | no | no |
| TOCILIZUMAB | Serious infections | 3 | Sepsis | 66 | 2.42 | 0.62 | boxed_warning | yes | yes | yes |
| TOCILIZUMAB | Neutropenia / lipids | 13 | Blood cholesterol increased | 187 | 2.44 | 0.81 | warnings_or_ar | yes | yes | yes |

A known effect can fail to signal against an intra-cohort comparator when it is shared by the other biologics (e.g. serious infections / TB for every anti-TNF and tocilizumab): the background already carries the same risk. Infusion-related reactions are a second, data-quality case: the CA long-history cluster lists infusion reactions under SC drugs (etanercept, adalimumab, secukinumab), which inflates the comparator; once the cluster is removed (`no_long_history`) the expected infliximab and rituximab infusion-reaction signals appear.

## Boxed Warning recovery check (full cohort)

| drug | boxed concept | in boxed text | PTs reported | reports | PTs signalling | recovered | top PT | a | PRR | IC025 | signalling PTs |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ADALIMUMAB | serious_infection | yes | 150 | 1217 | 4 | yes | Post procedural infection | 13 | 3.04 | 0.26 | Post procedural infection, Chronic sinusitis, Infection susceptibility increased, Staphylococcal skin infection |
| ADALIMUMAB | tuberculosis | yes | 12 | 34 | 0 | no | Tuberculosis | 11 | 1.18 | -0.82 | - |
| ADALIMUMAB | malignancy | yes | 82 | 197 | 0 | no | Breast cancer stage III | 23 | 0.59 | -1.37 | - |
| INFLIXIMAB | serious_infection | yes | 178 | 2025 | 32 | yes | Sinusitis bacterial | 16 | 114.33 | 1.83 | Sinusitis bacterial, Clostridium difficile infection, Abscess, Streptococcal infection, Anal abscess, Histoplasmosis |
| INFLIXIMAB | tuberculosis | yes | 13 | 56 | 5 | yes | Disseminated tuberculosis | 10 | 17.86 | 1.17 | Disseminated tuberculosis, Tuberculosis, Mycobacterium marinum infection, Mycobacterium chelonae infection, Pulmonary tuberculosis |
| INFLIXIMAB | malignancy | yes | 97 | 312 | 7 | yes | Malignant melanoma | 13 | 6.19 | 0.84 | Malignant melanoma, Skin cancer, Epstein-Barr virus associated lymphoma, Basal cell carcinoma, Breast cancer, Squamous cell carcinoma |
| ETANERCEPT | serious_infection | yes | 113 | 1600 | 6 | yes | Infection | 214 | 1.57 | 0.33 | Infection, Lower respiratory tract infection, Helicobacter infection, Sinusitis, Bronchitis, Respiratory tract infection viral |
| ETANERCEPT | tuberculosis | yes | 10 | 21 | 0 | no | Tuberculosis | 8 | 0.90 | -1.34 | - |
| ETANERCEPT | malignancy | yes | 84 | 313 | 9 | yes | Neoplasm malignant | 41 | 2.46 | 0.53 | Neoplasm malignant, Lung neoplasm malignant, Non-Hodgkin^s lymphoma, Extranodal marginal zone B-cell lymphoma (MALT type), Breast cancer, Prostate cancer |
| TOCILIZUMAB | serious_infection | yes | 175 | 2604 | 32 | yes | Bronchopulmonary aspergillosis | 19 | 9.61 | 1.32 | Bronchopulmonary aspergillosis, Pneumonia bacterial, Helicobacter infection, Septic shock, Sinusitis, Lower respiratory tract infection |
| TOCILIZUMAB | tuberculosis | yes | 8 | 19 | 1 | yes | Atypical mycobacterial infection | 4 | 5.67 | -0.29 | Atypical mycobacterial infection |
| RITUXIMAB | infusion_reaction | yes | 17 | 284 | 2 | yes | Cytokine release syndrome | 37 | 4.54 | 1.06 | Cytokine release syndrome, Infusion related hypersensitivity reaction |
| RITUXIMAB | mucocutaneous | yes | 5 | 164 | 1 | yes | Dermatitis bullous | 3 | 6.87 | -0.60 | Dermatitis bullous |
| RITUXIMAB | hepatitis_b | yes | 4 | 27 | 2 | yes | Hepatitis B reactivation | 16 | 12.21 | 1.32 | Hepatitis B reactivation, Hepatitis B |
| RITUXIMAB | pml | yes | 2 | 26 | 2 | yes | Progressive multifocal leukoencephalopathy | 19 | 13.05 | 1.45 | Progressive multifocal leukoencephalopathy, JC virus infection |

Recovered 12/15 headline Boxed Warning concepts (Evans or IC025 > 0 on at least one mapped PT).

## Top clinical signals per biologic (full cohort, strong, excluding the drug's own indication)

### ADALIMUMAB (Anti-TNF; HUMIRA)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| Injection site haemorrhage | 108 | 7.25 (5.54-9.49) | 7.43 (5.65-9.76) | 279.6 | 1.67 | warnings_or_ar | injection_site |
| Injection site discharge | 24 | 13.56 (6.79-27.09) | 13.64 (6.81-27.29) | 88.4 | 1.57 | warnings_or_ar | injection_site |
| Macular degeneration | 25 | 8.92 (4.92-16.18) | 8.97 (4.94-16.30) | 72.1 | 1.38 | unmatched_review | - |
| Injection site papule | 11 | 24.86 (6.94-89.05) | 24.92 (6.95-89.38) | 48.3 | 1.30 | warnings_or_ar | injection_site |
| Rotator cuff syndrome | 19 | 8.05 (4.14-15.64) | 8.08 (4.15-15.73) | 50.0 | 1.19 | unmatched_review | - |
| Obstruction | 12 | 11.62 (4.58-29.50) | 11.65 (4.59-29.62) | 38.6 | 1.11 | unmatched_review | - |
| Hidradenitis | 43 | 4.11 (2.82-5.99) | 4.14 (2.83-6.06) | 60.9 | 1.01 | warnings_or_ar | - |
| Large intestinal haemorrhage | 7 | 47.45 (5.84-385.56) | 47.54 (5.85-386.46) | 33.4 | 0.99 | unmatched_review | - |
| Female genital tract fistula | 9 | 15.25 (4.70-49.50) | 15.29 (4.70-49.66) | 32.0 | 0.99 | unmatched_review | - |
| Coronary artery occlusion | 10 | 11.30 (4.11-31.07) | 11.32 (4.11-31.18) | 30.9 | 0.96 | unmatched_review | - |

### INFLIXIMAB (Anti-TNF; REMICADE)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| Anal fissure | 48 | 34.30 (17.37-67.73) | 34.74 (17.56-68.72) | 261.5 | 2.19 | unmatched_review | - |
| Drug specific antibody present | 59 | 13.60 (8.82-20.98) | 13.80 (8.92-21.35) | 233.0 | 1.93 | unmatched_review | - |
| Aphthous ulcer | 45 | 14.62 (8.79-24.31) | 14.78 (8.87-24.65) | 182.8 | 1.89 | unmatched_review | - |
| Haematochezia | 130 | 8.60 (6.68-11.08) | 8.88 (6.86-11.49) | 395.5 | 1.84 | unmatched_review | - |
| Sinusitis bacterial | 16 | 114.33 (15.17-861.84) | 114.82 (15.22-866.07) | 98.3 | 1.83 | boxed_warning | serious_infection |
| Poor venous access | 44 | 13.10 (7.98-21.52) | 13.25 (8.05-21.81) | 169.1 | 1.83 | unmatched_review | - |
| Faecal calprotectin increased | 41 | 13.32 (7.94-22.33) | 13.46 (8.01-22.61) | 158.6 | 1.81 | unmatched_review | - |
| Fistula | 59 | 10.28 (6.91-15.29) | 10.43 (6.99-15.57) | 199.1 | 1.79 | warnings_or_ar | - |
| Defaecation urgency | 27 | 14.84 (7.66-28.74) | 14.94 (7.70-28.99) | 108.3 | 1.70 | unmatched_review | - |
| Clostridium difficile infection | 50 | 8.93 (5.90-13.52) | 9.04 (5.96-13.72) | 153.0 | 1.66 | boxed_warning | serious_infection |

### ETANERCEPT (Anti-TNF; ENBREL)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| BRASH syndrome | 6 | 96.68 (5.45-1715.71) | 96.85 (5.45-1719.55) | 36.6 | 1.01 | unmatched_review | - |
| Dermatomyositis | 8 | 11.90 (3.90-36.36) | 11.93 (3.90-36.47) | 26.2 | 0.85 | unmatched_review | - |
| Amaurosis fugax | 15 | 5.31 (2.74-10.30) | 5.33 (2.75-10.35) | 27.9 | 0.83 | unmatched_review | - |
| Haemorrhagic stroke | 18 | 4.62 (2.57-8.30) | 4.64 (2.57-8.35) | 29.0 | 0.82 | unmatched_review | - |
| Tendon disorder | 9 | 8.37 (3.23-21.68) | 8.39 (3.23-21.75) | 23.7 | 0.78 | unmatched_review | - |
| Renal artery stenosis | 5 | 81.80 (4.52-1479.04) | 81.93 (4.53-1481.93) | 29.2 | 0.77 | unmatched_review | - |
| Altered state of consciousness | 17 | 4.36 (2.40-7.93) | 4.38 (2.40-7.97) | 25.4 | 0.74 | unmatched_review | - |
| Haematemesis | 17 | 4.22 (2.33-7.63) | 4.23 (2.33-7.68) | 24.4 | 0.71 | unmatched_review | - |
| Dyslipidaemia | 9 | 6.69 (2.72-16.46) | 6.71 (2.72-16.52) | 19.7 | 0.65 | unmatched_review | lipids |
| Urinary tract disorder | 15 | 4.13 (2.20-7.76) | 4.15 (2.20-7.80) | 20.7 | 0.63 | unmatched_review | - |

### RITUXIMAB (Anti-CD20; RITUXAN)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| Febrile neutropenia | 116 | 66.37 (36.67-120.14) | 68.42 (37.73-124.09) | 696.2 | 2.49 | warnings_or_ar | cytopenia |
| Diffuse large B-cell lymphoma | 54 | 33.71 (17.64-64.40) | 34.18 (17.85-65.42) | 284.3 | 2.18 | warnings_or_ar | malignancy |
| Hypogammaglobulinaemia | 41 | 40.22 (18.06-89.58) | 40.64 (18.22-90.66) | 222.5 | 2.13 | warnings_or_ar | hypogammaglobulinaemia |
| Tumour lysis syndrome | 31 | 53.21 (18.79-150.66) | 53.64 (18.92-152.04) | 174.9 | 2.07 | warnings_or_ar | tumour_lysis |
| Neutropenia | 118 | 13.28 (9.77-18.06) | 13.67 (10.02-18.66) | 454.6 | 2.04 | warnings_or_ar | cytopenia |
| Diffuse large B-cell lymphoma recurrent | 26 | 44.63 (15.58-127.81) | 44.93 (15.67-128.81) | 141.4 | 1.96 | warnings_or_ar | malignancy |
| Blood lactate dehydrogenase increased | 29 | 28.45 (12.47-64.89) | 28.66 (12.54-65.46) | 143.4 | 1.92 | unmatched_review | - |
| Haematotoxicity | 23 | 39.48 (13.66-114.10) | 39.71 (13.73-114.90) | 121.5 | 1.88 | unmatched_review | - |
| Malignant neoplasm progression | 35 | 17.17 (9.24-31.87) | 17.32 (9.31-32.21) | 147.2 | 1.84 | warnings_or_ar | malignancy |
| Neutropenic sepsis | 18 | 61.80 (14.34-266.22) | 62.08 (14.40-267.67) | 100.9 | 1.81 | warnings_or_ar | serious_infection |

### TOCILIZUMAB (Anti-IL-6R; ACTEMRA)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| Cytokine release syndrome | 54 | 9.81 (6.51-14.79) | 9.94 (6.57-15.03) | 175.5 | 1.73 | warnings_or_ar | infusion_reaction |
| Immune effector cell-associated neurotoxicity syndrome | 24 | 14.17 (7.09-28.31) | 14.25 (7.12-28.53) | 93.1 | 1.62 | unmatched_review | - |
| Haemophagocytic lymphohistiocytosis | 37 | 9.36 (5.74-15.28) | 9.45 (5.77-15.45) | 115.2 | 1.59 | unmatched_review | - |
| Drug reaction with eosinophilia and systemic symptoms | 23 | 13.58 (6.76-27.26) | 13.66 (6.79-27.47) | 87.1 | 1.58 | warnings_or_ar | eosinophilia |
| Blood pressure systolic abnormal | 37 | 7.94 (4.97-12.68) | 8.01 (5.01-12.83) | 102.4 | 1.49 | unmatched_review | - |
| Blood pressure diastolic abnormal | 42 | 7.08 (4.63-10.85) | 7.15 (4.66-10.99) | 106.6 | 1.45 | unmatched_review | - |
| Bronchopulmonary aspergillosis | 19 | 9.61 (4.82-19.16) | 9.66 (4.84-19.28) | 58.2 | 1.32 | boxed_warning | serious_infection |
| Disability assessment scale score increased | 8 | 120.40 (6.95-2085.60) | 120.68 (6.96-2091.20) | 48.9 | 1.30 | unmatched_review | - |
| Hypofibrinogenaemia | 8 | 120.40 (6.95-2085.60) | 120.68 (6.96-2091.20) | 48.9 | 1.30 | unmatched_review | - |
| Altered state of consciousness | 23 | 7.08 (3.98-12.61) | 7.12 (3.99-12.71) | 56.8 | 1.23 | unmatched_review | - |

### USTEKINUMAB (Anti-IL-12/23; STELARA)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| Injection related reaction | 7 | 26.40 (5.49-127.01) | 26.45 (5.49-127.35) | 31.9 | 0.97 | unmatched_review | - |
| Flat affect | 5 | 82.94 (4.59-1499.54) | 83.06 (4.59-1502.50) | 29.7 | 0.78 | unmatched_review | - |
| Ileal stenosis | 8 | 6.70 (2.59-17.36) | 6.72 (2.59-17.42) | 17.3 | 0.56 | unmatched_review | - |
| Ileectomy | 4 | 67.86 (3.65-1260.08) | 67.94 (3.66-1262.20) | 22.2 | 0.45 | unmatched_review | - |
| Colectomy | 12 | 3.62 (1.82-7.20) | 3.63 (1.82-7.23) | 13.5 | 0.39 | unmatched_review | - |
| Orthostatic hypotension | 5 | 12.57 (3.01-52.57) | 12.59 (3.01-52.69) | 15.4 | 0.37 | unmatched_review | - |
| Abscess intestinal | 8 | 5.03 (2.06-12.29) | 5.04 (2.06-12.33) | 12.9 | 0.37 | warnings_or_ar | serious_infection |
| Gastrointestinal inflammation | 12 | 3.48 (1.76-6.89) | 3.49 (1.76-6.92) | 12.7 | 0.36 | unmatched_review | - |
| Rectal abscess | 6 | 6.46 (2.17-19.22) | 6.47 (2.17-19.27) | 11.8 | 0.27 | warnings_or_ar | serious_infection |
| Intestinal stenosis | 9 | 3.57 (1.62-7.89) | 3.58 (1.62-7.92) | 9.4 | 0.19 | unmatched_review | - |

### SECUKINUMAB (Anti-IL-17A; COSENTYX)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| Skin plaque | 69 | 19.77 (12.44-31.42) | 20.12 (12.63-32.05) | 312.8 | 2.10 | unmatched_review | - |
| Macule | 12 | 171.87 (10.18-2902.31) | 172.44 (10.21-2912.99) | 74.9 | 1.65 | unmatched_review | - |
| Skin lesion | 61 | 8.22 (5.68-11.91) | 8.34 (5.74-12.12) | 173.2 | 1.64 | unmatched_review | - |
| Seborrhoeic keratosis | 10 | 144.37 (8.46-2463.27) | 144.77 (8.48-2471.03) | 61.1 | 1.49 | unmatched_review | - |
| Papule | 22 | 10.09 (5.24-19.42) | 10.14 (5.25-19.56) | 68.9 | 1.40 | unmatched_review | - |
| Pain of skin | 30 | 7.37 (4.41-12.32) | 7.42 (4.43-12.43) | 76.4 | 1.35 | unmatched_review | - |
| Neurologic neglect syndrome | 14 | 13.75 (5.55-34.05) | 13.80 (5.57-34.21) | 50.5 | 1.29 | unmatched_review | - |
| Lentigo | 8 | 116.87 (6.75-2024.48) | 117.13 (6.76-2029.78) | 47.4 | 1.27 | unmatched_review | - |
| Carotid artery thrombosis | 13 | 14.90 (5.67-39.18) | 14.95 (5.68-39.35) | 48.4 | 1.27 | unmatched_review | - |
| Personality disorder | 13 | 14.90 (5.67-39.18) | 14.95 (5.68-39.35) | 48.4 | 1.27 | unmatched_review | - |

### DUPILUMAB (Anti-IL-4Ra; DUPIXENT)

| PT | a | PRR (95% CI) | ROR (95% CI) | chi2 | IC025 | label | concept |
|---|---|---|---|---|---|---|---|
| Dry skin | 210 | 13.29 (10.50-16.81) | 13.96 (10.98-17.74) | 778.3 | 2.08 | unmatched_review | - |
| Dry eye | 111 | 11.44 (8.40-15.58) | 11.73 (8.58-16.04) | 376.9 | 1.91 | warnings_or_ar | conjunctivitis_keratitis |
| Neurodermatitis | 17 | 108.64 (14.46-816.08) | 109.09 (14.51-819.92) | 94.0 | 1.76 | unmatched_review | - |
| Skin swelling | 28 | 19.88 (9.39-42.10) | 20.01 (9.44-42.44) | 117.0 | 1.74 | unmatched_review | - |
| Injection site swelling | 109 | 8.19 (6.18-10.86) | 8.39 (6.31-11.17) | 300.0 | 1.72 | warnings_or_ar | injection_site |
| Eye irritation | 52 | 10.72 (6.88-16.70) | 10.85 (6.94-16.94) | 167.4 | 1.70 | warnings_or_ar | conjunctivitis_keratitis |
| Skin fissures | 55 | 9.25 (6.13-13.97) | 9.36 (6.18-14.17) | 162.0 | 1.64 | unmatched_review | - |
| Skin burning sensation | 46 | 9.48 (6.02-14.93) | 9.58 (6.07-15.12) | 137.0 | 1.60 | unmatched_review | - |
| Ocular hyperaemia | 64 | 6.93 (4.87-9.86) | 7.03 (4.93-10.02) | 153.2 | 1.50 | warnings_or_ar | conjunctivitis_keratitis |
| Lacrimation increased | 30 | 10.09 (5.69-17.91) | 10.16 (5.71-18.06) | 91.4 | 1.49 | unmatched_review | - |

## Sensitivity: rituximab across cohorts

`a / PRR / IC025` per cohort; **bold** = strong signal.

| PT | full | autoimmune_only | no_long_history |
|---|---|---|---|
| Febrile neutropenia | **116 / 66.4 / 2.49** | **5 / 15.1 / 0.65** | **116 / 65.0 / 2.46** |
| Diffuse large B-cell lymphoma | **54 / 33.7 / 2.18** | 1 / 1.7 / -3.35 | **54 / 40.3 / 2.20** |
| Hypogammaglobulinaemia | **41 / 40.2 / 2.13** | **27 / 326.5 / 2.74** | **40 / 44.8 / 2.12** |
| Tumour lysis syndrome | **31 / 53.2 / 2.07** | 2 / 60.4 / -0.66 | **31 / 52.1 / 2.05** |
| Neutropenia | **118 / 13.3 / 2.04** | **21 / 5.1 / 1.13** | **118 / 14.2 / 2.06** |
| Diffuse large B-cell lymphoma recurrent | **26 / 44.6 / 1.96** | - | **26 / 43.7 / 1.94** |
| Blood lactate dehydrogenase increased | **29 / 28.4 / 1.92** | 1 / 2.4 / -3.14 | **29 / 27.9 / 1.90** |
| Haematotoxicity | **23 / 39.5 / 1.88** | **3 / 36.3 / 0.05** | **23 / 38.7 / 1.86** |
| Malignant neoplasm progression | **35 / 17.2 / 1.84** | 3 / 18.1 / -0.08 | **35 / 16.8 / 1.81** |
| Neutropenic sepsis | **18 / 61.8 / 1.81** | 1 / 12.1 / -2.58 | **18 / 60.5 / 1.79** |
| Neutrophil count decreased | **36 / 15.4 / 1.80** | 3 / 4.0 / -0.76 | **35 / 14.7 / 1.76** |
| Post transplant lymphoproliferative disorder | **19 / 43.5 / 1.79** | 2 / 60.4 / -0.66 | **19 / 42.6 / 1.77** |
| Myelosuppression | **28 / 17.5 / 1.75** | **7 / 9.4 / 0.82** | **26 / 19.4 / 1.74** |
| Lymphopenia | **23 / 19.7 / 1.71** | **10 / 17.3 / 1.47** | **23 / 19.3 / 1.68** |
| Mucosal inflammation | **28 / 13.7 / 1.66** | - | **28 / 18.8 / 1.76** |
| Progressive multifocal leukoencephalopathy | **19 / 13.0 / 1.45** | **9 / 10.9 / 1.14** | **19 / 12.8 / 1.43** |
| Hepatitis B reactivation | **16 / 12.2 / 1.32** | 1 / 1.5 / -3.45 | **16 / 17.9 / 1.46** |
| Infusion related reaction | 220 / 1.1 / -0.06 | 203 / 1.9 / 0.57 | **88 / 2.1 / 0.53** |
| Pneumonia | 271 / 2.0 / 0.61 | **197 / 2.6 / 0.97** | **226 / 2.9 / 0.99** |
| COVID-19 | **269 / 2.1 / 0.66** | **155 / 2.1 / 0.71** | **268 / 2.0 / 0.65** |

- Strong in `full` but not in `autoimmune_only` (oncology-driven confounding): Diffuse large B-cell lymphoma, Tumour lysis syndrome, Diffuse large B-cell lymphoma recurrent, Blood lactate dehydrogenase increased, Malignant neoplasm progression, Neutropenic sepsis, Neutrophil count decreased, Post transplant lymphoproliferative disorder, Mucosal inflammation, Hepatitis B reactivation.
- Strong in both (consistent with B-cell depletion itself): Febrile neutropenia, Hypogammaglobulinaemia, Neutropenia, Haematotoxicity, Myelosuppression, Lymphopenia, Progressive multifocal leukoencephalopathy, COVID-19.
- Become strong only after removing the long-history cluster: Infusion related reaction, Pneumonia.

### Strong-signal overlap with the full cohort (all drugs)

| drug | cohort | n full | n subset | shared | Jaccard | examples lost |
|---|---|---|---|---|---|---|
| ADALIMUMAB | autoimmune_only | 68 | 66 | 63 | 0.89 | Dementia, Iridocyclitis, Neck surgery, Polyp, SARS-CoV-2 test positive |
| ADALIMUMAB | no_long_history | 68 | 77 | 61 | 0.73 | Chronic kidney disease, Dehydration, Dementia, Head injury, Polyp |
| INFLIXIMAB | autoimmune_only | 148 | 137 | 133 | 0.88 | Anal incontinence, Dengue fever, Diarrhoea haemorrhagic, Epstein-Barr virus associated lymphoma, Fistula discharge |
| INFLIXIMAB | no_long_history | 148 | 162 | 141 | 0.83 | Dengue fever, Haemoglobin decreased, Herpes zoster, Infusion site reaction, Iron deficiency |
| ETANERCEPT | autoimmune_only | 50 | 42 | 42 | 0.84 | Disability, Drug abuse, Femur fracture, Gastric disorder, Inflammatory pain |
| ETANERCEPT | no_long_history | 50 | 58 | 40 | 0.59 | Anti-cyclic citrullinated peptide antibody, Disability, Femur fracture, Foetal death, Food allergy |
| RITUXIMAB | autoimmune_only | 196 | 173 | 112 | 0.44 | Acute myeloid leukaemia, Anaemia, Aspergillus infection, Bacteraemia, Blood lactate dehydrogenase increased |
| RITUXIMAB | no_long_history | 196 | 198 | 188 | 0.91 | Allergy to chemicals, Crepitations, Gastrointestinal toxicity, Hypercalcaemia, Monocyte count increased |
| TOCILIZUMAB | autoimmune_only | 245 | 242 | 229 | 0.89 | Cerebral infarction, Cytokine release syndrome, Epstein-Barr viraemia, Finger deformity, Hyperbilirubinaemia |
| TOCILIZUMAB | no_long_history | 245 | 225 | 189 | 0.67 | Abdominal discomfort, Amnesia, Ankle arthroplasty, Back injury, Blepharospasm |
| USTEKINUMAB | autoimmune_only | 16 | 13 | 12 | 0.71 | Intestinal anastomosis, Invasive ductal breast carcinoma, Large intestinal ulcer, Therapeutic response changed |
| USTEKINUMAB | no_long_history | 16 | 12 | 12 | 0.75 | Diarrhoea haemorrhagic, Invasive ductal breast carcinoma, Large intestinal ulcer, Therapeutic response changed |
| SECUKINUMAB | autoimmune_only | 115 | 107 | 106 | 0.91 | Ageusia, Anosmia, Burning sensation, Cardiac disorder, Gait disturbance |
| SECUKINUMAB | no_long_history | 115 | 102 | 93 | 0.75 | Adjustment disorder with depressed mood, Adverse reaction, Amnesia, Back disorder, Bone lesion |
| DUPILUMAB | autoimmune_only | 63 | 60 | 60 | 0.95 | Eye pain, Injection site warmth, Sunburn |
| DUPILUMAB | no_long_history | 63 | 67 | 58 | 0.81 | Injection site vesicles, Injection site warmth, Mood altered, Oral herpes, Sunburn |

## Caveats

- Intra-cohort comparator: class effects common to all 8 biologics are attenuated; a missing signal is not evidence of safety.
- The sample is capped per drug-quarter (EDA obs. 12), so the background mix is balanced by design and does not reflect FAERS-wide volumes.
- Indication-related PTs (e.g. Crohn's disease for infliximab) are kept in the parquet but excluded from 'reportable' tables; disease-manifestation PTs not mapped to an indication group (e.g. anal fissure, skin plaque) can still appear and need clinical review.
- `unmatched_review` means the PT text/synonym was not found in the openFDA label sections - it is a prompt for pharmacist review, not a confirmed unlabelled reaction.
