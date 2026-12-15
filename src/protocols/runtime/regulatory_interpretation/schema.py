"""
Regulatory Interpretation Schema — WQ-309.

Defines schema types for regulatory interpretations, regulator interactions,
disputes, and artifact references.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - All types have to_dict() returning a plain dict safe for JSON serialisation.
    - No I/O in this module.
    - No auto-interpretation — every record is human-submitted.
    - Versioning via previous_interpretation_id chain.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class InterpretationStatus(str, Enum):
    """
    Lifecycle states for a regulatory interpretation.

    draft       — Initial entry; not yet reviewed.
    under_review — Under review by the compliance team.
    approved    — Approved as the authoritative interpretation.
    superseded  — Replaced by a newer interpretation in the version chain.
    disputed    — An active dispute has been raised against this interpretation.
    """

    draft = "draft"
    under_review = "under_review"
    approved = "approved"
    superseded = "superseded"
    disputed = "disputed"


class DisputeStatus(str, Enum):
    """
    Lifecycle states for an interpretation dispute.

    open        — Dispute has been raised and is unresolved.
    under_review — Dispute is being assessed.
    resolved    — Dispute has been resolved; resolution_note populated.
    withdrawn   — Dispute was withdrawn by the disputing party.
    """

    open = "open"
    under_review = "under_review"
    resolved = "resolved"
    withdrawn = "withdrawn"


@dataclass(frozen=True)
class RegulatoryInterpretation:
    """
    Immutable versioned record of a regulatory interpretation.

    Fields
    ------
    interpretation_id         : Unique identifier string (UUID4).
    framework                 : Framework identifier (e.g. "EU-AI-ACT").
    policy_id                 : Policy identifier (e.g. "POL-001").
    rule_id                   : Governance rule identifier (e.g. "GOV-R001").
    control_id                : Framework-specific control identifier.
    status                    : InterpretationStatus.
    version                   : Semver string for this interpretation version.
    previous_interpretation_id: UUID4 of prior interpretation in the version chain (or None).
    interpretation_text       : Human-authored interpretation text (not auto-generated).
    interpreted_by            : actor_id of the human who authored this interpretation.
    interpreted_at            : ISO8601 UTC timestamp.
    reviewed_by               : Optional actor_id who reviewed this interpretation.
    reviewed_at               : Optional ISO8601 UTC timestamp of review.
    notes                     : Optional free-text notes.
    """

    interpretation_id: str
    framework: str
    policy_id: str
    rule_id: str
    control_id: str
    status: InterpretationStatus
    version: str
    previous_interpretation_id: Optional[str]
    interpretation_text: str
    interpreted_by: str
    interpreted_at: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "interpretation_id": self.interpretation_id,
            "framework": self.framework,
            "policy_id": self.policy_id,
            "rule_id": self.rule_id,
            "control_id": self.control_id,
            "status": self.status.value,
            "version": self.version,
            "previous_interpretation_id": self.previous_interpretation_id,
            "interpretation_text": self.interpretation_text,
            "interpreted_by": self.interpreted_by,
            "interpreted_at": self.interpreted_at,
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.reviewed_at,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class RegulatorInteraction:
    """
    Immutable log entry for a regulator interaction.

    Fields
    ------
    interaction_id      : Unique identifier string (UUID4).
    interpretation_id   : The interpretation this interaction relates to.
    regulator           : Name or identifier of the regulatory body.
    interaction_type    : Type of interaction (e.g. "inquiry", "clarification", "notice").
    description         : Human-authored description of the interaction.
    actor               : actor_id of the person who logged this interaction.
    occurred_at         : ISO8601 UTC timestamp of when the interaction occurred.
    logged_at           : ISO8601 UTC timestamp of when this record was created.
    outcome             : Optional description of the outcome.
    """

    interaction_id: str
    interpretation_id: str
    regulator: str
    interaction_type: str
    description: str
    actor: str
    occurred_at: str
    logged_at: str
    outcome: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "interaction_id": self.interaction_id,
            "interpretation_id": self.interpretation_id,
            "regulator": self.regulator,
            "interaction_type": self.interaction_type,
            "description": self.description,
            "actor": self.actor,
            "occurred_at": self.occurred_at,
            "logged_at": self.logged_at,
            "outcome": self.outcome,
        }


@dataclass(frozen=True)
class InterpretationDispute:
    """
    Immutable record of a dispute raised against a regulatory interpretation.

    Fields
    ------
    dispute_id          : Unique identifier string (UUID4).
    interpretation_id   : The interpretation being disputed.
    status              : DisputeStatus.
    raised_by           : actor_id of the person who raised the dispute.
    raised_at           : ISO8601 UTC timestamp.
    dispute_reason      : Human-authored reason for the dispute.
    resolved_by         : Optional actor_id who resolved the dispute.
    resolved_at         : Optional ISO8601 UTC timestamp of resolution.
    resolution_note     : Optional free-text resolution note.
    """

    dispute_id: str
    interpretation_id: str
    status: DisputeStatus
    raised_by: str
    raised_at: str
    dispute_reason: str
    resolved_by: Optional[str] = None
    resolved_at: Optional[str] = None
    resolution_note: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dispute_id": self.dispute_id,
            "interpretation_id": self.interpretation_id,
            "status": self.status.value,
            "raised_by": self.raised_by,
            "raised_at": self.raised_at,
            "dispute_reason": self.dispute_reason,
            "resolved_by": self.resolved_by,
            "resolved_at": self.resolved_at,
            "resolution_note": self.resolution_note,
        }


@dataclass(frozen=True)
class InterpretationArtifactRef:
    """
    Reference to a regulatory interpretation included in a decision artifact.

    Fields
    ------
    decision_id         : Decision artifact identifier.
    interpretation_id   : Interpretation identifier.
    interpretation_version : Version of the interpretation at reference time.
    referenced_at       : ISO8601 UTC timestamp.
    actor               : Optional actor_id who made the decision.
    """

    decision_id: str
    interpretation_id: str
    interpretation_version: str
    referenced_at: str
    actor: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "interpretation_id": self.interpretation_id,
            "interpretation_version": self.interpretation_version,
            "referenced_at": self.referenced_at,
            "actor": self.actor,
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
