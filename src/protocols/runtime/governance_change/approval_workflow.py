"""
Governance Change Approval & Version Control — Approval Workflow — WQ-270, WQ-331.

Orchestrates the full lifecycle of a governance change: submission,
approval, and rejection. Writes audit events to the event log on every
lifecycle transition.

Design constraints:
    - Constructor injection only. No module-level singletons.
    - event_log and change_store are injected at construction time.
    - Log writes are fire-and-forget: failures must never block workflow operations.
    - approved_by must be a non-empty string; workflow must reject empty values.
    - Cannot approve or reject a proposal that is already decided.
    - proposal_id and change_id are UUID4; generation is this module's responsibility.
    - Do not read from or write to context/governance/ — that path is read-only.
    - Thread-safe: approve() and reject() are guarded by an RLock (WQ-331).

Version tag format: "{date}-{rule_id or policy_id or 'change'}-v{sequence}"
    where date is the approval date (YYYY-MM-DD), the middle segment is the
    rule_id if present, else policy_id if present, else "change", and sequence
    is always "1" (single-change tagging; callers may extend).
"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Optional

from .schema import (
    ApprovalChainRecord,
    ApprovalStatus,
    ChangeApproval,
    ChangeKind,
    ChangeProposal,
    VersionedChange,
)
from .change_store import InMemoryChangeStore


class ChangeApprovalWorkflow:
    """
    Orchestrates governance change proposal, approval, and rejection.

    Lifecycle:
        submit() -> ChangeProposal (status: pending)
        approve() -> VersionedChange (status: approved, change applied)
        reject()  -> ChangeApproval (status: rejected)

    All transitions emit a named event to the injected event_log.
    Thread-safe: all state-modifying methods use an RLock (WQ-331).

    Constructor args:
        event_log:    An object with an append(event_type: str, payload: dict) method
                      (compatible with ImmutableEventLog from runtime/state/).
                      Log writes are fire-and-forget; errors must be silently suppressed.
        change_store: An InMemoryChangeStore (or compatible) instance for reading
                      and writing proposal and versioned change state.
    """

    def __init__(self, event_log, change_store: InMemoryChangeStore) -> None:
        self._event_log = event_log
        self._store = change_store
        self._lock = threading.RLock()  # WQ-331: guard approve/reject atomically

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def submit(
        self,
        kind: ChangeKind,
        proposed_by: str,
        justification: str,
        proposed_content: dict,
        rule_id: Optional[str] = None,
        policy_id: Optional[str] = None,
        actor_role: str = "submitter",
    ) -> ChangeProposal:
        """
        Submit a new governance change proposal.

        Generates a UUID4 proposal_id and records submission timestamp (UTC ISO 8601).
        Stores the proposal via change_store.put_proposal().
        Emits a "governance_change_submitted" event to the event log (fire-and-forget).

        Args:
            kind:             ChangeKind identifying which governance layer is affected.
            proposed_by:      Non-empty actor identity string of the submitter.
            justification:    Human-readable rationale. Must not be empty.
            proposed_content: Dict representing the proposed change content.
            rule_id:          Optional governance rule identifier.
            policy_id:        Optional policy identifier.

        Returns:
            The created ChangeProposal.

        Raises:
            ValueError: if proposed_by is empty, justification is empty, or
                        both rule_id and policy_id are None.
        """
        if not proposed_by:
            raise ValueError("proposed_by must be non-empty")
        if not justification:
            raise ValueError("justification must be non-empty")
        if rule_id is None and policy_id is None:
            raise ValueError("at least one of rule_id or policy_id must be provided")

        proposal_id = str(uuid.uuid4())
        proposed_at = datetime.now(timezone.utc).isoformat()

        proposal = ChangeProposal(
            proposal_id=proposal_id,
            kind=kind,
            rule_id=rule_id,
            policy_id=policy_id,
            proposed_by=proposed_by,
            proposed_at=proposed_at,
            justification=justification,
            proposed_content=proposed_content,
        )
        self._store.put_proposal(proposal)
        self._emit("governance_change_submitted", proposal.to_dict())
        self._emit_chain_record(
            decision_id=proposal_id,
            step="submit",
            actor_id=proposed_by,
            role=actor_role,
            action="submitted",
        )
        return proposal

    def submit_approval(self, envelope, *, sod_enforcer=None) -> VersionedChange:
        """
        WQ-325 — Gated entry point for approve().

        Admit the envelope and dispatch to approve() with payload kwargs.
        Payload fields: proposal_id, approved_by; notes and actor_role optional.
        """
        from src.protocols.runtime.isolation.input_gate import admit
        payload = admit(envelope, sod_enforcer=sod_enforcer)
        return self.approve(
            proposal_id=payload["proposal_id"],
            approved_by=payload["approved_by"],
            notes=payload.get("notes"),
            actor_role=payload.get("actor_role", "approver"),
        )

    def approve(
        self,
        proposal_id: str,
        approved_by: str,
        notes: Optional[str] = None,
        actor_role: str = "approver",
    ) -> VersionedChange:
        """
        Approve a pending governance change proposal.

        Thread-safe (WQ-331): re-checks is_decided under lock to prevent TOCTOU.

        Validates that:
            - proposal_id refers to a known proposal.
            - The proposal has not already been approved or rejected.
            - approved_by is a non-empty string.

        On success:
            - Creates a ChangeApproval with status=approved.
            - Generates a UUID4 change_id and a version_tag.
            - Creates a VersionedChange linking proposal and approval.
            - Stores the VersionedChange via change_store.put_versioned_change().
            - Marks the proposal as decided.
            - Emits a "governance_change_approved" event (fire-and-forget).

        Version tag format: "{date}-{rule_or_policy_id}-v1"

        Args:
            proposal_id: UUID4 string identifying the proposal to approve.
            approved_by: Non-empty actor identity string of the approver.
            notes:       Optional free-text commentary.

        Returns:
            The created VersionedChange.

        Raises:
            ValueError: if approved_by is empty, proposal not found, or proposal
                        already decided.
        """
        if not approved_by:
            raise ValueError("approved_by must be non-empty")

        with self._lock:
            proposal = self._store.get_proposal(proposal_id)
            if proposal is None:
                raise ValueError(f"proposal not found: {proposal_id}")
            if self._store.is_decided(proposal_id):
                raise ValueError(f"proposal already decided: {proposal_id}")

            approved_at = datetime.now(timezone.utc).isoformat()
            approval = ChangeApproval(
                proposal_id=proposal_id,
                approved_by=approved_by,
                approved_at=approved_at,
                status=ApprovalStatus.approved,
                notes=notes,
            )

            change_id = str(uuid.uuid4())
            date_str = approved_at[:10]
            tag_segment = proposal.rule_id or proposal.policy_id or "change"
            version_tag = f"{date_str}-{tag_segment}-v1"

            versioned_change = VersionedChange(
                change_id=change_id,
                proposal=proposal,
                approval=approval,
                applied_at=None,
                version_tag=version_tag,
            )
            self._store.put_versioned_change(versioned_change)
            self._store.mark_decided(proposal_id)
            self._emit("governance_change_approved", versioned_change.to_dict())
            self._emit_chain_record(
                decision_id=proposal_id,
                step="approve",
                actor_id=approved_by,
                role=actor_role,
                action="approved",
            )
            return versioned_change

    def reject(
        self,
        proposal_id: str,
        approved_by: str,
        notes: Optional[str] = None,
        actor_role: str = "approver",
    ) -> ChangeApproval:
        """
        Reject a pending governance change proposal.

        Thread-safe (WQ-331): re-checks is_decided under lock to prevent TOCTOU.

        Validates that:
            - proposal_id refers to a known proposal.
            - The proposal has not already been approved or rejected.
            - approved_by is a non-empty string.

        On success:
            - Creates a ChangeApproval with status=rejected.
            - Marks the proposal as decided.
            - Emits a "governance_change_rejected" event (fire-and-forget).

        Note: A rejected proposal does NOT produce a VersionedChange. Rejection
        is terminal; the proposer must submit a new proposal to retry.

        Args:
            proposal_id: UUID4 string identifying the proposal to reject.
            approved_by: Non-empty actor identity string of the rejector.
            notes:       Optional free-text commentary.

        Returns:
            The created ChangeApproval (status=rejected).

        Raises:
            ValueError: if approved_by is empty, proposal not found, or proposal
                        already decided.
        """
        if not approved_by:
            raise ValueError("approved_by must be non-empty")

        with self._lock:
            proposal = self._store.get_proposal(proposal_id)
            if proposal is None:
                raise ValueError(f"proposal not found: {proposal_id}")
            if self._store.is_decided(proposal_id):
                raise ValueError(f"proposal already decided: {proposal_id}")

            rejected_at = datetime.now(timezone.utc).isoformat()
            approval = ChangeApproval(
                proposal_id=proposal_id,
                approved_by=approved_by,
                approved_at=rejected_at,
                status=ApprovalStatus.rejected,
                notes=notes,
            )
            self._store.mark_decided(proposal_id)
            self._emit("governance_change_rejected", approval.to_dict())
            self._emit_chain_record(
                decision_id=proposal_id,
                step="reject",
                actor_id=approved_by,
                role=actor_role,
                action="rejected",
            )
            return approval

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit(self, event_type: str, payload: dict) -> None:
        """
        Write an event to the injected event_log.

        Fire-and-forget: any exception raised by event_log.append_event() is
        silently suppressed. The workflow operation must not fail due to log
        write failures.

        Calls ImmutableEventLog.append_event() with:
            trace_id    — proposal_id from payload if present, else a UUID4
            turn_number — 0 (synthetic; no turn context at this layer)
            sequence    — 0 (synthetic; single event per emit call)
            event_type  — passed through as-is
            payload     — passed through as-is

        Args:
            event_type: One of "governance_change_submitted",
                        "governance_change_approved", "governance_change_rejected".
            payload:    Dict of event fields. Must be JSON-serialisable.
        """
        try:
            trace_id = payload.get("proposal_id") or str(uuid.uuid4())
            self._event_log.append_event(
                trace_id=trace_id,
                turn_number=0,
                sequence=0,
                event_type=event_type,
                payload=payload,
                ai_system_id="obexgate",
            )
        except Exception:
            pass

    def _emit_chain_record(
        self,
        decision_id: str,
        step: str,
        actor_id: str,
        role: str,
        action: str,
    ) -> None:
        """
        Construct an ApprovalChainRecord and emit it to the event log.

        Timestamp is generated internally (UTC ISO 8601). The record is written
        with event_type="governance_approval_chain_step". Fire-and-forget:
        any exception is silently suppressed.

        The chain is queryable by filtering events where
        payload["decision_id"] == proposal_id and
        event_type == "governance_approval_chain_step".

        Args:
            decision_id: UUID4 string matching proposal_id of the governance decision.
            step:        One of "submit", "approve", "reject".
            actor_id:    Non-empty identity string of the acting party.
            role:        Declared role of the acting party.
            action:      Human-readable action label ("submitted", "approved", "rejected").
        """
        try:
            timestamp = datetime.now(timezone.utc).isoformat()
            record = ApprovalChainRecord(
                decision_id=decision_id,
                step=step,
                actor_id=actor_id,
                role=role,
                timestamp=timestamp,
                action=action,
            )
            self._event_log.append_event(
                trace_id=decision_id,
                turn_number=0,
                sequence=0,
                event_type="governance_approval_chain_step",
                payload=record.to_dict(),
                ai_system_id="obexgate",
            )
        except Exception:
            pass

    def _is_decided(self, proposal_id: str) -> bool:
        """
        Return True if the proposal has already received a decision (approved or rejected).

        Args:
            proposal_id: UUID4 string.

        Returns:
            True if decided, False if still pending.
        """
        return self._store.is_decided(proposal_id)