"""
Scheduled Reporting Schemas — WQ-UNI-222
========================================
Governed artifact — do not modify without architectural review.

Defines all dataclasses for the scheduled reporting subsystem per the
WQ-UNI-222 design contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
import uuid


# ---------------------------------------------------------------------------
# Report Types
# ---------------------------------------------------------------------------

class ReportType(str, Enum):
    COMPLIANCE_POSTURE = "compliance_posture"
    VIOLATION_SUMMARY = "violation_summary"
    EXCEPTION_ACTIVITY = "exception_activity"
    OWNERSHIP_COVERAGE = "ownership_coverage"


# ---------------------------------------------------------------------------
# Cadence
# ---------------------------------------------------------------------------

class CadenceType(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


@dataclass(frozen=True)
class ReportCadence:
    """
    Cadence specification for a scheduled report subscription.

    Attributes:
        cadence_type:     "daily" | "weekly" | "monthly"
        hour_utc:          0–23, default 2 (02:00 UTC)
        day_of_week:      0=Mon … 6=Sun; required for weekly
        day_of_month:      1–31; required for monthly; 0 = end-of-month
        timezone:          IANA tz e.g. "America/New_York"; default "UTC"
    """
    cadence_type: str
    hour_utc: int = 2
    day_of_week: Optional[int] = None
    day_of_month: Optional[int] = None
    timezone: str = "UTC"

    def __post_init__(self) -> None:
        if self.cadence_type not in (c.value for c in CadenceType):
            raise ValueError(
                f"cadence_type must be one of {[c.value for c in CadenceType]}; "
                f"got {self.cadence_type!r}"
            )
        if not (0 <= self.hour_utc <= 23):
            raise ValueError(f"hour_utc must be 0–23; got {self.hour_utc!r}")
        if self.cadence_type == CadenceType.WEEKLY.value:
            if self.day_of_week is None:
                raise ValueError("day_of_week required for weekly cadence")
            if not (0 <= self.day_of_week <= 6):
                raise ValueError("day_of_week must be 0–6 (Mon–Sun)")
        if self.cadence_type == CadenceType.MONTHLY.value:
            if self.day_of_month is None:
                raise ValueError("day_of_month required for monthly cadence")
            if not (0 <= self.day_of_month <= 31):
                raise ValueError("day_of_month must be 0 (end-of-month) or 1–31")


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------

class DeliveryMechanism(str, Enum):
    EMAIL = "email"
    WEBHOOK = "webhook"
    API_PULL = "api_pull"


@dataclass(frozen=True)
class ReportDeliveryConfig:
    """
    Delivery configuration for a scheduled report.

    Attributes:
        mechanism:               "email" | "webhook" | "api_pull"
        transport_id:            required for email/webhook; None for api_pull
        endpoint:                email address, webhook URL, or API pull path
        include_attachment:       for email: attach full JSON report
        retry_count:             0–3, default 2
        retry_interval_seconds:  60–3600, default 300
    """
    mechanism: str
    transport_id: Optional[str] = None
    endpoint: str = ""
    include_attachment: bool = False
    retry_count: int = 2
    retry_interval_seconds: int = 300

    def __post_init__(self) -> None:
        if self.mechanism not in (m.value for m in DeliveryMechanism):
            raise ValueError(
                f"mechanism must be one of {[m.value for m in DeliveryMechanism]}; "
                f"got {self.mechanism!r}"
            )
        if self.mechanism in (DeliveryMechanism.EMAIL.value, DeliveryMechanism.WEBHOOK.value):
            if not self.transport_id:
                raise ValueError(f"transport_id required for mechanism {self.mechanism!r}")
        if not (0 <= self.retry_count <= 3):
            raise ValueError(f"retry_count must be 0–3; got {self.retry_count!r}")
        if not (60 <= self.retry_interval_seconds <= 3600):
            raise ValueError(
                f"retry_interval_seconds must be 60–3600; "
                f"got {self.retry_interval_seconds!r}"
            )


# ---------------------------------------------------------------------------
# Report Metadata
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ReportMetadata:
    """
    Common metadata carried on every scheduled report.

    Attributes:
        report_type:     one of the four ReportType values
        report_id:       UUID v4
        generated_at:    ISO8601 UTC
        window_start:    ISO8601 UTC — inclusive
        window_end:      ISO8601 UTC — inclusive
        org_id:          tenant identifier — required
        region:          WQ-UNI-204: required per-record binding
        jurisdiction:    WQ-UNI-204: required per-record binding
        schema_version:  fixed "1.0"
    """
    report_type: str
    report_id: str
    generated_at: str
    window_start: str
    window_end: str
    org_id: str
    region: str
    jurisdiction: str
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if not self.org_id:
            raise ValueError("org_id is required")
        if not self.region:
            raise ValueError("region is required (WQ-UNI-204)")
        if not self.jurisdiction:
            raise ValueError("jurisdiction is required (WQ-UNI-204)")
        if self.report_type not in (t.value for t in ReportType):
            raise ValueError(
                f"report_type must be one of {[t.value for t in ReportType]}; "
                f"got {self.report_type!r}"
            )


# ---------------------------------------------------------------------------
# Tenant Scope
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TenantReportScope:
    """
    Tenant-scoped content isolation boundary.

    Attributes:
        org_id:          required; identifies the tenant
        region:         WQ-UNI-204 — required; data residency binding
        jurisdiction:   WQ-UNI-204 — required; data residency binding
        allowed_orgs:   automatically set to frozenset({org_id}) — tenant isolation
    """
    org_id: str
    region: str
    jurisdiction: str
    allowed_orgs: Optional[frozenset[str]] = None

    def __post_init__(self) -> None:
        if not self.org_id:
            raise ValueError("org_id is required")
        if not self.region:
            raise ValueError("region is required (WQ-UNI-204)")
        if not self.jurisdiction:
            raise ValueError("jurisdiction is required (WQ-UNI-204)")
        # allowed_orgs defaults to {org_id} for the org — enforce tenant isolation
        if self.allowed_orgs is None:
            object.__setattr__(self, 'allowed_orgs', frozenset({self.org_id}))
        elif self.allowed_orgs != frozenset({self.org_id}):
            # Explicitly setting a cross-tenant allowed_orgs is rejected
            raise ValueError(
                f"Tenant isolation violation: allowed_orgs must be {{org_id}}; "
                f"got allowed_orgs={self.allowed_orgs!r}"
            )


# ---------------------------------------------------------------------------
# Redaction Metadata
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RedactionMetadata:
    """
    Redaction audit trail attached to every report before delivery.

    Attributes:
        correlation_hash:  deterministic hash of original payload for correlation
        hashed_count:      number of fields hashed
        dropped_count:     number of fields dropped
        retained_count:    number of fields retained as-is
    """
    correlation_hash: str
    hashed_count: int
    dropped_count: int
    retained_count: int


# ---------------------------------------------------------------------------
# Compliance Posture Report (Section 5.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TopViolation:
    violation_id: str
    description: str
    count: int
    severity: str  # HIGH | MEDIUM | LOW


@dataclass(frozen=True)
class RuleViolation:
    rule_id: str
    rule_name: str
    violation_count: int
    affected_workflows: int


@dataclass(frozen=True)
class DataIntegrity:
    snapshot_id: Optional[str]
    content_hash: Optional[str]
    record_count: int
    first_trace_id: Optional[str]
    last_trace_id: Optional[str]


@dataclass(frozen=True)
class CompliancePostureScheduledReport:
    """Section 5.1 of the WQ-UNI-222 design contract."""
    metadata: ReportMetadata
    cadence: ReportCadence
    delivery: ReportDeliveryConfig
    summary: Dict[str, Any]  # total_workflows, allowed, blocked, overridden
    compliance_status: str   # COMPLIANT | NON_COMPLIANT | UNDER_REVIEW
    status_reason: str
    top_violations: Tuple[TopViolation, ...]
    rule_violations: Tuple[RuleViolation, ...]
    data_integrity: DataIntegrity
    redaction_metadata: RedactionMetadata
    schema_version: str = "1.0"


# ---------------------------------------------------------------------------
# Violation Summary Report (Section 5.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ViolationDetail:
    violation_id: str
    control_id: str
    description: str
    count: int
    first_seen: str    # ISO8601
    last_seen: str     # ISO8601
    owner: Optional[str]


@dataclass(frozen=True)
class RepeatViolation:
    violation_id: str
    exception_count: int
    escalation_state: str   # NOMINAL | ELEVATED | EXHAUSTED
    last_exception_at: str  # ISO8601


@dataclass(frozen=True)
class ViolationSummaryScheduledReport:
    """Section 5.2 of the WQ-UNI-222 design contract."""
    metadata: ReportMetadata
    cadence: ReportCadence
    delivery: ReportDeliveryConfig
    window_summary: Dict[str, int]  # total_violations, ucl_violations, sod_violations
    violations_by_severity: Dict[str, int]  # high, medium, low
    top_violations: Tuple[ViolationDetail, ...]
    repeat_violations: Tuple[RepeatViolation, ...]
    redaction_metadata: RedactionMetadata
    schema_version: str = "1.0"


# ---------------------------------------------------------------------------
# Exception Activity Report (Section 5.3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FlaggedViolation:
    violation_id: str
    control_id: str
    flags: Tuple[str, ...]
    exception_count: int
    escalation_state: str
    authorizers: Tuple[str, ...]
    latest_exception_at: str


@dataclass(frozen=True)
class RepeatAuthorizer:
    actor_id: str
    auth_count: int


@dataclass(frozen=True)
class ExceptionActivityScheduledReport:
    """Section 5.3 of the WQ-UNI-222 design contract."""
    metadata: ReportMetadata
    cadence: ReportCadence
    delivery: ReportDeliveryConfig
    summary: Dict[str, int]  # total_exceptions, active_exceptions, expired_exceptions, resolved_violations
    health_status: str      # healthy | degraded | critical
    flagged_violations: Tuple[FlaggedViolation, ...]
    repeat_authorizers: Tuple[RepeatAuthorizer, ...]
    redaction_metadata: RedactionMetadata
    schema_version: str = "1.0"


# ---------------------------------------------------------------------------
# Ownership Coverage Report (Section 5.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OwnedControl:
    control_id: str
    control_name: str
    owner: str         # actor_id or role
    has_active_exception: bool


@dataclass(frozen=True)
class UnmanagedControl:
    control_id: str
    control_name: str
    has_active_exception: bool


@dataclass(frozen=True)
class ExceptionCoverage:
    total_exceptions: int
    covered_controls: int  # controls with at least one active exception


@dataclass(frozen=True)
class OwnershipCoverageScheduledReport:
    """Section 5.4 of the WQ-UNI-222 design contract."""
    metadata: ReportMetadata
    cadence: ReportCadence
    delivery: ReportDeliveryConfig
    summary: Dict[str, Any]  # total_controls, owned_controls, unmanaged_controls, coverage_ratio
    owned_controls: Tuple[OwnedControl, ...]
    unmanaged_controls: Tuple[UnmanagedControl, ...]
    exception_coverage: ExceptionCoverage
    redaction_metadata: RedactionMetadata
    schema_version: str = "1.0"


# ---------------------------------------------------------------------------
# Scheduled Report Subscription (Registry entry)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScheduledReportSubscription:
    """
    A single scheduled report subscription stored in the registry.

    Attributes:
        report_id:      UUID v4
        org_id:         tenant identifier
        report_type:    one of the four ReportType values
        cadence:        ReportCadence spec
        delivery:       ReportDeliveryConfig spec
        enabled:        whether the subscription is active
        basis:          non-speculative grounding
        created_at:     ISO8601 UTC
    """
    report_id: str
    org_id: str
    report_type: str
    cadence: ReportCadence
    delivery: ReportDeliveryConfig
    enabled: bool = True
    basis: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def __post_init__(self) -> None:
        if not self.basis:
            raise ValueError("basis must be non-empty (no speculative language)")
        _SPECULATIVE_PATTERNS = (
            "derived from", "inferred", "assumed", "likely",
            "presumed", "probably", "default owner", "fallback", "submitter"
        )
        lowered = self.basis.lower()
        for pattern in _SPECULATIVE_PATTERNS:
            if pattern in lowered:
                raise ValueError(
                    f"basis contains speculative language {pattern!r}; "
                    f"contract WQ-UNI-222 §9 constraint 8"
                )
