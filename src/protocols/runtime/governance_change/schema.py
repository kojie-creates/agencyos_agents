"""
Governance Change Approval & Version Control — Schema — WQ-270.

Frozen dataclasses representing the full lifecycle of a governance change:
proposal → approval decision → versioned application.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - proposal_id and change_id are UUID4 strings; generation is caller responsibility.
    - approved_by must be a non-empty string; anonymous approvals are invalid.
    - to_dict() on each type returns a plain dict safe for JSON serialisation.
    - No I/O in this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class ChangeKind(str, Enum):
    """Identifies which layer of governance is being changed."""

    rule_update = "rule_update"
    policy_update = "policy_update"
    mapping_update = "mapping_update"


class ApprovalStatus(str, Enum):
    """Lifecycle state of a change proposal's approval decision."""

    pending = "pending"
    approved = "approved"
    rejected = "rejected"


# ---------------------------------------------------------------------------
# Core dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChangeProposal:
    """
    A request to change a governance rule, policy, or framework mapping.

    Fields:
        proposal_id:       UUID4 string, unique per proposal. Caller-generated.
        kind:              ChangeKind — which governance layer is being changed.
        rule_id:           Governance rule identifier (e.g. "GOV-R004"), or None
                           when kind is policy_update with no rule association.
        policy_id:         Policy identifier, or None when kind is rule_update
                           with no explicit policy association.
        proposed_by:       Non-empty actor identity string of the submitter.
        proposed_at:       ISO 8601 UTC timestamp of submission.
        justification:     Human-readable rationale for the change. Must not be empty.
        proposed_content:  Dict representing the full content of the proposed change.
                           Structure is kind-specific; Engineering must document per kind.
    """

    proposal_id: str
    kind: ChangeKind
    rule_id: Optional[str]
    policy_id: Optional[str]
    proposed_by: str
    proposed_at: str
    justification: str
    proposed_content: dict
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain dict safe for JSON serialisation."""
        return {
            "proposal_id": self.proposal_id,
            "kind": self.kind.value,
            "rule_id": self.rule_id,
            "policy_id": self.policy_id,
            "proposed_by": self.proposed_by,
            "proposed_at": self.proposed_at,
            "justification": self.justification,
            "proposed_content": self.proposed_content,
            "schema_version": self.schema_version,
        }


@dataclass(frozen=True)
class ChangeApproval:
    """
    The approval decision record for a ChangeProposal.

    Fields:
        proposal_id:  UUID4 string referencing the ChangeProposal being decided.
        approved_by:  Non-empty actor identity string of the approver/rejector.
                      Anonymous approvals (empty string) are structurally invalid.
        approved_at:  ISO 8601 UTC timestamp of the decision.
        status:       ApprovalStatus — approved or rejected (never pending here).
        notes:        Optional free-text commentary from the approver.
    """

    proposal_id: str
    approved_by: str
    approved_at: str
    status: ApprovalStatus
    notes: Optional[str]
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain dict safe for JSON serialisation."""
        return {
            "proposal_id": self.proposal_id,
            "approved_by": self.approved_by,
            "approved_at": self.approved_at,
            "status": self.status.value,
            "notes": self.notes,
            "schema_version": self.schema_version,
        }


@dataclass(frozen=True)
class VersionedChange:
    """
    A fully resolved governance change: proposal + approval decision + version tag.

    Created only when a ChangeProposal reaches ApprovalStatus.approved.
    Applied changes are recorded by setting applied_at.

    Fields:
        change_id:    UUID4 string, unique per versioned change. Caller-generated.
        proposal:     The original ChangeProposal.
        approval:     The ChangeApproval record (status must be approved).
        applied_at:   ISO 8601 UTC timestamp of when the change was applied to the
                      rule store, or None if approved but not yet applied.
        version_tag:  Human-readable version tag for this change
                      (e.g. "1.1.0", "2026-04-12-GOV-R004-v2"). Format is
                      caller-defined; Engineering must document the scheme chosen.
    """

    change_id: str
    proposal: ChangeProposal
    approval: ChangeApproval
    applied_at: Optional[str]
    version_tag: str
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain dict safe for JSON serialisation."""
        return {
            "change_id": self.change_id,
            "proposal": self.proposal.to_dict(),
            "approval": self.approval.to_dict(),
            "applied_at": self.applied_at,
            "version_tag": self.version_tag,
            "schema_version": self.schema_version,
        }


@dataclass(frozen=True)
class ApprovalChainRecord:
    """
    A single step in the approval chain audit trail for a governance decision.

    Emitted to the ImmutableEventLog with event_type="governance_approval_chain_step"
    on every call to submit(), approve(), or reject() in ChangeApprovalWorkflow.

    Fields:
        decision_id:  UUID4 string matching the proposal_id of the ChangeProposal.
                      Used to query all chain steps for a given decision by filtering
                      on decision_id == proposal_id.
        step:         Lifecycle step label. One of "submit", "approve", "reject".
        actor_id:     Non-empty identity string of the actor performing this step.
        role:         The declared role of the actor at this step (e.g. "engineer",
                      "compliance_officer", "operator").
        timestamp:    ISO 8601 UTC timestamp generated at emission time. Not
                      caller-supplied.
        action:       Human-readable description of the action taken at this step
                      (e.g. "submitted", "approved", "rejected").
    """

    decision_id: str
    step: str
    actor_id: str
    role: str
    timestamp: str
    action: str
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict:
        """Return a plain dict safe for JSON serialisation."""
        return {
            "decision_id": self.decision_id,
            "step": self.step,
            "actor_id": self.actor_id,
            "role": self.role,
            "timestamp": self.timestamp,
            "action": self.action,
            "schema_version": self.schema_version,
        }
