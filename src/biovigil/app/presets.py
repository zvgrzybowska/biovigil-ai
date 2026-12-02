"""Clinical intake vignettes and pharmacist review checklists.

The four vignettes are synthetic, clinically distinct intake records shaped
like the ``clinical_core`` feature set. They are teaching / demo cases, not
real patients.

:func:`build_checklist` turns an intake record (plus the biologic's openFDA
label) into a prioritized clinical-pharmacist review checklist. Items are
drawn from the FDA label class warnings for the selected biologic and from
concomitant-therapy risk combinations. The checklist is a structured prompt
for review, not a treatment protocol: local guidelines and the full
prescribing information always take precedence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from biovigil.config import BIOLOGICS, IND_ATOPIC, IND_IBD, IND_ONC, IND_RA, IND_VASC
from biovigil.models.features import CONCOMITANT_FLAGS

#: Intake defaults: every concomitant flag off, single cohort biologic, suspect role.
BASE_PATIENT: dict[str, Any] = {
    "target_biologic": "ADALIMUMAB",
    "target_route": "SC",
    "target_drug_role": "suspect",
    "indication_group": IND_RA,
    "oncology_context": 0,
    "age_years": 55.0,
    "sex": "F",
    "weight_kg": 75.0,
    "n_concomitant_drugs": 0,
    "n_target_biologics": 1,
    **{flag: 0 for flag in CONCOMITANT_FLAGS},
}

CONCOMITANT_LABELS: dict[str, str] = {
    "cm_systemic_corticosteroid": "Systemic corticosteroid",
    "cm_csdmard_immunosuppressant": "csDMARD / immunosuppressant (MTX, AZA, MMF...)",
    "cm_jak_inhibitor": "JAK / TYK2 inhibitor",
    "cm_nsaid": "NSAID",
    "cm_ppi": "Proton pump inhibitor",
    "cm_anticoagulant_antiplatelet": "Anticoagulant / antiplatelet",
    "cm_other_biologic_targeted": "Other biologic / targeted agent",
    "cm_antineoplastic": "Antineoplastic / oncology agent",
}


#: Compact labels for the two-column intake checkboxes.
CONCOMITANT_SHORT: dict[str, str] = {
    "cm_systemic_corticosteroid": "Systemic steroid",
    "cm_csdmard_immunosuppressant": "csDMARD / IS",
    "cm_jak_inhibitor": "JAK / TYK2 inhibitor",
    "cm_nsaid": "NSAID",
    "cm_ppi": "PPI",
    "cm_anticoagulant_antiplatelet": "Antithrombotic",
    "cm_other_biologic_targeted": "Other biologic",
    "cm_antineoplastic": "Antineoplastic",
}


@dataclass(frozen=True)
class Vignette:
    key: str
    title: str
    short: str
    expected_tier: str
    narrative: str
    patient: dict[str, Any] = field(default_factory=dict)

    def record(self) -> dict[str, Any]:
        """Full intake record (defaults overlaid with this vignette)."""
        return {**BASE_PATIENT, **self.patient}


VIGNETTES: tuple[Vignette, ...] = (
    Vignette(
        key="rtx_vasculitis",
        title="Rituximab, vasculitis",
        short="Woman, 71, on steroids and a PPI",
        expected_tier="High",
        narrative=(
            "71-year-old woman with ANCA-associated vasculitis (GPA) on IV rituximab induction, "
            "tapering prednisone, mycophenolate maintenance and a PPI for gastroprotection; "
            "6 concomitant medicines, weight not recorded on the report."
        ),
        patient={
            "target_biologic": "RITUXIMAB", "target_route": "IV", "indication_group": IND_VASC,
            "age_years": 71.0, "sex": "F", "weight_kg": None, "n_concomitant_drugs": 6,
            "cm_systemic_corticosteroid": 1, "cm_csdmard_immunosuppressant": 1, "cm_ppi": 1,
        },
    ),
    Vignette(
        key="dupi_ad",
        title="Dupilumab, atopic dermatitis",
        short="Man, 29, no other medicines",
        expected_tier="Low",
        narrative=(
            "29-year-old man with moderate-to-severe atopic dermatitis on SC dupilumab monotherapy, "
            "no systemic co-medication; reports new eye irritation."
        ),
        patient={
            "target_biologic": "DUPILUMAB", "target_route": "SC", "indication_group": IND_ATOPIC,
            "age_years": 29.0, "sex": "M", "weight_kg": 78.0, "n_concomitant_drugs": 0,
        },
    ),
    Vignette(
        key="ifx_crohns",
        title="Infliximab, Crohn's disease",
        short="Woman, 48, on azathioprine",
        expected_tier="Moderate",
        narrative=(
            "48-year-old woman with ileocolonic Crohn's disease on IV infliximab maintenance with "
            "azathioprine combination therapy; 2 concomitant medicines."
        ),
        patient={
            "target_biologic": "INFLIXIMAB", "target_route": "IV", "indication_group": IND_IBD,
            "age_years": 48.0, "sex": "F", "weight_kg": 64.0, "n_concomitant_drugs": 2,
            "cm_csdmard_immunosuppressant": 1,
        },
    ),
    Vignette(
        key="tcz_ra_poly",
        title="Tocilizumab, rheumatoid arthritis",
        short="Man, 64, on nine medicines",
        expected_tier="High",
        narrative=(
            "64-year-old man with seropositive RA on SC tocilizumab plus methotrexate and low-dose "
            "prednisone, apixaban for atrial fibrillation and a PPI; 9 concomitant medicines."
        ),
        patient={
            "target_biologic": "TOCILIZUMAB", "target_route": "SC", "indication_group": IND_RA,
            "age_years": 64.0, "sex": "M", "weight_kg": 88.0, "n_concomitant_drugs": 9,
            "cm_systemic_corticosteroid": 1, "cm_csdmard_immunosuppressant": 1, "cm_ppi": 1,
            "cm_anticoagulant_antiplatelet": 1,
        },
    ),
)
VIGNETTES_BY_KEY: dict[str, Vignette] = {v.key: v for v in VIGNETTES}


# ---------------------------------------------------------------------------
# Label highlights
# ---------------------------------------------------------------------------

_SECTION_REF = re.compile(r"\[\s*see[^\]]*\]|\(\s*\d+(\.\d+)*\s*(,\s*\d+(\.\d+)*\s*)*\)", re.I)
_HEADLINE_WORD = re.compile(r"^[A-Z0-9(),/&'\-–]+$|^(and|or|of|the|with)$")


def boxed_warning_headline(text: str | None) -> str | None:
    """Extract the upper-case Boxed Warning headline, e.g. 'Serious infections and malignancy'."""
    if not text:
        return None
    m = re.match(r"\s*WARNINGS?\s*:\s*(.*)", text, re.S)
    if not m:
        return None
    words: list[str] = []
    for w in m.group(1).split():
        if w.upper().startswith("WARNING"):
            break
        if not _HEADLINE_WORD.match(w):
            break
        words.append(w)
    # Drop a trailing repeat of an earlier phrase (sub-heading run-on).
    for k in range(len(words) // 2, 0, -1):
        tail = words[-k:]
        head = words[:-k]
        if any(head[i:i + k] == tail for i in range(len(head) - k + 1)):
            words = head
            break
    if words and words[-1].lower() in {"and", "or", "of", "the", "with"}:
        words = words[:-1]
    if not words:
        return None
    return " ".join(words).strip(" ,").capitalize().replace(" hepatitis b", " hepatitis B")


def boxed_warning_points(text: str | None, max_points: int = 5) -> list[str]:
    """Short, deduplicated action sentences from the Boxed Warning text."""
    if not text:
        return []
    clean = _SECTION_REF.sub("", text)
    clean = re.sub(r"\s+", " ", clean)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", clean)
    keys = re.compile(r"\b(screen|test|monitor|discontinue|interrupt|evaluate|treat|consider|fatal|death|"
                      r"lymphoma|tuberculosis|hepatitis|reactivation|leukoencephalopathy)\b", re.I)
    seen: set[str] = set()
    points: list[str] = []
    for s in sentences:
        s = re.sub(r"^(?:[A-Z]{3,}\s+)+(?=[A-Z][a-z])", "", s.strip())
        if s.upper().startswith("WARNING") or "full prescribing information" in s.lower():
            continue
        if len(s) < 30 or len(s) > 320 or not keys.search(s):
            continue
        norm = re.sub(r"[^a-z]", "", s.lower())[:80]
        if norm in seen:
            continue
        seen.add(norm)
        points.append(s.rstrip(" .").replace(" ,", ",") + ".")
        if len(points) >= max_points:
            break
    return points


# ---------------------------------------------------------------------------
# Checklist
# ---------------------------------------------------------------------------

PRIORITIES = ("critical", "important", "routine")


@dataclass(frozen=True)
class ChecklistItem:
    category: str
    text: str
    priority: str = "important"  # critical / important / routine
    source: str = "Clinical pharmacy practice"
    #: Stable identity for an item whose wording carries live values (a count, the missing fields), so a reviewer's
    #: tick survives an edit that only changes those values. Empty: the text itself is the identity.
    rule: str = ""

    @property
    def ident(self) -> str:
        return self.rule or self.text

    @property
    def conditional(self) -> bool:
        """True for an item the report's own details add (co-medication, age, history, missing fields): it comes and
        goes with an edit, so the app lists these after the checks that hold for every report of this biologic."""
        return self.category == "Concomitant therapy" or self.text.startswith(
            ("Age >= 65", "Long multi-biologic", "Request follow-up"))


_ANTI_TNF = {"ADALIMUMAB", "INFLIXIMAB", "ETANERCEPT"}


def _biologic_items(drug: str, patient: Mapping[str, Any]) -> list[ChecklistItem]:
    lbl = "FDA label"
    c = "Biologic-specific"
    items: list[ChecklistItem] = []
    if drug in _ANTI_TNF:
        items += [
            ChecklistItem(c, "Latent TB screening (IGRA or TST + chest imaging if indicated) documented before "
                             "and periodically during anti-TNF therapy; treat latent TB before continuing.",
                          "critical", f"{lbl} Boxed Warning"),
            ChecklistItem(c, "Hepatitis B screening (HBsAg, anti-HBc) documented; monitor carriers for HBV "
                             "reactivation.", "important", f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "Ask about fever, cough, weight loss or endemic-mycosis exposure (histoplasmosis); "
                             "hold the biologic for serious infection.", "critical", f"{lbl} Boxed Warning"),
            ChecklistItem(c, "Malignancy history and skin checks; note lymphoma/HSTCL warning, especially with "
                             "thiopurine co-therapy in adolescents and young adults.", "important",
                          f"{lbl} Boxed Warning"),
            ChecklistItem(c, "Screen for heart failure and demyelinating disease history (avoid in NYHA III/IV "
                             "or MS).", "routine", f"{lbl} Warnings & Precautions"),
        ]
    if drug == "INFLIXIMAB":
        items.append(ChecklistItem(
            c, "Infusion-reaction plan: infusion rate, premedication policy, observation period and "
               "anaphylaxis kit; check for antibodies / low trough if reactions recur.", "important",
            f"{lbl} Warnings & Precautions"))
    if drug == "RITUXIMAB":
        items += [
            ChecklistItem(c, "Hepatitis B (HBV): was HBsAg and anti-HBc screening done before rituximab was started? "
                             "Positive results need hepatitis-specialist input on monitoring and antiviral therapy; "
                             "reactivation has been reported up to 24 months after the last dose.",
                          "critical", f"{lbl} Boxed Warning, W&P 5.3"),
            ChecklistItem(c, "Infusion reactions: does the event fall within 24 hours of an infusion? The label calls "
                             "for premedication (acetaminophen, antihistamine; IV methylprednisolone in RA and GPA/MPA) "
                             "and close monitoring, highest risk with the first infusion.",
                          "critical", f"{lbl} Boxed Warning, W&P 5.1"),
            ChecklistItem(c, "PML: does the report describe new neurologic, cognitive or visual deficits? These need "
                             "urgent evaluation and the label says to stop rituximab if PML is confirmed.", "critical",
                          f"{lbl} Boxed Warning, W&P 5.4"),
            ChecklistItem(c, "Baseline and periodic IgG levels (hypogammaglobulinaemia) and CBC with "
                             "differential (late-onset neutropenia).", "important", f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "PJP prophylaxis per label for GPA/MPA during and 6 months after treatment.",
                          "important", f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "Severe mucocutaneous reactions (SJS/TEN): counsel and stop if they occur.",
                          "routine", f"{lbl} Boxed Warning"),
        ]
    if drug == "TOCILIZUMAB":
        items += [
            ChecklistItem(c, "Latent TB screening before start; serious-infection counselling (IL-6 blockade "
                             "blunts fever and CRP, so infection can be clinically silent).", "critical",
                          f"{lbl} Boxed Warning"),
            ChecklistItem(c, "Laboratory monitoring: ANC, platelets and ALT/AST 4 to 8 weeks after starting, then about "
                             "every 3 months; lipids 4 to 8 weeks after starting (label schedule).", "important",
                          f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "GI perforation risk: history of diverticulitis? Combined with corticosteroids or "
                             "NSAIDs increases risk; new abdominal pain needs prompt review.", "important",
                          f"{lbl} Warnings & Precautions"),
        ]
    if drug == "USTEKINUMAB":
        items += [
            ChecklistItem(c, "Latent TB screening before start; avoid starting during clinically important "
                             "infection.", "important", f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "Watch for new neurologic symptoms (rare PRES) and non-infectious pneumonia.",
                          "routine", f"{lbl} Warnings & Precautions"),
        ]
    if drug == "SECUKINUMAB":
        items += [
            ChecklistItem(c, "GI / IBD monitoring: ask about new or worsening diarrhoea, rectal bleeding or "
                             "abdominal pain (new-onset or exacerbated Crohn's / UC).", "important",
                          f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "Latent TB screening; counsel about mucocutaneous candidiasis.", "important",
                          f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "Hypersensitivity / eczematous eruptions; latex-sensitive patients and some "
                             "pen presentations.", "routine", f"{lbl} Warnings & Precautions"),
        ]
    if drug == "DUPILUMAB":
        items += [
            ChecklistItem(c, "Ocular monitoring: conjunctivitis / keratitis are labelled; ask about redness, "
                             "pain or vision change and refer to ophthalmology when needed.", "important",
                          f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "Asthma or eosinophilic patients: do not stop systemic or inhaled corticosteroids "
                             "abruptly; watch for eosinophilia / EGPA features during steroid taper.", "important",
                          f"{lbl} Warnings & Precautions"),
            ChecklistItem(c, "Treat pre-existing helminth infection; note arthralgia and psoriasiform "
                             "reactions.", "routine", f"{lbl} Warnings & Precautions"),
        ]
    return items


def build_checklist(patient: Mapping[str, Any], label: Mapping[str, Any] | None = None) -> list[ChecklistItem]:
    """Prioritized pharmacist review checklist for one intake record."""
    drug = str(patient.get("target_biologic") or "").upper()
    on = lambda flag: bool(int(patient.get(flag) or 0))  # noqa: E731
    age = patient.get("age_years")
    n_conc = int(patient.get("n_concomitant_drugs") or 0)
    burden = sum(on(f) for f in ("cm_systemic_corticosteroid", "cm_csdmard_immunosuppressant", "cm_jak_inhibitor",
                                 "cm_other_biologic_targeted", "cm_antineoplastic"))
    items: list[ChecklistItem] = []

    headline = boxed_warning_headline((label or {}).get("boxed_warning"))
    if headline:
        items.append(ChecklistItem("FDA Boxed Warning", f"Boxed Warning: {headline}. Confirm every boxed "
                                   "risk was assessed for this patient.", "critical", "openFDA SPL label"))

    items += _biologic_items(drug, patient)

    c = "Concomitant therapy"
    if burden >= 2:
        items.append(ChecklistItem(c, f"Immunosuppression burden = {burden} classes on top of the biologic: "
                                   "review need for each agent and infection-prophylaxis (e.g. PJP).",
                                   "critical", "Clinical pharmacy practice", rule="immunosuppression-burden"))
    if on("cm_systemic_corticosteroid"):
        items.append(ChecklistItem(c, "Corticosteroid taper review: current dose and duration, steroid-sparing "
                                   "plan, bone protection, glucose and BP; consider PJP prophylaxis if prolonged "
                                   ">= 20 mg/day prednisone-equivalent.", "important", "Clinical pharmacy practice"))
    if on("cm_csdmard_immunosuppressant"):
        txt = ("csDMARD/immunosuppressant co-therapy: CBC and LFT monitoring schedule; thiopurines need "
               "TPMT/NUDT15 status; methotrexate needs folic acid and renal check.")
        if drug in {"INFLIXIMAB", "ADALIMUMAB"}:
            txt += " Anti-TNF + thiopurine: HSTCL warning (young males highest risk)."
        items.append(ChecklistItem(c, txt, "important", "FDA label / clinical practice"))
    if on("cm_jak_inhibitor"):
        items.append(ChecklistItem(c, "JAK inhibitor with a biologic is not recommended (additive "
                                   "immunosuppression, MACE / VTE / malignancy class warnings): confirm intent.",
                                   "critical", "FDA class labelling"))
    if on("cm_other_biologic_targeted"):
        items.append(ChecklistItem(c, "Second biologic / targeted agent listed: confirm switch vs combination "
                                   "and washout; dual biologic therapy is generally avoided.", "important",
                                   "Clinical pharmacy practice"))
    if on("cm_nsaid") and (on("cm_systemic_corticosteroid") or on("cm_anticoagulant_antiplatelet")):
        items.append(ChecklistItem(c, "GI bleed risk: NSAID combined with corticosteroid and/or anticoagulant: "
                                   "ensure gastroprotection or deprescribe the NSAID.", "critical",
                                   "Clinical pharmacy practice"))
    if on("cm_anticoagulant_antiplatelet"):
        items.append(ChecklistItem(c, "Anticoagulant / antiplatelet: check bleeding history, renal dose, "
                                   "platelets (biologic-related cytopenias) and interacting drugs.", "important",
                                   "Clinical pharmacy practice"))
    if on("cm_nsaid") and drug == "TOCILIZUMAB":
        items.append(ChecklistItem(c, "NSAID with tocilizumab adds to GI perforation risk.", "important",
                                   "FDA label"))
    if on("cm_ppi"):
        items.append(ChecklistItem(c, "PPI: confirm indication and duration (C. difficile, hypomagnesaemia); "
                                   "in FAERS a PPI is often a marker of comorbidity burden.", "routine",
                                   "Clinical pharmacy practice"))
    if on("cm_antineoplastic") or int(patient.get("oncology_context") or 0):
        items.append(ChecklistItem(c, "Oncology context: interpret the event against the chemotherapy regimen "
                                   "(cytopenias, TLS, infection) before attributing it to the biologic.",
                                   "important", "Pharmacovigilance practice"))
    if n_conc >= 5:
        items.append(ChecklistItem(c, f"Polypharmacy ({n_conc} concomitant medicines): full medication "
                                   "reconciliation and interaction check.", "important", "Clinical pharmacy practice",
                                   rule="polypharmacy"))

    p = "Patient & report"
    if age is not None and float(age) >= 65:
        items.append(ChecklistItem(p, "Age >= 65: higher serious-infection risk; review vaccination status "
                                   "(recombinant zoster, pneumococcal, influenza, COVID-19).", "important",
                                   "Clinical pharmacy practice"))
    items.append(ChecklistItem(p, "Vaccination timing: inactivated vaccines ideally >= 2 weeks before "
                               "start (>= 4 weeks before rituximab); live vaccines contraindicated on therapy.",
                               "routine", "FDA labels / ACIP"))
    if int(patient.get("n_target_biologics") or 1) >= 4:
        items.append(ChecklistItem(p, "Long multi-biologic history (>= 4 cohort biologics): treatment-refractory "
                                   "profile; check the report is not a cumulative history listing.", "important",
                                   "BioVigil EDA"))
    missing = [n for n, k in (("age", "age_years"), ("weight", "weight_kg")) if patient.get(k) is None]
    if missing:
        # the reason follows the fields that are actually missing
        why = {"age": "age-related risk", "weight": "dose per kg"}
        lost = " and ".join(why[m] for m in missing)
        items.append(ChecklistItem(p, f"Request follow-up for the missing {' and '.join(missing)}: {lost} cannot be "
                                   "assessed without it." if len(missing) == 1 else
                                   f"Request follow-up for the missing {' and '.join(missing)}: {lost} cannot be "
                                   "assessed without them.", "routine", "Report quality", rule="missing-follow-up"))
    items.append(ChecklistItem(p, "Complete the causality assessment (temporality, dechallenge/rechallenge, "
                               "alternative causes) and submit / update the FAERS report.", "routine",
                               "Pharmacovigilance practice"))
    order = {k: i for i, k in enumerate(PRIORITIES)}
    return sorted(items, key=lambda it: order.get(it.priority, 9))


def biologic_display(name: str) -> str:
    """'Rituximab (Rituxan), anti-CD20' style label."""
    b = BIOLOGICS.get(name)
    if b is None:
        return name
    return f"{name.title()} ({b.originator_brand.title()}), {b.biologic_class[0].lower() + b.biologic_class[1:]}"
