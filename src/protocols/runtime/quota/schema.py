"""
runtime/quota/schema.py — WQ-346.

Frozen dataclasses for quota configuration and decision artifacts.
Standard library only.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class QuotaConfig:
    """
    Configuration for a single quota dimension.

    Fields:
        resource_type: Logical resource being counted (e.g. "workflow_submission").
        limit:         Maximum number of units allowed for this org in the
                       current period.  A value of -1 means unlimited.
        period_label:  Human-readable label for the quota period (e.g. "daily",
                       "monthly", "total"). Informational only — the enforcer
                       does not reset counters automatically; callers must call
                       QuotaStore.reset() on period rollover.
    """

    resource_type: str
    limit: int
    period_label: str = "total"

    def __post_init__(self) -> None:
        if self.limit < -1:
            raise ValueError(
                f"QuotaConfig.limit must be >= -1, got {self.limit}"
            )

    def to_dict(self) -> dict:
        return {
            "resource_type": self.resource_type,
            "limit": self.limit,
            "period_label": self.period_label,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "QuotaConfig":
        return cls(
            resource_type=d["resource_type"],
            limit=d["limit"],
            period_label=d.get("period_label", "total"),
        )


@dataclass(frozen=True)
class QuotaDecision:
    """
    Outcome record produced by QuotaEnforcer.check().

    Fields:
        org_id:        Organisation that submitted the request.
        resource_type: Quota dimension that was evaluated.
        allowed:       True if the submission was permitted.
        current:       Counter value at decision time (after increment when
                       allowed, or at rejection point when denied).
        limit:         Configured limit at decision time.
        reason:        Human-readable explanation string.
    """

    org_id: str
    resource_type: str
    allowed: bool
    current: int
    limit: int
    reason: str

    def to_dict(self) -> dict:
        return {
            "org_id": self.org_id,
            "resource_type": self.resource_type,
            "allowed": self.allowed,
            "current": self.current,
            "limit": self.limit,
            "reason": self.reason,
        }


class QuotaExceededError(Exception):
    """
    Raised by QuotaEnforcer.check() when a submission would exceed the
    configured quota limit for an org/resource dimension.

    Attributes:
        org_id:        Organisation whose quota was exceeded.
        resource_type: Quota dimension that was exceeded.
        limit:         Configured limit.
        current:       Counter value at the time of rejection (before increment).
        decision:      The full QuotaDecision artifact.
    """

    def __init__(self, decision: "QuotaDecision") -> None:
        self.org_id = decision.org_id
        self.resource_type = decision.resource_type
        self.limit = decision.limit
        self.current = decision.current
        self.decision = decision
        super().__init__(
            f"Quota exceeded for org '{self.org_id}' on "
            f"'{self.resource_type}': {self.current}/{self.limit}"
        )
