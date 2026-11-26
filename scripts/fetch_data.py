#!/usr/bin/env python3
"""Fetch the BioVigil AI cohort from openFDA and build the processed dataset.

Examples
--------
    uv run python scripts/fetch_data.py --per-quarter-limit 200
    uv run python scripts/fetch_data.py --years 2024-2025 --drugs RITUXIMAB
    uv run python scripts/fetch_data.py --force-refresh

The run is resumable: slices already cached in ``data/raw/`` are reused
unless ``--force-refresh`` is given.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone

from biovigil.config import (
    COHORT,
    DEFAULT_BLOCKS_PER_SLICE,
    DEFAULT_MIN_INTERVAL_S,
    DEFAULT_PER_QUARTER_LIMIT,
    DEFAULT_YEARS,
    FETCH_LOG_PATH,
    MAX_PER_REQUEST_LIMIT,
)
from biovigil.data.openfda import OpenFDAClient, faers_search_query, fetch_drug_labels, fetch_faers_cohort
from biovigil.data.preprocess import run_preprocessing


def parse_years(text: str) -> list[int]:
    """Accept "2021-2025", "2021,2023" or a mix like "2021-2022,2025"."""
    years: set[int] = set()
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
            years.update(range(min(a, b), max(a, b) + 1))
        elif part:
            years.add(int(part))
    return sorted(years)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-quarter-limit", type=int, default=DEFAULT_PER_QUARTER_LIMIT,
                    help=f"reports per drug-quarter slice (1..{MAX_PER_REQUEST_LIMIT}, default %(default)s)")
    ap.add_argument("--years", type=parse_years, default=list(DEFAULT_YEARS),
                    help='years to fetch, e.g. "2021-2025" (default) or "2024,2025"')
    ap.add_argument("--drugs", type=lambda s: [d.strip().upper() for d in s.split(",") if d.strip()],
                    default=list(COHORT), help="comma-separated subset of the cohort (default: all 8)")
    ap.add_argument("--force-refresh", action="store_true", help="ignore the raw cache and re-download")
    ap.add_argument("--min-interval", type=float, default=DEFAULT_MIN_INTERVAL_S,
                    help="seconds between API requests (default %(default)s => <= ~34 req/min)")
    ap.add_argument("--blocks-per-slice", type=int, default=DEFAULT_BLOCKS_PER_SLICE,
                    help="evenly spaced blocks per drug-quarter (default %(default)s; 1 = first N reports)")
    ap.add_argument("--skip-labels", action="store_true", help="do not fetch SPL drug labels")
    args = ap.parse_args(argv)

    unknown = [d for d in args.drugs if d not in COHORT]
    if unknown:
        ap.error(f"unknown drug(s) {unknown}; cohort is {list(COHORT)}")
    if not 1 <= args.per_quarter_limit <= MAX_PER_REQUEST_LIMIT:
        ap.error(f"--per-quarter-limit must be within 1..{MAX_PER_REQUEST_LIMIT}")

    n_slices = len(args.drugs) * len(args.years) * 4
    print(f"BioVigil AI fetch: {len(args.drugs)} drugs x {len(args.years)} years x 4 quarters = "
          f"{n_slices} slices, limit {args.per_quarter_limit}/slice in {args.blocks_per_slice} blocks, "
          f">= {args.min_interval}s between requests")
    t0 = time.monotonic()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with OpenFDAClient(min_interval=args.min_interval, log=print) as client:
        slices = fetch_faers_cohort(client, args.drugs, args.years, args.per_quarter_limit,
                                    force_refresh=args.force_refresh, blocks_per_slice=args.blocks_per_slice)
        labels = None if args.skip_labels else fetch_drug_labels(client, args.drugs, force_refresh=args.force_refresh)
        n_requests, n_retries = client.n_requests, client.n_retries

    last_updated = sorted({s.openfda_last_updated for s in slices if s.openfda_last_updated})
    FETCH_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    FETCH_LOG_PATH.write_text(json.dumps({
        "fetched_at": started,
        "openfda_last_updated": last_updated[-1] if last_updated else None,
        "n_api_requests": n_requests,
        "n_retries": n_retries,
        "query_template": faers_search_query(args.drugs[0], "YYYYMMDD", "YYYYMMDD"),
        "per_quarter_limit": args.per_quarter_limit,
        "blocks_per_slice": args.blocks_per_slice,
        "sampling": "deterministic systematic block sampling across each quarter's ascending-date result list",
        "slices": [asdict(s) for s in slices],
    }, indent=2))
    print(f"Fetch finished in {time.monotonic() - t0:.0f}s ({n_requests} API requests, {n_retries} retries)")

    if labels is None:  # keep previously processed labels if they exist
        from biovigil.config import DRUG_LABELS_PATH
        labels = json.loads(DRUG_LABELS_PATH.read_text()) if DRUG_LABELS_PATH.exists() else None
    manifest = run_preprocessing(args.drugs, args.years, args.per_quarter_limit, labels=labels)
    rc = manifest["row_counts"]
    print(f"Processed: {rc['faers_reports']} unique reports, {rc['faers_reactions']} reaction rows, "
          f"{rc['drug_labels']} labels; severe_outcome prevalence {manifest['severe_outcome_prevalence']}")
    print(f"Dedup: {manifest['dedup']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
