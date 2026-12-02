"""Form state of the triage report, shared by the sidebar (cases) and the triage view (fields).

The report is always the live form: nothing is assumed, the four required facts gate the result, and the
pipeline's own rules (oncology context, a second cohort biologic) are mirrored so the model sees what it was
trained on. Every function here reads or writes ``st.session_state`` only; nothing renders.
"""

from __future__ import annotations

import uuid
from typing import Any

import streamlit as st

from biovigil.app.presets import BASE_PATIENT, VIGNETTES, VIGNETTES_BY_KEY
from biovigil.config import IND_ONC
from biovigil.models.features import CONCOMITANT_FLAGS

#: Routes and roles as they occur in the training data (oral, IM and other routes share the model's "Other").
ROUTES = ["IV", "SC", "Other", "Unknown"]
ROUTE_NAMES = {"IV": "IV", "SC": "SC", "Other": "Other (oral, IM…)", "Unknown": "Not reported"}
ROLES = ["suspect", "concomitant", "interacting"]
SEXES = ["F", "M", "Not reported"]
SEX_NAMES = {"F": "Female", "M": "Male", "Not reported": "Not reported"}

#: Ranges seen in the training data; the form refuses anything outside them.
MAX_CONCOMITANT = 170
MAX_COHORT_BIOLOGICS = 8
AGE_RANGE = (0, 115)
WEIGHT_RANGE = (0.5, 350.0)

#: A blank report: nothing assumed.
BLANK_REPORT: dict[str, Any] = {
    **BASE_PATIENT,
    "target_biologic": None,
    "target_route": "Unknown",
    "target_drug_role": None,
    "indication_group": None,
    "age_years": None,
    "sex": None,
    "weight_kg": None,
    "n_concomitant_drugs": None,
}

#: The facts the model cannot score without, in form order.
REQUIRED: dict[str, str] = {
    "in_biologic": "Biologic",
    "in_indication": "Indication group",
    "in_role": "Role in the report",
    "in_nconc": "Concomitant drugs",
}

ss = st.session_state


def _is_report_key(k: Any) -> bool:
    return isinstance(k, str) and (k.startswith("in_") or k.startswith("chk_"))


def _clear_ticks() -> None:
    for k in [k for k in ss.keys() if isinstance(k, str) and k.startswith("chk_")]:
        del ss[k]


#: Replaced reports kept for Undo, most recent last. Loading an untouched case never drops one.
UNDO_DEPTH = 5


def _worked() -> bool:
    ticked = any(bool(v) for k, v in ss.items() if isinstance(k, str) and k.startswith("chk_"))
    return bool(ss.get("in_edited") or ticked)


def _current_snapshot() -> dict[str, Any]:
    return {k: v for k, v in ss.items() if _is_report_key(k)}


def _snapshot_if_worked() -> None:
    """Keep the current report so a replace can be undone, if the reviewer changed or ticked anything."""
    if _worked():
        stack = list(ss.get("_undo") or [])
        stack.append(_current_snapshot())
        ss["_undo"] = stack[-UNDO_DEPTH:]
        ss["_undo_hidden"] = False  # a new replacement shows the notice again


def undo_count() -> int:
    return len(ss.get("_undo") or [])


def undo_replace() -> None:
    """Bring back the most recently replaced edited report (earlier ones stay available)."""
    stack = list(ss.get("_undo") or [])
    if not stack:
        return
    snap = stack.pop()
    if _worked():  # the report on screen is kept too, at the back of the history: Undo never discards work
        stack.insert(0, _current_snapshot())
        stack = stack[-UNDO_DEPTH:]
    if stack:
        ss["_undo"] = stack
    else:
        ss.pop("_undo", None)
    _clear_ticks()
    for k, v in snap.items():
        ss[k] = v
    ss["_goto_triage"] = True


def dismiss_undo() -> None:
    """Hide the notice; the history stays (the sidebar keeps a Restore entry while there is one)."""
    ss["_undo_hidden"] = True


def notice_shown() -> bool:
    return undo_count() > 0 and not ss.get("_undo_hidden")


def apply_record(rec: dict[str, Any], origin: str | None) -> None:
    ss["in_biologic"] = rec["target_biologic"]
    ss["in_route"] = rec["target_route"] if rec["target_route"] in ROUTES else "Unknown"
    ss["in_role"] = rec["target_drug_role"] if rec["target_drug_role"] in ROLES else None
    ss["in_indication"] = rec["indication_group"]
    ss["in_onc"] = bool(rec["oncology_context"])
    ss["in_age"] = None if rec["age_years"] is None else float(rec["age_years"])
    ss["in_sex"] = rec["sex"] if rec["sex"] in ("F", "M") else "Not reported"
    ss["_sex_last"] = ss["in_sex"]
    ss["in_weight"] = None if rec["weight_kg"] is None else float(rec["weight_kg"])
    # numbers are held as typed (floats): the app validates them, so nothing is silently rounded or truncated
    ss["in_nconc"] = None if rec["n_concomitant_drugs"] is None else float(rec["n_concomitant_drugs"])
    ss["in_ntb"] = float(rec["n_target_biologics"])
    for flag in CONCOMITANT_FLAGS:
        ss[f"in_{flag}"] = bool(rec.get(flag, 0))
    ss["in_origin"] = origin
    ss["in_edited"] = False
    ss["in_report_id"] = uuid.uuid4().hex[:8]
    _clear_ticks()


def load_vignette(key: str) -> None:
    _snapshot_if_worked()
    apply_record(VIGNETTES_BY_KEY[key].record(), key)
    ss["_goto_triage"] = True


def new_report() -> None:
    _snapshot_if_worked()
    apply_record(dict(BLANK_REPORT), None)
    ss["_goto_triage"] = True


def ensure_started() -> None:
    """First visit: open on a synthetic case so the page shows a worked result, not an empty form."""
    if "in_biologic" not in ss:
        apply_record(VIGNETTES[0].record(), VIGNETTES[0].key)


def edited() -> None:
    ss["in_edited"] = True


def sex_edited() -> None:
    """Activating the selected option again keeps it (a segmented control would otherwise clear it)."""
    if ss.get("in_sex") is None:
        ss["in_sex"] = ss.get("_sex_last") or "Not reported"
        return
    ss["_sex_last"] = ss["in_sex"]
    edited()


def oncology_reasons() -> list[str]:
    """Every rule that switches oncology context on, as the pipeline applies them; mirrored live."""
    reasons = []
    if ss.get("in_indication") == IND_ONC:
        reasons.append("the indication is oncology")
    if ss.get("in_cm_antineoplastic"):
        reasons.append("an antineoplastic is ticked")
    return reasons


def oncology_derived() -> str | None:
    """The reasons oncology context is on by rule, in one phrase, or None."""
    r = oncology_reasons()
    return " and ".join(r) if r else None


def cohort_biologics() -> int:
    return int(ss.get("in_ntb") or 1)


def other_biologic_derived() -> bool:
    """The pipeline flags a second cohort biologic as an other biologic; mirror that live."""
    return cohort_biologics() >= 2


def classes_ticked() -> int:
    derived = other_biologic_derived()
    return sum(bool(ss.get(f"in_{f}")) for f in CONCOMITANT_FLAGS
               if not (derived and f == "cm_other_biologic_targeted")) + int(derived)


def missing_fields() -> list[str]:
    return [label for key, label in REQUIRED.items() if ss.get(key) is None]


#: Accepted ranges, checked by the app rather than the browser: a value outside one blocks the result and Export with
#: an explanation, so the form, the result and an export can never disagree.
#: Counts must be whole numbers; age and weight may carry decimals.
WHOLE = {"in_nconc", "in_ntb"}
RANGES: dict[str, tuple[float, float, str, str]] = {
    "in_nconc": (0, MAX_CONCOMITANT, "Concomitant drugs", "drugs"),
    "in_ntb": (1, MAX_COHORT_BIOLOGICS, "Cohort biologics", "biologics"),
    "in_age": (*AGE_RANGE, "Age", "years"),
    "in_weight": (*WEIGHT_RANGE, "Weight", "kg"),
}


def range_problem() -> tuple[str, str, str] | None:
    """The first entry outside its accepted range: (field key, short text, full explanation)."""
    for key, (lo, hi, name, unit) in RANGES.items():
        v = ss.get(key)
        if v is not None and key in WHOLE and float(v) != int(float(v)):
            return (key, "Enter a whole number.",
                    f"{name} {float(v):g} is not a whole number: count each product once. Correct it to see the "
                    "result; nothing is scored or exported until then.")
        if v is not None and not (lo <= float(v) <= hi):
            return (key, f"Enter {lo:g} to {hi:g}.",
                    f"{name} {float(v):g} is outside the accepted range of {lo:g} to {hi:g} {unit}, the range seen in "
                    "the training data. Correct it to see the result; nothing is scored or exported until then.")
    return None


def count_problem() -> tuple[str, str] | None:
    """A drug count that contradicts the rest of the form: (short text for the field, full explanation)."""
    n = ss.get("in_nconc")
    if n is None:
        return None
    ntb, n_classes = cohort_biologics(), classes_ticked()
    if ntb >= 2 and int(n) < ntb - 1:
        need = ntb - 1
        return (f"Enter at least {need}: other cohort biologics count.",
                f"{ntb} cohort biologics are listed, so the other {need} count as concomitant drugs. "
                f"Enter at least {need} concomitant drug{'s' if need != 1 else ''}, or lower the number of cohort "
                "biologics.")
    if int(n) == 0 and n_classes > 0:
        return ("Can't be 0 while a drug class is ticked.",
                f"{n_classes} drug class{'es are' if n_classes != 1 else ' is'} ticked, so at least one concomitant "
                "drug is on the report. Enter the count, or untick the class.")
    return None


def count_note() -> str | None:
    """Fewer drugs than ticked classes is possible (one product, several classes): a note, never a block."""
    n = ss.get("in_nconc")
    n_classes = classes_ticked()
    if n is not None and 0 < int(n) < n_classes:
        return f"{n_classes} classes for {int(n)} drug{'s' if int(n) != 1 else ''}: check the count."
    return None


def current_patient() -> dict[str, Any]:
    """The form as the record the model scores."""
    sex = ss.get("in_sex")
    rec: dict[str, Any] = {
        "target_biologic": ss.get("in_biologic"),
        "target_route": ss.get("in_route") or "Unknown",
        "target_drug_role": ss.get("in_role"),
        "indication_group": ss.get("in_indication"),
        # the manual switch only covers what the form cannot see (another drug given for a malignancy)
        "oncology_context": int(bool(ss.get("in_onc")) or oncology_derived() is not None),
        "age_years": None if ss.get("in_age") is None else float(ss["in_age"]),
        "sex": sex if sex in ("F", "M") else None,
        "weight_kg": None if ss.get("in_weight") is None else float(ss["in_weight"]),
        "n_concomitant_drugs": int(ss.get("in_nconc") or 0),
        "n_target_biologics": cohort_biologics(),
    }
    for flag in CONCOMITANT_FLAGS:
        rec[flag] = int(bool(ss.get(f"in_{flag}")))
    if other_biologic_derived():
        rec["cm_other_biologic_targeted"] = 1
    return rec
