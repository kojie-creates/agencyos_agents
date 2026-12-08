"""
WQ-UNI-059 — Non-Determinism Stability Engine: Store

Append-only JSONL store for stability validation records.

Design constraints:
  - Thread-safe append operations
  - In-memory cache with persistent JSONL backing
  - Query by entity_id, condition, and temporal range
  - Summary statistics generation
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .stability_schema import (
    StabilityCondition,
    StabilityValidation,
    StabilityReport,
    DeterminismCheck,
    SchemaContractValidation,
)

DEFAULT_STORE_PATH = Path("runtime_state/stability_validations.jsonl")


class StabilityValidationStore:
    """
    Append-only store for stability validation records.

    Stores records in memory and persists to JSONL for audit trail.
    Supports query by entity_id, condition, and temporal range.
    """

    def __init__(self, storage_path: Path = DEFAULT_STORE_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._validations: List[StabilityValidation] = []
        self._determinism_checks: List[DeterminismCheck] = []
        self._schema_validations: List[SchemaContractValidation] = []
        self._load()

    def _load(self) -> None:
        """Load existing records from JSONL file."""
        if not self._path.exists():
            return

        self._path.parent.mkdir(parents=True, exist_ok=True)

        with open(self._path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    record_type = data.get("record_type", "validation")

                    if record_type == "validation":
                        self._validations.append(StabilityValidation.from_dict(data))
                    elif record_type == "determinism_check":
                        self._determinism_checks.append(DeterminismCheck(
                            check_id=data["check_id"],
                            entity_id=data["entity_id"],
                            run_count=data["run_count"],
                            all_identical=data["all_identical"],
                            output_hashes=data["output_hashes"],
                            first_run_at=data["first_run_at"],
                            last_run_at=data["last_run_at"],
                            variance_detected=data.get("variance_detected"),
                        ))
                    elif record_type == "schema_validation":
                        self._schema_validations.append(SchemaContractValidation(
                            validation_id=data["validation_id"],
                            producer_schema=data["producer_schema"],
                            consumer_schema=data["consumer_schema"],
                            contract_valid=data["contract_valid"],
                            validated_at=data["validated_at"],
                            mismatch_details=data.get("mismatch_details"),
                        ))
                except (json.JSONDecodeError, KeyError):
                    # Skip malformed records but continue loading
                    pass

    def _ensure_dir(self) -> None:
        """Ensure the directory for the storage path exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, validation: StabilityValidation) -> None:
        """
        Append a stability validation record.

        Args:
            validation: The validation record to store

        Raises:
            ValueError: If validation is None
        """
        if validation is None:
            raise ValueError("Validation cannot be None")

        with self._lock:
            self._validations.append(validation)
            self._ensure_dir()
            with open(self._path, "a") as f:
                data = validation.to_dict()
                data["record_type"] = "validation"
                f.write(json.dumps(data) + "\n")

    def append_determinism_check(self, check: DeterminismCheck) -> None:
        """Append a determinism check record."""
        if check is None:
            raise ValueError("Determinism check cannot be None")

        with self._lock:
            self._determinism_checks.append(check)
            self._ensure_dir()
            with open(self._path, "a") as f:
                data = check.to_dict()
                data["record_type"] = "determinism_check"
                f.write(json.dumps(data) + "\n")

    def append_schema_validation(self, validation: SchemaContractValidation) -> None:
        """Append a schema contract validation record."""
        if validation is None:
            raise ValueError("Schema validation cannot be None")

        with self._lock:
            self._schema_validations.append(validation)
            self._ensure_dir()
            with open(self._path, "a") as f:
                data = validation.to_dict()
                data["record_type"] = "schema_validation"
                f.write(json.dumps(data) + "\n")

    def get_by_entity(self, entity_id: str) -> Optional[StabilityValidation]:
        """
        Get the latest validation for an entity.

        Args:
            entity_id: Entity identifier to look up

        Returns:
            Latest StabilityValidation or None if not found
        """
        for validation in reversed(self._validations):
            if validation.entity_id == entity_id:
                return validation
        return None

    def get_by_condition(self, condition: StabilityCondition) -> List[StabilityValidation]:
        """
        Get all validations with a specific condition.

        Args:
            condition: Stability condition to filter by

        Returns:
            List of matching StabilityValidation records
        """
        return [v for v in self._validations if v.condition == condition]

    def get_by_trace(self, trace_id: str) -> List[StabilityValidation]:
        """
        Get all validations for a trace.

        Args:
            trace_id: Trace identifier to look up

        Returns:
            List of matching StabilityValidation records
        """
        return [v for v in self._validations if v.entity_id.startswith(trace_id)]

    def get_all(self) -> List[StabilityValidation]:
        """Get all validation records."""
        return list(self._validations)

    def get_determinism_checks(self, entity_id: Optional[str] = None) -> List[DeterminismCheck]:
        """
        Get determinism checks.

        Args:
            entity_id: Optional entity ID to filter by

        Returns:
            List of DeterminismCheck records
        """
        if entity_id:
            return [c for c in self._determinism_checks if c.entity_id == entity_id]
        return list(self._determinism_checks)

    def get_schema_validations(self) -> List[SchemaContractValidation]:
        """Get all schema contract validations."""
        return list(self._schema_validations)

    def get_summary(self) -> StabilityReport:
        """
        Generate a summary report of all validations.

        Returns:
            StabilityReport with aggregated statistics
        """
        total = len(self._validations)
        counts = {cond: 0 for cond in StabilityCondition}

        for validation in self._validations:
            counts[validation.condition] += 1

        valid_count = counts[StabilityCondition.VALID]
        stability_rate = valid_count / total if total > 0 else 0.0

        return StabilityReport(
            report_id=f"report_{datetime.now(timezone.utc).isoformat()}",
            generated_at=datetime.now(timezone.utc).isoformat(),
            total_validations=total,
            valid_count=valid_count,
            drift_detected_count=counts[StabilityCondition.DRIFT_DETECTED],
            non_deterministic_count=counts[StabilityCondition.NON_DETERMINISTIC],
            implicit_state_count=counts[StabilityCondition.IMPLICIT_STATE],
            missing_data_count=counts[StabilityCondition.MISSING_DATA],
            invalid_state_count=counts[StabilityCondition.INVALID_STATE],
            validations=list(self._validations),
            stability_rate=stability_rate,
        )

    def query(
        self,
        entity_id: Optional[str] = None,
        condition: Optional[StabilityCondition] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> List[StabilityValidation]:
        """
        Query validations with filters.

        Args:
            entity_id: Filter by entity ID
            condition: Filter by stability condition
            since: ISO8601 timestamp - return validations after this time
            until: ISO8601 timestamp - return validations before this time

        Returns:
            List of matching StabilityValidation records
        """
        results = list(self._validations)

        if entity_id:
            results = [v for v in results if v.entity_id == entity_id]

        if condition:
            results = [v for v in results if v.condition == condition]

        if since:
            results = [v for v in results if v.validated_at >= since]

        if until:
            results = [v for v in results if v.validated_at <= until]

        return results


# Module-level singleton store
_store: Optional[StabilityValidationStore] = None


def get_stability_validation_store() -> StabilityValidationStore:
    """Get the module-level singleton store."""
    global _store
    if _store is None:
        _store = StabilityValidationStore()
    return _store


def reset_store() -> None:
    """Reset the module-level store (for testing)."""
    global _store
    _store = None
