"""Unit tests for BioVigil AI ingestion and preprocessing (no network access)."""

from __future__ import annotations

import json
import math

import httpx
import pandas as pd
import pytest

from biovigil import config
from biovigil.config import (
    IND_ATOPIC,
    IND_AXSPA,
    IND_IBD,
    IND_ONC,
    IND_OTHER,
    IND_PSO,
    IND_RA,
    IND_VASC,
    normalize_indication,
    split_for_year,
)
from biovigil.data import openfda
from biovigil.data.preprocess import (
    REACTION_COLUMNS,
    build_report_row,
    build_tables,
    canonicalize_case,
    classify_drug_entry,
    deduplicate_reports,
    extract_reaction_terms,
    match_target_biologics,
    normalize_age,
    run_preprocessing,
)

# ---------------------------------------------------------------------------
# Synthetic FAERS fixtures
# ---------------------------------------------------------------------------


def drug(name, role="1", indication=None, route=None, generic=None, substance=None):
    d = {"medicinalproduct": name, "drugcharacterization": role}
    if indication is not None:
        d["drugindication"] = indication
    if route is not None:
        d["drugadministrationroute"] = route
    if generic is not None:
        d["openfda"] = {"generic_name": generic}
    if substance is not None:
        d["activesubstance"] = {"activesubstancename": substance}
    return d


def report(rid="100", version="1", receivedate="20220215", drugs=None, reactions=("Injection site pain",),
           age="45", age_unit="801", sex="2", weight=None, qualification="1", country="US", **seriousness):
    patient = {
        "patientonsetage": age,
        "patientonsetageunit": age_unit,
        "patientsex": sex,
        "drug": drugs if drugs is not None else [drug("HUMIRA", indication="Rheumatoid arthritis", route="058",
                                                      generic=["ADALIMUMAB"])],
        "reaction": [{"reactionmeddrapt": r} for r in reactions],
    }
    if weight is not None:
        patient["patientweight"] = weight
    rep = {
        "safetyreportid": rid,
        "safetyreportversion": version,
        "receivedate": receivedate,
        "serious": seriousness.pop("serious", "2"),
        "primarysource": {"qualification": qualification, "reportercountry": country},
        "patient": patient,
        "fulfillexpeditecriteria": "1",
    }
    rep.update(seriousness)
    return rep


# ---------------------------------------------------------------------------
# Age normalization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        ("5", "800", 50.0),  # decades
        ("45", "801", 45.0),  # years
        ("18", "802", 1.5),  # months
        ("52.1775", "803", 1.0),  # weeks
        ("365.25", "804", 1.0),  # days
        ("8766", "805", 1.0),  # hours
        (30, 801, 30.0),  # ints instead of strings
    ],
)
def test_age_unit_conversion(value, unit, expected):
    assert normalize_age(value, unit) == pytest.approx(expected, abs=1e-3)


@pytest.mark.parametrize(
    ("value", "unit"),
    [("-1", "801"), ("116", "801"), ("12", "800"), ("40", "999"), ("abc", "801"), (None, "801"), ("40", None)],
)
def test_age_implausible_or_unknown_is_nan(value, unit):
    assert math.isnan(normalize_age(value, unit))


def test_age_boundaries_are_inclusive():
    assert normalize_age("0", "801") == 0.0
    assert normalize_age("115", "801") == 115.0


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------


def test_dedup_keeps_highest_integer_version():
    recs = [(report("A", version="9"), "ADALIMUMAB"), (report("A", version="10"), "ADALIMUMAB"),
            (report("A", version="2"), "ADALIMUMAB"), (report("B"), "ADALIMUMAB")]
    unique, stats = deduplicate_reports(recs)
    by_id = {r["safetyreportid"]: r for r, _ in unique}
    assert set(by_id) == {"A", "B"}
    assert by_id["A"]["safetyreportversion"] == "10"  # integer, not string, comparison
    assert stats == {"n_raw_records": 4, "n_unique_reports": 2, "n_duplicates_removed": 2, "n_missing_id": 0}


def test_dedup_merges_slices_of_dual_biologic_report():
    drugs = [drug("STELARA", generic=["USTEKINUMAB"]), drug("HUMIRA", generic=["ADALIMUMAB"])]
    rep = report("DUAL", drugs=drugs)
    unique, _ = deduplicate_reports([(rep, "ADALIMUMAB"), (rep, "USTEKINUMAB")])
    assert len(unique) == 1
    assert unique[0][1] == frozenset({"ADALIMUMAB", "USTEKINUMAB"})


def test_dual_biologic_report_yields_single_row_with_flag():
    drugs = [
        drug("ENBREL", role="2", generic=["ETANERCEPT"]),  # prior/concomitant
        drug("COSENTYX", role="1", indication="Psoriatic arthropathy", route="058"),  # suspect
    ]
    rep = report("D1", drugs=drugs)
    reports_df, reactions_df, stats = build_tables([(rep, "ETANERCEPT"), (rep, "SECUKINUMAB")])
    assert len(reports_df) == 1 and reports_df["safetyreportid"].is_unique
    row = reports_df.iloc[0]
    assert row["target_biologic"] == "SECUKINUMAB"  # suspect role wins
    assert row["n_target_biologics"] == 2
    assert row["target_biologics_all"] == "ETANERCEPT|SECUKINUMAB"
    assert row["cm_other_biologic_targeted"] == 1
    assert "ETANERCEPT" in row["concomitant_drugs_list"]
    assert stats["n_dual_biologic_reports"] == 1


def test_primary_tie_break_prefers_queried_slice_then_order():
    drugs = [drug("HUMIRA", role="1", generic=["ADALIMUMAB"]), drug("STELARA", role="1", generic=["USTEKINUMAB"])]
    rep = report("T", drugs=drugs)
    assert build_report_row(rep, {"USTEKINUMAB"})["target_biologic"] == "USTEKINUMAB"
    assert build_report_row(rep, {"ADALIMUMAB", "USTEKINUMAB"})["target_biologic"] == "ADALIMUMAB"
    assert build_report_row(rep)["target_biologic"] == "ADALIMUMAB"


def test_no_duplicate_ids_across_temporal_splits():
    recs = []
    for i, date in enumerate(["20210110", "20230601", "20240301", "20251201"]):
        recs.append((report(f"R{i}", receivedate=date), "ADALIMUMAB"))
        recs.append((report(f"R{i}", version="2", receivedate=date), "INFLIXIMAB"))
    df, _, _ = build_tables(recs)
    assert df["safetyreportid"].is_unique
    assert df.groupby("safetyreportid")["temporal_split"].nunique().max() == 1
    assert dict(zip(df["safetyreportid"], df["temporal_split"])) == {
        "R0": "train", "R1": "train", "R2": "val", "R3": "test"}


def test_split_for_year():
    assert [split_for_year(y) for y in (2020, 2021, 2023, 2024, 2025, None)] == [
        None, "train", "train", "val", "test", None]


# ---------------------------------------------------------------------------
# Outcome flags
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "severe"),
    [
        ({"seriousnesshospitalization": "1"}, 1),
        ({"seriousnesslifethreatening": "1"}, 1),
        ({"seriousnessdeath": "1"}, 1),
        ({"seriousnessdisabling": "1", "serious": "1"}, 0),  # disability alone is not "severe"
        ({"seriousnessother": "1", "serious": "1"}, 0),
        ({"seriousnesshospitalization": "2"}, 0),
        ({}, 0),
    ],
)
def test_severe_outcome_definition(fields, severe):
    assert build_report_row(report(**fields))["severe_outcome"] == severe


def test_individual_outcome_columns():
    row = build_report_row(report(seriousnesshospitalization="1", seriousnessdeath="1",
                                  seriousnessdisabling="1", serious="1"))
    assert (row["hosp"], row["life_threatening"], row["death"], row["disability"], row["serious"]) == (1, 0, 1, 1, 1)
    row = build_report_row(report(serious="2"))
    assert row["serious"] == 0


# ---------------------------------------------------------------------------
# Leak-free separation
# ---------------------------------------------------------------------------


def test_reaction_terms_never_in_report_table():
    recs = [(report("L1", reactions=("Pneumonia", "Sepsis"), seriousnesshospitalization="1"), "ADALIMUMAB"),
            (report("L2", reactions=("Rash",)), "ADALIMUMAB")]
    reports_df, reactions_df, _ = build_tables(recs)
    leaky = set(config.LEAKY_FIELDS)
    assert not leaky & set(reports_df.columns)
    # no column of the triage table contains a reaction term as a value
    as_text = reports_df.astype(str).to_numpy().ravel().tolist()
    assert not {"Pneumonia", "Sepsis", "Rash"} & set(as_text)
    assert list(reactions_df.columns) == REACTION_COLUMNS
    assert set(reactions_df["reaction_pt"]) == {"Pneumonia", "Sepsis", "Rash"}


def test_feature_contract_is_disjoint_from_outcomes_and_present():
    feats = set(config.BASELINE_FEATURE_COLUMNS)
    assert not feats & set(config.OUTCOME_COLUMNS)
    assert not feats & set(config.LEAKY_FIELDS)
    row = build_report_row(report())
    missing = (feats | set(config.OUTCOME_COLUMNS)) - set(row)
    assert not missing


def test_reaction_terms_deduplicated_case_insensitively():
    rep = report(reactions=("Rash", "RASH", " Rash ", "Pyrexia", ""))
    assert extract_reaction_terms(rep) == ["Rash", "Pyrexia"]


def test_canonicalize_case_merges_variants():
    s = pd.Series(["PSORIASIS", "Psoriasis", "Psoriasis", "COVID-19", None])
    assert canonicalize_case(s).tolist()[:4] == ["Psoriasis", "Psoriasis", "Psoriasis", "COVID-19"]
    assert canonicalize_case(s).isna().tolist()[-1]


# ---------------------------------------------------------------------------
# Concomitant drug classes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (drug("METHOTREXATE SODIUM", role="2"), {"csdmard_immunosuppressant"}),
        (drug("MEDROL", role="2"), {"systemic_corticosteroid"}),
        (drug("PREDNISONE", role="2", route="048"), {"systemic_corticosteroid"}),
        (drug("XELJANZ", role="2", generic=["TOFACITINIB CITRATE"]), {"jak_inhibitor"}),
        (drug("NEXIUM", role="2"), {"ppi"}),
        (drug("CELEBREX", role="2"), {"nsaid"}),
        (drug("ELIQUIS", role="2"), {"anticoagulant_antiplatelet"}),
        (drug("ASPIRIN", role="2"), {"anticoagulant_antiplatelet"}),
        (drug("ISONIAZID", role="2"), {"anti_infective"}),
        (drug("VALTREX", role="2"), {"anti_infective"}),
        (drug("BENDAMUSTINE", role="2"), {"antineoplastic"}),
        (drug("ENTYVIO", role="2"), {"other_biologic_targeted"}),
        (drug("VITAMIN D3", role="2"), set()),
    ],
)
def test_drug_class_extraction(entry, expected):
    assert classify_drug_entry(entry) == expected


def test_topical_or_inhaled_corticosteroid_not_systemic():
    assert classify_drug_entry(drug("HYDROCORTISONE", role="2", route="061")) == set()  # topical
    assert classify_drug_entry(drug("BUDESONIDE", role="2", route="055")) == set()  # inhaled


def test_word_boundary_matching_avoids_false_positives():
    # "PREDNISONE" must not fire inside a longer unrelated token
    assert classify_drug_entry(drug("XPREDNISONEX", role="2")) == set()
    assert match_target_biologics(drug("RITUXIMAB-ABBS")) == {"RITUXIMAB"}
    assert match_target_biologics(drug("INFLECTRA", generic=["INFLIXIMAB-DYYB"])) == {"INFLIXIMAB"}
    assert match_target_biologics(drug("METHOTREXATE")) == set()


def test_report_level_concomitant_features():
    drugs = [
        drug("HUMIRA", indication="Rheumatoid arthritis", route="058", generic=["ADALIMUMAB"]),
        drug("METHOTREXATE", role="2"),
        drug("PREDNISONE", role="2"),
        drug("PREDNISONE", role="2"),  # duplicate entry counted once
        drug("OMEPRAZOLE", role="2"),
    ]
    row = build_report_row(report(drugs=drugs))
    assert row["target_biologic"] == "ADALIMUMAB"
    assert row["biologic_class"] == "Anti-TNF"
    assert row["target_route"] == "SC"
    assert row["target_drug_role"] == "suspect"
    assert row["concomitant_drugs_list"] == ["METHOTREXATE", "OMEPRAZOLE", "PREDNISONE"]
    assert row["n_concomitant_drugs"] == 3 and row["n_total_drugs"] == 4
    assert (row["cm_csdmard_immunosuppressant"], row["cm_systemic_corticosteroid"], row["cm_ppi"]) == (1, 1, 1)
    assert row["cm_jak_inhibitor"] == 0
    assert row["immunosuppression_burden"] == 2


def test_baseline_demographics():
    row = build_report_row(report(age="3", age_unit="800", sex="1", weight="81.5", qualification="5", country="GB"))
    assert row["age_years"] == 30.0
    assert row["sex"] == "M"
    assert row["weight_kg"] == 81.5
    assert row["reporter_qualification"] == "Consumer/non-HCP"
    assert row["reporter_country"] == "GB"
    assert (row["receive_year"], row["receive_quarter"]) == (2022, 1)
    unk = build_report_row(report(sex="0", weight="9999", country="COUNTRY NOT SPECIFIED", qualification=None))
    assert unk["sex"] is None and math.isnan(unk["weight_kg"]) and unk["reporter_country"] is None
    assert unk["reporter_qualification"] is None


# ---------------------------------------------------------------------------
# Indication normalization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "group"),
    [
        ("Rheumatoid arthritis", IND_RA),
        ("JUVENILE IDIOPATHIC ARTHRITIS", IND_RA),
        ("Psoriatic arthropathy", IND_PSO),
        ("Plaque psoriasis", IND_PSO),
        ("Crohn's disease", IND_IBD),
        ("Colitis ulcerative", IND_IBD),
        ("Dermatitis atopic", IND_ATOPIC),
        ("Asthma", IND_ATOPIC),
        ("Chronic rhinosinusitis with nasal polyps", IND_ATOPIC),
        ("Eosinophilic oesophagitis", IND_ATOPIC),
        ("Ankylosing spondylitis", IND_AXSPA),
        ("Axial spondyloarthritis", IND_AXSPA),
        ("Granulomatosis with polyangiitis", IND_VASC),
        ("Systemic lupus erythematosus", IND_VASC),
        ("Immune thrombocytopenia", IND_VASC),
        ("Diffuse large B-cell lymphoma", IND_ONC),
        ("Chronic lymphocytic leukaemia", IND_ONC),
        ("Non-Hodgkin's lymphoma", IND_ONC),
        ("Product used for unknown indication", IND_OTHER),
        ("COVID-19", IND_OTHER),
        ("Hidradenitis", IND_OTHER),
        ("", IND_OTHER),
        (None, IND_OTHER),
    ],
)
def test_indication_normalization(text, group):
    assert normalize_indication(text) == group


def test_indication_prefers_known_over_unknown_entry():
    drugs = [drug("RITUXAN", indication="Product used for unknown indication"),
             drug("RITUXAN", indication="Follicular lymphoma")]
    row = build_report_row(report(drugs=drugs))
    assert row["indication_raw"] == "Follicular lymphoma"
    assert row["indication_group"] == IND_ONC
    assert row["oncology_context"] == 1


def test_cohort_has_eight_biologics_with_aliases():
    assert config.COHORT == ("ADALIMUMAB", "INFLIXIMAB", "ETANERCEPT", "RITUXIMAB", "TOCILIZUMAB",
                             "USTEKINUMAB", "SECUKINUMAB", "DUPILUMAB")
    for b in config.BIOLOGICS.values():
        assert b.originator_brand in b.brand_aliases
        assert b.faers_generic_names[0] == b.generic_name


# ---------------------------------------------------------------------------
# openFDA client (mocked transport, no network)
# ---------------------------------------------------------------------------


def test_quarter_bounds():
    assert openfda.quarter_bounds(2024, 1) == ("20240101", "20240331")
    assert openfda.quarter_bounds(2024, 4) == ("20241001", "20241231")
    assert openfda.quarter_bounds(2023, 2) == ("20230401", "20230630")
    with pytest.raises(ValueError):
        openfda.quarter_bounds(2024, 5)


def test_faers_query_contains_exact_name_and_biosimilars():
    q = openfda.faers_search_query("INFLIXIMAB", "20240101", "20240331")
    assert 'patient.drug.openfda.generic_name.exact:"INFLIXIMAB"' in q
    assert 'patient.drug.openfda.generic_name.exact:"INFLIXIMAB-DYYB"' in q
    assert q.endswith("AND receivedate:[20240101 TO 20240331]")


def _client(handler):
    return openfda.OpenFDAClient(min_interval=0, transport=httpx.MockTransport(handler), sleep=lambda s: None)


def test_client_retries_on_429_then_succeeds():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, headers={"Retry-After": "1"}, json={"error": {"code": "TOO_MANY"}})
        return httpx.Response(200, json={"meta": {"results": {"total": 0}}, "results": []})

    with _client(handler) as c:
        assert c.get(config.OPENFDA_EVENT_URL, {"search": "x"})["results"] == []
        assert c.n_retries == 2


def test_client_not_found_is_empty_and_400_raises():
    def handler(request):
        if "missing" in str(request.url):
            return httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "No matches found!"}})
        return httpx.Response(400, json={"error": {"code": "BAD_REQUEST"}})

    with _client(handler) as c:
        assert c.get(config.OPENFDA_EVENT_URL, {"search": "missing"}) == {"meta": None, "results": []}
        with pytest.raises(openfda.OpenFDAError):
            c.get(config.OPENFDA_EVENT_URL, {"search": "bad"})


def test_client_gives_up_after_max_retries():
    with openfda.OpenFDAClient(min_interval=0, max_retries=2, sleep=lambda s: None,
                               transport=httpx.MockTransport(lambda r: httpx.Response(503))) as c:
        with pytest.raises(openfda.OpenFDAError):
            c.get(config.OPENFDA_EVENT_URL, {})
        assert c.n_requests == 3


def test_slice_fetch_is_cached_and_resumable(tmp_path):
    calls = {"n": 0}
    big = {"generic_name": ["ADALIMUMAB"], "brand_name": ["HUMIRA"], "product_ndc": ["x"] * 50, "rxcui": ["1"]}

    def handler(request):
        calls["n"] += 1
        rep = report("C1", drugs=[{"medicinalproduct": "HUMIRA", "drugcharacterization": "1", "openfda": big}])
        return httpx.Response(200, json={"meta": {"last_updated": "2026-10-28", "results": {"total": 1}},
                                         "results": [rep]})

    with _client(handler) as c:
        r1 = openfda.fetch_faers_slice(c, "ADALIMUMAB", 2024, 1, 200, raw_dir=tmp_path)
        r2 = openfda.fetch_faers_slice(c, "ADALIMUMAB", 2024, 1, 200, raw_dir=tmp_path)
        r3 = openfda.fetch_faers_slice(c, "ADALIMUMAB", 2024, 1, 200, raw_dir=tmp_path, force_refresh=True)
    assert calls["n"] == 2
    assert not r1.from_cache and r2.from_cache and not r3.from_cache
    cached = openfda.read_gz_json(openfda.slice_path(tmp_path, "ADALIMUMAB", 2024, 1))
    ofda = cached["results"][0]["patient"]["drug"][0]["openfda"]
    assert "product_ndc" not in ofda and ofda["generic_name"] == ["ADALIMUMAB"]  # slimmed
    assert cached["slice"]["total_available"] == 1


def test_label_selection_and_extraction():
    cands = [
        {"openfda": {"brand_name": ["Adalimumab-aacf"]}, "effective_time": "20260108", "boxed_warning": ["new"]},
        {"openfda": {"brand_name": ["Humira"]}, "effective_time": "20251223", "boxed_warning": ["SERIOUS INFECTIONS"],
         "warnings": ["legacy warnings"], "indications_and_usage": ["RA", "PsA"], "adverse_reactions": ["ISR"]},
    ]
    chosen = openfda.select_label("ADALIMUMAB", cands)
    out = openfda.extract_label("ADALIMUMAB", chosen, cands, "q")
    assert out["selected_brand"] == "Humira"
    assert out["boxed_warning"] == "SERIOUS INFECTIONS"
    assert out["warnings_and_cautions"] == "legacy warnings"
    assert out["warnings_and_cautions_source_field"] == "warnings"
    assert out["indications_and_usage"] == "RA\n\nPsA"
    assert out["brand_names"] == ["ADALIMUMAB-AACF", "HUMIRA"]


def test_label_brand_fallback_without_openfda_block():
    lbl = {"spl_product_data_elements": ["COSENTYX secukinumab SECUKINUMAB"], "effective_time": "20261015"}
    assert openfda.select_label("SECUKINUMAB", [lbl])["effective_time"] == "20261015"
    assert openfda.extract_label("SECUKINUMAB", lbl, [lbl], "q")["selected_brand"] == "COSENTYX"


# ---------------------------------------------------------------------------
# End-to-end preprocessing on a temporary cache
# ---------------------------------------------------------------------------


def test_run_preprocessing_end_to_end(tmp_path):
    raw = tmp_path / "raw"
    recs = [report("E1", receivedate="20240105", seriousnessdeath="1", reactions=("Death",)),
            report("E2", receivedate="20240220", reactions=("Rash", "Pruritus")),
            report("E1", version="0", receivedate="20240105")]
    openfda._write_gz_json(openfda.slice_path(raw, "ADALIMUMAB", 2024, 1),
                           {"slice": {"limit": 200, "total_available": 3}, "results": recs})
    out = {name: tmp_path / name for name in
           ("r.parquet", "x.parquet", "labels.json", "manifest.json", "fetch_log.json")}
    manifest = run_preprocessing(["ADALIMUMAB"], [2024], 200, labels={"ADALIMUMAB": {"boxed_warning": "x"}},
                                 raw_dir=raw, reports_path=out["r.parquet"], reactions_path=out["x.parquet"],
                                 labels_path=out["labels.json"], manifest_path=out["manifest.json"],
                                 fetch_log_path=out["fetch_log.json"])
    reports_df = pd.read_parquet(out["r.parquet"])
    reactions_df = pd.read_parquet(out["x.parquet"])
    assert len(reports_df) == 2 and reports_df["safetyreportid"].is_unique
    assert len(reactions_df) == 3
    assert manifest["row_counts"] == {"faers_reports": 2, "faers_reactions": 3, "drug_labels": 1}
    assert manifest["severe_outcome_prevalence"] == 0.5
    assert manifest["year_counts"] == {"2024": 2}
    assert set(manifest["checksums_sha256"]) == {"r.parquet", "x.parquet", "labels.json"}
    assert json.loads(out["manifest.json"].read_text())["dedup"]["n_duplicates_removed"] == 1


# ---------------------------------------------------------------------------
# Systematic block sampling (openFDA returns results in ascending date order)
# ---------------------------------------------------------------------------


def test_block_plan_spreads_blocks_across_slice():
    assert openfda.block_plan(1000, 200, 4) == [(0, 50), (250, 50), (500, 50), (750, 50)]
    assert openfda.block_plan(1000, 202, 4) == [(0, 51), (250, 51), (500, 50), (750, 50)]
    assert openfda.block_plan(150, 200, 4) == [(0, 150)]  # small slice: take everything
    assert openfda.block_plan(0, 200, 4) == []
    assert openfda.block_plan(1000, 200, 1) == [(0, 200)]


def test_block_plan_respects_max_skip_and_no_overlap():
    plan = openfda.block_plan(100_000, 200, 4)
    assert all(skip + size <= config.MAX_SKIP for skip, size in plan)
    ends = [s + n for s, n in plan]
    assert all(plan[i + 1][0] >= ends[i] for i in range(len(plan) - 1))
    plan = openfda.block_plan(210, 200, 4)  # blocks would overlap -> pushed forward, total kept
    assert sum(n for _, n in plan) <= 200 and plan[-1][0] + plan[-1][1] <= 210


def test_slice_fetch_requests_evenly_spaced_blocks(tmp_path):
    seen_skips = []

    def handler(request):
        skip, size = int(request.url.params["skip"]), int(request.url.params["limit"])
        seen_skips.append((skip, size))
        results = [report(f"ID{skip + i}") for i in range(size)]
        return httpx.Response(200, json={"meta": {"results": {"total": 4000}}, "results": results})

    with _client(handler) as c:
        res = openfda.fetch_faers_slice(c, "RITUXIMAB", 2023, 3, 200, raw_dir=tmp_path, blocks_per_slice=4)
    assert seen_skips == [(0, 50), (1000, 50), (2000, 50), (3000, 50)]
    assert res.n_fetched == 200 and res.total_available == 4000
    cached = openfda.read_gz_json(openfda.slice_path(tmp_path, "RITUXIMAB", 2023, 3))
    assert cached["slice"]["sampling"] == "systematic_blocks_4"
    assert len({r["safetyreportid"] for r in cached["results"]}) == 200


def test_cache_with_different_sampling_is_refetched(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={"meta": {"results": {"total": 4000}}, "results": [report("X")]})

    openfda._write_gz_json(openfda.slice_path(tmp_path, "DUPILUMAB", 2022, 2),
                           {"slice": {"limit": 200, "total_available": 4000}, "results": [report("OLD")]})
    with _client(handler) as c:
        res = openfda.fetch_faers_slice(c, "DUPILUMAB", 2022, 2, 200, raw_dir=tmp_path, blocks_per_slice=2)
    assert not res.from_cache and calls["n"] == 2
