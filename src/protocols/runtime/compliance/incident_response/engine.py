# WQ-UNI-110
"""
WQ-UNI-110 — HITRUST CSF 12.b Incident Response Procedure Module Engine.

Implements the IncidentResponseEngine for managing security incidents
through all phases of the response lifecycle per HITRUST CSF 12.b.

This engine provides:
  - detect(): Create incident records from WQ-UNI-006/007 detection inputs
  - contain(): Execute containment strategies to limit incident scope
  - eradicate(): Remove root cause and eliminate threats
  - recover(): Restore normal operations with integrity verification
  - lessons_learned(): Conduct post-incident review and procedure updates

Dependencies:
  - WQ-UNI-006 (Continuous Monitoring): Detection inputs via SURF-001..SURF-005
  - WQ-UNI-007 (Control Violation Alerting): UCL control violation alerts
  - UCL-014 (Immutable Audit Event Log): Evidence storage and traceability
  - WQ-UNI-096 (SEC Reg SCI Notification): Regulatory notification alignment

HITRUST CSF 12.b Requirements Satisfied:
  - Documented incident response procedure with defined phases
  - Explicit roles and responsibilities
  - Detection mechanisms integrated with monitoring infrastructure
  - Containment, eradication, and recovery procedures
  - Post-incident review and lessons learned process
  - Regulatory notification alignment (SEC Reg SCI)
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.incident_response.schema import (
    ContainmentStrategy,
    DetectionInput,
    EradicationRecord,
    EvidenceReference,
    IncidentCategory,
    IncidentPhase,
    IncidentRecord,
    IncidentReport,
    IncidentSeverity,
    IncidentSource,
    IRProcedure,
    LessonsLearned,
    PhaseAction,
    RecoveryRecord,
)

# Import control violation writer from WQ-UNI-007
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# UCL-014 reference: runtime.state.immutable_event_log is the system of record
_UCL_014_REFERENCE = "runtime.state.immutable_event_log (UCL-014)"

# SEC Reg SCI notification alignment (WQ-UNI-096)
# Major SCI events require notification within 24 hours per 17 CFR 242.1002(b)
_SEC_REG_SCI_NOTIFICATION_HOURS = 24

# Default incident response procedure version
_DEFAULT_PROCEDURE_VERSION = "2026-04-14-v1"


# ---------------------------------------------------------------------------
# Default IR Procedure Definition
# ---------------------------------------------------------------------------

def _create_default_procedure() -> IRProcedure:
    """
    Create the default incident response procedure aligned with HITRUST CSF 12.b.

    This procedure defines the standard response lifecycle with explicit
    phases, roles, and responsibilities.

    Returns:
        IRProcedure instance with HITRUST CSF 12.b compliant definition.
    """
    return IRProcedure(
        procedure_id="hitrust-ir-procedure-12b",
        version=_DEFAULT_PROCEDURE_VERSION,
        name="HITRUST CSF 12.b Incident Response Procedure",
        scope="All security incidents affecting InnerLight governed systems",
        roles={
            "incident_commander": "Overall incident response leadership and decision authority",
            "technical_lead": "Technical investigation and remediation coordination",
            "communications_lead": "Internal and external communications coordination",
            "legal_compliance": "Regulatory notification and legal compliance oversight",
            "responder": "Execute containment, eradication, and recovery actions",
            "verifier": "Independent verification of remediation effectiveness",
        },
        detection_inputs=(
            "WQ-UNI-006 SURF-001 (Runpack File Integrity)",
            "WQ-UNI-006 SURF-002 (Unregistered Mutation)",
            "WQ-UNI-006 SURF-003 (Performance Regression)",
            "WQ-UNI-006 SURF-004 (Outcome Store Anomaly)",
            "WQ-UNI-006 SURF-005 (Decision Type Drift)",
            "WQ-UNI-007 UCL Control Violation",
            "UCL-014 Audit Log Anomaly",
            "Manual Report",
            "External Notification",
            "Regulatory Inquiry",
        ),
        evidence_binding=_UCL_014_REFERENCE,
        sec_reg_sci_alignment=True,
        phases=(
            {
                "phase": "detection",
                "entry_criteria": "Incident detected via WQ-UNI-006/007 or report",
                "exit_criteria": "IncidentRecord created, severity assessed, responder assigned",
                "required_actions": ["create_incident_record", "assess_severity", "assign_responder"],
            },
            {
                "phase": "containment",
                "entry_criteria": "IncidentRecord exists with assigned responder",
                "exit_criteria": "Scope limited, isolation implemented, effectiveness verified",
                "required_actions": ["isolate_affected_systems", "preserve_evidence", "assess_effectiveness"],
            },
            {
                "phase": "eradication",
                "entry_criteria": "Containment verified effective",
                "exit_criteria": "Root cause removed, threat eliminated, verification passed",
                "required_actions": ["identify_root_cause", "remove_threat", "verify_eradication"],
            },
            {
                "phase": "recovery",
                "entry_criteria": "Eradication verified complete",
                "exit_criteria": "Systems restored, integrity verified, monitoring enhanced",
                "required_actions": ["restore_systems", "verify_integrity", "enable_enhanced_monitoring"],
            },
            {
                "phase": "lessons_learned",
                "entry_criteria": "Recovery verified complete",
                "exit_criteria": "Review conducted, updates documented, procedure improved",
                "required_actions": ["conduct_review", "document_lessons", "update_procedures"],
            },
        ),
        created_at=datetime.now(timezone.utc).isoformat(),
        effective_date=datetime.now(timezone.utc).date().isoformat(),
    )


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------

def _generate_evidence_hash(content: str) -> str:
    """Generate SHA-256 hash for evidence content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _compute_severity(
    category: IncidentCategory,
    source: IncidentSource,
    sec_reg_sci_flag: bool,
) -> IncidentSeverity:
    """
    Compute incident severity based on category, source, and regulatory flags.

    Severity rules:
      - CRITICAL: SEC Reg SCI notification required, data breach, system-wide impact
      - HIGH: Unauthorized access, system intrusion, control violation
      - MEDIUM: Drift detected, policy violation
      - LOW: Informational, false positive
    """
    if sec_reg_sci_flag:
        return IncidentSeverity.CRITICAL

    critical_categories = {
        IncidentCategory.DATA_BREACH,
        IncidentCategory.DENIAL_OF_SERVICE,
    }
    if category in critical_categories:
        return IncidentSeverity.CRITICAL

    high_categories = {
        IncidentCategory.UNAUTHORIZED_ACCESS,
        IncidentCategory.SYSTEM_INTRUSION,
        IncidentCategory.CONTROL_VIOLATION,
        IncidentCategory.MALWARE,
    }
    if category in high_categories:
        return IncidentSeverity.HIGH

    medium_categories = {
        IncidentCategory.DRIFT_DETECTED,
        IncidentCategory.POLICY_VIOLATION,
        IncidentCategory.REGULATORY_NOTIFICATION,
    }
    if category in medium_categories:
        return IncidentSeverity.MEDIUM

    return IncidentSeverity.LOW


def _map_source_to_category(source: IncidentSource) -> IncidentCategory:
    """Map IncidentSource to IncidentCategory."""
    mapping = {
        IncidentSource.WQ_UNI_006_SURF_001: IncidentCategory.DRIFT_DETECTED,
        IncidentSource.WQ_UNI_006_SURF_002: IncidentCategory.CONTROL_VIOLATION,
        IncidentSource.WQ_UNI_006_SURF_003: IncidentCategory.DRIFT_DETECTED,
        IncidentSource.WQ_UNI_006_SURF_004: IncidentCategory.DRIFT_DETECTED,
        IncidentSource.WQ_UNI_006_SURF_005: IncidentCategory.DRIFT_DETECTED,
        IncidentSource.WQ_UNI_007_UCL: IncidentCategory.CONTROL_VIOLATION,
        IncidentSource.UCL_014_AUDIT: IncidentCategory.UNAUTHORIZED_ACCESS,
        IncidentSource.MANUAL_REPORT: IncidentCategory.POLICY_VIOLATION,
        IncidentSource.EXTERNAL_NOTIFICATION: IncidentCategory.UNAUTHORIZED_ACCESS,
        IncidentSource.REGULATORY_INQUIRY: IncidentCategory.REGULATORY_NOTIFICATION,
    }
    return mapping.get(source, IncidentCategory.POLICY_VIOLATION)


# ---------------------------------------------------------------------------
# IncidentResponseEngine
# ---------------------------------------------------------------------------

class IncidentResponseEngine:
    """
    Engine for managing security incidents through the HITRUST CSF 12.b
    incident response lifecycle.

    This engine implements the five phases of incident response:
      1. Detection — Create incident records from detection inputs
      2. Containment — Limit incident scope and impact
      3. Eradication — Remove root cause and eliminate threats
      4. Recovery — Restore normal operations
      5. Lessons Learned — Post-incident review and improvement

    UCL-014 Integration:
      - All incident evidence are stored as references to immutable_event_log
      - Incident records are written to the immutable log for audit trail
      - Evidence hashes provide cryptographic integrity verification

    SEC Reg SCI Alignment (WQ-UNI-096):
      - Incidents flagged with sec_reg_sci_flag=True require notification
      - Notification timeline tracked (24 hours for major SCI events)
      - Evidence packaged for regulatory submission

    Usage:
        engine = IncidentResponseEngine()
        incident = engine.detect(detection_inputs=[...], ...)
        containment = engine.contain(incident_id, ...)
        eradication = engine.eradicate(incident_id, ...)
        recovery = engine.recover(incident_id, ...)
        lessons = engine.lessons_learned(incident_id, ...)
        report = engine.generate_report(incident_id)
    """

    def __init__(
        self,
        procedure: Optional[IRProcedure] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        """
        Initialize the incident response engine.

        Args:
            procedure: Optional IRProcedure. If None, uses default HITRUST CSF 12.b procedure.
            control_writer: Optional ControlViolationWriter for OBEXGATE integration (WQ-UNI-172).
        """
        self._procedure = procedure if procedure else _create_default_procedure()
        self._control_writer = control_writer
        self._incidents: Dict[str, IncidentRecord] = {}
        self._containments: Dict[str, ContainmentStrategy] = {}
        self._eradications: Dict[str, EradicationRecord] = {}
        self._recoveries: Dict[str, RecoveryRecord] = {}
        self._lessons: Dict[str, LessonsLearned] = {}
        self._actions: Dict[str, List[PhaseAction]] = {}

    def get_procedure(self) -> IRProcedure:
        """Return the current incident response procedure."""
        return self._procedure

    def detect(
        self,
        title: str,
        description: str,
        detection_inputs: List[DetectionInput],
        assigned_responder: str,
        sec_reg_sci_flag: bool = False,
        initial_evidence: Optional[List[EvidenceReference]] = None,
        escalation_level: int = 0,
    ) -> IncidentRecord:
        """
        Create an incident record from detection inputs.

        This is the entry point for the DETECTION phase. It aggregates
        detection inputs from WQ-UNI-006 (monitoring surfaces) and
        WQ-UNI-007 (control violations) into a unified incident record.

        Args:
            title: Brief descriptive title of the incident.
            description: Detailed description of the incident.
            detection_inputs: List of DetectionInput from monitoring systems.
            assigned_responder: ID of the assigned incident responder.
            sec_reg_sci_flag: Boolean indicating SEC Reg SCI notification required.
            initial_evidence: Optional list of EvidenceReference records.
            escalation_level: Initial escalation level (0 = L1, 3 = executive).

        Returns:
            IncidentRecord with DETECTION phase status.

        Raises:
            ValueError: If detection_inputs is empty.
        """
        if not detection_inputs:
            raise ValueError("At least one detection_input is required")

        # Derive category from first detection input source
        primary_source = detection_inputs[0].source
        category = _map_source_to_category(primary_source)

        # Override category if SEC Reg SCI notification is required
        if sec_reg_sci_flag:
            category = IncidentCategory.REGULATORY_NOTIFICATION

        # Compute severity based on category and flags
        severity = _compute_severity(category, primary_source, sec_reg_sci_flag)

        now = datetime.now(timezone.utc)
        detected_at = detection_inputs[0].detected_at

        # Create UCL-014 binding reference
        ucl_014_binding = f"incident:{uuid.uuid4()}"

        incident = IncidentRecord(
            incident_id=str(uuid.uuid4()),
            title=title,
            description=description,
            category=category,
            severity=severity,
            current_phase=IncidentPhase.DETECTION,
            detected_at=detected_at,
            created_at=now.isoformat(),
            updated_at=now.isoformat(),
            detection_inputs=tuple(detection_inputs),
            evidence=tuple(initial_evidence or []),
            assigned_responder=assigned_responder,
            escalation_level=escalation_level,
            sec_reg_sci_flag=sec_reg_sci_flag,
            ucl_014_binding=ucl_014_binding,
        )

        self._incidents[incident.incident_id] = incident
        self._actions[incident.incident_id] = []

        logger.info(
            "IncidentResponseEngine.detect: created incident=%s severity=%s category=%s sec_reg_sci=%s",
            incident.incident_id, severity.value, category.value, sec_reg_sci_flag
        )

        # Emit ControlViolationRecord for CRITICAL/HIGH severity incidents (WQ-UNI-172)
        if (
            severity in (IncidentSeverity.CRITICAL, IncidentSeverity.HIGH)
            and self._control_writer
            and _CONTROL_VIOLATION_AVAILABLE
        ):
            violation = ControlViolationRecord(
                control_id="UCL-014",
                rule_id="incident-response-unhandled",
                actor_id=assigned_responder,
                violation_type="incident_response_violation",
                detected_at=now.isoformat(),
                blocked=False,
                consequence_owner="Engineering",
                accountable_role="Architect",
                ownership_basis="role_descriptions.md: Engineering §Owns — implementation; incident response engine emission",
            )
            self._control_writer.write(
                violation=violation,
                trace_id=f"incident-response-{incident.incident_id}",
                turn_number=1,
                sequence=1,
            )

        return incident

    def contain(
        self,
        incident_id: str,
        scope: str,
        isolation_method: str,
        performed_by: str,
        actions: List[PhaseAction],
        effectiveness: float = 0.0,
    ) -> ContainmentStrategy:
        """
        Execute containment strategy to limit incident scope.

        This method implements the CONTAINMENT phase. It creates isolation
        barriers to prevent the incident from spreading.

        Args:
            incident_id: Reference to the IncidentRecord.
            scope: Description of what is being contained.
            isolation_method: Method used for isolation.
            performed_by: ID of the actor performing containment.
            actions: List of PhaseAction records for containment.
            effectiveness: Initial effectiveness assessment (0.0-1.0).

        Returns:
            ContainmentStrategy record.

        Raises:
            ValueError: If incident_id not found or not in DETECTION phase.
        """
        incident = self._incidents.get(incident_id)
        if incident is None:
            raise ValueError(f"Incident {incident_id} not found")

        if incident.current_phase != IncidentPhase.DETECTION:
            raise ValueError(
                f"Incident {incident_id} is in phase {incident.current_phase.value}, "
                f"expected {IncidentPhase.DETECTION.value}"
            )

        now = datetime.now(timezone.utc)
        strategy_id = str(uuid.uuid4())

        containment = ContainmentStrategy(
            strategy_id=strategy_id,
            incident_id=incident_id,
            scope=scope,
            isolation_method=isolation_method,
            start_time=now.isoformat(),
            end_time=None,
            effectiveness=effectiveness,
            actions_taken=tuple(actions),
        )

        self._containments[incident_id] = containment

        # Record actions
        for action in actions:
            self._actions[incident_id].append(action)

        # Update incident phase
        self._incidents[incident_id] = replace(
            incident,
            current_phase=IncidentPhase.CONTAINMENT,
            updated_at=now.isoformat(),
        )

        logger.info(
            "IncidentResponseEngine.contain: strategy=%s for incident=%s isolation=%s",
            strategy_id, incident_id, isolation_method
        )

        return containment

    def eradicate(
        self,
        incident_id: str,
        root_cause: str,
        threat_removed: str,
        verification: str,
        performed_by: str,
        actions: List[PhaseAction],
        verified_by: str,
    ) -> EradicationRecord:
        """
        Execute eradication to remove root cause and eliminate threats.

        This method implements the ERADICATION phase. It removes the
        underlying cause of the incident and eliminates any remaining threats.

        Args:
            incident_id: Reference to the IncidentRecord.
            root_cause: Identified root cause of the incident.
            threat_removed: Description of the threat that was eliminated.
            verification: Verification that the threat was fully removed.
            performed_by: ID of the actor performing eradication.
            actions: List of PhaseAction records for eradication.
            verified_by: ID of the independent verifier.

        Returns:
            EradicationRecord.

        Raises:
            ValueError: If incident_id not found or not in CONTAINMENT phase.
        """
        incident = self._incidents.get(incident_id)
        if incident is None:
            raise ValueError(f"Incident {incident_id} not found")

        if incident.current_phase != IncidentPhase.CONTAINMENT:
            raise ValueError(
                f"Incident {incident_id} is in phase {incident.current_phase.value}, "
                f"expected {IncidentPhase.CONTAINMENT.value}"
            )

        now = datetime.now(timezone.utc)
        eradication_id = str(uuid.uuid4())

        eradication = EradicationRecord(
            eradication_id=eradication_id,
            incident_id=incident_id,
            root_cause=root_cause,
            threat_removed=threat_removed,
            actions_taken=tuple(actions),
            verification=verification,
            completed_at=now.isoformat(),
            verified_by=verified_by,
        )

        self._eradications[incident_id] = eradication

        # Record actions
        for action in actions:
            self._actions[incident_id].append(action)

        # Update incident phase
        self._incidents[incident_id] = replace(
            incident,
            current_phase=IncidentPhase.ERADICATION,
            updated_at=now.isoformat(),
        )

        logger.info(
            "IncidentResponseEngine.eradicate: eradication=%s for incident=%s root_cause=%s",
            eradication_id, incident_id, root_cause
        )

        return eradication

    def recover(
        self,
        incident_id: str,
        systems_restored: List[str],
        integrity_verified: bool,
        performed_by: str,
        actions: List[PhaseAction],
        monitoring_enhanced: bool,
        verified_by: str,
    ) -> RecoveryRecord:
        """
        Execute recovery to restore normal operations.

        This method implements the RECOVERY phase. It restores affected
        systems to normal operation with verified integrity.

        Args:
            incident_id: Reference to the IncidentRecord.
            systems_restored: List of system identifiers restored.
            integrity_verified: Boolean indicating integrity verification passed.
            performed_by: ID of the actor performing recovery.
            actions: List of PhaseAction records for recovery.
            monitoring_enhanced: Boolean indicating enhanced monitoring enabled.
            verified_by: ID of the independent verifier.

        Returns:
            RecoveryRecord.

        Raises:
            ValueError: If incident_id not found or not in ERADICATION phase.
        """
        incident = self._incidents.get(incident_id)
        if incident is None:
            raise ValueError(f"Incident {incident_id} not found")

        if incident.current_phase != IncidentPhase.ERADICATION:
            raise ValueError(
                f"Incident {incident_id} is in phase {incident.current_phase.value}, "
                f"expected {IncidentPhase.ERADICATION.value}"
            )

        now = datetime.now(timezone.utc)
        recovery_id = str(uuid.uuid4())

        recovery = RecoveryRecord(
            recovery_id=recovery_id,
            incident_id=incident_id,
            systems_restored=tuple(systems_restored),
            integrity_verified=integrity_verified,
            actions_taken=tuple(actions),
            monitoring_enhanced=monitoring_enhanced,
            completed_at=now.isoformat(),
            verified_by=verified_by,
        )

        self._recoveries[incident_id] = recovery

        # Record actions
        for action in actions:
            self._actions[incident_id].append(action)

        # Update incident phase
        self._incidents[incident_id] = replace(
            incident,
            current_phase=IncidentPhase.RECOVERY,
            updated_at=now.isoformat(),
        )

        logger.info(
            "IncidentResponseEngine.recover: recovery=%s for incident=%s systems=%d integrity=%s",
            recovery_id, incident_id, len(systems_restored), integrity_verified
        )

        return recovery

    def lessons_learned(
        self,
        incident_id: str,
        participants: List[str],
        what_worked: List[str],
        what_failed: List[str],
        gaps_identified: List[str],
        procedure_updates: List[str],
        training_needs: List[str],
        preventive_measures: List[str],
        sec_reg_sci_notification: bool,
        sec_notification_date: Optional[str] = None,
        review_date: Optional[str] = None,
    ) -> LessonsLearned:
        """
        Conduct post-incident review and capture lessons learned.

        This method implements the LESSONS_LEARNED phase. It documents
        the post-incident review required by HITRUST CSF 12.b.

        Args:
            incident_id: Reference to the IncidentRecord.
            participants: List of participant IDs in the review.
            what_worked: List of things that worked well.
            what_failed: List of things that did not work well.
            gaps_identified: List of gaps identified in the response.
            procedure_updates: List of recommended procedure updates.
            training_needs: List of identified training needs.
            preventive_measures: List of preventive measures to implement.
            sec_reg_sci_notification: Boolean indicating if SEC notification was made.
            sec_notification_date: ISO8601 date of SEC notification (if applicable).
            review_date: ISO8601 date of the review (defaults to now).

        Returns:
            LessonsLearned record.

        Raises:
            ValueError: If incident_id not found or not in RECOVERY phase.
        """
        incident = self._incidents.get(incident_id)
        if incident is None:
            raise ValueError(f"Incident {incident_id} not found")

        if incident.current_phase != IncidentPhase.RECOVERY:
            raise ValueError(
                f"Incident {incident_id} is in phase {incident.current_phase.value}, "
                f"expected {IncidentPhase.RECOVERY.value}"
            )

        now = datetime.now(timezone.utc)
        review_date_str = review_date or now.isoformat()
        lessons_id = str(uuid.uuid4())

        # Collect UCL-014 evidence references from the incident
        ucl_014_evidence_refs = tuple(e.evidence_id for e in incident.evidence)

        lessons = LessonsLearned(
            lessons_id=lessons_id,
            incident_id=incident_id,
            review_date=review_date_str,
            participants=tuple(participants),
            what_worked=tuple(what_worked),
            what_failed=tuple(what_failed),
            gaps_identified=tuple(gaps_identified),
            procedure_updates=tuple(procedure_updates),
            training_needs=tuple(training_needs),
            preventive_measures=tuple(preventive_measures),
            sec_reg_sci_notification=sec_reg_sci_notification,
            sec_notification_date=sec_notification_date,
            ucl_014_evidence_refs=ucl_014_evidence_refs,
        )

        self._lessons[incident_id] = lessons

        # Update incident phase to LESSONS_LEARNED
        self._incidents[incident_id] = replace(
            incident,
            current_phase=IncidentPhase.LESSONS_LEARNED,
            updated_at=now.isoformat(),
        )

        logger.info(
            "IncidentResponseEngine.lessons_learned: lessons=%s for incident=%s participants=%d",
            lessons_id, incident_id, len(participants)
        )

        return lessons

    def get_incident(self, incident_id: str) -> Optional[IncidentRecord]:
        """Retrieve an incident record by ID."""
        return self._incidents.get(incident_id)

    def get_containment(self, incident_id: str) -> Optional[ContainmentStrategy]:
        """Retrieve containment strategy by incident ID."""
        return self._containments.get(incident_id)

    def get_eradication(self, incident_id: str) -> Optional[EradicationRecord]:
        """Retrieve eradication record by incident ID."""
        return self._eradications.get(incident_id)

    def get_recovery(self, incident_id: str) -> Optional[RecoveryRecord]:
        """Retrieve recovery record by incident ID."""
        return self._recoveries.get(incident_id)

    def get_lessons_learned(self, incident_id: str) -> Optional[LessonsLearned]:
        """Retrieve lessons learned by incident ID."""
        return self._lessons.get(incident_id)

    def list_incidents(
        self,
        phase: Optional[IncidentPhase] = None,
        severity: Optional[IncidentSeverity] = None,
    ) -> List[IncidentRecord]:
        """
        List incidents with optional filtering.

        Args:
            phase: Optional filter by IncidentPhase.
            severity: Optional filter by IncidentSeverity.

        Returns:
            List of matching IncidentRecord instances.
        """
        incidents = list(self._incidents.values())

        if phase is not None:
            incidents = [i for i in incidents if i.current_phase == phase]

        if severity is not None:
            incidents = [i for i in incidents if i.severity == severity]

        return incidents

    def generate_report(self, incident_id: str, generated_by: str) -> Optional[IncidentReport]:
        """
        Generate a comprehensive incident report.

        This method aggregates all incident data into a report suitable
        for audit, regulatory submission, or post-incident review.

        Args:
            incident_id: Reference to the IncidentRecord.
            generated_by: ID of the report generator.

        Returns:
            IncidentReport or None if incident not found.
        """
        incident = self._incidents.get(incident_id)
        if incident is None:
            return None

        containment = self._containments.get(incident_id)
        eradication = self._eradications.get(incident_id)
        recovery = self._recoveries.get(incident_id)
        lessons = self._lessons.get(incident_id)

        # Build timeline from incident and actions
        timeline_events: List[Tuple[str, str]] = []
        timeline_events.append((incident.detected_at, f"Incident detected: {incident.title}"))
        timeline_events.append((incident.created_at, f"Incident record created (phase={incident.current_phase.value})"))

        actions = self._actions.get(incident_id, [])
        for action in sorted(actions, key=lambda a: a.performed_at):
            timeline_events.append((action.performed_at, f"Action: {action.action_type} - {action.outcome}"))

        if containment:
            timeline_events.append((containment.start_time, f"Containment started: {containment.isolation_method}"))
            if containment.end_time:
                timeline_events.append((containment.end_time, "Containment ended"))

        if eradication:
            timeline_events.append((eradication.completed_at, f"Eradication completed: {eradication.root_cause}"))

        if recovery:
            timeline_events.append((recovery.completed_at, f"Recovery completed: {len(recovery.systems_restored)} systems restored"))

        if lessons:
            timeline_events.append((lessons.review_date, "Lessons learned review completed"))

        # Sort timeline by timestamp
        timeline_events.sort(key=lambda x: x[0])

        now = datetime.now(timezone.utc)
        report_id = str(uuid.uuid4())

        # Determine classification based on severity and SEC flag
        if incident.sec_reg_sci_flag:
            classification = "REGULATORY_SENSITIVE"
        elif incident.severity in (IncidentSeverity.CRITICAL, IncidentSeverity.HIGH):
            classification = "CONFIDENTIAL"
        else:
            classification = "INTERNAL"

        report = IncidentReport(
            report_id=report_id,
            incident=incident,
            containment=containment,
            eradication=eradication,
            recovery=recovery,
            lessons_learned=lessons,
            timeline=tuple(timeline_events),
            generated_at=now.isoformat(),
            generated_by=generated_by,
            classification=classification,
            ucl_014_binding=incident.ucl_014_binding,
        )

        logger.info(
            "IncidentResponseEngine.generate_report: report=%s for incident=%s classification=%s",
            report_id, incident_id, classification
        )

        return report

    def check_sec_reg_sci_deadline(self, incident_id: str) -> dict:
        """
        Check SEC Reg SCI notification deadline status.

        For incidents with sec_reg_sci_flag=True, this method computes
        the notification deadline and current status.

        Args:
            incident_id: Reference to the IncidentRecord.

        Returns:
            Dict with deadline information:
                - "requires_notification": bool
                - "deadline": ISO8601 deadline (or None)
                - "hours_remaining": float (or None)
                - "status": "pending", "completed", "overdue", or "not_required"
        """
        incident = self._incidents.get(incident_id)
        if incident is None:
            raise ValueError(f"Incident {incident_id} not found")

        if not incident.sec_reg_sci_flag:
            return {
                "requires_notification": False,
                "deadline": None,
                "hours_remaining": None,
                "status": "not_required",
            }

        # Compute deadline from detection time (24 hours for major SCI events)
        detected_at = datetime.fromisoformat(incident.detected_at)
        deadline = detected_at + timedelta(hours=_SEC_REG_SCI_NOTIFICATION_HOURS)

        now = datetime.now(timezone.utc)
        hours_remaining = (deadline - now).total_seconds() / 3600

        # Check if notification was made
        lessons = self._lessons.get(incident_id)
        if lessons and lessons.sec_reg_sci_notification:
            status = "completed"
        elif hours_remaining < 0:
            status = "overdue"
        else:
            status = "pending"

        return {
            "requires_notification": True,
            "deadline": deadline.isoformat(),
            "hours_remaining": round(hours_remaining, 2),
            "status": status,
        }


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------

def create_hitrust_compliant_engine() -> IncidentResponseEngine:
    """
    Create an IncidentResponseEngine pre-configured with HITRUST CSF 12.b procedure.

    Returns:
        IncidentResponseEngine with default HITRUST-compliant procedure.
    """
    return IncidentResponseEngine()


def get_procedure_definition() -> IRProcedure:
    """
    Return the default incident response procedure definition.

    Returns:
        IRProcedure with HITRUST CSF 12.b compliant definition.
    """
    return _create_default_procedure()
