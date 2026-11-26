#!/usr/bin/env python3
"""Generate the Milestone 1 EDA report from the processed dataset.

    uv run python scripts/run_eda.py

Writes ``reports/eda_summary.md`` and ``reports/eda_metrics.json``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from biovigil.config import (
    DRUG_LABELS_PATH,
    FAERS_REACTIONS_PATH,
    FAERS_REPORTS_PATH,
    MANIFEST_PATH,
    REPORTS_DIR,
)
from biovigil.eda import compute_metrics, render_markdown


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default=str(REPORTS_DIR), help="output directory (default: reports/)")
    args = ap.parse_args(argv)

    if not FAERS_REPORTS_PATH.exists():
        print(f"Missing {FAERS_REPORTS_PATH}; run scripts/fetch_data.py first.", file=sys.stderr)
        return 1
    reports = pd.read_parquet(FAERS_REPORTS_PATH)
    reactions = pd.read_parquet(FAERS_REACTIONS_PATH)
    manifest = json.loads(MANIFEST_PATH.read_text()) if MANIFEST_PATH.exists() else {}
    labels = json.loads(DRUG_LABELS_PATH.read_text()) if DRUG_LABELS_PATH.exists() else {}

    # Integrity checks the rest of the project relies on.
    assert reports["safetyreportid"].is_unique, "duplicate safetyreportid in faers_reports"
    assert set(reactions["safetyreportid"]) <= set(reports["safetyreportid"]), "orphan reaction rows"
    assert "reaction_pt" not in reports.columns, "reaction terms leaked into the triage table"

    metrics = compute_metrics(reports, reactions, manifest, labels)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "eda_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    (out / "eda_summary.md").write_text(render_markdown(metrics))
    d = metrics["dataset"]
    print(f"EDA written to {out}/eda_summary.md and {out}/eda_metrics.json")
    print(f"{d['n_reports']} reports, {d['n_reaction_rows']} reaction rows, "
          f"severe_outcome={metrics['outcome_rates_overall']['severe_outcome']}")
    for o in metrics["observations"]:
        print(" -", o)
    return 0


if __name__ == "__main__":
    sys.exit(main())
