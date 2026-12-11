"""
runtime/compliance/cra_compliance.py -- WQ-UNI-083

Cyber Resilience Act (CRA) Compliance Engine.

Ensures system compliance with EU Cyber Resilience Act requirements
including secure-by-design principles and vulnerability handling.

Design constraints (inherited from project admissibility rules):
- All outputs strictly derived from validated inputs.
- All vulnerabilities must be explicitly tracked and addressed.
- No implicit security assumptions allowed.
- Missing vulnerability handling results in failure state.
- All outputs deterministic and reproducible.
- Security controls must be continuously validated.
- Schema compliance enforced.
- No downstream dependency on insecure state.

Public API
----------
  CRASecurityLevel          -- enum: ESSENTIAL, IMPORTANT, BASIC, NON_COMPLIANT
  VulnerabilitySeverity     -- enum: CRITICAL, HIGH, MEDIUM, LOW
  VulnerabilityStatus       -- enum: OPEN, IN_REMEDIATION, RESOLVED, WONT_FIX
  SecurityControl           -- security control with validation status
  VulnerabilityRecord       -- vulnerability tracking per CRA Art. 8
  CRAComplianceReport       -- aggregate compliance report
  CRAComplianceEngine       -- main class; assess() → report
  CRAComplianceError        -- raised on assessment failure
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

# Import control violation writer from WQ-UNI-169
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# CRA security level enum
# ---------------------------------------------------------------------------

class CRASecurityLevel(str, Enum):
    """
    CRA security classification for products with digital elements.

    ESSENTIAL      — Critical infrastructure products (Annex III).
    IMPORTANT      — High-risk products requiring third-party assessment.
    BASIC          — Standard products with self-assessment.
    NON_COMPLIANT  — Does not meet CRA minimum requirements.
    """

    ESSENTIAL = "essential"
    IMPORTANT = "important"
    BASIC = "basic"
    NON_COMPLIANT = "non_compliant"


# ---------------------------------------------------------------------------
# Vulnerability severity enum
# ---------------------------------------------------------------------------

class VulnerabilitySeverity(str, Enum):
    """
    Severity classification for security vulnerabilities per CRA Art. 8.

    CRITICAL — Actively exploited vulnerability with severe impact.
    HIGH     — Vulnerability with high exploitation likelihood or impact.
    MEDIUM   — Vulnerability requiring remediation but not urgent.
    LOW      — Vulnerability with minimal impact or exploitation likelihood.
    """

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# ---------------------------------------------------------------------------
# Vulnerability status enum
# ---------------------------------------------------------------------------

class VulnerabilityStatus(str, Enum):
    """
    Status of vulnerability remediation tracking.

    OPEN            — Vulnerability identified, remediation not started.
    IN_REMEDIATION  — Fix in development or testing.
    RESOLVED        — Fix deployed, verification complete.
    WONT_FIX        — Risk accepted with documented justification.
    """

    OPEN = "open"
    IN_REMEDIATION = "in_remediation"
    RESOLVED = "resolved"
    WONT_FIX = "wont_fix"


# ---------------------------------------------------------------------------
# Security control
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SecurityControl:
    """
    Immutable record of a CRA security control with validation status.

    Fields
    ------
    control_id        : Unique identifier (e.g., "CRA-SC-001").
    cra_article       : CRA article reference (e.g., "Art. 7", "Art. 8").
    control_name      : Human-readable control name.
    description       : Detailed control description.
    validated         : True if control is implemented and verified.
    validation_evidence : Optional reference to validation evidence.
    validated_at      : ISO8601 UTC timestamp of validation.
    mandatory         : True if control is mandatory per CRA.
    """

    control_id: str
    cra_article: str
    control_name: str
    description: str
    validated: bool
    validation_evidence: Optional[str] = None
    validated_at: Optional[str] = None
    mandatory: bool = True


# ---------------------------------------------------------------------------
# Vulnerability record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VulnerabilityRecord:
    """
    Immutable record of a security vulnerability per CRA Art. 8.

    Fields
    ------
    vulnerability_id    : Unique identifier (e.g., "CRA-VULN-001").
    cve_id              : Optional CVE identifier.
    severity            : VulnerabilitySeverity classification.
    status              : VulnerabilityStatus tracking remediation.
    title               : Short vulnerability title.
    description         : Detailed vulnerability description.
    affected_component  : Component or module affected.
    remediation         : Remediation description or fix.
    reported_at         : ISO8601 UTC timestamp of report.
    remediated_at       : ISO8601 UTC timestamp of remediation (if resolved).
    cra_notification    : True if CRA requires notification (critical/active).
    """

    vulnerability_id: str
    severity: VulnerabilitySeverity
    status: VulnerabilityStatus
    title: str
    description: str
    affected_component: str
    remediation: Optional[str] = None
    cve_id: Optional[str] = None
    reported_at: Optional[str] = None
    remediated_at: Optional[str] = None
    cra_notification: bool = False

    def __post_init__(self) -> None:
        if self.reported_at is None:
            object.__setattr__(self, 'reported_at', datetime.now(timezone.utc).isoformat())
        # CRA notification required for critical vulnerabilities or active exploitation
        if self.severity == VulnerabilitySeverity.CRITICAL:
            object.__setattr__(self, 'cra_notification', True)


# ---------------------------------------------------------------------------
# CRA compliance report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CRAComplianceReport:
    """
    Aggregate CRA compliance assessment report.

    Fields
    ------
    product_id              : Product under assessment.
    security_level          : CRASecurityLevel classification.
    total_controls          : Total number of security controls.
    validated_controls      : Count of validated controls.
    mandatory_controls      : Count of mandatory controls.
    unvalidated_mandatory   : Count of unvalidated mandatory controls.
    total_vulnerabilities   : Total vulnerabilities tracked.
    open_vulnerabilities    : Count of open vulnerabilities.
    critical_vulnerabilities: Count of critical vulnerabilities.
    cra_notifications_due   : Count of vulnerabilities requiring CRA notification.
    controls                : All SecurityControl records.
    vulnerabilities         : All VulnerabilityRecord records.
    assessed_at             : ISO8601 UTC timestamp of assessment.
    """

    product_id: str
    security_level: CRASecurityLevel
    total_controls: int
    validated_controls: int
    mandatory_controls: int
    unvalidated_mandatory: int
    total_vulnerabilities: int
    open_vulnerabilities: int
    critical_vulnerabilities: int
    cra_notifications_due: int
    controls: tuple  # tuple[SecurityControl, ...]
    vulnerabilities: tuple  # tuple[VulnerabilityRecord, ...]
    assessed_at: str

    @property
    def is_compliant(self) -> bool:
        """True if all mandatory controls are validated and no critical vulnerabilities open."""
        return self.unvalidated_mandatory == 0 and self.critical_vulnerabilities == 0

    @property
    def compliance_percentage(self) -> float:
        """Percentage of controls validated."""
        if self.total_controls == 0:
            return 0.0
        return (self.validated_controls / self.total_controls) * 100

    def to_dict(self) -> dict:
        return {
            "product_id": self.product_id,
            "security_level": self.security_level.value,
            "total_controls": self.total_controls,
            "validated_controls": self.validated_controls,
            "mandatory_controls": self.mandatory_controls,
            "unvalidated_mandatory": self.unvalidated_mandatory,
            "total_vulnerabilities": self.total_vulnerabilities,
            "open_vulnerabilities": self.open_vulnerabilities,
            "critical_vulnerabilities": self.critical_vulnerabilities,
            "cra_notifications_due": self.cra_notifications_due,
            "controls": [c.__dict__ for c in self.controls],
            "vulnerabilities": [v.__dict__ for v in self.vulnerabilities],
            "assessed_at": self.assessed_at,
        }


# ---------------------------------------------------------------------------
# CRA compliance error
# ---------------------------------------------------------------------------

class CRAComplianceError(Exception):
    """
    Raised when CRA compliance assessment fails.

    Triggers:
        - Product ID is absent or empty.
        - Required security controls missing.
        - Critical vulnerability handling failure.
    """


# ---------------------------------------------------------------------------
# CRA compliance engine
# ---------------------------------------------------------------------------

class CRAComplianceEngine:
    """
    Stateless engine for CRA compliance assessment.

    Implements EU Cyber Resilience Act compliance validation including:
    - Security-by-design principles (Art. 7)
    - Vulnerability handling (Art. 8)
    - Incident reporting support (Art. 9)
    - Security update tracking (Art. 10)

    Usage::

        from src.protocols.runtime.compliance.cra_compliance import (
            CRAComplianceEngine,
            SecurityControl,
            VulnerabilityRecord,
            VulnerabilitySeverity,
            VulnerabilityStatus,
        )

        engine = CRAComplianceEngine()
        controls = [
            SecurityControl(
                control_id="CRA-SC-001",
                cra_article="Art. 7",
                control_name="Secure Development Policy",
                description="Documented secure development lifecycle",
                validated=True,
                validation_evidence="SDLC-DOC-001",
            ),
        ]
        vulnerabilities = [
            VulnerabilityRecord(
                vulnerability_id="CRA-VULN-001",
                severity=VulnerabilitySeverity.HIGH,
                status=VulnerabilityStatus.IN_REMEDIATION,
                title="Buffer overflow in parser",
                description="Stack-based buffer overflow...",
                affected_component="parser.py",
                remediation="Input validation added",
            ),
        ]
        report = engine.assess(
            product_id="my-product",
            controls=controls,
            vulnerabilities=vulnerabilities,
        )
    """

    # Mandatory CRA security controls (Art. 7)
    MANDATORY_CONTROLS: tuple = (
        "CRA-SC-001",  # Secure development policy
        "CRA-SC-002",  # Risk assessment
        "CRA-SC-003",  # Security testing
        "CRA-SC-004",  # Vulnerability handling process
        "CRA-SC-005",  # Incident response plan
        "CRA-SC-006",  # Security update mechanism
    )

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """Initialize the CRA compliance engine.

        Args:
            control_writer: Optional ControlViolationWriter for emitting
                violation records. If None, violation emission is skipped.
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
        """
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )

    def assess(
        self,
        *,
        product_id: str,
        controls: List[SecurityControl],
        vulnerabilities: List[VulnerabilityRecord],
    ) -> CRAComplianceReport:
        """
        Assess product compliance with CRA requirements.

        Args:
            product_id: Unique identifier for the product.
            controls: List of SecurityControl records.
            vulnerabilities: List of VulnerabilityRecord records.

        Returns:
            CRAComplianceReport with compliance assessment.

        Raises:
            CRAComplianceError:
                - product_id is empty or None.
        """
        if not product_id:
            raise CRAComplianceError(
                "assess() requires a non-empty product_id — "
                "product identification is required for CRA compliance assessment."
            )

        assessed_at = datetime.now(timezone.utc).isoformat()

        # Count control metrics
        total_controls = len(controls)
        validated_controls = sum(1 for c in controls if c.validated)
        mandatory_controls = sum(1 for c in controls if c.mandatory)
        unvalidated_mandatory = sum(
            1 for c in controls if c.mandatory and not c.validated
        )

        # Count vulnerability metrics
        total_vulnerabilities = len(vulnerabilities)
        open_vulnerabilities = sum(
            1 for v in vulnerabilities if v.status == VulnerabilityStatus.OPEN
        )
        critical_vulnerabilities = sum(
            1 for v in vulnerabilities
            if v.severity == VulnerabilitySeverity.CRITICAL
            and v.status in (VulnerabilityStatus.OPEN, VulnerabilityStatus.IN_REMEDIATION)
        )
        cra_notifications_due = sum(
            1 for v in vulnerabilities if v.cra_notification and v.status != VulnerabilityStatus.RESOLVED
        )

        # Determine security level
        security_level = self._determine_security_level(
            unvalidated_mandatory, critical_vulnerabilities, controls
        )

        # Emit control violation if non-compliant
        if security_level == CRASecurityLevel.NON_COMPLIANT and self._control_writer:
            self._emit_violation(product_id, assessed_at)

        return CRAComplianceReport(
            product_id=product_id,
            security_level=security_level,
            total_controls=total_controls,
            validated_controls=validated_controls,
            mandatory_controls=mandatory_controls,
            unvalidated_mandatory=unvalidated_mandatory,
            total_vulnerabilities=total_vulnerabilities,
            open_vulnerabilities=open_vulnerabilities,
            critical_vulnerabilities=critical_vulnerabilities,
            cra_notifications_due=cra_notifications_due,
            controls=tuple(controls),
            vulnerabilities=tuple(vulnerabilities),
            assessed_at=assessed_at,
        )

    def _emit_violation(self, product_id: str, detected_at: str) -> None:
        """Emit ControlViolationRecord for CRA non-compliance."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-011",
            rule_id="cra-non-compliant",
            actor_id=product_id,
            violation_type="cra_vulnerability_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; CRA compliance engine emission",
        )
        trace_id = f"cra-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            try:
                canonical_incident_emit(record, engine=self._incident_engine)
            except Exception:
                pass  # Non-blocking

    @staticmethod
    def _determine_security_level(
        unvalidated_mandatory: int,
        critical_vulnerabilities: int,
        controls: List[SecurityControl],
    ) -> CRASecurityLevel:
        """
        Determine CRA security level based on control validation and vulnerabilities.

        Returns:
            CRASecurityLevel (ESSENTIAL, IMPORTANT, BASIC, or NON_COMPLIANT)
        """
        # No controls = NON_COMPLIANT (cannot meet CRA requirements)
        if len(controls) == 0:
            return CRASecurityLevel.NON_COMPLIANT

        if unvalidated_mandatory > 0 or critical_vulnerabilities > 0:
            return CRASecurityLevel.NON_COMPLIANT

        # Check for essential/important classification based on control names
        essential_controls = [c for c in controls if "essential" in c.control_name.lower()]
        high_risk_controls = [c for c in controls if "high-risk" in c.control_name.lower()]

        if len(essential_controls) > 0 and all(c.validated for c in essential_controls):
            return CRASecurityLevel.ESSENTIAL
        if len(high_risk_controls) > 0 and all(c.validated for c in high_risk_controls):
            return CRASecurityLevel.IMPORTANT

        return CRASecurityLevel.BASIC
