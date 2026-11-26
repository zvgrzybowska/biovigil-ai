"""Pure Plotly figure builders for the BioVigil AI app.

Every function takes plain data (dicts, DataFrames, numbers) and returns a
``plotly.graph_objects.Figure``. Nothing here imports Streamlit, so the charts
are unit-testable and reusable in notebooks or static reports.

Styling follows the "Clinical Precision Workbench" theme: white plot
surfaces, slate grid lines, navy text and one teal accent; risk is shown with
the semantic Low / Moderate / High tier palette only.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from sklearn.metrics import precision_recall_curve, roc_auc_score, roc_curve, average_precision_score

# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------

TEAL = "#0891B2"  # logo cyan-teal, primary accent
COBALT = "#1E3A8A"  # logo cobalt indigo, secondary accent
NAVY = "#0F172A"
SLATE = "#475569"
MUTED = "#94A3B8"
GRID = "#E2E8F0"
CANVAS = "#F8FAFC"
WHITE = "#FFFFFF"

TIER_COLORS: dict[str, dict[str, str]] = {
    "Low": {"fg": "#0F766E", "bg": "#CCFBF1"},
    "Moderate": {"fg": "#B45309", "bg": "#FEF3C7"},
    "High": {"fg": "#B91C1C", "bg": "#FEE2E2"},
}
RISK_UP = "#B91C1C"  # SHAP contribution pushing risk up
RISK_DOWN = "#0F766E"  # SHAP contribution pushing risk down

LABEL_TAG_COLORS: dict[str, str] = {
    "boxed_warning": "#B91C1C",
    "warnings_or_ar": "#B45309",
    "unmatched_review": "#2563EB",
    "not_clinical": MUTED,
}
LABEL_TAG_SHORT: dict[str, str] = {
    "boxed_warning": "Boxed warning",
    "warnings_or_ar": "Warnings",
    "unmatched_review": "Not in label",
    "not_clinical": "Product or process",
}
LABEL_TAG_NAMES: dict[str, str] = {
    "boxed_warning": "In boxed warning",
    "warnings_or_ar": "In warnings or adverse reactions",
    "unmatched_review": "Not in label, needs review",
    "not_clinical": "Product or process term",
}

#: Comparison models: display name, test_predictions column, colour.
MODEL_SPECS: dict[str, dict[str, str]] = {
    "lr_drug_only": {"name": "Drug-only LR", "col": "p_lr_drug_only", "color": MUTED},
    "lr_clinical_core": {"name": "Clinical LR", "col": "p_lr_clinical_core", "color": COBALT},
    "hgb_clinical_core": {"name": "HistGB", "col": "p_hgb_clinical_core", "color": "#7C3AED"},
    "lgbm_clinical_core": {"name": "LightGBM (primary)", "col": "p_calibrated", "color": TEAL},
}

FONT_FAMILY = "'Public Sans', 'Segoe UI', system-ui, -apple-system, sans-serif"


def _layout(fig: go.Figure, title: str | None = None, height: int = 380, **kw: Any) -> go.Figure:
    settings: dict[str, Any] = dict(
        title=dict(text=title, font=dict(size=15, color=NAVY, weight=600), x=0, xanchor="left") if title else None,
        font=dict(family=FONT_FAMILY, size=12, color=NAVY),
        paper_bgcolor="rgba(0,0,0,0)",  # sits directly on the page canvas
        plot_bgcolor=WHITE,
        height=height,
        margin=dict(l=12, r=24, t=84 if title else 16, b=12),
        hoverlabel=dict(bgcolor=WHITE, bordercolor=GRID, font=dict(family=FONT_FAMILY, size=12, color=NAVY)),
    )
    if fig.layout.legend.orientation is None:  # keep legends a builder already placed
        settings["legend"] = dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                                  bgcolor="rgba(0,0,0,0)", font=dict(size=11))
    settings.update(kw)
    fig.update_layout(**settings)
    fig.update_xaxes(automargin=True, gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=SLATE),
                     title_font=dict(color=SLATE, size=12))
    fig.update_yaxes(automargin=True, gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=SLATE),
                     title_font=dict(color=SLATE, size=12))
    return fig


def _fmt_value(v: Any) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        if np.isnan(v):
            return "n/a"
        return f"{v:g}"
    if isinstance(v, (bool, np.bool_)):
        return "yes" if v else "no"
    if isinstance(v, (int, np.integer)) and v in (0, 1):
        return str(int(v))
    return str(v)


# ---------------------------------------------------------------------------
# Tab 1 - intake triage
# ---------------------------------------------------------------------------


def shap_waterfall(explanation: Mapping[str, Any], top_n: int = 9) -> go.Figure:
    """Horizontal TreeSHAP waterfall in log-odds: base value -> patient raw score.

    The ``top_n`` largest grouped contributions are shown individually; the
    rest are summed into one "other features" step so the bars add up exactly.
    """
    rows = list(explanation["all_contributions"])
    rows = sorted(rows, key=lambda r: -abs(r["shap_logodds"]))
    shown, rest = rows[:top_n], rows[top_n:]
    def _short(v: Any, n: int = 24) -> str:
        t = _fmt_value(v)
        return t if len(t) <= n else t[: n - 1] + "…"

    # feature on the first line, its value in slate on the second: keeps the label
    # column narrow enough that the bars stay readable on a phone
    labels = [f"{r['label']}<br><span style='color:{SLATE}'>= {_short(r['value'])}</span>" for r in shown]
    values = [float(r["shap_logodds"]) for r in shown]
    if rest:
        labels.append(f"{len(rest)} other features")
        values.append(float(sum(r["shap_logodds"] for r in rest)))
    base = float(explanation["base_value_logodds"])
    final = base + sum(values)
    fig = go.Figure(
        go.Waterfall(
            orientation="h",
            measure=[*(["relative"] * len(values)), "total"],
            y=[*labels, "This report (raw score)"],
            x=[*values, final - base],
            base=base,
            text=[*(f"{v:+.2f}" for v in values), f"{final:+.2f}"],
            textposition="outside",
            textfont=dict(size=11, color=NAVY),
            increasing=dict(marker=dict(color=RISK_UP)),
            decreasing=dict(marker=dict(color=RISK_DOWN)),
            totals=dict(marker=dict(color=NAVY)),
            connector=dict(line=dict(color=GRID, width=1)),
            cliponaxis=False,
            hovertemplate="%{y}<br>contribution %{x:+.3f} log-odds<extra></extra>",
        )
    )
    fig.add_vline(x=base, line=dict(color=SLATE, dash="dash", width=1),
                  annotation_text=f"average report {base:+.2f}", annotation_position="top",
                  annotation_font=dict(size=10, color=SLATE))
    fig.update_yaxes(autorange="reversed", automargin=True)
    fig.update_xaxes(nticks=5, tickformat="+.1f", tickangle=0)
    return _layout(fig, None, height=max(320, 40 * (len(values) + 1) + 90), showlegend=False,
                   margin=dict(l=12, r=40, t=30, b=12))


# ---------------------------------------------------------------------------
# Tab 2 - signals
# ---------------------------------------------------------------------------


def signal_landscape(signals: pd.DataFrame, title: str | None = None) -> go.Figure:
    """Bubble plot: log2(PRR) vs IC025, size = report count ``a``, colour = label tag."""
    fig = go.Figure()
    if signals.empty:
        fig.add_annotation(text="No signals match the current filters", showarrow=False,
                           font=dict(color=SLATE, size=14), x=0.5, y=0.5, xref="paper", yref="paper")
    df = signals.copy()
    if not df.empty:
        df["log2_prr"] = np.log2(df["prr"].clip(lower=1e-3))
        a_max = max(float(df["a"].max()), 1.0)
        df["size"] = 6 + 34 * np.sqrt(df["a"] / a_max)
        for tag in ("unmatched_review", "warnings_or_ar", "boxed_warning", "not_clinical"):
            sub = df[df["label_tag"] == tag]
            if sub.empty:
                continue
            concept = sub["label_concept"].fillna("-") if "label_concept" in sub else pd.Series("-", index=sub.index)
            custom = np.column_stack([
                sub["reaction_pt"], sub["a"], sub["prr"], sub["prr_lcl"], sub["prr_ucl"],
                sub["ror"], sub["ror_lcl"], sub["ror_ucl"], sub["chi2_yates"], sub["ic025"],
                concept, np.where(sub["signal_strong"], "Strong (Evans + IC025>0)", "Not strong"),
            ])
            fig.add_trace(go.Scatter(
                x=sub["log2_prr"], y=sub["ic025"], mode="markers", name=LABEL_TAG_NAMES[tag],
                marker=dict(size=sub["size"], color=LABEL_TAG_COLORS[tag], opacity=0.62,
                            line=dict(color=WHITE, width=0.8)),
                customdata=custom,
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>reports a = %{customdata[1]}<br>"
                    "PRR %{customdata[2]:.2f} (%{customdata[3]:.2f}-%{customdata[4]:.2f})<br>"
                    "ROR %{customdata[5]:.2f} (%{customdata[6]:.2f}-%{customdata[7]:.2f})<br>"
                    "chi2 (Yates) %{customdata[8]:.1f} &middot; IC025 %{customdata[9]:.2f}<br>"
                    "label concept: %{customdata[10]}<br>%{customdata[11]}<extra></extra>"
                ),
            ))
    fig.add_vline(x=1.0, line=dict(color=SLATE, dash="dash", width=1),
                  annotation_text="PRR = 2 (Evans)", annotation_position="top right",
                  annotation_font=dict(size=10, color=SLATE))
    fig.add_hline(y=0.0, line=dict(color=SLATE, dash="dash", width=1),
                  annotation_text="IC025 = 0", annotation_position="bottom right",
                  annotation_font=dict(size=10, color=SLATE))
    fig.update_xaxes(title_text="log2(PRR) vs other 7 cohort biologics")
    fig.update_yaxes(title_text="IC025 (BCPNN lower 95% bound)")
    return _layout(fig, title, height=470)


def cohort_shift(signals: pd.DataFrame, biologic: str, top_n: int = 12) -> go.Figure:
    """Dot plot of IC025 for the top PTs across the three cohort views.

    Makes confounding visible: e.g. rituximab oncology PTs collapse in
    ``autoimmune_only`` while infusion-reaction PTs strengthen in
    ``no_long_history``.
    """
    sub = signals[(signals["target_biologic"] == biologic) & signals["is_reportable_clinical"]]
    piv = sub.pivot_table(index="reaction_pt", columns="cohort", values="ic025", aggfunc="first")
    a_full = sub[sub["cohort"] == "full"].set_index("reaction_pt")["a"]
    if "full" in piv:
        spread = piv.max(axis=1) - piv.min(axis=1)
        score = spread.fillna(0) + piv["full"].fillna(-5).clip(lower=0)
        keep = (a_full.reindex(piv.index).fillna(0) >= 5)
        top = score[keep].sort_values(ascending=False).head(top_n).index
        piv = piv.loc[top]
    fig = go.Figure()
    styles = {"full": (NAVY, "circle"), "autoimmune_only": ("#7C3AED", "diamond"),
              "no_long_history": (TEAL, "square")}
    names = {"full": "Full cohort", "autoimmune_only": "Autoimmune only", "no_long_history": "No long history"}
    order = list(piv.index[::-1])
    for coh, (color, symbol) in styles.items():
        if coh not in piv:
            continue
        vals = piv[coh].reindex(order)
        fig.add_trace(go.Scatter(
            x=vals, y=order, mode="markers", name=names[coh],
            marker=dict(color=color, symbol=symbol, size=10, line=dict(color=WHITE, width=1)),
            hovertemplate="%{y}<br>" + names[coh] + ": IC025 %{x:.2f}<extra></extra>",
        ))
    fig.add_vline(x=0, line=dict(color=SLATE, dash="dash", width=1))
    fig.update_xaxes(title_text="IC025 (missing marker = PT absent from that cohort view)")
    fig.update_yaxes(automargin=True)
    return _layout(fig, None, height=max(300, 28 * len(order) + 90))


# ---------------------------------------------------------------------------
# Tab 3 - evaluation
# ---------------------------------------------------------------------------


def model_comparison(modeling: Mapping[str, Any]) -> go.Figure:
    """Grouped bars: held-out 2025 AUROC (with bootstrap 95% CI) and AUPRC per model."""
    names, auroc, auprc, lo, hi = [], [], [], [], []
    for key, spec in MODEL_SPECS.items():
        m = modeling["models"][key]["test_calibrated"]
        ci = modeling.get("test_auroc_ci", {}).get(key, {})
        names.append(spec["name"])
        auroc.append(m["auroc"])
        auprc.append(m["auprc"])
        lo.append(m["auroc"] - ci.get("ci_low", m["auroc"]))
        hi.append(ci.get("ci_high", m["auroc"]) - m["auroc"])
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=names, y=auroc, name="AUROC", showlegend=False, marker_color=[s["color"] for s in MODEL_SPECS.values()],
        error_y=dict(type="data", array=hi, arrayminus=lo, color=SLATE, thickness=1.2, width=5),
        text=[f"{v:.3f}" for v in auroc], textposition="outside", cliponaxis=False,
        hovertemplate="%{x}<br>AUROC %{y:.3f}<extra></extra>",
    ))
    fig.add_trace(go.Bar(
        x=names, y=auprc, name="AUPRC", showlegend=False, marker_color=[s["color"] for s in MODEL_SPECS.values()],
        marker_pattern=dict(shape="/", fgcolor=WHITE, size=6), opacity=0.75,
        text=[f"{v:.3f}" for v in auprc], textposition="outside", cliponaxis=False,
        hovertemplate="%{x}<br>AUPRC %{y:.3f}<extra></extra>",
    ))
    prev = modeling["protocol"]["split_prevalence"]["test"]
    fig.add_hline(y=prev, line=dict(color=SLATE, dash="dot", width=1))
    # neutral legend keys: bar colours identify the model, fill style identifies the metric,
    # and the chance line is named here instead of an annotation sitting on the bars
    # (scatter keys take no bar slot in the grouped layout)
    for key_name, symbol in (("AUROC", "square"), ("AUPRC (hatched)", "square-open")):
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=key_name, hoverinfo="skip",
                                 marker=dict(symbol=symbol, size=11, color=SLATE, line=dict(color=SLATE, width=1.5))))
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name=f"Chance AUPRC {prev:.1%}", hoverinfo="skip",
                             line=dict(color=SLATE, dash="dot", width=1)))
    fig.update_yaxes(range=[0, 1.0], title_text="held-out 2025 test score")
    return _layout(fig, "Model comparison: AUROC with 95% CI, and AUPRC", barmode="group",
                   bargap=0.25)


def _curve_frame(preds: pd.DataFrame) -> dict[str, np.ndarray]:
    y = preds["severe_outcome"].to_numpy()
    return {k: preds[s["col"]].to_numpy() for k, s in MODEL_SPECS.items() if s["col"] in preds} | {"_y": y}


def roc_curves(preds: pd.DataFrame) -> go.Figure:
    data = _curve_frame(preds)
    y = data.pop("_y")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Chance",
                             line=dict(color=GRID, dash="dash"), hoverinfo="skip"))
    for key, p in data.items():
        fpr, tpr, _ = roc_curve(y, p)
        spec = MODEL_SPECS[key]
        fig.add_trace(go.Scatter(
            x=fpr, y=tpr, mode="lines", name=f"{spec['name']} ({roc_auc_score(y, p):.3f})",
            line=dict(color=spec["color"], width=3 if key == "lgbm_clinical_core" else 1.6),
            hovertemplate="FPR %{x:.2f}<br>TPR %{y:.2f}<extra>" + spec["name"] + "</extra>",
        ))
    fig.update_xaxes(title_text="1 - specificity", range=[0, 1])
    fig.update_yaxes(title_text="sensitivity", range=[0, 1.02])
    fig.update_layout(legend=dict(orientation="v", yanchor="bottom", y=0.02, xanchor="right", x=0.98))
    return _layout(fig, "ROC curve on 2025 reports", height=400)


def pr_curves(preds: pd.DataFrame) -> go.Figure:
    data = _curve_frame(preds)
    y = data.pop("_y")
    fig = go.Figure()
    prev = float(np.mean(y))
    fig.add_hline(y=prev, line=dict(color=GRID, dash="dash"),
                  annotation_text=f"prevalence {prev:.1%}", annotation_position="bottom left",
                  annotation_font=dict(size=10, color=SLATE))
    for key, p in data.items():
        prec, rec, _ = precision_recall_curve(y, p)
        spec = MODEL_SPECS[key]
        fig.add_trace(go.Scatter(
            x=rec, y=prec, mode="lines", name=f"{spec['name']} ({average_precision_score(y, p):.3f})",
            line=dict(color=spec["color"], width=3 if key == "lgbm_clinical_core" else 1.6),
            hovertemplate="recall %{x:.2f}<br>precision %{y:.2f}<extra>" + spec["name"] + "</extra>",
        ))
    fig.update_xaxes(title_text="recall (sensitivity)", range=[0, 1])
    fig.update_yaxes(title_text="precision (PPV)", range=[0, 1.02])
    fig.update_layout(legend=dict(orientation="v", yanchor="top", y=0.98, xanchor="right", x=0.98))
    return _layout(fig, "Precision and recall on 2025 reports", height=400)


def calibration_bins(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> pd.DataFrame:
    """Equal-frequency (decile) reliability table; tied scores share a bin."""
    df = pd.DataFrame({"y": y, "p": p})
    df["bin"] = pd.qcut(df["p"].rank(method="first"), q=n_bins, labels=False)
    g = df.groupby("bin").agg(mean_predicted=("p", "mean"), observed=("y", "mean"), n=("y", "size"))
    return g.reset_index()


def calibration_curve(preds: pd.DataFrame, n_bins: int = 10) -> go.Figure:
    """Reliability diagram: uncalibrated LightGBM vs 2024-val isotonic calibration."""
    y = preds["severe_outcome"].to_numpy()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Perfect calibration",
                             line=dict(color=GRID, dash="dash"), hoverinfo="skip"))
    for col, name, color, dash in (("p_raw", "Raw LightGBM (train prevalence)", MUTED, "dot"),
                                   ("p_calibrated", "Isotonic-calibrated on 2024 val", TEAL, "solid")):
        b = calibration_bins(y, preds[col].to_numpy(), n_bins)
        fig.add_trace(go.Scatter(
            x=b["mean_predicted"], y=b["observed"], mode="lines+markers", name=name,
            line=dict(color=color, dash=dash, width=2.4), marker=dict(size=8, color=color),
            customdata=b["n"],
            hovertemplate="predicted %{x:.1%}<br>observed %{y:.1%}<br>n = %{customdata}<extra>" + name + "</extra>",
        ))
    fig.update_xaxes(title_text="mean predicted risk (decile)", range=[0, 1], tickformat=".0%")
    fig.update_yaxes(title_text="observed severe-report rate", range=[0, 1], tickformat=".0%")
    fig.update_layout(legend=dict(orientation="v", yanchor="top", y=0.98, xanchor="left", x=0.02))
    return _layout(fig, "Predicted vs observed risk, by decile", height=400)


def net_benefit(y: np.ndarray, p: np.ndarray, thresholds: np.ndarray) -> np.ndarray:
    """Decision-curve net benefit: TP/n - FP/n * pt / (1 - pt)."""
    y = np.asarray(y)
    n = len(y)
    out = []
    for t in thresholds:
        flag = p >= t
        tp = np.sum(flag & (y == 1))
        fp = np.sum(flag & (y == 0))
        out.append(tp / n - fp / n * t / (1 - t))
    return np.asarray(out)


def decision_curve(preds: pd.DataFrame, low_moderate: float, moderate_high: float) -> go.Figure:
    """Net benefit of model-guided review vs treat-all / treat-none across thresholds."""
    y = preds["severe_outcome"].to_numpy()
    th = np.round(np.arange(0.02, 0.81, 0.01), 3)
    prev = float(np.mean(y))
    nb_all = prev - (1 - prev) * th / (1 - th)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=th, y=np.zeros_like(th), mode="lines", name="Review none",
                             line=dict(color=SLATE, width=1.4), hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=th, y=nb_all, mode="lines", name="Review all",
                             line=dict(color=MUTED, dash="dash", width=1.6),
                             hovertemplate="threshold %{x:.0%}<br>net benefit %{y:.3f}<extra>Review all</extra>"))
    for key in ("lr_drug_only", "lgbm_clinical_core"):
        spec = MODEL_SPECS[key]
        fig.add_trace(go.Scatter(
            x=th, y=net_benefit(y, preds[spec["col"]].to_numpy(), th), mode="lines", name=spec["name"],
            line=dict(color=spec["color"], width=3 if key == "lgbm_clinical_core" else 1.6),
            hovertemplate="threshold %{x:.0%}<br>net benefit %{y:.3f}<extra>" + spec["name"] + "</extra>",
        ))
    for t, lbl, tier, pos in ((low_moderate, "Moderate", "Moderate", "top left"),
                              (moderate_high, "High", "High", "top right")):
        fig.add_vline(x=t, line=dict(color=TIER_COLORS[tier]["fg"], dash="dot", width=1.4),
                      annotation_text=f"{lbl} ≥{t:.1%}", annotation_position=pos,
                      annotation_font=dict(size=10, color=TIER_COLORS[tier]["fg"]))
    fig.update_xaxes(title_text="threshold probability for pharmacist escalation", tickformat=".0%")
    fig.update_yaxes(title_text="net benefit", range=[-0.05, max(0.35, prev + 0.02)])
    fig.update_layout(legend=dict(orientation="v", yanchor="top", y=0.86, xanchor="right", x=0.99,
                                  bgcolor="rgba(255,255,255,0.85)"))
    return _layout(fig, "Net benefit of model-guided review", height=400)


def ablation_chart(modeling: Mapping[str, Any]) -> go.Figure:
    """Paired-bootstrap delta-AUROC (95% CI) for shortcut ablations and model upgrades."""
    ab = modeling["ablations"]
    spec = [
        ("reporter_geo_shortcut", "Adding reporter type and country<br><i>excluded as a reporting shortcut</i>", RISK_UP),
        ("protopathic_bias_anti_infective", "Adding anti-infectives<br><i>excluded for protopathic bias</i>",
         TIER_COLORS["Moderate"]["fg"]),
        ("primary_vs_lr_clinical_core", "LightGBM vs clinical LR", COBALT),
        ("primary_vs_drug_only", "LightGBM vs drug-only LR", TEAL),
    ]
    fig = go.Figure()
    for key, label, color in spec:
        if key not in ab:
            continue
        d = ab[key]["delta_auroc"]
        fig.add_trace(go.Scatter(
            x=[d["estimate"]], y=[label], mode="markers", name=label.split("<br>")[0], showlegend=False,
            marker=dict(size=13, color=color, line=dict(color=WHITE, width=1)),
            error_x=dict(type="data", array=[d["ci_high"] - d["estimate"]],
                         arrayminus=[d["estimate"] - d["ci_low"]], color=color, thickness=2, width=6),
            hovertemplate=(f"{ab[key]['comparison']}<br>delta AUROC %{{x:+.4f}}<br>"
                           f"95% CI {d['ci_low']:+.4f} to {d['ci_high']:+.4f}<br>"
                           f"paired bootstrap, n_boot = {d.get('n_boot', 'n/a')}<extra></extra>"),
        ))
    fig.add_vline(x=0, line=dict(color=SLATE, dash="dash", width=1))
    fig.update_xaxes(title_text="Δ AUROC, 2025 test (bootstrap 95% CI)")
    fig.update_yaxes(automargin=True, autorange="reversed")
    return _layout(fig, "What excluded shortcuts would add", height=340)


SENSITIVITY_LABELS = {
    "all_test": "All 2025 test",
    "autoimmune_only": "Autoimmune only (no oncology)",
    "excluding_long_history": "Excluding long-history cluster",
}


def subgroup_table(modeling: Mapping[str, Any], dimension: str) -> pd.DataFrame:
    """Flat per-level metrics for a subgroup dimension or the sensitivity subsets."""
    if dimension == "sensitivity":
        rows = [{"level": SENSITIVITY_LABELS.get(k, k), **v["primary"]}
                for k, v in modeling["sensitivity_subsets"].items()]
    else:
        rows = [{"level": k.title() if dimension == "target_biologic" else k, **v}
                for k, v in modeling["subgroups"][dimension].items()]
    df = pd.DataFrame(rows)
    cols = ["level", "n", "prevalence", "mean_predicted", "auroc", "auprc", "brier", "ece"]
    return df[[c for c in cols if c in df]]


def subgroup_chart(modeling: Mapping[str, Any], dimension: str) -> go.Figure:
    """AUROC per subgroup (bar) with observed vs predicted prevalence markers."""
    df = subgroup_table(modeling, dimension)
    overall = modeling["models"]["lgbm_clinical_core"]["test_calibrated"]["auroc"]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["level"], y=df["auroc"], name="AUROC", marker_color=TEAL, opacity=0.9,
        customdata=np.column_stack([df["n"], df["prevalence"], df["ece"]]),
        text=[f"{v:.2f}" if pd.notna(v) else "" for v in df["auroc"]], textposition="outside", cliponaxis=False,
        hovertemplate="%{x}<br>AUROC %{y:.3f}<br>n = %{customdata[0]}<br>prevalence %{customdata[1]:.1%}"
                      "<br>ECE %{customdata[2]:.3f}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(x=df["level"], y=df["prevalence"], mode="markers", name="Observed severe rate",
                             marker=dict(symbol="diamond", size=11, color=NAVY),
                             hovertemplate="%{x}<br>observed %{y:.1%}<extra></extra>"))
    fig.add_trace(go.Scatter(x=df["level"], y=df["mean_predicted"], mode="markers", name="Mean predicted",
                             marker=dict(symbol="line-ew-open", size=18, color=TIER_COLORS["Moderate"]["fg"],
                                         line=dict(width=3)),
                             hovertemplate="%{x}<br>predicted %{y:.1%}<extra></extra>"))
    fig.add_hline(y=overall, line=dict(color=SLATE, dash="dash", width=1),
                  annotation_text=f"overall AUROC {overall:.3f}", annotation_position="top left",
                  annotation_font=dict(size=10, color=SLATE))
    fig.update_yaxes(range=[0, 1.05], title_text="AUROC / rate")
    return _layout(fig, None, height=380)


def global_shap(shap_rows: Sequence[Mapping[str, Any]], top_n: int = 15) -> go.Figure:
    """Mean |TreeSHAP| per clinical feature (one-hot groups merged), top ``top_n``."""
    df = pd.DataFrame(shap_rows).sort_values("mean_abs_shap", ascending=False).head(top_n).iloc[::-1]
    fig = go.Figure(go.Bar(
        x=df["mean_abs_shap"], y=df["label"], orientation="h", marker_color=TEAL,
        customdata=np.column_stack([df["share"], df["mean_shap"]]),
        text=[f"{s:.0%}" for s in df["share"]], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}<br>mean |SHAP| %{x:.3f} log-odds<br>share %{customdata[0]:.1%}"
                      "<br>mean signed %{customdata[1]:+.3f}<extra></extra>",
    ))
    fig.update_xaxes(title_text="mean |SHAP| in log-odds (labels show share of total)")
    fig.update_yaxes(automargin=True)
    return _layout(fig, "Which inputs drive the score overall", height=max(380, 26 * len(df) + 90),
                   showlegend=False, margin=dict(l=12, r=48, t=56, b=12))


def tier_outcomes(tier_report: Mapping[str, Any]) -> go.Figure:
    """Observed severe-report rate and share of reports per risk tier."""
    tiers = ["Low", "Moderate", "High"]
    t = tier_report["tiers"]
    fig = go.Figure(go.Bar(
        x=tiers, y=[t[k]["observed_severe_rate"] for k in tiers],
        marker_color=[TIER_COLORS[k]["fg"] for k in tiers],
        customdata=np.column_stack([[t[k]["n"] for k in tiers], [t[k]["share"] for k in tiers],
                                    [t[k]["share_of_all_severe"] for k in tiers]]),
        text=[f"{t[k]['observed_severe_rate']:.1%}" for k in tiers], textposition="outside", cliponaxis=False,
        hovertemplate="%{x} tier<br>observed severe %{y:.1%}<br>n = %{customdata[0]} "
                      "(%{customdata[1]:.0%} of reports)<br>holds %{customdata[2]:.0%} of all severe<extra></extra>",
    ))
    fig.update_yaxes(range=[0, 0.75], tickformat=".0%", title_text="observed severe-report rate")
    return _layout(fig, "Observed severe rate by tier, 2025", height=340, showlegend=False)
