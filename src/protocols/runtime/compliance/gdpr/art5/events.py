"""
GDPR Art 5 Breach Event Types — WQ-UNI-365.

Defines breach event types emitted by Art 5 validators.
StorageLimitationBreach is emitted when retention period exceeded,
triggering Art 17 proactive erasure workflow.

Regulatory basis:
  - GDPR Art 5(1)(e) — storage limitation principle
  - GDPR Art 17 — right to erasure ("right to be forgotten")
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# StorageLimitationBreach
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StorageLimitationBreach:
    """
    Breach event emitted by StorageLimitationValidator when retention
    period exceeded.

    Consumed by: Art 17 (WQ-UNI-366) — right to erasure trigger.

    Payload fields:
      processing_activity_id: The assessed processing activity.
      retention_days:          Actual retention period in days.
      policy_limit_days:       Maximum permitted retention under policy.
      breach_detected_at:     ISO8601 UTC detection timestamp.
    """
    processing_activity_id: str
    retention_days: int
    policy_limit_days: int
    breach_detected_at: str

    @property
    def event_type(self) -> str:
        return "storage_limitation_breach"

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "processing_activity_id": self.processing_activity_id,
            "retention_days": self.retention_days,
            "policy_limit_days": self.policy_limit_days,
            "breach_detected_at": self.breach_detected_at,
        }


def emit_storage_limitation_breach(
    processing_activity_id: str,
    retention_days: int,
    policy_limit_days: int,
    event_time: Optional[str] = None,
) -> StorageLimitationBreach:
    """
    Factory for StorageLimitationBreach events.

    Parameters
    ----------
    processing_activity_id:
        Identifier of the processing activity with exceeded retention.
    retention_days:
        Actual retention period in days.
    policy_limit_days:
        Maximum permitted retention under the applicable policy.
    event_time:
        ISO8601 UTC timestamp; defaults to now.

    Returns
    -------
    StorageLimitationBreach
    """
    if event_time is None:
        event_time = datetime.now(timezone.utc).isoformat()
    return StorageLimitationBreach(
        processing_activity_id=processing_activity_id,
        retention_days=retention_days,
        policy_limit_days=policy_limit_days,
        breach_detected_at=event_time,
    )