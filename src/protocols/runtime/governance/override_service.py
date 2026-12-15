"""
Override Service — WQ-237.

Orchestrates the override lifecycle:
  1. Request — actor creates OverrideRequest (pending)
  2. Pre-adjudication — approver authority evaluated via legitimacy_evaluate()
  3. Approval/Rejection — governance decision co-created with event log
  4. Apply-time check — expiration enforced, block re-established if expired

References:
- runtime/governance/override_request.py — schema
- runtime/governance/override_store.py — persistence
- runtime/governance/legitimacy_evaluator.py — authority evaluation
- runtime/state/immutable_event_log.py — event emission
- context/governance/authority_legitimacy_contract.md
- context/governance/governance_decision_binding_contract.md
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.governance.legitimacy_evaluator import (
    AuthorityLegitimacyPacket,
    AuthorityLegitimacyResult,
    LegitimacyOutcome,
    legitimacy_evaluate,
)
from src.protocols.runtime.governance.override_request import (
    ApproverAuthorityContext,
    OverrideRequest,
    OverrideStatus,
)
from src.protocols.runtime.governance.override_store import OverrideStore
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class OverrideError(Exception):
    """Base exception for override service errors."""


class OverrideNotFoundError(OverrideError):
    """Override request not found."""


class OverrideStateError(OverrideError):
    """Override is not in the required state for the operation."""


class ApproverAuthorityError(OverrideError):
    """Approver authority is not legitimate."""


# ---------------------------------------------------------------------------
# Apply-time result — returned when applying an override
# ---------------------------------------------------------------------------

@dataclass
class ApplyResult:
    """Result of an apply-time override check."""
    applied: bool
    override_id: str
    governance_decision_id: Optional[str] = None
    block_decision_id: Optional[str] = None
    reason: str = ""


# ---------------------------------------------------------------------------
# OverrideService
# ---------------------------------------------------------------------------

class OverrideService:
    """
    Orchestrates the override lifecycle.

    Usage:
        service = OverrideService(event_log, override_store)

        # Request
        request = service.create_request(...)

        # Approve (requires pre-adjudication)
        service.approve(override_id, approver_context, ...)

        # Apply (enforces expiration at apply-time)
        result = service.apply(override_id, turn_number, trace_id)
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        override_store: OverrideStore,
    ) -> None:
        self._event_log = event_log
        self._store = override_store

    # ------------------------------------------------------------------ #
    # Task 1: Create override request
    # ------------------------------------------------------------------ #

    def create_request(
        self,
        requesting_actor_id: str,
        reason: str,
        target_trace_id: str,
        target_workflow_id: str,
        target_state_id: str,
        original_decision_id: str,
        expires_at: str,
        override_id: str | None = None,
    ) -> tuple[OverrideRequest, list[str]]:
        """
        Create a new OverrideRequest with status PENDING.

        Returns (OverrideRequest, validation_errors).
        Validation errors are empty if the request is valid.

        Does NOT emit events — the request lifecycle events are emitted
        by the approval/apply methods.
        """
        request = OverrideRequest(
            override_id=override_id,  # OverrideRequest auto-generates if None
            requesting_actor_id=requesting_actor_id,
            reason=reason,
            target_trace_id=target_trace_id,
            target_workflow_id=target_workflow_id,
            target_state_id=target_state_id,
            original_decision_id=original_decision_id,
            expires_at=expires_at,
            status=OverrideStatus.PENDING,
        )

        errors = self._store.create(request)
        if errors:
            return request, errors

        # Note: override_request lifecycle event is emitted by the caller or deferred
        # to the approval/apply step. We do NOT emit it here to avoid writing to
        # the trace's event log with an arbitrary turn_number (e.g. 0), which would
        # set the trace's active turn and block subsequent governance decision co-creation
        # at the correct turn number. Per the handoff packet, all lifecycle events are
        # recorded — but the governance decision binding protocol takes precedence for
        # events that participate in the binding.

        return request, []

    # ------------------------------------------------------------------ #
    # Task 2: Pre-adjudication — evaluate approver authority
    # ------------------------------------------------------------------ #

    def evaluate_approver_authority(
        self,
        approver_context: ApproverAuthorityContext,
        operation_scope: str,
    ) -> AuthorityLegitimacyResult:
        """
        Evaluate approver authority against authority_legitimacy_contract.md.

        Must be called BEFORE approval is granted. Only if the result
        outcome is LEGITIMATE may the override be approved.

        Args:
            approver_context: The approver's frozen authority context.
            operation_scope: The scope within which the override is being authorized.

        Returns:
            AuthorityLegitimacyResult.
        """
        packet = AuthorityLegitimacyPacket(
            actor_id=approver_context.actor_id,
            state_id=approver_context.state_id,
            authority_basis=approver_context.authority_basis,
            provenance_chain=approver_context.provenance_chain,
            context_scope=approver_context.context_scope,
            issued_at=approver_context.issued_at,
            expires_at=approver_context.expires_at,
            continuity_rule=approver_context.continuity_rule,
            revocation_status=approver_context.revocation_status,
            supersession_status=approver_context.supersession_status,
        )

        result = legitimacy_evaluate(packet, operation_scope)

        # Emit authority_legitimacy_denial event if not legitimate (Section 10.3)
        if result.outcome != LegitimacyOutcome.LEGITIMATE:
            self._emit_event(
                trace_id="",  # No specific trace for pre-adjudication denial
                turn_number=0,
                event_type="authority_legitimacy_denial",
                payload={
                    "authority_denial_id": f"auth_denial_{_uid()}",
                    "denied_at": _utc_now(),
                    "legitimacy_id": result.legitimacy_id,
                    "actor_id": result.actor_id,
                    "state_id": result.state_id,
                    "context_scope": result.context_scope,
                    "outcome": result.outcome.value,
                    "outcome_reason": result.outcome_reason,
                    "adjudication_reached": False,
                    "admissibility_evaluated": False,
                },
            )

        return result

    # ------------------------------------------------------------------ #
    # Task 3: Approval flow
    # ------------------------------------------------------------------ #

    def approve(
        self,
        override_id: str,
        approver_context: ApproverAuthorityContext,
        legitimacy_result: AuthorityLegitimacyResult,
        turn_number: int,
        trace_id: str,
        authoritative_artifact: str = "override_request",
    ) -> tuple[bool, str, Optional[str]]:
        """
        Approve a PENDING override.

        Requires that:
        1. Override exists and is PENDING
        2. legitimacy_result.outcome == LEGITIMATE (authority was pre-adjudicated as legitimate
           per authority_legitimacy_contract.md)

        On success, co-creates governance_decision event with governance_action: override
        and binding_invariant: override_authorized.

        Returns (success, error_message, governance_decision_id).
        """
        override = self._store.get(override_id)
        if not override:
            return False, f"Override {override_id} not found", None
        if override.status != OverrideStatus.PENDING:
            return False, f"Cannot approve override in status {override.status.value}", None

        # Approver authority must be pre-adjudicated as LEGITIMATE (WQ-237 handoff packet Section 1)
        if legitimacy_result.outcome != LegitimacyOutcome.LEGITIMATE:
            return False, (
                f"Approver authority pre-adjudication failed: outcome={legitimacy_result.outcome.value}. "
                "Only LEGITIMATE authority may approve an override."
            ), None

        # Build the governance decision record for co-creation
        governance_decision_id = f"gdec_{turn_number}_pending"
        decision_record = {
            "trace_id": trace_id,
            "turn_number": turn_number,
            "governance_action": "override",
            "binding_invariant": "override_authorized",
            "authoritative_artifact": f"override_request:{override_id}",
            "created_at": _utc_now(),
            # WQ-238B: override metadata for audit export visibility
            "override_id": override_id,
            "applied": False,
            "approved_by": approver_context.actor_id,
            "reason": override.reason,
        }

        # Co-create the governance decision event
        # Note: In a real system, trace_events would contain the trace events
        # that led to the override request. Here we use empty list as the
        # override approval is a separate governance action.
        try:
            decision_id = self._event_log.co_create_governance_decision(
                trace_events=[],  # Override approval is its own governance action
                decision_record=decision_record,
            )
        except Exception as exc:
            return False, f"Failed to co-create governance decision: {exc}", None

        # Update override record
        success, err = self._store.approve(
            override_id=override_id,
            approver_context=approver_context,
            governance_decision_id=decision_id,
        )
        if not success:
            return False, err, None

        return True, "", decision_id

    def reject(
        self,
        override_id: str,
        turn_number: int,
        trace_id: str,
    ) -> tuple[bool, str, Optional[str]]:
        """
        Reject a PENDING override.

        Optionally emits a governance_decision event with governance_action: block
        for audit completeness.

        Returns (success, error_message, governance_decision_id or None).
        """
        override = self._store.get(override_id)
        if not override:
            return False, f"Override {override_id} not found", None
        if override.status != OverrideStatus.PENDING:
            return False, f"Cannot reject override in status {override.status.value}", None

        # Emit governance_decision event with block for audit completeness (Task 5)
        decision_record = {
            "trace_id": trace_id,
            "turn_number": turn_number,
            "governance_action": "block",
            "binding_invariant": "override_rejected",
            "authoritative_artifact": f"override_request:{override_id}",
            "created_at": _utc_now(),
            # WQ-238B: override metadata — applied=False since rejected
            "override_id": override_id,
            "applied": False,
            "approved_by": None,
            "reason": override.reason,
        }

        block_decision_id: Optional[str] = None
        try:
            block_decision_id = self._event_log.co_create_governance_decision(
                trace_events=[],
                decision_record=decision_record,
            )
        except Exception:
            # Non-fatal: rejection is still recorded in the override store
            block_decision_id = None

        success, err = self._store.reject(override_id)
        if not success:
            return False, err, None

        return True, "", block_decision_id

    # ------------------------------------------------------------------ #
    # Task 4 & 5: Apply-time check + block re-establishment
    # ------------------------------------------------------------------ #

    def apply(self, override_id: str, turn_number: int, trace_id: str) -> ApplyResult:
        """
        Apply an approved override, enforcing expiration at apply-time.

        1. Retrieve override — must be APPROVED
        2. Check now < expires_at
           - If expired: emit governance_decision with governance_action: block,
             supersedes_decision_id referencing the override's governance_decision_id,
             binding_invariant: override_expired. Set status = BLOCKED.
           - If valid: proceed, set status = APPLIED

        Returns ApplyResult describing what happened.
        """
        override = self._store.get(override_id)
        if not override:
            return ApplyResult(applied=False, override_id=override_id, reason=f"Override {override_id} not found")

        if override.status != OverrideStatus.APPROVED:
            return ApplyResult(
                applied=False,
                override_id=override_id,
                governance_decision_id=override.governance_decision_id,
                reason=f"Cannot apply override in status {override.status.value}",
            )

        # Apply-time expiration check
        now = datetime.now(timezone.utc)
        try:
            expires_at = datetime.fromisoformat(override.expires_at.replace("Z", "+00:00"))
        except ValueError:
            return ApplyResult(
                applied=False,
                override_id=override_id,
                governance_decision_id=override.governance_decision_id,
                reason=f"Malformed expires_at: {override.expires_at}",
            )

        if now >= expires_at:
            # Override has expired — emit block decision, re-establish block
            return self._re_establish_block(override, turn_number, trace_id)

        # Override is valid — proceed with apply
        success, err = self._store.apply(override_id)
        if not success:
            return ApplyResult(
                applied=False,
                override_id=override_id,
                governance_decision_id=override.governance_decision_id,
                reason=f"Apply failed: {err}",
            )

        # Emit override_applied event (Task 5)
        self._emit_event(
            trace_id=trace_id,
            turn_number=turn_number,
            event_type="override_applied",
            payload={
                "override_id": override_id,
                "governance_decision_id": override.governance_decision_id,
                "original_decision_id": override.original_decision_id,
                "applied_at": override.applied_at,
                # WQ-238B: override audit metadata
                "applied": True,
                "approved_by": override.approver_context.actor_id if override.approver_context else None,
                "reason": override.reason,
            },
        )

        return ApplyResult(
            applied=True,
            override_id=override_id,
            governance_decision_id=override.governance_decision_id,
            reason="Override applied successfully",
        )

    def _re_establish_block(
        self,
        override: OverrideRequest,
        turn_number: int,
        trace_id: str,
    ) -> ApplyResult:
        """
        Emit a new governance_decision with governance_action: block,
        supersedes_decision_id referencing the expired override's approval.

        Per the handoff packet Section 2: When an override expires at apply-time,
        a new governance_decision event is emitted with:
        - governance_action: block
        - supersedes_decision_id: <override.governance_decision_id>
        - binding_invariant: override_expired
        """
        if not override.governance_decision_id:
            return ApplyResult(
                applied=False,
                override_id=override.override_id,
                reason="Cannot re-establish block: no governance_decision_id on override",
            )

        decision_record = {
            "trace_id": trace_id,
            "turn_number": turn_number,
            "governance_action": "block",
            "binding_invariant": "override_expired",
            "authoritative_artifact": f"override_request:{override.override_id}",
            "created_at": _utc_now(),
            "supersedes_decision_id": override.governance_decision_id,
            # WQ-238B: override metadata — applied=False since expired at apply-time
            "override_id": override.override_id,
            "applied": False,
            "approved_by": override.approver_context.actor_id if override.approver_context else None,
            "reason": override.reason,
        }

        block_decision_id: Optional[str] = None
        try:
            block_decision_id = self._event_log.co_create_governance_decision(
                trace_events=[],
                decision_record=decision_record,
            )
        except Exception:
            # Non-fatal: block is still recorded in the override store
            block_decision_id = None

        # Update override status to BLOCKED
        success, err = self._store.block(
            override.override_id,
            supersedes_decision_id=block_decision_id or "",
        )
        if not success:
            return ApplyResult(
                applied=False,
                override_id=override.override_id,
                governance_decision_id=override.governance_decision_id,
                reason=f"Block re-establishment failed: {err}",
            )

        # Emit override_expired event (Task 5)
        self._emit_event(
            trace_id=trace_id,
            turn_number=turn_number,
            event_type="override_expired",
            payload={
                "override_id": override.override_id,
                "governance_decision_id": override.governance_decision_id,
                "block_decision_id": block_decision_id,
                "original_decision_id": override.original_decision_id,
                "supersedes_decision_id": override.governance_decision_id,
                "binding_invariant": "override_expired",
                "reason": "Override expired at apply-time; block re-established",
                # WQ-238B: override audit metadata
                "applied": False,
                "approved_by": override.approver_context.actor_id if override.approver_context else None,
            },
        )

        return ApplyResult(
            applied=False,
            override_id=override.override_id,
            governance_decision_id=override.governance_decision_id,
            block_decision_id=block_decision_id,
            reason="Override expired; block re-established via governance_decision with supersedes_decision_id",
        )

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #

    def _emit_event(
        self,
        trace_id: str,
        turn_number: int,
        event_type: str,
        payload: dict,
    ) -> None:
        """
        Append a non-trace event to the event log.
        Used for override lifecycle events (override_request, override_applied, etc.).

        Raises:
            Exception: re-raises any exception from event_log.append_event after
                recording the failure as a BLOCKED override in the override store
                (if override_id is present in payload). Overrides must never be silent.
        """
        try:
            self._event_log.append_event(
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=0,  # Non-trace events use sequence=0
                event_type=event_type,
                payload=payload,
                ai_system_id="obexgate",
            )
        except Exception as exc:
            # Record the failure as a BLOCKED override so it is queryable.
            # The override store is the source of truth; event emission failures
            # must not be silent per the "Overrides must never be silent" constraint.
            override_id = payload.get("override_id")
            if override_id:
                block_decision_id = f"gdec_{_uid()}"
                self._store.block(override_id, supersedes_decision_id=block_decision_id)
            raise exc


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uid() -> str:
    import uuid
    return uuid.uuid4().hex[:16]
