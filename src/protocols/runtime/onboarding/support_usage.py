"""
WQ-UNI-153 — Support Usage Tracking & Threshold Enforcement.

Implements usage tracking and threshold enforcement for support requests.
Tracks user support requests by type and enforces tier-based daily limits.

Depends on: AccessTier from tier_access.py

Admissibility rules enforced:
  1. All dataclasses frozen for determinism guarantee.
  2. All timestamps are ISO8601 UTC.
  3. Thresholds are per (user_id, request_type) pair.
  4. In-memory store matching hipaa_npp pattern.

Default Thresholds (requests/day):
  FREE:        10
  STANDARD:    100
  PROFESSIONAL: 1000
  ENTERPRISE:  10000
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Dict, List, Optional

from .tier_access import AccessTier


class ThresholdViolationKind(str, Enum):
    """
    Enumeration of threshold violation types for support usage.

    Values:
        QUOTA_EXCEEDED:     User has exceeded their daily quota limit.
        RATE_LIMIT_EXCEEDED: User has exceeded rate limit (requests per minute).
        TIER_MISMATCH:      User attempted to access a tier-restricted feature.
    """
    QUOTA_EXCEEDED = "quota_exceeded"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    TIER_MISMATCH = "tier_mismatch"


# ---------------------------------------------------------------------------
# Default Thresholds
# ---------------------------------------------------------------------------

DEFAULT_THRESHOLDS: Dict[AccessTier, int] = {
    AccessTier.FREE: 10,
    AccessTier.STANDARD: 100,
    AccessTier.PROFESSIONAL: 1000,
    AccessTier.ENTERPRISE: 10000,
}


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SupportUsageRecord:
    """
    Immutable record of a support request event.

    Fields:
        user_id:       Unique identifier of the user making the request.
        request_type:  Type of support request (e.g. "chat", "email", "phone").
        used_at:       ISO8601 UTC timestamp of the request.
        tier:          AccessTier of the user at time of request.
    """
    user_id: str
    request_type: str
    used_at: str
    tier: AccessTier

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "request_type": self.request_type,
            "used_at": self.used_at,
            "tier": self.tier.value,
        }


@dataclass(frozen=True)
class UsageThreshold:
    """
    Immutable threshold configuration for a tier and request type.

    Fields:
        tier:          The AccessTier this threshold applies to.
        request_type:  Type of support request (e.g. "chat", "email").
        daily_limit:   Maximum number of requests allowed per day.
    """
    tier: AccessTier
    request_type: str
    daily_limit: int

    def to_dict(self) -> dict:
        return {
            "tier": self.tier.value,
            "request_type": self.request_type,
            "daily_limit": self.daily_limit,
        }


@dataclass(frozen=True)
class UsageThresholdResult:
    """
    Immutable result of a threshold check.

    Fields (new canonical format):
        evaluation_id:    Unique identifier for this evaluation.
        user_id:          Unique identifier of the user.
        threshold_name:   Name of the threshold being evaluated.
        current_usage:    Current usage count.
        threshold_limit:  Daily threshold limit.
        exceeded:         True if current_usage >= threshold_limit; False otherwise.
        violation_kind:   Type of violation (optional).
        evaluated_at:     ISO8601 UTC timestamp of evaluation.

    Fields (legacy format - for backwards compatibility):
        request_type:     Type of support request (alias for threshold_name).
        usage_count:      Current usage count (alias for current_usage).
        threshold:        Daily threshold limit (alias for threshold_limit).
    """
    # Canonical fields (used by support_escalation.py)
    evaluation_id: str = ""
    user_id: str = ""
    threshold_name: str = ""
    current_usage: int = 0
    threshold_limit: int = 0
    exceeded: bool = False
    violation_kind: Optional[ThresholdViolationKind] = None
    evaluated_at: str = ""
    # Legacy fields (used by test_support_usage.py)
    request_type: str = ""
    usage_count: int = 0
    threshold: int = 0

    def __post_init__(self) -> None:
        """Sync fields between canonical and legacy formats."""
        object.__setattr__(self, "evaluated_at", self.evaluated_at or datetime.now(timezone.utc).isoformat())
        # Sync legacy -> canonical if legacy provided but canonical not
        if self.request_type and not self.threshold_name:
            object.__setattr__(self, "threshold_name", self.request_type)
        if self.usage_count and not self.current_usage:
            object.__setattr__(self, "current_usage", self.usage_count)
        if self.threshold and not self.threshold_limit:
            object.__setattr__(self, "threshold_limit", self.threshold)
        # Sync canonical -> legacy if canonical provided but legacy not
        if self.threshold_name and not self.request_type:
            object.__setattr__(self, "request_type", self.threshold_name)
        if self.current_usage and not self.usage_count:
            object.__setattr__(self, "usage_count", self.current_usage)
        if self.threshold_limit and not self.threshold:
            object.__setattr__(self, "threshold", self.threshold_limit)

    def to_dict(self) -> dict:
        return {
            "evaluation_id": self.evaluation_id,
            "user_id": self.user_id,
            "threshold_name": self.threshold_name,
            "current_usage": self.current_usage,
            "threshold_limit": self.threshold_limit,
            "exceeded": self.exceeded,
            "violation_kind": self.violation_kind.value if self.violation_kind else None,
            "evaluated_at": self.evaluated_at,
            # Legacy fields for backwards compatibility
            "request_type": self.request_type,
            "usage_count": self.usage_count,
            "threshold": self.threshold,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class SupportUsageStore:
    """
    In-memory, thread-safe store for SupportUsageRecord.

    Supports write and lookup by user_id and request_type.
    No persistence layer — in-memory only, matching the NPPStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[SupportUsageRecord] = []

    def record_usage(self, record: SupportUsageRecord) -> None:
        """Store a usage record."""
        with self._lock:
            self._records.append(record)

    def get_usage_by_user(self, user_id: str) -> List[SupportUsageRecord]:
        """Return all usage records for the given user."""
        with self._lock:
            return [r for r in self._records if r.user_id == user_id]

    def get_usage_by_user_and_type(
        self, user_id: str, request_type: str
    ) -> List[SupportUsageRecord]:
        """Return all usage records for the given user and request type."""
        with self._lock:
            return [
                r for r in self._records
                if r.user_id == user_id and r.request_type == request_type
            ]

    def get_usage_today(
        self, user_id: str, request_type: str
    ) -> List[SupportUsageRecord]:
        """Return usage records for the given user and request type today."""
        today = datetime.now(timezone.utc).date()
        with self._lock:
            result = []
            for r in self._records:
                if r.user_id == user_id and r.request_type == request_type:
                    record_date = datetime.fromisoformat(r.used_at).date()
                    if record_date == today:
                        result.append(r)
            return result

    def list_all_records(self) -> List[SupportUsageRecord]:
        """Return all usage records."""
        with self._lock:
            return list(self._records)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class SupportUsageTracker:
    """
    Orchestrates support usage recording and threshold enforcement.

    Responsibilities:
      - record(): Record a support request and persist to store.
      - check_threshold(): Check if user has exceeded their daily threshold.
      - get_usage(): Retrieve usage history for a user.

    All operations write to the provided SupportUsageStore.
    Thresholds are tier-based and enforced per (user_id, request_type) pair.
    """

    def __init__(
        self,
        store: SupportUsageStore,
        thresholds: Dict[AccessTier, int] | None = None
    ) -> None:
        self._store = store
        self._thresholds = thresholds or DEFAULT_THRESHOLDS.copy()

    def record(
        self,
        user_id: str,
        request_type: str,
        tier: AccessTier
    ) -> SupportUsageRecord:
        """
        Record a support request.

        Args:
            user_id:       Unique identifier of the user.
            request_type:  Type of support request.
            tier:          AccessTier of the user.

        Returns:
            The persisted SupportUsageRecord.
        """
        record = SupportUsageRecord(
            user_id=user_id,
            request_type=request_type,
            used_at=datetime.now(timezone.utc).isoformat(),
            tier=tier,
        )
        self._store.record_usage(record)
        return record

    def check_threshold(
        self,
        user_id: str,
        request_type: str
    ) -> UsageThresholdResult:
        """
        Check if user has exceeded their daily threshold for a request type.

        Args:
            user_id:       Unique identifier of the user.
            request_type:  Type of support request.

        Returns:
            UsageThresholdResult with current usage, threshold, and exceeded flag.
        """
        import uuid
        today_records = self._store.get_usage_today(user_id, request_type)
        usage_count = len(today_records)

        # Determine tier from most recent record, default to FREE
        if today_records:
            tier = today_records[-1].tier
        else:
            # Check all-time records for tier
            all_records = self._store.get_usage_by_user(user_id)
            tier = all_records[-1].tier if all_records else AccessTier.FREE

        threshold = self._thresholds.get(tier, DEFAULT_THRESHOLDS[AccessTier.FREE])
        exceeded = usage_count >= threshold

        return UsageThresholdResult(
            evaluation_id=str(uuid.uuid4()),
            user_id=user_id,
            threshold_name=f"{request_type}_daily",
            current_usage=usage_count,
            threshold_limit=threshold,
            exceeded=exceeded,
            request_type=request_type,
            usage_count=usage_count,
            threshold=threshold,
        )

    def get_usage(self, user_id: str) -> List[SupportUsageRecord]:
        """
        Retrieve all usage records for a user.

        Args:
            user_id: Unique identifier of the user.

        Returns:
            List of SupportUsageRecord for the user.
        """
        return self._store.get_usage_by_user(user_id)
