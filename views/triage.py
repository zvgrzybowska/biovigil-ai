"""Triage report: the product's main view.

Left, the report as it arrives: every model input on one compact form, nothing assumed. Right, the triage
report, which follows the form live: the review tier and its estimate first, then the label checklist, the
facts that moved the score and how reports like it turned out in 2025. The top bar carries the progress on
this report and the export.

The whole result is computed from session state before anything is drawn, so every region is rendered once
per run, in place: nothing is filled in late and nothing on the page moves when a field or a tick changes.
"""

from __future__ import annotations

import hashlib
from html import escape
from dataclasses import dataclass, field, replace
from typing import Any

import streamlit as st

from biovigil.app import components as ui
from biovigil.app import intake
from biovigil.app.data_loader import load_test_predictions
from biovigil.app.presets import (
    CONCOMITANT_LABELS,
    CONCOMITANT_SHORT,
    VIGNETTES_BY_KEY,
    ChecklistItem,
    biologic_display,
    boxed_warning_headline,
    boxed_warning_points,
    build_checklist,
)
from biovigil.app.shell import DATA, footer, html, topbar
from biovigil.app.triage_report import PRIORITY_NAMES, factor_rows, report_html, report_markdown, score_context
from biovigil.config import BIOLOGICS, COHORT, INDICATION_GROUPS
from biovigil.models.explain import explain_patient
from biovigil.models.features import CONCOMITANT_FLAGS

ss = st.session_state
PRIORITIES = ("critical", "important", "routine")
#: The drug-class glossary, opened on click beside the label (a definition list is too long for a tooltip).
CLASSES_GLOSSARY = (
    "Tick every class the report lists besides this biologic.\n\n"
    + "\n".join(f"- **{CONCOMITANT_SHORT[f]}**: {CONCOMITANT_LABELS[f]}" for f in CONCOMITANT_FLAGS
                if CONCOMITANT_SHORT[f] != CONCOMITANT_LABELS[f])
    + "\n\n**Other biologic** switches on by itself when two or more cohort biologics are listed, as in the "
      "training data."
)


@st.cache_data(show_spinner=False, max_entries=256)
def explain(items: tuple[tuple[str, Any], ...]) -> dict[str, Any]:
    """Score and explain one record. Cached, so ticking the checklist never re-runs the model."""
    return explain_patient(dict(items), DATA.bundle, top_k=6)


def item_key(rid: str, item: ChecklistItem) -> str:
    """A tick belongs to the report and the checklist rule, not to the wording, which can carry live values."""
    return f"chk_{rid}_" + hashlib.sha1(item.ident.encode()).hexdigest()[:10]


def remember_wording(key: str, text: str) -> None:
    """Note what an item said when it was ticked, so a later change of its values can be flagged, never lost."""
    ss.setdefault("_ticked_text", {})[key] = text if ss.get(key) else None
    ss["_rereview"] = set(ss.get("_rereview") or set()) - {key}  # ticked again: reviewed against the new wording


def changed_since_ticked(key: str, text: str) -> bool:
    seen = (ss.get("_ticked_text") or {}).get(key)
    return bool(ss.get(key)) and seen is not None and seen != text


@dataclass
class Result:
    """Everything the page shows about the scored report."""

    exp: dict[str, Any]
    ctx: Any
    factors: list[dict[str, Any]]
    items: list[ChecklistItem]
    headline: str | None
    label: dict[str, Any]
    brand: str
    model_line: str
    probability: float = field(init=False)
    tier: str = field(init=False)

    def __post_init__(self) -> None:
        self.probability = float(self.exp["probability_calibrated"])
        self.tier = str(self.exp["risk_tier"])


def score(rep: dict[str, Any]) -> Result:
    exp = explain(tuple(sorted(rep.items(), key=lambda kv: kv[0])))
    drug = rep["target_biologic"]
    ctx = score_context(float(exp["probability_calibrated"]), str(exp["risk_tier"]), drug, load_test_predictions(),
                        DATA.test_tiers)
    label = DATA.labels.get(drug, {})
    headline = boxed_warning_headline(label.get("boxed_warning"))
    items = build_checklist(rep, label)
    if headline:  # the boxed warning itself is shown above the list
        items = [it for it in items if it.category != "FDA Boxed Warning"]
    tm = DATA.primary_test
    model_line = (f"LightGBM on intake-time facts only; trained on 2021–2023 reports, calibrated and tiered on "
                  f"2024, tested once on {tm['n']:,} sampled 2025 FAERS reports for the eight biologics (AUROC "
                  f"{tm['auroc']:.2f}, calibration error {tm['ece']:.3f}). openFDA snapshot {DATA.snapshot}.")
    return Result(exp=exp, ctx=ctx, factors=factor_rows(exp, top_n=6), items=items, headline=headline, label=label,
                  brand=label.get("selected_brand") or BIOLOGICS[drug].originator_brand.title(),
                  model_line=model_line)


# ---------------------------------------------------------------------------
# State of this run: the form is already in session state, so the result is known before anything is drawn
# ---------------------------------------------------------------------------

rid = ss.get("in_report_id", "r")
missing = intake.missing_fields()
# one problem at a time, out-of-range entries first: (short text for the field, full explanation)
rng = intake.range_problem()
problem = (rng[1], rng[2]) if rng else intake.count_problem()
problem_key = rng[0] if rng else ("in_nconc" if problem else None)
note = intake.count_note()
rep = intake.current_patient()
drug = rep["target_biologic"]
origin = VIGNETTES_BY_KEY.get(ss.get("in_origin") or "")

result: Result | None = None
failure: str | None = None
if not missing and not problem:
    try:
        result = score(rep)
    except Exception as err:  # artifacts missing or out of step with the code: say so and keep the form usable
        failure = (f"{type(err).__name__}: {err}. Check that the model bundle in models/ matches this version of "
                   "the app (run scripts/train_models.py to rebuild it).")

# one line under the title, the same formula for every report, so an edit never changes its height
# the summary shows what was entered, never a converted value: an entry that fails validation says so
bad = rng[0] if rng else None
age_txt = ("age needs correcting" if bad == "in_age" else
           "age not reported" if rep["age_years"] is None else f"{rep['age_years']:g} y")
sex_txt = {"F": "female", "M": "male"}.get(rep["sex"] or "", "sex not reported")
raw_n = ss.get("in_nconc")
conc_txt = ("drug count needs correcting" if bad == "in_nconc" else "drug count not entered" if raw_n is None
            else f"{float(raw_n):g} concomitant drug{'' if float(raw_n) == 1 else 's'}")
if drug:  # the brand and class are already in the Biologic field; the line carries the rest of the report
    summary = f"{rep['indication_group'] or 'Indication not chosen'} · {age_txt}, {sex_txt} · {conc_txt}"
else:
    summary = "A blank report: nothing is assumed until you enter it."
if origin and not ss.get("in_edited"):
    tag, case_label = "Synthetic case", f"Synthetic case: {origin.title}"
elif origin:
    tag, case_label = "Edited synthetic case", f"Edited synthetic case, started from {origin.title}"
else:
    tag, case_label = "New report", "New report"

previous: float | None = None
done_priority = n_priority = 0
if result:
    last = ss.get("_last_score") or {}
    same = last.get("rid") == rid
    # the marker travels from the estimate on screen before this run: an edit, a teaching case or an undo alike
    if last.get("p") is not None and last["p"] != result.probability:
        previous = float(last["p"])
        ss["_travel"] = ss.get("_travel", 0) + 1
    if same and last.get("tier") not in (None, result.tier):
        st.toast(f"Review tier changed from {last['tier']} to {result.tier}.")
    ss["_last_score"] = {"rid": rid, "p": result.probability, "tier": result.tier}
    # a tick given before an item's wording changed no longer counts: the item is unticked and marked for re-review
    # (the screen, the count and the export all agree)
    for it in result.items:
        k = item_key(rid, it)
        if changed_since_ticked(k, it.text):
            ss[k] = False
            ss["_rereview"] = set(ss.get("_rereview") or set()) | {k}
    # one precision for the cutoffs everywhere they are printed (scale, evidence copy, export): as many decimals as
    # keep this estimate apart from them
    knd = max(1, ui.score_digits(result.probability, DATA.lm, DATA.mh))
    cut_text = f"Moderate from {ui.pct(DATA.lm, knd)}, High from {ui.pct(DATA.mh, knd)}"
    # the top-bar count covers the whole checklist, so 10/10 means every check is done, routine ones included
    n_priority = len(result.items)
    done_priority = sum(bool(ss.get(item_key(rid, it))) for it in result.items)
else:
    # keep the last estimate (the marker travels from it when a result returns), but no tier: no false tier toast
    ss["_last_score"] = {"rid": rid, "p": (ss.get("_last_score") or {}).get("p")}

# ---------------------------------------------------------------------------
# Top bar: where you are, progress on this report, export
# ---------------------------------------------------------------------------

with topbar():
    with st.container(key="undo_note", horizontal=True, vertical_alignment="center", gap=None):
        if intake.notice_shown():
            n_undo = intake.undo_count()
            msg = "Your edited report was replaced." if n_undo == 1 else f"{n_undo} edited reports replaced."
            # the stylesheet shows the full sentence where the bar has room and the short one where it has not
            html(f'<p class="bv-undo" role="status"><span class="l">{msg}</span><span class="s">Report replaced.</span></p>')
            st.button("Undo", key="undo", on_click=intake.undo_replace, icon=":material/undo:", type="tertiary")
            st.button("Dismiss", key="undo_dismiss", on_click=intake.dismiss_undo, icon=":material/close:",
                      type="tertiary")
    html(ui.steps(not missing and not problem, result.tier if result else None, done_priority, n_priority))
    # a tooltip only while Export is unavailable: an open menu never sits under its own tooltip
    with st.popover("Export", icon=":material/download:", disabled=result is None, key="export", type="primary",
                    help=None if result else ("Correct the flagged entry first." if problem or failure
                                              else "Enter the required report details first.")):
        if result:
            menu = st.container(key="export_menu", gap=None)
            menu.html('<p class="bv-menu-h">Download the triage report</p><p class="bv-menu-sub">Tier, 2025 evidence, '
                      "factors and your checklist ticks.</p>")
            # an item whose wording changed after its tick is exported unticked and says so, as on screen
            export_items, checked = [], set()
            for it in result.items:
                k = item_key(rid, it)
                if k in (ss.get("_rereview") or set()):
                    export_items.append(replace(it, text=f"{it.text} (ticked before this item changed: review again)"))
                else:
                    export_items.append(it)
                    if ss.get(k):
                        checked.add(it.text)
            md = report_markdown(
                patient=rep, ctx=result.ctx, factors=result.factors, checklist=export_items,
                boxed_headline=result.headline, case_label=case_label, concomitant_labels=CONCOMITANT_LABELS,
                model_line=result.model_line, snapshot=DATA.snapshot, checked=checked,
                estimate_text=f"{ui.score_text(result.probability, DATA.lm, DATA.mh)}%", cutoffs_text=cut_text,
            )
            fname = f"biovigil-triage-{drug.lower()}-{result.tier.lower()}"
            menu.download_button("Markdown (.md)", md, file_name=f"{fname}.md", mime="text/markdown", key="dl_md",
                                 icon=":material/description:", on_click="ignore", width="stretch", type="tertiary")
            menu.download_button("Printable page (.html)",
                               report_html(md, f"BioVigil AI triage report: {drug.title()}"),
                                 file_name=f"{fname}.html", mime="text/html", icon=":material/print:",
                                 key="dl_html", on_click="ignore", width="stretch", type="tertiary")

panes = st.container(key="panes", horizontal=True, gap=None)
left = panes.container(key="intake", gap=None)
right = panes.container(key="report", gap=None)

# ---------------------------------------------------------------------------
# The report as it arrives: every input visible, required facts marked
# ---------------------------------------------------------------------------

with left:
    html('<div class="bv-pane-h" id="bv-intake"><div class="bv-pane-t" role="heading" aria-level="2">Report details'
         '</div><p><i aria-hidden="true">*</i> required</p></div>')
    st.selectbox("Biologic", COHORT, key="in_biologic", format_func=biologic_display, on_change=intake.edited,
                 index=None, required=True, placeholder="Select the biologic")
    st.selectbox("Indication group", INDICATION_GROUPS, key="in_indication", on_change=intake.edited,
                 index=None, required=True, placeholder="Select, or Other / Unknown")
    st.segmented_control("Role in the report", intake.ROLES, key="in_role", on_change=intake.edited,
                         format_func=str.capitalize, width="stretch", required=True,
                         help="How the reporter listed the biologic: suspect, concomitant or interacting.")
    c1, c2 = st.columns(2, gap="small")
    # Route, cohort biologics and sex always hold a value ("Not reported" included), so they are not marked required:
    # the four starred facts are the only ones the model cannot score without, and that is what is announced
    c1.selectbox("Route", intake.ROUTES, key="in_route", on_change=intake.edited, format_func=intake.ROUTE_NAMES.get)
    # no browser-side limits: the app checks the ranges (intake.RANGES), so an entry outside them is explained and
    # blocks the result and Export, instead of the field showing one number while the report uses another
    c2.number_input("Cohort biologics", key="in_ntb", step=1.0, format="%g",
                    on_change=intake.edited,
                    help="How many of the eight cohort biologics the report lists, this one included. "
                         "4 or more marks a long multi-biologic history.")
    c1, c2 = st.columns(2, gap="small")
    # optional facts: value=None makes a cleared field mean "not reported", never the field's minimum; weight is
    # whole kilograms, so the number shown is the number scored and exported
    c1.number_input("Age (years)", value=None, key="in_age", step=1.0, format="%g", on_change=intake.edited,
                    placeholder="Not reported")
    c2.number_input("Weight (kg)", value=None, key="in_weight", step=0.5, format="%g",
                    on_change=intake.edited, placeholder="Not reported")
    # what is on screen now (after an Undo too) is what a re-tap of the selected option keeps
    ss["_sex_last"] = ss.get("in_sex") or "Not reported"
    st.segmented_control("Sex", intake.SEXES, key="in_sex", on_change=intake.sex_edited,
                         format_func=intake.SEX_NAMES.get, width="stretch")

    with st.container(key="count", gap=None):
        st.number_input("Concomitant drugs", value=None, key="in_nconc", step=1.0, format="%g",
                        on_change=intake.edited, placeholder="0 if none are listed", required=True,
                        help="Every other medicine on the report, counted once per product, including any other "
                             "cohort biologic. The strongest single input of the model.")
        # one line, always present: the hint turns into the problem, so nothing below it moves
        # the marker in the hint tells the stylesheet which field to outline when the problem sits elsewhere
        mark = f'<i class="bv-bad-{problem_key}" aria-hidden="true"></i>' if problem_key else ""
        if problem and problem_key == "in_nconc":
            html(f'<p class="bv-hint bad" role="alert" id="bv-count-error">{mark}{problem[0]}</p>')
        elif note:
            html(f'<p class="bv-hint warn" role="status">{mark}{note}</p>')
        else:
            html(f'<p class="bv-hint">{mark}Every other medicine on the report.</p>')

    other_derived = intake.other_biologic_derived()
    with st.container(key="classes_label", horizontal=True, vertical_alignment="center", gap=None):
        st.markdown("Drug classes on the report")
        with st.popover("Definitions", key="classes_def", type="tertiary"), st.container(key="classes_def_body"):
            st.markdown(CLASSES_GLOSSARY)
    cc = st.columns(2, gap="small")
    for i, flag in enumerate(CONCOMITANT_FLAGS):
        if other_derived and flag == "cm_other_biologic_targeted":  # the pipeline's rule, shown as it is applied
            cc[i % 2].checkbox(CONCOMITANT_SHORT[flag], value=True, disabled=True, key="other_bio_derived_view")
        else:
            cc[i % 2].checkbox(CONCOMITANT_SHORT[flag], key=f"in_{flag}", on_change=intake.edited)

    derived = intake.oncology_derived()
    onc_help = (f"On because {derived}, as in the training data. It stays on while "
                + ("any of these applies" if len(intake.oncology_reasons()) > 1 else "that applies")
                + (", and your own setting (on) is kept for when none does." if ss.get("in_onc") else ".")
                if derived else "Switch on when another drug on the report is given for a malignancy.")
    # the help sits beside the switch, not inside its label: tapping it can never flip the switch
    with st.container(key="onc_row", horizontal=True, vertical_alignment="center", gap=None):
        if derived:
            st.toggle("Oncology context", value=True, disabled=True, key="onc_derived_view")
        else:
            st.toggle("Oncology context", key="in_onc", on_change=intake.edited)
        st.markdown(" ", help=onc_help)
    footer("side")
    # stacked layouts: one line between the form and the report, the full note one tap away
    with st.container(key="foot_short", horizontal=True, vertical_alignment="center", gap=None):
        html('<p class="bv-foot-short">Research prototype for pharmacovigilance triage, not a clinical decision '
             "tool.</p>")
        with st.popover("Intended use", key="foot_more", type="tertiary"), st.container(key="foot_more_body"):
            footer()

# ---------------------------------------------------------------------------
# The triage report: it follows the form
# ---------------------------------------------------------------------------

with right:
    # the title row: the case tag opens the case narrative on click or tap (a hover title alone is unreachable by
    # touch); a new report keeps a plain tag
    with st.container(key="rhead", horizontal=True, vertical_alignment="center", gap=None):
        html(f'<div class="bv-rh-t" role="heading" aria-level="2" id="bv-report-head">'
             f'{escape(drug.title() if drug else "New report")}<span class="bv-sr"> triage report</span></div>')
        if origin:
            with st.popover(tag, key="case_tag", type="tertiary"), st.container(key="case_tag_body", gap=None):
                st.markdown(f"**{origin.title}**")
                st.markdown(f"{origin.narrative} Expected tier: {origin.expected_tier}.")
                st.caption("A synthetic teaching case, not a real report.")
        elif tag != "New report" or drug:
            html(f'<span class="bv-tag">{escape(tag)}</span>')
    html(f'<div class="bv-rh"><p title="{escape(summary)}">{escape(summary)}</p></div>')

    if missing and rng:  # an entry out of range is explained even before the required facts are in
        html(ui.blocked_state(f"{rng[2]} Still needed: {', '.join(missing)}.", "An entry is outside its accepted range"))
    elif missing:
        html(ui.empty_state(missing))
    elif problem:
        html(ui.blocked_state(problem[1], "The drug count needs a second look" if problem_key == "in_nconc"
                              else "An entry is outside its accepted range"))
    elif failure:
        html(ui.error_state("The model could not score this report", failure))

    if result:
        # the entry animation is only for a panel drawn afresh (after an empty or blocked state); a kept panel moves its
        # marker by transition, which can retarget mid-flight
        html(ui.result_panel(result.ctx, DATA.lm, DATA.mh, result.factors, previous, ss.get("_travel", 0),
                             enter=not ss.get("_had_panel")))
        html(ui.mobile_jump(result.tier, ui.score_text(result.probability, DATA.lm, DATA.mh)))

        tab_check, tab_why, tab_evidence = st.tabs(["Checklist", "Why this score", "2025 evidence"], key="report_tabs")

        with tab_check:
            html(ui.boxed_warning(result.headline, boxed_warning_points(result.label.get("boxed_warning"), 3),
                                  result.brand, result.label.get("set_id")))
            # the note sits above the checks: a check this report's details add or drop never moves it
            html('<p class="bv-note">From the FDA label and this report\'s co-medication. The full prescribing '
                 "information and local protocols take precedence over this checklist.</p>")
            with st.container(key="checks", gap=None):
                # phones hide the top-bar steps, so the overall count is restated here (hidden on wider screens)
                html(f'<p class="bv-checks-total">{done_priority} of {n_priority} checks done</p>')
                # checks that hold for every report of this biologic come first, by priority; the checks this report's
                # own details add (co-medication, age, history, missing fields) follow in one group, so an edit that
                # adds or removes one never moves the checks above it
                rereview = ss.get("_rereview") or set()
                groups = [(PRIORITY_NAMES[pr], [it for it in result.items if it.priority == pr and not it.conditional])
                          for pr in PRIORITIES]
                order = {pr: i for i, pr in enumerate(PRIORITIES)}
                # the report's own checks keep their slots for this report: one that stops applying after an edit
                # stays as a quiet "no longer applies" row, and new ones join at the end, so unchanged rows never move
                slots_key = f"_cond_slots_{rid}"
                slots = list(ss.get(slots_key) or [])
                current = {it.ident: it for it in result.items if it.conditional}
                for it in sorted(current.values(), key=lambda it: order[it.priority]):
                    if it.ident not in {x["ident"] for x in slots}:
                        slots.append({"ident": it.ident, "text": it.text})
                ss[slots_key] = slots
                groups.append(("From this report's details", [current.get(x["ident"]) or x for x in slots]))
                for name, group in groups:
                    if not group:
                        continue
                    live = [it for it in group if not isinstance(it, dict)]
                    done = sum(bool(ss.get(item_key(rid, it))) for it in live)
                    html(ui.checklist_group(name, done, len(live)))
                    for it in group:
                        if isinstance(it, dict):  # a slot whose check no longer applies to this report
                            st.checkbox(f"{ui.plain(it['text'])} *No longer applies after your edit*", value=False,
                                        disabled=True, key=f"na_{rid}_" + hashlib.sha1(it["ident"].encode()).hexdigest()[:10])
                            continue
                        # the source is emphasis, styled quiet: no markup reaches the checkbox's accessible name
                        k = item_key(rid, it)
                        # a re-review item says so in place of its source line, so the row keeps its height
                        lead = "Resolve first · " if it.conditional and it.priority == "critical" else ""
                        meta = ("Ticked before it changed: review again" if k in rereview else f"{lead}{it.source}")
                        st.checkbox(f"{ui.plain(it.text)} *{meta}*", key=k,
                                    on_change=remember_wording, args=(k, it.text))

        with tab_why:
            html(ui.factor_list(result.factors))
            html('<p class="bv-note">The six facts that moved the model score most, against the average report. '
                 "<b>Age was supplied</b> means the report states an age at all; the age itself is a separate fact. "
                 "Raw odds is the multiplier each one applies before calibration. These are reporting associations "
                 "learned from FAERS, not causes; every input feeds the score.</p>")

        with tab_evidence:
            html(ui.evidence_table(result.ctx, drug))
            mh_ = DATA.modeling["risk_tiers"]["test"]["moderate_or_high"]
            low_rate = DATA.test_tiers["Low"]["observed_severe_rate"]
            html(
                '<ul class="bv-reading">'
                f"<li><b>The tier</b> sets the review queue. Cutoffs were fixed on 2024 reports: Low below "
                f"{ui.pct(DATA.lm, knd)}, Moderate from {ui.pct(DATA.lm, knd)}, High from {ui.pct(DATA.mh, knd)}. In 2025, Moderate "
                f"and High together flagged {ui.pct(mh_['flag_rate'], 0)} of reports and caught "
                f"{ui.pct(mh_['sensitivity'], 0)} of the severe ones; {ui.pct(low_rate, 0)} of Low-tier reports were "
                "still severe, so Low never means ignore.</li>"
                "<li><b>The model estimate</b> is the calibrated probability that a report like this one describes "
                "a severe outcome. It describes the report, not the patient's prognosis.</li>"
                "<li><b>Reports with similar scores</b> are the 2025 reports in the same tier whose estimates were "
                "closest to this one, pooled across all eight biologics. Their interval is the uncertainty of that "
                "group's observed rate, not of this report's risk.</li>"
                f"<li><b>Rank.</b> This estimate is higher than {ui.pct(result.ctx.percentile, 0)} of the "
                f"{result.ctx.n_test:,} sampled 2025 reports, which were never seen in training.</li></ul>"
            )
            html(f'<p class="bv-note">{result.model_line}</p>')
            with st.container(key="morelink"):
                st.page_link("views/model.py", label="Model evidence: calibration, tiers and subgroup checks",
                             icon=":material/arrow_forward:", icon_position="right")

ss["_had_panel"] = result is not None
