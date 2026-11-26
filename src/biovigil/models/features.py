"""Leak-free feature sets and the train-only tabular preprocessor.

Feature sets
------------
``clinical_core`` is the PRIMARY triage feature set: only patient and regimen
facts a clinical pharmacist can know at intake, before the outcome is known.
It deliberately excludes:

* ``cm_anti_infective`` - anti-infectives are frequently given *to treat* the
  reported infection (protopathic bias / reverse causality, EDA obs. 6);
* ``reporter_qualification`` / ``reporter_country`` - reporting-process
  shortcuts, not patient risk factors (EDA obs. 4 and the CA long-history
  cluster, obs. 10);
* ``receive_year`` / ``receive_quarter`` - calendar time would only encode
  temporal drift and cannot extrapolate to future years;
* every column in :data:`~biovigil.config.LEAKY_FIELDS` and
  :data:`~biovigil.config.OUTCOME_COLUMNS`.

The ablation sets (``clinical_plus_anti_infective``,
``clinical_plus_reporter_geo``) exist only to *quantify* how much those
excluded shortcuts would inflate apparent performance.

Preprocessor
------------
:class:`TriagePreprocessor` is a scikit-learn compatible transformer. All its
state (category vocabularies, imputation medians) is learned from the
``train`` split only; :meth:`TriagePreprocessor.fit` refuses any other split.
It produces a dense float DataFrame with sanitized column names (LightGBM
rejects JSON special characters) and keeps a mapping back to the source
feature so SHAP contributions can be regrouped per clinical feature.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

from biovigil.config import (
    DRUG_CLASSES,
    ID_COLUMNS,
    LEAKY_FIELDS,
    OUTCOME_COLUMNS,
)

TARGET = "severe_outcome"
MISSING = "Missing"
OTHER = "Other"
#: Long-history cluster definition (EDA obs. 10): >= 4 cohort biologics listed.
LONG_HISTORY_MIN_BIOLOGICS = 4

#: Columns that can never be model inputs, for any feature set.
FORBIDDEN_FEATURES: frozenset[str] = frozenset(
    {
        *LEAKY_FIELDS,
        *OUTCOME_COLUMNS,
        *ID_COLUMNS,
        "receive_year",
        "receive_quarter",
        "receivedate",
        "temporal_split",
        # free-text / list columns: high-cardinality identifiers of the report
        "indication_raw",
        "concomitant_drugs_list",
        "target_biologics_all",
    }
)
#: Additional columns that are forbidden in the PRIMARY clinical_core set.
CLINICAL_CORE_EXCLUDED: frozenset[str] = frozenset(
    {"cm_anti_infective", "reporter_qualification", "reporter_country"}
)

CONCOMITANT_FLAGS: tuple[str, ...] = tuple(
    f"cm_{c}" for c in DRUG_CLASSES if c != "anti_infective"
)


@dataclass(frozen=True)
class FeatureSet:
    """Declarative description of one model input set."""

    name: str
    categorical: tuple[str, ...]
    numeric: tuple[str, ...]
    binary: tuple[str, ...]
    description: str = ""

    @property
    def columns(self) -> tuple[str, ...]:
        return (*self.categorical, *self.numeric, *self.binary)


_CORE_CATEGORICAL = (
    "target_biologic", "biologic_class", "target_route", "target_drug_role",
    "indication_group", "sex",
)
_CORE_NUMERIC = (
    "age_years", "weight_kg", "n_concomitant_drugs", "n_target_biologics",
    "immunosuppression_burden",
)
_CORE_BINARY = (
    "age_missing", "weight_missing", "oncology_context", "is_long_history_cluster",
    *CONCOMITANT_FLAGS,
)

FEATURE_SETS: dict[str, FeatureSet] = {
    fs.name: fs
    for fs in (
        FeatureSet(
            "drug_only", ("target_biologic",), (), (),
            "Target biologic only (drug-identity baseline).",
        ),
        FeatureSet(
            "clinical_core", _CORE_CATEGORICAL, _CORE_NUMERIC, _CORE_BINARY,
            "PRIMARY: patient/regimen features known at pharmacist intake.",
        ),
        FeatureSet(
            "clinical_plus_anti_infective", _CORE_CATEGORICAL, _CORE_NUMERIC,
            (*_CORE_BINARY, "cm_anti_infective"),
            "Ablation: clinical_core + concomitant anti-infective (protopathic bias).",
        ),
        FeatureSet(
            "clinical_plus_reporter_geo",
            (*_CORE_CATEGORICAL, "reporter_qualification", "reporter_country"),
            _CORE_NUMERIC, _CORE_BINARY,
            "Ablation: clinical_core + reporter qualification/country (reporting shortcut).",
        ),
    )
}
PRIMARY_FEATURE_SET = "clinical_core"


class LeakageError(AssertionError):
    """Raised when a feature set or fit call would leak outcome / future data."""


def assert_no_leakage(feature_set: FeatureSet) -> None:
    """Hard guard: forbidden columns can never be features."""
    bad = set(feature_set.columns) & FORBIDDEN_FEATURES
    if bad:
        raise LeakageError(f"feature set {feature_set.name!r} uses forbidden columns: {sorted(bad)}")
    if feature_set.name == PRIMARY_FEATURE_SET:
        bad = set(feature_set.columns) & CLINICAL_CORE_EXCLUDED
        if bad:
            raise LeakageError(f"clinical_core must not use {sorted(bad)}")


for _fs in FEATURE_SETS.values():
    assert_no_leakage(_fs)


def get_feature_set(name: str | FeatureSet) -> FeatureSet:
    if isinstance(name, FeatureSet):
        return name
    try:
        return FEATURE_SETS[name]
    except KeyError as exc:  # pragma: no cover - defensive
        raise KeyError(f"unknown feature set {name!r}; choose from {sorted(FEATURE_SETS)}") from exc


# ---------------------------------------------------------------------------
# Derived columns
# ---------------------------------------------------------------------------


def add_derived_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add explicit missingness indicators and the long-history flag.

    Works on full report tables and on partial single-patient records: absent
    inputs are treated as missing.
    """
    out = df.copy()
    for col in ("age_years", "weight_kg"):
        if col not in out:
            out[col] = np.nan
        out[col] = pd.to_numeric(out[col], errors="coerce").astype(float)
    out["age_missing"] = out["age_years"].isna().astype(int)
    out["weight_missing"] = out["weight_kg"].isna().astype(int)
    if "n_target_biologics" not in out:
        out["n_target_biologics"] = 1
    ntb = pd.to_numeric(out["n_target_biologics"], errors="coerce").fillna(1)
    out["n_target_biologics"] = ntb
    out["is_long_history_cluster"] = (ntb >= LONG_HISTORY_MIN_BIOLOGICS).astype(int)
    return out


def age_group(age: pd.Series) -> pd.Series:
    """Clinical age bands used for subgroup reporting."""
    a = pd.to_numeric(age, errors="coerce")
    g = pd.cut(a, bins=[-np.inf, 18, 40, 65, np.inf], right=False,
               labels=["<18", "18-39", "40-64", "65+"]).astype(object)
    return g.where(a.notna(), MISSING)


def _slug(text: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(text)).strip("_").lower()
    return s or "blank"


# ---------------------------------------------------------------------------
# Preprocessor
# ---------------------------------------------------------------------------


class TriagePreprocessor(BaseEstimator, TransformerMixin):
    """Train-only fitted one-hot / imputation transformer for a feature set.

    Parameters
    ----------
    feature_set:
        Name of an entry in :data:`FEATURE_SETS`.
    min_category_count:
        Categories seen fewer times than this in ``train`` collapse into
        ``"Other"`` (e.g. rare reporter countries).
    """

    def __init__(self, feature_set: str = PRIMARY_FEATURE_SET, min_category_count: int = 30):
        self.feature_set = feature_set
        self.min_category_count = min_category_count

    # -- fitting -----------------------------------------------------------

    def fit(self, X: pd.DataFrame, y: Any = None) -> "TriagePreprocessor":
        fs = get_feature_set(self.feature_set)
        assert_no_leakage(fs)
        if "temporal_split" in X.columns:
            splits = set(X["temporal_split"].dropna().unique())
            if splits != {"train"}:
                raise LeakageError(f"preprocessor must be fit on the train split only, got {sorted(splits)}")
        else:
            raise LeakageError("fit() requires a 'temporal_split' column to prove train-only fitting")
        df = add_derived_columns(X)
        missing_cols = [c for c in fs.columns if c not in df.columns]
        if missing_cols:
            raise KeyError(f"missing feature columns: {missing_cols}")

        self.categories_: dict[str, list[str]] = {}
        for col in fs.categorical:
            vals = self._clean_cat(df[col])
            counts = vals.value_counts()
            keep = sorted(c for c, n in counts.items() if n >= self.min_category_count and c != OTHER)
            cats = [*keep]
            if MISSING not in cats:
                cats.append(MISSING)
            cats.append(OTHER)
            self.categories_[col] = cats
        self.medians_: dict[str, float] = {
            col: float(np.nanmedian(df[col].astype(float))) if df[col].notna().any() else 0.0
            for col in fs.numeric
        }
        names: list[str] = []
        sources: dict[str, tuple[str, str | None]] = {}
        for col in fs.categorical:
            for cat in self.categories_[col]:
                n = f"{col}__{_slug(cat)}"
                names.append(n)
                sources[n] = (col, cat)
        for col in (*fs.numeric, *fs.binary):
            names.append(col)
            sources[col] = (col, None)
        if len(set(names)) != len(names):  # pragma: no cover - defensive
            raise ValueError("feature name collision after sanitizing")
        self.feature_names_out_ = names
        self.feature_sources_ = sources
        self.n_train_ = int(len(df))
        return self

    @staticmethod
    def _clean_cat(s: pd.Series) -> pd.Series:
        return s.astype(object).where(s.notna(), MISSING).astype(str).replace({"": MISSING, "nan": MISSING, "None": MISSING})

    # -- transforming --------------------------------------------------------

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        fs = get_feature_set(self.feature_set)
        df = add_derived_columns(X)
        out: dict[str, np.ndarray] = {}
        n = len(df)
        for col in fs.categorical:
            cats = self.categories_[col]
            vals = self._clean_cat(df[col]) if col in df else pd.Series([MISSING] * n, index=df.index)
            vals = vals.where(vals.isin(cats), OTHER)
            for cat in cats:
                out[f"{col}__{_slug(cat)}"] = (vals == cat).to_numpy(dtype=float)
        for col in fs.numeric:
            v = pd.to_numeric(df[col], errors="coerce") if col in df else pd.Series(np.nan, index=df.index)
            out[col] = v.fillna(self.medians_[col]).to_numpy(dtype=float)
        for col in fs.binary:
            v = pd.to_numeric(df[col], errors="coerce") if col in df else pd.Series(0, index=df.index)
            out[col] = v.fillna(0).clip(0, 1).to_numpy(dtype=float)
        res = pd.DataFrame(out, index=df.index)[self.feature_names_out_]
        assert not (set(res.columns) & FORBIDDEN_FEATURES), "forbidden column in model matrix"
        return res

    def transform_records(self, records: Mapping[str, Any] | Iterable[Mapping[str, Any]]) -> pd.DataFrame:
        """Transform one patient dict (or a list of dicts) for live inference."""
        if isinstance(records, Mapping):
            records = [records]
        df = pd.DataFrame(list(records))
        leaked = set(df.columns) & (set(OUTCOME_COLUMNS) | set(LEAKY_FIELDS))
        if leaked:
            raise LeakageError(f"inference record contains outcome/leaky fields: {sorted(leaked)}")
        return self.transform(df)

    def get_feature_names_out(self, input_features: Any = None) -> np.ndarray:
        return np.asarray(self.feature_names_out_, dtype=object)


def prepare_patient_record(patient: Mapping[str, Any]) -> dict[str, Any]:
    """Fill sensible derived defaults for a partially specified intake record.

    ``biologic_class`` is derived from ``target_biologic`` when absent and
    ``immunosuppression_burden`` from the concomitant flags.
    """
    from biovigil.config import BIOLOGICS, IMMUNOSUPPRESSIVE_CLASSES

    rec = dict(patient)
    tb = rec.get("target_biologic")
    if tb and not rec.get("biologic_class") and str(tb).upper() in BIOLOGICS:
        rec["biologic_class"] = BIOLOGICS[str(tb).upper()].biologic_class
    if "immunosuppression_burden" not in rec:
        rec["immunosuppression_burden"] = int(sum(int(bool(rec.get(f"cm_{c}", 0))) for c in IMMUNOSUPPRESSIVE_CLASSES))
    return rec
