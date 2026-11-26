"""BioVigil AI - Clinical Precision Workbench (Milestone 4).

Run with:  uv run streamlit run app.py
"""

from __future__ import annotations

import base64
from typing import Any

import pandas as pd
import streamlit as st

from biovigil.app import charts
from biovigil.app import components as ui
from biovigil.app.data_loader import (
    LABEL_TAGS,
    SIGNAL_COHORTS,
    filter_signals,
    find_brand_image,
    load_bundle,
    load_drug_labels,
    load_manifest,
    load_metrics,
    load_signals,
    load_test_predictions,
)
from biovigil.app.presets import (
    CONCOMITANT_SHORT,
    VIGNETTES,
    VIGNETTES_BY_KEY,
    biologic_display,
    boxed_warning_headline,
    boxed_warning_points,
    build_checklist,
)
from biovigil.config import BIOLOGICS, COHORT, INDICATION_GROUPS, IND_ONC
from biovigil.models.explain import explain_patient
from biovigil.models.features import CONCOMITANT_FLAGS

ICON_PATH = find_brand_image("icon")
LOGO_PATH = find_brand_image("logo")

st.set_page_config(
    page_title="BioVigil AI",
    page_icon=str(ICON_PATH) if ICON_PATH else ":material/health_and_safety:",
    layout="wide",
    initial_sidebar_state="auto",
)

DISCLAIMER = (
    "A pharmacovigilance aid for triaging openFDA FAERS spontaneous reports and monitoring safety signals. "
    "It is not a diagnostic or bedside prognostic tool and does not imply causality or clinical incidence."
)

# ---------------------------------------------------------------------------
# Styling. Tokens: canvas #F8FAFC, ink #0F172A, cobalt #1E3A8A (structure),
# cyan #0891B2 (interaction and focus), rule #E2E8F0, plus the tier colours.
# Public Sans for the interface; Source Serif 4 only for quoted FDA label text.
# ---------------------------------------------------------------------------

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap');
:root {
  --bv-canvas: #F8FAFC; --bv-ink: #0F172A; --bv-cobalt: #1E3A8A; --bv-cyan: #0891B2;
  --bv-rule: #E2E8F0; --bv-slate: #475569; --bv-quiet: #64748B; --bv-paper: #FFFFFF;
  --bv-low: #0F766E; --bv-low-bg: #CCFBF1; --bv-mod: #B45309; --bv-mod-bg: #FEF3C7;
  --bv-high: #B91C1C; --bv-high-bg: #FEE2E2;
  --bv-serif: 'Source Serif 4', 'Iowan Old Style', Georgia, serif;
}
.block-container { padding-top: 1.4rem; padding-bottom: 4rem; max-width: 1440px; }
[data-testid="stHeaderActionElements"] { display: none; }
*:focus-visible { outline: 2px solid var(--bv-cyan) !important; outline-offset: 2px; }

/* header */
.bv-header { display: flex; align-items: center; gap: 14px; }
.bv-header img, .bv-header svg { width: 44px; height: 44px; border-radius: 10px; flex: 0 0 44px; }
.bv-title, h3.bv-h, .bv-box-h, .bv-check h4 { text-wrap: balance; }
.bv-lede, .bv-use, .bv-case { text-wrap: pretty; }
.bv-title { font-size: 1.5rem; font-weight: 700; color: var(--bv-ink); line-height: 1.15; margin: 0; letter-spacing: -.01em; }
.bv-sub { color: var(--bv-slate); font-size: .95rem; margin: 2px 0 0 0; }
.bv-use { margin: 16px 0 8px 0; padding: 8px 12px; border: 1px solid var(--bv-rule); border-radius: 6px;
  background: var(--bv-paper); color: var(--bv-ink); font-size: .9rem; line-height: 1.45; max-width: 110ch; }
.bv-use b { color: var(--bv-cobalt); font-weight: 600; }

/* headings and prose */
h3.bv-h { font-size: 1.12rem; font-weight: 600; color: var(--bv-cobalt); margin: 0 0 4px 0; padding: 0;
  letter-spacing: -.005em; line-height: 1.3; }
h3.bv-h.ruled { border-top: 1px solid var(--bv-rule); padding-top: 18px; margin-top: 10px; }
.bv-lede { color: var(--bv-slate); font-size: .92rem; margin: 0 0 10px 0; max-width: 78ch; line-height: 1.5; }
.bv-src { color: var(--bv-quiet); font-size: .8rem; margin: 2px 0 0 0; }

/* panels: only the input areas get a surface */
.st-key-intake, .st-key-sigfilters { background: var(--bv-paper); }

/* case picker */
.bv-case { font-size: .84rem; color: var(--bv-slate); line-height: 1.4; margin: 4px 0 0 2px; }
.bv-case b { font-weight: 600; }
.bv-case b.Low { color: var(--bv-low); } .bv-case b.Moderate { color: var(--bv-mod); } .bv-case b.High { color: var(--bv-high); }

/* risk ruler: the one bold element */
.bv-risk { font-variant-numeric: tabular-nums; }
.bv-risk-read { display: flex; align-items: flex-end; gap: 18px; margin: 4px 0 14px 0; }
.bv-risk .bv-risk-value { font-size: 4.2rem; font-weight: 700; line-height: .9; margin: 0; letter-spacing: -.03em; }
.bv-risk-value span { font-size: 2rem; font-weight: 600; margin-left: 2px; }
.bv-risk.Low .bv-risk-value { color: var(--bv-low); } .bv-risk.Moderate .bv-risk-value { color: var(--bv-mod); }
.bv-risk.High .bv-risk-value { color: var(--bv-high); }
.bv-risk-tier { font-size: 1.2rem; font-weight: 700; color: var(--bv-ink); margin: 0; line-height: 1.2; }
.bv-risk-action { font-size: .95rem; color: var(--bv-slate); margin: 2px 0 2px 0; }
.bv-ruler { position: relative; display: flex; height: 30px; margin-top: 30px; }
.bv-ruler .band { min-width: 0; }
.bv-ruler .band.Low { background: var(--bv-low-bg); border-radius: 4px 0 0 4px; box-shadow: inset 0 -3px 0 var(--bv-low); }
.bv-ruler .band.Moderate { background: var(--bv-mod-bg); box-shadow: inset 0 -3px 0 var(--bv-mod); }
.bv-ruler .band.High { background: var(--bv-high-bg); flex: 1; border-radius: 0 4px 4px 0; box-shadow: inset 0 -3px 0 var(--bv-high); }
.bv-marker { position: absolute; top: -8px; bottom: -8px; width: 3px; margin-left: -1.5px; background: var(--bv-ink);
  border-radius: 2px; box-shadow: 0 0 0 2px var(--bv-canvas); animation: bv-drop .45s cubic-bezier(.2,.7,.2,1) both; }
.bv-marker span { position: absolute; bottom: calc(100% + 4px); font-size: .8rem; font-weight: 600;
  color: var(--bv-ink); white-space: nowrap; transform: translateX(-50%); left: 50%; }
.bv-marker.start span { transform: none; left: -2px; } .bv-marker.end span { transform: none; left: auto; right: -2px; }
@keyframes bv-drop { from { opacity: 0; transform: translateY(-10px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .bv-marker { animation: none; } }
.bv-keys { display: flex; margin-top: 10px; font-size: .78rem; line-height: 1.3; }
.bv-keys div { min-width: 0; padding-right: 6px; border-left: 1px solid var(--bv-rule); padding-left: 6px; }
.bv-keys div:first-child { border-left: 0; padding-left: 0; }
.bv-keys b { display: block; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .bv-keys span { color: var(--bv-quiet); }
.bv-keys .Low b { color: var(--bv-low); } .bv-keys .Moderate b { color: var(--bv-mod); } .bv-keys .High b { color: var(--bv-high); }
.bv-ref { width: 100%; border-collapse: collapse; margin-top: 16px; font-size: .86rem; color: var(--bv-ink); }
.bv-ref caption { caption-side: top; text-align: left; font-size: .84rem; color: var(--bv-slate);
  padding-bottom: 6px; font-weight: 600; }
.bv-ref th, .bv-ref td { text-align: left; padding: 6px 10px 6px 0; border: 0; border-bottom: 1px solid var(--bv-rule);
  font-weight: 400; background: transparent; }
.bv-ref { border: 0; }
.bv-ref thead th { color: var(--bv-quiet); font-size: .78rem; font-weight: 500; }
.bv-ref td, .bv-ref thead th + th { text-align: right; }
.bv-ref tr.on th, .bv-ref tr.on td { font-weight: 700; }
.bv-ref .sw { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 8px; vertical-align: -1px; }
.bv-ref tr.Low .sw { background: var(--bv-low); } .bv-ref tr.Moderate .sw { background: var(--bv-mod); }
.bv-ref tr.High .sw { background: var(--bv-high); }

/* FDA boxed warning, package-insert style */
.bv-box { border: 2px solid var(--bv-ink); padding: 12px 16px; background: var(--bv-paper);
  font-family: var(--bv-serif); color: var(--bv-ink); font-size: .95rem; line-height: 1.55; max-width: 78ch;
  margin-bottom: 14px; }
.bv-box-h { font-weight: 600; margin: 0 0 4px 0; font-size: 1rem; }
.bv-box ul { margin: 4px 0 0 0; padding-left: 20px; } .bv-box li { margin-bottom: 4px; }
.bv-box-src { font-family: inherit; font-size: .8rem; color: var(--bv-quiet); margin: 6px 0 0 0; font-style: italic; }
.bv-nobox { color: var(--bv-slate); font-size: .9rem; margin: 0; }
.bv-label-text { font-family: var(--bv-serif); font-size: .92rem; line-height: 1.6; max-height: 340px;
  overflow: auto; max-width: 75ch; color: var(--bv-ink); }

/* checklist */
.bv-check { margin-top: 16px; }
.bv-check h4 { font-size: .95rem; font-weight: 600; margin: 0 0 4px 0; padding: 0; color: var(--bv-ink); line-height: 1.3; }
.bv-check h4::before { content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 2px;
  margin-right: 8px; vertical-align: -1px; background: var(--bv-quiet); }
.bv-check.critical h4::before { background: var(--bv-high); } .bv-check.important h4::before { background: var(--bv-mod); }
.bv-check ul { list-style: none; margin: 0; padding: 0; }
.bv-check li { padding: 8px 0 8px 18px; border-bottom: 1px solid var(--bv-rule); max-width: 80ch; }
.bv-check li:last-child { border-bottom: 0; }
.bv-check li p { margin: 0; font-size: .92rem; line-height: 1.45; color: var(--bv-ink); }
.bv-check li p.bv-src { font-size: .78rem; color: var(--bv-quiet); margin-top: 2px; }

/* label-recovery list and pills */
.bv-pill { display: inline-block; padding: 1px 8px; border-radius: 4px; font-size: .78rem; font-weight: 600; margin-right: 6px; }
.bv-pill.ok { color: var(--bv-low); background: var(--bv-low-bg); } .bv-pill.miss { color: var(--bv-mod); background: var(--bv-mod-bg); }
.bv-rec { padding: 6px 0; border-bottom: 1px solid var(--bv-rule); font-size: .9rem; }
.bv-rec:last-child { border-bottom: 0; }

/* sidebar facts */
.bv-facts { display: grid; grid-template-columns: max-content 1fr; gap: 6px 12px; font-size: .86rem; margin: 8px 0 0 0; }
.bv-facts dt { color: var(--bv-quiet); } .bv-facts dd { margin: 0; color: var(--bv-ink); font-variant-numeric: tabular-nums; }

/* metrics: figures on a rule, not cards */
div[data-testid="stMetric"] { border-top: 2px solid var(--bv-ink); padding-top: 8px; }
div[data-testid="stMetricValue"] { font-size: 1.7rem; font-weight: 600; color: var(--bv-ink); font-variant-numeric: tabular-nums; }
div[data-testid="stMetricLabel"] p { color: var(--bv-slate); font-size: .86rem; }

.stTabs [data-baseweb="tab-list"] { gap: 6px; border-bottom: 1px solid var(--bv-rule); }
.stTabs [data-baseweb="tab"] { padding: 10px 12px; font-weight: 600; }
.st-key-methods h4 { font-size: 1.05rem; font-weight: 600; color: var(--bv-cobalt); text-wrap: balance; }
[data-testid="stDataFrame"] { font-variant-numeric: tabular-nums; }

@media (max-width: 640px) {
  .block-container { padding-top: 3.5rem; }
  .bv-case { margin-bottom: 16px; }
  .bv-risk .bv-risk-value { font-size: 3.2rem; }
  .bv-risk-value span { font-size: 1.5rem; }
  /* narrow bands cannot hold their names: the key becomes an even three-column legend with ranges */
  .bv-keys div { width: auto !important; flex: 1 1 0; }
  .bv-keys b { overflow: visible; }
  .bv-risk-read { gap: 12px; } .bv-ref { font-size: .8rem; }
  .bv-title { font-size: 1.3rem; }
}
</style>
""",
    unsafe_allow_html=True,
)

FALLBACK_MARK = """
<svg viewBox="0 0 52 52" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="BioVigil AI">
  <rect width="52" height="52" rx="12" fill="#FFFFFF" stroke="#E2E8F0"/>
  <path d="M14 11 L23 24 L23 41" stroke="#1E3A8A" stroke-width="5" fill="none" stroke-linecap="round"/>
  <path d="M38 11 L29 24 L29 41" stroke="#0891B2" stroke-width="5" fill="none" stroke-linecap="round"/>
  <polyline points="16,19 21,19 24,13 27,23 30,17 36,17" stroke="#0891B2" stroke-width="1.8" fill="none"/>
  <circle cx="36.5" cy="12.5" r="2.6" fill="#F43F5E"/>
</svg>
"""


@st.cache_data(show_spinner=False)
def _img_b64(path: str) -> str:
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode()


def brand_mark_html() -> str:
    if ICON_PATH:
        return f'<img src="data:image/png;base64,{_img_b64(str(ICON_PATH))}" alt="BioVigil AI logo"/>'
    return FALLBACK_MARK


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def heading(text: str, lede: str | None = None, ruled: bool = False) -> None:
    lede_html = f'<p class="bv-lede">{lede}</p>' if lede else ""
    html(f'<h3 class="bv-h{" ruled" if ruled else ""}">{text}</h3>{lede_html}')


def plot(fig: Any, key: str | None = None) -> None:
    st.plotly_chart(fig, width="stretch", theme=None, key=key,
                    config={"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]})


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

bundle = load_bundle()
labels = load_drug_labels()
modeling = load_metrics("modeling")
signals_metrics = load_metrics("signals")
manifest = load_manifest()
LM = float(bundle["tiers"].low_moderate)
MH = float(bundle["tiers"].moderate_high)
TEST_TIERS = modeling["risk_tiers"]["test"]["tiers"]
SNAPSHOT = manifest.get("fetch", {}).get("openfda_last_updated", "n/a")

# ---------------------------------------------------------------------------
# Sidebar & header
# ---------------------------------------------------------------------------

with st.sidebar:
    if LOGO_PATH:
        st.image(str(LOGO_PATH), width=160)
    st.markdown("A workbench for clinical pharmacists and pharmacovigilance reviewers working through "
                "adverse-event reports for autoimmune biologics.")
    html(ui.facts([
        ("Source", "openFDA FAERS, 2021 to 2025"),
        ("Reports", "30,049 after deduplication"),
        ("Biologics", "8 autoimmune biologics"),
        ("Snapshot", str(SNAPSHOT)),
        ("Model", "LightGBM, isotonic calibration"),
        ("Test set", f"{modeling['protocol']['split_sizes']['test']:,} reports from 2025"),
    ]))
    st.divider()
    st.caption(
        "Research and education prototype built for the AI for Medicine hackathon. FAERS counts reflect "
        "reporting behaviour, not incidence. Always consult the full prescribing information and local "
        "protocols. Built with AI coding assistance; see Methods."
    )

html(
    f"""
<div class="bv-header">{brand_mark_html()}
  <div><div class="bv-title">BioVigil AI</div>
  <div class="bv-sub">Severe-report triage and safety-signal monitoring for autoimmune biologics</div></div>
</div>
<p class="bv-use"><b>Intended use.</b> {DISCLAIMER}</p>
"""
)

tab_triage, tab_signals, tab_eval, tab_methods = st.tabs([
    ":material/stethoscope: Patient intake triage",
    ":material/radar: Signal explorer",
    ":material/monitoring: Model evaluation and bias audits",
    ":material/menu_book: Methods and ethics",
])

# ---------------------------------------------------------------------------
# Tab 1 - intake triage
# ---------------------------------------------------------------------------

ROUTES = ["IV", "SC", "Unknown"]
ROLES = ["suspect", "concomitant"]
SEXES = ["F", "M", "Not reported"]


def apply_record(rec: dict[str, Any]) -> None:
    ss = st.session_state
    ss["in_biologic"] = rec["target_biologic"]
    ss["in_route"] = rec["target_route"] if rec["target_route"] in ROUTES else "Unknown"
    ss["in_role"] = rec["target_drug_role"]
    ss["in_indication"] = rec["indication_group"]
    ss["in_onc"] = bool(rec["oncology_context"])
    ss["in_age_nr"] = rec["age_years"] is None
    ss["in_age"] = int(rec["age_years"]) if rec["age_years"] is not None else 55
    ss["in_sex"] = rec["sex"] if rec["sex"] in ("F", "M") else "Not reported"
    ss["in_weight_nr"] = rec["weight_kg"] is None
    ss["in_weight"] = float(rec["weight_kg"]) if rec["weight_kg"] is not None else 75.0
    ss["in_nconc"] = int(rec["n_concomitant_drugs"])
    ss["in_ntb"] = int(rec["n_target_biologics"])
    for flag in CONCOMITANT_FLAGS:
        ss[f"in_{flag}"] = bool(rec.get(flag, 0))
    ss["active_vignette"] = rec.get("_vignette")


def load_vignette(key: str) -> None:
    v = VIGNETTES_BY_KEY[key]
    apply_record({**v.record(), "_vignette": key})


if "in_biologic" not in st.session_state:
    load_vignette(VIGNETTES[0].key)


def current_patient() -> dict[str, Any]:
    ss = st.session_state
    rec: dict[str, Any] = {
        "target_biologic": ss["in_biologic"],
        "target_route": ss["in_route"],
        "target_drug_role": ss["in_role"],
        "indication_group": ss["in_indication"],
        "oncology_context": int(ss["in_onc"]),
        "age_years": None if ss["in_age_nr"] else float(ss["in_age"]),
        "sex": None if ss["in_sex"] == "Not reported" else ss["in_sex"],
        "weight_kg": None if ss["in_weight_nr"] else float(ss["in_weight"]),
        "n_concomitant_drugs": int(ss["in_nconc"]),
        "n_target_biologics": int(ss["in_ntb"]),
    }
    for flag in CONCOMITANT_FLAGS:
        rec[flag] = int(bool(ss[f"in_{flag}"]))
    return rec


with tab_triage:
    heading("Load a case", "Four synthetic teaching cases fill the intake form. Change any field to score your own report.")
    vcols = st.columns(len(VIGNETTES))
    for col, v in zip(vcols, VIGNETTES):
        with col:
            active = st.session_state.get("active_vignette") == v.key
            st.button(v.title, key=f"vig_{v.key}", on_click=load_vignette, args=(v.key,),
                      type="primary" if active else "secondary", width="stretch",
                      icon=":material/check:" if active else None,
                      help="Loaded in the form" if active else "Load this case into the form")
            html(f'<p class="bv-case">{v.short}. Expected tier: <b class="{v.expected_tier}">'
                 f"{v.expected_tier}</b></p>")
    active_v = VIGNETTES_BY_KEY.get(st.session_state.get("active_vignette") or "")
    if active_v:
        st.caption(f"**Synthetic case.** {active_v.narrative}")

    left, right = st.columns([5, 7], gap="large")

    with left, st.container(border=True, key="intake"):
        heading("Report details", "The inputs the primary model uses, taken from the FAERS report.")

        def _edited() -> None:
            st.session_state["active_vignette"] = None

        st.selectbox("Target biologic", COHORT, key="in_biologic", format_func=biologic_display, on_change=_edited)
        b = BIOLOGICS[st.session_state["in_biologic"]]
        st.caption(f"{b.mechanism}. Labelled route: {b.primary_route}.")
        c1, c2 = st.columns(2)
        c1.selectbox("Route", ROUTES, key="in_route", on_change=_edited)
        c2.selectbox("Drug role in report", ROLES, key="in_role", on_change=_edited,
                     help="Role of the biologic in the FAERS report (suspect vs concomitant).")
        st.selectbox("Indication group", INDICATION_GROUPS, key="in_indication", on_change=_edited)
        st.toggle("Oncology context (malignancy indication or antineoplastic co-therapy)", key="in_onc",
                  on_change=_edited)
        if st.session_state["in_indication"] == IND_ONC and not st.session_state["in_onc"]:
            st.caption(":orange[An oncology indication is selected. Switch on oncology context to match it.]")

        c1, c2 = st.columns(2)
        with c1:
            st.number_input("Age (years)", 0, 110, key="in_age", step=1, disabled=st.session_state["in_age_nr"],
                            on_change=_edited)
            st.checkbox("Age not reported", key="in_age_nr", on_change=_edited)
        with c2:
            st.number_input("Weight (kg)", 1.0, 300.0, key="in_weight", step=1.0, format="%.0f",
                            disabled=st.session_state["in_weight_nr"], on_change=_edited)
            st.checkbox("Weight not reported", key="in_weight_nr", on_change=_edited)
        st.segmented_control("Sex", SEXES, key="in_sex", required=True, on_change=_edited)
        c1, c2 = st.columns(2)
        c1.number_input("Concomitant drugs (count)", 0, 80, key="in_nconc", step=1, on_change=_edited)
        c2.number_input("Cohort biologics listed", 1, 8, key="in_ntb", step=1, on_change=_edited,
                        help="4 or more marks the long multi-biologic history cluster (mostly Canadian reports).")

        st.markdown("**Concomitant drug classes**")
        cc = st.columns(2)
        for i, flag in enumerate(CONCOMITANT_FLAGS):
            cc[i % 2].checkbox(CONCOMITANT_SHORT[flag], key=f"in_{flag}", on_change=_edited)
        with st.expander("Why antibiotics and reporter details are not inputs"):
            st.markdown(
                "- **Anti-infectives** are often prescribed *to treat* the reported infection "
                "(protopathic bias). Adding them improves AUROC by only 0.001 and would teach the model the "
                "outcome, not the risk.\n"
                "- **Reporter qualification and country** describe how the report was filed, not the patient. "
                "They add 0.026 AUROC as a shortcut (for example the Canadian long-history cluster), so the "
                "primary model leaves them out.\n"
                "- **Calendar time, reaction terms and expedited-report flags** are never inputs, because they "
                "drift over time or leak the outcome."
            )

    patient = current_patient()
    exp = explain_patient(patient, bundle, top_k=6)
    p_cal = exp["probability_calibrated"]
    tier = exp["risk_tier"]

    with right:
        heading("Severe-report risk",
                "The calibrated chance that this FAERS report describes a severe outcome: hospitalization, "
                "a life-threatening event or death.")
        html(ui.risk_ruler(p_cal, LM, MH, tier, TEST_TIERS))
        st.info(
            f"Even the Low tier had a {ui.pct(TEST_TIERS['Low']['observed_severe_rate'])} severe rate in 2025. "
            "Low means routine review, never safe to ignore. The score describes the report, not this "
            "patient's prognosis.",
            icon=":material/info:",
        )

        heading("What moved the score", ruled=True,
                lede="Each bar is one input's TreeSHAP contribution in log-odds, starting from the average report. "
                     "Red bars raise the score and teal bars lower it. These are reporting associations, not "
                     "causal effects.")
        plot(charts.shap_waterfall(exp, top_n=9), key="waterfall")
        st.caption(
            f"Average report {exp['base_value_logodds']:+.2f}, this report {exp['raw_logodds']:+.2f} log-odds "
            f"(uncalibrated {ui.pct(exp['probability_raw'])}). Isotonic calibration maps it to {ui.pct(p_cal)}."
        )

        drug = patient["target_biologic"]
        label = labels.get(drug, {})
        brand = label.get("selected_brand") or BIOLOGICS[drug].originator_brand.title()
        heading(f"Pharmacist review checklist for {drug.title()}", ruled=True,
                lede="Built from the FDA label and this report's co-medication. The full prescribing information "
                     "and local protocols take precedence.")
        headline = boxed_warning_headline(label.get("boxed_warning"))
        html(ui.boxed_warning(headline, boxed_warning_points(label.get("boxed_warning"), 4), brand))
        items = build_checklist(patient, label)
        if headline:  # the ruled box above already states it
            items = [it for it in items if it.category != "FDA Boxed Warning"]
        html(ui.checklist(items, ("critical", "important")))
        routine = [it for it in items if it.priority == "routine"]
        if routine:
            with st.expander(f"Routine checks ({len(routine)})"):
                html(ui.checklist(routine, ("routine",)))

# ---------------------------------------------------------------------------
# Tab 2 - signals
# ---------------------------------------------------------------------------

COHORT_NAMES = {"full": "Full cohort", "autoimmune_only": "Autoimmune only", "no_long_history": "No long history"}
COHORT_NOTES = {
    "full": "All 30,049 reports. Rituximab signals mix oncology (lymphoma / chemotherapy) and autoimmune use, "
            "and the Canadian multi-biologic long-history cluster can mask acute signals.",
    "autoimmune_only": "Drops reports with an oncology context. Watch rituximab's oncology-driven PTs "
                       "(febrile neutropenia, DLBCL, tumour lysis syndrome) lose their signal: they reflected "
                       "chemotherapy co-exposure, not autoimmune rituximab use.",
    "no_long_history": "Drops reports listing 4 or more cohort biologics (mostly Canadian cumulative histories). "
                       "Infliximab and rituximab infusion-related reaction signals emerge once that cluster "
                       "stops diluting them.",
}

with tab_signals:
    sig = load_signals()
    with st.container(border=True, key="sigfilters"):
        f1, f2, f3 = st.columns([3, 3, 2])
        with f1:
            drug_s = st.selectbox("Target biologic", COHORT, key="sig_drug", format_func=biologic_display)
        with f2:
            cohort = st.segmented_control("Cohort view", SIGNAL_COHORTS, key="sig_cohort", default="full",
                                          format_func=COHORT_NAMES.get, required=True) or "full"
        with f3:
            strong_only = st.toggle("Strong signals only", key="sig_strong",
                                    help="Evans criteria (a ≥ 3, PRR ≥ 2, chi² ≥ 4) and IC025 > 0")
            include_all = st.toggle("Show all reaction types", key="sig_all",
                                    help="Off hides terms that are the drug's own indication (confounding by "
                                         "indication) and product, process or lack-of-efficacy terms.")
        f4, f6, f5 = st.columns([4, 2, 3])
        with f4:
            tags = st.multiselect("FDA label status", LABEL_TAGS, default=list(LABEL_TAGS), key="sig_tags",
                                  format_func=lambda t: charts.LABEL_TAG_SHORT[t])
        with f6:
            min_a = st.slider("Minimum reports", 1, 20, 3, key="sig_min_a",
                              help="Evans criteria need at least 3 reports; single-report terms are mostly noise.")
        with f5:
            query = st.text_input("Search reaction terms (MedDRA)", key="sig_query",
                                  placeholder="For example infusion, tuberculosis, conjunctivitis")
    html(f'<p class="bv-use"><b>{COHORT_NAMES[cohort]}.</b> {COHORT_NOTES[cohort]}</p>')

    tag_filter = [*tags, "not_clinical"] if include_all else tags
    view = filter_signals(sig, drug_s, cohort, tag_filter, strong_only, query, reportable_only=not include_all,
                          min_reports=min_a)
    drug_all = sig[(sig["target_biologic"] == drug_s) & (sig["cohort"] == cohort)]
    strong_all = drug_all[drug_all["signal_strong"] & drug_all["is_reportable_clinical"]]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Reports for this drug", f"{int(drug_all['n_reports_drug'].max()) if len(drug_all) else 0:,}",
              help="Reports attributed to this biologic in the selected cohort view")
    m2.metric("Strong clinical signals", f"{len(strong_all):,}")
    m3.metric("In the boxed warning", f"{int((strong_all['label_tag'] == 'boxed_warning').sum()):,}")
    m4.metric("Not in the label", f"{int((strong_all['label_tag'] == 'unmatched_review').sum()):,}",
              help="Strong signals with no matching label concept. These need clinical review.")

    cplot, clabel = st.columns([8, 4], gap="large")
    with cplot:
        heading("Signal landscape", ruled=True,
                lede=f"How often each reaction is reported with {drug_s.title()} compared with the other 7 "
                     "biologics. Strong signals sit in the upper right.")
        plot(charts.signal_landscape(view), key="landscape")
        st.caption(f"{len(view):,} reaction terms shown. Bubble area follows the report count. Hover a bubble "
                   "for PRR and ROR with 95% intervals, chi² and the matched label concept.")
    with clabel:
        lab = labels.get(drug_s, {})
        brand_s = lab.get("selected_brand") or BIOLOGICS[drug_s].originator_brand.title()
        eff = str(lab.get("effective_time", ""))
        eff_fmt = f"{eff[:4]}-{eff[4:6]}-{eff[6:]}" if len(eff) == 8 else eff
        heading("FDA label", ruled=True,
                lede=f"{brand_s} ({drug_s.lower()}), label effective {eff_fmt}, from openFDA.")
        html(ui.boxed_warning(boxed_warning_headline(lab.get("boxed_warning")),
                              boxed_warning_points(lab.get("boxed_warning"), 3), brand_s))
        rec = [r for r in signals_metrics.get("boxed_warning_recovery", []) if r["drug"] == drug_s]
        if rec:
            st.markdown("**Does the data find the boxed risks?** Full cohort.")
            rows = []
            for r in rec:
                pill = ('<span class="bv-pill ok">Found</span>' if r["recovered"]
                        else '<span class="bv-pill miss">Not found</span>')
                detail = (f"Top term {r['top_pt']}: {r['top_pt_a']} reports, PRR {r['top_pt_prr']:.1f}"
                          if r.get("top_pt") else "")
                rows.append(f"<div class='bv-rec'>{pill}{r['concept'].replace('_', ' ').capitalize()}"
                            f"<p class='bv-src'>{detail}</p></div>")
            html("".join(rows))
        st.caption(f"Set ID {lab.get('set_id', 'n/a')}")
        for title, field_ in (("Boxed warning, full text", "boxed_warning"),
                              ("Warnings and precautions", "warnings_and_cautions"),
                              ("Indications and usage", "indications_and_usage")):
            txt = lab.get(field_)
            if txt:
                with st.expander(title):
                    html(f"<div class='bv-label-text'>{txt[:6000]}{'…' if len(txt) > 6000 else ''}</div>")

    heading("Signals table", ruled=True,
            lede="Strong signals first, then by IC025. a is the number of reports naming both the drug and the term.")
    tbl = pd.DataFrame({
        "Reaction (MedDRA PT)": view["reaction_pt"],
        "a": view["a"],
        "PRR (95% CI)": [f"{p:.2f} ({lo:.2f}–{hi:.2f})" for p, lo, hi in
                         zip(view["prr"], view["prr_lcl"], view["prr_ucl"])],
        "ROR (95% CI)": [f"{p:.2f} ({lo:.2f}–{hi:.2f})" for p, lo, hi in
                         zip(view["ror"], view["ror_lcl"], view["ror_ucl"])],
        "chi² (Yates)": view["chi2_yates"].round(1),
        "IC025": view["ic025"].round(2),
        "Strong": view["signal_strong"],
        "FDA label": view["label_tag"].map(charts.LABEL_TAG_NAMES),
        "Clinical concept": view["label_concept"].fillna("—").str.replace("_", " "),
    })
    st.dataframe(tbl, hide_index=True, height=380, column_config={
        "a": st.column_config.NumberColumn("a", help="Reports naming both the drug and the reaction"),
        "IC025": st.column_config.NumberColumn("IC025", format="%.2f"),
        "Strong": st.column_config.CheckboxColumn("Strong", help="Evans criteria and IC025 > 0"),
    })

    with st.expander(f"How the cohort view changes {drug_s.title()} signals",
                     expanded=drug_s in ("RITUXIMAB", "INFLIXIMAB")):
        plot(charts.cohort_shift(sig, drug_s), key="shift")
    st.info(
        "**Each biologic is compared with the other 7 in this sample, not with all of FAERS.** That controls for "
        "the shared autoimmune background, but it dilutes class risks the comparators share: anti-TNF "
        "tuberculosis and serious-infection signals for adalimumab and etanercept do not reach significance "
        "because infliximab and other immunosuppressed patients report them too. A missing signal is not "
        "evidence of safety.",
        icon=":material/compare_arrows:",
    )

# ---------------------------------------------------------------------------
# Tab 3 - evaluation
# ---------------------------------------------------------------------------

with tab_eval:
    preds = load_test_predictions()
    tm = modeling["models"]["lgbm_clinical_core"]["test_calibrated"]
    raw_ = modeling["models"]["lgbm_clinical_core"]["test_raw"]
    nlh = modeling["sensitivity_subsets"]["excluding_long_history"]["primary"]
    heading("Held-out results",
            f"Every figure on this page comes from {tm['n']:,} reports received in 2025, which the model never saw "
            f"during training. {ui.pct(tm['prevalence'])} of them had a severe outcome.")
    k = st.columns(5)
    k[0].metric("AUROC", f"{tm['auroc']:.3f}", help="LightGBM clinical_core, isotonic-calibrated")
    k[1].metric("AUPRC", f"{tm['auprc']:.3f}", help=f"Chance level is the prevalence, {ui.pct(tm['prevalence'])}")
    k[2].metric("Brier score", f"{tm['brier']:.3f}", help="Lower is better")
    k[3].metric("Calibration error", f"{tm['ece']:.3f}", help="Expected calibration error over 10 bins")
    k[4].metric("AUROC, typical intake", f"{nlh['auroc']:.3f}",
                help=f"The honest estimate for new intakes (n = {nlh['n']:,}): excludes reports listing 4 or more "
                     "cohort biologics")

    heading("Ranking severe reports", ruled=True,
            lede="Does a higher score mean a report is more likely to be severe? The primary model is compared "
                 "with simpler baselines and with the shortcut features we chose to exclude.")
    r1a, r1b = st.columns(2, gap="large")
    with r1a:
        plot(charts.roc_curves(preds), key="roc")
    with r1b:
        plot(charts.pr_curves(preds), key="pr")
    r2a, r2b = st.columns(2, gap="large")
    with r2a:
        plot(charts.model_comparison(modeling), key="cmp")
    with r2b:
        plot(charts.ablation_chart(modeling), key="abl")
        st.caption("Reporter qualification and country would add 0.026 AUROC through a reporting shortcut; "
                   "anti-infectives add 0.001 through protopathic bias. Both stay out of the model.")

    heading("Calibration and clinical use", ruled=True,
            lede="Whether the percentages can be taken at face value, and whether acting on them beats "
                 "reviewing everything.")
    r3a, r3b = st.columns(2, gap="large")
    with r3a:
        plot(charts.calibration_curve(preds), key="cal")
        st.caption(f"Severe prevalence rose from 24.2% (2021 to 2023) to 31.8% (2025). Raw scores slightly "
                   f"under-call risk (mean {ui.pct(raw_['mean_predicted'])}, ECE {raw_['ece']:.3f}); calibration "
                   f"fitted on 2024 gives a mean of {ui.pct(tm['mean_predicted'])} against "
                   f"{ui.pct(tm['prevalence'])} observed (ECE {tm['ece']:.3f}).")
    with r3b:
        plot(charts.decision_curve(preds, LM, MH), key="dca")
        st.caption("Model-guided review beats reviewing every report or none across the relevant threshold "
                   "range, including both tier cutoffs.")

    heading("Tiers and the inputs behind them", ruled=True,
            lede="How the three review tiers turned out, and which report details carry the score overall.")
    r4a, r4b = st.columns(2, gap="large")
    with r4a:
        plot(charts.tier_outcomes(modeling["risk_tiers"]["test"]), key="tiers")
        mh_ = modeling["risk_tiers"]["test"]["moderate_or_high"]
        st.caption(f"Moderate and High together flag {ui.pct(mh_['flag_rate'])} of reports and catch "
                   f"{ui.pct(mh_['sensitivity'])} of the severe ones. "
                   f"{ui.pct(modeling['risk_tiers']['test']['high']['ppv'])} of High-tier reports are severe.")
    with r4b:
        plot(charts.global_shap(modeling["shap_global"], 15), key="gshap")

    heading("Subgroup and fairness audit", ruled=True,
            lede="Performance and calibration for each group in the 2025 test set.")
    dims = {"target_biologic": "Biologic", "sex": "Sex", "age_group": "Age group",
            "reporter_qualification": "Reporter", "sensitivity": "Sensitivity subsets"}
    dim = st.segmented_control("Break down by", list(dims), format_func=dims.get, default="target_biologic",
                               key="sub_dim", required=True) or "target_biologic"
    s1, s2 = st.columns([7, 5], gap="large")
    with s1:
        plot(charts.subgroup_chart(modeling, dim), key="sub")
    with s2:
        st.dataframe(charts.subgroup_table(modeling, dim), hide_index=True, column_config={
            "level": "Subgroup", "n": st.column_config.NumberColumn("n", format="%d"),
            "prevalence": st.column_config.NumberColumn("Observed", format="percent"),
            "mean_predicted": st.column_config.NumberColumn("Predicted", format="percent"),
            "auroc": st.column_config.NumberColumn("AUROC", format="%.3f"),
            "auprc": st.column_config.NumberColumn("AUPRC", format="%.3f"),
            "brier": st.column_config.NumberColumn("Brier", format="%.3f"),
            "ece": st.column_config.NumberColumn("ECE", format="%.3f"),
        })
    st.caption("Within-drug AUROC is lower than overall (0.61 to 0.86) because drug identity explains part of "
               "the ranking; rituximab (0.61) and adalimumab (0.63) are the weakest. Reporter qualification is "
               "audited here even though it is not a model input.")

# ---------------------------------------------------------------------------
# Tab 4 - methods
# ---------------------------------------------------------------------------

with tab_methods, st.container(key="methods"):
    m_left, m_right = st.columns([7, 5], gap="large")
    with m_left:
        st.markdown(
            f"""
#### Data
- **30,049 deduplicated openFDA FAERS reports** received 2021–2025 for 8 autoimmune biologics
  (adalimumab, infliximab, etanercept, rituximab, tocilizumab, ustekinumab, secukinumab, dupilumab).
- **Systematic block sampling** across **160 drug-quarters** (8 drugs × 20 quarters, 200 reports each,
  4 evenly spaced blocks per quarter) so each sample covers the whole quarter, not its first days.
- Queries include **FDA biosimilar suffixes** (e.g. `INFLIXIMAB-DYYB`), since biosimilar-only reports may
  omit the bare generic name.
- **8 official openFDA Drug Labels** (SPL): Boxed Warning, Warnings & Precautions, Adverse Reactions.
- openFDA snapshot {manifest.get('fetch', {}).get('openfda_last_updated', 'n/a')}; one row per
  `safetyreportid` (latest version).

#### Triage model
- Target: **severe outcome report** (hospitalization, life-threatening or death).
- **Temporal split**: train 2021–23 (18,322), val 2024 (5,914), test 2025 (5,813), reported once.
- LightGBM on `clinical_core` intake features; early stopping, isotonic calibration and tier
  thresholds all fitted on 2024 val. TreeSHAP explanations, regrouped per clinical feature.

#### Signal detection
- Report-level **PRR / ROR (95% CI), Yates chi², IC / IC025** (BCPNN shrinkage) for every
  biologic × MedDRA PT pair; strong = Evans criteria AND IC025 > 0.
- Every PT is cross-checked against the label (Boxed Warning / Warnings or Adverse Reactions / unmatched).
  12 of 15 headline Boxed Warning concepts are recovered.
"""
        )
    with m_right:
        st.markdown(
            """
#### Methodological safeguards
1. **Zero target leakage**: preprocessing fitted on train only (enforced by `LeakageError`); reaction PTs
   and expedited-report flags kept out of the triage table.
2. **Protopathic bias**: `cm_anti_infective` excluded (antibiotics often treat the reported infection).
3. **Reporting shortcuts**: `reporter_qualification` and `reporter_country` excluded (+0.026 AUROC
   shortcut).
4. **Rituximab oncology vs autoimmune confounding**: stratified `autoimmune_only` signal cohort and
   oncology-context feature.
5. **Canadian long-history cluster** (`n_target_biologics >= 4`, ~9.6% of reports): sensitivity AUROC
   0.733 without it; removing it unmasks infliximab / rituximab infusion-reaction signals.
6. **Intra-cohort comparator masking**: shared anti-TNF TB / infection risks are diluted when compared
   against other immunosuppressive biologics.
"""
        )
    st.divider()
    e1, e2 = st.columns(2)
    with e1:
        st.markdown(
            """
#### FAERS limitations
- Spontaneous reports have **no denominator**: counts reflect reporting behaviour, not incidence.
- A report **does not establish causality**; disproportionality is a hypothesis-generating screen.
- Heavy missingness (age 43%, weight 82%), duplicates across manufacturers, stimulated and
  litigation-driven reporting, and sampling capped per drug-quarter.
- Drug-level base rates reflect this sample, not the population of treated patients.
"""
        )
    with e2:
        st.markdown(
            """
#### Responsible use and AI disclosure
- Intended for **prioritizing pharmacovigilance work queues** and structuring pharmacist review, not for
  diagnosis, prognosis, prescribing or withholding therapy.
- A Low tier never means "safe to ignore"; every report still needs review.
- Vignettes are synthetic teaching cases. Checklists summarize label class warnings and do not replace
  the full prescribing information.
- Built with AI coding assistants (Anthropic Claude via Claude Code) under team direction; every
  reported number comes from scripts in this repository run on public openFDA data.
"""
        )
