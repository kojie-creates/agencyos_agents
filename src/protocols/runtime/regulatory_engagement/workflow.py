"""
Regulatory Engagement Workflow Service — WQ-384.

Provides the EngagementWorkflowService which manages the lifecycle of
RegulatorEngagement records: advancing status, recording artifact links,
and capturing outcomes — all with full audit trail via EngagementStatusEvent.

Design constraints:
    - All records are immutable (frozen dataclasses); transitions produce new records.
    - Invalid status transitions raise ValueError.
    - No I/O in this module.
    - Workflow service does not own stores — they are injected.
"""

from __future__ import annotations

from typing import Optional

from .schema import (
    EngagementArtifactLink,
    EngagementStatus,
    EngagementStatusEvent,
    EngagementType,
    RegulatorEngagement,
    VALID_TRANSITIONS,
    new_id,
    now_iso,
)
from .store import (
    EngagementArtifactLinkStore,
    EngagementStatusEventStore,
    EngagementStore,
)


class EngagementWorkflowService:
    """
    Manages the lifecycle of RegulatorEngagement records.

    Responsibilities:
      - Create new engagements (inquiry, audit_challenge, compliance_dispute, notice).
      - Advance engagement status through the state machine.
      - Link governance artifacts and decisions to engagements.
      - Record outcome summary on resolution.
      - Provide full status history for audit.

    Usage:
        service = EngagementWorkflowService(
            engagement_store=EngagementStore(),
            link_store=EngagementArtifactLinkStore(),
            event_store=EngagementStatusEventStore(),
        )

        eng = service.open_engagement(
            engagement_type=EngagementType.inquiry,
            regulator="EU-AI-OFFICE",
            subject="Clarification on Article 9 scope",
            description="Regulator requests clarification on our Article 9 implementation.",
            received_by="compliance-analyst",
        )

        service.advance_status(
            engagement_id=eng.engagement_id,
            to_status=EngagementStatus.in_progress,
            actor="compliance-analyst",
            reason="Assigned to legal team.",
        )

        service.link_artifact(
            engagement_id=eng.engagement_id,
            artifact_id="EVIDENCE-001",
            artifact_type="evidence",
            description="Supporting evidence for Article 9 compliance.",
            linked_by="compliance-analyst",
        )

        service.resolve_engagement(
            engagement_id=eng.engagement_id,
            actor="compliance-lead",
            outcome_summary="Regulator accepted our Article 9 interpretation.",
        )
    """

    def __init__(
        self,
        engagement_store: EngagementStore,
        link_store: EngagementArtifactLinkStore,
        event_store: EngagementStatusEventStore,
    ) -> None:
        self._engagements = engagement_store
        self._links = link_store
        self._events = event_store

    # ------------------------------------------------------------------ #
    # Engagement creation
    # ------------------------------------------------------------------ #

    def open_engagement(
        self,
        engagement_type: EngagementType,
        regulator: str,
        subject: str,
        description: str,
        received_by: str,
        received_at: Optional[str] = None,
        reference_number: Optional[str] = None,
        due_at: Optional[str] = None,
        assigned_to: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> RegulatorEngagement:
        """
        Create a new RegulatorEngagement in status OPEN and append to store.

        Args:
            engagement_type : EngagementType — category of engagement.
            regulator       : Name/ID of the regulatory body.
            subject         : Short subject line.
            description     : Full description of the engagement.
            received_by     : actor_id who received/logged this engagement.
            received_at     : Optional ISO8601 received timestamp; defaults to now.
            reference_number: Optional regulator-assigned reference.
            due_at          : Optional ISO8601 response deadline.
            assigned_to     : Optional actor_id for ownership.
            notes           : Optional free-text notes.

        Returns:
            The newly created RegulatorEngagement record.
        """
        ts = now_iso()
        engagement = RegulatorEngagement(
            engagement_id=new_id(),
            engagement_type=engagement_type,
            status=EngagementStatus.open,
            regulator=regulator,
            subject=subject,
            description=description,
            received_by=received_by,
            received_at=received_at or ts,
            logged_at=ts,
            reference_number=reference_number,
            due_at=due_at,
            assigned_to=assigned_to,
            notes=notes,
        )
        self._engagements.add(engagement)
        return engagement

    # ------------------------------------------------------------------ #
    # Status transitions
    # ------------------------------------------------------------------ #

    def advance_status(
        self,
        engagement_id: str,
        to_status: EngagementStatus,
        actor: str,
        reason: Optional[str] = None,
        outcome_summary: Optional[str] = None,
        resolved_by: Optional[str] = None,
        resolved_at: Optional[str] = None,
    ) -> RegulatorEngagement:
        """
        Advance a RegulatorEngagement to a new status.

        Validates the transition against VALID_TRANSITIONS. Produces a new
        immutable record and appends it to the store. Also records a
        EngagementStatusEvent for full audit trail.

        Args:
            engagement_id   : ID of the engagement to advance.
            to_status       : Target EngagementStatus.
            actor           : actor_id initiating the transition.
            reason          : Optional human-authored reason.
            outcome_summary : Optional outcome summary (required for resolved).
            resolved_by     : Optional actor_id who resolved (for resolved status).
            resolved_at     : Optional ISO8601 resolved timestamp.

        Returns:
            The new RegulatorEngagement record with updated status.

        Raises:
            KeyError   : if engagement_id is not found.
            ValueError : if the transition is not valid.
            ValueError : if resolving without outcome_summary.
        """
        existing = self._engagements.get(engagement_id)
        if existing is None:
            raise KeyError(f"Engagement not found: {engagement_id}")

        allowed = VALID_TRANSITIONS.get(existing.status, [])
        if to_status not in allowed:
            raise ValueError(
                f"Invalid transition {existing.status.value!r} -> {to_status.value!r}. "
                f"Allowed: {[s.value for s in allowed]}"
            )

        if to_status == EngagementStatus.resolved and not outcome_summary:
            raise ValueError(
                "outcome_summary is required when resolving an engagement."
            )

        ts = now_iso()
        new_engagement = RegulatorEngagement(
            engagement_id=existing.engagement_id,
            engagement_type=existing.engagement_type,
            status=to_status,
            regulator=existing.regulator,
            subject=existing.subject,
            description=existing.description,
            received_by=existing.received_by,
            received_at=existing.received_at,
            logged_at=existing.logged_at,
            reference_number=existing.reference_number,
            due_at=existing.due_at,
            assigned_to=existing.assigned_to,
            outcome_summary=outcome_summary or existing.outcome_summary,
            resolved_by=resolved_by or (actor if to_status == EngagementStatus.resolved else existing.resolved_by),
            resolved_at=resolved_at or (ts if to_status == EngagementStatus.resolved else existing.resolved_at),
            notes=existing.notes,
        )
        self._engagements.add(new_engagement)

        event = EngagementStatusEvent(
            event_id=new_id(),
            engagement_id=engagement_id,
            from_status=existing.status,
            to_status=to_status,
            actor=actor,
            occurred_at=ts,
            reason=reason,
        )
        self._events.add(event)

        return new_engagement

    def resolve_engagement(
        self,
        engagement_id: str,
        actor: str,
        outcome_summary: str,
        reason: Optional[str] = None,
        resolved_at: Optional[str] = None,
    ) -> RegulatorEngagement:
        """
        Convenience wrapper to resolve an engagement from any valid source state.

        The engagement must be in a state that allows transition to resolved
        (in_progress, pending_response, or escalated). If the engagement is
        currently open, it is first transitioned to in_progress.

        Args:
            engagement_id   : ID of the engagement to resolve.
            actor           : actor_id who is resolving.
            outcome_summary : Required outcome summary.
            reason          : Optional reason for resolution.
            resolved_at     : Optional ISO8601 resolved timestamp.

        Returns:
            The resolved RegulatorEngagement record.
        """
        existing = self._engagements.get(engagement_id)
        if existing is None:
            raise KeyError(f"Engagement not found: {engagement_id}")

        # If open, advance to in_progress first so resolution is reachable
        if existing.status == EngagementStatus.open:
            self.advance_status(
                engagement_id=engagement_id,
                to_status=EngagementStatus.in_progress,
                actor=actor,
                reason="Auto-advanced to in_progress before resolution.",
            )

        return self.advance_status(
            engagement_id=engagement_id,
            to_status=EngagementStatus.resolved,
            actor=actor,
            reason=reason,
            outcome_summary=outcome_summary,
            resolved_by=actor,
            resolved_at=resolved_at,
        )

    # ------------------------------------------------------------------ #
    # Artifact linkage
    # ------------------------------------------------------------------ #

    def link_artifact(
        self,
        engagement_id: str,
        artifact_id: str,
        artifact_type: str,
        description: str,
        linked_by: str,
        decision_id: Optional[str] = None,
        linked_at: Optional[str] = None,
    ) -> EngagementArtifactLink:
        """
        Link a governance artifact or decision to an engagement.

        Args:
            engagement_id   : ID of the engagement.
            artifact_id     : ID of the artifact being linked.
            artifact_type   : String tag for artifact type (e.g. "evidence", "decision",
                              "rule", "interpretation", "override", "snapshot").
            description     : Human-authored description of the link.
            linked_by       : actor_id creating the link.
            decision_id     : Optional governance decision ID.
            linked_at       : Optional ISO8601 timestamp; defaults to now.

        Returns:
            The newly created EngagementArtifactLink.

        Raises:
            KeyError : if engagement_id is not found.
        """
        if self._engagements.get(engagement_id) is None:
            raise KeyError(f"Engagement not found: {engagement_id}")

        link = EngagementArtifactLink(
            link_id=new_id(),
            engagement_id=engagement_id,
            artifact_id=artifact_id,
            artifact_type=artifact_type,
            decision_id=decision_id,
            description=description,
            linked_by=linked_by,
            linked_at=linked_at or now_iso(),
        )
        self._links.add(link)
        return link

    # ------------------------------------------------------------------ #
    # Query helpers
    # ------------------------------------------------------------------ #

    def get_engagement(self, engagement_id: str) -> Optional[RegulatorEngagement]:
        """Return the latest record for an engagement_id, or None."""
        # Store is append-only; latest record for a given id is the last appended.
        all_for_id = [
            r for r in self._engagements.list_all()
            if r.engagement_id == engagement_id
        ]
        return all_for_id[-1] if all_for_id else None

    def get_status_history(self, engagement_id: str) -> list:
        """Return all EngagementStatusEvent records for an engagement."""
        return self._events.list_by_engagement(engagement_id)

    def get_artifact_links(self, engagement_id: str) -> list:
        """Return all EngagementArtifactLink records for an engagement."""
        return self._links.list_by_engagement(engagement_id)
