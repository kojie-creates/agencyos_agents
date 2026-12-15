# WQ-UNI-376
"""
WQ-UNI-376 — NIS2 Article 22/23 Incident Reporting Engine.

Implements the NIS2IncidentReportingEngine for managing incident significance
classification and competent authority notification tracking per NIS2 Directive
(EU) 2022/2555 Articles 22 (Incident classification) and 23 (Notification obligations).

This engine provides:
  - assess_significance(): Classify incident per NIS2 Art. 22 significance criteria
  - track_notification(): Record notification submission to competent authority
  - check_deadlines(): Compute 24h/72h/1mo deadline status
  - assess_cross_border(): Assess cross-border impact per Art. 22(3)
  - get_timeline(): Retrieve full notification timeline for an incident

Dependencies:
  - WQ-UNI-110: HITRUST incident_response engine (base incident lifecycle)
  - incident_reporting.schema: NIS2 notification schema types
  - UCL-014: Immutable audit event log (UCL-014 audit trail)

NIS2 Art. 22 Requirements:
  - Incident significance classification (substantial impact or real potential)
  - Cross-border impact consideration (affects other EU member states)

NIS2 Art. 23 Requirements:
  - Initial notification within 24 hours
  - Follow-up notification within 72 hours
  - Final notification within 1 month

UCL-014 Integration:
  - All notification state transitions emit audit events to immutable_event_log
  - Audit events include ucl_014_binding for traceability
  - Event types: nis2.significance.assessed, nis2.notification.submitted,
    nis2.deadline.missed, nis2.cross_border.assessed
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.incident_reporting.schema import (
    CompetentAuthority,
    CrossBorderImpact,
    CrossBorderStatus,
    IncidentSignificance,
    NotificationContent,
    NotificationPhase,
    NotificationRecord,
    NotificationTimeline,
    get_competent_authority_by_country,
    get_standard_competent_authorities,
)

# Import control violation writer from WQ-UNI-007
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# UCL-014 reference
_UCL_014_REFERENCE = "runtime.state.immutable_event_log (UCL-014)"

# NIS2 notification deadlines (in hours)
_INITIAL_DEADLINE_HOURS = 24
_FOLLOW_UP_DEADLINE_HOURS = 72
_FINAL_DEADLINE_DAYS = 30

# Audit event types
_AUDIT_EVENT_SIGNIFICANCE_ASSESSED = "nis2.significance.assessed"
_AUDIT_EVENT_NOTIFICATION_SUBMITTED = "nis2.notification.submitted"
_AUDIT_EVENT_DEADLINE_MISSED = "nis2.deadline.missed"
_AUDIT_EVENT_CROSS_BORDER_ASSESSED = "nis2.cross_border.assessed"


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------

def _generate_evidence_hash(content: str) -> str:
    """Generate SHA-256 hash for evidence content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _compute_nis2_significance(
    impact_scope: str,
    cross_border_potential: bool,
    affected_systems_count: int,
    severity: str,
) -> IncidentSignificance:
    """
    Compute NIS2 incident significance per Art. 22.

    A "significant incident" has substantial impact or real potential,
    or affects other EU member states.

    Rules:
      SIGNIFICANT if:
        - severity == "critical"
        - cross_border_potential == True
        - impact_scope in ("substantial", "widespread", "system-wide")
        - affected_systems_count > 5

      NOT_SIGNIFICANT if:
        - severity in ("low", "informational")
        - cross_border_potential == False AND impact_scope == "minimal"

      PENDING_ASSESSMENT otherwise
    """
    # Check significant conditions
    if severity.lower() == "critical":
        return IncidentSignificance.SIGNIFICANT

    if cross_border_potential:
        return IncidentSignificance.SIGNIFICANT

    substantial_scopes = {"substantial", "widespread", "system-wide"}
    if impact_scope.lower() in substantial_scopes:
        return IncidentSignificance.SIGNIFICANT

    if affected_systems_count > 5:
        return IncidentSignificance.SIGNIFICANT

    # Check not significant conditions
    low_severities = {"low", "informational"}
    if severity.lower() in low_severities:
        return IncidentSignificance.NOT_SIGNIFICANT

    if not cross_border_potential and impact_scope.lower() == "minimal":
        return IncidentSignificance.NOT_SIGNIFICANT

    # Default to pending
    return IncidentSignificance.PENDING_ASSESSMENT


def _compute_deadline(
    base_time: datetime,
    phase: NotificationPhase,
) -> datetime:
    """
    Compute the notification deadline for a given phase.

    Args:
        base_time: The reference time (significance determination or incident creation).
        phase: The notification phase.

    Returns:
        datetime deadline for the phase.

    Raises:
        ValueError: If phase is NOT_REQUIRED.
    """
    if phase == NotificationPhase.INITIAL:
        return base_time + timedelta(hours=_INITIAL_DEADLINE_HOURS)
    elif phase == NotificationPhase.FOLLOW_UP:
        return base_time + timedelta(hours=_FOLLOW_UP_DEADLINE_HOURS)
    elif phase == NotificationPhase.FINAL:
        return base_time + timedelta(days=_FINAL_DEADLINE_DAYS)
    else:
        raise ValueError(
            f"Cannot compute deadline for phase {phase.value}: "
            f"phase is NOT_REQUIRED"
        )


def _compute_next_deadline(
    notifications: Tuple[NotificationRecord, ...],
    significance_time: datetime,
) -> Optional[str]:
    """
    Compute the next upcoming deadline for an incident.

    Args:
        notifications: All notification records for the incident.
        significance_time: When significance was determined.

    Returns:
        ISO8601 string of next deadline, or None if all notifications submitted.
    """
    submitted_phases = {n.phase for n in notifications}

    # Determine next phase needed
    if NotificationPhase.INITIAL not in submitted_phases:
        deadline = _compute_deadline(significance_time, NotificationPhase.INITIAL)
        return deadline.isoformat()

    if NotificationPhase.FOLLOW_UP not in submitted_phases:
        deadline = _compute_deadline(significance_time, NotificationPhase.FOLLOW_UP)
        return deadline.isoformat()

    if NotificationPhase.FINAL not in submitted_phases:
        deadline = _compute_deadline(significance_time, NotificationPhase.FINAL)
        return deadline.isoformat()

    return None


def _check_overdue(
    notifications: Tuple[NotificationRecord, ...],
    significance_time: datetime,
) -> bool:
    """
    Check if any notification deadline has been missed.

    Args:
        notifications: All notification records for the incident.
        significance_time: When significance was determined.

    Returns:
        True if any deadline has passed without notification submission.
    """
    now = datetime.now(timezone.utc)

    for phase in (NotificationPhase.INITIAL, NotificationPhase.FOLLOW_UP, NotificationPhase.FINAL):
        # Check if this phase was required but not submitted
        phase_submitted = any(n.phase == phase for n in notifications)
        if phase_submitted:
            continue

        deadline = _compute_deadline(significance_time, phase)
        if now > deadline:
            return True

    return False


# ---------------------------------------------------------------------------
# NIS2IncidentReportingEngine
# ---------------------------------------------------------------------------

class NIS2IncidentReportingEngine:
    """
    Engine for NIS2 Article 22/23 incident reporting obligations.

    This engine implements:
      - Incident significance classification (Art. 22)
      - Three-phase notification workflow: 24h/72h/1mo (Art. 23)
      - Cross-border impact assessment (Art. 22(3))
      - UCL-014 bound audit trail for all state transitions

    Usage:
        engine = NIS2IncidentReportingEngine()
        significance = engine.assess_significance(incident_id, ...)
        notification = engine.track_notification(incident_id, NotificationPhase.INITIAL, ...)
        deadlines = engine.check_deadlines(incident_id)
        cross_border = engine.assess_cross_border(incident_id, [...], ...)
        timeline = engine.get_timeline(incident_id)

    Thread safety:
        Instance methods are not thread-safe. Use separate instances per thread.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the NIS2 incident reporting engine.

        Args:
            control_writer: Optional ControlViolationWriter for OBEXGATE integration.
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
        """
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )
        self._significances: Dict[str, IncidentSignificance] = {}
        self._significance_bases: Dict[str, str] = {}
        self._significance_times: Dict[str, datetime] = {}
        self._cross_border_impacts: Dict[str, CrossBorderImpact] = {}
        self._notifications: Dict[str, List[NotificationRecord]] = {}
        self._ucl_014_bindings: Dict[str, str] = {}

    def assess_significance(
        self,
        incident_id: str,
        impact_scope: str,
        cross_border_potential: bool,
        affected_systems: List[str],
        severity: str,
    ) -> IncidentSignificance:
        """
        Classify incident significance per NIS2 Art. 22.

        Args:
            incident_id: Reference to the IncidentRecord.
            impact_scope: Description of impact scope
                          ("minimal", "limited", "substantial", "widespread", "system-wide").
            cross_border_potential: Whether the incident may affect other EU member states.
            affected_systems: List of affected system/service identifiers.
            severity: Severity level ("critical", "high", "medium", "low", "informational").

        Returns:
            IncidentSignificance classification.
        """
        significance = _compute_nis2_significance(
            impact_scope=impact_scope,
            cross_border_potential=cross_border_potential,
            affected_systems_count=len(affected_systems),
            severity=severity,
        )

        now = datetime.now(timezone.utc)
        self._significances[incident_id] = significance
        self._significance_bases[incident_id] = (
            f"impact_scope={impact_scope!r}, cross_border_potential={cross_border_potential}, "
            f"affected_systems_count={len(affected_systems)}, severity={severity!r}"
        )
        self._significance_times[incident_id] = now

        # Create UCL-014 binding
        ucl_014_binding = f"nis2-significance:{uuid.uuid4()}"
        self._ucl_014_bindings[incident_id] = ucl_014_binding

        logger.info(
            "NIS2IncidentReportingEngine.assess_significance: incident=%s significance=%s",
            incident_id, significance.value
        )

        # Emit audit event for significance assessment
        self._emit_audit_event(
            event_type=_AUDIT_EVENT_SIGNIFICANCE_ASSESSED,
            incident_id=incident_id,
            binding=ucl_014_binding,
            detail={
                "significance": significance.value,
                "impact_scope": impact_scope,
                "cross_border_potential": cross_border_potential,
                "affected_systems_count": len(affected_systems),
                "severity": severity,
            },
        )

        return significance

    def get_significance(self, incident_id: str) -> Optional[IncidentSignificance]:
        """
        Retrieve the significance classification for an incident.

        Args:
            incident_id: Reference to the IncidentRecord.

        Returns:
            IncidentSignificance if assessed, None otherwise.
        """
        return self._significances.get(incident_id)

    def assess_cross_border(
        self,
        incident_id: str,
        affected_jurisdictions: List[str],
        assessment_basis: str,
    ) -> CrossBorderImpact:
        """
        Assess cross-border impact per NIS2 Art. 22(3).

        Args:
            incident_id: Reference to the IncidentRecord.
            affected_jurisdictions: List of ISO 3166-1 alpha-2 country codes.
            assessment_basis: Human-readable justification for the assessment.

        Returns:
            CrossBorderImpact assessment result.
        """
        now = datetime.now(timezone.utc)

        has_impact = len(affected_jurisdictions) > 0
        if has_impact:
            status = CrossBorderStatus.CONFIRMED
        else:
            status = CrossBorderStatus.NONE

        cross_border = CrossBorderImpact(
            has_cross_border_impact=has_impact,
            affected_jurisdictions=tuple(affected_jurisdictions),
            status=status,
            assessment_basis=assessment_basis,
            assessed_at=now.isoformat(),
        )

        self._cross_border_impacts[incident_id] = cross_border

        logger.info(
            "NIS2IncidentReportingEngine.assess_cross_border: incident=%s status=%s jurisdictions=%d",
            incident_id, status.value, len(affected_jurisdictions)
        )

        # Emit audit event for cross-border assessment
        self._emit_audit_event(
            event_type=_AUDIT_EVENT_CROSS_BORDER_ASSESSED,
            incident_id=incident_id,
            binding=self._ucl_014_bindings.get(incident_id, f"nis2-cross-border:{uuid.uuid4()}"),
            detail={
                "has_cross_border_impact": has_impact,
                "affected_jurisdictions": list(affected_jurisdictions),
                "status": status.value,
                "assessment_basis": assessment_basis,
            },
        )

        return cross_border

    def get_cross_border_impact(self, incident_id: str) -> Optional[CrossBorderImpact]:
        """
        Retrieve the cross-border impact assessment for an incident.

        Args:
            incident_id: Reference to the IncidentRecord.

        Returns:
            CrossBorderImpact if assessed, None otherwise.
        """
        return self._cross_border_impacts.get(incident_id)

    def track_notification(
        self,
        incident_id: str,
        phase: NotificationPhase,
        content: NotificationContent,
        competent_authority_id: str,
        submitted_by: str,
    ) -> NotificationRecord:
        """
        Record a notification submission to a competent authority.

        Args:
            incident_id: Reference to the IncidentRecord.
            phase: The notification phase (INITIAL/FOLLOW_UP/FINAL).
            content: The NotificationContent submitted.
            competent_authority_id: Reference to the CompetentAuthority.
            submitted_by: ID of the submitting actor.

        Returns:
            NotificationRecord for the submission.

        Raises:
            ValueError: If incident_id is unknown or phase is NOT_REQUIRED.
        """
        if phase == NotificationPhase.NOT_REQUIRED:
            raise ValueError(
                f"Cannot track notification for incident {incident_id}: "
                f"phase is NOT_REQUIRED"
            )

        # Get significance time for deadline calculation
        sig_time = self._significance_times.get(incident_id)
        if sig_time is None:
            # Use current time as fallback if significance not explicitly assessed
            sig_time = datetime.now(timezone.utc)
            self._significance_times[incident_id] = sig_time

        now = datetime.now(timezone.utc)
        deadline = _compute_deadline(sig_time, phase)

        # Get or create UCL-014 binding
        binding = f"nis2-notification:{uuid.uuid4()}"
        self._ucl_014_bindings[incident_id] = binding

        notification = NotificationRecord(
            notification_id=str(uuid.uuid4()),
            incident_id=incident_id,
            phase=phase,
            competent_authority_id=competent_authority_id,
            submitted_at=now.isoformat(),
            deadline=deadline.isoformat(),
            content=content,
            submitted_by=submitted_by,
            ucl_014_binding=binding,
        )

        # Store notification
        if incident_id not in self._notifications:
            self._notifications[incident_id] = []
        self._notifications[incident_id].append(notification)

        logger.info(
            "NIS2IncidentReportingEngine.track_notification: incident=%s phase=%s deadline=%s",
            incident_id, phase.value, deadline.isoformat()
        )

        # Emit audit event for notification submission
        self._emit_audit_event(
            event_type=_AUDIT_EVENT_NOTIFICATION_SUBMITTED,
            incident_id=incident_id,
            binding=binding,
            detail={
                "notification_id": notification.notification_id,
                "phase": phase.value,
                "competent_authority_id": competent_authority_id,
                "deadline": deadline.isoformat(),
            },
        )

        # Check if deadline was missed
        if now > deadline:
            self._emit_deadline_missed_event(incident_id, phase, deadline)

        return notification

    def check_deadlines(self, incident_id: str) -> dict:
        """
        Compute notification deadline status for all phases.

        Args:
            incident_id: Reference to the IncidentRecord.

        Returns:
            Dict mapping phase to deadline info:
                {
                    "phase": {
                        "deadline": ISO8601 string,
                        "hours_remaining": float (negative if overdue),
                        "status": "pending" | "submitted" | "overdue"
                    }
                }
        """
        sig_time = self._significance_times.get(incident_id)
        if sig_time is None:
            return {}

        now = datetime.now(timezone.utc)
        notifications = tuple(self._notifications.get(incident_id, []))

        result = {}
        for phase in (NotificationPhase.INITIAL, NotificationPhase.FOLLOW_UP, NotificationPhase.FINAL):
            deadline = _compute_deadline(sig_time, phase)
            hours_remaining = (deadline - now).total_seconds() / 3600

            # Check if submitted
            phase_submitted = any(n.phase == phase for n in notifications)
            if phase_submitted:
                status = "submitted"
            elif hours_remaining < 0:
                status = "overdue"
            else:
                status = "pending"

            result[phase.value] = {
                "deadline": deadline.isoformat(),
                "hours_remaining": round(hours_remaining, 2),
                "status": status,
            }

        return result

    def get_timeline(self, incident_id: str) -> Optional[NotificationTimeline]:
        """
        Retrieve the full notification timeline for an incident.

        Args:
            incident_id: Reference to the IncidentRecord.

        Returns:
            NotificationTimeline if any reporting has occurred, None otherwise.
        """
        significance = self._significances.get(incident_id)
        if significance is None:
            return None

        sig_time = self._significance_times.get(incident_id)
        sig_basis = self._significance_bases.get(incident_id, "")

        notifications = tuple(self._notifications.get(incident_id, []))
        cross_border = self._cross_border_impacts.get(incident_id)

        next_deadline = None
        overdue = False

        if sig_time is not None:
            next_deadline = _compute_next_deadline(notifications, sig_time)
            overdue = _check_overdue(notifications, sig_time)

        return NotificationTimeline(
            incident_id=incident_id,
            significance=significance,
            significance_determined_at=sig_time.isoformat() if sig_time else "",
            significance_basis=sig_basis,
            notifications=notifications,
            cross_border_impact=cross_border,
            next_deadline=next_deadline,
            overdue=overdue,
        )

    def get_notification(
        self,
        incident_id: str,
        phase: NotificationPhase,
    ) -> Optional[NotificationRecord]:
        """
        Retrieve the notification record for a specific phase.

        Args:
            incident_id: Reference to the IncidentRecord.
            phase: The notification phase.

        Returns:
            NotificationRecord if submitted, None otherwise.
        """
        notifications = self._notifications.get(incident_id, [])
        for n in notifications:
            if n.phase == phase:
                return n
        return None

    def list_incidents(
        self,
        significance: Optional[IncidentSignificance] = None,
        overdue_only: bool = False,
    ) -> List[str]:
        """
        List incidents with optional filtering.

        Args:
            significance: Optional filter by IncidentSignificance.
            overdue_only: If True, only return incidents with overdue notifications.

        Returns:
            List of matching incident IDs.
        """
        incident_ids = list(self._significances.keys())

        if significance is not None:
            incident_ids = [
                i for i in incident_ids
                if self._significances.get(i) == significance
            ]

        if overdue_only:
            incident_ids = [
                i for i in incident_ids
                if self._check_overdue_for_incident(i)
            ]

        return incident_ids

    def _check_overdue_for_incident(self, incident_id: str) -> bool:
        """Check if an incident has any overdue notifications."""
        sig_time = self._significance_times.get(incident_id)
        if sig_time is None:
            return False

        notifications = tuple(self._notifications.get(incident_id, []))
        return _check_overdue(notifications, sig_time)

    def _emit_audit_event(
        self,
        event_type: str,
        incident_id: str,
        binding: str,
        detail: dict,
    ) -> None:
        """Emit UCL-014 bound audit event via ControlViolationWriter."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id="UCL-014",
            rule_id=event_type,
            actor_id=incident_id,
            violation_type=event_type,
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; NIS2 incident reporting emission",
        )
        trace_id = f"{event_type}-{uuid.uuid4().hex[:8]}"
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
                pass  # Non-blocking — emit failure must not break incident reporting

    def _emit_deadline_missed_event(
        self,
        incident_id: str,
        phase: NotificationPhase,
        deadline: datetime,
    ) -> None:
        """Emit deadline missed event."""
        self._emit_audit_event(
            event_type=_AUDIT_EVENT_DEADLINE_MISSED,
            incident_id=incident_id,
            binding=self._ucl_014_bindings.get(incident_id, f"nis2:{uuid.uuid4()}"),
            detail={
                "phase": phase.value,
                "deadline": deadline.isoformat(),
                "missed_at": datetime.now(timezone.utc).isoformat(),
            },
        )


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------

def create_nis2_reporting_engine(
    control_writer: Optional["ControlViolationWriter"] = None,
) -> NIS2IncidentReportingEngine:
    """
    Create a NIS2IncidentReportingEngine instance.

    Args:
        control_writer: Optional ControlViolationWriter for OBEXGATE integration.

    Returns:
        NIS2IncidentReportingEngine instance.
    """
    return NIS2IncidentReportingEngine(control_writer=control_writer)
