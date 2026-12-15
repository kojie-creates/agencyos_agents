"""
WQ-UNI-041 — Runtime Behavioral Drift Detection: Baseline Storage

Append-only baseline storage for drift detection.

Baselines are stored in runtime_state/diagnostics/drift_baselines.jsonl
Each baseline record is immutable — updates create new records.

Baseline lifecycle:
  - CREATED: baseline established with expected value and threshold
  - ACTIVE: baseline within TTL, available for comparison
  - STALE: baseline exceeds TTL without refresh
  - SUPERSEDED: newer baseline exists for same metric_type + trace_id key
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .drift_events import DriftCondition, DriftEvent


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_BASELINE_PATH = _PROJECT_ROOT / "runtime_state" / "diagnostics" / "drift_baselines.jsonl"


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class BaselineRecord:
    """
    A single baseline record for drift comparison.

    Fields:
        baseline_id: Unique identifier (UUID)
        trace_id: Correlation to causal trace
        metric_type: Type of metric (e.g., "outcome_hash", "latency_ms")
        expected_value: Expected value (hash or numeric baseline)
        threshold: Drift threshold (e.g., 0.05 for 5% variance)
        ttl_days: Time-to-live in days before STALE_BASELINE
        created_at: ISO8601 timestamp
        created_by: Actor who established baseline
        runpack_id: Optional associated runpack
        workflow_version_id: Optional workflow version association
    """
    baseline_id: str
    trace_id: str
    metric_type: str
    expected_value: str
    threshold: float
    ttl_days: int
    created_at: str
    created_by: str
    runpack_id: Optional[str] = None
    workflow_version_id: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "baseline_id": self.baseline_id,
            "trace_id": self.trace_id,
            "metric_type": self.metric_type,
            "expected_value": self.expected_value,
            "threshold": self.threshold,
            "ttl_days": self.ttl_days,
            "created_at": self.created_at,
            "created_by": self.created_by,
            "runpack_id": self.runpack_id,
            "workflow_version_id": self.workflow_version_id,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "BaselineRecord":
        return cls(
            baseline_id=d["baseline_id"],
            trace_id=d["trace_id"],
            metric_type=d["metric_type"],
            expected_value=d["expected_value"],
            threshold=d["threshold"],
            ttl_days=d["ttl_days"],
            created_at=d["created_at"],
            created_by=d["created_by"],
            runpack_id=d.get("runpack_id"),
            workflow_version_id=d.get("workflow_version_id"),
        )


# ---------------------------------------------------------------------------
# Storage operations
# ---------------------------------------------------------------------------

def _ensure_dir() -> None:
    """Ensure the baseline storage directory exists."""
    _BASELINE_PATH.parent.mkdir(parents=True, exist_ok=True)


def _load_all() -> list[BaselineRecord]:
    """Load all baseline records from JSONL file."""
    if not _BASELINE_PATH.exists():
        return []

    records = []
    with open(_BASELINE_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
                records.append(BaselineRecord.from_dict(raw))
            except (json.JSONDecodeError, KeyError):
                continue  # skip malformed lines
    return records


def _append_record(record: BaselineRecord) -> None:
    """Append a single baseline record (append-only)."""
    _ensure_dir()
    with open(_BASELINE_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record.to_dict()) + "\n")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_baseline(
    *,
    trace_id: str,
    metric_type: str,
    expected_value: str,
    threshold: float = 0.05,
    ttl_days: int = 30,
    created_by: str,
    runpack_id: Optional[str] = None,
    workflow_version_id: Optional[str] = None,
) -> BaselineRecord:
    """
    Create a new baseline record.

    Baselines are immutable — this always creates a new record.
    """
    record = BaselineRecord(
        baseline_id=str(uuid.uuid4()),
        trace_id=trace_id,
        metric_type=metric_type,
        expected_value=expected_value,
        threshold=threshold,
        ttl_days=ttl_days,
        created_at=datetime.now(timezone.utc).isoformat(),
        created_by=created_by,
        runpack_id=runpack_id,
        workflow_version_id=workflow_version_id,
    )
    _append_record(record)
    return record


def get_active_baseline(
    trace_id: str,
    metric_type: str,
    now: Optional[datetime] = None,
) -> Optional[BaselineRecord]:
    """
    Get the most recent active baseline for a trace_id + metric_type pair.

    Returns None if:
      - No baseline exists for this key
      - All baselines are stale (exceeded TTL)

    Args:
        trace_id: The trace identifier
        metric_type: The metric type
        now: Reference datetime (defaults to now UTC)
    """
    if now is None:
        now = datetime.now(timezone.utc)

    records = _load_all()
    # Filter to matching key
    matching = [
        r for r in records
        if r.trace_id == trace_id and r.metric_type == metric_type
    ]

    if not matching:
        return None

    # Sort by created_at descending, take most recent
    matching.sort(key=lambda r: r.created_at, reverse=True)
    latest = matching[0]

    # Check TTL
    created = datetime.fromisoformat(latest.created_at)
    expires = created + timedelta(days=latest.ttl_days)

    if now > expires:
        return None  # stale

    return latest


def get_baseline_history(
    trace_id: str,
    metric_type: str,
) -> list[BaselineRecord]:
    """
    Get all baselines (including stale) for a trace_id + metric_type pair.

    Returns list sorted by created_at ascending (chronological order).
    """
    records = _load_all()
    matching = [
        r for r in records
        if r.trace_id == trace_id and r.metric_type == metric_type
    ]
    matching.sort(key=lambda r: r.created_at)
    return matching


def detect_stale_baselines(
    now: Optional[datetime] = None,
) -> list[DriftEvent]:
    """
    Scan all baselines and emit STALE_BASELINE events for expired ones.

    Args:
        now: Reference datetime (defaults to now UTC)

    Returns:
        List of DriftEvent with condition=STALE_BASELINE
    """
    if now is None:
        now = datetime.now(timezone.utc)

    records = _load_all()
    events = []

    for record in records:
        created = datetime.fromisoformat(record.created_at)
        expires = created + timedelta(days=record.ttl_days)

        if now > expires:
            events.append(DriftEvent(
                event_id=f"stale_{record.baseline_id}",
                trace_id=record.trace_id,
                baseline_id=record.baseline_id,
                metric_type=record.metric_type,
                condition=DriftCondition.STALE_BASELINE,
                expected_value=record.expected_value,
                actual_value=f"expired_{record.created_at}",
                drift_magnitude=None,
                detected_at=now.isoformat(),
                actor="drift_baseline",
            ))

    return events
