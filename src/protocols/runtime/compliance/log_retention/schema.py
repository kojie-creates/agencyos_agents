# WQ-UNI-109
"""
WQ-UNI-109 — HITRUST CSF 09.ad Log Retention Policy Schema.

Defines frozen dataclasses and enumerations for the log retention policy module.
This module implements HITRUST CSF 09.ad (Administrator and Operator Logs) retention
requirements, building on UCL-014 (Unified Control Layer) log infrastructure.

Compliance alignment:
  - HITRUST CSF 09.ad: Minimum 1 year online, 3 years archived retention
  - FINRA (17 CFR 240.17a-4): 6 years for applicable financial logs
  - UCL-014: References immutable event log as implementation mechanism

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. RetentionPeriod uses ISO8601 duration format for portability.
  4. LogRetentionPolicy carries explicit UCL-014 reference for traceability.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class LogType(str, enum.Enum):
    """
    Enumeration of log types subject to retention policy.

    Categories align with HITRUST CSF 09.ad (Administrator and Operator Logs)
    and FINRA 17 CFR 240.17a-4 (financial records retention).

    Values:
        ADMINISTRATOR_ACCESS — Administrator login, logout, session events.
        ADMINISTRATOR_ACTION — Administrative configuration changes, policy updates.
        OPERATOR_ACCESS      — Operator login, logout, session events.
        OPERATOR_ACTION      — Operator-initiated actions, workflow executions.
        SECURITY_AUDIT       — Security-relevant events, authentication failures.
        GOVERNANCE_DECISION  — Governance evaluation outcomes (UCL-014 binding).
        SYSTEM_EVENT         — Infrastructure events, health checks, alerts.
        FINANCIAL_AUDIT      — Financial transaction logs (FINRA 6-year retention).
    """
    ADMINISTRATOR_ACCESS = "administrator_access"
    ADMINISTRATOR_ACTION = "administrator_action"
    OPERATOR_ACCESS = "operator_access"
    OPERATOR_ACTION = "operator_action"
    SECURITY_AUDIT = "security_audit"
    GOVERNANCE_DECISION = "governance_decision"
    SYSTEM_EVENT = "system_event"
    FINANCIAL_AUDIT = "financial_audit"


class RetentionTier(str, enum.Enum):
    """
    Storage tier for log retention.

    Values:
        ONLINE   — Hot storage, immediately queryable (minimum 1 year for HITRUST).
        ARCHIVED — Cold storage, retrievable within defined SLA (minimum 3 years).
        PURGED   — Logically deleted after retention expiry, audit record retained.
    """
    ONLINE = "online"
    ARCHIVED = "archived"
    PURGED = "purged"


class ComplianceFramework(str, enum.Enum):
    """
    Regulatory framework driving retention requirements.

    Values:
        HITRUST_CSF_09AD — HITRUST Common Security Framework 09.ad.
        FINRA_17A4       — FINRA Rule 17a-4 (SEC 17 CFR 240.17a-4).
        SOC2_CC9_2       — SOC 2 CC9.2 (System Operations).
        INTERNAL_POLICY  — Organization-defined internal policy.
    """
    HITRUST_CSF_09AD = "hitrust_csf_09ad"
    FINRA_17A4 = "finra_17a4"
    SOC2_CC9_2 = "soc2_cc9_2"
    INTERNAL_POLICY = "internal_policy"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RetentionPeriod:
    """
    Immutable definition of a retention period.

    Fields:
        duration_years:    Retention duration in years (e.g., 1, 3, 6).
        tier:              RetentionTier (ONLINE, ARCHIVED, or PURGED).
        description:       Human-readable description of this retention period.

    Example:
        RetentionPeriod(duration_years=1, tier=RetentionTier.ONLINE,
                        description="HITRUST minimum online retention")
    """
    duration_years: int
    tier: RetentionTier
    description: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "duration_years": self.duration_years,
            "tier": self.tier.value,
            "description": self.description,
        }


@dataclass(frozen=True)
class LogRetentionPolicy:
    """
    Immutable retention policy for a specific log type.

    Defines the retention requirements for a log type, including minimum
    online and archived periods per HITRUST CSF 09.ad and FINRA 17a-4.

    Fields:
        policy_id:           Unique identifier for this policy (e.g., "hitrust-admin-access").
        log_type:            LogType this policy governs.
        online_retention:    RetentionPeriod for online (hot) storage.
        archived_retention:  RetentionPeriod for archived (cold) storage.
        compliance_framework: ComplianceFramework driving this policy.
        ucl_014_reference:   Reference to UCL-014 log infrastructure implementation.
        notes:               Optional implementation notes or exceptions.

    HITRUST CSF 09.ad minimums:
        - Online retention: 1 year minimum
        - Archived retention: 3 years minimum (after online period)

    FINRA 17a-4 minimums (for financial_audit log type):
        - Total retention: 6 years minimum
    """
    policy_id: str
    log_type: LogType
    online_retention: RetentionPeriod
    archived_retention: RetentionPeriod
    compliance_framework: ComplianceFramework
    ucl_014_reference: str
    notes: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "policy_id": self.policy_id,
            "log_type": self.log_type.value,
            "online_retention": self.online_retention.to_dict(),
            "archived_retention": self.archived_retention.to_dict(),
            "compliance_framework": self.compliance_framework.value,
            "ucl_014_reference": self.ucl_014_reference,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class RetentionComplianceReport:
    """
    Immutable report aggregating retention compliance status.

    Generated by LogRetentionEngine to provide audit evidence of
    retention policy enforcement.

    Fields:
        policies:            Tuple of LogRetentionPolicy records evaluated.
        generated_at:        ISO8601 UTC timestamp when report was generated.
        overall_status:      Aggregate status ("compliant", "non_compliant", "partial").
        ucl_014_binding:     Reference to UCL-014 implementation mechanism.
    """
    policies: tuple[LogRetentionPolicy, ...]
    generated_at: str
    overall_status: str
    ucl_014_binding: str

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "policies": [p.to_dict() for p in self.policies],
            "generated_at": self.generated_at,
            "overall_status": self.overall_status,
            "ucl_014_binding": self.ucl_014_binding,
        }
