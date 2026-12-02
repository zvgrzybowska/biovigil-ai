"""Shared page furniture for the BioVigil AI Streamlit views.

``app.py`` is the entry point: it sets the page config, injects the stylesheet,
draws the sidebar and the top bar, and runs the selected view from ``views/``.
The shell is drawn there, outside the views, so it stays put when the page
changes. Every view imports its data and small rendering helpers from here, so
the cached artifacts load once per session whichever page the visitor opens
first.
"""

from __future__ import annotations

from typing import Any, Mapping

import streamlit as st

from biovigil.app import intake
from biovigil.app.data_loader import load_bundle, load_drug_labels, load_manifest, load_metrics
from biovigil.app.presets import VIGNETTES

DISCLAIMER = (
    "A pharmacovigilance aid for triaging openFDA FAERS spontaneous reports and monitoring safety signals. "
    "It is not a diagnostic or bedside prognostic tool and does not imply causality or clinical incidence."
)

#: Sidebar navigation: page key -> label.
NAV: dict[str, str] = {
    "triage": "Triage report",
    "signals": "Safety signals",
    "model": "Model evidence",
    "methods": "Data & methods",
}


_WARM = False  # process-wide: the model stack is imported once, by whichever session comes first


def is_warm() -> bool:
    return _WARM


def mark_warm() -> None:
    global _WARM
    _WARM = True


def keep_form_state() -> None:
    """Streamlit drops a widget's state when another page is shown; re-assert the report's keys on every run."""
    ss = st.session_state
    for k in list(ss.keys()):
        if isinstance(k, str) and (k.startswith("in_") or k.startswith("chk_")):
            ss[k] = ss[k]


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def sidebar(pages: Mapping[str, Any], current: Any, brand_img: str) -> None:
    """Brand, the pages and the teaching cases. Collapsed, it stays on screen as a rail of icons."""
    ss = st.session_state
    on_triage = current.title == pages["triage"].title
    origin = ss.get("in_origin") if on_triage else None  # a case is marked only while its report is on screen
    with st.sidebar:
        html(f'<div class="bv-brand">{brand_img}<span><b>BioVigil AI</b>'
             "<span>Adverse-event report triage</span></span></div>")
        with st.container(key="sb_nav", gap=None):
            st.button("New report", key="new_report", on_click=intake.new_report, icon=":material/add:",
                      type="tertiary", width="stretch")
            for name, pg in pages.items():
                active = current.title == pg.title
                with st.container(key=f"nav_{name}{'_on' if active else ''}"):
                    st.page_link(pg, label=NAV[name], icon=":material/circle:", width="stretch")
        with st.container(key="sb_cases", gap=None):
            html('<div class="bv-sb-label" role="heading" aria-level="2">Synthetic teaching cases</div>')
            for v in VIGNETTES:
                on = origin == v.key
                with st.container(key=f"case_{v.expected_tier}_{v.key}{'_on' if on else ''}"):
                    st.button(v.title, key=f"vig_{v.key}", on_click=intake.load_vignette, args=(v.key,),
                              type="tertiary", width="stretch",
                              help=f"{v.narrative} Expected tier: {v.expected_tier}.")
        with st.container(key="sb_foot", gap=None):
            # a dismissed replacement notice leaves its history here, so a replaced report is never out of reach; while
            # the notice shows, this copy appears only where the top bar has no room for it (768-899px, sidebar open)
            if intake.undo_count():
                n = intake.undo_count()
                with st.container(key="sb_undo_dup" if intake.notice_shown() else "sb_undo", gap=None):
                    st.button("Restore replaced report" if n == 1 else f"Restore replaced report ({n})", key="undo_side",
                              on_click=intake.undo_replace, icon=":material/undo:", type="tertiary", width="stretch")
            with st.popover("How it works", icon=":material/help:", type="tertiary", width="stretch",
                            key="about"), st.container(key="about_body", gap=None):
                st.markdown(
                    "**BioVigil AI** ranks FAERS adverse-event reports for pharmacist review.\n\n"
                    "1. **Describe the report**: enter only what it says, or load a teaching case.\n"
                    "2. **Read the tier**: Low, Moderate or High, with how similar 2025 reports turned out.\n"
                    "3. **Act on it**: work the label checklist, then export.\n\n"
                    "It does not diagnose, predict a patient's course or prove that a drug caused the event. A Low "
                    "tier never means safe to "
                    "ignore."
                )


def mount_topbar(title: str) -> None:
    """Draw the top bar from the entry point, so it stays on screen while the page under it changes."""
    bar = st.container(key="topbar", horizontal=True, vertical_alignment="center", gap="small")
    with bar:
        html(f'<div class="bv-crumb" role="heading" aria-level="1">{title}</div>')
    st.session_state["_topbar"] = bar


def topbar() -> Any:
    """The top bar of this run, for a view that adds its own status and actions on the right."""
    return st.session_state["_topbar"]


def footer(variant: str = "") -> None:
    """Intended use, said once at the end of every page. ``variant`` places the triage report's two copies: "side" ends
    the form beside the report, "main" follows the report when the panes stack; the stylesheet shows one of them."""
    cls = f"bv-foot {variant}".strip()
    html(
        f'<footer class="{cls}"><p><b>Intended use.</b> {DISCLAIMER} A Low tier never means safe to ignore. '
        "Research and education prototype for the AI for Medicine hackathon, built with AI coding assistance. "
        f"Always consult the full prescribing information and local protocols. openFDA snapshot {DATA.snapshot}.</p>"
        "</footer>"
    )


def page_head(title: str, lede: str) -> None:
    html(f'<header class="bv-ph"><div class="bv-ph-t" role="heading" aria-level="2">{title}</div>'
         f"<p>{lede}</p></header>")


def heading(text: str, lede: str | None = None, level: int = 3) -> None:
    lede_html = f'<p class="bv-lede">{lede}</p>' if lede else ""
    html(f'<div class="bv-h" role="heading" aria-level="{level}">{text}</div>{lede_html}')


def plot(fig: Any, key: str | None = None) -> None:
    # no Plotly toolbar: its filled glyphs and 22px targets don't belong to the app; hover still gives every value
    st.plotly_chart(fig, width="stretch", theme=None, key=key, config={"displayModeBar": False, "displaylogo": False})


class Data:
    """Lazy accessors for the committed pipeline artifacts."""

    @property
    def bundle(self) -> dict[str, Any]:
        return load_bundle()

    @property
    def labels(self) -> dict[str, Any]:
        return load_drug_labels()

    @property
    def modeling(self) -> dict[str, Any]:
        return load_metrics("modeling")

    @property
    def signals_metrics(self) -> dict[str, Any]:
        return load_metrics("signals")

    @property
    def manifest(self) -> dict[str, Any]:
        return load_manifest()

    @property
    def lm(self) -> float:
        return float(self.bundle["tiers"].low_moderate)

    @property
    def mh(self) -> float:
        return float(self.bundle["tiers"].moderate_high)

    @property
    def test_tiers(self) -> dict[str, Any]:
        return self.modeling["risk_tiers"]["test"]["tiers"]

    @property
    def primary_test(self) -> dict[str, Any]:
        return self.modeling["models"]["lgbm_clinical_core"]["test_calibrated"]

    @property
    def snapshot(self) -> str:
        return self.manifest.get("fetch", {}).get("openfda_last_updated", "n/a")


DATA = Data()
