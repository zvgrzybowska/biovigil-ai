"""Small HTML builders for the BioVigil AI app (no Streamlit import).

The risk ruler is the app's one signature element: a lab-report style
reference range that places the calibrated score of the current report on the
Low / Moderate / High bands, with the observed 2025 severe rate of each band as
the reference row. Everything here returns plain HTML strings so it can be
unit-tested; ``app.py`` renders them with ``st.markdown(..., unsafe_allow_html=True)``.
"""

from __future__ import annotations

from html import escape
from typing import Any, Iterable, Mapping

from biovigil.app.presets import ChecklistItem

TIERS: tuple[str, ...] = ("Low", "Moderate", "High")

#: What each tier means for the review queue.
TIER_ACTION: dict[str, str] = {
    "Low": "Routine review queue",
    "Moderate": "Prioritized pharmacist review",
    "High": "Expedited pharmacist review",
}

#: Plain-language headings for the checklist priority groups.
PRIORITY_HEADINGS: dict[str, str] = {
    "critical": "Resolve first",
    "important": "Check during this review",
    "routine": "Routine checks",
}


def pct(x: float, nd: int = 1) -> str:
    return f"{x * 100:.{nd}f}%"


def _tidy(text: str) -> str:
    """Escape and swap ASCII comparison operators for typographic ones."""
    return escape(text).replace("&gt;=", "≥").replace("&lt;=", "≤")


def risk_ruler(
    probability: float,
    low_moderate: float,
    moderate_high: float,
    tier: str,
    tier_stats: Mapping[str, Mapping[str, Any]],
) -> str:
    """Reference-range ruler for one calibrated severe-report probability."""
    p = min(max(float(probability), 0.0), 1.0)
    lm, mh = float(low_moderate), float(moderate_high)
    w_low, w_mod = lm * 100, (mh - lm) * 100
    # keep the marker label inside the ruler near either edge
    align = "start" if p < 0.12 else "end" if p > 0.88 else "mid"
    rows = "".join(
        f'<tr class="{t}{" on" if t == tier else ""}"><th scope="row"><span class="sw"></span>{t}</th>'
        f"<td>{pct(tier_stats[t]['observed_severe_rate'], 0)}</td>"
        f"<td>{int(tier_stats[t]['n']):,}</td></tr>"
        for t in TIERS
    )
    keys = "".join(
        f'<div class="{t}" style="{style}"><b>{t}</b><span>{rng}</span></div>'
        for t, style, rng in (("Low", f"width:{w_low:.2f}%", f"under {pct(lm)}"),
                              ("Moderate", f"width:{w_mod:.2f}%", f"from {pct(lm)}"),
                              ("High", "flex:1", f"from {pct(mh)}"))
    )
    return f"""
<section class="bv-risk {tier}" aria-label="Calibrated severe-report risk">
  <div class="bv-risk-read">
    <div class="bv-risk-value">{p * 100:.1f}<span>%</span></div>
    <div>
      <div class="bv-risk-tier">{tier} tier</div>
      <div class="bv-risk-action">{TIER_ACTION[tier]}</div>
    </div>
  </div>
  <div class="bv-ruler" role="img"
       aria-label="Score {pct(p)} on a 0 to 100% scale; Low below {pct(lm)}, High from {pct(mh)}">
    <div class="band Low" style="width:{w_low:.2f}%"></div>
    <div class="band Moderate" style="width:{w_mod:.2f}%"></div>
    <div class="band High"></div>
    <div class="bv-marker {align}" style="left:{p * 100:.2f}%"><span>This report</span></div>
  </div>
  <div class="bv-keys">{keys}</div>
  <table class="bv-ref">
    <caption>How each tier turned out on held-out 2025 reports</caption>
    <thead><tr><th scope="col">Tier</th><th scope="col">Severe outcome</th><th scope="col">Reports</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</section>"""


def boxed_warning(headline: str | None, points: Iterable[str], brand: str = "") -> str:
    """FDA package-insert style boxed warning: ruled box, serif label text."""
    if not headline:
        name = f" for {escape(brand)}" if brand else ""
        return f'<p class="bv-nobox">The current FDA label{name} has no boxed warning.</p>'
    items = "".join(f"<li>{_tidy(p)}</li>" for p in points)
    src = f'<p class="bv-box-src">{escape(brand)} prescribing information, via openFDA</p>' if brand else ""
    return (f'<div class="bv-box" role="note"><p class="bv-box-h">Boxed warning: {_tidy(headline)}</p>'
            f'{f"<ul>{items}</ul>" if items else ""}{src}</div>')


def checklist(items: Iterable[ChecklistItem], priorities: Iterable[str] = ("critical", "important")) -> str:
    """Checklist items grouped under plain-language priority headings."""
    items = list(items)
    out = []
    for pr in priorities:
        group = [it for it in items if it.priority == pr]
        if not group:
            continue
        lis = "".join(f'<li><p>{_tidy(it.text)}</p><p class="bv-src">{escape(it.source)}</p></li>' for it in group)
        out.append(f'<div class="bv-check {pr}"><h4>{PRIORITY_HEADINGS[pr]}</h4><ul>{lis}</ul></div>')
    return "".join(out)


def facts(rows: Iterable[tuple[str, str]]) -> str:
    """Definition list for the sidebar data summary."""
    body = "".join(f"<dt>{escape(k)}</dt><dd>{v}</dd>" for k, v in rows)
    return f'<dl class="bv-facts">{body}</dl>'
