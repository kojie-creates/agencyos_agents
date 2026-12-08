"""
Governance Rule Approval Workflow — WQ-287.

Service layer above the rule engine lifecycle primitives. Coordinates
DRAFT → APPROVED → ACTIVE state transitions with role-gated actor authority.

Architecture constraints (from WQ-287 architect packet):
- Does NOT modify lifecycle.py or version_store.py engine primitives.
- Does NOT couple approval state to evaluation state.
- Does NOT read AppState or mutable runtime structures; all actor identity is
  passed explicitly per authority_legitimacy_contract.md Section 1.3.
- Does NOT resolve roles from context/agents/ at runtime.
- Role-gating is enforced declaratively against a caller-supplied allow-list.
- All dataclasses are frozen and JSON-serializable.

References:
- runtime/rule_engine/lifecycle.py   — RuleLifecycleState, validate_transition
- runtime/rule_engine/version_store.py — RuleVersionEntry, RuleVersionStore
- context/governance/authority_legitimacy_contract.md — actor identity pattern
- context/governance/causal_trace_schema.md — gate_evaluation input_state shape
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Optional

from .lifecycle import RuleLifecycleState
from .version_store import RuleVersionEntry, RuleVersionStore


# ---------------------------------------------------------------------------
# Timestamp helper
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Actor authority context
# Follows the frozen-dataclass, pre-adjudicated-authority pattern from
# runtime/governance/override_request.py (ApproverAuthorityContext), but
# scoped to rule governance transitions — not override/workflow state.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RuleApproverContext:
    """
    Pre-adjudicated authority context for a rule lifecycle transition actor.

    Must be constructed and validated by the caller before being passed to
    ApprovalWorkflow. The workflow does not resolve identity from session
    state or environment.

    Fields:
        actor_id         — Unique identifier of the acting principal.
        authority_basis  — One of: granted, delegated, inherited.
        context_scope    — Role or domain within which authority is valid.
                           Checked against ApprovalWorkflow allowed-role sets.
        revocation_status — active | revoked | pending_revocation.
                            Any non-"active" status blocks the transition.
    """
    actor_id: str
    authority_basis: str
    context_scope: str
    revocation_status: str  # "active" | "revoked" | "pending_revocation"


# ---------------------------------------------------------------------------
# ApprovalRequest
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ApprovalRequest:
    """
    A request to transition a rule version through its lifecycle.

    Fields:
        rule_id              — Target rule identifier (e.g. "GOV-R001").
        version              — Semver string of the target version (e.g. "1.0.0").
        from_state           — Current lifecycle state of the rule version.
        to_state             — Requested target lifecycle state.
        requesting_actor_id  — Actor initiating the request. Becomes RuleVersionEntry.author.
        requested_at         — ISO 8601 timestamp of the request.
        reason               — Human-readable justification.
    """
    rule_id: str
    version: str
    from_state: str
    to_state: str
    requesting_actor_id: str
    requested_at: str
    reason: str


# ---------------------------------------------------------------------------
# ApprovalRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ApprovalRecord:
    """
    Immutable record of an approval decision for a rule lifecycle transition.

    The approval_id is the authoritative_artifact reference for
    governance_decision events covering rule-transition decisions
    (per governance_decision_binding_contract.md).

    Fields:
        approval_id         — UUID-based unique identifier (e.g. "apr_<hex>").
        rule_id             — Target rule identifier.
        version             — Semver string of the target version.
        from_state          — Lifecycle state before the decision.
        to_state            — Lifecycle state after the decision (if approved/activated).
        requesting_actor_id — Actor who submitted the original request.
        approving_actor_id  — Actor who made the approval decision (from RuleApproverContext).
        requested_at        — ISO 8601 timestamp of the original request.
        decided_at          — ISO 8601 timestamp when the decision was made.
        decision            — One of: "approved", "activated", "rejected".
        reason              — Human-readable justification carried from the request.
    """
    approval_id: str
    rule_id: str
    version: str
    from_state: str
    to_state: str
    requesting_actor_id: str
    approving_actor_id: str
    requested_at: str
    decided_at: str
    decision: Literal["approved", "activated", "rejected"]
    reason: str

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return {
            "approval_id": self.approval_id,
            "rule_id": self.rule_id,
            "version": self.version,
            "from_state": self.from_state,
            "to_state": self.to_state,
            "requesting_actor_id": self.requesting_actor_id,
            "approving_actor_id": self.approving_actor_id,
            "requested_at": self.requested_at,
            "decided_at": self.decided_at,
            "decision": self.decision,
            "reason": self.reason,
        }


# ---------------------------------------------------------------------------
# Trace linkage helper
# ---------------------------------------------------------------------------

def build_rule_gate_input_state(
    gate_name: str,
    bind_point: str,
    turn_number: int,
    rule_id: str,
    store: RuleVersionStore,
) -> dict:
    """
    Build the input_state dict for a gate_evaluation trace event where the
    gate is rule-based.

    Adds rule_version_ref (WQ-287) to the standard gate_evaluation input_state
    fields (gate_name, bind_point, turn_number). The rule_version_ref is
    populated from the current ACTIVE version entry in the RuleVersionStore.

    If no ACTIVE version is found for rule_id, rule_version_ref is omitted.

    Per causal_trace_schema.md Section 1.2, gate_evaluation.input_state
    carries gate_name, bind_point, and turn_number as baseline fields.
    rule_version_ref is a WQ-287-authorized additive field scoped to
    rule-based gate evaluations only.

    Args:
        gate_name:    Name of the governance gate being evaluated.
        bind_point:   Bind point in the workflow where the gate applies.
        turn_number:  Current turn number from the causal trace context.
        rule_id:      Rule identifier used in the evaluation.
        store:        RuleVersionStore to look up the current active version.

    Returns:
        dict suitable for use as input_state in a gate_evaluation TraceEvent.
    """
    input_state: dict = {
        "gate_name": gate_name,
        "bind_point": bind_point,
        "turn_number": turn_number,
    }
    current = store.get_current_version(rule_id)
    if current is not None:
        input_state["rule_version_ref"] = {
            "rule_id": current.rule_id,
            "version": current.version,
            "lifecycle_state": current.lifecycle_state.value,
        }
    return input_state


# ---------------------------------------------------------------------------
# ApprovalWorkflow
# ---------------------------------------------------------------------------

class ApprovalWorkflow:
    """
    Role-gated coordinator for rule version lifecycle transitions.

    Orchestrates DRAFT → APPROVED → ACTIVE transitions by:
      1. Validating that the actor's authority context is active (not revoked).
      2. Validating that the actor's context_scope is in the allowed role set
         for the requested transition type.
      3. Calling validate_transition() (via the version store) to confirm the
         structural transition is legal.
      4. Writing a new RuleVersionEntry to the store with updated lifecycle
         state, approver, and decided_at fields.
      5. Returning an ApprovalRecord for audit chain binding.

    Role-gating is entirely declarative: the allowed role sets are supplied by
    the caller at construction time. This module does not resolve roles from
    context/agents/ or any runtime configuration source.

    Approval state is entirely separate from evaluation state. An ACTIVE rule
    is evaluated by the rule engine directly from the version store — the
    approval workflow only determines which version reaches ACTIVE.

    Constructor args:
        store:                  RuleVersionStore instance.
        allowed_approver_roles: Roles permitted to approve DRAFT → APPROVED.
        allowed_activator_roles: Roles permitted to activate APPROVED → ACTIVE.
    """

    def __init__(
        self,
        store: RuleVersionStore,
        allowed_approver_roles: set[str],
        allowed_activator_roles: set[str],
    ) -> None:
        self._store = store
        self._allowed_approver_roles = set(allowed_approver_roles)
        self._allowed_activator_roles = set(allowed_activator_roles)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def submit_draft(
        self,
        rule_id: str,
        version: str,
        author_id: Optional[str] = None,
    ) -> RuleVersionEntry:
        """
        Create a DRAFT entry for the given rule_id / version.

        This is the entry point into the approval workflow. No actor authority
        check is required for draft submission — any caller may submit a draft.
        The version store validates that the structural transition is legal (i.e.
        no prior entry for this (rule_id, version) exists, or the prior state
        allows DRAFT as the start state if this is a new version line).

        Args:
            rule_id:   Rule identifier.
            version:   Semver version string.
            author_id: Optional actor_id of the submitting author.

        Returns:
            The RuleVersionEntry that was written.
        """
        entry = RuleVersionEntry(
            rule_id=rule_id,
            version=version,
            lifecycle_state=RuleLifecycleState.DRAFT,
            timestamp=_now_iso(),
            author=author_id,
        )
        self._store.add_entry(entry)
        return entry

    def approve(
        self,
        request: ApprovalRequest,
        approver_context: RuleApproverContext,
    ) -> ApprovalRecord:
        """
        Approve a DRAFT rule version, transitioning it to APPROVED.

        Validates:
          - approver_context.revocation_status == "active"
          - approver_context.context_scope in allowed_approver_roles
          - Structural transition DRAFT → APPROVED is legal (via store)

        Writes a new RuleVersionEntry with:
          - lifecycle_state = APPROVED
          - approver = approver_context.actor_id
          - decided_at = now

        Args:
            request:          ApprovalRequest describing the transition.
            approver_context: Pre-adjudicated authority context of the approver.

        Returns:
            ApprovalRecord with decision="approved".

        Raises:
            PermissionError: If revocation_status is not "active" or the
                             actor's context_scope is not in allowed_approver_roles.
        """
        self._validate_authority(approver_context, self._allowed_approver_roles, "approve")
        decided_at = _now_iso()
        entry = RuleVersionEntry(
            rule_id=request.rule_id,
            version=request.version,
            lifecycle_state=RuleLifecycleState.APPROVED,
            timestamp=decided_at,
            author=request.requesting_actor_id,
            approver=approver_context.actor_id,
            decided_at=decided_at,
        )
        self._store.add_entry(entry)
        return ApprovalRecord(
            approval_id=f"apr_{uuid.uuid4().hex[:16]}",
            rule_id=request.rule_id,
            version=request.version,
            from_state=request.from_state,
            to_state=RuleLifecycleState.APPROVED.value,
            requesting_actor_id=request.requesting_actor_id,
            approving_actor_id=approver_context.actor_id,
            requested_at=request.requested_at,
            decided_at=decided_at,
            decision="approved",
            reason=request.reason,
        )

    def activate(
        self,
        request: ApprovalRequest,
        activator_context: RuleApproverContext,
    ) -> ApprovalRecord:
        """
        Activate an APPROVED rule version, transitioning it to ACTIVE.

        Validates:
          - activator_context.revocation_status == "active"
          - activator_context.context_scope in allowed_activator_roles
          - Structural transition APPROVED → ACTIVE is legal (via store)

        Writes a new RuleVersionEntry with:
          - lifecycle_state = ACTIVE
          - approver = activator_context.actor_id
          - decided_at = now

        Args:
            request:           ApprovalRequest describing the transition.
            activator_context: Pre-adjudicated authority context of the activator.

        Returns:
            ApprovalRecord with decision="activated".

        Raises:
            PermissionError: If revocation_status is not "active" or the
                             actor's context_scope is not in allowed_activator_roles.
        """
        self._validate_authority(activator_context, self._allowed_activator_roles, "activate")
        decided_at = _now_iso()
        entry = RuleVersionEntry(
            rule_id=request.rule_id,
            version=request.version,
            lifecycle_state=RuleLifecycleState.ACTIVE,
            timestamp=decided_at,
            author=request.requesting_actor_id,
            approver=activator_context.actor_id,
            decided_at=decided_at,
        )
        self._store.add_entry(entry)
        return ApprovalRecord(
            approval_id=f"apr_{uuid.uuid4().hex[:16]}",
            rule_id=request.rule_id,
            version=request.version,
            from_state=request.from_state,
            to_state=RuleLifecycleState.ACTIVE.value,
            requesting_actor_id=request.requesting_actor_id,
            approving_actor_id=activator_context.actor_id,
            requested_at=request.requested_at,
            decided_at=decided_at,
            decision="activated",
            reason=request.reason,
        )

    def reject(
        self,
        request: ApprovalRequest,
        rejector_context: RuleApproverContext,
    ) -> ApprovalRecord:
        """
        Reject a rule version transition. Does not advance the lifecycle state.

        Only requires that the rejector's authority is active — no role constraint
        is enforced for rejection (either approver or activator roles may reject).

        Does NOT write a new RuleVersionEntry — the rule version remains in its
        current state. The rejection is recorded in the returned ApprovalRecord only.

        Args:
            request:          ApprovalRequest describing the requested transition.
            rejector_context: Pre-adjudicated authority context of the rejector.

        Returns:
            ApprovalRecord with decision="rejected".

        Raises:
            PermissionError: If revocation_status is not "active".
        """
        # Rejection requires active authority but accepts either role set.
        combined_roles = self._allowed_approver_roles | self._allowed_activator_roles
        self._validate_authority(rejector_context, combined_roles, "reject")
        decided_at = _now_iso()
        return ApprovalRecord(
            approval_id=f"apr_{uuid.uuid4().hex[:16]}",
            rule_id=request.rule_id,
            version=request.version,
            from_state=request.from_state,
            to_state=request.from_state,  # state unchanged on rejection
            requesting_actor_id=request.requesting_actor_id,
            approving_actor_id=rejector_context.actor_id,
            requested_at=request.requested_at,
            decided_at=decided_at,
            decision="rejected",
            reason=request.reason,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_authority(
        ctx: RuleApproverContext,
        allowed_roles: set[str],
        action: str,
    ) -> None:
        """
        Enforce authority constraints for a transition action.

        Raises PermissionError if:
          - ctx.revocation_status != "active"
          - ctx.context_scope not in allowed_roles
        """
        if ctx.revocation_status != "active":
            raise PermissionError(
                f"Actor '{ctx.actor_id}' authority is not active "
                f"(revocation_status='{ctx.revocation_status}'). "
                f"Cannot perform '{action}'."
            )
        if ctx.context_scope not in allowed_roles:
            raise PermissionError(
                f"Actor '{ctx.actor_id}' with role '{ctx.context_scope}' "
                f"is not authorised to perform '{action}'. "
                f"Allowed roles: {sorted(allowed_roles)}."
            )
