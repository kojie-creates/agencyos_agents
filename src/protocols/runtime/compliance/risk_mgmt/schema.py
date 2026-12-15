"""
WQ-UNI-375 — NIS2 Article 21 Risk Management Schema.

Defines frozen dataclasses and enumerations for NIS2 Article 21 risk management:
  - Risk categories (confidentiality, integrity, availability, authenticity)
  - Risk register entries
  - Security policy registry with version control
  - BCM metadata (backup status, RTO compliance)
  - Monitoring controls
  - Security test findings

OBEXGATE layers: Assess (EVF pre-flight risk evaluation) + Enforce (InnerLight runtime controls).

Dependencies:
  - UCL-014: All risk register mutations emit bound audit events
  - WQ-UNI-084: runtime/compliance/nis2_alignment_engine.py (extend entity classification)

Admissibility rules:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. RiskCategory is exhaustive — all four Art 21 categories present.
  4. All records carry ISO8601 timestamps for temporal validity.
  5. UCL-014 binding required for all risk register mutations.
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class RiskCategory(str, enum.Enum):
    """
    NIS2 Article 21 risk categories.

    All four categories are mandatory — risk register must cover each.

    Values:
        CONFIDENTIALITY  — Unauthorised disclosure of information.
        INTEGRITY        — Unauthorised modification of data or systems.
        AVAILABILITY    — Disruption of availability of network and information services.
        AUTHENTICITY    — Assurance of authenticity of data, communications, or transactions.
    """

    CONFIDENTIALITY = "confidentiality"
    INTEGRITY = "integrity"
    AVAILABILITY = "availability"
    AUTHENTICITY = "authenticity"


class RiskLevel(str, enum.Enum):
    """
    Risk severity level.

    Values:
        CRITICAL — Immediate threat; remediation within 24 hours.
        HIGH     — Significant threat; remediation within 72 hours.
        MEDIUM   — Moderate threat; remediation within 30 days.
        LOW      — Minor threat; remediation within 90 days.
        INFORMATIONAL — Logged for awareness; no immediate action.
    """

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFORMATIONAL = "informational"


class RiskStatus(str, enum.Enum):
    """
    Status of a risk in the register.

    Values:
        IDENTIFIED  — Risk has been identified and logged.
        MITIGATED   — Controls are in place and risk is reduced.
        ACCEPTED    — Risk accepted by appropriate authority.
        TRANSFERRED — Risk transferred (e.g., via insurance or outsourcing).
        RESIDUAL    — Remaining risk after mitigation.
    """

    IDENTIFIED = "identified"
    MITIGATED = "mitigated"
    ACCEPTED = "accepted"
    TRANSFERRED = "transferred"
    RESIDUAL = "residual"


class PolicyStatus(str, enum.Enum):
    """
    Status of a security policy in the registry.

    Values:
        DRAFT      — Policy is in draft and not yet effective.
        ACTIVE     — Policy is currently in effect.
        SUPERSEDED — Policy has been replaced by a newer version.
        RETIRED    — Policy is no longer in use.
    """

    DRAFT = "draft"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    RETIRED = "retired"


class MonitoringStatus(str, enum.Enum):
    """
    Status of a monitoring control reading.

    Values:
        ACTIVE   — Control is active and operating normally.
        DEGRADED — Control is active but operating below threshold.
        INACTIVE — Control is not currently active.
        ERROR    — Control has reported an error.
    """

    ACTIVE = "active"
    DEGRADED = "degraded"
    INACTIVE = "inactive"
    ERROR = "error"


class TestFindingStatus(str, enum.Enum):
    """
    Status of a security test finding.

    Values:
        OPEN          — Finding is open and unaddressed.
        IN_PROGRESS   — Remediation is underway.
        RESOLVED      — Finding has been remediated and verified.
        FALSE_POSITIVE — Finding determined to be non-actionable.
        DEFERRED      — Remediation deferred with appropriate authority approval.
    """

    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"
    DEFERRED = "deferred"


# ---------------------------------------------------------------------------
# Frozen Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RiskAnalysisRecord:
    """
    Record of a risk analysis performed for a governed system.

    Fields:
        analysis_id:       Unique identifier for this analysis.
        system_id:        The system for which this analysis was performed.
        conducted_at:     ISO8601 UTC timestamp when analysis was conducted.
        analyst_ref:      Reference to the analyst or team that conducted analysis.
        scope:            Description of the analysis scope.
        methodology:      Methodology used for the analysis.
        risk_categories:  Tuple of RiskCategory values covered.
        findings:         Tuple of risk IDs identified in this analysis.
        expiry_timestamp: ISO8601 UTC timestamp when this analysis expires.
        ucl_014_binding:  Reference to UCL-014 immutable log entry for this analysis.
    """

    analysis_id: str
    system_id: str
    conducted_at: str
    analyst_ref: str
    scope: str
    methodology: str
    risk_categories: Tuple[RiskCategory, ...]
    findings: Tuple[str, ...]
    expiry_timestamp: str
    ucl_014_binding: str

    def to_dict(self) -> dict:
        return {
            "analysis_id": self.analysis_id,
            "system_id": self.system_id,
            "conducted_at": self.conducted_at,
            "analyst_ref": self.analyst_ref,
            "scope": self.scope,
            "methodology": self.methodology,
            "risk_categories": [c.value for c in self.risk_categories],
            "findings": list(self.findings),
            "expiry_timestamp": self.expiry_timestamp,
            "ucl_014_binding": self.ucl_014_binding,
        }


@dataclass(frozen=True)
class RiskMitigation:
    """
    Immutable record of a mitigation measure applied to a risk.

    Fields:
        mitigation_id:  Unique identifier for this mitigation.
        risk_id:        Reference to the parent risk record.
        control_id:     UCL control ID that implements this mitigation.
        description:    Human-readable description of the mitigation.
        implemented_by: ID of the actor who implemented the mitigation.
        implemented_at: ISO8601 UTC timestamp of implementation.
        effectiveness:   Effectiveness score (0.0-1.0) of the mitigation.
        ucl_014_binding: Reference to UCL-014 immutable log entry.
    """

    mitigation_id: str
    risk_id: str
    control_id: Optional[str]
    description: str
    implemented_by: str
    implemented_at: str
    effectiveness: float
    ucl_014_binding: str

    def to_dict(self) -> dict:
        return {
            "mitigation_id": self.mitigation_id,
            "risk_id": self.risk_id,
            "control_id": self.control_id,
            "description": self.description,
            "implemented_by": self.implemented_by,
            "implemented_at": self.implemented_at,
            "effectiveness": self.effectiveness,
            "ucl_014_binding": self.ucl_014_binding,
        }


@dataclass(frozen=True)
class RiskRecord:
    """
    Immutable record of a single risk entry in the risk register.

    Fields:
        risk_id:         Unique identifier for this risk.
        system_id:       The system this risk applies to.
        category:        RiskCategory (confidentiality, integrity, availability, authenticity).
        title:           Brief descriptive title of the risk.
        description:     Detailed description of the risk.
        level:           RiskLevel (CRITICAL, HIGH, MEDIUM, LOW, INFORMATIONAL).
        status:          RiskStatus.
        identified_at:   ISO8601 UTC timestamp of identification.
        updated_at:      ISO8601 UTC timestamp of last update.
        owner_ref:       Reference to the risk owner (role or individual).
        mitigations:     Tuple of applied RiskMitigation records.
        ucl_014_binding: Reference to UCL-014 immutable log entry.
        notes:           Optional notes about this risk.
    """

    risk_id: str
    system_id: str
    category: RiskCategory
    title: str
    description: str
    level: RiskLevel
    status: RiskStatus
    identified_at: str
    updated_at: str
    owner_ref: str
    mitigations: Tuple[RiskMitigation, ...]
    ucl_014_binding: str
    notes: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "risk_id": self.risk_id,
            "system_id": self.system_id,
            "category": self.category.value,
            "title": self.title,
            "description": self.description,
            "level": self.level.value,
            "status": self.status.value,
            "identified_at": self.identified_at,
            "updated_at": self.updated_at,
            "owner_ref": self.owner_ref,
            "mitigations": [m.to_dict() for m in self.mitigations],
            "ucl_014_binding": self.ucl_014_binding,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class SecurityPolicyRecord:
    """
    Immutable record of a security policy in the policy registry.

    Fields:
        policy_id:        Unique identifier for this policy.
        name:             Human-readable policy name.
        version:          Version string (e.g., "1.0.0").
        status:           PolicyStatus (DRAFT, ACTIVE, SUPERSEDED, RETIRED).
        scope:            Statement of policy scope and applicability.
        applicability:    Dict mapping system IDs or roles to applicability.
        created_at:       ISO8601 UTC timestamp of creation.
        effective_date:   ISO8601 date when policy became effective.
        updated_at:       ISO8601 UTC timestamp of last update.
        author_ref:       Reference to the policy author.
        supersedes:       Optional ID of the policy this supersedes.
        ucl_014_binding:  Reference to UCL-014 immutable log entry.
        content_hash:     SHA-256 hash of policy content for integrity.
    """

    policy_id: str
    name: str
    version: str
    status: PolicyStatus
    scope: str
    applicability: Dict[str, str]
    created_at: str
    effective_date: str
    updated_at: str
    author_ref: str
    supersedes: Optional[str]
    ucl_014_binding: str
    content_hash: str

    def to_dict(self) -> dict:
        return {
            "policy_id": self.policy_id,
            "name": self.name,
            "version": self.version,
            "status": self.status.value,
            "scope": self.scope,
            "applicability": self.applicability,
            "created_at": self.created_at,
            "effective_date": self.effective_date,
            "updated_at": self.updated_at,
            "author_ref": self.author_ref,
            "supersedes": self.supersedes,
            "ucl_014_binding": self.ucl_014_binding,
            "content_hash": self.content_hash,
        }


@dataclass(frozen=True)
class BCMMetadata:
    """
    Immutable record of business continuity management metadata.

    Fields:
        system_id:           The system this metadata applies to.
        backup_status:       Description of current backup status.
        last_backup_at:      ISO8601 UTC timestamp of last successful backup.
        backup_verified_at:  ISO8601 UTC timestamp of last backup verification.
        rto_target_seconds:  Recovery Time Objective in seconds.
        rto_compliant:       Boolean indicating if RTO target is being met.
        rto_violations:      Number of RTO violations recorded.
        recovery_procedures: Reference to recovery procedures document.
        tested_at:           ISO8601 UTC timestamp of last BCM test.
        ucl_014_binding:     Reference to UCL-014 immutable log entry.
    """

    system_id: str
    backup_status: str
    last_backup_at: str
    backup_verified_at: str
    rto_target_seconds: int
    rto_compliant: bool
    rto_violations: int
    recovery_procedures: str
    tested_at: str
    ucl_014_binding: str

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "backup_status": self.backup_status,
            "last_backup_at": self.last_backup_at,
            "backup_verified_at": self.backup_verified_at,
            "rto_target_seconds": self.rto_target_seconds,
            "rto_compliant": self.rto_compliant,
            "rto_violations": self.rto_violations,
            "recovery_procedures": self.recovery_procedures,
            "tested_at": self.tested_at,
            "ucl_014_binding": self.ucl_014_binding,
        }


@dataclass(frozen=True)
class MonitoringControl:
    """
    Immutable record of a monitoring control with current reading.

    Fields:
        control_id:     Unique identifier for this control.
        system_id:      The system this control monitors.
        name:           Human-readable control name.
        description:    Description of what is monitored.
        status:         MonitoringStatus (ACTIVE, DEGRADED, INACTIVE, ERROR).
        current_reading: Current reading value or state.
        unit:           Unit of measurement (if applicable).
        threshold_min:  Minimum acceptable value (if applicable).
        threshold_max:  Maximum acceptable value (if applicable).
        last_read_at:   ISO8601 UTC timestamp of last reading.
        ucl_014_binding: Reference to UCL-014 immutable log entry.
    """

    control_id: str
    system_id: str
    name: str
    description: str
    status: MonitoringStatus
    current_reading: float
    unit: Optional[str]
    threshold_min: Optional[float]
    threshold_max: Optional[float]
    last_read_at: str
    ucl_014_binding: str

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "system_id": self.system_id,
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "current_reading": self.current_reading,
            "unit": self.unit,
            "threshold_min": self.threshold_min,
            "threshold_max": self.threshold_max,
            "last_read_at": self.last_read_at,
            "ucl_014_binding": self.ucl_014_binding,
        }


@dataclass(frozen=True)
class SecurityTestFinding:
    """
    Immutable record of a security test finding.

    Fields:
        finding_id:     Unique identifier for this finding.
        system_id:      The system that was tested.
        test_type:      Type of security test (e.g., "penetration_test", "vulnerability_scan").
        title:          Brief descriptive title.
        description:    Detailed description of the finding.
        severity:       RiskLevel of the finding.
        status:         TestFindingStatus.
        identified_at:  ISO8601 UTC timestamp when finding was identified.
        resolved_at:    ISO8601 UTC timestamp of resolution (None if unresolved).
        resolver_ref:   Reference to the resolver (None if unresolved).
        ucl_014_binding: Reference to UCL-014 immutable log entry.
        cvss_score:      Optional CVSS score (0.0-10.0).
        cve_id:         Optional CVE identifier.
    """

    finding_id: str
    system_id: str
    test_type: str
    title: str
    description: str
    severity: RiskLevel
    status: TestFindingStatus
    identified_at: str
    resolved_at: Optional[str]
    resolver_ref: Optional[str]
    ucl_014_binding: str
    cvss_score: Optional[float] = None
    cve_id: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "system_id": self.system_id,
            "test_type": self.test_type,
            "title": self.title,
            "description": self.description,
            "severity": self.severity.value,
            "status": self.status.value,
            "identified_at": self.identified_at,
            "resolved_at": self.resolved_at,
            "resolver_ref": self.resolver_ref,
            "ucl_014_binding": self.ucl_014_binding,
            "cvss_score": self.cvss_score,
            "cve_id": self.cve_id,
        }


# All four mandatory NIS2 Art 21 risk categories
ALL_ART21_RISK_CATEGORIES: Tuple[RiskCategory, ...] = (
    RiskCategory.CONFIDENTIALITY,
    RiskCategory.INTEGRITY,
    RiskCategory.AVAILABILITY,
    RiskCategory.AUTHENTICITY,
)


@dataclass(frozen=True)
class GovernedSystemStatus:
    """
    Immutable status record for a governed system showing all Art 21 obligations.

    Fields:
        system_id:                The system under governance.
        has_current_analysis:     True if system has a non-expired risk analysis.
        analysis_expiry:          ISO8601 UTC timestamp of analysis expiry (None if none).
        risk_categories_covered:   Tuple of RiskCategory values with at least one risk entry.
        policy_registry_count:    Number of active policies in registry.
        bcm_metadata_present:    True if BCM metadata exists for system.
        monitoring_readings_current: True if monitoring controls have recent readings.
        test_findings_open:       Number of open security test findings.
        ucl_014_binding:          Reference to UCL-014 immutable log entry.
    """

    system_id: str
    has_current_analysis: bool
    analysis_expiry: Optional[str]
    risk_categories_covered: Tuple[RiskCategory, ...]
    policy_registry_count: int
    bcm_metadata_present: bool
    monitoring_readings_current: bool
    test_findings_open: int
    ucl_014_binding: str

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "has_current_analysis": self.has_current_analysis,
            "analysis_expiry": self.analysis_expiry,
            "risk_categories_covered": [c.value for c in self.risk_categories_covered],
            "policy_registry_count": self.policy_registry_count,
            "bcm_metadata_present": self.bcm_metadata_present,
            "monitoring_readings_current": self.monitoring_readings_current,
            "test_findings_open": self.test_findings_open,
            "ucl_014_binding": self.ucl_014_binding,
        }
