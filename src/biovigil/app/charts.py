"""Pure Plotly figure builders for the BioVigil AI app.

Every function takes plain data (dicts, DataFrames, numbers) and returns a
``plotly.graph_objects.Figure``. Nothing here imports Streamlit, so the charts
are unit-testable and reusable in notebooks or static reports.

Styling follows the app's stylesheet (``theme.py``): white plot surfaces,
hairline grid, ink text, cobalt for the primary series and the semantic
Low / Moderate / High palette for risk only.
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

PRIMARY = "#1E3A8A"  # primary series: the app's cobalt accent
FILL = "#3557B7"  # the same hue one step lighter, for filled bars
PRIMARY_LIGHT = "#6C87D3"  # secondary series: cobalt two steps lighter; charts stay on the cobalt-and-ink ramp
NAVY = "#14171C"
SLATE = "#4A525E"
MUTED = "#9AA1AC"
GRID = "#E3E6EB"
CANVAS = "#F7F8FA"
WHITE = "#FFFFFF"

TIER_COLORS: dict[str, dict[str, str]] = {
    "Low": {"fg": "#0E6B62", "bg": "#E7F4F1"},
    "Moderate": {"fg": "#8F4C00", "bg": "#FCF1DD"},
    "High": {"fg": "#B42318", "bg": "#FCEBE9"},
}
RISK_UP = "#B42318"  # SHAP contribution pushing risk up
RISK_DOWN = "#0E6B62"  # SHAP contribution pushing risk down

#: Label status on the signal charts: cobalt marks what needs review, ink what the label already covers.
#: Tier colours stay out of reference charts; shape separates the categories as well as colour.
LABEL_TAG_COLORS: dict[str, str] = {
    "boxed_warning": NAVY,
    "warnings_or_ar": "#8B929D",
    "unmatched_review": PRIMARY,
    "not_clinical": "#C4C9D1",
}
LABEL_TAG_SYMBOLS: dict[str, str] = {
    "boxed_warning": "diamond",
    "warnings_or_ar": "circle",
    "unmatched_review": "circle",
    "not_clinical": "circle-open",
}
LABEL_TAG_SHORT: dict[str, str] = {
    "boxed_warning": "Boxed warning",
    "warnings_or_ar": "Warnings or adverse reactions",
    "unmatched_review": "No label match",
    "not_clinical": "Product, process or lack of efficacy",
}
LABEL_TAG_NAMES: dict[str, str] = {
    "boxed_warning": "In boxed warning",
    "warnings_or_ar": "In warnings or adverse reactions",
    "unmatched_review": "No automated match in the screened label sections",
    "not_clinical": "Product, process or lack-of-efficacy term",
}

#: Comparison models: display name, test_predictions column, colour.
MODEL_SPECS: dict[str, dict[str, str]] = {
    "lr_drug_only": {"name": "Drug-only LR", "col": "p_lr_drug_only", "color": MUTED},
    "lr_clinical_core": {"name": "Clinical LR", "col": "p_lr_clinical_core", "color": PRIMARY_LIGHT},
    "hgb_clinical_core": {"name": "HistGB", "col": "p_hgb_clinical_core", "color": SLATE},
    "lgbm_clinical_core": {"name": "LightGBM (primary)", "col": "p_calibrated", "color": PRIMARY},
}

FONT_FAMILY = "Geist, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"


def _layout(fig: go.Figure, title: str | None = None, height: int = 380, **kw: Any) -> go.Figure:
    settings: dict[str, Any] = dict(
        title=dict(text=title, font=dict(size=14, color=NAVY, weight=600), x=0, xanchor="left") if title else None,
        font=dict(family=FONT_FAMILY, size=12, color=NAVY),
        paper_bgcolor="rgba(0,0,0,0)",  # sits directly on the page canvas
        plot_bgcolor=WHITE,
        height=height,
        margin=dict(l=12, r=24, t=56 if title else 16, b=12),
        hoverlabel=dict(bgcolor=WHITE, bordercolor=GRID, font=dict(family=FONT_FAMILY, size=12, color=NAVY)),
    )
    if fig.layout.legend.orientation is None and kw.get("showlegend", True):  # keep legends a builder placed
        # below the plot area: a wrapped title on a narrow screen can never run into it
        settings["legend"] = dict(orientation="h", yref="container", yanchor="bottom", y=0, xanchor="left", x=0,
                                  bgcolor="rgba(0,0,0,0)", font=dict(size=12))
        settings["margin"] = dict(l=12, r=24, t=56 if title else 16, b=96)
    if "margin" in kw and "legend" in settings and kw["margin"].get("b", 0) < 96:
        kw = {**kw, "margin": {**kw["margin"], "b": 96}}
    settings.update(kw)
    fig.update_layout(**settings)
    # legends are keys, not controls: a pointer-only series toggle would hide data from keyboard users
    fig.update_layout(legend_itemclick=False, legend_itemdoubleclick=False)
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


def landscape_ranges(signals: pd.DataFrame, pad: float = 0.06) -> tuple[list[float], list[float]] | None:
    """Axis ranges that cover every row given (e.g. all cohort views of one drug), so related views share a scale."""
    if signals.empty:
        return None
    x = np.log2(signals["prr"].clip(lower=1e-3))
    y = signals["ic025"]
    x0, x1 = float(min(x.min(), 0.0)), float(max(x.max(), 1.5))
    y0, y1 = float(min(y.min(), -0.5)), float(max(y.max(), 0.5))
    dx, dy = (x1 - x0) * pad, (y1 - y0) * pad
    return [x0 - dx, x1 + dx], [y0 - dy, y1 + dy]


def signal_landscape(signals: pd.DataFrame, title: str | None = None,
                     ranges: tuple[list[float], list[float]] | None = None, size_max: float | None = None) -> go.Figure:
    """Bubble plot: log2(PRR) vs IC025, size = report count ``a``, colour and shape = label tag.

    ``ranges`` fixes both axes (see :func:`landscape_ranges`); without it the axes fit the rows shown. ``size_max``
    is the report count drawn at full bubble size, so one size means one count across cohort views and filters.
    """
    fig = go.Figure()
    if signals.empty:
        fig.add_annotation(text="No signals match the current filters", showarrow=False,
                           font=dict(color=SLATE, size=14), x=0.5, y=0.5, xref="paper", yref="paper")
    df = signals.copy()
    if not df.empty:
        df["log2_prr"] = np.log2(df["prr"].clip(lower=1e-3))
        a_max = max(float(size_max if size_max else df["a"].max()), 1.0)
        df["size"] = 6 + 34 * np.sqrt(df["a"] / a_max)
        for tag in ("unmatched_review", "warnings_or_ar", "boxed_warning", "not_clinical"):
            sub = df[df["label_tag"] == tag]
            if sub.empty:
                continue  # its legend entry is drawn below, so the legend never changes size
            concept = sub["label_concept"].fillna("-") if "label_concept" in sub else pd.Series("-", index=sub.index)
            custom = np.column_stack([
                sub["reaction_pt"], sub["a"], sub["prr"], sub["prr_lcl"], sub["prr_ucl"],
                sub["ror"], sub["ror_lcl"], sub["ror_ucl"], sub["chi2_yates"], sub["ic025"],
                concept, np.where(sub["signal_strong"], "Strong (Evans + IC025>0)", "Not strong"),
            ])
            fig.add_trace(go.Scatter(
                x=sub["log2_prr"], y=sub["ic025"], mode="markers", name=LABEL_TAG_NAMES[tag],
                marker=dict(size=sub["size"], color=LABEL_TAG_COLORS[tag], symbol=LABEL_TAG_SYMBOLS[tag],
                            opacity=0.6, line=dict(color=WHITE if tag != "not_clinical" else MUTED, width=0.8)),
                customdata=custom,
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>reports a = %{customdata[1]}<br>"
                    "PRR %{customdata[2]:.2f} (%{customdata[3]:.2f}-%{customdata[4]:.2f})<br>"
                    "ROR %{customdata[5]:.2f} (%{customdata[6]:.2f}-%{customdata[7]:.2f})<br>"
                    "chi2 (Yates) %{customdata[8]:.1f} &middot; IC025 %{customdata[9]:.2f}<br>"
                    "label concept: %{customdata[10]}<br>%{customdata[11]}<extra></extra>"
                ),
            ))
    # the legend always lists all four label states (empty ones as plain keys), and the margins are fixed, so the plot
    # area keeps its size whatever the filters leave
    shown = {t.name for t in fig.data}
    for tag in ("unmatched_review", "warnings_or_ar", "boxed_warning", "not_clinical"):
        if LABEL_TAG_NAMES[tag] not in shown:
            fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=LABEL_TAG_NAMES[tag], hoverinfo="skip",
                                     marker=dict(size=10, color=LABEL_TAG_COLORS[tag], symbol=LABEL_TAG_SYMBOLS[tag])))
    order = {LABEL_TAG_NAMES[t]: k for k, t in enumerate(("unmatched_review", "warnings_or_ar", "boxed_warning",
                                                           "not_clinical"))}
    fig.data = tuple(sorted(fig.data, key=lambda t: order.get(t.name, 9)))
    fig.add_vline(x=1.0, line=dict(color=SLATE, dash="dash", width=1),
                  annotation_text="PRR = 2 (Evans)", annotation_position="top right",
                  annotation_font=dict(size=10, color=SLATE))
    fig.add_hline(y=0.0, line=dict(color=SLATE, dash="dash", width=1),
                  annotation_text="IC025 = 0", annotation_position="bottom right",
                  annotation_font=dict(size=10, color=SLATE))
    fig.update_xaxes(title_text="log2(PRR) vs other 7 cohort biologics", range=ranges[0] if ranges else None)
    fig.update_yaxes(title_text="IC025 (BCPNN lower 95% bound)", range=ranges[1] if ranges else None)
    fig = _layout(fig, title, height=470, margin=dict(l=64, r=24, t=16, b=120))
    fig.update_xaxes(automargin=False)
    fig.update_yaxes(automargin=False)
    return fig


def cohort_shift_frame(signals: pd.DataFrame, biologic: str, top_n: int = 12) -> pd.DataFrame:
    """IC025 per cohort view (columns) for the terms the cohort chart shows (rows, top first).

    Terms with at least 5 full-cohort reports, ranked by how much their IC025 changes between views plus their
    full-cohort IC025 (floored at 0). The chart and its table both use this frame, so they always agree.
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
    return piv


def cohort_shift(signals: pd.DataFrame, biologic: str, top_n: int = 12) -> go.Figure:
    """Dot plot of IC025 for the top PTs across the three cohort views (see :func:`cohort_shift_frame`)."""
    piv = cohort_shift_frame(signals, biologic, top_n)
    fig = go.Figure()
    styles = {"full": (NAVY, "circle"), "autoimmune_only": (PRIMARY_LIGHT, "diamond"),
              "no_long_history": (PRIMARY, "square")}
    names = {"full": "Full cohort", "autoimmune_only": "No oncology context", "no_long_history": "No long history"}
    order = list(piv.index[::-1])
    # long MedDRA terms are shortened on the axis (full term on hover), so the label column fits a phone
    short = {pt: (pt if len(pt) <= 26 else pt[:25].rstrip() + "…") for pt in order}
    for coh, (color, symbol) in styles.items():
        if coh not in piv:
            continue
        vals = piv[coh].reindex(order)
        fig.add_trace(go.Scatter(
            x=vals, y=[short[pt] for pt in order], mode="markers", name=names[coh], customdata=order,
            marker=dict(color=color, symbol=symbol, size=10, line=dict(color=WHITE, width=1)),
            hovertemplate="%{customdata}<br>" + names[coh] + ": IC025 %{x:.2f}<extra></extra>",
        ))
    fig.add_vline(x=0, line=dict(color=SLATE, dash="dash", width=1))
    # no axis title: the measure is named in the heading above the chart, and a title squeezed into fixed margins
    # collides with the tick labels on narrow screens
    fig.update_xaxes(title_text=None, tickangle=0)
    # top-anchored rows and fixed margins: the plot keeps its geometry for every biologic
    fig.update_yaxes(automargin=False, range=[-0.6, top_n - 0.4])
    fig = _layout(fig, None, height=28 * top_n + 140, margin=dict(l=176, r=16, t=16, b=96))
    fig.update_xaxes(automargin=False)
    fig.update_yaxes(automargin=False)
    return fig


# ---------------------------------------------------------------------------
# Tab 3 - evaluation
# ---------------------------------------------------------------------------


def model_comparison(modeling: Mapping[str, Any], metric: str = "auroc") -> go.Figure:
    """One held-out 2025 metric per chart (AUROC with its bootstrap 95% CI, or AUPRC against chance), one bar per model.

    One measure per axis: the two metrics are drawn as two charts side by side, never on one shared axis.
    """
    names, vals, lo, hi = [], [], [], []
    for key, spec in MODEL_SPECS.items():
        m = modeling["models"][key]["test_calibrated"]
        names.append(spec["name"])
        vals.append(m[metric])
        ci = modeling.get("test_auroc_ci", {}).get(key, {}) if metric == "auroc" else {}
        lo.append(m[metric] - ci.get("ci_low", m[metric]))
        hi.append(ci.get("ci_high", m[metric]) - m[metric])
    fig = go.Figure(go.Bar(
        x=names, y=vals, name=metric.upper(), showlegend=False, marker_color=[s["color"] for s in MODEL_SPECS.values()],
        error_y=dict(type="data", array=hi, arrayminus=lo, color=SLATE, thickness=1.2, width=5) if metric == "auroc"
        else None,
        text=[f"{v:.3f}" for v in vals], textposition="outside", cliponaxis=False,
        hovertemplate="%{x}<br>" + metric.upper() + " %{y:.3f}<extra></extra>",
    ))
    if metric == "auprc":
        prev = modeling["protocol"]["split_prevalence"]["test"]
        # the chance line is named in the legend: a label on the line would sit under the bars
        fig.add_hline(y=prev, line=dict(color=SLATE, dash="dot", width=1))
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name=f"Chance (share severe) {prev:.3f}",
                                 hoverinfo="skip", line=dict(color=SLATE, dash="dot", width=1)))
    fig.update_yaxes(range=[0, 1.0], title_text="AUROC (95% CI)" if metric == "auroc" else "AUPRC")
    fig.update_xaxes(tickangle=0, ticktext=[n.replace(" (", "<br>(").replace("Drug-only LR", "Drug-only<br>LR")
                                            .replace("Clinical LR", "Clinical<br>LR") for n in names], tickvals=names)
    title = "AUROC by model, 2025" if metric == "auroc" else "AUPRC by model, 2025"
    # both charts reserve the legend row, so they keep one height side by side
    if metric == "auroc":
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name="Bootstrap 95% CI", hoverinfo="skip",
                                 line=dict(color=SLATE, width=1.2)))
    return _layout(fig, title, height=380, margin=dict(l=12, r=24, t=48, b=12))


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
            line=dict(color=spec["color"], width=3 if key == "lgbm_clinical_core" else 1.6,
                      dash="dot" if key == "hgb_clinical_core" else "solid"),
            hovertemplate="FPR %{x:.2f}<br>TPR %{y:.2f}<extra>" + spec["name"] + "</extra>",
        ))
    fig.update_xaxes(title_text="1 - specificity", range=[0, 1])
    fig.update_yaxes(title_text="sensitivity", range=[0, 1.02])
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
    return _layout(fig, "Precision and recall, 2025", height=400)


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
                                   ("p_calibrated", "Isotonic-calibrated on 2024 val", PRIMARY, "solid")):
        b = calibration_bins(y, preds[col].to_numpy(), n_bins)
        fig.add_trace(go.Scatter(
            x=b["mean_predicted"], y=b["observed"], mode="lines+markers", name=name,
            line=dict(color=color, dash=dash, width=2.4), marker=dict(size=8, color=color),
            customdata=b["n"],
            hovertemplate="predicted %{x:.1%}<br>observed %{y:.1%}<br>n = %{customdata}<extra>" + name + "</extra>",
        ))
    fig.update_xaxes(title_text="mean predicted risk (decile)", range=[0, 1], tickformat=".0%")
    fig.update_yaxes(title_text="observed severe-report rate", range=[0, 1], tickformat=".0%")
    return _layout(fig, "Predicted vs observed, by decile", height=400)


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
    fig.update_xaxes(title_text="Threshold probability", tickformat=".0%")
    fig.update_yaxes(title_text="net benefit", range=[-0.05, max(0.35, prev + 0.02)])
    return _layout(fig, "Net benefit of model-guided review", height=400)


def ablation_chart(modeling: Mapping[str, Any]) -> go.Figure:
    """Paired-bootstrap delta-AUROC (95% CI) for shortcut ablations and model upgrades."""
    ab = modeling["ablations"]
    spec = [
        ("reporter_geo_shortcut", "Adding reporter type and country<br><i>excluded as a reporting shortcut</i>", SLATE),
        ("protopathic_bias_anti_infective", "Adding anti-infectives<br><i>excluded for protopathic bias</i>", MUTED),
        ("primary_vs_lr_clinical_core", "LightGBM vs clinical LR", PRIMARY_LIGHT),
        ("primary_vs_drug_only", "LightGBM vs drug-only LR", PRIMARY),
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
    fig.update_xaxes(title_text="Δ AUROC (95% CI)")
    fig.update_yaxes(automargin=True, autorange="reversed")
    return _layout(fig, "What excluded shortcuts would add", height=340)


SENSITIVITY_LABELS = {
    "all_test": "All 2025 reports",
    "autoimmune_only": "No oncology context",
    "excluding_long_history": "No long history",
}
#: Short display names for subgroup levels, so every breakdown fits one fixed label column.
LEVEL_LABELS = {
    "F": "Female", "M": "Male", "Missing": "Not reported",
    "Consumer/non-HCP": "Consumer", "Other health professional": "Other professional",
}


def subgroup_table(modeling: Mapping[str, Any], dimension: str) -> pd.DataFrame:
    """Flat per-level metrics for a subgroup dimension or the sensitivity subsets."""
    if dimension == "sensitivity":
        rows = [{"level": SENSITIVITY_LABELS.get(k, k), **v["primary"]}
                for k, v in modeling["sensitivity_subsets"].items()]
    else:
        rows = [{"level": k.title() if dimension == "target_biologic" else LEVEL_LABELS.get(k, k), **v}
                for k, v in modeling["subgroups"][dimension].items()]
    df = pd.DataFrame(rows)
    cols = ["level", "n", "prevalence", "mean_predicted", "auroc", "auprc", "brier", "ece"]
    return df[[c for c in cols if c in df]]


#: Rows reserved by the subgroup chart: the largest breakdown (eight biologics), so every breakdown draws at one size.
SUBGROUP_ROWS = 8


def subgroup_chart(modeling: Mapping[str, Any], dimension: str, panel: str = "auroc") -> go.Figure:
    """One panel per chart, on shared rows: ``"auroc"`` (AUROC per subgroup) or ``"rates"`` (observed severe rate and
    mean predicted rate per subgroup). Each axis carries one measure.

    Both keep the height of the largest breakdown, with top-anchored rows and fixed margins, so switching the breakdown
    never changes the plot's geometry. Two separate charts stack on a phone instead of squeezing side by side.
    """
    df = subgroup_table(modeling, dimension)
    overall = modeling["models"]["lgbm_clinical_core"]["test_calibrated"]["auroc"]
    levels = [str(v) for v in df["level"]]
    fig = go.Figure()
    if panel == "auroc":
        fig.add_trace(go.Bar(
            y=levels, x=df["auroc"], name="AUROC", orientation="h", marker_color=FILL, width=0.56, showlegend=False,
            customdata=np.column_stack([df["n"], df["prevalence"], df["ece"]]),
            text=[f"{v:.2f}" if pd.notna(v) else "" for v in df["auroc"]], textposition="inside",
            insidetextanchor="end", textfont=dict(color=WHITE, size=11),
            hovertemplate="%{y}<br>AUROC %{x:.3f}<br>n = %{customdata[0]}<br>prevalence %{customdata[1]:.1%}"
                          "<br>ECE %{customdata[2]:.3f}<extra></extra>",
        ))
        fig.add_vline(x=overall, line=dict(color=NAVY, dash="dash", width=1))
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name=f"Overall AUROC {overall:.3f}",
                                 hoverinfo="skip", line=dict(color=NAVY, dash="dash", width=1)))
        fig.update_xaxes(range=[0, 1], tickformat=".1f", title_text="AUROC")
        title = "AUROC by subgroup"
    else:
        fig.add_trace(go.Scatter(y=levels, x=df["prevalence"], mode="markers", name="Observed severe rate",
                                 marker=dict(symbol="diamond", size=10, color=NAVY),
                                 hovertemplate="%{y}<br>observed %{x:.1%}<extra></extra>"))
        fig.add_trace(go.Scatter(y=levels, x=df["mean_predicted"], mode="markers", name="Mean predicted",
                                 marker=dict(symbol="line-ns-open", size=16, color=PRIMARY, line=dict(width=3)),
                                 hovertemplate="%{y}<br>predicted %{x:.1%}<extra></extra>"))
        fig.update_xaxes(range=[0, 0.8], tickformat=".0%", title_text="Severe rate")
        title = "Observed and predicted severe rate"
    # categories from the top, padded to the largest breakdown: fewer groups leave space below, never a resize
    fig.update_yaxes(automargin=False, categoryorder="array", categoryarray=levels, range=[SUBGROUP_ROWS - 0.5, -0.5])
    fig = _layout(fig, title, height=32 * SUBGROUP_ROWS + 200, margin=dict(l=124, r=24, t=48, b=12))
    fig.update_xaxes(automargin=False)
    fig.update_yaxes(automargin=False)  # _layout turns automargin on; the label column must stay fixed
    return fig


def global_shap(shap_rows: Sequence[Mapping[str, Any]], top_n: int = 15) -> go.Figure:
    """Mean |TreeSHAP| per clinical feature (one-hot groups merged), top ``top_n``."""
    df = pd.DataFrame(shap_rows).sort_values("mean_abs_shap", ascending=False).head(top_n).iloc[::-1]
    fig = go.Figure(go.Bar(
        x=df["mean_abs_shap"], y=df["label"], orientation="h", marker_color=FILL,
        customdata=np.column_stack([df["share"], df["mean_shap"]]),
        text=[f"{s:.0%}" for s in df["share"]], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}<br>mean |SHAP| %{x:.3f} log-odds<br>share %{customdata[0]:.1%}"
                      "<br>mean signed %{customdata[1]:+.3f}<extra></extra>",
    ))
    fig.update_xaxes(title_text="Mean |SHAP| (log-odds)")
    fig.update_yaxes(automargin=True)
    return _layout(fig, "What drives the score overall", height=max(380, 26 * len(df) + 90),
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
