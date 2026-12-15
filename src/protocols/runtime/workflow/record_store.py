"""JSON-file-backed WorkflowRecordStore for the monitor path.

Persists workflow records to ``runtime_state/monitor/workflow_records.json``
alongside the existing ``baselines.json``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from src.protocols.runtime.audit.schema import (
    HandoffType,
    InputSource,
    VerificationMethod,
    WorkflowStep,
)
from src.protocols.runtime.workflow.record import (
    WorkflowEvaluation,
    WorkflowRecord,
    WorkflowRecordStore,
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_RECORDS_PATH: Path = (
    Path(__file__).resolve().parent.parent.parent
    / "runtime_state"
    / "monitor"
    / "workflow_records.json"
)


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------


def _record_to_dict(r: WorkflowRecord) -> dict[str, Any]:
    """Serialize a ``WorkflowRecord`` to a JSON-compatible dict."""
    steps: list[dict[str, Any]] = []
    for s in r.submitted_steps:
        if isinstance(s, WorkflowStep):
            steps.append(
                {
                    "step_id": s.step_id,
                    "step_name": s.step_name,
                    "input_source": s.input_source.value,
                    "input_fields": list(s.input_fields),
                    "transformation": s.transformation,
                    "output_fields": list(s.output_fields),
                    "output_consumer": s.output_consumer,
                    "verification_method": s.verification_method.value,
                    "handoff_type": s.handoff_type.value,
                    "authority_binding": s.authority_binding,
                }
            )
        else:
            # Already a dict — pass through for resilience.
            steps.append(dict(s))  # type: ignore[arg-type]

    d: dict[str, Any] = {
        "record_id": r.record_id,
        "workflow_name": r.workflow_name,
        "description": r.description,
        "submitted_steps": steps,
        "raw_submission": r.raw_submission,
        "source": r.source,
        "org_id": r.org_id,
        "submitted_at": r.submitted_at,
        "submitted_by": r.submitted_by,
        "session_id": r.session_id,
        "upload_id": r.upload_id,
        "object_key": r.object_key,
        "parse_status": r.parse_status,
        "parse_error": r.parse_error,
        "unmapped_fields": r.unmapped_fields,
    }

    if r.evaluation is not None:
        ev = r.evaluation
        d["evaluation"] = {
            "gaps_found": ev.gaps_found,
            "gap_labels": list(ev.gap_labels),
            "rule_ids": list(ev.rule_ids),
            "total_weight": ev.total_weight,
            "assessed_at": ev.assessed_at,
            "regression": ev.regression,
            "prior_record_id": ev.prior_record_id,
        }
    else:
        d["evaluation"] = None

    return d


def _dict_to_record(d: dict[str, Any]) -> WorkflowRecord:
    """Deserialize a dict back into a ``WorkflowRecord``.

    ``submitted_steps`` are stored as plain dicts (not ``WorkflowStep``
    objects), which ``WorkflowRecord`` accepts as-is.
    """
    ev_dict = d.get("evaluation")
    evaluation: WorkflowEvaluation | None = None
    if ev_dict is not None:
        evaluation = WorkflowEvaluation(
            gaps_found=ev_dict["gaps_found"],
            gap_labels=list(ev_dict["gap_labels"]),
            rule_ids=list(ev_dict["rule_ids"]),
            total_weight=ev_dict["total_weight"],
            assessed_at=ev_dict.get("assessed_at"),
            regression=ev_dict.get("regression", False),
            prior_record_id=ev_dict.get("prior_record_id"),
        )

    return WorkflowRecord(
        record_id=d["record_id"],
        workflow_name=d["workflow_name"],
        description=d.get("description"),
        submitted_steps=list(d.get("submitted_steps", [])),
        raw_submission=d.get("raw_submission"),
        source=d.get("source", "monitor"),
        org_id=d.get("org_id", ""),
        submitted_at=d.get("submitted_at", ""),
        submitted_by=d.get("submitted_by"),
        session_id=d.get("session_id"),
        upload_id=d.get("upload_id"),
        object_key=d.get("object_key"),
        parse_status=d.get("parse_status"),
        parse_error=d.get("parse_error"),
        unmapped_fields=d.get("unmapped_fields"),
        evaluation=evaluation,
    )


# ---------------------------------------------------------------------------
# File I/O
# ---------------------------------------------------------------------------


def _load_file_at(path: Path) -> dict[str, dict[str, Any]]:
    """Load JSON file at *path* and return contents. Returns ``{}`` if missing."""
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return dict(json.load(f))


def _write_file_at(path: Path, data: dict[str, dict[str, Any]]) -> None:
    """Write *data* as pretty-printed JSON to *path*."""
    os.makedirs(path.parent, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


class JSONFileWorkflowRecordStore(WorkflowRecordStore):
    """JSON-file-backed implementation of ``WorkflowRecordStore``.

    All records are kept in a single JSON file keyed by ``record_id``.
    """

    def __init__(self, path: str | Path | None = None) -> None:
        """Store *path* defaults to ``runtime_state/monitor/workflow_records.json``."""
        self._path = Path(path) if path else _RECORDS_PATH

    # -- public API ---------------------------------------------------------

    def save(self, record: WorkflowRecord) -> str:
        records = _load_file_at(self._path)
        records[record.record_id] = _record_to_dict(record)
        _write_file_at(self._path, records)
        return record.record_id

    def get(self, record_id: str) -> WorkflowRecord | None:
        records = _load_file_at(self._path)
        raw = records.get(record_id)
        if raw is None:
            return None
        return _dict_to_record(raw)

    def list_by_org(self, org_id: str) -> list[WorkflowRecord]:
        records = _load_file_at(self._path)
        matched: list[WorkflowRecord] = []
        for raw in records.values():
            if raw.get("org_id") == org_id:
                matched.append(_dict_to_record(raw))
        matched.sort(key=_submitted_at_key, reverse=True)
        return matched

    def list_by_workflow(
        self, workflow_name: str, org_id: str
    ) -> list[WorkflowRecord]:
        records = _load_file_at(self._path)
        matched: list[WorkflowRecord] = []
        for raw in records.values():
            if raw.get("workflow_name") == workflow_name and raw.get("org_id") == org_id:
                matched.append(_dict_to_record(raw))
        matched.sort(key=_submitted_at_key, reverse=True)
        return matched

    def update_evaluation(
        self, record_id: str, evaluation: WorkflowEvaluation
    ) -> None:
        records = _load_file_at(self._path)
        if record_id not in records:
            raise KeyError(f"WorkflowRecord not found: {record_id}")
        records[record_id]["evaluation"] = {
            "gaps_found": evaluation.gaps_found,
            "gap_labels": list(evaluation.gap_labels),
            "rule_ids": list(evaluation.rule_ids),
            "total_weight": evaluation.total_weight,
            "assessed_at": evaluation.assessed_at,
            "regression": evaluation.regression,
            "prior_record_id": evaluation.prior_record_id,
        }
        _write_file_at(self._path, records)


# ---------------------------------------------------------------------------
# Sort key
# ---------------------------------------------------------------------------


def _submitted_at_key(record: WorkflowRecord) -> str:
    """Return the ``submitted_at`` value for descending sort.

    Empty strings sort before any real timestamp so they appear last.
    """
    return record.submitted_at or ""
