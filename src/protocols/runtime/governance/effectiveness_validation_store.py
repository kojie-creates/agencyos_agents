"""
WQ-UNI-049 — Governance Effectiveness Validation Engine: Store

Append-only stores for control execution records and effectiveness validations.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All control executions must be recorded
  - Queryable: Support lookup by control_id, effectiveness state, execution_id
  - Deterministic: Same queries always return same results
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .effectiveness_validation_schema import (
    ControlExecutionRecord,
    EffectivenessValidation,
    EffectivenessValidationReport,
    ControlOutcomeMapping,
    EffectivenessState,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_EXECUTION_RECORDS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "control_executions.jsonl"
_VALIDATIONS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "effectiveness_validations.jsonl"
_OUTCOME_MAPPINGS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "control_outcome_mappings.jsonl"


# ---------------------------------------------------------------------------
# Control Execution Record Store
# ---------------------------------------------------------------------------

class ControlExecutionStore:
    """
    Append-only store for control execution records.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _EXECUTION_RECORDS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._records: List[ControlExecutionRecord] = []
        self._index_by_control: Dict[str, List[int]] = {}
        self._index_by_execution: Dict[str, List[int]] = {}
        self._index_by_trace: Dict[str, int] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing records from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    record = ControlExecutionRecord(
                        record_id=raw["record_id"],
                        control_id=raw["control_id"],
                        execution_id=raw["execution_id"],
                        executed_at=raw["executed_at"],
                        input_state=raw.get("input_state", {}),
                        output_state=raw.get("output_state", {}),
                        enforcement_action=raw["enforcement_action"],
                        execution_outcome=raw["execution_outcome"],
                        trace_id=raw["trace_id"],
                    )
                    self._records.append(record)
                    self._index_record(idx)
                except (json.JSONDecodeError, KeyError):
                    continue  # skip malformed lines

    def _index_record(self, idx: int) -> None:
        """Index a record by control_id, execution_id, and trace_id."""
        record = self._records[idx]

        # Index by control
        if record.control_id not in self._index_by_control:
            self._index_by_control[record.control_id] = []
        self._index_by_control[record.control_id].append(idx)

        # Index by execution
        if record.execution_id not in self._index_by_execution:
            self._index_by_execution[record.execution_id] = []
        self._index_by_execution[record.execution_id].append(idx)

        # Index by trace (unique)
        self._index_by_trace[record.trace_id] = idx

    def append(self, record: ControlExecutionRecord) -> None:
        """
        Append an execution record to the store (append-only).

        Args:
            record: ControlExecutionRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("ControlExecutionStore.append: record cannot be None")

        with self._lock:
            idx = len(self._records)
            self._records.append(record)
            self._index_record(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_control(self, control_id: str) -> List[ControlExecutionRecord]:
        """Return all execution records for a specific control."""
        indices = self._index_by_control.get(control_id, [])
        return [self._records[i] for i in indices]

    def get_by_execution(self, execution_id: str) -> List[ControlExecutionRecord]:
        """Return all execution records for a specific execution context."""
        indices = self._index_by_execution.get(execution_id, [])
        return [self._records[i] for i in indices]

    def get_by_trace(self, trace_id: str) -> Optional[ControlExecutionRecord]:
        """Return record by trace_id, or None if not found."""
        idx = self._index_by_trace.get(trace_id)
        if idx is None:
            return None
        return self._records[idx]

    def get_all(self) -> List[ControlExecutionRecord]:
        """Return all records in chronological order."""
        return list(self._records)

    def get_execution_summary(self, control_id: str) -> Dict[str, Any]:
        """Return summary statistics for a control's executions."""
        records = self.get_by_control(control_id)
        success_count = sum(1 for r in records if r.execution_outcome == "success")
        failure_count = sum(1 for r in records if r.execution_outcome == "failure")
        skipped_count = sum(1 for r in records if r.execution_outcome == "skipped")

        return {
            "control_id": control_id,
            "total_executions": len(records),
            "success_count": success_count,
            "failure_count": failure_count,
            "skipped_count": skipped_count,
            "success_rate": success_count / len(records) if records else 0.0,
        }


# ---------------------------------------------------------------------------
# Effectiveness Validation Store
# ---------------------------------------------------------------------------

class EffectivenessValidationStore:
    """
    Append-only store for effectiveness validations.

    Thread-safe: Uses a lock for append operations.
    Supports deterministic replay via hash verification.
    """

    def __init__(self, storage_path: Path = _VALIDATIONS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._validations: List[EffectivenessValidation] = []
        self._index_by_control: Dict[str, List[int]] = {}
        self._index_by_state: Dict[str, List[int]] = {}
        self._index_by_hash: Dict[str, int] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing validations from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    validation = EffectivenessValidation(
                        validation_id=raw["validation_id"],
                        control_id=raw["control_id"],
                        effectiveness_state=EffectivenessState(raw["effectiveness_state"]),
                        validation_method=raw["validation_method"],
                        execution_count=raw["execution_count"],
                        success_count=raw["success_count"],
                        failure_count=raw["failure_count"],
                        validated_at=raw["validated_at"],
                        validated_by=raw["validated_by"],
                        deterministic_hash=raw["deterministic_hash"],
                        evidence_refs=raw.get("evidence_refs", []),
                    )
                    self._validations.append(validation)
                    self._index_validation(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue

    def _index_validation(self, idx: int) -> None:
        """Index a validation by control_id, state, and hash."""
        validation = self._validations[idx]

        # Index by control
        if validation.control_id not in self._index_by_control:
            self._index_by_control[validation.control_id] = []
        self._index_by_control[validation.control_id].append(idx)

        # Index by state
        state_key = validation.effectiveness_state.value
        if state_key not in self._index_by_state:
            self._index_by_state[state_key] = []
        self._index_by_state[state_key].append(idx)

        # Index by hash (unique)
        self._index_by_hash[validation.deterministic_hash] = idx

    def append(self, validation: EffectivenessValidation) -> None:
        """Append a validation to the store (append-only)."""
        if validation is None:
            raise ValueError("EffectivenessValidationStore.append: validation cannot be None")

        with self._lock:
            idx = len(self._validations)
            self._validations.append(validation)
            self._index_validation(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(validation.to_dict()) + "\n")

    def get_by_control(self, control_id: str) -> List[EffectivenessValidation]:
        """Return all validations for a specific control."""
        indices = self._index_by_control.get(control_id, [])
        return [self._validations[i] for i in indices]

    def get_by_state(self, state: EffectivenessState) -> List[EffectivenessValidation]:
        """Return all validations with a specific effectiveness state."""
        indices = self._index_by_state.get(state.value, [])
        return [self._validations[i] for i in indices]

    def get_by_hash(self, deterministic_hash: str) -> Optional[EffectivenessValidation]:
        """Return validation by deterministic hash (for replay validation)."""
        idx = self._index_by_hash.get(deterministic_hash)
        if idx is None:
            return None
        return self._validations[idx]

    def get_all(self) -> List[EffectivenessValidation]:
        """Return all validations in chronological order."""
        return list(self._validations)

    def get_latest(self, control_id: str) -> Optional[EffectivenessValidation]:
        """Return the most recent validation for a control."""
        validations = self.get_by_control(control_id)
        if not validations:
            return None
        # Return the last one (most recently appended)
        return validations[-1]


# ---------------------------------------------------------------------------
# Control Outcome Mapping Store
# ---------------------------------------------------------------------------

class ControlOutcomeMappingStore:
    """
    Append-only store for control-to-outcome mappings.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _OUTCOME_MAPPINGS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._mappings: List[ControlOutcomeMapping] = []
        self._index_by_control: Dict[str, List[int]] = {}
        self._index_by_outcome: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing mappings from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    mapping = ControlOutcomeMapping(
                        mapping_id=raw["mapping_id"],
                        control_id=raw["control_id"],
                        outcome_id=raw["outcome_id"],
                        contribution_weight=raw["contribution_weight"],
                        evidence_count=raw["evidence_count"],
                        mapped_at=raw["mapped_at"],
                        mapped_by=raw["mapped_by"],
                    )
                    self._mappings.append(mapping)
                    self._index_mapping(idx)
                except (json.JSONDecodeError, KeyError):
                    continue

    def _index_mapping(self, idx: int) -> None:
        """Index a mapping by control_id and outcome_id."""
        mapping = self._mappings[idx]

        if mapping.control_id not in self._index_by_control:
            self._index_by_control[mapping.control_id] = []
        self._index_by_control[mapping.control_id].append(idx)

        if mapping.outcome_id not in self._index_by_outcome:
            self._index_by_outcome[mapping.outcome_id] = []
        self._index_by_outcome[mapping.outcome_id].append(idx)

    def append(self, mapping: ControlOutcomeMapping) -> None:
        """Append a mapping to the store (append-only)."""
        if mapping is None:
            raise ValueError("ControlOutcomeMappingStore.append: mapping cannot be None")

        with self._lock:
            idx = len(self._mappings)
            self._mappings.append(mapping)
            self._index_mapping(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(mapping.to_dict()) + "\n")

    def get_by_control(self, control_id: str) -> List[ControlOutcomeMapping]:
        """Return all mappings for a specific control."""
        indices = self._index_by_control.get(control_id, [])
        return [self._mappings[i] for i in indices]

    def get_by_outcome(self, outcome_id: str) -> List[ControlOutcomeMapping]:
        """Return all mappings for a specific outcome."""
        indices = self._index_by_outcome.get(outcome_id, [])
        return [self._mappings[i] for i in indices]

    def get_all(self) -> List[ControlOutcomeMapping]:
        """Return all mappings in chronological order."""
        return list(self._mappings)


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------

_CONTROL_EXECUTION_STORE = ControlExecutionStore()
_EFFECTIVENESS_VALIDATION_STORE = EffectivenessValidationStore()
_CONTROL_OUTCOME_MAPPING_STORE = ControlOutcomeMappingStore()


def get_control_execution_store() -> ControlExecutionStore:
    """Get the control execution store singleton."""
    return _CONTROL_EXECUTION_STORE


def get_effectiveness_validation_store() -> EffectivenessValidationStore:
    """Get the effectiveness validation store singleton."""
    return _EFFECTIVENESS_VALIDATION_STORE


def get_control_outcome_mapping_store() -> ControlOutcomeMappingStore:
    """Get the control outcome mapping store singleton."""
    return _CONTROL_OUTCOME_MAPPING_STORE
