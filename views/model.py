"""Reference page: held-out 2025 evidence for the triage model."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from biovigil.app import charts
from biovigil.app import components as ui
from biovigil.app.data_loader import load_test_predictions
from biovigil.app.shell import DATA, footer, heading, html, page_head, plot

modeling = DATA.modeling
LM, MH = DATA.lm, DATA.mh

preds = load_test_predictions()
tm = modeling["models"]["lgbm_clinical_core"]["test_calibrated"]
raw_ = modeling["models"]["lgbm_clinical_core"]["test_raw"]
nlh = modeling["sensitivity_subsets"]["excluding_long_history"]["primary"]
do = modeling["models"]["lr_drug_only"]["test_calibrated"]
brier_ref = tm["prevalence"] * (1 - tm["prevalence"])


def outranking(y, p) -> tuple[float, float]:
    """Share of severe/non-severe pairs where the severe report scores strictly higher, and share of ties."""
    import numpy as np

    pos, neg = np.sort(p[y == 1]), np.sort(p[y == 0])
    lt = np.searchsorted(neg, pos, side="left").sum()
    le = np.searchsorted(neg, pos, side="right").sum()
    pairs = len(pos) * len(neg)
    return lt / pairs, (le - lt) / pairs


above, ties = outranking(preds["severe_outcome"].to_numpy(), preds["p_calibrated"].to_numpy())

with st.container(key="page"):
    page_head("Can the triage score be trusted?",
              f"Every performance figure on this page comes from {tm['n']:,} reports received in 2025, which the "
              f"model never saw during training; {ui.pct(tm['prevalence'])} of them had a severe outcome. Where a "
              "figure compares with the training years (2021 to 2023), it says so.")
    html(ui.figure_table([
        ("Ranking (AUROC)", f"{tm['auroc']:.3f}",
         f"A severe report scores above a non-severe one in {ui.pct(above)} of pairs and ties in {ui.pct(ties)}; "
         f"AUROC counts a tie as half. Knowing only the drug gets {do['auroc']:.3f}."),
        ("Precision-recall area", f"{tm['auprc']:.3f}",
         f"Against {tm['prevalence']:.3f} for random ordering, the share of reports that are severe."),
        ("Calibration", f"{ui.pct(tm['mean_predicted'])} vs {ui.pct(tm['prevalence'])}",
         f"Mean estimate against the observed severe rate; expected calibration error {tm['ece']:.3f}."),
        ("Brier score", f"{tm['brier']:.3f}",
         f"Lower is better; predicting the average rate for everyone scores {brier_ref:.3f}."),
        ("Without long multi-biologic histories (AUROC)", f"{nlh['auroc']:.3f}",
         f"The {nlh['n']:,} 2025 reports that list fewer than 4 cohort biologics."),
    ]))

    tab_tiers, tab_base, tab_sub, tab_more = st.tabs(
        ["Tiers", "Baselines", "Subgroups", "Diagnostics"], key="model_tabs")

    with tab_tiers:
        heading("Do the tiers and percentages hold up?",
                lede="Observed severe rate per review tier, and predicted against observed risk by decile.")
        r1a, r1b = st.columns(2, gap="large")
        with r1a:
            plot(charts.tier_outcomes(modeling["risk_tiers"]["test"]), key="tiers")
            mh_ = modeling["risk_tiers"]["test"]["moderate_or_high"]
            st.caption(f"Moderate and High together flag {ui.pct(mh_['flag_rate'])} of reports and catch "
                       f"{ui.pct(mh_['sensitivity'])} of the severe ones. "
                       f"{ui.pct(modeling['risk_tiers']['test']['high']['ppv'])} of High-tier reports are severe.")
        with r1b:
            plot(charts.calibration_curve(preds), key="cal")
            st.caption(f"Calibrated on 2024: mean predicted {ui.pct(tm['mean_predicted'])} against "
                       f"{ui.pct(tm['prevalence'])} observed in 2025 (ECE {tm['ece']:.3f}).")

    with tab_base:
        heading("The primary model against simpler baselines",
                lede=(f"AUROC and AUPRC on the same 2025 reports. The primary LightGBM ranks above the drug-only and "
                      f"the clinical logistic regression (AUROC {tm['auroc']:.3f} against {do['auroc']:.3f} and "
                      f"{modeling['models']['lr_clinical_core']['test_calibrated']['auroc']:.3f}); a second "
                      f"gradient-boosting model (HistGB) performs about the same "
                      f"({modeling['models']['hgb_clinical_core']['test_calibrated']['auroc']:.3f})."))
        plot(charts.roc_curves(preds), key="roc")
        r2a, r2b = st.columns(2, gap="large")
        with r2a:
            plot(charts.model_comparison(modeling, "auroc"), key="cmp_auroc")
        with r2b:
            plot(charts.model_comparison(modeling, "auprc"), key="cmp_auprc")

    with tab_sub:
        heading("Subgroup and fairness audit",
                lede="Performance and calibration for each group in the 2025 test set.")
        dims = {"target_biologic": "Biologic", "sex": "Sex", "age_group": "Age group",
                "reporter_qualification": "Reporter", "sensitivity": "Sensitivity subsets"}
        # a dropdown shows every breakdown in full at any width (five segments truncate on a phone)
        dim = st.selectbox("Break down by", list(dims), format_func=dims.get, key="sub_dim", width=260) or "target_biologic"
        # chart and table keep one size for every breakdown, so switching it never moves the page
        g1, g2 = st.columns(2, gap="large")
        with g1:
            plot(charts.subgroup_chart(modeling, dim, "auroc"), key="sub_auroc")
        with g2:
            plot(charts.subgroup_chart(modeling, dim, "rates"), key="sub_rates")
        tbl = charts.subgroup_table(modeling, dim)
        with st.container(key="sub_table"):
            html(ui.data_table(
                ["Subgroup", "Reports", "Observed severe", "Mean predicted", "AUROC", "AUPRC", "Calibration error"],
                [(r.level, f"{int(r.n):,}", ui.pct(r.prevalence), ui.pct(r.mean_predicted),
                  "n/a" if pd.isna(r.auroc) else f"{r.auroc:.3f}", "n/a" if pd.isna(r.auprc) else f"{r.auprc:.3f}",
                  "n/a" if pd.isna(r.ece) else f"{r.ece:.3f}") for r in tbl.itertuples()],
                caption=f"Subgroup metrics by {dims[dim].lower()}",
                widths=[None, "84px", "124px", "124px", "76px", "76px", "132px"]))
        # computed from the figures, so the sentence can never contradict the table above it
        by_drug = charts.subgroup_table(modeling, "target_biologic").dropna(subset=["auroc"]).sort_values("auroc")
        below = int((by_drug["auroc"] < tm["auroc"]).sum())
        lo_, hi_ = by_drug.iloc[0], by_drug.iloc[-1]
        st.caption(f"Within one biologic, AUROC ranges from {lo_.auroc:.2f} ({lo_.level.lower()}) to {hi_.auroc:.2f} "
                   f"({hi_.level.lower()}) around the overall {tm['auroc']:.3f}; {below} of {len(by_drug)} biologics "
                   "rank below it, because drug identity explains part of the overall ranking. Reporter qualification "
                   "is audited here even though it is not a model input.")

    with tab_more:
        heading("Precision-recall, decision curve, excluded shortcuts and feature importance",
                lede="The diagnostics behind the headline figures.")
        d1, d2 = st.columns(2, gap="large")
        with d1:
            plot(charts.pr_curves(preds), key="pr")
        with d2:
            plot(charts.decision_curve(preds, LM, MH), key="dca")
            st.caption("Model-guided review beats reviewing every report or none across the relevant threshold "
                       "range, including both tier cutoffs.")
        d3, d4 = st.columns(2, gap="large")
        with d3:
            plot(charts.ablation_chart(modeling), key="abl")
            st.caption("Change in AUROC with a paired-bootstrap 95% CI. Reporter qualification and country would "
                       "add 0.026 AUROC through a reporting shortcut; "
                       "anti-infectives add 0.001 through protopathic bias. Both stay out of the model.")
        with d4:
            plot(charts.global_shap(modeling["shap_global"], 15), key="gshap")
            st.caption("Bars: mean absolute SHAP value in log-odds; labels: each feature's share of the total.")
        st.caption(f"Severe prevalence rose from 24.2% (2021 to 2023) to 31.8% (2025). Raw scores slightly "
                   f"under-call risk (mean {ui.pct(raw_['mean_predicted'])}, ECE {raw_['ece']:.3f}) before "
                   "calibration.")

    footer()
