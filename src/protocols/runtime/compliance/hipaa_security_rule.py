"""
WQ-UNI-396 — HIPAA Security Rule Assessment Engine.

Implements 45 CFR Part 164, Subparts A and C:
  §164.308  Administrative Safeguards
  §164.310  Physical Safeguards
  §164.312  Technical Safeguards

Pattern: frozen-DS + store (WQ-UNI-090/094 pattern).
  - All assessment record types are frozen dataclasses.
  - Engine class holds store reference; all mutations go through store.
  - No PHI stored; only hashed subject identifiers where needed.
  - Deterministic: same inputs always produce identical outputs.

Integration points:
  - UCL-003 (encryption)        → transmission_security_implemented / device-media policy
  - UCL-007 (credentials)       → access_control_required / workforce_security_established
  - UCL-008 (session tokens)    → unique_user_identification
  - UCL-009 (CSRF)             → access_control_required (procedural element)
  - UCL-010 (transport)         → transmission_security_implemented
  - UCL-011 (integrity gate)   → integrity_controls_implemented
  - UCL-013 (authority legitim) → information_access_management
  - UCL-014 (audit)            → audit_controls_implemented

Out of scope (WQ-UNI-397):
  - §164.312(f) breach responsibility — handled separately.
  - Physical hardware modeling — all §164.310 fields are declarative policy checks.
  - State-specific Security Rule amendments.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, TYPE_CHECKING

# WQ-UNI-432: ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine


# ---------------------------------------------------------------------------
# Module public API
# ---------------------------------------------------------------------------

__all__ = [
    "AdministrativeSafeguardAssessment",
    "PhysicalSafeguardAssessment",
    "TechnicalSafeguardAssessment",
    "SecurityRuleAssessment",
    "SafeguardSpecResult",
    "SecurityRuleReadinessReport",
    "SecurityRuleAssessmentEngine",
    "SecurityRuleStore",
]


# ---------------------------------------------------------------------------
# §164.308 — Administrative Safeguards
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AdministrativeSafeguardAssessment:
    """
    45 CFR §164.308 assessment — administrative safeguards.

    Fields
    ------
    security_management_process        : §164.308(a)(1) — required
    assigned_security_officer         : §164.308(a)(2) — required
    workforce_security_established    : §164.308(a)(3) — required
    information_access_management     : §164.308(a)(4) — required
    security_awareness_training_program: §164.308(a)(5) — required
    security_incident_procedures      : §164.308(a)(6) — required
    contingency_plan_evaluation       : §164.308(a)(7)(ii)(F) — evaluation
    ucl_control_refs                  : UCL-007, UCL-013, UCL-014, UCL-011
    assessed_at                       : ISO8601 UTC timestamp
    assessed_by                       : role identifier, not personal name
    """

    assessment_id: str
    security_management_process: bool
    assigned_security_officer: bool
    workforce_security_established: bool
    information_access_management: bool
    security_awareness_training_program: bool
    security_incident_procedures: bool
    contingency_plan_evaluation: bool
    ucl_control_refs: tuple[str, ...]
    assessed_at: str
    assessed_by: str


# ---------------------------------------------------------------------------
# §164.310 — Physical Safeguards
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PhysicalSafeguardAssessment:
    """
    45 CFR §164.310 assessment — physical safeguards (declarative only).

    All fields are declarative policy existence checks. No hardware modeling
    or physical access control implementation.

    Fields
    ------
    facility_access_controls_policy    : §164.310(a)(1) — declarative only
    workstation_use_policy           : §164.310(b) — declarative only
    workstation_security_policy       : §164.310(c) — declarative only
    device_and_media_controls_policy  : §164.310(d)(1) — declarative only
    ucl_control_refs                  : UCL-003 (encryption at rest for media)
    assessed_at                       : ISO8601 UTC timestamp
    assessed_by                       : role identifier, not personal name
    """

    assessment_id: str
    facility_access_controls_policy: bool
    workstation_use_policy: bool
    workstation_security_policy: bool
    device_and_media_controls_policy: bool
    ucl_control_refs: tuple[str, ...]
    assessed_at: str
    assessed_by: str


# ---------------------------------------------------------------------------
# §164.312 — Technical Safeguards
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TechnicalSafeguardAssessment:
    """
    45 CFR §164.312 assessment — technical safeguards.

    Fields
    ------
    access_control_required           : §164.312(a)(1) — required
    unique_user_identification        : §164.312(a)(2)(i) — required
    emergency_access_procedure        : §164.312(a)(2)(ii) — required
    audit_controls_implemented        : §164.312(b)(1) — UCL-014
    integrity_controls_implemented     : §164.312(d) — UCL-011
    transmission_security_implemented : §164.312(e)(1) — UCL-003, UCL-010
    ucl_control_refs                  : UCL-003, UCL-007, UCL-008,
                                        UCL-009, UCL-010, UCL-011, UCL-014
    assessed_at                       : ISO8601 UTC timestamp
    assessed_by                       : role identifier, not personal name
    """

    assessment_id: str
    access_control_required: bool
    unique_user_identification: bool
    emergency_access_procedure: bool
    audit_controls_implemented: bool
    integrity_controls_implemented: bool
    transmission_security_implemented: bool
    ucl_control_refs: tuple[str, ...]
    assessed_at: str
    assessed_by: str


# ---------------------------------------------------------------------------
# Composite assessment
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SecurityRuleAssessment:
    """
    Composite Security Rule assessment covering all three safeguard categories.

    Fields
    ------
    assessment_id    : Unique identifier for this composite assessment.
    system_id        : AI system identifier (opaque, no PHI).
    administrative  : AdministrativeSafeguardAssessment
    physical         : PhysicalSafeguardAssessment
    technical        : TechnicalSafeguardAssessment
    framework_id     : Regulatory framework reference — always "HIPAA-AI"
    assessed_at      : ISO8601 UTC timestamp synthesised from component assessments.
    """

    assessment_id: str
    system_id: str
    administrative: AdministrativeSafeguardAssessment
    physical: PhysicalSafeguardAssessment
    technical: TechnicalSafeguardAssessment
    framework_id: str = "HIPAA-AI"
    assessed_at: str = ""


# ---------------------------------------------------------------------------
# Safeguard specification result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SafeguardSpecResult:
    """
    Pass/fail result for one safeguard category.

    Fields
    ------
    category          : "administrative" | "physical" | "technical"
    spec_ref         : CFR citation, e.g. "§164.308"
    requirements_met : Number of requirements satisfied
    requirements_total: Total number of requirements in category
    passed           : True only when all requirements are met
    errors           : Tuple of error messages for each failed requirement
    """

    category: str
    spec_ref: str
    requirements_met: int
    requirements_total: int
    passed: bool
    errors: tuple[str, ...]


# ---------------------------------------------------------------------------
# Security Rule readiness report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SecurityRuleReadinessReport:
    """
    Overall Security Rule compliance readiness report.

    Fields
    ------
    assessment_id          : Matches the composite assessment ID.
    system_id              : AI system identifier.
    evaluated_at           : ISO8601 UTC timestamp of evaluation.
    administrative_result : SafeguardSpecResult for §164.308.
    physical_result        : SafeguardSpecResult for §164.310.
    technical_result       : SafeguardSpecResult for §164.312.
    is_ready               : True only when all three categories pass.
    overall_summary        : Human-readable summary of readiness status.
    """

    assessment_id: str
    system_id: str
    evaluated_at: str
    administrative_result: SafeguardSpecResult
    physical_result: SafeguardSpecResult
    technical_result: SafeguardSpecResult
    is_ready: bool
    overall_summary: str


# ---------------------------------------------------------------------------
# Store — in-memory, thread-safe
# ---------------------------------------------------------------------------

class SecurityRuleStore:
    """
    In-memory, thread-safe store for SecurityRuleAssessment and
    SecurityRuleReadinessReport.

    No persistence layer — in-memory only, matching the NPPStore/ContingencyPlanStore
    pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._assessments: List[SecurityRuleAssessment] = []
        self._reports: List[SecurityRuleReadinessReport] = []

    def save_assessment(self, assessment: SecurityRuleAssessment) -> None:
        """Store a composite assessment."""
        with self._lock:
            self._assessments.append(assessment)

    def save_report(self, report: SecurityRuleReadinessReport) -> None:
        """Store a readiness report."""
        with self._lock:
            self._reports.append(report)

    def get_assessment(self, assessment_id: str) -> SecurityRuleAssessment:
        """
        Retrieve a stored assessment by assessment_id.

        Raises:
            KeyError: If assessment_id is not found.
        """
        with self._lock:
            for a in self._assessments:
                if a.assessment_id == assessment_id:
                    return a
        raise KeyError(f"No SecurityRuleAssessment found for assessment_id={assessment_id!r}")

    def get_report(self, assessment_id: str) -> SecurityRuleReadinessReport:
        """
        Retrieve a stored readiness report by assessment_id.

        Raises:
            KeyError: If assessment_id is not found.
        """
        with self._lock:
            for r in self._reports:
                if r.assessment_id == assessment_id:
                    return r
        raise KeyError(f"No SecurityRuleReadinessReport found for assessment_id={assessment_id!r}")

    def list_assessments(self) -> List[SecurityRuleAssessment]:
        """Return all stored assessments."""
        with self._lock:
            return list(self._assessments)

    def list_reports(self) -> List[SecurityRuleReadinessReport]:
        """Return all stored readiness reports."""
        with self._lock:
            return list(self._reports)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class SecurityRuleAssessmentEngine:
    """
    Evaluates HIPAA Security Rule compliance across all three safeguard
    categories (§164.308, §164.310, §164.312).

    Responsibilities:
      - evaluate_security_rule_compliance(): Validate a composite assessment
        and produce a readiness report.
      - get_readiness_report(): Retrieve a stored readiness report by assessment_id.

    UCL control traceability:
      - Each assessment record carries ucl_control_refs linking to the relevant
        UCL controls (UCL-003/007/008/009/010/011/013/014).
    """

    FRAMEWORK_ID = "HIPAA-AI"

    def __init__(self, store: SecurityRuleStore, control_writer: Optional["ControlViolationWriter"] = None, incident_engine: Optional["IncidentResponseEngine"] = None) -> None:
        self._store = store
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        system_id: str,
        failed_categories: list[str],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for HIPAA Security Rule violations (WQ-UNI-432)."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id="UCL-042",
            rule_id="hipaa-security-rule-gap",
            actor_id=system_id,
            violation_type="hipaa_security_rule_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns HIPAA Security Rule implementation; UCL-042 fires when required safeguard assessment fails",
        )
        trace_id = f"hipaa-security-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------

    def evaluate_security_rule_compliance(
        self, assessment: SecurityRuleAssessment
    ) -> SecurityRuleReadinessReport:
        """
        Evaluate a SecurityRuleAssessment and return a SecurityRuleReadinessReport.

        Validates each safeguard category independently. Overall is_ready is True
        only when all three categories pass.

        Args:
            assessment: Composite SecurityRuleAssessment covering all three
                safeguard categories.

        Returns:
            SecurityRuleReadinessReport with per-category pass/fail and overall
            is_ready status.
        """
        evaluated_at = datetime.now(timezone.utc).isoformat()

        admin_result = self._evaluate_administrative(assessment.administrative)
        physical_result = self._evaluate_physical(assessment.physical)
        technical_result = self._evaluate_technical(assessment.technical)

        all_passed = (
            admin_result.passed
            and physical_result.passed
            and technical_result.passed
        )

        if all_passed:
            summary = (
                "All three §164.308/310/312 safeguard categories satisfied. "
                "Security Rule assessment is ready."
            )
        else:
            failed: list[str] = []
            if not admin_result.passed:
                failed.append("administrative")
            if not physical_result.passed:
                failed.append("physical")
            if not technical_result.passed:
                failed.append("technical")
            summary = (
                "Security Rule assessment NOT ready. Failing categories: "
                + ", ".join(failed)
                + "."
            )

        report = SecurityRuleReadinessReport(
            assessment_id=assessment.assessment_id,
            system_id=assessment.system_id,
            evaluated_at=evaluated_at,
            administrative_result=admin_result,
            physical_result=physical_result,
            technical_result=technical_result,
            is_ready=all_passed,
            overall_summary=summary,
        )

        self._store.save_assessment(assessment)
        self._store.save_report(report)

        # Emit violation when not all categories passed
        if not all_passed:
            failed: list[str] = []
            if not admin_result.passed:
                failed.append("administrative")
            if not physical_result.passed:
                failed.append("physical")
            if not technical_result.passed:
                failed.append("technical")
            self._emit_violation(
                system_id=assessment.system_id,
                failed_categories=failed,
                detected_at=evaluated_at,
            )

        return report

    def get_readiness_report(self, assessment_id: str) -> SecurityRuleReadinessReport:
        """
        Retrieve a stored readiness report by assessment_id.

        Args:
            assessment_id: The assessment_id of the report to retrieve.

        Returns:
            The stored SecurityRuleReadinessReport.

        Raises:
            KeyError: If assessment_id is not found.
        """
        return self._store.get_report(assessment_id)

    # ------------------------------------------------------------------
    # Category evaluators
    # ------------------------------------------------------------------

    def _evaluate_administrative(
        self, a: AdministrativeSafeguardAssessment
    ) -> SafeguardSpecResult:
        """Evaluate §164.308 administrative safeguards."""
        fields: tuple[tuple[str, bool], ...] = (
            ("security_management_process", a.security_management_process),
            ("assigned_security_officer", a.assigned_security_officer),
            ("workforce_security_established", a.workforce_security_established),
            ("information_access_management", a.information_access_management),
            ("security_awareness_training_program", a.security_awareness_training_program),
            ("security_incident_procedures", a.security_incident_procedures),
            ("contingency_plan_evaluation", a.contingency_plan_evaluation),
        )

        errors: list[str] = []
        met = 0
        for name, value in fields:
            if value:
                met += 1
            else:
                errors.append(f"administrative.{name} is False — required by §164.308")

        return SafeguardSpecResult(
            category="administrative",
            spec_ref="§164.308",
            requirements_met=met,
            requirements_total=len(fields),
            passed=met == len(fields),
            errors=tuple(errors),
        )

    def _evaluate_physical(
        self, p: PhysicalSafeguardAssessment
    ) -> SafeguardSpecResult:
        """Evaluate §164.310 physical safeguards (declarative policy checks only)."""
        fields: tuple[tuple[str, bool], ...] = (
            ("facility_access_controls_policy", p.facility_access_controls_policy),
            ("workstation_use_policy", p.workstation_use_policy),
            ("workstation_security_policy", p.workstation_security_policy),
            ("device_and_media_controls_policy", p.device_and_media_controls_policy),
        )

        errors: list[str] = []
        met = 0
        for name, value in fields:
            if value:
                met += 1
            else:
                errors.append(f"physical.{name} is False — required by §164.310")

        return SafeguardSpecResult(
            category="physical",
            spec_ref="§164.310",
            requirements_met=met,
            requirements_total=len(fields),
            passed=met == len(fields),
            errors=tuple(errors),
        )

    def _evaluate_technical(
        self, t: TechnicalSafeguardAssessment
    ) -> SafeguardSpecResult:
        """Evaluate §164.312 technical safeguards."""
        fields: tuple[tuple[str, bool], ...] = (
            ("access_control_required", t.access_control_required),
            ("unique_user_identification", t.unique_user_identification),
            ("emergency_access_procedure", t.emergency_access_procedure),
            ("audit_controls_implemented", t.audit_controls_implemented),
            ("integrity_controls_implemented", t.integrity_controls_implemented),
            ("transmission_security_implemented", t.transmission_security_implemented),
        )

        errors: list[str] = []
        met = 0
        for name, value in fields:
            if value:
                met += 1
            else:
                errors.append(f"technical.{name} is False — required by §164.312")

        return SafeguardSpecResult(
            category="technical",
            spec_ref="§164.312",
            requirements_met=met,
            requirements_total=len(fields),
            passed=met == len(fields),
            errors=tuple(errors),
        )
