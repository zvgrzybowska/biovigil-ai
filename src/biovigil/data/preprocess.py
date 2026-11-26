"""Turn cached openFDA FAERS slices into leak-free analysis tables.

Outputs (``data/processed/``):

* ``faers_reports.parquet``  - one row per unique ``safetyreportid`` with
  baseline (intake-time) features and outcome labels. No reaction terms.
* ``faers_reactions.parquet`` - one row per (report, MedDRA PT) for Module 2
  disproportionality analysis (PRR/ROR/IC). Kept separate so reaction terms
  can never leak into the triage model's features.
* ``drug_labels.json``       - key SPL label sections for the 8 biologics.
* ``dataset_manifest.json``  - provenance, parameters, counts and checksums.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable, Iterator
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from biovigil import __version__
from biovigil.config import (
    AGE_MAX_YEARS,
    AGE_MIN_YEARS,
    AGE_UNIT_TO_YEARS,
    BIOLOGICS,
    COHORT,
    DRUG_CLASSES,
    DRUG_LABELS_PATH,
    DRUG_ROLE,
    DRUG_ROLE_PRIORITY,
    FAERS_REACTIONS_PATH,
    FAERS_REPORTS_PATH,
    FETCH_LOG_PATH,
    IMMUNOSUPPRESSIVE_CLASSES,
    IND_ONC,
    MANIFEST_PATH,
    RAW_FAERS_DIR,
    REPORTER_QUALIFICATION,
    ROUTE_CODES,
    SEX_CODES,
    WEIGHT_MAX_KG,
    WEIGHT_MIN_KG,
    is_unknown_indication,
    normalize_indication,
    split_for_year,
)
from biovigil.data.openfda import read_gz_json, slice_path

REACTION_COLUMNS = ["safetyreportid", "receive_year", "target_biologic", "severe_outcome", "reaction_pt"]

# ---------------------------------------------------------------------------
# Scalar parsing helpers
# ---------------------------------------------------------------------------


def to_int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def to_float(value: Any) -> float | None:
    try:
        f = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def flag(value: Any) -> int:
    """FAERS seriousness fields are "1" when present/true and absent otherwise."""
    return 1 if value is not None and str(value).strip() == "1" else 0


def normalize_age(value: Any, unit: Any) -> float:
    """Convert ``patientonsetage`` to years using ``patientonsetageunit``.

    Unknown units, unparsable values and implausible ages (< 0 or > 115 years)
    become NaN.
    """
    v = to_float(value)
    mult = AGE_UNIT_TO_YEARS.get(str(unit).strip()) if unit is not None else None
    if v is None or mult is None:
        return math.nan
    years = v * mult
    if years < AGE_MIN_YEARS or years > AGE_MAX_YEARS:
        return math.nan
    return round(years, 4)


def normalize_weight(value: Any) -> float:
    w = to_float(value)
    if w is None or w < WEIGHT_MIN_KG or w > WEIGHT_MAX_KG:
        return math.nan
    return w


def parse_receivedate(value: Any) -> tuple[int | None, int | None]:
    s = str(value or "").strip()
    if len(s) < 6 or not s[:6].isdigit():
        return None, None
    year, month = int(s[:4]), int(s[4:6])
    if not 1 <= month <= 12:
        return year, None
    return year, (month - 1) // 3 + 1


def normalize_country(value: Any) -> str | None:
    s = str(value or "").strip().upper()
    if not s or "NOT SPECIFIED" in s or s == "UNKNOWN":
        return None
    return s


# ---------------------------------------------------------------------------
# Drug-entry matching
# ---------------------------------------------------------------------------


def drug_entry_names(entry: dict[str, Any]) -> list[str]:
    """All upper-cased names describing one ``patient.drug`` entry."""
    names: list[str] = []
    mp = entry.get("medicinalproduct")
    if mp:
        names.append(str(mp))
    sub = (entry.get("activesubstance") or {}).get("activesubstancename")
    if sub:
        names.append(str(sub))
    ofda = entry.get("openfda") or {}
    for key in ("generic_name", "brand_name", "substance_name"):
        names.extend(str(x) for x in ofda.get(key) or [])
    return [n.upper().strip() for n in names if n and str(n).strip()]


@lru_cache(maxsize=None)
def _word_pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    alts = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
    return re.compile(rf"(?<![A-Z0-9])(?:{alts})(?![A-Z0-9])")


def match_target_biologics(entry: dict[str, Any]) -> set[str]:
    """Return the cohort biologics a drug entry refers to (usually 0 or 1)."""
    text = " | ".join(drug_entry_names(entry))
    if not text:
        return set()
    hits = set()
    for name, bio in BIOLOGICS.items():
        terms = (name, *bio.brand_aliases, *bio.biosimilar_generic_names)
        if _word_pattern(terms).search(text):
            hits.add(name)
    return hits


def classify_drug_entry(entry: dict[str, Any]) -> set[str]:
    """Return the pharmacy drug classes (keys of ``DRUG_CLASSES``) of an entry."""
    text = " | ".join(drug_entry_names(entry))
    if not text:
        return set()
    route = str(entry.get("drugadministrationroute") or "").strip()
    classes = set()
    for key, spec in DRUG_CLASSES.items():
        if route and route in spec.get("exclude_routes", ()):  # type: ignore[operator]
            continue
        if _word_pattern(tuple(spec["terms"])).search(text):  # type: ignore[arg-type]
            classes.add(key)
    return classes


def drug_canonical_name(entry: dict[str, Any]) -> str | None:
    """Readable single name for a drug entry (active substance preferred)."""
    targets = match_target_biologics(entry)
    if len(targets) == 1:
        return next(iter(targets))
    sub = (entry.get("activesubstance") or {}).get("activesubstancename")
    ofda_generic = (entry.get("openfda") or {}).get("generic_name") or []
    for cand in (sub, ofda_generic[0] if ofda_generic else None, entry.get("medicinalproduct")):
        if cand and str(cand).strip():
            name = re.sub(r"\s+", " ", str(cand).upper().replace("\\", " / ")).strip(" .,;")
            return name or None
    return None


def route_label(code: Any) -> str:
    c = str(code or "").strip()
    if not c:
        return "Unknown"
    return ROUTE_CODES.get(c, "Other")


# ---------------------------------------------------------------------------
# Report-level transformation
# ---------------------------------------------------------------------------


def _primary_target(
    drugs: list[dict[str, Any]], query_biologics: Iterable[str] = (),
) -> tuple[str | None, list[str], list[int]]:
    """Choose the primary target biologic of a report.

    Dual-biologic reports (e.g. switch from adalimumab to ustekinumab, or a
    list of previously failed biologics) are kept as ONE row. The primary
    target is the cohort biologic with the strongest reported role
    (suspect > interacting > concomitant); ties prefer a biologic whose
    stratified slice returned the report (preserving the sampling design),
    then the first appearance in the drug list. Returns (primary, all targets
    sorted, indexes of the drug entries belonging to the primary target).
    """
    queried = set(query_biologics)
    best: dict[str, tuple[int, int]] = {}
    entries_by_target: dict[str, list[int]] = {}
    for idx, d in enumerate(drugs):
        role = DRUG_ROLE.get(str(d.get("drugcharacterization") or "").strip())
        for t in match_target_biologics(d):
            entries_by_target.setdefault(t, []).append(idx)
            score = (DRUG_ROLE_PRIORITY[role], 0 if t in queried else 1, idx)
            if t not in best or score < best[t]:
                best[t] = score
    if not best:  # name matching failed: fall back to the slice that returned it
        fallback = next((b for b in COHORT if b in queried), None)
        return fallback, ([fallback] if fallback else []), []
    primary = min(best, key=lambda t: best[t])
    return primary, sorted(best), entries_by_target[primary]


def build_report_row(report: dict[str, Any], query_biologics: Iterable[str] | str = ()) -> dict[str, Any]:
    """Flatten one FAERS report into baseline features + outcome labels.

    ``query_biologics`` are the cohort drugs whose openFDA slice returned the
    report; they only break ties between equally ranked target biologics.
    """
    if isinstance(query_biologics, str):
        query_biologics = (query_biologics,)
    patient = report.get("patient") or {}
    drugs: list[dict[str, Any]] = list(patient.get("drug") or [])
    source = report.get("primarysource") or {}
    year, quarter = parse_receivedate(report.get("receivedate"))

    primary, all_targets, primary_idx = _primary_target(drugs, query_biologics)
    primary_entries = [drugs[i] for i in primary_idx]

    # Role / route / indication of the primary target, taken from its
    # best-ranked entry, with fallbacks to its other entries.
    primary_entries.sort(key=lambda d: DRUG_ROLE_PRIORITY[
        DRUG_ROLE.get(str(d.get("drugcharacterization") or "").strip())])
    role = DRUG_ROLE.get(str(primary_entries[0].get("drugcharacterization") or "").strip()) if primary_entries else None
    routes = [route_label(d.get("drugadministrationroute")) for d in primary_entries]
    route = next((r for r in routes if r != "Unknown"), "Unknown")
    indications = [str(d["drugindication"]).strip() for d in primary_entries if d.get("drugindication")]
    indication_raw = next((i for i in indications if not is_unknown_indication(i)),
                          indications[0] if indications else None)

    # Concomitant drugs = every entry that is not the primary target.
    primary_set = set(primary_idx)
    concomitant = [d for i, d in enumerate(drugs) if i not in primary_set]
    cm_names = sorted({n for n in (drug_canonical_name(d) for d in concomitant) if n})
    cm_classes: set[str] = set()
    for d in concomitant:
        cm_classes |= classify_drug_entry(d)
        if match_target_biologics(d) - {primary}:
            cm_classes.add("other_biologic_targeted")  # second cohort biologic

    oncology_context = int(
        "antineoplastic" in cm_classes
        or any(normalize_indication(d.get("drugindication")) == IND_ONC for d in drugs if d.get("drugindication"))
    )

    hosp = flag(report.get("seriousnesshospitalization"))
    life = flag(report.get("seriousnesslifethreatening"))
    death = flag(report.get("seriousnessdeath"))

    row: dict[str, Any] = {
        "safetyreportid": str(report.get("safetyreportid")),
        "safetyreportversion": to_int(report.get("safetyreportversion")),
        "receivedate": report.get("receivedate"),
        "receive_year": year,
        "receive_quarter": quarter,
        "temporal_split": split_for_year(year),
        "age_years": normalize_age(patient.get("patientonsetage"), patient.get("patientonsetageunit")),
        "sex": SEX_CODES.get(str(patient.get("patientsex") or "").strip()),
        "weight_kg": normalize_weight(patient.get("patientweight")),
        "reporter_qualification": REPORTER_QUALIFICATION.get(str(source.get("qualification") or "").strip()),
        "reporter_country": normalize_country(source.get("reportercountry")),
        "target_biologic": primary,
        "biologic_class": BIOLOGICS[primary].biologic_class if primary in BIOLOGICS else None,
        "target_biologics_all": "|".join(all_targets),
        "n_target_biologics": len(all_targets),
        "target_drug_role": role,
        "target_route": route,
        "indication_raw": indication_raw,
        "indication_group": normalize_indication(indication_raw),
        "n_total_drugs": len(cm_names) + (1 if primary else 0),
        "n_concomitant_drugs": len(cm_names),
        "concomitant_drugs_list": cm_names,
    }
    for key in DRUG_CLASSES:
        row[f"cm_{key}"] = int(key in cm_classes)
    row["immunosuppression_burden"] = sum(row[f"cm_{k}"] for k in IMMUNOSUPPRESSIVE_CLASSES)
    row["oncology_context"] = oncology_context
    row.update({
        "severe_outcome": int(hosp or life or death),
        "hosp": hosp,
        "life_threatening": life,
        "death": death,
        "disability": flag(report.get("seriousnessdisabling")),
        "serious": flag(report.get("serious")),
    })
    return row


def extract_reaction_terms(report: dict[str, Any]) -> list[str]:
    """Unique (case-insensitive) MedDRA PTs of a report, in reported order."""
    seen: set[str] = set()
    out: list[str] = []
    for r in (report.get("patient") or {}).get("reaction") or []:
        pt = re.sub(r"\s+", " ", str(r.get("reactionmeddrapt") or "")).strip()
        if pt and pt.casefold() not in seen:
            seen.add(pt.casefold())
            out.append(pt)
    return out


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------


def _dedup_key(report: dict[str, Any]) -> tuple[int, str]:
    return (to_int(report.get("safetyreportversion")) or 0, str(report.get("receivedate") or ""))


def deduplicate_reports(
    records: Iterable[tuple[dict[str, Any], str | None]],
) -> tuple[list[tuple[dict[str, Any], frozenset[str]]], dict[str, int]]:
    """Keep one record per ``safetyreportid`` (highest integer version).

    The same report can be returned by several slices (dual-biologic exposure
    or a re-fetch); versions are compared as integers ("10" > "9"). Ties keep
    the later ``receivedate``, then the first seen. Returns
    ``(report, set of slice drugs that returned it)`` pairs and stats.
    """
    best: dict[str, dict[str, Any]] = {}
    queries: dict[str, set[str]] = {}
    n_in = n_missing_id = 0
    for report, query in records:
        n_in += 1
        rid = str(report.get("safetyreportid") or "").strip()
        if not rid or rid == "None":
            n_missing_id += 1
            continue
        if query:
            queries.setdefault(rid, set()).add(query)
        if rid not in best or _dedup_key(report) > _dedup_key(best[rid]):
            best[rid] = report
    out = [(rep, frozenset(queries.get(rid, ()))) for rid, rep in best.items()]
    stats = {"n_raw_records": n_in, "n_unique_reports": len(best),
             "n_duplicates_removed": n_in - n_missing_id - len(best), "n_missing_id": n_missing_id}
    return out, stats


# ---------------------------------------------------------------------------
# Table building
# ---------------------------------------------------------------------------


def canonicalize_case(values: pd.Series) -> pd.Series:
    """Merge case variants ("PSORIASIS"/"Psoriasis") into the most frequent spelling.

    Ties are broken by preferring mixed case, then lexicographic order, so the
    result is deterministic.
    """
    non_null = values.dropna()
    if non_null.empty:
        return values
    counts = non_null.value_counts()
    best: dict[str, str] = {}
    for spelling, n in counts.items():
        key = spelling.casefold()
        cur = best.get(key)
        rank = (n, spelling != spelling.upper(), [-ord(c) for c in spelling])
        if cur is None or rank > (counts[cur], cur != cur.upper(), [-ord(c) for c in cur]):
            best[key] = spelling
    return values.map(lambda v: best.get(v.casefold(), v) if isinstance(v, str) else v)


def build_tables(records: Iterable[tuple[dict[str, Any], str | None]]) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    unique, stats = deduplicate_reports(records)
    rows, reactions = [], []
    for report, query in unique:
        row = build_report_row(report, query)
        rows.append(row)
        for pt in extract_reaction_terms(report):
            reactions.append({k: row[k] for k in REACTION_COLUMNS[:-1]} | {"reaction_pt": pt})
    reports_df = pd.DataFrame(rows)
    reactions_df = pd.DataFrame(reactions, columns=REACTION_COLUMNS)
    if not reports_df.empty:
        reports_df["indication_raw"] = canonicalize_case(reports_df["indication_raw"])
        reports_df = reports_df.sort_values(["receivedate", "safetyreportid"], kind="stable").reset_index(drop=True)
        for col in ("receive_year", "receive_quarter", "safetyreportversion"):
            reports_df[col] = reports_df[col].astype("Int64")
    if not reactions_df.empty:
        reactions_df["reaction_pt"] = canonicalize_case(reactions_df["reaction_pt"])
        reactions_df["receive_year"] = reactions_df["receive_year"].astype("Int64")
        reactions_df = reactions_df.sort_values(["safetyreportid", "reaction_pt"], kind="stable").reset_index(drop=True)
    stats["n_dual_biologic_reports"] = int((reports_df.get("n_target_biologics", pd.Series(dtype=int)) > 1).sum())
    return reports_df, reactions_df, stats


def iter_raw_records(
    drugs: Iterable[str], years: Iterable[int], per_quarter_limit: int, raw_dir: Path = RAW_FAERS_DIR,
) -> Iterator[tuple[dict[str, Any], str]]:
    """Yield (report, query_biologic) from cached slices, truncated to the limit."""
    for drug in drugs:
        for year in years:
            for q in (1, 2, 3, 4):
                path = slice_path(raw_dir, drug, year, q)
                if not path.exists():
                    continue
                for rep in read_gz_json(path)["results"][:per_quarter_limit]:
                    yield rep, drug


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_preprocessing(
    drugs: Iterable[str] = COHORT,
    years: Iterable[int] = (2021, 2022, 2023, 2024, 2025),
    per_quarter_limit: int = 250,
    labels: dict[str, Any] | None = None,
    raw_dir: Path = RAW_FAERS_DIR,
    reports_path: Path = FAERS_REPORTS_PATH,
    reactions_path: Path = FAERS_REACTIONS_PATH,
    labels_path: Path = DRUG_LABELS_PATH,
    manifest_path: Path = MANIFEST_PATH,
    fetch_log_path: Path = FETCH_LOG_PATH,
) -> dict[str, Any]:
    """Build all processed artifacts from the raw cache and write the manifest."""
    drugs, years = list(drugs), list(years)
    reports_df, reactions_df, stats = build_tables(iter_raw_records(drugs, years, per_quarter_limit, raw_dir))
    reports_path.parent.mkdir(parents=True, exist_ok=True)
    reports_df.to_parquet(reports_path, index=False)
    reactions_df.to_parquet(reactions_path, index=False)
    if labels is not None:
        labels_path.write_text(json.dumps(labels, indent=2, ensure_ascii=False))

    fetch_log = json.loads(fetch_log_path.read_text()) if fetch_log_path.exists() else {}
    files = [p for p in (reports_path, reactions_path, labels_path) if p.exists()]
    manifest = {
        "project": "BioVigil AI",
        "package_version": __version__,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fetch": {
            "fetched_at": fetch_log.get("fetched_at"),
            "openfda_last_updated": fetch_log.get("openfda_last_updated"),
            "n_api_requests": fetch_log.get("n_api_requests"),
            "n_retries": fetch_log.get("n_retries"),
            "source_endpoints": ["https://api.fda.gov/drug/event.json", "https://api.fda.gov/drug/label.json"],
        },
        "parameters": {"drugs": drugs, "years": years, "per_quarter_limit": per_quarter_limit,
                       "blocks_per_slice": fetch_log.get("blocks_per_slice"),
                       "sampling": fetch_log.get("sampling"),
                       "n_slices": len(drugs) * len(years) * 4,
                       "query_template": fetch_log.get("query_template")},
        "slices": fetch_log.get("slices", []),
        "dedup": stats,
        "row_counts": {"faers_reports": int(len(reports_df)), "faers_reactions": int(len(reactions_df)),
                       "drug_labels": len(labels or {})},
        "unique_safetyreportid": int(reports_df["safetyreportid"].nunique()) if len(reports_df) else 0,
        "year_counts": {str(k): int(v) for k, v in reports_df["receive_year"].value_counts().sort_index().items()}
        if len(reports_df) else {},
        "split_counts": {str(k): int(v) for k, v in reports_df["temporal_split"].value_counts().items()}
        if len(reports_df) else {},
        "target_biologic_counts": {str(k): int(v) for k, v in reports_df["target_biologic"].value_counts().items()}
        if len(reports_df) else {},
        "severe_outcome_prevalence": round(float(reports_df["severe_outcome"].mean()), 4) if len(reports_df) else None,
        "checksums_sha256": {p.name: sha256_file(p) for p in files},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest
