"""Temporal train/val/test modelling for severe-outcome triage.

Protocol (no random splitting anywhere):

* ``train`` (2021-2023): fit preprocessors and model weights.
* ``val`` (2024): early stopping, the LR penalty, probability calibration and
  risk-tier thresholds. Calibration method is *chosen* by 5-fold
  cross-validation inside ``val`` (an isotonic map always wins in-sample), then
  refit on all of ``val``.
* ``test`` (2025): touched once, for final reporting only.

The calibration step matters: the severe-outcome prevalence drifts from 24.1%
(train) to 29.9% (val) and 31.8% (test), so uncalibrated train-fitted
probabilities are systematically too low on recent data.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any, Callable

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    log_loss,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from biovigil.models.features import (
    FEATURE_SETS,
    PRIMARY_FEATURE_SET,
    TARGET,
    LeakageError,
    TriagePreprocessor,
    age_group,
    get_feature_set,
)

RANDOM_STATE = 42
SPLITS = ("train", "val", "test")

#: Primary LightGBM hyper-parameters: shallow trees, strong leaf-size and L2
#: regularization, row/feature subsampling - chosen to generalize across
#: temporal drift rather than to squeeze in-period AUROC.
LGBM_PARAMS: dict[str, Any] = dict(
    objective="binary",
    n_estimators=3000,
    learning_rate=0.02,
    num_leaves=15,
    max_depth=5,
    min_child_samples=60,
    subsample=0.8,
    subsample_freq=1,
    colsample_bytree=0.8,
    reg_lambda=5.0,
    reg_alpha=0.5,
    random_state=RANDOM_STATE,
    n_jobs=-1,
    verbose=-1,
)
EARLY_STOPPING_ROUNDS = 150
LR_C_GRID = (0.01, 0.03, 0.1, 0.3, 1.0)

#: Risk-tier operating targets (chosen on val 2024).
TIER_SENSITIVITY_TARGET = 0.80  # Low -> Moderate: catch >= 80% of severe cases
TIER_PRECISION_TARGET = 0.60  # Moderate -> High: >= 60% of escalations are severe
TIER_LABELS = ("Low", "Moderate", "High")


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


def split_frames(reports: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Return {split: frame} and assert temporal integrity."""
    if "temporal_split" not in reports:
        raise KeyError("reports must carry temporal_split")
    out = {s: reports[reports["temporal_split"] == s].copy() for s in SPLITS}
    ids = [set(out[s]["safetyreportid"]) for s in SPLITS]
    if (ids[0] & ids[1]) or (ids[0] & ids[2]) or (ids[1] & ids[2]):
        raise LeakageError("safetyreportid present in more than one split")
    years = {s: set(out[s]["receive_year"].dropna().astype(int)) for s in SPLITS}
    if years["train"] and years["val"] and max(years["train"]) >= min(years["val"]):
        raise LeakageError("train years overlap or follow val years")
    if years["val"] and years["test"] and max(years["val"]) >= min(years["test"]):
        raise LeakageError("val years overlap or follow test years")
    return out


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def expected_calibration_error(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> float:
    """ECE with equal-width probability bins (weighted |observed - predicted|)."""
    y = np.asarray(y, dtype=float)
    p = np.clip(np.asarray(p, dtype=float), 0, 1)
    bins = np.minimum((p * n_bins).astype(int), n_bins - 1)
    ece = 0.0
    for b in range(n_bins):
        m = bins == b
        if m.any():
            ece += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(ece)


def binary_metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float | int | None]:
    y = np.asarray(y, dtype=int)
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    both = len(np.unique(y)) == 2
    return {
        "n": int(len(y)),
        "prevalence": float(y.mean()) if len(y) else None,
        "mean_predicted": float(p.mean()) if len(y) else None,
        "auroc": float(roc_auc_score(y, p)) if both else None,
        "auprc": float(average_precision_score(y, p)) if both else None,
        "brier": float(brier_score_loss(y, p)) if len(y) else None,
        "log_loss": float(log_loss(y, p, labels=[0, 1])) if len(y) else None,
        "ece": expected_calibration_error(y, p) if len(y) else None,
    }


def bootstrap_auroc(y: np.ndarray, p: np.ndarray, p_ref: np.ndarray | None = None,
                    n_boot: int = 1000, seed: int = RANDOM_STATE) -> dict[str, float]:
    """Percentile bootstrap CI for AUROC, or for the paired delta AUROC(p) - AUROC(p_ref)."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    n = len(y)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        yb = y[idx]
        if yb.min() == yb.max():
            continue
        a = roc_auc_score(yb, p[idx])
        vals.append(a - roc_auc_score(yb, p_ref[idx]) if p_ref is not None else a)
    v = np.asarray(vals)
    point = roc_auc_score(y, p) - (roc_auc_score(y, p_ref) if p_ref is not None else 0.0)
    return {"estimate": float(point), "ci_low": float(np.percentile(v, 2.5)),
            "ci_high": float(np.percentile(v, 97.5)), "n_boot": int(len(v))}


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class ProbabilityCalibrator:
    """Post-hoc map from raw model probability to calibrated probability.

    ``method`` is ``"none"``, ``"sigmoid"`` (Platt scaling on the logit) or
    ``"isotonic"``. Fit it on the validation split only.
    """

    METHODS = ("none", "sigmoid", "isotonic")

    def __init__(self, method: str = "sigmoid"):
        if method not in self.METHODS:
            raise ValueError(f"method must be one of {self.METHODS}")
        self.method = method
        self._model: Any = None

    def fit(self, p_raw: np.ndarray, y: np.ndarray) -> "ProbabilityCalibrator":
        y = np.asarray(y, dtype=int)
        if self.method == "sigmoid":
            self._model = LogisticRegression(C=1e6, max_iter=1000).fit(_logit(p_raw).reshape(-1, 1), y)
        elif self.method == "isotonic":
            self._model = IsotonicRegression(y_min=1e-4, y_max=1 - 1e-4, out_of_bounds="clip").fit(
                np.asarray(p_raw, dtype=float), y)
        return self

    def transform(self, p_raw: np.ndarray) -> np.ndarray:
        p_raw = np.asarray(p_raw, dtype=float)
        if self.method == "none":
            out = p_raw
        elif self.method == "sigmoid":
            out = self._model.predict_proba(_logit(p_raw).reshape(-1, 1))[:, 1]
        else:
            out = self._model.predict(p_raw)
        return np.clip(out, 0.0, 1.0)

    def params(self) -> dict[str, Any]:
        if self.method == "sigmoid" and self._model is not None:
            return {"slope": float(self._model.coef_[0][0]), "intercept": float(self._model.intercept_[0])}
        if self.method == "isotonic" and self._model is not None:
            return {"n_thresholds": int(len(self._model.X_thresholds_))}
        return {}


def select_calibrator(p_val: np.ndarray, y_val: np.ndarray, n_splits: int = 5,
                      seed: int = RANDOM_STATE) -> tuple[ProbabilityCalibrator, dict[str, Any]]:
    """Compare calibration methods by K-fold CV *within* val; refit the best on all of val."""
    y_val = np.asarray(y_val, dtype=int)
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    cv: dict[str, dict[str, float]] = {}
    for m in ProbabilityCalibrator.METHODS:
        oof = np.zeros_like(p_val, dtype=float)
        for tr, te in skf.split(p_val.reshape(-1, 1), y_val):
            oof[te] = ProbabilityCalibrator(m).fit(p_val[tr], y_val[tr]).transform(p_val[te])
        cv[m] = {"brier": float(brier_score_loss(y_val, oof)),
                 "ece": expected_calibration_error(y_val, oof),
                 "log_loss": float(log_loss(y_val, np.clip(oof, 1e-6, 1 - 1e-6)))}
    best = min(cv, key=lambda k: (round(cv[k]["brier"], 5), cv[k]["ece"]))
    cal = ProbabilityCalibrator(best).fit(p_val, y_val)
    return cal, {"val_cv": cv, "selected": best, "selection_rule": "lowest 5-fold CV Brier within val (ties -> ECE)",
                 "params": cal.params()}


# ---------------------------------------------------------------------------
# Risk tiers
# ---------------------------------------------------------------------------


@dataclass
class RiskTiers:
    low_moderate: float
    moderate_high: float
    sensitivity_target: float = TIER_SENSITIVITY_TARGET
    precision_target: float = TIER_PRECISION_TARGET
    notes: list[str] = field(default_factory=list)

    def assign(self, p: np.ndarray | float) -> np.ndarray:
        p = np.atleast_1d(np.asarray(p, dtype=float))
        return np.where(p >= self.moderate_high, "High", np.where(p >= self.low_moderate, "Moderate", "Low"))

    def to_dict(self) -> dict[str, Any]:
        return {"low_moderate": self.low_moderate, "moderate_high": self.moderate_high,
                "sensitivity_target": self.sensitivity_target, "precision_target": self.precision_target,
                "notes": self.notes}


def choose_tier_thresholds(y: np.ndarray, p: np.ndarray, sens_target: float = TIER_SENSITIVITY_TARGET,
                           prec_target: float = TIER_PRECISION_TARGET, min_high: int = 30) -> RiskTiers:
    """Pick Low/Moderate (sensitivity) and Moderate/High (precision) cut-offs on val."""
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    cand = np.unique(np.round(p, 6))
    notes: list[str] = []
    pos = y.sum()
    # largest threshold that still flags >= sens_target of positives
    sens = np.array([(y[p >= t].sum() / pos) for t in cand])
    ok = cand[sens >= sens_target]
    t_low = float(ok.max()) if len(ok) else float(cand.min())
    # smallest threshold above t_low whose PPV >= prec_target with enough cases
    t_high = None
    for t in cand[cand > t_low]:
        m = p >= t
        if m.sum() < min_high:
            break
        if y[m].mean() >= prec_target:
            t_high = float(t)
            break
    if t_high is None:
        t_high = float(np.quantile(p, 0.9))
        notes.append(f"precision target {prec_target} not reachable on val; High = top 10% risk")
    return RiskTiers(t_low, max(t_high, t_low), sens_target, prec_target, notes)


def _threshold_metrics(y: np.ndarray, flag: np.ndarray, threshold: float) -> dict[str, Any]:
    y = np.asarray(y, dtype=int)
    flag = np.asarray(flag, dtype=bool)
    tp = int((flag & (y == 1)).sum()); fp = int((flag & (y == 0)).sum())
    fn = int((~flag & (y == 1)).sum()); tn = int((~flag & (y == 0)).sum())
    n = len(y)
    div = lambda a, b: float(a / b) if b else None  # noqa: E731
    w = threshold / (1 - threshold) if threshold < 1 else np.inf
    return {
        "threshold": float(threshold), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "sensitivity": div(tp, tp + fn), "specificity": div(tn, tn + fp),
        "ppv": div(tp, tp + fp), "npv": div(tn, tn + fn), "flag_rate": div(tp + fp, n),
        # decision-curve net benefit vs treat-none at this threshold probability
        "net_benefit": float(tp / n - fp / n * w) if n else None,
        "net_benefit_treat_all": float(y.mean() - (1 - y.mean()) * w) if n else None,
    }


def tier_report(y: np.ndarray, p: np.ndarray, tiers: RiskTiers) -> dict[str, Any]:
    y = np.asarray(y, dtype=int)
    t = tiers.assign(p)
    per_tier = {}
    for lab in TIER_LABELS:
        m = t == lab
        per_tier[lab] = {"n": int(m.sum()), "share": float(m.mean()),
                         "n_severe": int(y[m].sum()), "observed_severe_rate": float(y[m].mean()) if m.any() else None,
                         "mean_predicted": float(np.mean(p[m])) if m.any() else None,
                         "share_of_all_severe": float(y[m].sum() / max(y.sum(), 1))}
    return {
        "tiers": per_tier,
        "moderate_or_high": _threshold_metrics(y, p >= tiers.low_moderate, tiers.low_moderate),
        "high": _threshold_metrics(y, p >= tiers.moderate_high, tiers.moderate_high),
    }


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


@dataclass
class FittedModel:
    name: str
    feature_set: str
    preprocessor: TriagePreprocessor
    estimator: Any
    info: dict[str, Any] = field(default_factory=dict)

    def predict_raw(self, df: pd.DataFrame) -> np.ndarray:
        X = self.preprocessor.transform(df)
        return self.estimator.predict_proba(X)[:, 1]


def _xy(pre: TriagePreprocessor, df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    return pre.transform(df), df[TARGET].to_numpy(dtype=int)


def fit_logistic(frames: dict[str, pd.DataFrame], feature_set: str, name: str,
                 c_grid: tuple[float, ...] = LR_C_GRID) -> FittedModel:
    pre = TriagePreprocessor(feature_set).fit(frames["train"])
    Xtr, ytr = _xy(pre, frames["train"])
    Xva, yva = _xy(pre, frames["val"])
    scores = {}
    best = None
    for c in c_grid:
        pipe = Pipeline([("scale", StandardScaler()),
                         ("lr", LogisticRegression(C=c, max_iter=5000))]).fit(Xtr, ytr)
        ll = log_loss(yva, pipe.predict_proba(Xva)[:, 1])
        scores[str(c)] = float(ll)
        if best is None or ll < best[0]:
            best = (ll, c, pipe)
    assert best is not None
    return FittedModel(name, feature_set, pre, best[2], {"C": best[1], "val_log_loss_by_C": scores})


def fit_hgb(frames: dict[str, pd.DataFrame], feature_set: str, name: str) -> FittedModel:
    pre = TriagePreprocessor(feature_set).fit(frames["train"])
    Xtr, ytr = _xy(pre, frames["train"])
    Xva, yva = _xy(pre, frames["val"])
    # Native early stopping uses an internal *random* validation fraction, so
    # instead choose the iteration count on the temporal val split.
    best = None
    for max_iter in (100, 200, 400, 800):
        m = HistGradientBoostingClassifier(learning_rate=0.03, max_iter=max_iter, max_leaf_nodes=15,
                                           min_samples_leaf=60, l2_regularization=5.0,
                                           early_stopping=False, random_state=RANDOM_STATE).fit(Xtr, ytr)
        ll = log_loss(yva, m.predict_proba(Xva)[:, 1])
        if best is None or ll < best[0]:
            best = (ll, max_iter, m)
    assert best is not None
    return FittedModel(name, feature_set, pre, best[2], {"max_iter": best[1], "val_log_loss": float(best[0])})


def fit_lightgbm(frames: dict[str, pd.DataFrame], feature_set: str = PRIMARY_FEATURE_SET,
                 name: str = "lightgbm", params: dict[str, Any] | None = None) -> FittedModel:
    pre = TriagePreprocessor(feature_set).fit(frames["train"])
    Xtr, ytr = _xy(pre, frames["train"])
    Xva, yva = _xy(pre, frames["val"])
    prm = {**LGBM_PARAMS, **(params or {})}
    model = lgb.LGBMClassifier(**prm)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*eval_set.*deprecated.*")
        warnings.filterwarnings("ignore", message="X does not have valid feature names")
        model.fit(Xtr, ytr, eval_set=[(Xva, yva)], eval_metric="binary_logloss",
                  callbacks=[lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)])
    return FittedModel(name, feature_set, pre, model,
                       {"best_iteration": int(model.best_iteration_ or prm["n_estimators"]),
                        "params": {k: v for k, v in prm.items() if k not in ("n_jobs", "verbose")}})


# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------


def subgroup_metrics(df: pd.DataFrame, p: np.ndarray, by: str, min_n: int = 50) -> dict[str, Any]:
    keys = age_group(df["age_years"]) if by == "age_group" else df[by].astype(object).where(df[by].notna(), "Missing")
    y = df[TARGET].to_numpy(dtype=int)
    out: dict[str, Any] = {}
    for k in sorted(keys.astype(str).unique()):
        m = (keys.astype(str) == k).to_numpy()
        if m.sum() < min_n:
            continue
        r = binary_metrics(y[m], p[m])
        out[k] = {kk: r[kk] for kk in ("n", "prevalence", "mean_predicted", "auroc", "auprc", "brier", "ece")}
    return out


def subset_masks(df: pd.DataFrame) -> dict[str, np.ndarray]:
    return {
        "all_test": np.ones(len(df), dtype=bool),
        "autoimmune_only": (df["oncology_context"] == 0).to_numpy(),
        "excluding_long_history": (df["n_target_biologics"] < 4).to_numpy(),
    }


@dataclass
class TrainingResult:
    models: dict[str, FittedModel]
    primary: FittedModel
    calibrator: ProbabilityCalibrator
    tiers: RiskTiers
    metrics: dict[str, Any]
    test_predictions: pd.DataFrame


def run_training(reports: pd.DataFrame, n_boot: int = 1000,
                 progress: Callable[[str], None] | None = None) -> TrainingResult:
    """End-to-end temporal training, calibration, tiers, ablations and subgroups."""
    log = progress or (lambda _m: None)
    frames = split_frames(reports)
    ys = {s: frames[s][TARGET].to_numpy(dtype=int) for s in SPLITS}

    log("fitting baselines")
    models: dict[str, FittedModel] = {
        "lr_drug_only": fit_logistic(frames, "drug_only", "lr_drug_only"),
        "lr_clinical_core": fit_logistic(frames, "clinical_core", "lr_clinical_core"),
        "hgb_clinical_core": fit_hgb(frames, "clinical_core", "hgb_clinical_core"),
    }
    log("fitting primary LightGBM")
    models["lgbm_clinical_core"] = fit_lightgbm(frames, "clinical_core", "lgbm_clinical_core")
    log("fitting ablation LightGBMs")
    models["lgbm_clinical_plus_anti_infective"] = fit_lightgbm(
        frames, "clinical_plus_anti_infective", "lgbm_clinical_plus_anti_infective")
    models["lgbm_clinical_plus_reporter_geo"] = fit_lightgbm(
        frames, "clinical_plus_reporter_geo", "lgbm_clinical_plus_reporter_geo")
    primary = models["lgbm_clinical_core"]

    raw = {name: {s: m.predict_raw(frames[s]) for s in SPLITS} for name, m in models.items()}

    # --- calibration (per model, fit on val) -------------------------------
    log("calibrating")
    calibrators: dict[str, ProbabilityCalibrator] = {}
    calib_info: dict[str, Any] = {}
    for name in models:
        cal, info = select_calibrator(raw[name]["val"], ys["val"])
        calibrators[name] = cal
        info["test"] = {m: {k: binary_metrics(ys["test"], ProbabilityCalibrator(m).fit(raw[name]["val"], ys["val"])
                                               .transform(raw[name]["test"]))[k] for k in ("brier", "ece", "log_loss", "mean_predicted")}
                        for m in ProbabilityCalibrator.METHODS}
        calib_info[name] = info
    cal_p = {name: {s: calibrators[name].transform(raw[name][s]) for s in SPLITS} for name in models}

    model_table = {}
    for name, m in models.items():
        model_table[name] = {
            "feature_set": m.feature_set,
            "n_features": len(m.preprocessor.feature_names_out_),
            "fit_info": m.info,
            "calibration": calibrators[name].method,
            "train_raw": binary_metrics(ys["train"], raw[name]["train"]),
            "val_raw": binary_metrics(ys["val"], raw[name]["val"]),
            "test_raw": binary_metrics(ys["test"], raw[name]["test"]),
            "test_calibrated": binary_metrics(ys["test"], cal_p[name]["test"]),
        }

    # --- risk tiers (primary) --------------------------------------------
    log("choosing risk tiers on val")
    tiers = choose_tier_thresholds(ys["val"], cal_p[primary.name]["val"])
    tiers_val = tier_report(ys["val"], cal_p[primary.name]["val"], tiers)
    tiers_test = tier_report(ys["test"], cal_p[primary.name]["test"], tiers)

    # --- bootstrap CIs and ablations ---------------------------------------
    log("bootstrapping ablations")
    p_te = {name: raw[name]["test"] for name in models}
    yt = ys["test"]
    ci = {name: bootstrap_auroc(yt, p_te[name], n_boot=n_boot) for name in models}
    ablations = {
        "protopathic_bias_anti_infective": {
            "comparison": "lgbm_clinical_plus_anti_infective - lgbm_clinical_core",
            "delta_auroc": bootstrap_auroc(yt, p_te["lgbm_clinical_plus_anti_infective"],
                                           p_te["lgbm_clinical_core"], n_boot=n_boot),
            "core": model_table["lgbm_clinical_core"]["test_calibrated"],
            "ablation": model_table["lgbm_clinical_plus_anti_infective"]["test_calibrated"],
        },
        "reporter_geo_shortcut": {
            "comparison": "lgbm_clinical_plus_reporter_geo - lgbm_clinical_core",
            "delta_auroc": bootstrap_auroc(yt, p_te["lgbm_clinical_plus_reporter_geo"],
                                           p_te["lgbm_clinical_core"], n_boot=n_boot),
            "core": model_table["lgbm_clinical_core"]["test_calibrated"],
            "ablation": model_table["lgbm_clinical_plus_reporter_geo"]["test_calibrated"],
        },
        "primary_vs_drug_only": {
            "comparison": "lgbm_clinical_core - lr_drug_only",
            "delta_auroc": bootstrap_auroc(yt, p_te["lgbm_clinical_core"], p_te["lr_drug_only"], n_boot=n_boot),
        },
        "primary_vs_lr_clinical_core": {
            "comparison": "lgbm_clinical_core - lr_clinical_core",
            "delta_auroc": bootstrap_auroc(yt, p_te["lgbm_clinical_core"], p_te["lr_clinical_core"], n_boot=n_boot),
        },
    }

    # --- sensitivity subsets & subgroups on test ---------------------------
    log("subgroup analysis")
    te = frames["test"].reset_index(drop=True)
    p_primary = cal_p[primary.name]["test"]
    subsets = {}
    for sname, mask in subset_masks(te).items():
        subsets[sname] = {
            "primary": binary_metrics(yt[mask], p_primary[mask]),
            "lr_drug_only": binary_metrics(yt[mask], cal_p["lr_drug_only"]["test"][mask]),
            "tiers": tier_report(yt[mask], p_primary[mask], tiers),
        }
    subgroups = {by: subgroup_metrics(te, p_primary, by)
                 for by in ("target_biologic", "biologic_class", "sex", "age_group", "reporter_qualification")}

    preds = pd.DataFrame({
        "safetyreportid": te["safetyreportid"].astype(str),
        "receive_year": te["receive_year"].astype("Int64"),
        "target_biologic": te["target_biologic"],
        "oncology_context": te["oncology_context"],
        "n_target_biologics": te["n_target_biologics"],
        TARGET: yt,
        "p_raw": raw[primary.name]["test"],
        "p_calibrated": p_primary,
        "risk_tier": tiers.assign(p_primary),
        **{f"p_{name}": cal_p[name]["test"] for name in models if name != primary.name},
    })

    metrics = {
        "protocol": {
            "train": "2021-2023 (fit)", "val": "2024 (early stopping, LR penalty, calibration, tier thresholds)",
            "test": "2025 (held-out, reported once)", "target": TARGET,
            "split_sizes": {s: int(len(frames[s])) for s in SPLITS},
            "split_prevalence": {s: float(ys[s].mean()) for s in SPLITS},
            "primary_model": primary.name, "primary_feature_set": PRIMARY_FEATURE_SET,
        },
        "feature_sets": {k: {"description": v.description, "columns": list(v.columns)} for k, v in FEATURE_SETS.items()},
        "models": model_table,
        "test_auroc_ci": ci,
        "calibration": calib_info,
        "risk_tiers": {"thresholds": tiers.to_dict(), "val": tiers_val, "test": tiers_test},
        "ablations": ablations,
        "sensitivity_subsets": subsets,
        "subgroups": subgroups,
    }
    return TrainingResult(models, primary, calibrators[primary.name], tiers, metrics, preds)


def build_bundle(result: TrainingResult, background: pd.DataFrame | None = None) -> dict[str, Any]:
    """Serializable production bundle for live single-patient inference."""
    fs = get_feature_set(result.primary.feature_set)
    return {
        "model_name": result.primary.name,
        "feature_set": fs.name,
        "feature_columns": list(fs.columns),
        "preprocessor": result.primary.preprocessor,
        "model": result.primary.estimator,
        "calibrator": result.calibrator,
        "tiers": result.tiers,
        "target": TARGET,
        "train_prevalence": result.metrics["protocol"]["split_prevalence"]["train"],
    }
