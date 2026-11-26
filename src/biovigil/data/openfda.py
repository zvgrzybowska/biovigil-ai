"""Resilient, polite openFDA client and cohort fetchers (FAERS + SPL labels).

Design notes
------------
* No API key is used. openFDA allows ~240 requests/min and 1,000 requests/day
  per IP without a key; we throttle to one request every ``min_interval``
  seconds (default 1.75 s, i.e. <= ~34 req/min) to stay well inside limits.
* 429 and 5xx responses (and network errors) are retried with exponential
  backoff + jitter, honouring ``Retry-After`` when present.
* A 404 with ``NOT_FOUND`` is openFDA's way of saying "zero matches" and is
  treated as an empty result, not an error.
* FAERS is fetched as stratified slices (drug x calendar quarter). Each slice
  is cached as gzip JSON under ``data/raw/faers/<DRUG>/<YEAR>Q<q>.json.gz`` so
  an interrupted run resumes where it stopped.
* openFDA returns matches in ascending ``receivedate`` order, so taking the
  first N results of a quarter would only cover its first few days. Each
  slice is therefore drawn as ``blocks_per_slice`` contiguous blocks at evenly
  spaced offsets (0, 1/k, 2/k, ... of the slice's total) - deterministic
  systematic sampling that spreads reports across the whole quarter.
* Raw FAERS records are slimmed before caching: the very large openFDA
  ``product_ndc``/``rxcui``/``spl_id`` arrays are dropped, while every FAERS
  field and the harmonized ``generic_name``/``brand_name``/``route``/
  ``pharm_class_epc``/``substance_name`` are kept.
"""

from __future__ import annotations

import gzip
import json
import random
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from biovigil import __version__
from biovigil.config import (
    BIOLOGICS,
    DEFAULT_MIN_INTERVAL_S,
    DEFAULT_BLOCKS_PER_SLICE,
    DEFAULT_PER_QUARTER_LIMIT,
    MAX_PER_REQUEST_LIMIT,
    MAX_SKIP,
    OPENFDA_EVENT_URL,
    OPENFDA_LABEL_URL,
    RAW_FAERS_DIR,
    RAW_LABELS_DIR,
)

USER_AGENT = f"biovigil-ai/{__version__} (open-source pharmacovigilance research client)"
RETRY_STATUS = {429, 500, 502, 503, 504}
OPENFDA_KEEP_FIELDS = ("generic_name", "brand_name", "route", "pharm_class_epc", "substance_name")

Logger = Callable[[str], None]


class OpenFDAError(RuntimeError):
    """Raised when openFDA keeps failing after all retries."""


# ---------------------------------------------------------------------------
# Low-level client
# ---------------------------------------------------------------------------


class OpenFDAClient:
    """Small synchronous openFDA client with throttling and retries."""

    def __init__(
        self,
        min_interval: float = DEFAULT_MIN_INTERVAL_S,
        max_retries: int = 6,
        backoff_base: float = 2.0,
        timeout: float = 90.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        log: Logger | None = None,
    ) -> None:
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._sleep = sleep
        self._last_request = 0.0
        self._log = log or (lambda msg: None)
        self.n_requests = 0
        self.n_retries = 0
        self._client = httpx.Client(
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            transport=transport,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> OpenFDAClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _throttle(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last_request)
        if wait > 0:
            self._sleep(wait)
        self._last_request = time.monotonic()

    def get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        """GET a JSON payload. Returns ``{"meta": None, "results": []}`` on NOT_FOUND."""
        last_error: str = ""
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self.n_requests += 1
            try:
                resp = self._client.get(url, params=params)
            except httpx.TransportError as exc:  # network hiccup, timeout, reset
                last_error = f"{type(exc).__name__}: {exc}"
                retry_after = None
            else:
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code == 404:
                    try:
                        code = resp.json().get("error", {}).get("code")
                    except ValueError:
                        code = None
                    if code == "NOT_FOUND":
                        return {"meta": None, "results": []}
                if resp.status_code not in RETRY_STATUS:
                    raise OpenFDAError(f"HTTP {resp.status_code} for {url} {params}: {resp.text[:300]}")
                last_error = f"HTTP {resp.status_code}"
                retry_after = resp.headers.get("Retry-After")
            if attempt == self.max_retries:
                break
            delay = self.backoff_base * (2**attempt) + random.uniform(0, 1)
            if retry_after:
                try:
                    delay = max(delay, float(retry_after))
                except ValueError:
                    pass
            self.n_retries += 1
            self._log(f"    retry {attempt + 1}/{self.max_retries} after {last_error}; sleeping {delay:.1f}s")
            self._sleep(delay)
        raise OpenFDAError(f"openFDA request failed after {self.max_retries} retries: {last_error}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def quarter_bounds(year: int, quarter: int) -> tuple[str, str]:
    """Return inclusive ``YYYYMMDD`` bounds of a calendar quarter."""
    if quarter not in (1, 2, 3, 4):
        raise ValueError(f"quarter must be 1..4, got {quarter}")
    start = date(year, 3 * (quarter - 1) + 1, 1)
    end_month = 3 * quarter
    end = date(year + (end_month == 12), (end_month % 12) + 1, 1)
    last = date.fromordinal(end.toordinal() - 1)
    return start.strftime("%Y%m%d"), last.strftime("%Y%m%d")


def faers_search_query(drug: str, start: str, end: str) -> str:
    """Build the FAERS ``search`` expression for one drug x date-range slice.

    The bare generic name and all FDA biosimilar suffixed names are OR-ed
    because openFDA's harmonized ``generic_name`` for a biosimilar-only report
    may not contain the bare name (e.g. INFLECTRA -> ``INFLIXIMAB-DYYB`` only).
    """
    names = BIOLOGICS[drug].faers_generic_names
    name_clause = " OR ".join(f'patient.drug.openfda.generic_name.exact:"{n}"' for n in names)
    return f"({name_clause}) AND receivedate:[{start} TO {end}]"


def slim_report(report: dict[str, Any]) -> dict[str, Any]:
    """Drop bulky openFDA identifier arrays from each drug entry (in place copy)."""
    rep = dict(report)
    patient = dict(rep.get("patient") or {})
    drugs = []
    for d in patient.get("drug") or []:
        d = dict(d)
        ofda = d.get("openfda")
        if isinstance(ofda, dict):
            d["openfda"] = {k: ofda[k] for k in OPENFDA_KEEP_FIELDS if k in ofda}
        drugs.append(d)
    patient["drug"] = drugs
    rep["patient"] = patient
    return rep


def _write_gz_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    tmp.replace(path)  # atomic: a crash never leaves a half-written slice


def read_gz_json(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def slice_path(raw_dir: Path, drug: str, year: int, quarter: int) -> Path:
    return raw_dir / drug / f"{year}Q{quarter}.json.gz"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# FAERS stratified fetcher
# ---------------------------------------------------------------------------


@dataclass
class SliceResult:
    drug: str
    year: int
    quarter: int
    path: str
    total_available: int
    n_fetched: int
    from_cache: bool
    openfda_last_updated: str | None


def block_plan(total: int, limit: int, blocks: int) -> list[tuple[int, int]]:
    """Return ``[(skip, size), ...]`` for systematic block sampling.

    Block ``k`` starts at ``k * total / blocks`` (clamped to openFDA's maximum
    ``skip``) and blocks never overlap. If the slice holds <= ``limit``
    reports, everything is fetched.
    """
    if total <= 0:
        return []
    if total <= limit:
        return [(s, min(MAX_PER_REQUEST_LIMIT, total - s)) for s in range(0, total, MAX_PER_REQUEST_LIMIT)]
    blocks = max(1, min(blocks, limit))
    sizes = [limit // blocks + (1 if k < limit % blocks else 0) for k in range(blocks)]
    plan, prev_end = [], 0
    for k, size in enumerate(sizes):
        skip = max(k * total // blocks, prev_end)
        skip = min(skip, MAX_SKIP - size, total - size)
        if skip < prev_end:  # cannot place a non-overlapping block any more
            break
        plan.append((skip, size))
        prev_end = skip + size
    return plan


def fetch_faers_slice(
    client: OpenFDAClient,
    drug: str,
    year: int,
    quarter: int,
    limit: int,
    raw_dir: Path = RAW_FAERS_DIR,
    force_refresh: bool = False,
    blocks_per_slice: int = DEFAULT_BLOCKS_PER_SLICE,
) -> SliceResult:
    """Fetch (or load from cache) ``limit`` reports for one drug-quarter."""
    path = slice_path(raw_dir, drug, year, quarter)
    sampling = f"systematic_blocks_{blocks_per_slice}"
    if path.exists() and not force_refresh:
        cached = read_gz_json(path)
        sl = cached["slice"]
        # Reuse only a cache drawn with the same design (sampling scheme and
        # limit), or one that already holds every report of the slice.
        complete = len(cached["results"]) >= sl["total_available"]
        if complete or (sl.get("sampling") == sampling and sl["limit"] == limit):
            return SliceResult(drug, year, quarter, str(path), sl["total_available"],
                               min(len(cached["results"]), limit), True, sl.get("openfda_last_updated"))

    start, end = quarter_bounds(year, quarter)
    search = faers_search_query(drug, start, end)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    def get_block(skip: int, size: int) -> dict[str, Any]:
        payload = client.get(OPENFDA_EVENT_URL, {"search": search, "limit": size, "skip": skip})
        for r in payload.get("results") or []:
            rid = str(r.get("safetyreportid"))
            if rid not in seen:  # guard against index shifts between requests
                seen.add(rid)
                results.append(slim_report(r))
        return payload.get("meta") or {}

    # The first block (offset 0) also tells us the slice total.
    first_size = max(1, limit // max(1, blocks_per_slice) + (1 if limit % max(1, blocks_per_slice) else 0))
    first_size = min(first_size, MAX_PER_REQUEST_LIMIT)
    meta = get_block(0, first_size)
    total = int((meta.get("results") or {}).get("total", 0) or 0)
    last_updated = meta.get("last_updated")
    offsets = []
    for skip, size in block_plan(total, limit, blocks_per_slice):
        if skip == 0:  # already fetched; extend it if the plan wants more
            if size > first_size:
                offsets.append((first_size, size - first_size))
            continue
        offsets.append((skip, size))
    for skip, size in offsets:
        get_block(skip, size)

    _write_gz_json(path, {
        "slice": {
            "drug": drug, "year": year, "quarter": quarter, "start": start, "end": end,
            "search": search, "limit": limit, "sampling": sampling,
            "blocks": block_plan(total, limit, blocks_per_slice), "total_available": total,
            "n_results": len(results), "fetched_at": _now(), "openfda_last_updated": last_updated,
        },
        "results": results,
    })
    return SliceResult(drug, year, quarter, str(path), total, len(results), False, last_updated)


def fetch_faers_cohort(
    client: OpenFDAClient,
    drugs: Iterable[str],
    years: Iterable[int],
    per_quarter_limit: int = DEFAULT_PER_QUARTER_LIMIT,
    raw_dir: Path = RAW_FAERS_DIR,
    force_refresh: bool = False,
    log: Logger = print,
    blocks_per_slice: int = DEFAULT_BLOCKS_PER_SLICE,
) -> list[SliceResult]:
    """Fetch all drug x quarter slices, printing one progress line per slice."""
    if not 1 <= per_quarter_limit <= MAX_PER_REQUEST_LIMIT:
        raise ValueError(f"per_quarter_limit must be in 1..{MAX_PER_REQUEST_LIMIT}")
    drugs, years = list(drugs), list(years)
    plan = [(d, y, q) for d in drugs for y in years for q in (1, 2, 3, 4)]
    out: list[SliceResult] = []
    t0 = time.monotonic()
    for i, (drug, year, quarter) in enumerate(plan, start=1):
        res = fetch_faers_slice(client, drug, year, quarter, per_quarter_limit, raw_dir, force_refresh,
                                blocks_per_slice)
        out.append(res)
        src = "cache" if res.from_cache else "api  "
        log(f"[{i:3d}/{len(plan)}] {drug:<12} {year}Q{quarter} {src} "
            f"fetched={res.n_fetched:4d} available={res.total_available:6d} "
            f"elapsed={time.monotonic() - t0:6.1f}s")
    return out


# ---------------------------------------------------------------------------
# SPL drug labels
# ---------------------------------------------------------------------------

LABEL_SECTIONS = {
    "boxed_warning": ("boxed_warning",),
    "warnings_and_cautions": ("warnings_and_cautions", "warnings"),
    "indications_and_usage": ("indications_and_usage",),
    "adverse_reactions": ("adverse_reactions",),
}


def _join(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        text = "\n\n".join(str(v).strip() for v in value if v)
        return text or None
    return str(value).strip() or None


def _label_brand_names(label: dict[str, Any]) -> list[str]:
    names = list((label.get("openfda") or {}).get("brand_name") or [])
    if not names:
        # Fallback for labels missing the openfda block: first token of the
        # SPL product data elements is the proprietary name.
        elems = label.get("spl_product_data_elements") or []
        if elems:
            names = [str(elems[0]).split()[0]]
    return names


def select_label(drug: str, candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the originator label (brand match) else the most recent one."""
    if not candidates:
        return None
    originator = BIOLOGICS[drug].originator_brand.upper()

    def key(lbl: dict[str, Any]) -> tuple[int, str]:
        brands = {b.upper() for b in _label_brand_names(lbl)}
        return (1 if originator in brands else 0, str(lbl.get("effective_time") or ""))

    return max(candidates, key=key)


def extract_label(drug: str, label: dict[str, Any], candidates: list[dict[str, Any]], query: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "generic_name": drug,
        "selected_brand": (_label_brand_names(label) or [None])[0],
        "brand_names": sorted({b.upper() for c in candidates for b in _label_brand_names(c)}),
        "set_id": label.get("set_id"),
        "label_id": label.get("id"),
        "effective_time": label.get("effective_time"),
        "version": label.get("version"),
        "routes": (label.get("openfda") or {}).get("route"),
        "n_candidate_labels": len(candidates),
        "query": query,
    }
    for out_key, source_keys in LABEL_SECTIONS.items():
        out[out_key] = None
        for src in source_keys:
            text = _join(label.get(src))
            if text:
                out[out_key] = text
                out[f"{out_key}_source_field"] = src
                break
    return out


def fetch_drug_labels(
    client: OpenFDAClient,
    drugs: Iterable[str],
    raw_dir: Path = RAW_LABELS_DIR,
    force_refresh: bool = False,
    log: Logger = print,
) -> dict[str, dict[str, Any] | None]:
    """Fetch SPL labels for each drug and return the extracted key sections.

    Query order: ``openfda.generic_name.exact`` first; if openFDA has not yet
    harmonized the label (no ``openfda`` block, seen for SECUKINUMAB), fall back
    to a full-text search of ``spl_product_data_elements``.
    """
    labels: dict[str, dict[str, Any] | None] = {}
    raw_dir.mkdir(parents=True, exist_ok=True)
    for drug in drugs:
        path = raw_dir / f"{drug}.json"
        if path.exists() and not force_refresh:
            cached = json.loads(path.read_text())
            candidates, query = cached["results"], cached["query"]
            src = "cache"
        else:
            queries = [
                f'openfda.generic_name.exact:"{drug}"',
                f'openfda.brand_name.exact:"{BIOLOGICS[drug].originator_brand}"',
                f"spl_product_data_elements:{drug.lower()}",
            ]
            candidates, query = [], queries[-1]
            for q in queries:
                payload = client.get(OPENFDA_LABEL_URL, {"search": q, "limit": 25})
                candidates = payload.get("results") or []
                if q.startswith("spl_product_data_elements"):
                    # full-text search can hit combination/other products; keep
                    # only labels whose product elements name the drug itself.
                    candidates = [c for c in candidates if drug in " ".join(
                        c.get("spl_product_data_elements") or []).upper()]
                if candidates:
                    query = q
                    break
            path.write_text(json.dumps({"query": query, "fetched_at": _now(), "results": candidates}))
            src = "api  "
        chosen = select_label(drug, candidates)
        labels[drug] = extract_label(drug, chosen, candidates, query) if chosen else None
        brand = labels[drug]["selected_brand"] if labels[drug] else None
        log(f"[label] {drug:<12} {src} candidates={len(candidates)} selected={brand} via {query}")
    return labels
