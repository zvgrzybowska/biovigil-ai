"""Cached artifact loaders for the BioVigil AI Streamlit app.

Every loader reads a file produced by the Milestone 1-2 pipeline. Heavy objects
(the trained bundle, with its lazily built TreeSHAP explainer) use
``st.cache_resource``; tables and JSON use ``st.cache_data``. The functions
also work outside a Streamlit runtime (e.g. in pytest), where Streamlit simply
falls back to an in-process cache.

:func:`filter_signals` is a pure helper used by the Signal Explorer tab.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

import joblib
import pandas as pd
import streamlit as st

from biovigil.config import (
    DRUG_LABELS_PATH,
    MANIFEST_PATH,
    PROCESSED_DIR,
    PROJECT_ROOT,
    REPORTS_DIR,
)

MODELS_DIR = PROJECT_ROOT / "models"
ASSETS_DIR = PROJECT_ROOT / "assets"

BUNDLE_PATH = MODELS_DIR / "triage_bundle.joblib"
MODEL_METADATA_PATH = MODELS_DIR / "model_metadata.json"
TEST_PREDICTIONS_PATH = MODELS_DIR / "test_predictions.parquet"
SIGNALS_PATH = PROCESSED_DIR / "pv_signals.parquet"

REPORT_FILES: dict[str, Path] = {
    "modeling": REPORTS_DIR / "modeling_metrics.json",
    "signals": REPORTS_DIR / "signals_metrics.json",
    "eda": REPORTS_DIR / "eda_metrics.json",
}

#: Signal cohorts computed by the pharmacovigilance engine.
SIGNAL_COHORTS: tuple[str, ...] = ("full", "autoimmune_only", "no_long_history")
#: Label cross-check tags a reviewer can filter on (``not_clinical`` is opt-in).
LABEL_TAGS: tuple[str, ...] = ("boxed_warning", "warnings_or_ar", "unmatched_review")


def _read_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@st.cache_resource(show_spinner="Loading triage model...")
def load_bundle() -> dict[str, Any]:
    """Trained LightGBM ``clinical_core`` bundle (preprocessor, model, calibrator, tiers)."""
    return joblib.load(BUNDLE_PATH)


@st.cache_data(show_spinner=False)
def load_model_metadata() -> dict[str, Any]:
    return _read_json(MODEL_METADATA_PATH)


@st.cache_data(show_spinner="Loading disproportionality signals...")
def load_signals() -> pd.DataFrame:
    """All ``(cohort, biologic, PT)`` disproportionality rows."""
    return pd.read_parquet(SIGNALS_PATH)


@st.cache_data(show_spinner=False)
def load_drug_labels() -> dict[str, dict[str, Any]]:
    """openFDA SPL label sections keyed by generic biologic name."""
    return _read_json(DRUG_LABELS_PATH)


@st.cache_data(show_spinner=False)
def load_test_predictions() -> pd.DataFrame:
    """Held-out 2025 test-set predictions for every comparison model."""
    return pd.read_parquet(TEST_PREDICTIONS_PATH)


@st.cache_data(show_spinner=False)
def load_metrics(name: str) -> dict[str, Any]:
    """One of the report metric JSONs: ``modeling``, ``signals`` or ``eda``."""
    try:
        path = REPORT_FILES[name]
    except KeyError as exc:
        raise KeyError(f"unknown metrics report {name!r}; choose from {sorted(REPORT_FILES)}") from exc
    return _read_json(path)


@st.cache_data(show_spinner=False)
def load_manifest() -> dict[str, Any]:
    """Dataset manifest without the bulky per-slice list."""
    m = _read_json(MANIFEST_PATH)
    return {k: v for k, v in m.items() if k != "slices"} | {"n_slices": len(m.get("slices", []))}


def find_brand_image(kind: str = "icon") -> Path | None:
    """Return ``assets/biovigil_icon.png`` / ``biovigil_logo.png`` if present.

    ``kind="icon"`` prefers the square icon and falls back to the logo;
    ``kind="logo"`` does the reverse.
    """
    order = ("biovigil_icon.png", "biovigil_logo.png")
    if kind == "logo":
        order = order[::-1]
    for name in order:
        p = ASSETS_DIR / name
        if p.is_file() and p.stat().st_size > 0:
            return p
    return None


def filter_signals(
    df: pd.DataFrame,
    biologic: str,
    cohort: str = "full",
    label_tags: Iterable[str] | None = LABEL_TAGS,
    strong_only: bool = False,
    query: str = "",
    reportable_only: bool = True,
    min_reports: int = 1,
) -> pd.DataFrame:
    """Filter the signal table for one biologic / cohort view.

    ``reportable_only`` keeps clinical PTs that are not the drug's own
    dominant indication (confounding-by-indication guard).
    """
    out = df[(df["target_biologic"] == biologic) & (df["cohort"] == cohort)]
    if reportable_only:
        out = out[out["is_reportable_clinical"]]
    if label_tags is not None:
        out = out[out["label_tag"].isin(list(label_tags))]
    if strong_only:
        out = out[out["signal_strong"]]
    if min_reports > 1:
        out = out[out["a"] >= min_reports]
    q = (query or "").strip()
    if q:
        out = out[out["reaction_pt"].str.contains(q, case=False, regex=False, na=False)]
    return out.sort_values(["signal_strong", "ic025"], ascending=[False, False]).reset_index(drop=True)
