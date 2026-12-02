"""Reference page: disproportionality safety signals (PRR / ROR / IC) against the FDA label."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from biovigil.app import charts
from biovigil.app import components as ui
from biovigil.app.data_loader import LABEL_TAGS, SIGNAL_COHORTS, filter_signals, load_signals
from biovigil.app.presets import biologic_display, boxed_warning_headline, boxed_warning_points
from biovigil.app.shell import DATA, footer, heading, html, page_head, plot
from biovigil.config import BIOLOGICS, COHORT

labels = DATA.labels
_RECOVERY = DATA.signals_metrics.get("boxed_warning_recovery", [])

#: A term outside the label screen names its own type in the table (the chart legend groups them as one).
NONCLINICAL = {"product_process": "Product or process (not screened)", "inefficacy": "Lack of efficacy (not screened)"}
COHORT_NAMES = {"full": "Full cohort", "autoimmune_only": "No oncology context", "no_long_history": "No long history"}
#: What each view keeps. Anything said about how signals change is computed from the data below, never written by hand.
COHORT_SCOPE = {
    "full": "All 30,049 reports in the sample.",
    "autoimmune_only": "Drops reports with an oncology context.",
    "no_long_history": "Drops reports listing 4 or more cohort biologics.",
}


def _keep_cohort() -> None:
    """Activating the selected view again keeps it (a segmented control would otherwise clear it)."""
    if st.session_state.get("sig_cohort") is None:
        st.session_state["sig_cohort"] = st.session_state.get("_sig_cohort_last", "full")


def _strong(sig, drug: str, cohort: str):
    d = sig[(sig["target_biologic"] == drug) & (sig["cohort"] == cohort)]
    return d[d["signal_strong"] & d["is_reportable_clinical"]]


def answer_texts(sig, drug: str, cohort: str) -> tuple[str, str]:
    """The summary sentence and the cohort note for one biologic and view, both from the data."""
    drug_all = sig[(sig["target_biologic"] == drug) & (sig["cohort"] == cohort)]
    strong = _strong(sig, drug, cohort)
    n_drug = int(drug_all["n_reports_drug"].max()) if len(drug_all) else 0
    n_terms = int(drug_all["is_reportable_clinical"].sum()) if len(drug_all) else 0
    n_box = int((strong["label_tag"] == "boxed_warning").sum())
    n_unl = int((strong["label_tag"] == "unmatched_review").sum())
    lead = (f"<strong>{drug.title()}, {COHORT_NAMES[cohort].lower()}:</strong> <strong>{len(strong):,}</strong> strong "
            f"signals among {n_terms:,} reaction terms ({n_drug:,} reports). <strong>{n_box:,}</strong> match the "
            f"boxed warning; <strong>{n_unl:,}</strong> have no label match and are hypotheses for review, not new "
            "risks. Counts are before the filters.")
    if cohort == "full":
        note = (f"{COHORT_SCOPE[cohort]} Switch the view to see which signals depend on oncology-context reports "
                "or long multi-biologic histories.")
    else:
        full = _strong(sig, drug, "full").sort_values("ic025", ascending=False)
        here = set(strong["reaction_pt"])
        lost = [pt for pt in full["reaction_pt"] if pt not in here]
        gained = [pt for pt in strong.sort_values("ic025", ascending=False)["reaction_pt"]
                  if pt not in set(full["reaction_pt"])]

        # counts only: the terms themselves are in the Cohorts tab, so the note keeps one short length
        note = (f"{COHORT_SCOPE[cohort]} Against the full cohort, {len(lost):,} strong signal"
                f"{'' if len(lost) == 1 else 's'} drop out and {len(gained):,} appear; see Cohorts. A change with the "
                "view is a reason to look closer, not an explanation.")
    return lead, note


@st.cache_data(show_spinner=False)
def longest_answer(_sig, n_rows: int) -> tuple[str, str]:
    """The longest summary and note over every biologic and view: the box keeps that height for all of them."""
    texts = [answer_texts(_sig, d, c) for d in COHORT for c in SIGNAL_COHORTS]
    return max((t[0] for t in texts), key=len), max((t[1] for t in texts), key=len)


with st.container(key="page"):
    page_head("Which reactions are reported unusually often for each biologic",
              "A screen across the 8 biologics: each reaction term is compared with how often the other 7 report it, "
              "then checked against the drug's FDA label. A signal is a hypothesis for review, not proof of harm.")

    sig = load_signals()
    with st.container(key="sig_filters_row", horizontal=True, vertical_alignment="bottom", gap="small"):
        # display selectors, not form fields: they always hold a value, so nothing is announced as required
        drug_s = st.selectbox("Biologic", COHORT, key="sig_drug", format_func=biologic_display, width=264) or COHORT[0]
        cohort = st.segmented_control("Cohort view", SIGNAL_COHORTS, key="sig_cohort", default="full",
                                      format_func=COHORT_NAMES.get, on_change=_keep_cohort) or "full"
        st.session_state["_sig_cohort_last"] = cohort
        query = st.text_input("Search reactions", key="sig_query", placeholder="e.g. infusion, tuberculosis",
                              width=208)
        # explanations sit inside the panel as text: a tooltip there would float over the next control
        with st.popover("Filters", icon=":material/tune:", key="sig_filters"), st.container(key="sig_filters_body"):
            strong_only = st.toggle("Strong signals only", key="sig_strong")
            st.caption("Evans criteria (at least 3 reports, PRR ≥ 2, chi² ≥ 4) and IC025 > 0.")
            include_all = st.toggle("Show all reaction types", key="sig_all")
            st.caption("Off hides the drug's own indication (confounding by indication) and product, process or "
                       "lack-of-efficacy terms.")
            # three statuses as checkboxes in the panel: no second menu opens inside the popover
            st.markdown("FDA label status")
            tags = [t for t in LABEL_TAGS if st.checkbox(charts.LABEL_TAG_SHORT[t], value=True, key=f"sig_tag_{t}")]
            min_a = st.slider("Minimum reports", 1, 20, 3, key="sig_min_a")
            st.caption("Evans criteria need at least 3; single-report terms are mostly noise.")

    tag_filter = [*tags, "not_clinical"] if include_all else tags
    view = filter_signals(sig, drug_s, cohort, tag_filter, strong_only, query, reportable_only=not include_all,
                          min_reports=min_a)
    lead, note = answer_texts(sig, drug_s, cohort)
    long_lead, long_note = longest_answer(sig, len(sig))
    # both paragraphs keep the height of their longest version over every biologic and view: nothing below moves
    html(f'<div class="bv-answer"><p>{ui.stable(lead, long_lead)}</p>'
         f'<p class="bv-answer-note">{ui.stable(note, long_note)}</p></div>')

    tab_map, tab_table, tab_shift = st.tabs(["Landscape", "Table", "Cohorts"], key="sig_tabs")

    with tab_map:
        cplot, clabel = st.columns([8, 4], gap="large")
        with cplot:
            heading(f"{drug_s.title()} reactions against the other 7 biologics",
                    lede="Each bubble is a reaction term. Strong signals sit in the upper right; hover or tap a "
                         "bubble for its statistics.")
            # axes span every cohort view of this drug, so switching the view moves bubbles, never the scale
            drug_rows = sig[sig["target_biologic"] == drug_s]
            size_max = float(drug_rows["a"].max()) if len(drug_rows) else None
            plot(charts.signal_landscape(view, ranges=charts.landscape_ranges(drug_rows), size_max=size_max),
                 key="landscape")
            st.caption(f"{len(view):,} reaction terms shown. Bubble area follows the report count on one scale for "
                       f"every cohort view and filter: a full-size bubble is {int(size_max or 0):,} reports.")
        # the label column has a fixed height (its text varies a lot between biologics): the tab keeps one height
        with clabel, st.container(key="sig_labelcol", height=600, border=False):
                lab = labels.get(drug_s, {})
                brand_s = lab.get("selected_brand") or BIOLOGICS[drug_s].originator_brand.title()
                eff = str(lab.get("effective_time", ""))
                eff_fmt = f"{eff[:4]}-{eff[4:6]}-{eff[6:]}" if len(eff) == 8 else eff
                heading("FDA label", lede=f"{brand_s} ({drug_s.lower()}), label effective {eff_fmt}, from openFDA.")
                html(ui.boxed_warning(boxed_warning_headline(lab.get("boxed_warning")),
                                      boxed_warning_points(lab.get("boxed_warning"), 3), brand_s, lab.get("set_id")))
                rec = [r for r in _RECOVERY if r["drug"] == drug_s]
                if rec:
                    rows = []
                    for r in rec:
                        pill = ('<span class="bv-tag">Detected</span>' if r["recovered"]
                                else '<span class="bv-tag quiet">Below threshold</span>')
                        detail = (f"Top term {r['top_pt']}: {r['top_pt_a']} reports, PRR {r['top_pt_prr']:.1f}"
                                  if r.get("top_pt") else "")
                        rows.append(f"<div class='bv-rec'>{pill}{r['concept'].replace('_', ' ').capitalize()}"
                                    f"<p>{detail}</p></div>")
                    html('<div class="bv-h bv-h-sm" role="heading" aria-level="4">Does the full-cohort screen detect '
                         "the boxed risks?</div>" + "".join(rows))
                    st.caption("Precomputed on the full cohort, whatever cohort view is selected above.")
                # exactly the sections the label matcher screens (pharmacovigilance.signals.LABEL_SECTIONS), then the
                # indications as context
                label_sections = [(t, lab.get(f)) for t, f in (("Boxed warning", "boxed_warning"),
                                                                ("Warnings and precautions", "warnings_and_cautions"),
                                                                ("Adverse reactions", "adverse_reactions"))
                                  if lab.get(f)]
                context_sections = [(t, lab.get(f)) for t, f in (("Indications and usage", "indications_and_usage"),)
                                    if lab.get(f)]
                if label_sections:
                    # the screened sections, not the whole label: named as excerpts, with the cut said and the full label
                    # one click away
                    with st.popover("Label excerpts", icon=":material/description:", key="sig_label"):
                        with st.container(key="sig_label_body", height=420):
                            url = ui.dailymed_url(lab.get("set_id"))
                            if url:
                                # said from the sections this label actually has
                                words = {1: "one section", 2: "two sections", 3: "three sections"}
                                shown = ", ".join(t.lower() for t, _ in label_sections)
                                no_box = "" if lab.get("boxed_warning") else " This label has no boxed warning."
                                html(f'<p class="bv-lede">The {words.get(len(label_sections), "sections")} the label '
                                     f"match screens ({shown}), then the indications for context, from openFDA."
                                     f'{no_box} <a href="{url}" target="_blank" rel="noopener">Full label on '
                                     "DailyMed</a></p>")
                            for title, txt in [*label_sections, *((f"{t} (context, not screened)", x)
                                                                  for t, x in context_sections)]:
                                cut = len(txt) > 6000
                                st.markdown(f"**{title}**" + (" (first 6,000 characters)" if cut else ""))
                                html(f"<div class='bv-label-text'>{escape(txt[:6000])}{'…' if cut else ''}</div>")
                            st.caption(f"Set ID {lab.get('set_id', 'n/a')}")

    with tab_table:
        heading(f"{len(view):,} reaction terms for {drug_s.title()}",
                lede="Strong signals first, then by IC025. Reports = reports naming both the drug and the reaction.")
        # one fixed-height region for the table and for its empty state, so a filter never resizes the page
        with st.container(key="sig_table", height=460):
            if view.empty:
                html('<section class="bv-empty" role="status"><div class="bv-empty-h" role="heading" aria-level="4">'
                     "No reaction terms match these filters</div><p>Clear the search, lower the minimum number of "
                     "reports or switch off Strong signals only in Filters.</p></section>")
            else:
                # every statistic the landscape shows on hover is a column here, so none is pointer-only
                rows = [(pt, f"{int(a):,}", f"{p:.2f} ({lo:.2f}–{hi:.2f})", f"{r:.2f} ({rlo:.2f}–{rhi:.2f})",
                         f"{chi:.1f}", f"{ic:.2f}", "Strong" if strong else "–", NONCLINICAL.get(cat) or charts.LABEL_TAG_SHORT.get(tag, tag))
                        for pt, a, p, lo, hi, r, rlo, rhi, chi, ic, strong, tag, cat in zip(
                            view["reaction_pt"], view["a"], view["prr"], view["prr_lcl"], view["prr_ucl"],
                            view["ror"], view["ror_lcl"], view["ror_ucl"], view["chi2_yates"],
                            view["ic025"], view["signal_strong"], view["label_tag"], view["pt_category"])]
                html(ui.data_table(["Reaction (MedDRA PT)", "Reports", "PRR (95% CI)", "ROR (95% CI)", "χ² (Yates)",
                                    "IC025", "Signal", "FDA label"],
                                   rows, numeric=[False, True, True, True, True, True, False, False],
                                   caption=f"Reaction terms for {drug_s.title()}",
                                   widths=[None, "76px", "160px", "160px", "88px", "68px", "68px", "224px"]))
        st.caption("Each biologic is compared with the other 7 in this sample, not with all of FAERS. That dilutes "
                   "class risks they share, such as anti-TNF tuberculosis, so a missing signal is not evidence of "
                   "safety.")

    with tab_shift:
        heading(f"How the cohort view changes {drug_s.title()} signals (IC025)",
                lede="IC025 of up to 12 clinical reaction terms in the three cohort views: terms with at least 5 "
                     "full-cohort reports, ranked by how much their IC025 changes between views and by their "
                     "full-cohort IC025. A marker that moves shows a change in IC025; a missing marker means the term "
                     "is absent from that view. The cohort view, search and Filters above do not apply here.")
        plot(charts.cohort_shift(sig, drug_s), key="shift")
        # the same values as a table, full terms included: reachable by keyboard, not only by pointer
        with st.popover("Values as a table", icon=":material/table:", key="shift_table"), \
                st.container(key="shift_table_body"):
            frame = charts.cohort_shift_frame(sig, drug_s)
            cols = [c for c in SIGNAL_COHORTS if c in frame]
            html(ui.data_table(["Reaction (MedDRA PT)", *[COHORT_NAMES[c] for c in cols]],
                               [(pt, *("–" if pd.isna(frame.at[pt, c]) else f"{frame.at[pt, c]:.2f}" for c in cols))
                                for pt in frame.index],
                               caption=f"IC025 by cohort view for {drug_s.title()}"))
            st.caption("IC025 in each cohort view; – means the term is absent from that view.")

    footer()
