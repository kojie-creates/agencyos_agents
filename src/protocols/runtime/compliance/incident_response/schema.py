# WQ-UNI-110
"""
WQ-UNI-110 — HITRUST CSF 12.b Incident Response Procedure Module Schema.

Defines frozen dataclasses and enumerations for the incident response procedure
module, satisfying HITRUST CSF 12.b (Incident Response and Management) requirements.

This module implements an actionable incident response procedure with defined phases:
  1. Detection — Identification of security incidents via monitoring inputs
  2. Containment — Limiting the scope and impact of the incident
  3. Eradication — Removing the root cause and threat actors
  4. Recovery — Restoring normal operations and verifying integrity
  5. Lessons Learned — Post-incident review and procedure improvement

Dependencies:
  - WQ-UNI-006 (Continuous Monitoring): Provides detection inputs via SURF-001..SURF-005
  - WQ-UNI-007 (Control Violation Alerting): Provides control violation alerts as incident triggers
  - UCL-014 (Immutable Audit Event Log): Provides evidence storage and traceability
  - WQ-UNI-096 (SEC Reg SCI Notification): Alignment for regulatory notification requirements

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. IncidentPhase is exhaustive — no implicit states.
  4. All records carry ISO8601 timestamps for temporal validity.
  5. Evidence references are explicit — UCL-014 binding required.

HITRUST CSF 12.b Requirement:
  "Incident Response and Management — A formal security incident response
  procedure shall be established and maintained. The procedure shall define
  roles, responsibilities, escalation paths, detection mechanisms, containment
  procedures, eradication steps, recovery processes, and post-incident review."
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class IncidentPhase(str, enum.Enum):
    """
    Enumeration of incident response phases per HITRUST CSF 12.b.

    These phases represent the lifecycle of an incident from detection
    through post-incident review. Each phase has explicit entry and exit
    criteria.

    Values:
        DETECTION       — Incident identified via monitoring or report.
        CONTAINMENT     — Actions taken to limit scope and impact.
        ERADICATION     — Root cause removal and threat elimination.
        RECOVERY        — Restoration of normal operations.
        LESSONS_LEARNED — Post-incident review and procedure updates.
    """
    DETECTION = "detection"
    CONTAINMENT = "containment"
    ERADICATION = "eradication"
    RECOVERY = "recovery"
    LESSONS_LEARNED = "lessons_learned"


class IncidentSeverity(str, enum.Enum):
    """
    Classification of incident severity levels.

    Values:
        CRITICAL — System-wide impact, immediate response required.
        HIGH     — Significant impact, response within 1 hour.
        MEDIUM   — Moderate impact, response within 4 hours.
        LOW      — Minimal impact, response within 24 hours.
        INFORMATIONAL — No immediate action required, logged for review.
    """
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFORMATIONAL = "informational"


class IncidentCategory(str, enum.Enum):
    """
    Classification of incident categories for routing and response.

    Values:
        UNAUTHORIZED_ACCESS      — Unauthorized system or data access.
        DATA_BREACH              — Confirmed data exfiltration or exposure.
        MALWARE                  — Malicious software detected.
        DENIAL_OF_SERVICE        — Service availability impact.
        SYSTEM_INTRUSION         — Unauthorized system modification.
        CONTROL_VIOLATION        — UCL control violation detected.
        DRIFT_DETECTED           — Configuration or behavioral drift.
        REGULATORY_NOTIFICATION  — Requires regulatory notification (SEC Reg SCI).
        POLICY_VIOLATION         — Internal policy violation.
        FALSE_POSITIVE           — Determined to be non-incident after review.
    """
    UNAUTHORIZED_ACCESS = "unauthorized_access"
    DATA_BREACH = "data_breach"
    MALWARE = "malware"
    DENIAL_OF_SERVICE = "denial_of_service"
    SYSTEM_INTRUSION = "system_intrusion"
    CONTROL_VIOLATION = "control_violation"
    DRIFT_DETECTED = "drift_detected"
    REGULATORY_NOTIFICATION = "regulatory_notification"
    POLICY_VIOLATION = "policy_violation"
    FALSE_POSITIVE = "false_positive"


class IncidentSource(str, enum.Enum):
    """
    Source of incident detection.

    Values:
        WQ_UNI_006_SURF_001  — Runpack file integrity drift (WQ-UNI-006).
        WQ_UNI_006_SURF_002  — Unregistered mutation detected.
        WQ_UNI_006_SURF_003  — Performance regression alert.
        WQ_UNI_006_SURF_004  — Outcome store anomaly.
        WQ_UNI_006_SURF_005  — Decision type drift.
        WQ_UNI_007_UCL       — UCL control violation alert (WQ-UNI-007).
        UCL_014_AUDIT        — Audit log anomaly (UCL-014).
        MANUAL_REPORT        — Manually reported by personnel.
        EXTERNAL_NOTIFICATION — External party notification.
        REGULATORY_INQUIRY   — Regulatory body inquiry.
    """
    WQ_UNI_006_SURF_001 = "wq_uni_006_surf_001"
    WQ_UNI_006_SURF_002 = "wq_uni_006_surf_002"
    WQ_UNI_006_SURF_003 = "wq_uni_006_surf_003"
    WQ_UNI_006_SURF_004 = "wq_uni_006_surf_004"
    WQ_UNI_006_SURF_005 = "wq_uni_006_surf_005"
    WQ_UNI_007_UCL = "wq_uni_007_ucl"
    UCL_014_AUDIT = "ucl_014_audit"
    MANUAL_REPORT = "manual_report"
    EXTERNAL_NOTIFICATION = "external_notification"
    REGULATORY_INQUIRY = "regulatory_inquiry"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EvidenceReference:
    """
    Immutable reference to evidence stored in UCL-014 immutable event log.

    Fields:
        evidence_id:      Unique identifier for the evidence record.
        event_type:       Type of event in the immutable log.
        event_timestamp:  ISO8601 timestamp of the original event.
        log_path:         Path to the evidence in immutable_event_log.
        content_hash:     SHA-256 hash of the evidence content.
        description:      Human-readable description of the evidence.
    """
    evidence_id: str
    event_type: str
    event_timestamp: str
    log_path: str
    content_hash: str
    description: str

    def to_dict(self) -> dict:
        return {
            "evidence_id": self.evidence_id,
            "event_type": self.event_type,
            "event_timestamp": self.event_timestamp,
            "log_path": self.log_path,
            "content_hash": self.content_hash,
            "description": self.description,
        }


@dataclass(frozen=True)
class DetectionInput:
    """
    Immutable input from detection infrastructure (WQ-UNI-006 / WQ-UNI-007).

    Fields:
        input_id:         Unique identifier for this detection input.
        source:           IncidentSource indicating origin.
        source_alert_id:  Original alert ID from the source system.
        detected_at:      ISO8601 timestamp of detection.
        surface_id:       WQ-UNI-006 surface ID (if applicable).
        control_id:       UCL control ID (if WQ-UNI-007 triggered).
        description:      Human-readable description of the detection.
        raw_payload:      Original detection payload (serialized).
    """
    input_id: str
    source: IncidentSource
    source_alert_id: str
    detected_at: str
    surface_id: Optional[str]
    control_id: Optional[str]
    description: str
    raw_payload: dict

    def to_dict(self) -> dict:
        return {
            "input_id": self.input_id,
            "source": self.source.value,
            "source_alert_id": self.source_alert_id,
            "detected_at": self.detected_at,
            "surface_id": self.surface_id,
            "control_id": self.control_id,
            "description": self.description,
            "raw_payload": self.raw_payload,
        }


@dataclass(frozen=True)
class IncidentRecord:
    """
    Immutable core record of a security incident.

    This is the primary data structure tracking an incident through all
    phases of the response lifecycle.

    Fields:
        incident_id:        Unique identifier (UUID4 format).
        title:              Brief descriptive title of the incident.
        description:        Detailed description of the incident.
        category:           IncidentCategory classification.
        severity:           IncidentSeverity level.
        current_phase:      Current IncidentPhase in the lifecycle.
        detected_at:        ISO8601 timestamp of initial detection.
        created_at:         ISO8601 timestamp of record creation.
        updated_at:         ISO8601 timestamp of last update.
        detection_inputs:   Tuple of DetectionInput that triggered this incident.
        evidence:           Tuple of EvidenceReference records.
        assigned_responder: ID of the assigned incident responder.
        escalation_level:   Integer escalation level (0 = L1, 3 = executive).
        sec_reg_sci_flag:   Boolean indicating SEC Reg SCI notification required.
        ucl_014_binding:    Reference to UCL-014 immutable log entry.
    """
    incident_id: str
    title: str
    description: str
    category: IncidentCategory
    severity: IncidentSeverity
    current_phase: IncidentPhase
    detected_at: str
    created_at: str
    updated_at: str
    detection_inputs: Tuple[DetectionInput, ...]
    evidence: Tuple[EvidenceReference, ...]
    assigned_responder: str
    escalation_level: int
    sec_reg_sci_flag: bool
    ucl_014_binding: str
    # NIS2 Article 22/23 fields (WQ-UNI-376) - additive extension
    nis2_significance: Optional["IncidentSignificance"] = None
    cross_border_impact: Optional["CrossBorderImpact"] = None
    notification_timeline: Optional["NotificationTimeline"] = None

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "title": self.title,
            "description": self.description,
            "category": self.category.value,
            "severity": self.severity.value,
            "current_phase": self.current_phase.value,
            "detected_at": self.detected_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "detection_inputs": [d.to_dict() for d in self.detection_inputs],
            "evidence": [e.to_dict() for e in self.evidence],
            "assigned_responder": self.assigned_responder,
            "escalation_level": self.escalation_level,
            "sec_reg_sci_flag": self.sec_reg_sci_flag,
            "ucl_014_binding": self.ucl_014_binding,
            "nis2_significance": (
                self.nis2_significance.value
                if self.nis2_significance else None
            ),
            "cross_border_impact": (
                self.cross_border_impact.to_dict()
                if self.cross_border_impact else None
            ),
            "notification_timeline": (
                self.notification_timeline.to_dict()
                if self.notification_timeline else None
            ),
        }


@dataclass(frozen=True)
class PhaseAction:
    """
    Immutable record of an action taken during an incident phase.

    Fields:
        action_id:        Unique identifier for the action.
        incident_id:      Reference to the parent IncidentRecord.
        phase:            IncidentPhase during which this action was taken.
        action_type:      Type of action (e.g., "isolate_system", "rotate_credentials").
        description:      Human-readable description of the action.
        performed_by:     ID of the actor who performed the action.
        performed_at:     ISO8601 timestamp of action execution.
        outcome:          Outcome description ("success", "failed", "partial").
        evidence_created: Optional EvidenceReference created by this action.
        notes:            Optional implementation notes or observations.
    """
    action_id: str
    incident_id: str
    phase: IncidentPhase
    action_type: str
    description: str
    performed_by: str
    performed_at: str
    outcome: str
    evidence_created: Optional[EvidenceReference]
    notes: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "action_id": self.action_id,
            "incident_id": self.incident_id,
            "phase": self.phase.value,
            "action_type": self.action_type,
            "description": self.description,
            "performed_by": self.performed_by,
            "performed_at": self.performed_at,
            "outcome": self.outcome,
            "evidence_created": self.evidence_created.to_dict() if self.evidence_created else None,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class ContainmentStrategy:
    """
    Immutable containment strategy for an incident.

    Fields:
        strategy_id:      Unique identifier for this strategy.
        incident_id:      Reference to the parent IncidentRecord.
        scope:            Description of what is being contained.
        isolation_method: Method used for isolation (e.g., "network_segment", "disable_account").
        start_time:       ISO8601 timestamp when containment started.
        end_time:         ISO8601 timestamp when containment ended (None if active).
        effectiveness:    Assessment of containment effectiveness (0.0-1.0).
        actions_taken:    Tuple of PhaseAction records for containment.
    """
    strategy_id: str
    incident_id: str
    scope: str
    isolation_method: str
    start_time: str
    end_time: Optional[str]
    effectiveness: float
    actions_taken: Tuple[PhaseAction, ...]

    def to_dict(self) -> dict:
        return {
            "strategy_id": self.strategy_id,
            "incident_id": self.incident_id,
            "scope": self.scope,
            "isolation_method": self.isolation_method,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "effectiveness": self.effectiveness,
            "actions_taken": [a.to_dict() for a in self.actions_taken],
        }


@dataclass(frozen=True)
class EradicationRecord:
    """
    Immutable record of eradication actions taken.

    Fields:
        eradication_id:   Unique identifier for this eradication record.
        incident_id:      Reference to the parent IncidentRecord.
        root_cause:       Identified root cause of the incident.
        threat_removed:   Description of the threat that was eliminated.
        actions_taken:    Tuple of PhaseAction records for eradication.
        verification:     Verification that the threat was fully removed.
        completed_at:     ISO8601 timestamp of eradication completion.
        verified_by:      ID of the verifier.
    """
    eradication_id: str
    incident_id: str
    root_cause: str
    threat_removed: str
    actions_taken: Tuple[PhaseAction, ...]
    verification: str
    completed_at: str
    verified_by: str

    def to_dict(self) -> dict:
        return {
            "eradication_id": self.eradication_id,
            "incident_id": self.incident_id,
            "root_cause": self.root_cause,
            "threat_removed": self.threat_removed,
            "actions_taken": [a.to_dict() for a in self.actions_taken],
            "verification": self.verification,
            "completed_at": self.completed_at,
            "verified_by": self.verified_by,
        }


@dataclass(frozen=True)
class RecoveryRecord:
    """
    Immutable record of recovery actions and system restoration.

    Fields:
        recovery_id:      Unique identifier for this recovery record.
        incident_id:      Reference to the parent IncidentRecord.
        systems_restored: List of system identifiers that were restored.
        integrity_verified: Boolean indicating integrity verification passed.
        actions_taken:    Tuple of PhaseAction records for recovery.
        monitoring_enhanced: Boolean indicating enhanced monitoring enabled.
        completed_at:     ISO8601 timestamp of recovery completion.
        verified_by:      ID of the verifier.
    """
    recovery_id: str
    incident_id: str
    systems_restored: Tuple[str, ...]
    integrity_verified: bool
    actions_taken: Tuple[PhaseAction, ...]
    monitoring_enhanced: bool
    completed_at: str
    verified_by: str

    def to_dict(self) -> dict:
        return {
            "recovery_id": self.recovery_id,
            "incident_id": self.incident_id,
            "systems_restored": list(self.systems_restored),
            "integrity_verified": self.integrity_verified,
            "actions_taken": [a.to_dict() for a in self.actions_taken],
            "monitoring_enhanced": self.monitoring_enhanced,
            "completed_at": self.completed_at,
            "verified_by": self.verified_by,
        }


@dataclass(frozen=True)
class LessonsLearned:
    """
    Immutable record of post-incident lessons learned.

    This record captures the post-incident review required by HITRUST CSF 12.b.

    Fields:
        lessons_id:       Unique identifier for this lessons record.
        incident_id:      Reference to the parent IncidentRecord.
        review_date:      ISO8601 date of the post-incident review.
        participants:     Tuple of participant IDs in the review.
        what_worked:      Tuple of things that worked well during response.
        what_failed:      Tuple of things that did not work well.
        gaps_identified:  Tuple of gaps identified in the response process.
        procedure_updates: Tuple of recommended procedure updates.
        training_needs:   Tuple of identified training needs.
        preventive_measures: Tuple of preventive measures to implement.
        sec_reg_sci_notification: Boolean indicating if SEC notification was made.
        sec_notification_date: ISO8601 date of SEC notification (if applicable).
        ucl_014_evidence_refs: Tuple of UCL-014 evidence references from the incident.
    """
    lessons_id: str
    incident_id: str
    review_date: str
    participants: Tuple[str, ...]
    what_worked: Tuple[str, ...]
    what_failed: Tuple[str, ...]
    gaps_identified: Tuple[str, ...]
    procedure_updates: Tuple[str, ...]
    training_needs: Tuple[str, ...]
    preventive_measures: Tuple[str, ...]
    sec_reg_sci_notification: bool
    sec_notification_date: Optional[str]
    ucl_014_evidence_refs: Tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "lessons_id": self.lessons_id,
            "incident_id": self.incident_id,
            "review_date": self.review_date,
            "participants": list(self.participants),
            "what_worked": list(self.what_worked),
            "what_failed": list(self.what_failed),
            "gaps_identified": list(self.gaps_identified),
            "procedure_updates": list(self.procedure_updates),
            "training_needs": list(self.training_needs),
            "preventive_measures": list(self.preventive_measures),
            "sec_reg_sci_notification": self.sec_reg_sci_notification,
            "sec_notification_date": self.sec_notification_date,
            "ucl_014_evidence_refs": list(self.ucl_014_evidence_refs),
        }


@dataclass(frozen=True)
class IRProcedure:
    """
    Immutable incident response procedure definition.

    This defines the actionable procedure for responding to incidents,
    satisfying HITRUST CSF 12.b procedural requirements.

    Fields:
        procedure_id:     Unique identifier for this procedure.
        version:          Version string (date-based, e.g., "2026-04-14-v1").
        name:             Human-readable procedure name.
        scope:            Statement of procedure scope.
        roles:            Dict mapping role names to responsibilities.
        detection_inputs: List of accepted WQ-UNI-006/007 input types.
        evidence_binding: Reference to UCL-014 for evidence storage.
        sec_reg_sci_alignment: Boolean indicating SEC Reg SCI alignment.
        phases:           Ordered tuple of phase definitions.
        created_at:       ISO8601 timestamp of procedure creation.
        effective_date:   ISO8601 date when procedure became effective.
    """
    procedure_id: str
    version: str
    name: str
    scope: str
    roles: dict
    detection_inputs: Tuple[str, ...]
    evidence_binding: str
    sec_reg_sci_alignment: bool
    phases: Tuple[dict, ...]
    created_at: str
    effective_date: str

    def to_dict(self) -> dict:
        return {
            "procedure_id": self.procedure_id,
            "version": self.version,
            "name": self.name,
            "scope": self.scope,
            "roles": self.roles,
            "detection_inputs": list(self.detection_inputs),
            "evidence_binding": self.evidence_binding,
            "sec_reg_sci_alignment": self.sec_reg_sci_alignment,
            "phases": list(self.phases),
            "created_at": self.created_at,
            "effective_date": self.effective_date,
        }


@dataclass(frozen=True)
class IncidentReport:
    """
    Immutable incident report aggregating all incident data.

    This is the final output artifact for an incident, suitable for
    audit, regulatory submission, or post-incident review.

    Fields:
        report_id:        Unique identifier for this report.
        incident:         The IncidentRecord for this incident.
        containment:      Optional ContainmentStrategy record.
        eradication:      Optional EradicationRecord.
        recovery:         Optional RecoveryRecord.
        lessons_learned:  Optional LessonsLearned record.
        timeline:         Tuple of (timestamp, event) pairs for the incident timeline.
        generated_at:     ISO8601 timestamp of report generation.
        generated_by:     ID of the report generator.
        classification:   Classification level of the report.
        ucl_014_binding:  Reference to UCL-014 immutable log entry.
        cross_border_impact: Optional CrossBorderImpact (NIS2 Art. 22(3)).
        competent_authority: Optional CompetentAuthority for NIS2 notifications.
        notification_timeline: Optional NotificationTimeline for NIS2 Art. 23 tracking.
    """
    report_id: str
    incident: IncidentRecord
    containment: Optional[ContainmentStrategy]
    eradication: Optional[EradicationRecord]
    recovery: Optional[RecoveryRecord]
    lessons_learned: Optional[LessonsLearned]
    timeline: Tuple[Tuple[str, str], ...]
    generated_at: str
    generated_by: str
    classification: str
    ucl_014_binding: str
    # NIS2 Article 22/23 fields (WQ-UNI-376) - additive extension
    cross_border_impact: Optional["CrossBorderImpact"] = None
    competent_authority: Optional["CompetentAuthority"] = None
    notification_timeline: Optional["NotificationTimeline"] = None

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "incident": self.incident.to_dict(),
            "containment": self.containment.to_dict() if self.containment else None,
            "eradication": self.eradication.to_dict() if self.eradication else None,
            "recovery": self.recovery.to_dict() if self.recovery else None,
            "lessons_learned": self.lessons_learned.to_dict() if self.lessons_learned else None,
            "timeline": list(self.timeline),
            "generated_at": self.generated_at,
            "generated_by": self.generated_by,
            "classification": self.classification,
            "ucl_014_binding": self.ucl_014_binding,
            "cross_border_impact": (
                self.cross_border_impact.to_dict()
                if self.cross_border_impact else None
            ),
            "competent_authority": (
                self.competent_authority.to_dict()
                if self.competent_authority else None
            ),
            "notification_timeline": (
                self.notification_timeline.to_dict()
                if self.notification_timeline else None
            ),
        }
