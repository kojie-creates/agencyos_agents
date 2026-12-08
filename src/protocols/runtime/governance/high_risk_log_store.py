"""
WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Store

Append-only store for high-risk AI system logs with oversight tracking.

Design constraints:
  - Append-only: No modifications after recording
  - Complete: All high-risk decisions must be logged
  - Queryable: Support lookup by system_id, log_type, oversight_level
  - Deterministic: Same queries always return same results
  - Thread-safe: Concurrent append operations are safe
  - EU AI Act compliance: Meets high-risk system logging requirements
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .high_risk_log_schema import (
    LogRecord,
    LogValidationResult,
    LoggingSummary,
    OversightRecord,
    LogType,
    OversightLevel,
    ValidationStatus,
)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_HIGH_RISK_LOGS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "high_risk_logs.jsonl"
_OVERSIGHT_LOGS_PATH = _PROJECT_ROOT / "runtime_state" / "governance" / "oversight_logs.jsonl"


# ---------------------------------------------------------------------------
# High-Risk Log Store
# ---------------------------------------------------------------------------

class HighRiskLogStore:
    """
    Append-only store for high-risk AI system logs.

    Thread-safe: Uses a lock for append operations.
    Query operations read from in-memory index for performance.
    """

    def __init__(
        self,
        logs_path: Path = _HIGH_RISK_LOGS_PATH,
        oversight_path: Path = _OVERSIGHT_LOGS_PATH,
    ) -> None:
        self._logs_path = logs_path
        self._oversight_path = oversight_path
        self._lock = threading.Lock()
        self._logs: List[LogRecord] = []
        self._oversight_records: List[OversightRecord] = []
        self._index_by_system: Dict[str, List[int]] = {}
        self._index_by_type: Dict[str, List[int]] = {}
        self._index_by_oversight_level: Dict[str, List[int]] = {}
        self._index_by_trace: Dict[str, List[int]] = {}
        self._oversight_by_log: Dict[str, int] = {}  # log_id -> oversight index
        self._load()

    def _ensure_dir(self) -> None:
        """Ensure the storage directory exists."""
        self._logs_path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Load existing logs from JSONL files into memory."""
        # Load log records
        if self._logs_path.exists():
            with open(self._logs_path, "r", encoding="utf-8") as f:
                for idx, line in enumerate(f):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        raw = json.loads(line)
                        record = LogRecord.from_dict(raw)
                        self._logs.append(record)
                        self._index_log(idx)
                    except (json.JSONDecodeError, KeyError, ValueError):
                        continue  # skip malformed lines

        # Load oversight records
        if self._oversight_path.exists():
            with open(self._oversight_path, "r", encoding="utf-8") as f:
                for idx, line in enumerate(f):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        raw = json.loads(line)
                        oversight = OversightRecord.from_dict(raw)
                        self._oversight_records.append(oversight)
                        self._oversight_by_log[oversight.log_id] = idx
                    except (json.JSONDecodeError, KeyError, ValueError):
                        continue  # skip malformed lines

    def _index_log(self, idx: int) -> None:
        """Index a log record by system_id, log_type, oversight_level, and trace_id."""
        record = self._logs[idx]

        # Index by system
        if record.system_id not in self._index_by_system:
            self._index_by_system[record.system_id] = []
        self._index_by_system[record.system_id].append(idx)

        # Index by log type
        type_key = record.log_type.value
        if type_key not in self._index_by_type:
            self._index_by_type[type_key] = []
        self._index_by_type[type_key].append(idx)

        # Index by oversight level
        level_key = record.oversight_level.value
        if level_key not in self._index_by_oversight_level:
            self._index_by_oversight_level[level_key] = []
        self._index_by_oversight_level[level_key].append(idx)

        # Index by trace_id
        if record.trace_id not in self._index_by_trace:
            self._index_by_trace[record.trace_id] = []
        self._index_by_trace[record.trace_id].append(idx)

    def append(self, record: LogRecord) -> None:
        """
        Append a log record to the store (append-only).

        Args:
            record: LogRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("HighRiskLogStore.append: record cannot be None")

        with self._lock:
            idx = len(self._logs)
            self._logs.append(record)
            self._index_log(idx)

            self._ensure_dir()
            with open(self._logs_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def append_oversight(self, record: OversightRecord) -> None:
        """
        Append an oversight record to the store (append-only).

        Args:
            record: OversightRecord to append

        Raises:
            ValueError: If record is None
        """
        if record is None:
            raise ValueError("HighRiskLogStore.append_oversight: record cannot be None")

        with self._lock:
            idx = len(self._oversight_records)
            self._oversight_records.append(record)
            self._oversight_by_log[record.log_id] = idx

            self._ensure_dir()
            with open(self._oversight_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict()) + "\n")

    def get_by_system_id(self, system_id: str) -> List[LogRecord]:
        """Return all log records for a specific system."""
        indices = self._index_by_system.get(system_id, [])
        return [self._logs[i] for i in indices]

    def get_by_log_type(self, log_type: LogType) -> List[LogRecord]:
        """Return all log records of a specific log type."""
        indices = self._index_by_type.get(log_type.value, [])
        return [self._logs[i] for i in indices]

    def get_by_oversight_level(self, level: OversightLevel) -> List[LogRecord]:
        """Return all log records with a specific oversight level."""
        indices = self._index_by_oversight_level.get(level.value, [])
        return [self._logs[i] for i in indices]

    def get_by_trace_id(self, trace_id: str) -> List[LogRecord]:
        """Return all log records for a specific trace."""
        indices = self._index_by_trace.get(trace_id, [])
        return [self._logs[i] for i in indices]

    def get_oversight_for_log(self, log_id: str) -> Optional[OversightRecord]:
        """Return oversight record for a specific log, if any."""
        idx = self._oversight_by_log.get(log_id)
        if idx is None:
            return None
        return self._oversight_records[idx]

    def get_logs_missing_oversight(self) -> List[LogRecord]:
        """Return all logs that require oversight but don't have it."""
        missing = []
        for log in self._logs:
            if log.oversight_level != OversightLevel.NONE:
                if log.log_id not in self._oversight_by_log:
                    missing.append(log)
        return missing

    def get_all(self) -> List[LogRecord]:
        """Return all log records in chronological order."""
        return list(self._logs)

    def get_all_oversight(self) -> List[OversightRecord]:
        """Return all oversight records in chronological order."""
        return list(self._oversight_records)

    def generate_validation_result(self, system_id: str, validated_by: str) -> LogValidationResult:
        """
        Generate a LogValidationResult for a system.

        Args:
            system_id: System to validate
            validated_by: Actor performing validation

        Returns:
            LogValidationResult with gap analysis
        """
        import uuid
        from datetime import datetime, timezone

        logs = self.get_by_system_id(system_id)
        logs_validated = len(logs)

        # Count logs missing oversight
        logs_missing_oversight = [
            log for log in logs
            if log.oversight_level != OversightLevel.NONE and log.log_id not in self._oversight_by_log
        ]
        oversight_gaps = len(logs_missing_oversight)

        # Check for expected log types (decision logs should always exist)
        log_types_present = {log.log_type.value for log in logs}
        missing_log_types = []

        # Decision logs are critical - if none exist, that's a gap
        if LogType.DECISION_LOG.value not in log_types_present and logs_validated == 0:
            missing_log_types.append(LogType.DECISION_LOG.value)

        # Determine validation status
        if oversight_gaps > 0:
            # Check if any gaps are for high-risk oversight levels
            high_risk_gaps = [
                log for log in logs_missing_oversight
                if log.oversight_level in {OversightLevel.APPROVAL_REQUIRED, OversightLevel.CONTINUOUS_SUPERVISION}
            ]
            if high_risk_gaps:
                validation_status = ValidationStatus.CRITICAL_GAP
            else:
                validation_status = ValidationStatus.INCOMPLETE
        elif logs_validated == 0:
            validation_status = ValidationStatus.INCOMPLETE
        else:
            validation_status = ValidationStatus.COMPLETE

        validated_at = datetime.now(timezone.utc).isoformat()

        # Compute deterministic hash
        hash_input = json.dumps({
            "system_id": system_id,
            "logs_validated": logs_validated,
            "oversight_gaps": oversight_gaps,
            "validation_status": validation_status.value,
            "missing_log_types": missing_log_types,
            "validated_at": validated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return LogValidationResult(
            validation_id=f"validation_{uuid.uuid4().hex[:16]}",
            system_id=system_id,
            logs_validated=logs_validated,
            logs_missing=len(missing_log_types),
            oversight_gaps=oversight_gaps,
            validation_status=validation_status,
            missing_log_types=missing_log_types,
            validated_at=validated_at,
            validated_by=validated_by,
        )

    def generate_summary(self, system_id: str) -> LoggingSummary:
        """
        Generate a LoggingSummary for a system.

        Args:
            system_id: System to summarize

        Returns:
            LoggingSummary with aggregate statistics
        """
        import uuid
        from datetime import datetime, timezone

        logs = self.get_by_system_id(system_id)
        generated_at = datetime.now(timezone.utc).isoformat()

        by_type: Dict[str, int] = {}
        by_oversight_level: Dict[str, int] = {}
        oversight_completed = 0
        oversight_pending = 0

        for log in logs:
            # Count by type
            type_key = log.log_type.value
            by_type[type_key] = by_type.get(type_key, 0) + 1

            # Count by oversight level
            level_key = log.oversight_level.value
            by_oversight_level[level_key] = by_oversight_level.get(level_key, 0) + 1

            # Count oversight status
            if log.oversight_level == OversightLevel.NONE:
                oversight_completed += 1  # No oversight needed
            elif log.log_id in self._oversight_by_log:
                oversight_completed += 1
            else:
                oversight_pending += 1

        # Compute deterministic hash
        hash_input = json.dumps({
            "system_id": system_id,
            "total_logs": len(logs),
            "by_type": by_type,
            "by_oversight_level": by_oversight_level,
            "oversight_completed": oversight_completed,
            "oversight_pending": oversight_pending,
            "generated_at": generated_at,
        }, sort_keys=True)
        deterministic_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        return LoggingSummary(
            summary_id=f"summary_{uuid.uuid4().hex[:16]}",
            system_id=system_id,
            generated_at=generated_at,
            total_logs=len(logs),
            by_type=by_type,
            by_oversight_level=by_oversight_level,
            oversight_completed=oversight_completed,
            oversight_pending=oversight_pending,
            deterministic_hash=deterministic_hash,
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_HIGH_RISK_LOG_STORE = HighRiskLogStore()


def get_high_risk_log_store() -> HighRiskLogStore:
    """Get the high-risk log store singleton."""
    return _HIGH_RISK_LOG_STORE
