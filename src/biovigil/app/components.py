"""HTML builders for the BioVigil AI app (no Streamlit import, so they are unit-testable).

Each function returns a string the views render with ``st.markdown(..., unsafe_allow_html=True)``.
The result panel is the page's one dominant element: the review tier, the model estimate with its
observed 2025 comparison, and the tier scale that places the estimate against the two cutoffs.
"""

from __future__ import annotations

import math
from html import escape
from typing import Any, Iterable, Mapping, Sequence

from biovigil.app.icons import svg
from biovigil.app.triage_report import TIER_ACTION, odds_text

TIERS: tuple[str, ...] = ("Low", "Moderate", "High")

#: Raw-odds multiplier at which a factor bar fills its half of the axis (×0.25 to ×4). Fixed, so bars compare across
#: reports; the scale's ends are labelled, and an effect beyond them is marked rather than silently capped.
FACTOR_SCALE_ODDS = 4.0


def pct(x: float, nd: int = 1) -> str:
    return f"{x * 100:.{nd}f}%"


def _tidy(text: str) -> str:
    """Escape and swap ASCII comparison operators for typographic ones."""
    return escape(text).replace("&gt;=", "≥").replace("&lt;=", "≤")


def plain(text: str) -> str:
    return text.replace(">=", "≥").replace("<=", "≤")


def score_digits(p: float, low_moderate: float, moderate_high: float) -> int:
    """Decimals needed so the estimate and the nearest cutoff never print as the same number.

    Whole percent far from a cutoff; near one, one or two decimals, and more (up to four) until the two differ in
    print, so a Moderate estimate can never read the same as "High, from" its cutoff.
    """
    gap = min(abs(p - low_moderate), abs(p - moderate_high))
    nd = 2 if gap < 0.0006 else 1 if gap < 0.01 else 0
    cut = low_moderate if abs(p - low_moderate) <= abs(p - moderate_high) else moderate_high
    while nd < 4 and p != cut and f"{p * 100:.{nd}f}" == f"{cut * 100:.{nd}f}":
        nd += 1
    return nd


def score_text(p: float, low_moderate: float, moderate_high: float) -> str:
    """The estimate in percent, as precise as it must be never to contradict its tier (see :func:`score_digits`).

    An estimate a hair below a cutoff that still prints like it at four decimals is rounded down, so it always reads
    below the cutoff that its tier is below.
    """
    import math

    nd = score_digits(p, low_moderate, moderate_high)
    text = f"{p * 100:.{nd}f}"
    for cut in (low_moderate, moderate_high):
        if p < cut and text == f"{cut * 100:.{nd}f}":
            step = 10 ** nd
            text = f"{math.floor(p * 100 * step) / step:.{nd}f}"
    return text


def stable(text: str, longest: str) -> str:
    """Text that keeps the height of its longest variant, so a change of case never moves what is below it.

    Both copies share one grid cell; the longest one is invisible and only sets the size.
    """
    return (f'<span class="bv-stack"><span>{text}</span>'
            f'<span class="bv-ghost" aria-hidden="true">{longest}</span></span>')


# The two distinctions a reader needs at the number itself: it is about the report, not the patient's course,
# and the comparison group pools all eight biologics.
_READ = ("Model estimate <b class=\"bv-est\">{val}%</b> that this report describes a severe outcome "
         "(hospitalisation, a life-threatening event or death). It describes the report, not the patient's "
         "prognosis. In the 2025 test sample, <b>{per_100} in 100</b> reports with similar scores were severe (all "
         "eight biologics pooled), as were {rate} of all {tier}-tier reports.{note}")
_READ_LONGEST = _READ.format(val="100.00", per_100=100, rate="100.0%", tier="Moderate",
                             note=" A Low tier still needs routine review.")


def strength_word(logodds: float) -> str:
    a = abs(float(logodds))
    return "strong" if a >= 0.35 else "moderate" if a >= 0.15 else "slight"


# ---------------------------------------------------------------------------
# Top bar
# ---------------------------------------------------------------------------


def steps(details_done: bool, tier: str | None, checks_done: int, checks_total: int) -> str:
    """The three-step flow as live progress: details entered, tier read, checklist worked."""

    def item(n: int, label: str, state: str, hint: str) -> str:
        mark = svg("check", 12) if state == "done" else str(n)
        word = {"done": "done", "now": "current step", "todo": "not started"}[state]
        return (f'<li class="{state}" title="{escape(hint)}"><i aria-hidden="true">{mark}</i>'
                f'<span>{label}</span><span class="bv-sr">, {word}</span></li>')

    ready = details_done and tier is not None
    all_done = ready and checks_total > 0 and checks_done >= checks_total
    s1 = "done" if details_done else "now"
    s2 = "done" if ready else "todo"
    s3 = "done" if all_done else "now" if ready else "todo"
    tier_label = f'<b class="{tier}">{tier}</b> tier' if ready else "Tier"
    check_label = (f"Checklist <b>{checks_done}/{checks_total}</b>" if ready and checks_total else "Checklist")
    return ('<ol class="bv-steps" aria-label="Progress on this report">'
            + item(1, "Details", s1, "Describe the report: enter only what the report says.")
            + item(2, tier_label, s2, "Read the review tier and how reports like it turned out in 2025.")
            + item(3, check_label, s3, "Work the label checklist, then export the triage report.")
            + "</ol>")


# ---------------------------------------------------------------------------
# Report head and states
# ---------------------------------------------------------------------------


def report_head(title: str, tag: str, narrative: str) -> str:
    chip = f'<span class="bv-tag">{escape(tag)}</span>' if tag and tag != title else ""
    return (f'<header class="bv-rh"><div class="bv-rh-t" role="heading" aria-level="2" id="bv-report-head">'
            f'{escape(title)}<span class="bv-sr"> triage report</span>{chip}</div>'
            f'<p title="{escape(narrative)}">{escape(narrative)}</p></header>')


def empty_state(missing: Sequence[str]) -> str:
    """A new report that cannot be scored yet: say what is needed and what happens next."""
    need = "".join(f"<li>{escape(m)}</li>" for m in missing)
    return (
        '<section class="bv-empty" role="status"><div class="bv-empty-h" role="heading" aria-level="3">'
        "Enter the report details to see its review tier</div>"
        "<p>The result appears here as soon as the required details are in. Age, sex and weight can stay empty: "
        "the model was trained on reports where they are often missing.</p>"
        f'<p class="bv-empty-need">Still needed</p><ul>{need}</ul>'
        '<ol class="bv-empty-steps">'
        "<li><b>Describe the report.</b> Enter only what the report says; nothing is assumed for you.</li>"
        "<li><b>Read the tier.</b> A review tier, the model estimate and how reports like it turned out in 2025.</li>"
        "<li><b>Act on it.</b> Work the label checklist, then export the triage report.</li>"
        "</ol></section>"
    )


def blocked_state(message: str, title: str = "The drug count needs a second look") -> str:
    """The form contradicts itself or holds an entry out of range: name the problem and the way out."""
    after = ("The result returns as soon as the count and the ticked classes agree."
             if title == "The drug count needs a second look" else "The result returns as soon as the entry is corrected.")
    return (f'<section class="bv-empty blocked" role="alert"><div class="bv-empty-h" role="heading" aria-level="3">'
            f'{svg("triangle-alert", 18)}{escape(title)}</div><p id="bv-field-error">{escape(message)}</p>'
            f"<p>{after}</p></section>")


def error_state(title: str, message: str) -> str:
    return (f'<section class="bv-empty blocked" role="alert"><div class="bv-empty-h" role="heading" aria-level="3">'
            f'{svg("triangle-alert", 18)}{escape(title)}</div><p>{escape(message)}</p></section>')


# ---------------------------------------------------------------------------
# Result panel
# ---------------------------------------------------------------------------


def _drivers(factors: Sequence[Mapping[str, Any]], n: int = 3) -> str:
    chips = []
    for f in list(factors)[:n]:
        up = f["direction"] == "up"
        verb = "Raises" if up else "Lowers"
        chips.append(f'<li class="{"up" if up else "down"}" title="{verb} the estimate: {escape(f["phrase"])}">'
                     f'{svg("arrow-up" if up else "arrow-down", 14)}<span class="bv-sr">{verb}: </span>'
                     f'<span class="t">{escape(f.get("short") or f["phrase"])}</span></li>')
    return ('<ul class="bv-drivers" aria-label="Largest factors behind the estimate">'
            f'<li class="lead" aria-hidden="true">Largest factors</li>{"".join(chips)}</ul>')


def result_panel(ctx: Any, low_moderate: float, moderate_high: float, factors: Sequence[Mapping[str, Any]] = (),
                 previous: float | None = None, phase: int = 0, enter: bool = True) -> str:
    """The decision first: review tier and queue, the estimate with its observed comparison, the tier scale.

    ``ctx`` is a :class:`biovigil.app.triage_report.ScoreContext`. ``previous`` is the estimate shown before the
    last edit of the same report; the marker then travels from there to the new estimate.
    """
    p = min(max(float(ctx.probability), 0.0), 1.0)
    lm, mh = float(low_moderate), float(moderate_high)
    # Streamlit keeps the same element across reruns, and a CSS animation only replays when its name changes:
    # ``phase`` alternates between two identical animations so every edit travels, not only the first
    moved = previous is not None and abs(float(previous) - p) > 1e-6
    prev = min(max(float(previous), 0.0), 1.0) if moved else p
    val = score_text(p, lm, mh)
    knd = max(1, score_digits(p, lm, mh))  # the cutoffs are printed exactly as precisely as the estimate
    align = "start" if p < 0.06 else "end" if p > 0.94 else "mid"
    low_note = (" A Low tier still needs routine review." if ctx.tier == "Low" else "")
    read = _READ.format(val=val, per_100=ctx.per_100, rate=pct(ctx.tier_rate), tier=ctx.tier, note=low_note)
    return f"""
<section class="bv-result {ctx.tier}" id="bv-result" aria-label="Triage result for this report">
  <p class="bv-sr" role="status">{ctx.tier} tier, {escape(TIER_ACTION[ctx.tier])}. Model estimate {val}%.</p>
  <div class="bv-tier" role="heading" aria-level="3">{ctx.tier} tier<span class="bv-action">{escape(TIER_ACTION[ctx.tier])}</span></div>
  <p class="bv-read">{stable(read, _READ_LONGEST)}</p>
  <div class="bv-ruler" role="img"
       aria-label="Estimate {val}% on a 0 to 100% scale. Low below {pct(lm, knd)}, Moderate from {pct(lm, knd)}, High from {pct(mh, knd)}.">
    <div class="bv-track"><i class="Low" style="width:{lm * 100:.2f}%"></i><i class="Moderate" style="width:{(mh - lm) * 100:.2f}%"></i><i class="High"></i></div>
    <div class="bv-mv{f' moved m{phase % 2}' if moved and enter else ''}" style="--from:{prev * 100:.2f}%;--to:{p * 100:.2f}%"><span class="bv-pin {align}"><b>{val}%</b></span></div>
  </div>
  <ul class="bv-keys" aria-hidden="true">
    <li class="Low"><i></i>Low, below {pct(lm, knd)}</li>
    <li class="Moderate"><i></i>Moderate, from {pct(lm, knd)}</li>
    <li class="High"><i></i>High, from {pct(mh, knd)}</li>
  </ul>
  {_drivers(factors)}
</section>"""


def mobile_jump(tier: str, value: str) -> str:
    """Phone only: the result is below the form, so a fixed bar names it and jumps to it."""
    # lands on the report heading (drug name and summary first), clear of the sticky top bar
    # the figure is never shown bare: it says what it estimates
    return (f'<a class="bv-jump {tier}" href="#bv-report-head" target="_self"><span class="bv-jump-t"><b>{tier} tier</b>'
            f"<em>View result</em></span><span class=\"bv-jump-s\">{value}% chance this report describes a severe "
            "outcome</span></a>")


# ---------------------------------------------------------------------------
# Checklist
# ---------------------------------------------------------------------------


def dailymed_url(set_id: str | None) -> str | None:
    return f"https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={escape(set_id)}" if set_id else None


def boxed_warning(headline: str | None, points: Iterable[str], brand: str = "", set_id: str | None = None) -> str:
    """The FDA boxed warning as the label states it, linked to the full label on DailyMed."""
    url = dailymed_url(set_id)
    link = (f' <a href="{url}" target="_blank" rel="noopener">Full label on DailyMed{svg("external-link", 12)}</a>'
            if url else "")
    if not headline:
        name = f" for {escape(brand)}" if brand else ""
        return f'<p class="bv-nobox">The current FDA label{name} has no boxed warning.{link}</p>'
    items = "".join(f"<li>{_tidy(p)}</li>" for p in points)
    src = f'<p class="bv-box-src">{escape(brand)} prescribing information, via openFDA.{link}</p>' if brand else ""
    return (f'<div class="bv-box" role="note"><p class="bv-box-h">{svg("triangle-alert", 16)}'
            f'<span>Boxed warning: {_tidy(headline)}</span></p>{f"<ul>{items}</ul>" if items else ""}{src}</div>')


def checklist_group(title: str, done: int, total: int) -> str:
    return (f'<div class="bv-group" role="heading" aria-level="4">{escape(title)}'
            f'<span class="bv-count">{done} of {total} done</span></div>')


# ---------------------------------------------------------------------------
# Why this score
# ---------------------------------------------------------------------------


def factor_list(factors: Iterable[Mapping[str, Any]]) -> str:
    """Bars on one fixed scale for the facts that pushed the model score up (right) or down (left)."""
    full = math.log(FACTOR_SCALE_ODDS)
    rows = []
    for f in factors:
        raw = abs(float(f["logodds"])) / full
        w = min(raw, 1.0)
        d = f["direction"]
        verb = "raises" if d == "up" else "lowers"
        # both halves are always drawn and scaled from the centre line, so an edit animates every bar from its old
        # length to the new one, and a fact that changes direction shrinks on one side as it grows on the other
        up, down = (w, 0.0) if d == "up" else (0.0, w)
        rows.append(
            f'<li><span class="ph" title="{escape(f["phrase"])}">{escape(f["phrase"])}</span>'
            f'<span class="bv-axis{" over-" + d if raw > 1 else ""}" aria-hidden="true">'
            f'<i class="down" style="--w:{down:.3f}"></i>'
            f'<i class="up" style="--w:{up:.3f}"></i></span>'
            f'<span class="ef {d}">{strength_word(f["logodds"]).capitalize()}, {verb}</span>'
            f'<span class="od">{odds_text(f["odds"])}</span></li>'
        )
    key = ('<li class="key" aria-hidden="true"><span class="ph">Fact on this report</span>'
           '<span class="scale"><span>×0.25</span><span>lowers · raises</span><span>×4</span></span>'
           '<span class="ef">Effect</span><span class="od">Raw odds</span></li>')
    return f'<ul class="bv-factors" aria-label="Facts that pushed the model score up or down">{key}{"".join(rows)}</ul>'


# ---------------------------------------------------------------------------
# 2025 evidence
# ---------------------------------------------------------------------------


def evidence_table(ctx: Any, drug_name: str = "") -> str:
    """How reports like this one turned out in the 2025 test sample: one row per reference group."""
    lo, hi = ctx.observed_ci
    drug = escape(drug_name.title()) if drug_name else "this biologic"
    band = (f"scored {pct(ctx.score_low)}" if abs(ctx.score_high - ctx.score_low) < 5e-4
            else f"scored {pct(ctx.score_low)} to {pct(ctx.score_high)}")
    rows = [
        ("Reports with similar scores",
         # the note's length follows the score band and the drug: it keeps the height of its longest form
         stable(f"Same tier, {band}; {ctx.n_similar_same_drug} of them {drug}. 95% CI {pct(lo)} to {pct(hi)}.",
                "Same tier, scored 100.0% to 100.0%; 9,999 of them Secukinumab. 95% CI 100.0% to 100.0%."),
         pct(ctx.observed_similar), f"{ctx.severe_similar:,} of {ctx.n_similar:,}"),
        (f"All {ctx.tier}-tier reports", "What this review queue held in 2025.",
         pct(ctx.tier_rate), f"{int(round(ctx.tier_rate * ctx.tier_n)):,} of {ctx.tier_n:,}"),
        (f"All {drug} reports", "Whatever tier they were given.",
         pct(ctx.drug_rate), f"{int(round(ctx.drug_rate * ctx.drug_n)):,} of {ctx.drug_n:,}"),
        ("All 2025 reports", "Sampled by drug and quarter (up to 200 per query, before deduplication).",
         pct(ctx.prevalence), f"{int(round(ctx.prevalence * ctx.n_test)):,} of {ctx.n_test:,}"),
    ]
    body = "".join(f'<tr><th scope="row">{name}<small>{note}</small></th><td class="num">{rate}</td>'
                   f'<td class="num">{n}</td></tr>' for name, note, rate, n in rows)
    # fixed column widths: a longer note wraps inside its column and never pushes the figures sideways
    return ('<table class="bv-table bv-fixed"><colgroup><col><col class="c-rate"><col class="c-n"></colgroup>'
            '<thead><tr><th scope="col">Reference group, 2025 test sample</th>'
            '<th scope="col" class="num">Severe</th><th scope="col" class="num">Reports</th></tr></thead>'
            f"<tbody>{body}</tbody></table>")


def figure_table(items: Iterable[tuple[str, str, str]], head: str = "Measure, 2025 test sample") -> str:
    """Reference figures as hairline rows, each with its comparison in line: (label, value, compared with what)."""
    body = "".join(f'<tr><th scope="row">{escape(lbl)}<small>{cmp}</small></th><td>{escape(val)}</td></tr>'
                   for lbl, val, cmp in items)
    return (f'<table class="bv-table"><thead><tr><th scope="col">{escape(head)}</th><th scope="col">Value</th></tr>'
            f"</thead><tbody>{body}</tbody></table>")


def data_table(columns: Sequence[str], rows: Iterable[Sequence[Any]], numeric: Sequence[bool] = (),
               caption: str | None = None, widths: Sequence[str | None] = ()) -> str:
    """A plain hairline table for reference data: first column reads as the row name, numbers align right.

    Every cell is escaped and must already be formatted as text, so a table never shows locale-dependent decimals.
    ``widths`` fixes column widths (CSS lengths, ``None`` for the flexible column), so the columns hold their place
    whatever the rows contain. The table sits in its own labelled region that scrolls sideways on a narrow screen,
    so the page itself never grows wider than the viewport.
    """
    num = list(numeric) or [i > 0 for i in range(len(columns))]
    al = ["num" if n else "txt" for n in num]
    head = "".join(f'<th scope="col" class="{a}">{escape(c)}</th>' for c, a in zip(columns, al))
    body = "".join(
        "<tr>" + "".join((f'<th scope="row" class="{al[i]}">{escape(str(v))}</th>' if i == 0
                          else f'<td class="{al[i]}">{escape(str(v))}</td>') for i, v in enumerate(r)) + "</tr>"
        for r in rows)
    cap = f'<caption class="bv-sr">{escape(caption)}</caption>' if caption else ""
    cols = ("<colgroup>" + "".join(f'<col style="width:{w}">' if w else "<col>" for w in widths) + "</colgroup>"
            if widths else "")
    fixed = " bv-fixed" if widths else ""
    label = escape(caption or "Table")
    return (f'<div class="bv-scroll" role="region" aria-label="{label}" tabindex="0">'
            f'<table class="bv-table bv-data{fixed}">{cap}{cols}<thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
            "</table></div>")
