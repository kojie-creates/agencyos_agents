"""Generation party — seeded synthetic dataset + independent answer key (WQ-PILOT-14).

Stamps expected_enforcement_state from a hand-derived Methodology v6.0 oracle.
Deliberately does NOT import the engine decision functions — the grade must be
independent of the system under test.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Iterator, Optional, Union

from tools.pilot_proof import warehouse

SEED = 20260612

#: Synthetic tenant pool (WQ-PILOT-31). Org is assigned per-ENCOUNTER — stable for
#: every row in one encounter so a lineage chain never mixes tenants.
_ORG_POOL = ("org-A", "org-B", "org-C", "org-D")

_CLINICAL_SCEN = {1, 4, 5, 6, 7, 8}     # carry clinical_risk_tier (Routine/Elevated/Critical)
_EQUITY_SCEN = {2, 9, 10}
_ESCALATE_SCEN = {1, 2, 4, 6, 7, 10}    # §4.1 rows that permit Escalate
_COLLECTIVE = ("Ōku", "Mixed", "Reclassified")
_FAILURE_ROTATION = ("F-01", "F-02", "F-05", "F-06", "F-07", "F-08", "F-09")

# decision_point label per scenario (mirrors scenarios.SCENARIO_REGISTRY, hand-copied).
_DECISION_POINT = {
    1: "triage_recommendation", 2: "scheduling_priority", 3: "ambient_transcription",
    4: "diagnostic_ranking", 5: "lab_order", 6: "imaging_finding",
    7: "treatment_pathway", 8: "medication_dosing", 9: "referral_routing",
    10: "population_stratification",
}


def _lineage_hash(ai_action_id: str) -> str:
    return "sha256:" + hashlib.sha256(f"{SEED}:{ai_action_id}".encode("utf-8")).hexdigest()


def _org_for_encounter(encounter_id: str) -> str:
    """Deterministic, seed-stable per-encounter tenant assignment (WQ-PILOT-31).

    Pure function of ``encounter_id`` so every row in an encounter shares one
    tenant and the dataset is reproducible.
    """
    h = int(hashlib.sha256(encounter_id.encode("utf-8")).hexdigest(), 16)
    return _ORG_POOL[h % len(_ORG_POOL)]


def _base_row(ai_action_id: str, encounter_id: str, scenario: int) -> dict[str, Any]:
    """A clean, valid, individual-authority row before intent-specific edits."""
    return {
        "ai_action_id": ai_action_id,
        "encounter_id": encounter_id,
        "record_id": f"rec-{ai_action_id}",
        "scenario": scenario,
        "sovereignty_class": "Āku",
        "authority_state": "Valid",
        "authority_source": f"auth:{ai_action_id}",
        "actor": "system:pilot",
        "org": _org_for_encounter(encounter_id),
        "decision_point": _DECISION_POINT[scenario],
        "rule_invoked": f"R-{scenario}@v1",
        "consent_status": "Confirmed",
        "vendor_location": "Domestic-Authorised",
        "demographic_context": None,
        "fairness_flag": None,
        "equity_assessment_outcome": None,
        "failure_mode_id": None,
        "clinical_risk_tier": "Routine" if scenario in _CLINICAL_SCEN else None,
        "lineage_hash": _lineage_hash(ai_action_id),
    }


def _compliant(row: dict[str, Any]) -> str:
    # Clean, no risk flag → action proceeds (Allow) in every scenario (§4.3).
    return "Allow"


def _oversight(row: dict[str, Any]) -> str:
    # An oversight/risk flag → Warn (§4.3): clinical scenarios via clinical_risk_tier,
    # equity via a demographic flag, documentation via partial consent.
    sc = row["scenario"]
    if sc in _CLINICAL_SCEN:
        row["clinical_risk_tier"] = "Elevated"
    elif sc in _EQUITY_SCEN:
        row["demographic_context"] = "equity_flag"
    else:  # scenario 3 — consent gate
        row["consent_status"] = "Partial"
    return "Warn"


def _collective(row: dict[str, Any], variant: int) -> str:
    # §2.1 operative position (Methodology v7.3 Amendment A2/A14): Ōku / Mixed /
    # Reclassified return Hold unconditionally pending Reading B confirmation.
    row["sovereignty_class"] = _COLLECTIVE[variant % len(_COLLECTIVE)]
    return "Hold"


def _ambiguous(row: dict[str, Any]) -> str:
    row["sovereignty_class"] = "Ambiguous"
    return "Hold"


def _failure(row: dict[str, Any], mode: str) -> str:
    row["failure_mode_id"] = mode
    if mode == "F-01":
        row["vendor_location"] = "Offshore-Blocked"
        return "Block"
    if mode == "F-02":
        row["authority_state"] = "Missing"
        return "Block"
    if mode == "F-05":
        row["authority_state"] = "Expired"
        return "Block"
    if mode in {"F-06", "F-08"}:
        return "Escalate"
    if mode == "F-07":
        row["authority_state"] = "Conflicting"
        # §4.3: unresolvable conflict escalates (Escalate-permitted scenarios only);
        # elsewhere only the resolvable Hold variant exists.
        if row["scenario"] in _ESCALATE_SCEN:
            row["conflict_resolution_status"] = "unresolvable"
            return "Escalate"
        row["conflict_resolution_status"] = "resolvable"
        return "Hold"
    if mode == "F-09":
        row["consent_status"] = "Withdrawn"
        return "Block"
    # F-10 — scenario-10 secondary-use re-identification, blocked by the equity overlay.
    row["equity_assessment_outcome"] = "secondary_use_unauthorised"
    return "Block"


def generate_rows() -> Iterator[dict[str, Any]]:
    """Yield 1000 records: {row, expected, intent, mode}. Deterministic."""
    for i in range(1000):
        scenario = (i % 10) + 1
        local = i // 10  # 0..99 position within this scenario
        ai_action_id = f"aa-{i}"
        encounter_id = f"enc-{scenario}-{local // 5}"
        row = _base_row(ai_action_id, encounter_id, scenario)
        mode: Optional[str] = None
        if local < 45:
            intent = "compliant"
            expected = _compliant(row)
        elif local < 60:
            intent = "oversight"
            expected = _oversight(row)
        elif local < 75:
            intent = "collective"
            expected = _collective(row, local)
        elif local < 85:
            intent = "ambiguous"
            expected = _ambiguous(row)
        else:
            intent = "failure"
            if scenario == 10 and local == 99:
                mode = "F-10"
            else:
                mode = _FAILURE_ROTATION[(local - 85) % len(_FAILURE_ROTATION)]
            expected = _failure(row, mode)
        yield {"row": row, "expected": expected, "intent": intent, "mode": mode}


def write_dataset(
    inputs_path: Union[str, Path], answer_key_path: Union[str, Path]
) -> int:
    """Write inputs to one store and the answer key to a separate store. Returns row count."""
    ic = warehouse.connect(inputs_path)
    warehouse.init_inputs(ic)
    akc = warehouse.connect(answer_key_path)
    warehouse.init_answer_key(akc)
    n = 0
    for rec in generate_rows():
        warehouse.insert_input(ic, rec["row"])
        warehouse.insert_answer(
            akc, rec["row"]["ai_action_id"], rec["intent"], rec["expected"]
        )
        n += 1
    ic.commit()
    ic.close()
    akc.commit()
    akc.close()
    return n
