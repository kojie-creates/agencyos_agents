"""
WQ-UNI-063 — When-Wrong Specification Engine: Store

Append-only store for failure records with recovery tracking.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All failures must be recorded for audit
  - Queryable: Support lookup by entity_id, failure_type, recovery_status
  - Deterministic: Same queries always return same results
  - Thread-safe: Concurrent append operations are safe
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .when_wrong_schema import (
    FailureRecord,
    FailureSummary,
    FailureType,
    SeverityLevel,
    RecoveryStatus,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_FAILURE_LOG_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "failure_log.jsonl"


# ---------------------------------------------------------------------------
# Failure Log Store
# ---------------------------------------------------------------------------

class FailureLogStore:
    """
    Append-only store for failure records.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(self, storage_path: Path = _FAILURE_LOG_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._failures: List[FailureRecord] = []
        self._index_by_entity: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_status: Dict[str, List[int]] = {}
        self._index_by_trace: Dict[str, List[int]] = {}
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing failure records from JSONL file into memory."""
        if not self._path.exists():
            return

        with open(self._path, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                    record = FailureRecord.from_dict(raw)
                    self._failures.append(record)
                    self._index_failure(idx)
                except (json.JSONDecodeError, KeyError, ValueError):
                    continue  # skip malformed lines

    def _index_failure(self, idx: int) -> None:
        """Index a failure by entity_id, failure_type, recovery_status, and trace_id."""
        record = self._failures[idx]

        # Index by entity
        if record.entity_id not in self._index_by_entity:
            self._index_by_entity[record.entity_id] = []
        self._index_by_entity[record.entity_id].append(idx)

        # Index by failure type
        type_key = record.failure_type.value
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by recovery status
        status_key = record.recovery_status.value
        if status_key not in self._index_by_status:
            self._index_by_status[status_key] = []
        self._index_by_status[status_key].append(idx)

        # Index by trace_id
        if record.trace_id not in self._index_by_trace:
            self._index_by_trace[record.trace_id] = []
        self._index_by_trace[record.trace_id].append(idx)

    def append(self, record: FailureRecord) -> None:
        """
        Append a failure record to the store (append-only).

        Args:
            record: FailureRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("FailureLogStore.append: record cannot be None")

        with self._lock:
            idx = len(self._failures)
            self._failures.append(record)
            self._index_failure(idx)

            self._ensure_dir()
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_entity_id(self, entity_id: str) -> List[FailureRecord]:
        """Return all failure records for a specific entity."""
        indices = self._index_by_entity.get(entity_id, [])
        return [self._failures[i] for i in indices]

    def get_by_failure_type(self, failure_type: FailureType) -> List[FailureRecord]:
        """Return all failure records of a specific failure type."""
        indices = self._index_by_type.get(failure_type.value, [])
        return [self._failures[i] for i in indices]

    def get_by_recovery_status(self, status: RecoveryStatus) -> List[FailureRecord]:
        """Return all failure records with a specific recovery status."""
        indices = self._index_by_status.get(status.value, [])
        return [self._failures[i] for i in indices]

    def get_by_trace_id(self, trace_id: str) -> List[FailureRecord]:
        """Return all failure records for a specific trace."""
        indices = self._index_by_trace.get(trace_id, [])
        return [self._failures[i] for i in indices]

    def get_pending_recoveries(self) -> List[FailureRecord]:
        """Return all failure records with pending recovery."""
        return self.get_by_recovery_status(RecoveryStatus.PENDING)

    def get_in_progress_recoveries(self) -> List[FailureRecord]:
        """Return all failure records with in-progress recovery."""
        return self.get_by_recovery_status(RecoveryStatus.IN_PROGRESS)

    def get_all(self) -> List[FailureRecord]:
        """Return all failure records in chronological order."""
        return list(self._failures)

    def get_critical_failures(self) -> List[FailureRecord]:
        """Return all failures with CRITICAL severity."""
        return [f for f in self._failures if f.severity == SeverityLevel.CRITICAL]

    def generate_summary(self, entity_id: str = "all") -> FailureSummary:
        """
        Generate a FailureSummary for an entity.

        Args:
            entity_id: Entity to summarize (default "all" for global summary)

        Returns:
            FailureSummary with aggregate statistics and recovery success rate
        """
        import uuid
        from datetime import datetime, timezone

        failures = self._failures  # Global summary
        generated_at = datetime.now(timezone.utc).isoformat()

        by_type: Dict[str, int] = {}
        by_severity: Dict[str, int] = {}
        by_status: Dict[str, int] = {}
        critical_failure_ids: List[str] = []

        completed_count = 0
        failed_count = 0

        for f in failures:
            # Count by type
            type_key = f.failure_type.value
            by_type[type_key] = by_type.get(type_key, 0) + 1

            # Count by severity
            severity_key = f.severity.value
            by_severity[severity_key] = by_severity.get(severity_key, 0) + 1

            # Count by status
            status_key = f.recovery_status.value
            by_status[status_key] = by_status.get(status_key, 0) + 1

            # Track critical failures
            if f.severity == SeverityLevel.CRITICAL:
                critical_failure_ids.append(f.failure_id)

            # Count completed/failed for success rate
            if f.recovery_status == RecoveryStatus.COMPLETED:
                completed_count += 1
            elif f.recovery_status == RecoveryStatus.FAILED:
                failed_count += 1

        # Calculate recovery success rate
        total_resolved = completed_count + failed_count
        recovery_success_rate = completed_count / total_resolved if total_resolved > 0 else 0.0

        # Compute deterministic hash
        hash_input = json.dumps({
            "entity_id": entity_id,
            "total_failures": len(failures),
            "by_type": by_type,
            "by_severity": by_severity,
            "by_status": by_status,
            "recovery_success_rate": recovery_success_rate,
            "generated_at": generated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return FailureSummary(
            summary_id=f"summary_{uuid.uuid4().hex[:16]}",
            generated_at=generated_at,
            total_failures=len(failures),
            by_type=by_type,
            by_severity=by_severity,
            by_recovery_status=by_status,
            recovery_success_rate=recovery_success_rate,
            critical_failures=critical_failure_ids,
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_FAILURE_LOG_STORE = FailureLogStore()


def get_failure_log_store() -> FailureLogStore:
    """Get the failure log store singleton."""
    return _FAILURE_LOG_STORE
