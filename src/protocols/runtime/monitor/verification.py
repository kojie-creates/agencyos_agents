"""AssuranceStatus + VerificationResult.

WQ-UNI-3376 AC: "Monitor verification status is representable as
current, stale, failed, saturated, or unknown."
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Optional


class AssuranceStatus(str, Enum):
    """Five-state monitor verification status.

    - ``current``    — verification ran within freshness window; checks passed.
    - ``stale``      — last verification older than freshness window.
    - ``failed``     — last verification ran but checks did not pass.
    - ``saturated``  — monitor exceeded throughput capacity; signal may be lossy.
    - ``unknown``    — no verification has been recorded for this monitor.

    Downstream consumers MUST NOT imply full assurance from any state
    other than ``current``. See :func:`runtime.monitor.policy.assured_verdict_allowed`.
    """

    current = "current"
    stale = "stale"
    failed = "failed"
    saturated = "saturated"
    unknown = "unknown"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class VerificationResult:
    """Single verification record for a monitor target.

    Evidence map is intentionally open; producers attach freshness ts,
    sample sizes, recalibration markers, throughput counters, etc.
    """

    monitor_id: str
    target: "MonitorTarget"  # forward ref to avoid circular import
    status: AssuranceStatus
    observed_at: str = field(default_factory=_now_iso)
    evidence: Mapping[str, Any] = field(default_factory=dict)
    notes: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.monitor_id:
            raise ValueError("monitor_id must be non-empty")

    def to_dict(self) -> dict:
        return {
            "monitor_id": self.monitor_id,
            "target": self.target.value,
            "status": self.status.value,
            "observed_at": self.observed_at,
            "evidence": dict(self.evidence),
            "notes": self.notes,
        }
