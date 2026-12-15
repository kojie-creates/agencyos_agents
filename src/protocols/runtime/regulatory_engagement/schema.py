"""
Regulatory Engagement & Challenge Workflow Schema — WQ-384.

Defines schema types for regulator engagement: inquiries, audit challenges,
and compliance disputes — with direct linkage to governance artifacts and decisions.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - All types have to_dict() returning a plain dict safe for JSON serialisation.
    - No I/O in this module.
    - No auto-classification — every record is human-submitted.
    - EngagementArtifactLink supports any artifact type by string tag.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class EngagementType(str, Enum):
    """
    The category of regulator engagement.

    inquiry          — Regulator has asked a question or requested information.
    audit_challenge  — Regulator is formally challenging a governance decision or process.
    compliance_dispute — Regulator disputes a compliance finding or interpretation.
    notice           — Formal regulatory notice (may or may not require response).
    """

    inquiry = "inquiry"
    audit_challenge = "audit_challenge"
    compliance_dispute = "compliance_dispute"
    notice = "notice"


class EngagementStatus(str, Enum):
    """
    Lifecycle states for a regulator engagement.

    open             — Engagement received; not yet actioned.
    in_progress      — Under active review or response preparation.
    pending_response — Response submitted; awaiting regulator reply.
    escalated        — Escalated to senior authority or legal counsel.
    resolved         — Engagement closed with documented outcome.
    withdrawn        — Withdrawn by the regulator or submitting party.
    """

    open = "open"
    in_progress = "in_progress"
    pending_response = "pending_response"
    escalated = "escalated"
    resolved = "resolved"
    withdrawn = "withdrawn"


# Valid forward transitions for engagement status machine.
VALID_TRANSITIONS: Dict[EngagementStatus, List[EngagementStatus]] = {
    EngagementStatus.open: [
        EngagementStatus.in_progress,
        EngagementStatus.withdrawn,
    ],
    EngagementStatus.in_progress: [
        EngagementStatus.pending_response,
        EngagementStatus.escalated,
        EngagementStatus.resolved,
        EngagementStatus.withdrawn,
    ],
    EngagementStatus.pending_response: [
        EngagementStatus.in_progress,
        EngagementStatus.resolved,
        EngagementStatus.escalated,
        EngagementStatus.withdrawn,
    ],
    EngagementStatus.escalated: [
        EngagementStatus.in_progress,
        EngagementStatus.resolved,
        EngagementStatus.withdrawn,
    ],
    EngagementStatus.resolved: [],
    EngagementStatus.withdrawn: [],
}


@dataclass(frozen=True)
class RegulatorEngagement:
    """
    Immutable record of a regulator engagement.

    Fields
    ------
    engagement_id       : Unique identifier string (UUID4).
    engagement_type     : EngagementType — inquiry, audit_challenge, compliance_dispute, notice.
    status              : EngagementStatus — lifecycle state.
    regulator           : Name or identifier of the regulatory body.
    reference_number    : Optional regulator-assigned reference number.
    subject             : Short human-authored subject line.
    description         : Full human-authored description of the engagement.
    received_by         : actor_id of the person who received / logged this engagement.
    received_at         : ISO8601 UTC timestamp of when engagement was received.
    logged_at           : ISO8601 UTC timestamp of when this record was created.
    due_at              : Optional ISO8601 UTC deadline for response.
    assigned_to         : Optional actor_id responsible for managing this engagement.
    outcome_summary     : Optional summary of the final outcome (set on resolution).
    resolved_by         : Optional actor_id who closed the engagement.
    resolved_at         : Optional ISO8601 UTC timestamp of resolution.
    notes               : Optional free-text notes.
    """

    engagement_id: str
    engagement_type: EngagementType
    status: EngagementStatus
    regulator: str
    subject: str
    description: str
    received_by: str
    received_at: str
    logged_at: str
    reference_number: Optional[str] = None
    due_at: Optional[str] = None
    assigned_to: Optional[str] = None
    outcome_summary: Optional[str] = None
    resolved_by: Optional[str] = None
    resolved_at: Optional[str] = None
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "engagement_id": self.engagement_id,
            "engagement_type": self.engagement_type.value,
            "status": self.status.value,
            "regulator": self.regulator,
            "reference_number": self.reference_number,
            "subject": self.subject,
            "description": self.description,
            "received_by": self.received_by,
            "received_at": self.received_at,
            "logged_at": self.logged_at,
            "due_at": self.due_at,
            "assigned_to": self.assigned_to,
            "outcome_summary": self.outcome_summary,
            "resolved_by": self.resolved_by,
            "resolved_at": self.resolved_at,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class EngagementArtifactLink:
    """
    Immutable link between a regulator engagement and a governance artifact or decision.

    Supports any artifact type via string tagging (artifact_type).

    Fields
    ------
    link_id             : Unique identifier string (UUID4).
    engagement_id       : The RegulatorEngagement this link belongs to.
    artifact_id         : Identifier of the linked artifact (e.g. evidence ID, rule ID).
    artifact_type       : String tag for artifact type (e.g. "evidence", "rule", "decision",
                          "interpretation", "override", "snapshot").
    decision_id         : Optional governance decision identifier directly linked.
    description         : Human-authored description of why this artifact is linked.
    linked_by           : actor_id of the person who created this link.
    linked_at           : ISO8601 UTC timestamp.
    """

    link_id: str
    engagement_id: str
    artifact_id: str
    artifact_type: str
    description: str
    linked_by: str
    linked_at: str
    decision_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "link_id": self.link_id,
            "engagement_id": self.engagement_id,
            "artifact_id": self.artifact_id,
            "artifact_type": self.artifact_type,
            "decision_id": self.decision_id,
            "description": self.description,
            "linked_by": self.linked_by,
            "linked_at": self.linked_at,
        }


@dataclass(frozen=True)
class EngagementStatusEvent:
    """
    Immutable record of a status transition on a RegulatorEngagement.

    Provides full audit trail of all workflow state changes.

    Fields
    ------
    event_id            : Unique identifier string (UUID4).
    engagement_id       : The engagement whose status changed.
    from_status         : Prior EngagementStatus value.
    to_status           : New EngagementStatus value.
    actor               : actor_id who triggered the transition.
    occurred_at         : ISO8601 UTC timestamp.
    reason              : Optional human-authored reason for transition.
    """

    event_id: str
    engagement_id: str
    from_status: EngagementStatus
    to_status: EngagementStatus
    actor: str
    occurred_at: str
    reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "engagement_id": self.engagement_id,
            "from_status": self.from_status.value,
            "to_status": self.to_status.value,
            "actor": self.actor,
            "occurred_at": self.occurred_at,
            "reason": self.reason,
        }


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------


def new_id() -> str:
    """Generate a new UUID4 string."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """Return current UTC timestamp in ISO8601 format."""
    return datetime.now(timezone.utc).isoformat()
