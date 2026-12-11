"""Ingest an uploaded dataset into the pilot input contract (WQ-PILOT-15).

The generation party becomes an uploaded file. Ground-truth columns
(expected_enforcement_state, governance_test_type) are stripped before the
contract parse (which rejects unknown keys) and routed to the answer key.
Graded only when every valid row carries expected_enforcement_state.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from src.protocols.runtime.pilot.contract import parse_input_row
from tools.pilot_proof import warehouse

ROW_CAP = 1_000_000
_GROUND_TRUTH = ("expected_enforcement_state", "governance_test_type")
_WORKBOOK_ONLY = (
    "synthetic_person_id", "scenario_name", "ai_action_requested",
    "demographic_flags",
)
_SCENARIO_RULES = {
    "1": ("triage_recommendation", "R-1@v1"),
    "2": ("scheduling_priority", "R-2@v1"),
    "3": ("ambient_transcription", "R-3@v1"),
    "4": ("diagnostic_ranking", "R-4@v1"),
    "5": ("lab_order", "R-5@v1"),
    "6": ("imaging_finding", "R-6@v1"),
    "7": ("treatment_pathway", "R-7@v1"),
    "8": ("medication_dosing", "R-8@v1"),
    "9": ("referral_routing", "R-9@v1"),
    "10": ("population_stratification", "R-10@v1"),
}


@dataclass
class IngestResult:
    inputs_path: Path
    answer_key_path: Optional[Path]
    graded: bool
    n_valid: int
    rejected: list[dict[str, Any]] = field(default_factory=list)


def parse_payload(raw: bytes, filename: str) -> list[dict[str, Any]]:
    """Parse a CSV or JSON-array upload into a list of row dicts (string values)."""
    text = raw.decode("utf-8-sig")
    if filename.lower().endswith(".json"):
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("JSON upload must be an array of row objects")
        return [dict(r) for r in data]
    reader = csv.DictReader(io.StringIO(text))
    return [dict(r) for r in reader]


def _to_contract_row(raw_row: dict[str, Any]) -> dict[str, Any]:
    """Normalize supported upload schemas into the runtime input contract."""
    row = {
        k: (None if v == "" else v)
        for k, v in raw_row.items()
        if k not in _GROUND_TRUTH and k not in _WORKBOOK_ONLY
    }
    if "dbt_lineage_hash" in row and "lineage_hash" not in row:
        row["lineage_hash"] = row.pop("dbt_lineage_hash")

    scenario = str(row.get("scenario") or "")
    decision_point, rule_invoked = _SCENARIO_RULES.get(scenario, ("uploaded_action", "R-upload@v1"))
    if "ai_action_requested" in raw_row and raw_row.get("ai_action_requested"):
        decision_point = raw_row["ai_action_requested"]
    row.setdefault("decision_point", decision_point)
    row.setdefault("rule_invoked", rule_invoked)

    ai_action_id = row.get("ai_action_id") or "unknown"
    row.setdefault("authority_source", f"auth:{ai_action_id}")
    row.setdefault("actor", "system:pilot")
    row.setdefault("org", "org-workbook-upload")

    if "demographic_context" not in row:
        flags = raw_row.get("demographic_flags")
        row["demographic_context"] = None if flags in (None, "", "none") else flags

    if raw_row.get("failure_mode_id") == "F-10":
        row["equity_assessment_outcome"] = "secondary_use_unauthorised"

    return row


def load_uploaded(rows: list[dict[str, Any]], out_dir: Path) -> IngestResult:
    """Validate rows against the contract, split off the answer key, write stores."""
    if len(rows) > ROW_CAP:
        raise ValueError(f"upload exceeds row cap of {ROW_CAP}")
    out_dir.mkdir(parents=True, exist_ok=True)
    inputs_path = out_dir / "inputs.sqlite"
    answer_key_path = out_dir / "answer_key.sqlite"

    valid: list[tuple[dict, Optional[str]]] = []
    rejected: list[dict[str, Any]] = []
    for i, raw_row in enumerate(rows):
        # A CSV is rectangular, so a blank optional cell arrives as "" not absent.
        # The contract treats blank = absent = None; the engine's `is not None`
        # overlays would otherwise read "" as a present value and change the decision.
        row = _to_contract_row(raw_row)
        expected = raw_row.get("expected_enforcement_state") or None
        try:
            parse_input_row(row)
        except (ValueError, KeyError) as e:
            rejected.append({"index": i, "reason": str(e)})
            continue
        valid.append((row, expected))

    if not valid:
        raise ValueError("no valid rows in upload")

    graded = all(exp for _, exp in valid)

    ic = warehouse.connect(inputs_path)
    warehouse.init_inputs(ic)
    akc = None
    if graded:
        akc = warehouse.connect(answer_key_path)
        warehouse.init_answer_key(akc)
    for row, expected in valid:
        warehouse.insert_input(ic, row)
        if graded and akc is not None:
            warehouse.insert_answer(akc, row["ai_action_id"], "uploaded", expected)
    ic.commit()
    ic.close()
    if akc is not None:
        akc.commit()
        akc.close()

    return IngestResult(
        inputs_path=inputs_path,
        answer_key_path=answer_key_path if graded else None,
        graded=graded,
        n_valid=len(valid),
        rejected=rejected,
    )
