#!/usr/bin/env python3
"""Compute PRR / ROR / IC disproportionality signals with FDA label cross-check.

    uv run python scripts/compute_signals.py

Writes ``data/processed/pv_signals.parquet``, ``reports/signals_metrics.json``
and ``reports/signals_summary.md``.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from biovigil.config import (
    DRUG_LABELS_PATH,
    FAERS_REACTIONS_PATH,
    FAERS_REPORTS_PATH,
    PROCESSED_DIR,
    REPORTS_DIR,
)
from biovigil.pharmacovigilance.report import build_metrics, render_markdown
from biovigil.pharmacovigilance.signals import LabelIndex, compute_all_signals

PV_SIGNALS_PATH = PROCESSED_DIR / "pv_signals.parquet"


def _default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, set):
        return sorted(o)
    return str(o)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reports-dir", default=str(REPORTS_DIR))
    ap.add_argument("--out", default=str(PV_SIGNALS_PATH))
    args = ap.parse_args(argv)
    for p in (FAERS_REPORTS_PATH, FAERS_REACTIONS_PATH, DRUG_LABELS_PATH):
        if not p.exists():
            print(f"Missing {p}; run scripts/fetch_data.py first.", file=sys.stderr)
            return 1
    reports = pd.read_parquet(FAERS_REPORTS_PATH)
    reactions = pd.read_parquet(FAERS_REACTIONS_PATH)
    labels = LabelIndex.from_path(DRUG_LABELS_PATH)
    assert reports["safetyreportid"].is_unique, "duplicate safetyreportid"

    sig = compute_all_signals(reports, reactions, labels)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    sig.to_parquet(out, index=False)

    m = build_metrics(sig, labels)
    m["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rd = Path(args.reports_dir); rd.mkdir(parents=True, exist_ok=True)
    (rd / "signals_metrics.json").write_text(json.dumps(m, indent=2, default=_default, ensure_ascii=False))
    (rd / "signals_summary.md").write_text(render_markdown(m))

    rec = m["boxed_warning_recovery"]
    print(f"[signals] {len(sig):,} (cohort, drug, PT) rows -> {out}")
    print(f"[signals] boxed warning concepts recovered: {sum(r['recovered'] for r in rec)}/{len(rec)}")
    for r in m["expected_signal_checks"]:
        best = r["pts"][0]["reaction_pt"] if r["pts"] else "-"
        print(f"  {r['drug']:<12} {r['check']:<42} strong={r['any_strong']!s:<5} best={best}")
    print(f"[signals] wrote {rd}/signals_summary.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
