"""Tests for the Milestone 4 Streamlit app (real artifacts, no network)."""

from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

from biovigil.config import COHORT, PROJECT_ROOT

ARTIFACTS = [
    PROJECT_ROOT / "models" / "triage_bundle.joblib",
    PROJECT_ROOT / "models" / "test_predictions.parquet",
    PROJECT_ROOT / "data" / "processed" / "pv_signals.parquet",
    PROJECT_ROOT / "data" / "processed" / "drug_labels.json",
    PROJECT_ROOT / "reports" / "modeling_metrics.json",
    PROJECT_ROOT / "reports" / "signals_metrics.json",
]
pytestmark = pytest.mark.skipif(not all(p.exists() for p in ARTIFACTS),
                                reason="pipeline artifacts not built (run scripts/train_models.py, compute_signals.py)")

warnings.filterwarnings("ignore", message=".*ScriptRunContext.*")
warnings.filterwarnings("ignore", message=".*No runtime found.*")

from biovigil.app import charts, components as ui, data_loader as dl  # noqa: E402
from biovigil.app.presets import (  # noqa: E402
    VIGNETTES,
    VIGNETTES_BY_KEY,
    boxed_warning_headline,
    boxed_warning_points,
    build_checklist,
)
from biovigil.models.explain import explain_patient  # noqa: E402


@pytest.fixture(scope="module")
def bundle():
    return dl.load_bundle()


@pytest.fixture(scope="module")
def modeling():
    return dl.load_metrics("modeling")


@pytest.fixture(scope="module")
def preds():
    return dl.load_test_predictions()


@pytest.fixture(scope="module")
def signals():
    return dl.load_signals()


@pytest.fixture(scope="module")
def labels():
    return dl.load_drug_labels()


# ---------------------------------------------------------------------------
# data_loader
# ---------------------------------------------------------------------------


def test_load_bundle(bundle):
    for key in ("preprocessor", "model", "calibrator", "tiers"):
        assert key in bundle
    assert bundle["feature_set"] == "clinical_core"
    assert 0 < bundle["tiers"].low_moderate < bundle["tiers"].moderate_high < 1


def test_load_tables(preds, signals):
    assert len(preds) == 5813
    assert {"severe_outcome", "p_raw", "p_calibrated", "risk_tier"} <= set(preds.columns)
    assert set(signals["cohort"]) == set(dl.SIGNAL_COHORTS)
    assert set(signals["target_biologic"]) == set(COHORT)


def test_load_labels_and_metrics(labels, modeling):
    assert set(labels) == set(COHORT)
    assert modeling["protocol"]["split_sizes"]["test"] == 5813
    sig = dl.load_metrics("signals")
    assert "boxed_warning_recovery" in sig
    assert isinstance(dl.load_metrics("eda"), dict)
    with pytest.raises(KeyError):
        dl.load_metrics("nope")
    man = dl.load_manifest()
    assert "slices" not in man and man["n_slices"] == 160


def test_find_brand_image_returns_existing_png_or_none():
    for kind in ("icon", "logo"):
        p = dl.find_brand_image(kind)
        assert p is None or (isinstance(p, Path) and p.suffix == ".png" and p.exists())


def test_filter_signals(signals):
    full = dl.filter_signals(signals, "RITUXIMAB", "full")
    assert len(full) > 0 and (full["target_biologic"] == "RITUXIMAB").all()
    assert full["is_reportable_clinical"].all()
    strong = dl.filter_signals(signals, "RITUXIMAB", "full", strong_only=True)
    assert strong["signal_strong"].all() and len(strong) < len(full)
    boxed = dl.filter_signals(signals, "RITUXIMAB", "full", label_tags=["boxed_warning"])
    assert set(boxed["label_tag"]) == {"boxed_warning"}
    q = dl.filter_signals(signals, "INFLIXIMAB", "no_long_history", query="infusion")
    assert q["reaction_pt"].str.contains("nfusion").all()
    assert (dl.filter_signals(signals, "DUPILUMAB", min_reports=5)["a"] >= 5).all()


def test_autoimmune_only_drops_rituximab_oncology_signal(signals):
    def strong(cohort):
        df = dl.filter_signals(signals, "RITUXIMAB", cohort, strong_only=True, reportable_only=False,
                               label_tags=None)
        return set(df["reaction_pt"])

    assert "Diffuse large B-cell lymphoma" in strong("full")
    assert "Diffuse large B-cell lymphoma" not in strong("autoimmune_only")


# ---------------------------------------------------------------------------
# charts
# ---------------------------------------------------------------------------


def _ok(fig):
    assert isinstance(fig, go.Figure)
    assert len(fig.data) > 0
    fig.to_dict()  # validates the whole figure spec


def test_chart_builders(bundle, modeling, preds, signals):
    exp = explain_patient(VIGNETTES[0].record(), bundle)
    lm, mh = bundle["tiers"].low_moderate, bundle["tiers"].moderate_high
    view = dl.filter_signals(signals, "INFLIXIMAB", "full")
    figs = [
        charts.shap_waterfall(exp),
        charts.signal_landscape(view),
        charts.cohort_shift(signals, "RITUXIMAB"),
        charts.model_comparison(modeling),
        charts.roc_curves(preds),
        charts.pr_curves(preds),
        charts.calibration_curve(preds),
        charts.decision_curve(preds, lm, mh),
        charts.ablation_chart(modeling),
        charts.global_shap(modeling["shap_global"], 15),
        charts.tier_outcomes(modeling["risk_tiers"]["test"]),
        *(charts.subgroup_chart(modeling, d) for d in
          ("target_biologic", "sex", "age_group", "reporter_qualification", "sensitivity")),
    ]
    for f in figs:
        _ok(f)


def test_signal_landscape_empty_is_safe(signals):
    fig = charts.signal_landscape(signals.iloc[0:0])
    assert isinstance(fig, go.Figure)


def test_shap_waterfall_adds_up(bundle):
    exp = explain_patient(VIGNETTES[3].record(), bundle)
    wf = charts.shap_waterfall(exp, top_n=5).data[0]
    assert wf.base == pytest.approx(exp["base_value_logodds"])
    assert sum(wf.x[:-1]) == pytest.approx(wf.x[-1])  # relative steps sum to the net shift
    assert wf.base + wf.x[-1] == pytest.approx(exp["raw_logodds"], abs=1e-6)


def test_global_shap_top15(modeling):
    fig = charts.global_shap(modeling["shap_global"], 15)
    assert len(fig.data[0].y) == 15


def test_net_benefit_matches_definition():
    y = np.array([1, 0, 1, 0, 0])
    p = np.array([0.9, 0.8, 0.4, 0.1, 0.2])
    nb = charts.net_benefit(y, p, np.array([0.5]))[0]
    assert nb == pytest.approx(1 / 5 - 1 / 5 * 0.5 / 0.5)


def test_calibration_bins_cover_all_rows(preds):
    b = charts.calibration_bins(preds["severe_outcome"].to_numpy(), preds["p_calibrated"].to_numpy())
    assert len(b) == 10 and b["n"].sum() == len(preds)


def test_model_comparison_uses_reported_metrics(modeling):
    fig = charts.model_comparison(modeling)
    au = dict(zip(fig.data[0].x, fig.data[0].y))
    assert au["LightGBM (primary)"] == pytest.approx(0.787, abs=1e-3)
    assert au["Drug-only LR"] == pytest.approx(0.637, abs=1e-3)


def test_roc_auc_from_predictions_matches_metrics(preds, modeling):
    from sklearn.metrics import roc_auc_score

    auc = roc_auc_score(preds["severe_outcome"], preds["p_calibrated"])
    assert auc == pytest.approx(modeling["models"]["lgbm_clinical_core"]["test_calibrated"]["auroc"], abs=1e-6)


def _visible(html: str) -> str:
    """Drop the invisible worst-case copies that only reserve height (``ui.stable``)."""
    import re

    return re.sub(r'<span class="bv-ghost" aria-hidden="true">.*?</span></span>', "</span>", html, flags=re.S)


def _ctx(preds, modeling, p, tier, drug="RITUXIMAB"):
    from biovigil.app.triage_report import score_context

    return score_context(p, tier, drug, preds, modeling["risk_tiers"]["test"]["tiers"])


@pytest.mark.parametrize("p,tier", [(0.04, "Low"), (0.30, "Moderate"), (0.97, "High")])
def test_result_panel_places_marker_and_names_tier(p, tier, preds, modeling):
    out = _visible(ui.result_panel(_ctx(preds, modeling, p, tier), 0.224932, 0.362319))
    assert f'class="bv-result {tier}"' in out and f"{tier} tier" in out
    assert f"--to:{p * 100:.2f}%" in out and "bv-mv moved" not in out
    assert f'class="bv-est">{p * 100:.0f}%' in out
    assert ("bv-pin start" in out) if p < 0.06 else ("bv-pin end" in out) if p > 0.94 else ("bv-pin mid" in out)
    # every number names its reference population, and a Low tier is never left as "safe"
    assert "2025 test sample" in out and f"{tier}-tier reports" in out
    assert ("still needs routine review" in out) == (tier == "Low")


def test_result_panel_marker_travels_from_the_previous_estimate(preds, modeling):
    ctx = _ctx(preds, modeling, 0.30, "Moderate")
    out = ui.result_panel(ctx, 0.224932, 0.362319, previous=0.10)
    assert "bv-mv moved" in out and "--from:10.00%" in out and "--to:30.00%" in out
    assert "bv-mv moved" not in ui.result_panel(ctx, 0.224932, 0.362319, previous=0.30)


def test_score_text_never_contradicts_the_tier():
    lm, mh = 0.224932, 0.362319
    assert ui.score_text(0.41, lm, mh) == "41"
    assert ui.score_text(0.368, lm, mh) == "36.8"
    # next to a cutoff, the estimate and the cutoff never print as the same number (with the same precision)
    for p, cut in ((0.2249, lm), (0.36226, mh), (0.36232, mh)):
        nd = max(1, ui.score_digits(p, lm, mh))
        assert ui.score_text(p, lm, mh) != f"{cut * 100:.{nd}f}"
    assert not ui.score_text(0.2249, lm, mh).startswith("22.5")  # never rounded up into the Moderate cutoff


def test_steps_follow_the_report():
    blank = ui.steps(False, None, 0, 0)
    assert blank.count('class="now"') == 1 and blank.count('class="todo"') == 2 and "Checklist <b>" not in blank
    working = ui.steps(True, "High", 2, 6)
    assert working.count('class="done"') == 2 and 'class="now"' in working
    assert '<b class="High">High</b> tier' in working and "Checklist <b>2/6</b>" in working
    assert ui.steps(True, "Low", 3, 3).count('class="done"') == 3


def test_empty_blocked_and_error_states_name_the_way_out():
    empty = ui.empty_state(["Biologic", "Concomitant drugs"])
    assert "<li>Biologic</li>" in empty and "<li>Concomitant drugs</li>" in empty and 'role="status"' in empty
    blocked = ui.blocked_state("3 drug classes are ticked <b>")
    assert 'role="alert"' in blocked and "&lt;b&gt;" in blocked
    assert "could not" in ui.error_state("The model could not score this report", "FileNotFoundError: x")


def test_boxed_warning_html():
    box = ui.boxed_warning("Serious infections", ["Test for TB >= 2 weeks before"], "Humira", "abc-123")
    assert "Boxed warning: Serious infections" in box and "≥" in box and "&gt;=" not in box
    assert "dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=abc-123" in box
    assert "no boxed warning" in ui.boxed_warning(None, [], "Dupixent")


def test_factor_list_and_evidence_table(bundle, preds, modeling):
    from biovigil.app.triage_report import factor_rows

    rec = VIGNETTES_BY_KEY["rtx_vasculitis"].record()
    exp = explain_patient(rec, bundle)
    factors = factor_rows(exp)
    assert all(f["short"] and len(f["short"]) <= len(f["phrase"]) for f in factors)
    out = ui.factor_list(factors)
    assert out.count("<li>") == len(factors) and "raises" in out and "×" in out
    ctx = _ctx(preds, modeling, exp["probability_calibrated"], exp["risk_tier"])
    table = ui.evidence_table(ctx, "RITUXIMAB")
    assert table.count("<tr>") == 5  # header + four reference groups
    assert "All Rituximab reports" in table and f"{ctx.severe_similar:,} of {ctx.n_similar:,}" in table
    assert "1,849 of 5,813" in table  # the 2025 test sample itself


def test_one_icon_set_everywhere():
    from biovigil.app import icons
    from biovigil.app.theme import KEY_ICONS, STYLESHEET

    assert set(KEY_ICONS.values()) <= set(icons.PATHS)
    for name in icons.PATHS:
        mark = icons.svg(name)
        assert 'fill="none"' in mark and 'stroke="currentColor"' in mark and f'stroke-width="{icons.STROKE}"' in mark
        assert icons.mask(name).startswith('url("data:image/svg+xml,')
    assert STYLESHEET.startswith("<style>") and STYLESHEET.rstrip().endswith("</style>")
    assert "__" not in STYLESHEET.replace("__proto__", "")  # no unresolved template placeholders


def test_no_middle_dot_meta_strings_in_display_helpers():
    from biovigil.app.presets import biologic_display

    assert biologic_display("RITUXIMAB") == "Rituximab (Rituxan), anti-CD20"
    assert all("·" not in v.short and "·" not in v.title for v in VIGNETTES)


# ---------------------------------------------------------------------------
# presets
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("vignette", VIGNETTES, ids=[v.key for v in VIGNETTES])
def test_vignette_runs_through_explain_patient(vignette, bundle):
    exp = explain_patient(vignette.record(), bundle)
    assert 0.0 < exp["probability_calibrated"] < 1.0
    assert exp["risk_tier"] == vignette.expected_tier
    assert exp["all_contributions"]


def test_vignette_risk_ordering(bundle):
    p = {k: explain_patient(v.record(), bundle)["probability_calibrated"] for k, v in VIGNETTES_BY_KEY.items()}
    assert p["dupi_ad"] < p["ifx_crohns"] < p["rtx_vasculitis"]
    assert p["dupi_ad"] < bundle["tiers"].low_moderate <= p["rtx_vasculitis"]


def test_boxed_warning_extraction(labels):
    assert boxed_warning_headline(labels["ADALIMUMAB"]["boxed_warning"]) == "Serious infections and malignancy"
    assert "hepatitis B" in boxed_warning_headline(labels["RITUXIMAB"]["boxed_warning"])
    assert boxed_warning_headline(labels["DUPILUMAB"].get("boxed_warning")) is None
    pts = boxed_warning_points(labels["INFLIXIMAB"]["boxed_warning"])
    assert pts and any("TB" in p for p in pts)


def test_checklists_are_tailored(labels):
    def texts(key, **over):
        rec = {**VIGNETTES_BY_KEY[key].record(), **over}
        return " ".join(i.text for i in build_checklist(rec, labels[rec["target_biologic"]]))

    rtx = texts("rtx_vasculitis")
    assert "HBV" in rtx and "PML" in rtx and "Boxed Warning" in rtx and "taper" in rtx
    dup = texts("dupi_ad")
    assert "Ocular" in dup and "Boxed Warning" not in dup
    ifx = texts("ifx_crohns")
    assert "Latent TB" in ifx and "Infusion-reaction" in ifx and "HSTCL" in ifx
    tcz = texts("tcz_ra_poly", cm_nsaid=1)
    assert "GI bleed" in tcz and "Polypharmacy" in tcz and "perforation" in tcz
    sec = texts("dupi_ad", target_biologic="SECUKINUMAB")
    assert "IBD" in sec


def test_checklist_priority_order(labels):
    items = build_checklist(VIGNETTES[0].record(), labels["RITUXIMAB"])
    order = ["critical", "important", "routine"]
    ranks = [order.index(i.priority) for i in items]
    assert ranks == sorted(ranks)


# ---------------------------------------------------------------------------
# Headless app smoke test
# ---------------------------------------------------------------------------


def _app():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    at.run()
    assert not at.exception
    return at


def _shown(at, needle: str) -> bool:
    return any(needle in str(m.value) for m in at.markdown)


def _tag(at) -> str:
    """The report's case tag: a popover button for teaching cases (it opens the case narrative)."""
    found: list[str] = []

    def walk(node) -> None:
        for child in (getattr(node, "children", None) or {}).values():
            proto = getattr(child, "proto", None)
            if proto is not None and getattr(child, "type", "") == "popover" and proto.popover.label.endswith("ynthetic case"):
                found.append(proto.popover.label)
            walk(child)

    walk(at._tree)
    return found[0] if found else ""


def _estimate(at) -> str:
    import re

    m = next(m for m in at.markdown if 'class="bv-est"' in str(m.value))
    return re.search(r'class="bv-est">([0-9.]+)%<', str(m.value)).group(1)


def test_app_boots_on_a_worked_case():
    at = _app()
    # the triage report is the landing view: a scored synthetic case, its factors and its checklist
    assert _shown(at, 'class="bv-result High"') and _shown(at, "bv-factors") and _tag(at) == "Synthetic case"
    assert len(at.tabs) == 3 and [t.label for t in at.tabs] == ["Checklist", "Why this score", "2025 evidence"]
    assert len([c for c in at.checkbox if c.key and c.key.startswith("chk_")]) >= 8
    assert _shown(at, 'class="bv-steps"') and _shown(at, "Checklist <b>0/")


def test_cases_score_live_and_edits_are_labelled():
    at = _app()
    at.button(key="vig_dupi_ad").click().run()
    assert not at.exception and _shown(at, 'class="bv-result Low"')
    at.button(key="vig_tcz_ra_poly").click().run()
    assert not at.exception and _shown(at, 'class="bv-result High"')

    # the report follows the form: an edit rescores at once and the case is labelled as edited
    before = _estimate(at)
    at.number_input(key="in_nconc").set_value(1).run()
    assert not at.exception
    assert _tag(at) == "Edited synthetic case" and _estimate(at) != before
    # fewer drugs than ticked classes is possible in the source data (one product, several classes): a note, no block
    assert _shown(at, 'class="bv-hint warn"') and _shown(at, 'class="bv-result ')


def test_new_report_waits_for_the_required_facts_and_can_be_undone():
    at = _app()
    at.number_input(key="in_age").set_value(50).run()  # work worth keeping
    at.button(key="new_report").click().run()
    assert not at.exception
    assert _shown(at, 'class="bv-empty"') and not _shown(at, 'class="bv-result ')
    assert _shown(at, "<li>Biologic</li>") and _shown(at, "<li>Concomitant drugs</li>")
    assert len(at.get("download_button")) == 0  # nothing to export until the report is scored
    # the notice carries a full and a short wording for the top bar; the sidebar copy is the narrow-bar fallback
    assert _shown(at, '<span class="l">Your edited report was replaced.</span><span class="s">Report replaced.</span>')
    assert at.button(key="undo_side") is not None

    at.button(key="undo").click().run()
    assert not at.exception and _shown(at, 'class="bv-result ') and at.number_input(key="in_age").value == 50
    assert len(at.get("download_button")) == 2  # Markdown and printable HTML

    at.button(key="new_report").click().run()
    at.selectbox(key="in_biologic").set_value("INFLIXIMAB").run()
    at.selectbox(key="in_indication").set_value(at.selectbox(key="in_indication").options[2]).run()
    at.segmented_control(key="in_role").set_value("suspect").run()
    assert not at.exception and not _shown(at, 'class="bv-result ') and _shown(at, "<li>Concomitant drugs</li>")
    at.number_input(key="in_nconc").set_value(0).run()
    assert not at.exception
    # age, sex and weight stay empty: the model was trained on reports where they are missing
    assert _shown(at, 'class="bv-result ') and _shown(at, "New report")


def test_contradicting_drug_counts_block_the_result_with_a_reason():
    at = _app()
    # ticked classes with a count of zero
    at.number_input(key="in_nconc").set_value(0).run()
    assert not at.exception
    assert _shown(at, 'class="bv-hint bad"') and _shown(at, "bv-empty blocked") and not _shown(at, 'class="bv-result ')
    at.number_input(key="in_nconc").set_value(6).run()
    assert _shown(at, 'class="bv-result ') and not _shown(at, 'class="bv-hint bad"')

    # a second cohort biologic counts as a concomitant drug, and is flagged as an other biologic
    at.button(key="vig_dupi_ad").click().run()
    at.number_input(key="in_ntb").set_value(2).run()
    assert not at.exception
    assert _shown(at, 'class="bv-hint bad"') and _shown(at, "count as concomitant drugs")
    at.number_input(key="in_nconc").set_value(1).run()
    assert not at.exception and _shown(at, 'class="bv-result ')
    assert at.checkbox(key="other_bio_derived_view").value is True


def test_sidebar_case_opens_the_triage_report_from_any_page():
    at = _app()
    at.switch_page("views/model.py").run()
    assert not at.exception and not _shown(at, 'class="bv-result ')
    at.button(key="vig_ifx_crohns").click().run()
    assert not at.exception
    assert _shown(at, 'class="bv-result Moderate"') and at.selectbox(key="in_biologic").value == "INFLIXIMAB"


def test_checklist_ticks_survive_reference_pages():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    at.run()
    chk = [c for c in at.checkbox if c.key and c.key.startswith("chk_")][0]
    key = chk.key
    chk.check().run()
    at.switch_page("views/model.py").run()
    at.switch_page("views/triage.py").run()
    assert not at.exception
    assert at.checkbox(key=key).value is True


def test_reference_chapters_render():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    at.run()
    at.switch_page("views/signals.py").run()
    assert not at.exception
    at.selectbox(key="sig_drug").set_value("RITUXIMAB").run()
    at.segmented_control(key="sig_cohort").set_value("autoimmune_only").run()
    at.text_input(key="sig_query").set_value("zz-no-such-pt").run()
    assert not at.exception

    at.switch_page("views/model.py").run()
    assert not at.exception
    assert len(at.get("plotly_chart")) >= 4
    at.selectbox(key="sub_dim").set_value("sensitivity").run()
    assert not at.exception

    at.switch_page("views/methods.py").run()
    assert not at.exception


def test_score_context_and_report_export(bundle, preds, modeling, labels):
    from biovigil.app.presets import CONCOMITANT_LABELS
    from biovigil.app.triage_report import factor_rows, report_html, report_markdown, score_context

    rec = VIGNETTES_BY_KEY["rtx_vasculitis"].record()
    exp = explain_patient(rec, bundle)
    ctx = score_context(exp["probability_calibrated"], exp["risk_tier"], rec["target_biologic"], preds,
                        modeling["risk_tiers"]["test"]["tiers"])
    assert ctx.n_similar >= 300 and 0 <= ctx.observed_ci[0] <= ctx.observed_similar <= ctx.observed_ci[1] <= 1
    # calibrated: the reports that scored like this one were severe at about the predicted rate
    assert abs(ctx.observed_similar - ctx.probability) < 0.1
    assert 0 < ctx.percentile < 1 and ctx.drug_n > 0
    factors = factor_rows(exp)
    assert factors and all(f["odds"] > 0 for f in factors)
    assert not any("= 0" in f["phrase"] for f in factors)
    md = report_markdown(patient=rec, ctx=ctx, factors=factors, checklist=build_checklist(rec, labels["RITUXIMAB"]),
                         boxed_headline="Fatal infusion-related reactions", case_label="Synthetic case",
                         concomitant_labels=CONCOMITANT_LABELS, model_line="LightGBM", snapshot="2026-10-28")
    assert "Model estimate of a severe outcome" in md and "95% CI" in md and "- [ ]" in md
    assert "<h1>" in report_html(md, "t")


def test_oncology_context_follows_the_form():
    """Ticking then unticking an antineoplastic must return the score to where it was (no sticky context)."""
    at = _app()
    before = _estimate(at)
    at.checkbox(key="in_cm_antineoplastic").check().run()
    assert not at.exception
    raised = _estimate(at)
    assert at.toggle(key="onc_derived_view").value is True  # derived from the form, as in the training data
    at.checkbox(key="in_cm_antineoplastic").uncheck().run()
    assert not at.exception
    assert _estimate(at) == before
    assert raised != before


def test_form_state_helpers():
    """The pipeline's rules, mirrored by the form (no Streamlit runtime needed beyond session state)."""
    import streamlit as st

    from biovigil.app import intake

    st.session_state.clear()
    intake.ensure_started()
    assert intake.missing_fields() == [] and intake.count_problem() is None
    rec = intake.current_patient()
    assert rec["target_biologic"] == VIGNETTES[0].record()["target_biologic"] and rec["weight_kg"] is None

    intake.new_report()
    assert intake.missing_fields() == list(intake.REQUIRED.values())
    assert intake.current_patient()["sex"] is None and "_undo" not in st.session_state  # nothing was worth keeping

    intake.apply_record(VIGNETTES_BY_KEY["dupi_ad"].record(), "dupi_ad")
    st.session_state["in_ntb"] = 3
    assert intake.other_biologic_derived() and intake.current_patient()["cm_other_biologic_targeted"] == 1
    short, full = intake.count_problem()
    assert "at least 2" in short and "3 cohort biologics" in full
    st.session_state["in_nconc"] = 2
    assert intake.count_problem() is None
    st.session_state["in_cm_antineoplastic"] = True
    assert intake.oncology_derived() and intake.current_patient()["oncology_context"] == 1
    st.session_state.clear()


def test_marker_replays_on_every_edit(preds, modeling):
    """The animation name alternates with the edit count, which is what makes the browser replay it."""
    ctx = _ctx(preds, modeling, 0.30, "Moderate")
    a = ui.result_panel(ctx, 0.224932, 0.362319, previous=0.10, phase=1)
    b = ui.result_panel(ctx, 0.224932, 0.362319, previous=0.20, phase=2)
    assert "bv-mv moved m1" in a and "bv-mv moved m0" in b


def test_stable_text_reserves_the_longest_variant_out_of_the_accessibility_tree():
    out = ui.stable("short", "a much longer variant")
    assert out.count("short") == 1 and 'class="bv-ghost" aria-hidden="true">a much longer variant' in out


def test_subgroup_chart_keeps_one_height_for_every_breakdown(modeling):
    dims = ["target_biologic", "sex", "age_group", "reporter_qualification", "sensitivity"]
    heights = {charts.subgroup_chart(modeling, d).layout.height for d in dims if d == "sensitivity" or d in modeling["subgroups"]}
    assert len(heights) == 1
    assert max(len(charts.subgroup_table(modeling, d)) for d in dims
               if d == "sensitivity" or d in modeling["subgroups"]) <= charts.SUBGROUP_ROWS


def test_data_tables_escape_cells_and_align_numbers():
    out = ui.data_table(["Name", "n"], [("<b>x</b>", "1,234")], caption="c")
    assert "&lt;b&gt;x&lt;/b&gt;" in out and '<td class="num">1,234</td>' in out and '<th scope="row" class="txt">' in out
    fig = ui.figure_table([("AUROC", "0.787", "against <i>0.637</i>")])
    assert "<td>0.787</td>" in fig and "<small>against <i>0.637</i></small>" in fig


def test_checklist_items_with_live_values_keep_their_identity():
    """A tick is keyed to the rule, so changing a count in the wording never drops it."""
    from biovigil.app.presets import build_checklist

    base = {"target_biologic": "RITUXIMAB", "n_concomitant_drugs": 8, "age_years": 70.0, "weight_kg": 70.0}
    a = {it.ident for it in build_checklist({**base}, {}) if "Polypharmacy" in it.text}
    b = {it.ident for it in build_checklist({**base, "n_concomitant_drugs": 9}, {}) if "Polypharmacy" in it.text}
    assert a == b == {"polypharmacy"}
