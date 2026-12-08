# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/retention_limits_schema.py -- WQ-UNI-390

PIPEDA Retention Limits — Schema Definitions.

PIPEDA Schedule 1(5) Limiting Use, Disclosure, and Retention: personal
information must not be used or disclosed for purposes other than those
for which it was collected, except with consent or as required by law.
Personal information must be retained only as long as necessary.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - PIPEDA (Personal Information Protection and Electronic Documents Act)
    - Schedule 1(5): Limiting Use, Disclosure, and Retention
    - In force since 2000, amended 2015
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Retention Compliance Status
# ---------------------------------------------------------------------------

class PIPEDARetentionStatus(str, Enum):
    """
    PIPEDA retention compliance status.

    Values:
        COMPLIANT       — Retention within limits
        EXCESSIVE       — Retention exceeds permitted period
        UNDER_REVIEW    — Retention period under assessment
    """
    COMPLIANT = "compliant"
    EXCESSIVE = "excessive"
    UNDER_REVIEW = "under_review"


# ---------------------------------------------------------------------------
# Retention Compliance Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDARetentionComplianceResult:
    """
    Immutable record of PIPEDA retention compliance assessment.

    Fields:
        data_category:     Category of personal information.
        retention_period:   Actual retention period in days.
        permitted_period:   Maximum permitted retention period in days.
        status:             PIPEDARetentionStatus determination.
        assessed_at:        ISO8601 UTC timestamp of assessment.

    Admissibility rules:
        - retention_period and permitted_period are non-negative integers (days)
        - status is COMPLIANT when retention_period <= permitted_period
        - assessed_at must be ISO8601 UTC
    """
    data_category: str
    retention_period: int
    permitted_period: int
    status: PIPEDARetentionStatus
    assessed_at: str

    def __post_init__(self) -> None:
        if self.retention_period < 0:
            raise ValueError(
                f"retention_period must be non-negative, got {self.retention_period}"
            )
        if self.permitted_period < 0:
            raise ValueError(
                f"permitted_period must be non-negative, got {self.permitted_period}"
            )

    def to_dict(self) -> dict:
        return {
            "data_category": self.data_category,
            "retention_period": self.retention_period,
            "permitted_period": self.permitted_period,
            "status": self.status.value,
            "assessed_at": self.assessed_at,
        }


# ---------------------------------------------------------------------------
# Retention Policy Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDARetentionPolicyRecord:
    """
    Immutable record of an applied retention policy.

    Fields:
        data_category:     Category of personal information.
        retention_period:  The retention period applied (in days).
        applied_at:        ISO8601 UTC timestamp when policy was applied.
        policy_basis:      Regulatory basis for the retention period.

    Admissibility rules:
        - retention_period is non-negative integer (days)
        - applied_at must be ISO8601 UTC
    """
    data_category: str
    retention_period: int
    applied_at: str
    policy_basis: str

    def to_dict(self) -> dict:
        return {
            "data_category": self.data_category,
            "retention_period": self.retention_period,
            "applied_at": self.applied_at,
            "policy_basis": self.policy_basis,
        }
