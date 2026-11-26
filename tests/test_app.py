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


@pytest.mark.parametrize("p,tier", [(0.04, "Low"), (0.30, "Moderate"), (0.97, "High")])
def test_risk_ruler_places_marker_and_highlights_tier(p, tier, modeling):
    tiers = modeling["risk_tiers"]["test"]["tiers"]
    out = ui.risk_ruler(p, 0.224932, 0.362319, tier, tiers)
    assert f'class="bv-risk {tier}"' in out
    assert f"left:{p * 100:.2f}%" in out
    assert f'<tr class="{tier} on">' in out and out.count(" on\"") == 1
    assert f"{p * 100:.1f}<span>%</span>" in out
    assert "bv-marker start" in out if p < 0.12 else "bv-marker end" in out if p > 0.88 else "bv-marker mid" in out


def test_boxed_warning_and_checklist_html(labels):
    box = ui.boxed_warning("Serious infections", ["Test for TB >= 2 weeks before"], "Humira")
    assert "Boxed warning: Serious infections" in box and "≥" in box and "&gt;=" not in box
    assert "no boxed warning" in ui.boxed_warning(None, [], "Dupixent")
    items = build_checklist(VIGNETTES[0].record(), labels["RITUXIMAB"])
    html = ui.checklist(items)
    assert ui.PRIORITY_HEADINGS["critical"] in html and ui.PRIORITY_HEADINGS["routine"] not in html
    assert html.index("bv-check critical") < html.index("bv-check important")
    assert ui.PRIORITY_HEADINGS["routine"] in ui.checklist(items, ("routine",))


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


def test_app_boots_without_exceptions():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    at.run()
    assert not at.exception
    assert len(at.tabs) == 4
    assert len(at.get("plotly_chart")) >= 12

    at.button(key="vig_dupi_ad").click().run()
    assert not at.exception
    assert any('bv-risk Low"' in m.value for m in at.markdown)

    at.button(key="vig_tcz_ra_poly").click().run()
    assert not at.exception
    assert any('bv-risk High"' in m.value for m in at.markdown)

    at.checkbox(key="in_age_nr").check().run()
    assert not at.exception

    at.selectbox(key="sig_drug").set_value("RITUXIMAB").run()
    at.segmented_control(key="sig_cohort").set_value("autoimmune_only").run()
    at.text_input(key="sig_query").set_value("zz-no-such-pt").run()
    assert not at.exception

    at.segmented_control(key="sub_dim").set_value("sensitivity").run()
    assert not at.exception
