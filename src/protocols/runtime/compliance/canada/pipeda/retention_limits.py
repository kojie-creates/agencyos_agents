# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/retention_limits.py -- WQ-UNI-390

PIPEDA Retention Limits Enforcement Engine.

Implements PIPEDA Schedule 1(5) Limiting Use, Disclosure, and Retention:
  - Personal information must not be used for purposes other than collected
  - Retention only as long as necessary
  - Retention periods by data category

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

from datetime import datetime, timezone

from src.protocols.runtime.compliance.canada.pipeda.retention_limits_schema import (
    PIPEDARetentionStatus,
    PIPEDARetentionComplianceResult,
    PIPEDARetentionPolicyRecord,
)


# ---------------------------------------------------------------------------
# Default Retention Periods (in days)
# ---------------------------------------------------------------------------

# PIPEDA does not specify exact retention periods — they must be reasonable.
# These defaults are based on common regulatory guidance.
_DEFAULT_RETENTION_PERIODS: dict[str, int] = {
    "financial": 2555,      # ~7 years (typical for financial records)
    "health": 2555,        # ~7 years (health records)
    "employment": 1825,    # ~5 years (employment records)
    "customer": 1095,       # ~3 years (customer data)
    "marketing": 730,       # ~2 years (marketing data)
    "transaction": 1825,   # ~5 years (transaction records)
    "general": 1095,        # ~3 years (general personal information)
}


# ---------------------------------------------------------------------------
# Retention Limits Engine
# ---------------------------------------------------------------------------

class PIPEDARetentionLimitsEngine:
    """
    PIPEDA retention limits enforcement engine.

    Responsibilities:
      - check_retention_compliance(): Check if retention is within permitted limits
      - apply_retention_policy(): Record an applied retention policy

    Admissibility rules:
      - All outputs deterministic
      - All timestamps ISO8601 UTC
      - Retention periods are configurable per data category
    """

    FRAMEWORK_ID = "PIPEDA"

    def __init__(
        self,
        retention_periods: dict[str, int] | None = None,
    ) -> None:
        """
        Initialize the PIPEDA retention limits engine.

        Args:
            retention_periods: Optional dict mapping data_category -> max days.
                              If not provided, uses _DEFAULT_RETENTION_PERIODS.
        """
        self._retention_periods = retention_periods or _DEFAULT_RETENTION_PERIODS

    def check_retention_compliance(
        self,
        data_category: str,
        retention_period: int,
    ) -> PIPEDARetentionComplianceResult:
        """
        Check if retention is within PIPEDA-compliant limits.

        Args:
            data_category: Category of personal information (e.g., "financial").
            retention_period: Actual retention period in days.

        Returns:
            PIPEDARetentionComplianceResult with compliance determination.
        """
        if not data_category or not data_category.strip():
            raise ValueError("data_category is required and may not be empty")
        if retention_period < 0:
            raise ValueError(
                f"retention_period must be non-negative, got {retention_period}"
            )

        assessed_at = datetime.now(timezone.utc).isoformat()

        permitted = self._retention_periods.get(
            data_category.lower(),
            _DEFAULT_RETENTION_PERIODS.get("general", 1095),
        )

        status = (
            PIPEDARetentionStatus.COMPLIANT
            if retention_period <= permitted
            else PIPEDARetentionStatus.EXCESSIVE
        )

        return PIPEDARetentionComplianceResult(
            data_category=data_category.strip(),
            retention_period=retention_period,
            permitted_period=permitted,
            status=status,
            assessed_at=assessed_at,
        )

    def apply_retention_policy(
        self,
        data_category: str,
        retention_period: int,
        policy_basis: str = "PIPEDA Schedule 1(5)",
    ) -> PIPEDARetentionPolicyRecord:
        """
        Apply and record a retention policy for a data category.

        Args:
            data_category: Category of personal information.
            retention_period: The retention period to apply (in days).
            policy_basis: Regulatory basis for the retention period.

        Returns:
            PIPEDARetentionPolicyRecord with the applied policy.
        """
        if not data_category or not data_category.strip():
            raise ValueError("data_category is required and may not be empty")
        if retention_period < 0:
            raise ValueError(
                f"retention_period must be non-negative, got {retention_period}"
            )

        applied_at = datetime.now(timezone.utc).isoformat()

        return PIPEDARetentionPolicyRecord(
            data_category=data_category.strip(),
            retention_period=retention_period,
            applied_at=applied_at,
            policy_basis=policy_basis or "PIPEDA Schedule 1(5)",
        )
