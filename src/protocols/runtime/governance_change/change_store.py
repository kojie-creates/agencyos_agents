"""
Governance Change Approval & Version Control — Change Store — WQ-270, WQ-331.

In-memory store for ChangeProposal and VersionedChange records.

Design constraints:
    - All state is held in memory; no persistence layer in this stub.
    - Thread-safe: all mutation methods are guarded by an RLock (WQ-331).
    - Constructor injection only — no module-level singletons.
    - No I/O in this module.
"""
from __future__ import annotations

import threading
from typing import Optional

from .schema import ChangeProposal, VersionedChange


class InMemoryChangeStore:
    """
    In-memory store for governance change proposals and versioned changes.

    Thread-safe: all operations are guarded by an RLock (WQ-331).

    Used by ChangeApprovalWorkflow as the backing state layer. Engineering
    may replace with a persistent implementation that satisfies the same interface.

    Constructor args:
        None — store initialises empty.

    Decision tracking for list_pending():
        A set of decided proposal_ids is maintained internally. The workflow
        layer calls mark_decided(proposal_id) after approve or reject, so
        list_pending() can filter without needing ChangeApproval records.
    """

    def __init__(self) -> None:
        self._proposals: dict[str, ChangeProposal] = {}
        self._proposal_order: list[str] = []
        self._changes: dict[str, VersionedChange] = {}
        self._changes_by_rule: dict[str, list[VersionedChange]] = {}
        self._decided: set[str] = set()
        self._lock = threading.RLock()  # WQ-331

    # ------------------------------------------------------------------
    # Proposal CRUD
    # ------------------------------------------------------------------

    def put_proposal(self, proposal: ChangeProposal) -> None:
        """
        Persist a ChangeProposal by proposal_id.

        Thread-safe (WQ-331).

        If a proposal with the same proposal_id already exists it is overwritten.
        Callers must not rely on overwrite semantics for immutability guarantees;
        proposal_id collision is a caller error.

        Args:
            proposal: The ChangeProposal to store.
        """
        with self._lock:
            if proposal.proposal_id not in self._proposals:
                self._proposal_order.append(proposal.proposal_id)
            self._proposals[proposal.proposal_id] = proposal

    def submit(self, envelope, *, sod_enforcer=None) -> None:
        """
        WQ-325 — Gated entry point for proposal registration.

        Admit the envelope and persist a ChangeProposal built from payload.
        Payload fields: proposal_id, kind, rule_id, policy_id, proposed_by,
        proposed_at, justification, proposed_content; schema_version optional.
        """
        from src.protocols.runtime.isolation.input_gate import admit
        from .schema import ChangeKind
        payload = admit(envelope, sod_enforcer=sod_enforcer)
        kind = payload["kind"]
        if not isinstance(kind, ChangeKind):
            kind = ChangeKind(kind)
        proposal = ChangeProposal(
            proposal_id=payload["proposal_id"],
            kind=kind,
            rule_id=payload.get("rule_id"),
            policy_id=payload.get("policy_id"),
            proposed_by=payload["proposed_by"],
            proposed_at=payload["proposed_at"],
            justification=payload["justification"],
            proposed_content=payload["proposed_content"],
            schema_version=payload.get("schema_version", "1.0"),
        )
        return self.put_proposal(proposal)

    def get_proposal(self, proposal_id: str) -> Optional[ChangeProposal]:
        """
        Retrieve a ChangeProposal by proposal_id.

        Thread-safe (WQ-331).

        Args:
            proposal_id: UUID4 string identifying the proposal.

        Returns:
            ChangeProposal if found, None otherwise.
        """
        with self._lock:
            return self._proposals.get(proposal_id)

    def put_versioned_change(self, change: VersionedChange) -> None:
        """
        Persist a VersionedChange by change_id.

        Thread-safe (WQ-331).

        If a change with the same change_id already exists it is overwritten.
        Callers must not rely on overwrite semantics; change_id collision is a
        caller error.

        Args:
            change: The VersionedChange to store.
        """
        with self._lock:
            self._changes[change.change_id] = change
            rule_id = change.proposal.rule_id
            if rule_id is not None:
                if rule_id not in self._changes_by_rule:
                    self._changes_by_rule[rule_id] = []
                self._changes_by_rule[rule_id].append(change)

    def get_changes_for_rule(self, rule_id: str) -> list[VersionedChange]:
        """
        Return all VersionedChange records where proposal.rule_id == rule_id.

        Returns records in insertion order (chronological). Returns empty list
        if no changes exist for rule_id.

        Thread-safe (WQ-331).

        Args:
            rule_id: Governance rule identifier (e.g. "GOV-R004").

        Returns:
            List of VersionedChange, possibly empty.
        """
        with self._lock:
            return list(self._changes_by_rule.get(rule_id, []))

    def list_pending(self) -> list[ChangeProposal]:
        """
        Return all ChangeProposal records that have not yet received a decision.

        A proposal is pending when its proposal_id is not in the decided set.

        Thread-safe (WQ-331).

        Returns:
            List of ChangeProposal, possibly empty, in insertion order.
        """
        with self._lock:
            return [
                self._proposals[pid]
                for pid in self._proposal_order
                if pid not in self._decided
            ]

    # ------------------------------------------------------------------
    # Decision state tracking
    # ------------------------------------------------------------------

    def mark_decided(self, proposal_id: str) -> None:
        """
        Mark a proposal_id as decided (approved or rejected).

        Called by the workflow layer after a terminal decision is made.

        Thread-safe (WQ-331).

        Args:
            proposal_id: UUID4 string.
        """
        with self._lock:
            self._decided.add(proposal_id)

    def is_decided(self, proposal_id: str) -> bool:
        """
        Return True if the proposal has already received a decision.

        Thread-safe (WQ-331).

        Args:
            proposal_id: UUID4 string.

        Returns:
            True if decided, False if still pending.
        """
        with self._lock:
            return proposal_id in self._decided

    # ------------------------------------------------------------------
    # Read-only list queries (WQ-301 auditor access)
    # ------------------------------------------------------------------

    def list_proposals(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        rule_id: Optional[str] = None,
        limit: int = 0,
        offset: int = 0,
    ) -> list[ChangeProposal]:
        """
        Return all ChangeProposal records, optionally filtered.

        Thread-safe (WQ-331).

        Args:
            start_date: ISO8601 UTC inclusive lower bound on proposed_at.
            end_date:   ISO8601 UTC inclusive upper bound on proposed_at.
            rule_id:    Exact-match filter on proposal.rule_id.
            limit:      Max results (0 = unlimited).
            offset:     Skip first N records after filtering.

        Returns:
            List of ChangeProposal in insertion order, possibly empty.
        """
        with self._lock:
            results: list[ChangeProposal] = []
            for pid in self._proposal_order:
                p = self._proposals[pid]
                if start_date is not None and p.proposed_at < start_date:
                    continue
                if end_date is not None and p.proposed_at > end_date:
                    continue
                if rule_id is not None and p.rule_id != rule_id:
                    continue
                results.append(p)

            if offset:
                results = results[offset:]
            if limit > 0:
                results = results[:limit]
            return results

    def list_approvals(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 0,
        offset: int = 0,
    ) -> list[ChangeApproval]:
        """
        Return all ChangeApproval records, optionally filtered by time window.

        Approvals are reconstructed from VersionedChange records, each of which
        carries its ChangeApproval.

        Thread-safe (WQ-331).

        Args:
            start_date: ISO8601 UTC inclusive lower bound on approved_at.
            end_date:   ISO8601 UTC inclusive upper bound on approved_at.
            limit:      Max results (0 = unlimited).
            offset:     Skip first N records after filtering.

        Returns:
            List of ChangeApproval in chronological order, possibly empty.
        """
        with self._lock:
            approvals: list[ChangeApproval] = []
            for change in self._changes.values():
                approval = change.approval
                if start_date is not None and approval.approved_at < start_date:
                    continue
                if end_date is not None and approval.approved_at > end_date:
                    continue
                approvals.append(approval)

            approvals.sort(key=lambda a: a.approved_at)
            if offset:
                approvals = approvals[offset:]
            if limit > 0:
                approvals = approvals[:limit]
            return approvals

    def list_versioned_changes(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 0,
        offset: int = 0,
    ) -> list[VersionedChange]:
        """
        Return all VersionedChange records, optionally filtered by approval time.

        Thread-safe (WQ-331).

        Args:
            start_date: ISO8601 UTC inclusive lower bound on approval.approved_at.
            end_date:   ISO8601 UTC inclusive upper bound on approval.approved_at.
            limit:      Max results (0 = unlimited).
            offset:     Skip first N records after filtering.

        Returns:
            List of VersionedChange in insertion order, possibly empty.
        """
        with self._lock:
            changes: list[VersionedChange] = []
            for change in self._changes.values():
                if start_date is not None and change.approval.approved_at < start_date:
                    continue
                if end_date is not None and change.approval.approved_at > end_date:
                    continue
                changes.append(change)

            if offset:
                changes = changes[offset:]
            if limit > 0:
                changes = changes[:limit]
            return changes