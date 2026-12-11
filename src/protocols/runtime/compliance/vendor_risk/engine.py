# WQ-UNI-105
"""
WQ-UNI-105 — SOC 2 CC9.2 Vendor Risk Engine.

Implements VendorRiskEngine with vendor risk assessment, review scheduling,
and escalation capabilities for SOC 2 CC9.2 compliance.

Integrates with:
  - WQ-UNI-009: Vendor catalog (VendorRegistry) — references vendors, does not enumerate.
  - WQ-UNI-007: Control violation alerting — escalates high-risk vendors as control violations.

Admissibility rules enforced:
  1. All outputs are deterministic — no inference.
  2. All records carry recorded_at ISO8601 UTC timestamp.
  3. References external vendor catalog — does not enumerate vendors internally.
  4. Escalation paths are explicit and auditable.

SOC 2 CC9.2 Procedures implemented:
  - assess_vendor(): Evaluate vendor risk level based on tier and context.
  - schedule_review(): Determine and record next review date by risk level.
  - escalate_high_risk(): Create escalation records for high/critical vendors.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

from .schema import (
    EscalationRecord,
    EscalationStatus,
    ReviewCadence,
    VendorRiskAssessment,
    VendorRiskLevel,
    VendorReviewRecord,
)

# Import vendor catalog from WQ-UNI-009
try:
    from src.protocols.runtime.vendor_risk import VendorRegistry, VendorRecord, VendorTier
    _VENDOR_RISK_AVAILABLE = True
except ImportError:
    _VENDOR_RISK_AVAILABLE = False
    VendorRegistry = None  # type: ignore
    VendorRecord = None  # type: ignore
    VendorTier = None  # type: ignore

# Import control violation writer from WQ-UNI-007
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
# Risk scoring configuration
# ---------------------------------------------------------------------------

# Base risk scores by vendor tier (from WQ-UNI-009)
_TIER_BASE_SCORES: Dict[str, Tuple[float, VendorRiskLevel]] = {
    "critical": (8.0, VendorRiskLevel.critical),
    "high": (6.0, VendorRiskLevel.high),
    "medium": (4.0, VendorRiskLevel.medium),
    "low": (2.0, VendorRiskLevel.low),
}

# Risk score thresholds for risk level overrides
_SCORE_TO_LEVEL: List[Tuple[float, VendorRiskLevel]] = [
    (8.0, VendorRiskLevel.critical),
    (6.0, VendorRiskLevel.high),
    (4.0, VendorRiskLevel.medium),
    (0.0, VendorRiskLevel.low),
]

# Review cadence by risk level
_RISK_CADENCE: Dict[VendorRiskLevel, ReviewCadence] = {
    VendorRiskLevel.critical: ReviewCadence.monthly,
    VendorRiskLevel.high: ReviewCadence.monthly,
    VendorRiskLevel.medium: ReviewCadence.quarterly,
    VendorRiskLevel.low: ReviewCadence.semiannual,
}

# Days until next review by cadence
_CADENCE_DAYS: Dict[ReviewCadence, int] = {
    ReviewCadence.monthly: 30,
    ReviewCadence.quarterly: 90,
    ReviewCadence.semiannual: 180,
    ReviewCadence.annual: 365,
}

# Escalation paths by risk level
_ESCALATION_PATHS: Dict[VendorRiskLevel, str] = {
    VendorRiskLevel.critical: "security-executive",
    VendorRiskLevel.high: "security-lead",
    VendorRiskLevel.medium: "security-team",
    VendorRiskLevel.low: "security-team",
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _compute_next_review_date(risk_level: VendorRiskLevel, recorded_at: str) -> str:
    """
    Compute the next review date based on risk level.

    Args:
        risk_level: The VendorRiskLevel determining cadence.
        recorded_at: ISO8601 UTC timestamp of current assessment.

    Returns:
        ISO8601 UTC string for the next scheduled review date.
    """
    cadence = _RISK_CADENCE.get(risk_level, ReviewCadence.quarterly)
    days = _CADENCE_DAYS[cadence]

    # Parse recorded_at and add days
    dt = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
    next_dt = dt + timedelta(days=days)
    return next_dt.isoformat()


def _determine_risk_level(risk_score: float) -> VendorRiskLevel:
    """
    Determine risk level from numeric score.

    Args:
        risk_score: Float risk score in range [0.0, 10.0].

    Returns:
        VendorRiskLevel corresponding to the score.
    """
    for threshold, level in _SCORE_TO_LEVEL:
        if risk_score >= threshold:
            return level
    return VendorRiskLevel.low


# ---------------------------------------------------------------------------
# VendorRiskEngine
# ---------------------------------------------------------------------------

class VendorRiskEngine:
    """
    Vendor risk management engine for SOC 2 CC9.2 compliance.

    Provides:
      - assess_vendor(): Evaluate vendor risk and produce VendorRiskAssessment.
      - schedule_review(): Record review schedule based on risk level.
      - escalate_high_risk(): Create escalation for high/critical risk vendors.

    The engine references the external vendor catalog (WQ-UNI-009) and
    integrates with control violation alerting (WQ-UNI-007).
    """

    def __init__(
        self,
        vendor_registry: Optional["VendorRegistry"] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the vendor risk engine.

        Args:
            vendor_registry: VendorRegistry from WQ-UNI-009 for vendor lookups.
            control_writer: ControlViolationWriter from WQ-UNI-007 for alerting.
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
        """
        if vendor_registry is None:
            if not _VENDOR_RISK_AVAILABLE:
                raise ImportError(
                    "VendorRiskEngine requires runtime.vendor_risk module (WQ-UNI-009). "
                    "Install or ensure vendor_risk package is available."
                )
            raise ValueError("vendor_registry is required")

        self._registry = vendor_registry
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )

        # Internal stores
        self._assessments: Dict[str, VendorRiskAssessment] = {}
        self._reviews: Dict[str, VendorReviewRecord] = {}
        self._escalations: Dict[str, EscalationRecord] = {}

    def assess_vendor(
        self,
        vendor_id: str,
        context: Optional[Dict[str, bool]] = None,
    ) -> VendorRiskAssessment:
        """
        Assess vendor risk and produce a VendorRiskAssessment.

        Args:
            vendor_id: External vendor identifier (must exist in WQ-UNI-009 catalog).
            context: Optional dict of contextual signals:
                - "incident_reported": bool — Active security incident.
                - "data_access": bool — Vendor has sensitive data access.
                - "soc2_certified": bool — Vendor has SOC2 certification.
                - "iso27001_certified": bool — Vendor has ISO27001 certification.

        Returns:
            Frozen VendorRiskAssessment record.

        Raises:
            KeyError: If vendor_id not found in vendor catalog.
            ValueError: If context contains invalid keys.
        """
        if context is None:
            context = {}

        # Validate context keys
        valid_keys = {"incident_reported", "data_access", "soc2_certified", "iso27001_certified"}
        invalid_keys = set(context.keys()) - valid_keys
        if invalid_keys:
            raise ValueError(f"Invalid context keys: {invalid_keys}")

        # Fetch vendor from external catalog (WQ-UNI-009)
        record = self._registry.get_vendor(vendor_id)

        # Compute risk score
        risk_score, findings = self._compute_risk_score(record, context)

        # Determine risk level
        risk_level = _determine_risk_level(risk_score)

        # Generate mitigations based on findings
        mitigations = self._generate_mitigations(risk_level, findings)

        # Compute next review date
        recorded_at = datetime.now(timezone.utc).isoformat()
        next_review_date = _compute_next_review_date(risk_level, recorded_at)

        # Generate assessment ID
        assessment_id = f"vra-{uuid.uuid4().hex[:12]}"

        assessment = VendorRiskAssessment(
            vendor_id=vendor_id,
            assessment_id=assessment_id,
            risk_level=risk_level,
            risk_score=risk_score,
            findings=tuple(findings),
            mitigations=tuple(mitigations),
            next_review_date=next_review_date,
            recorded_at=recorded_at,
        )

        # Store assessment
        self._assessments[vendor_id] = assessment
        return assessment

    def schedule_review(
        self,
        vendor_id: str,
        assessment_id: str,
        reviewer_id: str,
    ) -> VendorReviewRecord:
        """
        Schedule a vendor review based on assessment.

        Args:
            vendor_id: External vendor identifier.
            assessment_id: Reference to the assessment being reviewed.
            reviewer_id: Identifier of the reviewer (person or system).

        Returns:
            Frozen VendorReviewRecord with scheduled review details.

        Raises:
            KeyError: If vendor_id or assessment_id not found.
        """
        # Validate vendor exists
        self._registry.get_vendor(vendor_id)

        # Validate assessment exists
        if vendor_id not in self._assessments:
            raise KeyError(f"No assessment found for vendor_id={vendor_id!r}")

        assessment = self._assessments[vendor_id]
        if assessment.assessment_id != assessment_id:
            raise KeyError(
                f"Assessment ID mismatch: expected {assessment.assessment_id!r}, "
                f"got {assessment_id!r}"
            )

        # Determine cadence from risk level
        cadence = _RISK_CADENCE.get(assessment.risk_level, ReviewCadence.quarterly)

        # Generate review findings based on assessment
        findings = self._generate_review_findings(assessment)

        # Determine if action is required
        action_required = assessment.risk_level in (
            VendorRiskLevel.high, VendorRiskLevel.critical
        )

        recorded_at = datetime.now(timezone.utc).isoformat()
        review_id = f"vrr-{uuid.uuid4().hex[:12]}"

        review = VendorReviewRecord(
            vendor_id=vendor_id,
            review_id=review_id,
            assessment_id=assessment_id,
            cadence=cadence,
            reviewer_id=reviewer_id,
            findings=tuple(findings),
            action_required=action_required,
            recorded_at=recorded_at,
        )

        # Store review
        self._reviews[review_id] = review
        return review

    def escalate_high_risk(
        self,
        vendor_id: str,
        assessment_id: Optional[str] = None,
    ) -> Optional[EscalationRecord]:
        """
        Create escalation record for high-risk vendors.

        Integrates with WQ-UNI-007 control violation alerting by writing
        a control violation record for critical escalations.

        Args:
            vendor_id: External vendor identifier.
            assessment_id: Optional assessment reference; if not provided,
                uses the most recent assessment for the vendor.

        Returns:
            EscalationRecord if vendor risk level is high or critical;
            None if vendor risk level is medium or low.

        Raises:
            KeyError: If vendor_id not found or no assessment exists.
        """
        # Validate vendor exists
        self._registry.get_vendor(vendor_id)

        # Get assessment
        if vendor_id not in self._assessments:
            raise KeyError(f"No assessment found for vendor_id={vendor_id!r}")

        assessment = self._assessments[vendor_id]
        if assessment_id and assessment.assessment_id != assessment_id:
            raise KeyError(
                f"Assessment ID mismatch: expected {assessment.assessment_id!r}, "
                f"got {assessment_id!r}"
            )

        # Only escalate high/critical risk
        if assessment.risk_level not in (VendorRiskLevel.high, VendorRiskLevel.critical):
            return None

        # Determine escalatee based on risk level
        escalatee_id = _ESCALATION_PATHS[assessment.risk_level]

        # Generate escalation reason
        reason = self._generate_escalation_reason(assessment)

        recorded_at = datetime.now(timezone.utc).isoformat()
        escalation_id = f"esc-{uuid.uuid4().hex[:12]}"

        escalation = EscalationRecord(
            escalation_id=escalation_id,
            vendor_id=vendor_id,
            assessment_id=assessment.assessment_id,
            risk_level=assessment.risk_level,
            escalatee_id=escalatee_id,
            reason=reason,
            status=EscalationStatus.pending,
            recorded_at=recorded_at,
        )

        # Store escalation
        self._escalations[escalation_id] = escalation

        # Integrate with WQ-UNI-007: write control violation for critical escalations
        if assessment.risk_level == VendorRiskLevel.critical and self._control_writer:
            self._write_control_violation(vendor_id, assessment, escalation)

        return escalation

    def get_assessment(self, vendor_id: str) -> Optional[VendorRiskAssessment]:
        """
        Retrieve the most recent assessment for a vendor.

        Args:
            vendor_id: External vendor identifier.

        Returns:
            VendorRiskAssessment if one exists, None otherwise.
        """
        return self._assessments.get(vendor_id)

    def get_escalations(self, vendor_id: Optional[str] = None) -> List[EscalationRecord]:
        """
        Retrieve escalation records.

        Args:
            vendor_id: Optional vendor identifier to filter by.

        Returns:
            List of EscalationRecord instances, sorted by recorded_at descending.
        """
        if vendor_id:
            records = [
                e for e in self._escalations.values() if e.vendor_id == vendor_id
            ]
        else:
            records = list(self._escalations.values())

        return sorted(records, key=lambda e: e.recorded_at, reverse=True)

    def get_pending_escalations(self) -> List[EscalationRecord]:
        """
        Retrieve all pending escalations.

        Returns:
            List of EscalationRecord instances with status 'pending'.
        """
        pending = [
            e for e in self._escalations.values()
            if e.status == EscalationStatus.pending
        ]
        return sorted(pending, key=lambda e: e.recorded_at, reverse=True)

    def resolve_escalation(self, escalation_id: str) -> EscalationRecord:
        """
        Mark an escalation as resolved.

        Note: This creates a new EscalationRecord with updated status
        (frozen dataclass immutability).

        Args:
            escalation_id: Identifier of the escalation to resolve.

        Returns:
            New EscalationRecord with status 'resolved'.

        Raises:
            KeyError: If escalation_id not found.
        """
        if escalation_id not in self._escalations:
            raise KeyError(f"Escalation not found: {escalation_id!r}")

        old = self._escalations[escalation_id]
        new = EscalationRecord(
            escalation_id=old.escalation_id,
            vendor_id=old.vendor_id,
            assessment_id=old.assessment_id,
            risk_level=old.risk_level,
            escalatee_id=old.escalatee_id,
            reason=old.reason,
            status=EscalationStatus.resolved,
            recorded_at=old.recorded_at,
        )
        self._escalations[escalation_id] = new
        return new

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _compute_risk_score(
        self,
        record: "VendorRecord",
        context: Dict[str, bool],
    ) -> Tuple[float, List[str]]:
        """
        Compute risk score and findings for a vendor.

        Args:
            record: VendorRecord from WQ-UNI-009 catalog.
            context: Dict of contextual signals.

        Returns:
            Tuple of (risk_score, findings).
        """
        # Get base score from tier
        tier_value = record.tier.value if hasattr(record.tier, 'value') else str(record.tier)
        base_score, _ = _TIER_BASE_SCORES.get(tier_value, (4.0, VendorRiskLevel.medium))
        score = base_score
        findings: List[str] = []

        findings.append(f"Base score {score:.1f} assigned for tier '{tier_value}'")

        # No compliance frameworks penalty
        if not record.compliance_frameworks:
            score += 1.5
            findings.append(
                "No compliance frameworks declared: +1.5 (elevated risk due to "
                "absence of third-party certification)"
            )

        # Incident reported penalty
        if context.get("incident_reported") is True:
            score += 1.0
            findings.append("Active incident reported for this vendor: +1.0")

        # Data access penalty
        if context.get("data_access") is True:
            score += 0.5
            findings.append("Vendor has access to sensitive data: +0.5")

        # SOC2 certification credit
        if context.get("soc2_certified") is True:
            score -= 0.5
            findings.append("Vendor holds active SOC2 certification: -0.5")

        # ISO27001 certification credit
        if context.get("iso27001_certified") is True:
            score -= 0.3
            findings.append("Vendor holds active ISO27001 certification: -0.3")

        # Clamp to valid range
        score = round(max(0.0, min(10.0, score)), 2)
        return score, findings

    def _generate_mitigations(
        self,
        risk_level: VendorRiskLevel,
        findings: List[str],
    ) -> List[str]:
        """
        Generate mitigation recommendations based on risk level and findings.

        Args:
            risk_level: The assessed VendorRiskLevel.
            findings: List of risk findings.

        Returns:
            List of mitigation action strings.
        """
        mitigations: List[str] = []

        if risk_level == VendorRiskLevel.critical:
            mitigations.extend([
                "Immediate executive review required within 24 hours",
                "Implement compensating controls before continued engagement",
                "Prepare contingency plan for vendor replacement",
            ])
        elif risk_level == VendorRiskLevel.high:
            mitigations.extend([
                "Security lead review required within 7 days",
                "Document risk acceptance or mitigation plan",
                "Increase monitoring frequency to monthly",
            ])
        elif risk_level == VendorRiskLevel.medium:
            mitigations.extend([
                "Quarterly review scheduled",
                "Verify compliance certifications are current",
            ])
        else:
            mitigations.append("Continue standard monitoring cadence")

        return mitigations

    def _generate_review_findings(
        self,
        assessment: VendorRiskAssessment,
    ) -> List[str]:
        """
        Generate review findings from assessment.

        Args:
            assessment: The VendorRiskAssessment being reviewed.

        Returns:
            List of review finding strings.
        """
        findings = [
            f"Risk level: {assessment.risk_level.value}",
            f"Risk score: {assessment.risk_score:.2f}",
            f"Assessment ID: {assessment.assessment_id}",
        ]
        findings.extend(f"Finding: {f}" for f in assessment.findings[:3])
        return findings

    def _generate_escalation_reason(
        self,
        assessment: VendorRiskAssessment,
    ) -> str:
        """
        Generate escalation reason from assessment.

        Args:
            assessment: The VendorRiskAssessment triggering escalation.

        Returns:
            Human-readable escalation reason string.
        """
        return (
            f"Vendor '{assessment.vendor_id}' assessed at {assessment.risk_level.value} "
            f"risk level with score {assessment.risk_score:.2f}. "
            f"Primary findings: {assessment.findings[0] if assessment.findings else 'N/A'}"
        )

    def _write_control_violation(
        self,
        vendor_id: str,
        assessment: VendorRiskAssessment,
        escalation: EscalationRecord,
    ) -> None:
        """
        Write control violation record for critical vendor escalation.

        Integrates with WQ-UNI-007 control violation alerting.

        Args:
            vendor_id: The escalated vendor identifier.
            assessment: The assessment triggering escalation.
            escalation: The EscalationRecord created.
        """
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-009",  # Vendor risk management control
            rule_id="vendor-risk-critical",
            actor_id=vendor_id,
            violation_type="vendor_risk_escalation",
            detected_at=escalation.recorded_at,
            blocked=False,  # Observation mode for escalations
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; vendor risk engine emission",
        )

        # Generate trace context for the violation write
        trace_id = f"vendor-escalation-{uuid.uuid4().hex[:8]}"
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
