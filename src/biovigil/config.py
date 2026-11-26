"""Static configuration for BioVigil AI.

This module holds the clinical scope of the project:

* the 8 autoimmune biologics in the cohort (with brand/biosimilar aliases),
* curated pharmacy dictionaries used to flag concomitant drug classes,
* rules that normalize free-text MedDRA indication terms into clinical groups,
* FAERS code tables (age units, reporter qualification, routes),
* column contracts that keep the triage table free of target leakage.

Everything here is plain Python data so it can be reviewed by a clinical
pharmacist without reading any processing code.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(os.environ.get("BIOVIGIL_ROOT", Path(__file__).resolve().parents[2]))
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
RAW_FAERS_DIR = RAW_DIR / "faers"
RAW_LABELS_DIR = RAW_DIR / "labels"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"

FAERS_REPORTS_PATH = PROCESSED_DIR / "faers_reports.parquet"
FAERS_REACTIONS_PATH = PROCESSED_DIR / "faers_reactions.parquet"
DRUG_LABELS_PATH = PROCESSED_DIR / "drug_labels.json"
MANIFEST_PATH = PROCESSED_DIR / "dataset_manifest.json"
FETCH_LOG_PATH = RAW_DIR / "fetch_log.json"

# ---------------------------------------------------------------------------
# openFDA
# ---------------------------------------------------------------------------

OPENFDA_EVENT_URL = "https://api.fda.gov/drug/event.json"
OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"

#: openFDA allows ~240 req/min and 1,000 req/day per IP without a key; we stay
#: far below that (<= 35 req/min) to be a polite, reliable client.
DEFAULT_MIN_INTERVAL_S = 1.75
DEFAULT_PER_QUARTER_LIMIT = 250
MAX_PER_REQUEST_LIMIT = 1000  # hard openFDA cap for `limit`
MAX_SKIP = 25000  # openFDA refuses skip > 25,000
#: openFDA returns matches in ascending receivedate order; each slice is drawn
#: as this many evenly spaced blocks so it covers the whole quarter.
DEFAULT_BLOCKS_PER_SLICE = 4
DEFAULT_YEARS = (2021, 2022, 2023, 2024, 2025)

#: Temporal split used across the project (no random splitting of reports).
TEMPORAL_SPLITS: dict[str, tuple[int, ...]] = {
    "train": (2021, 2022, 2023),
    "val": (2024,),
    "test": (2025,),
}


def split_for_year(year: int | None) -> str | None:
    """Return the temporal split name ("train"/"val"/"test") for a receive year."""
    if year is None:
        return None
    for name, years in TEMPORAL_SPLITS.items():
        if year in years:
            return name
    return None


# ---------------------------------------------------------------------------
# Cohort: 8 autoimmune biologics
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Biologic:
    """One target biologic in the cohort."""

    generic_name: str
    biologic_class: str  # coarse family used for grouping, e.g. "Anti-TNF"
    mechanism: str  # precise mechanism / molecule type
    primary_route: str  # dominant labelled route(s)
    originator_brand: str
    brand_aliases: tuple[str, ...]
    #: FDA biosimilar suffixed non-proprietary names. openFDA's harmonized
    #: `generic_name` for biosimilar-only reports may list e.g. "INFLIXIMAB-DYYB"
    #: *without* the bare "INFLIXIMAB", so the FAERS query ORs all of them.
    biosimilar_generic_names: tuple[str, ...] = field(default_factory=tuple)

    @property
    def faers_generic_names(self) -> tuple[str, ...]:
        return (self.generic_name, *self.biosimilar_generic_names)


BIOLOGICS: dict[str, Biologic] = {
    b.generic_name: b
    for b in (
        Biologic(
            "ADALIMUMAB", "Anti-TNF", "Anti-TNF-alpha monoclonal antibody", "SC", "HUMIRA",
            ("HUMIRA", "AMJEVITA", "CYLTEZO", "HYRIMOZ", "HADLIMA", "HULIO", "YUSIMRY",
             "YUFLYMA", "IDACIO", "SIMLANDI", "ABRILADA", "IMRALDI", "AMGEVITA"),
            ("ADALIMUMAB-ATTO", "ADALIMUMAB-ADBM", "ADALIMUMAB-ADAZ", "ADALIMUMAB-BWWD",
             "ADALIMUMAB-FKJP", "ADALIMUMAB-AQVH", "ADALIMUMAB-AATY", "ADALIMUMAB-AACF",
             "ADALIMUMAB-RYVK", "ADALIMUMAB-AFZB"),
        ),
        Biologic(
            "INFLIXIMAB", "Anti-TNF", "Anti-TNF-alpha chimeric monoclonal antibody", "IV/SC",
            "REMICADE",
            ("REMICADE", "INFLECTRA", "RENFLEXIS", "AVSOLA", "IXIFI", "ZYMFENTRA", "REMSIMA",
             "FLIXABI"),
            ("INFLIXIMAB-DYYB", "INFLIXIMAB-ABDA", "INFLIXIMAB-AXXQ", "INFLIXIMAB-QBTX"),
        ),
        Biologic(
            "ETANERCEPT", "Anti-TNF", "TNF receptor-Fc fusion protein", "SC", "ENBREL",
            ("ENBREL", "ERELZI", "ETICOVO", "BENEPALI"),
            ("ETANERCEPT-SZZS", "ETANERCEPT-YKRO"),
        ),
        Biologic(
            "RITUXIMAB", "Anti-CD20", "Anti-CD20 chimeric monoclonal antibody (B-cell depletion)",
            "IV/SC", "RITUXAN",
            ("RITUXAN", "RITUXAN HYCELA", "MABTHERA", "TRUXIMA", "RUXIENCE", "RIABNI"),
            ("RITUXIMAB-ABBS", "RITUXIMAB-PVVR", "RITUXIMAB-ARRX",
             "RITUXIMAB AND HYALURONIDASE HUMAN", "RITUXIMAB AND HYALURONIDASE"),
        ),
        Biologic(
            "TOCILIZUMAB", "Anti-IL-6R", "Anti-IL-6 receptor humanized monoclonal antibody",
            "IV/SC", "ACTEMRA",
            ("ACTEMRA", "ROACTEMRA", "TOFIDENCE", "TYENNE", "AVTOZMA"),
            ("TOCILIZUMAB-BAVI", "TOCILIZUMAB-AAZG", "TOCILIZUMAB-ANOH"),
        ),
        Biologic(
            "USTEKINUMAB", "Anti-IL-12/23", "Anti-IL-12/23 p40 human monoclonal antibody",
            "SC/IV", "STELARA",
            ("STELARA", "WEZLANA", "SELARSDI", "PYZCHIVA", "OTULFI", "IMULDOSA", "STEQEYMA",
             "YESINTEK"),
            ("USTEKINUMAB-AUUB", "USTEKINUMAB-AEKN", "USTEKINUMAB-TTWE", "USTEKINUMAB-AAUZ",
             "USTEKINUMAB-SRLF", "USTEKINUMAB-STBA", "USTEKINUMAB-KFCE", "USTEKINUMAB-HMNY"),
        ),
        Biologic(
            "SECUKINUMAB", "Anti-IL-17A", "Anti-IL-17A human monoclonal antibody", "SC",
            "COSENTYX", ("COSENTYX",),
        ),
        Biologic(
            "DUPILUMAB", "Anti-IL-4Ra", "Anti-IL-4 receptor-alpha human monoclonal antibody "
            "(IL-4/IL-13 blockade)", "SC", "DUPIXENT", ("DUPIXENT",),
        ),
    )
}

COHORT: tuple[str, ...] = tuple(BIOLOGICS)

# ---------------------------------------------------------------------------
# Concomitant drug-class dictionaries (pharmacy curated)
# ---------------------------------------------------------------------------
# Terms are matched as whole words against the upper-cased union of the
# FAERS `medicinalproduct`, `activesubstance.activesubstancename` and openFDA
# harmonized `generic_name`/`brand_name` of each drug entry. Common brands
# are included because many reports only carry a brand in `medicinalproduct`.

DRUG_CLASSES: dict[str, dict[str, object]] = {
    "systemic_corticosteroid": {
        "label": "Systemic corticosteroids",
        "terms": (
            "PREDNISONE", "PREDNISOLONE", "METHYLPREDNISOLONE", "DEXAMETHASONE",
            "HYDROCORTISONE", "BETAMETHASONE", "DEFLAZACORT", "CORTISONE", "TRIAMCINOLONE",
            "BUDESONIDE", "MEDROL", "SOLU-MEDROL", "DEPO-MEDROL", "DELTASONE", "RAYOS",
            "DECADRON", "ENTOCORT", "UCERIS", "CORTEF", "SOLU-CORTEF", "KENALOG",
        ),
        # Exclude clearly non-systemic routes (topical/inhaled/nasal/ophthalmic/otic).
        "exclude_routes": ("001", "003", "045", "046", "047", "055", "061", "062"),
    },
    "csdmard_immunosuppressant": {
        "label": "csDMARDs / immunosuppressants",
        "terms": (
            "METHOTREXATE", "LEFLUNOMIDE", "SULFASALAZINE", "SALAZOSULFAPYRIDINE",
            "HYDROXYCHLOROQUINE", "CHLOROQUINE", "AZATHIOPRINE", "MERCAPTOPURINE",
            "THIOGUANINE", "MYCOPHENOLATE", "MYCOPHENOLIC", "CYCLOSPORINE", "CICLOSPORIN",
            "TACROLIMUS", "CYCLOPHOSPHAMIDE", "SIROLIMUS",
            "OTREXUP", "RASUVO", "TREXALL", "ARAVA", "AZULFIDINE", "PLAQUENIL", "IMURAN",
            "PURIXAN", "CELLCEPT", "MYFORTIC", "NEORAL", "SANDIMMUNE", "PROGRAF",
        ),
    },
    "jak_inhibitor": {
        "label": "JAK / TYK2 inhibitors",
        "terms": (
            "TOFACITINIB", "BARICITINIB", "UPADACITINIB", "FILGOTINIB", "ABROCITINIB",
            "RUXOLITINIB", "RITLECITINIB", "DEUCRAVACITINIB", "XELJANZ", "OLUMIANT",
            "RINVOQ", "JYSELECA", "CIBINQO", "JAKAFI", "LITFULO", "SOTYKTU",
        ),
    },
    "nsaid": {
        "label": "NSAIDs",
        "terms": (
            "IBUPROFEN", "NAPROXEN", "DICLOFENAC", "CELECOXIB", "MELOXICAM", "ETORICOXIB",
            "INDOMETHACIN", "INDOMETACIN", "KETOPROFEN", "KETOROLAC", "ETODOLAC",
            "NABUMETONE", "PIROXICAM", "ACECLOFENAC", "FLURBIPROFEN", "SULINDAC",
            "ADVIL", "MOTRIN", "ALEVE", "NAPROSYN", "VOLTAREN", "CELEBREX", "MOBIC",
            "ARCOXIA",
        ),
    },
    "ppi": {
        "label": "Proton pump inhibitors",
        "terms": (
            "OMEPRAZOLE", "ESOMEPRAZOLE", "PANTOPRAZOLE", "LANSOPRAZOLE", "DEXLANSOPRAZOLE",
            "RABEPRAZOLE", "PRILOSEC", "NEXIUM", "PROTONIX", "PREVACID", "DEXILANT",
            "ACIPHEX",
        ),
    },
    "anticoagulant_antiplatelet": {
        "label": "Anticoagulants / antiplatelets",
        "terms": (
            "WARFARIN", "APIXABAN", "RIVAROXABAN", "DABIGATRAN", "EDOXABAN", "HEPARIN",
            "ENOXAPARIN", "DALTEPARIN", "TINZAPARIN", "FONDAPARINUX", "CLOPIDOGREL",
            "PRASUGREL", "TICAGRELOR", "ASPIRIN", "ACETYLSALICYLIC", "COUMADIN", "ELIQUIS",
            "XARELTO", "PRADAXA", "SAVAYSA", "LOVENOX", "PLAVIX", "BRILINTA", "EFFIENT",
        ),
    },
    "anti_infective": {
        "label": "Systemic antibiotics / antivirals / antifungals",
        "terms": (
            # antibiotics
            "AMOXICILLIN", "AMPICILLIN", "PENICILLIN", "PIPERACILLIN", "CEFTRIAXONE",
            "CEFAZOLIN", "CEPHALEXIN", "CEFUROXIME", "CEFEPIME", "CEFDINIR", "MEROPENEM",
            "AZITHROMYCIN", "CLARITHROMYCIN", "ERYTHROMYCIN", "DOXYCYCLINE", "MINOCYCLINE",
            "CIPROFLOXACIN", "LEVOFLOXACIN", "MOXIFLOXACIN", "SULFAMETHOXAZOLE",
            "TRIMETHOPRIM", "NITROFURANTOIN", "METRONIDAZOLE", "CLINDAMYCIN", "VANCOMYCIN",
            "LINEZOLID", "RIFAXIMIN", "GENTAMICIN",
            # anti-tuberculosis (latent TB prophylaxis is common before anti-TNF)
            "ISONIAZID", "RIFAMPIN", "RIFAMPICIN", "RIFAPENTINE", "PYRAZINAMIDE", "ETHAMBUTOL",
            # antivirals
            "ACYCLOVIR", "ACICLOVIR", "VALACYCLOVIR", "VALACICLOVIR", "FAMCICLOVIR",
            "VALGANCICLOVIR", "GANCICLOVIR", "OSELTAMIVIR", "NIRMATRELVIR", "PAXLOVID",
            "REMDESIVIR", "MOLNUPIRAVIR", "ENTECAVIR", "TENOFOVIR", "LAMIVUDINE",
            # antifungals
            "FLUCONAZOLE", "ITRACONAZOLE", "VORICONAZOLE", "POSACONAZOLE",
            "ISAVUCONAZONIUM", "TERBINAFINE", "MICAFUNGIN", "CASPOFUNGIN", "AMPHOTERICIN",
            # brands
            "AUGMENTIN", "ZITHROMAX", "BACTRIM", "SEPTRA", "CIPRO", "LEVAQUIN", "KEFLEX",
            "VALTREX", "ZOVIRAX", "TAMIFLU", "DIFLUCAN", "FLAGYL",
        ),
    },
    "other_biologic_targeted": {
        "label": "Other biologics / targeted immunomodulators",
        "terms": (
            "ABATACEPT", "CERTOLIZUMAB", "GOLIMUMAB", "VEDOLIZUMAB", "NATALIZUMAB",
            "GUSELKUMAB", "RISANKIZUMAB", "TILDRAKIZUMAB", "MIRIKIZUMAB", "IXEKIZUMAB",
            "BRODALUMAB", "BIMEKIZUMAB", "ANAKINRA", "CANAKINUMAB", "SARILUMAB",
            "OMALIZUMAB", "MEPOLIZUMAB", "BENRALIZUMAB", "RESLIZUMAB", "TEZEPELUMAB",
            "TRALOKINUMAB", "LEBRIKIZUMAB", "NEMOLIZUMAB", "BELIMUMAB", "ANIFROLUMAB",
            "OCRELIZUMAB", "OFATUMUMAB", "OBINUTUZUMAB", "APREMILAST", "OZANIMOD",
            "ETRASIMOD",
            "ORENCIA", "CIMZIA", "SIMPONI", "ENTYVIO", "TYSABRI", "TREMFYA", "SKYRIZI",
            "ILUMYA", "OMVOH", "TALTZ", "SILIQ", "BIMZELX", "KINERET", "ILARIS", "KEVZARA",
            "XOLAIR", "NUCALA", "FASENRA", "TEZSPIRE", "ADBRY", "EBGLYSS", "BENLYSTA",
            "SAPHNELO", "OCREVUS", "KESIMPTA", "OTEZLA", "ZEPOSIA", "VELSIPITY",
        ),
    },
    "antineoplastic": {
        "label": "Antineoplastic chemotherapy / targeted oncology",
        "terms": (
            "BENDAMUSTINE", "FLUDARABINE", "CHLORAMBUCIL", "DOXORUBICIN", "VINCRISTINE",
            "ETOPOSIDE", "CYTARABINE", "CISPLATIN", "CARBOPLATIN", "OXALIPLATIN",
            "GEMCITABINE", "IFOSFAMIDE", "IBRUTINIB", "ACALABRUTINIB", "ZANUBRUTINIB",
            "VENETOCLAX", "LENALIDOMIDE", "POLATUZUMAB", "BRENTUXIMAB", "IDELALISIB",
            "BORTEZOMIB", "BLINATUMOMAB", "GLOFITAMAB", "EPCORITAMAB", "MOSUNETUZUMAB",
            "AXICABTAGENE", "TISAGENLECLEUCEL", "LISOCABTAGENE", "PEMBROLIZUMAB",
            "NIVOLUMAB", "ATEZOLIZUMAB", "IPILIMUMAB",
            "BENDEKA", "TREANDA", "IMBRUVICA", "CALQUENCE", "BRUKINSA", "VENCLEXTA",
            "REVLIMID", "POLIVY", "ADCETRIS", "KEYTRUDA", "OPDIVO", "YESCARTA", "KYMRIAH",
        ),
    },
}

#: Drug classes that contribute to the immunosuppression burden score.
IMMUNOSUPPRESSIVE_CLASSES: tuple[str, ...] = (
    "systemic_corticosteroid",
    "csdmard_immunosuppressant",
    "jak_inhibitor",
    "other_biologic_targeted",
    "antineoplastic",
)

# ---------------------------------------------------------------------------
# Indication normalization (MedDRA PT free text -> clinical group)
# ---------------------------------------------------------------------------

IND_RA = "Rheumatoid Arthritis / JIA"
IND_PSO = "Psoriasis / Psoriatic Arthritis"
IND_IBD = "IBD (Crohn's / UC)"
IND_ATOPIC = "Atopic Dermatitis / Asthma / Eosinophilic"
IND_AXSPA = "Ankylosing Spondylitis / Axial SpA"
IND_VASC = "Vasculitis / SLE / Autoimmune Cytopenias"
IND_ONC = "Oncology / Lymphoma"
IND_OTHER = "Other / Unknown"

INDICATION_GROUPS: tuple[str, ...] = (
    IND_RA, IND_PSO, IND_IBD, IND_ATOPIC, IND_AXSPA, IND_VASC, IND_ONC, IND_OTHER,
)

#: Ordered rules (first match wins). Specific phrases come before generic ones,
#: e.g. "psoriatic arthritis" must win over a generic "arthritis" rule, and
#: oncology wins over everything (it is the key rituximab confounder).
INDICATION_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (IND_ONC, (
        r"lymphoma", r"leuka?emia", r"\bcll\b", r"myeloma", r"waldenstr", r"macroglobulin",
        r"neoplasm", r"cancer", r"carcinoma", r"malignan", r"tumou?r", r"sarcoma",
        r"metasta", r"hodgkin", r"lymphoproliferative", r"cytokine release syndrome",
        r"chemotherapy",
    )),
    (IND_PSO, (r"psoria",)),
    (IND_IBD, (
        r"crohn", r"colitis", r"inflammatory bowel", r"pouchitis", r"proctitis ulcerative",
        r"ileitis",
    )),
    (IND_AXSPA, (r"ankylos", r"spondyl", r"sacroiliitis", r"enthesitis")),
    (IND_RA, (
        r"rheumatoid", r"juvenile idiopathic arthritis", r"juvenile arthritis",
        r"still'?s disease", r"polyarthritis", r"\bjia\b", r"\bra\b",
    )),
    (IND_ATOPIC, (
        r"atopic", r"eczema", r"asthma", r"eosinophil", r"nasal polyp", r"rhinosinusitis",
        r"prurigo", r"urticaria", r"pruritus", r"chronic obstructive pulmonary",
        r"pemphigoid",
    )),
    (IND_VASC, (
        r"vasculitis", r"polyangiitis", r"granulomatosis", r"arteritis", r"lupus",
        r"\bsle\b", r"thrombocytop", r"\bitp\b", r"ha?emolytic ana?emia", r"cytopeni",
        r"pemphigus", r"myasthenia", r"neuromyelitis", r"nephrotic", r"glomerulo",
        r"membranous", r"sjogren", r"scleroderma", r"systemic sclerosis", r"dermatomyositis",
        r"polymyositis", r"multiple sclerosis", r"cryoglobulin", r"behcet",
        r"anti-?neutrophil cytoplasmic", r"\banca\b", r"polymyalgia",
    )),
)

UNKNOWN_INDICATION_PATTERNS: tuple[str, ...] = (
    r"product used for unknown indication", r"unknown", r"^$", r"not applicable",
    r"drug use for unknown indication",
)

_COMPILED_RULES = tuple((g, tuple(re.compile(p, re.I) for p in pats)) for g, pats in INDICATION_RULES)
_COMPILED_UNKNOWN = tuple(re.compile(p, re.I) for p in UNKNOWN_INDICATION_PATTERNS)


def is_unknown_indication(text: str | None) -> bool:
    if text is None:
        return True
    t = text.strip()
    return any(p.search(t) for p in _COMPILED_UNKNOWN)


def normalize_indication(text: str | None) -> str:
    """Map a raw FAERS `drugindication` (MedDRA PT) to one indication group."""
    if text is None or is_unknown_indication(text):
        return IND_OTHER
    t = text.strip()
    for group, patterns in _COMPILED_RULES:
        if any(p.search(t) for p in patterns):
            return group
    return IND_OTHER


# ---------------------------------------------------------------------------
# FAERS code tables
# ---------------------------------------------------------------------------

#: patientonsetageunit -> multiplier to convert the value to years.
AGE_UNIT_TO_YEARS: dict[str, float] = {
    "800": 10.0,  # decade
    "801": 1.0,  # year
    "802": 1.0 / 12.0,  # month
    "803": 1.0 / 52.1775,  # week
    "804": 1.0 / 365.25,  # day
    "805": 1.0 / 8766.0,  # hour
}
AGE_MIN_YEARS = 0.0
AGE_MAX_YEARS = 115.0
WEIGHT_MIN_KG = 0.5
WEIGHT_MAX_KG = 350.0

SEX_CODES = {"1": "M", "2": "F"}

REPORTER_QUALIFICATION = {
    "1": "Physician",
    "2": "Pharmacist",
    "3": "Other health professional",
    "4": "Lawyer",
    "5": "Consumer/non-HCP",
}

DRUG_ROLE = {"1": "suspect", "2": "concomitant", "3": "interacting"}
#: Priority when a report lists the same target biologic in several roles.
DRUG_ROLE_PRIORITY = {"suspect": 0, "interacting": 1, "concomitant": 2, None: 3}

#: E2B route codes -> coarse route.
ROUTE_CODES = {
    "040": "IV", "041": "IV", "042": "IV",
    "058": "SC",
    "030": "IM",
    "048": "Oral",
    "065": "Unknown",
}

# ---------------------------------------------------------------------------
# Column contracts (leakage guard)
# ---------------------------------------------------------------------------

ID_COLUMNS = ("safetyreportid", "safetyreportversion")

OUTCOME_COLUMNS = (
    "severe_outcome", "hosp", "life_threatening", "death", "disability", "serious",
)

#: Baseline features that are known at intake and do not encode the outcome.
BASELINE_FEATURE_COLUMNS = (
    "receive_year", "receive_quarter", "age_years", "sex", "weight_kg",
    "reporter_qualification", "reporter_country", "target_biologic", "biologic_class",
    "target_drug_role", "target_route", "indication_raw", "indication_group",
    "n_target_biologics", "n_total_drugs", "n_concomitant_drugs", "concomitant_drugs_list",
    *(f"cm_{c}" for c in DRUG_CLASSES),
    "immunosuppression_burden", "oncology_context",
)

#: Fields that must never appear in the triage table: reaction terms and
#: outcome-derived administrative fields (e.g. `fulfillexpeditecriteria` is set
#: *because* a case is serious, so it would leak the label).
LEAKY_FIELDS = (
    "reaction_pt", "reactions", "reactionmeddrapt", "reactionoutcome",
    "fulfillexpeditecriteria", "seriousnessother", "seriousnesscongenitalanomali",
    "reporttype",
)
