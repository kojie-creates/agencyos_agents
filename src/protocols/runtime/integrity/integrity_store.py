"""
WQ-UNI-058 — Societal & Workforce Impact Tracking: Store

Append-only JSONL store for integrity records and violations.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All integrity records must be recorded
  - Queryable: Support lookup by entity_id, validation_state, replay hash
  - Deterministic: Same queries always return same results
  - Thread-safe: All append operations are locked
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .integrity_schema import (
    IntegrityRecord,
    IntegrityViolation,
    ValidationResult,
    ValidationState,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_INTEGRITY_RECORDS_PATH = _PROJECT_ROOT / "runtime_state" / "integrity" / "integrity_records.jsonl"
_INTEGRITY_VIOLATIONS_PATH = _PROJECT_ROOT / "runtime_state" / "integrity" / "integrity_violations.jsonl"
_INTEGRITY_RESULTS_PATH = _PROJECT_ROOT / "runtime_state" / "integrity" / "integrity_results.jsonl"


# ---------------------------------------------------------------------------
# Integrity Record Store
# ---------------------------------------------------------------------------

class IntegrityRecordStore:
    """
    Append-only store for integrity records.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    Supports deterministic replay via hash lookup.
    """

    def __init__(self, storage_path: Path = _INTEGRITY_RECORDS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._records: List[IntegrityRecord] = []
        self._index_by_entity: Dict[str, List[int]] = {}
        self._index_by_state: Dict[str, List[int]] = {}
        self._index_by_input_hash: Dict[str, List[int]] = {}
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
                    record = IntegrityRecord(
                        record_id=raw["record_id"],
                        entity_id=raw["entity_id"],
                        validation_state=ValidationState(raw["validation_state"]),
                        timestamp=raw["timestamp"],
                        temporal_validity=raw.get("temporal_validity"),
                        input_hash=raw["input_hash"],
                        output_hash=raw["output_hash"],
                        admissibility_checked=raw.get("admissibility_checked", False),
                        schema_validated=raw.get("schema_validated", False),
                        cross_system_validated=raw.get("cross_system_validated", False),
                    )
                    self._records.append(record)
                    self._index_record(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_record(self, idx: int) -> None:
        """Index a record by entity_id, validation_state, and input_hash."""
        record = self._records[idx]

        # Index by entity
        if record.entity_id not in self._index_by_entity:
            self._index_by_entity[record.entity_id] = []
        self._index_by_entity[record.entity_id].append(idx)

        # Index by state
        state_key = record.validation_state.value
        if state_key not in self._index_by_state:
            self._index_by_state[state_key] = []
        self._index_by_state[state_key].append(idx)

        # Index by input hash (for deterministic replay)
        if record.input_hash not in self._index_by_input_hash:
            self._index_by_input_hash[record.input_hash] = []
        self._index_by_input_hash[record.input_hash].append(idx)

    def append(self, record: IntegrityRecord) -> None:
        """
        Append an integrity record to the store (append-only).

        Args:
            record: IntegrityRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("IntegrityRecordStore.append: record cannot be None")

        with self._lock:
            idx = len(self._records)
            self._records.append(record)
            self._index_record(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_entity(self, entity_id: str) -> List[IntegrityRecord]:
        """Return all records for a specific entity."""
        indices = self._index_by_entity.get(entity_id, [])
        return [self._records[i] for i in indices]

    def get_by_state(self, state: ValidationState) -> List[IntegrityRecord]:
        """Return all records with a specific validation state."""
        indices = self._index_by_state.get(state.value, [])
        return [self._records[i] for i in indices]

    def get_by_input_hash(self, input_hash: str) -> List[IntegrityRecord]:
        """Return all records with a specific input hash (for replay validation)."""
        indices = self._index_by_input_hash.get(input_hash, [])
        return [self._records[i] for i in indices]

    def get_all(self) -> List[IntegrityRecord]:
        """Return all records in chronological order."""
        return list(self._records)

    def get_replay_log(self, input_hash: str) -> List[IntegrityRecord]:
        """
        Return all records for deterministic replay validation.

        Given an input hash, returns all records that processed the same input.
        This enables verification that identical inputs produce identical outputs.
        """
        return self.get_by_input_hash(input_hash)

    def get_coverage_summary(self) -> Dict[str, Any]:
        """Return summary of integrity coverage across all entities."""
        state_counts: Dict[str, int] = {}
        entity_count = len(self._records)

        for record in self._records:
            state_key = record.validation_state.value
            state_counts[state_key] = state_counts.get(state_key, 0) + 1

        return {
            "total_records": entity_count,
            "valid_count": state_counts.get("valid", 0),
            "failure_count": sum(
                count for state, count in state_counts.items()
                if state in {"invalid", "missing_data", "non_deterministic",
                             "temporal_invalid", "schema_mismatch", "admissibility_failed"}
            ),
            "state_distribution": state_counts,
        }


# ---------------------------------------------------------------------------
# Integrity Violation Store
# ---------------------------------------------------------------------------

class IntegrityViolationStore:
    """
    Append-only store for integrity violations.

    Thread-safe: Uses a lock for append operations.
    """

    def __init__(self, storage_path: Path = _INTEGRITY_VIOLATIONS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._violations: List[IntegrityViolation] = []
        self._index_by_entity: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing violations from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    violation = IntegrityViolation(
                        violation_id=raw["violation_id"],
                        entity_id=raw["entity_id"],
                        violation_type=raw["violation_type"],
                        validation_state=ValidationState(raw["validation_state"]),
                        reason=raw["reason"],
                        detected_at=raw["detected_at"],
                        detected_by=raw["detected_by"],
                        record_id=raw.get("record_id"),
                    )
                    self._violations.append(violation)
                    self._index_violation(idx)
                except (json.JSONDecodeError, KeyError):
                    continue

    def _index_violation(self, idx: int) -> None:
        """Index a violation by entity_id and violation_type."""
        violation = self._violations[idx]

        if violation.entity_id not in self._index_by_entity:
            self._index_by_entity[violation.entity_id] = []
        self._index_by_entity[violation.entity_id].append(idx)

        if violation.violation_type not in self._index_by_type:
            self._index_by_type[violation.violation_type] = []
        self._index_by_type[violation.violation_type].append(idx)

    def append(self, violation: IntegrityViolation) -> None:
        """Append a violation to the store (append-only)."""
        if violation is None:
            raise ValueError("IntegrityViolationStore.append: violation cannot be None")

        with self._lock:
            idx = len(self._violations)
            self._violations.append(violation)
            self._index_violation(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(violation.to_dict()) + "\n")

    def get_by_entity(self, entity_id: str) -> List[IntegrityViolation]:
        """Return all violations for a specific entity."""
        indices = self._index_by_entity.get(entity_id, [])
        return [self._violations[i] for i in indices]

    def get_by_type(self, violation_type: str) -> List[IntegrityViolation]:
        """Return all violations of a specific type."""
        indices = self._index_by_type.get(violation_type, [])
        return [self._violations[i] for i in indices]

    def get_all(self) -> List[IntegrityViolation]:
        """Return all violations in chronological order."""
        return list(self._violations)


# ---------------------------------------------------------------------------
# Integrity Result Store
# ---------------------------------------------------------------------------

class IntegrityResultStore:
    """
    Append-only store for validation results.

    Thread-safe: Uses a lock for append operations.
    Supports deterministic replay via hash verification.
    """

    def __init__(self, storage_path: Path = _INTEGRITY_RESULTS_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._results: List[ValidationResult] = []
        self._index_by_entity: Dict[str, List[int]] = {}
        self._index_by_hash: Dict[str, int] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing results from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    result = ValidationResult(
                        result_id=raw["result_id"],
                        entity_id=raw["entity_id"],
                        validation_state=ValidationState(raw["validation_state"]),
                        checks_performed=raw.get("checks_performed", []),
                        failures=raw.get("failures", []),
                        temporal_validity=raw.get("temporal_validity"),
                        deterministic_hash=raw["deterministic_hash"],
                        trace_id=raw["trace_id"],
                        admissibility_checks=self._parse_admissibility_checks(raw.get("admissibility_checks", [])),
                        schema_validated=raw.get("schema_validated", False),
                        cross_system_validated=raw.get("cross_system_validated", False),
                    )
                    self._results.append(result)
                    self._index_result(idx)
                except (json.JSONDecodeError, KeyError):
                    continue

    def _parse_admissibility_checks(self, checks: List[dict]) -> List:
        """Parse admissibility checks from raw dicts."""
        from .integrity_schema import AdmissibilityCheck
        result = []
        for check in checks:
            try:
                result.append(AdmissibilityCheck(
                    criterion_id=check["criterion_id"],
                    criterion_name=check["criterion_name"],
                    passed=check["passed"],
                    reason=check["reason"],
                    checked_at=check["checked_at"],
                    checked_by=check["checked_by"],
                ))
            except (KeyError, ValueError):
                continue
        return result

    def _index_result(self, idx: int) -> None:
        """Index a result by entity_id and deterministic_hash."""
        result = self._results[idx]

        if result.entity_id not in self._index_by_entity:
            self._index_by_entity[result.entity_id] = []
        self._index_by_entity[result.entity_id].append(idx)

        self._index_by_hash[result.deterministic_hash] = idx

    def append(self, result: ValidationResult) -> None:
        """Append a result to the store (append-only)."""
        if result is None:
            raise ValueError("IntegrityResultStore.append: result cannot be None")

        with self._lock:
            idx = len(self._results)
            self._results.append(result)
            self._index_result(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(result.to_dict()) + "\n")

    def get_by_entity(self, entity_id: str) -> List[ValidationResult]:
        """Return all results for a specific entity."""
        indices = self._index_by_entity.get(entity_id, [])
        return [self._results[i] for i in indices]

    def get_by_hash(self, deterministic_hash: str) -> Optional[ValidationResult]:
        """Return result by deterministic hash (for replay validation)."""
        idx = self._index_by_hash.get(deterministic_hash)
        if idx is None:
            return None
        return self._results[idx]

    def get_all(self) -> List[ValidationResult]:
        """Return all results in chronological order."""
        return list(self._results)


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------

_INTEGRITY_RECORD_STORE = IntegrityRecordStore()
_INTEGRITY_VIOLATION_STORE = IntegrityViolationStore()
_INTEGRITY_RESULT_STORE = IntegrityResultStore()


def get_integrity_record_store() -> IntegrityRecordStore:
    """Get the integrity record store singleton."""
    return _INTEGRITY_RECORD_STORE


def get_integrity_violation_store() -> IntegrityViolationStore:
    """Get the integrity violation store singleton."""
    return _INTEGRITY_VIOLATION_STORE


def get_integrity_result_store() -> IntegrityResultStore:
    """Get the integrity result store singleton."""
    return _INTEGRITY_RESULT_STORE
