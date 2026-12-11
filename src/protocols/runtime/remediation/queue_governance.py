"""
WQ-158 — Remediation Queue Governance

Prevents retry loops and backlog growth in the remediation pipeline per:
  context/governance/remediation_path.md (WQ-157)
  context/governance/denial_as_artifact.md (WQ-147)

Responsibilities:
  - Track retry chains per denial (RemediationQueue).
  - Enforce per-failure-type retry limits (WQ-157 §4.1).
  - Reject identical-state resubmissions (WQ-157 §3.3).
  - Aggregate recurring denial patterns by type/bind-point/source.
  - Escalate when retry budget is exhausted (WQ-157 §4.4).
  - Provide query interface for queue state and escalated items.

Authority:
  context/governance/remediation_path.md (WQ-157)
  context/governance/denial_as_artifact.md (WQ-147)

Usage:
  from src.protocols.runtime.remediation.queue_governance import RemediationQueue

  queue = RemediationQueue()
  result = queue.submit(proposal, current_state=current_state)
  if result.accepted:
      # proposal passed governance checks — proceed to candidate construction
      ...
  else:
      # result.rejection_reason explains why
      ...
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple


# ---------------------------------------------------------------------------
# Retry limits per denial type — WQ-157 §4.1
# ---------------------------------------------------------------------------

RETRY_LIMITS: Dict[Tuple[str, str], int] = {
    # (bind_point, blocked_stage) -> max_retries
    ("pre_routing", "admissibility_gate_pre_routing"): 2,
    ("pre_routing", "execution_lock"): 1,
    ("commit_boundary", "admissibility_gate_commit_boundary"): 3,
    ("commit_boundary", "provider_capability_gate"): 1,
    ("commit_boundary", "ask_confirmation_expired"): 2,
    ("commit_boundary", "ask_confirmation_denied"): 0,
}

# Default limit for unknown denial types — conservative
DEFAULT_RETRY_LIMIT = 1


# ---------------------------------------------------------------------------
# Rejection reasons
# ---------------------------------------------------------------------------

REJECTED_RETRY_EXHAUSTED = "retry_budget_exhausted"
REJECTED_IDENTICAL_STATE = "identical_state_resubmission"
REJECTED_CHAIN_CLOSED = "denial_chain_closed"
REJECTED_INVALID_DENIAL_REF = "invalid_denial_reference"
REJECTED_SEQUENCE_MISMATCH = "retry_sequence_mismatch"
REJECTED_NO_NEW_EVIDENCE = "no_new_evidence"


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DenialKey:
    """Grouping key for denial aggregation."""

    bind_point: str
    blocked_stage: str
    admissibility_reason: str

    def __hash__(self) -> int:
        return hash((self.bind_point, self.blocked_stage, self.admissibility_reason))


@dataclass(frozen=True)
class SubmissionResult:
    """
    Result of submitting a RemediationProposal to the queue.

    Fields:
        accepted:          True if the proposal passed all governance checks.
        rejection_reason:  Named rejection constant when accepted=False; None otherwise.
        detail:            Human-readable context.
        escalated:         True if this submission triggered escalation.
        escalation_event:  Escalation event dict when escalated=True; None otherwise.
    """

    accepted: bool
    rejection_reason: Optional[str]
    detail: str
    escalated: bool = False
    escalation_event: Optional[Dict[str, Any]] = None


@dataclass
class ChainState:
    """
    Internal state for a single denial chain.

    A chain is the transitive closure from a root denial through all
    subsequent remediation attempts and re-denials (WQ-157 §4.2).
    """

    root_denial_id: str
    bind_point: str
    blocked_stage: str
    admissibility_reason: str
    max_retries: int
    current_retry_count: int = 0
    closed: bool = False
    closed_at: Optional[str] = None
    denial_ids: List[str] = field(default_factory=list)
    remediation_ids: List[str] = field(default_factory=list)
    evidence_hashes: List[str] = field(default_factory=list)


@dataclass
class DenialAggregate:
    """Aggregated view of recurring denials sharing the same key."""

    key: DenialKey
    count: int = 0
    chain_ids: List[str] = field(default_factory=list)
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None


# ---------------------------------------------------------------------------
# Queue implementation
# ---------------------------------------------------------------------------


class RemediationQueue:
    """
    WQ-158 — Remediation queue with governance enforcement.

    Tracks retry chains per denial, enforces bounded retries, rejects
    identical-state resubmissions, aggregates recurring denial patterns,
    and escalates when retry budgets are exhausted.

    Thread safety: not thread-safe. Callers must serialize access if
    used concurrently.
    """

    def __init__(
        self,
        retry_limits: Optional[Dict[Tuple[str, str], int]] = None,
    ) -> None:
        self._retry_limits = retry_limits or RETRY_LIMITS
        # denial_id -> ChainState
        self._chains: Dict[str, ChainState] = {}
        # Maps any denial_id in a chain to the root denial_id
        self._denial_to_root: Dict[str, str] = {}
        # DenialKey -> DenialAggregate
        self._aggregates: Dict[DenialKey, DenialAggregate] = {}
        # Escalation events
        self._escalations: List[Dict[str, Any]] = []

    # -------------------------------------------------------------------
    # Public API — submit
    # -------------------------------------------------------------------

    def submit(
        self,
        proposal: Dict[str, Any],
        current_state: Optional[Dict[str, Any]] = None,
    ) -> SubmissionResult:
        """
        Submit a RemediationProposal for governance checks.

        Args:
            proposal:      Dict with RemediationProposal fields per WQ-157 §1.1.
            current_state: Current runtime state snapshot for identical-state
                           detection. If None, identical-state check is skipped.

        Returns:
            SubmissionResult indicating acceptance or rejection.
        """
        try:
            return self._submit(proposal, current_state)
        except Exception as exc:
            return SubmissionResult(
                accepted=False,
                rejection_reason="internal_error",
                detail=f"governance check failed: {exc}",
            )

    def _submit(
        self,
        proposal: Dict[str, Any],
        current_state: Optional[Dict[str, Any]],
    ) -> SubmissionResult:
        denial_ref = proposal.get("denial_reference", "")
        remediation_id = proposal.get("remediation_id", "")
        retry_sequence = proposal.get("retry_sequence", 0)
        bind_point = proposal.get("denial_bind_point", "")
        blocked_stage = proposal.get("blocked_stage", "")
        denial_reason = proposal.get("denial_reason", "")
        proposed_changes = proposal.get("proposed_changes", [])
        new_evidence = proposal.get("new_evidence", [])

        # --- Validate denial reference ---
        root_id = self._resolve_root(denial_ref)

        # If chain exists, check closure
        if root_id and root_id in self._chains:
            chain = self._chains[root_id]
            if chain.closed:
                return SubmissionResult(
                    accepted=False,
                    rejection_reason=REJECTED_CHAIN_CLOSED,
                    detail=(
                        f"denial chain {root_id} is permanently closed — "
                        f"closed at {chain.closed_at}"
                    ),
                )
        elif root_id is None:
            # First remediation for this denial — register chain
            root_id = denial_ref
            max_retries = self._get_retry_limit(bind_point, blocked_stage)
            chain = ChainState(
                root_denial_id=root_id,
                bind_point=bind_point,
                blocked_stage=blocked_stage,
                admissibility_reason=denial_reason,
                max_retries=max_retries,
                denial_ids=[denial_ref],
            )
            self._chains[root_id] = chain
            self._denial_to_root[denial_ref] = root_id
        else:
            chain = self._chains[root_id]

        # --- Sequence validation ---
        expected_sequence = chain.current_retry_count + 1
        if retry_sequence != expected_sequence:
            return SubmissionResult(
                accepted=False,
                rejection_reason=REJECTED_SEQUENCE_MISMATCH,
                detail=(
                    f"retry_sequence {retry_sequence} does not match expected "
                    f"{expected_sequence} for chain {root_id}"
                ),
            )

        # --- Retry budget check (WQ-157 §4.3) ---
        if retry_sequence > chain.max_retries:
            return self._exhaust_chain(chain, remediation_id, denial_reason)

        # --- New evidence check (WQ-157 §3) ---
        if not new_evidence:
            return SubmissionResult(
                accepted=False,
                rejection_reason=REJECTED_NO_NEW_EVIDENCE,
                detail="proposal has no new_evidence entries",
            )

        # --- Identical-state rejection (WQ-157 §3.3) ---
        evidence_hash = self._hash_evidence(proposed_changes, new_evidence)
        if evidence_hash in chain.evidence_hashes:
            return SubmissionResult(
                accepted=False,
                rejection_reason=REJECTED_IDENTICAL_STATE,
                detail=(
                    "proposal evidence is identical to a previous submission "
                    f"in chain {root_id}"
                ),
            )

        if current_state is not None:
            if self._is_identical_state(proposed_changes, current_state):
                return SubmissionResult(
                    accepted=False,
                    rejection_reason=REJECTED_IDENTICAL_STATE,
                    detail=(
                        "all proposed_changes.prior_value match current state — "
                        "no observable change since denial"
                    ),
                )

        # --- Accept ---
        chain.current_retry_count = retry_sequence
        chain.remediation_ids.append(remediation_id)
        chain.evidence_hashes.append(evidence_hash)

        # Update aggregation
        self._record_aggregate(chain)

        return SubmissionResult(
            accepted=True,
            rejection_reason=None,
            detail=f"proposal accepted — retry {retry_sequence}/{chain.max_retries}",
        )

    # -------------------------------------------------------------------
    # Public API — register subsequent denial in a chain
    # -------------------------------------------------------------------

    def register_denial(
        self, denial_record: Dict[str, Any], parent_denial_id: str
    ) -> None:
        """
        Register a new denial that resulted from a remediation-originated
        candidate. Links the new denial into the existing chain.

        Args:
            denial_record:    DenialRecord dict per WQ-147 §4.1.
            parent_denial_id: The denial_id that the remediation proposal
                              referenced (the previous denial in the chain).
        """
        new_denial_id = denial_record.get("denial_id", "")
        root_id = self._resolve_root(parent_denial_id)
        if root_id and root_id in self._chains:
            chain = self._chains[root_id]
            chain.denial_ids.append(new_denial_id)
            self._denial_to_root[new_denial_id] = root_id

    # -------------------------------------------------------------------
    # Public API — query interface
    # -------------------------------------------------------------------

    def get_chain(self, denial_id: str) -> Optional[ChainState]:
        """Return the ChainState for any denial in the chain, or None."""
        root_id = self._resolve_root(denial_id)
        if root_id:
            return self._chains.get(root_id)
        return None

    def get_retry_budget(self, denial_id: str) -> Optional[Dict[str, int]]:
        """Return remaining retry budget for a denial chain."""
        chain = self.get_chain(denial_id)
        if chain is None:
            return None
        return {
            "max_retries": chain.max_retries,
            "used": chain.current_retry_count,
            "remaining": max(0, chain.max_retries - chain.current_retry_count),
            "closed": int(chain.closed),
        }

    def get_escalations(self) -> List[Dict[str, Any]]:
        """Return all escalation events."""
        return list(self._escalations)

    def get_aggregates(self) -> Dict[str, DenialAggregate]:
        """Return denial aggregates keyed by string representation."""
        return {
            f"{k.bind_point}/{k.blocked_stage}/{k.admissibility_reason}": v
            for k, v in self._aggregates.items()
        }

    def get_open_chains(self) -> List[ChainState]:
        """Return all non-closed chains."""
        return [c for c in self._chains.values() if not c.closed]

    def get_closed_chains(self) -> List[ChainState]:
        """Return all closed (exhausted) chains."""
        return [c for c in self._chains.values() if c.closed]

    def queue_depth(self) -> int:
        """Number of active (non-closed) chains."""
        return sum(1 for c in self._chains.values() if not c.closed)

    # -------------------------------------------------------------------
    # Internal — chain resolution
    # -------------------------------------------------------------------

    def _resolve_root(self, denial_id: str) -> Optional[str]:
        """Resolve a denial_id to its root chain id."""
        if denial_id in self._chains:
            return denial_id
        return self._denial_to_root.get(denial_id)

    # -------------------------------------------------------------------
    # Internal — retry limits
    # -------------------------------------------------------------------

    def _get_retry_limit(self, bind_point: str, blocked_stage: str) -> int:
        """Look up retry limit for the denial type."""
        return self._retry_limits.get(
            (bind_point, blocked_stage),
            DEFAULT_RETRY_LIMIT,
        )

    # -------------------------------------------------------------------
    # Internal — chain exhaustion and escalation (WQ-157 §4.4)
    # -------------------------------------------------------------------

    def _exhaust_chain(
        self,
        chain: ChainState,
        remediation_id: str,
        denial_reason: str,
    ) -> SubmissionResult:
        """Close chain and emit escalation event."""
        now = datetime.now(timezone.utc).isoformat()
        chain.closed = True
        chain.closed_at = now

        escalation_event = {
            "event_type": "admissibility_remediation_exhausted",
            "emitted_at": now,
            "root_denial_id": chain.root_denial_id,
            "denial_chain": list(chain.denial_ids),
            "remediation_chain": list(chain.remediation_ids),
            "final_remediation_id": remediation_id,
            "bind_point": chain.bind_point,
            "blocked_stage": chain.blocked_stage,
            "admissibility_reason": chain.admissibility_reason,
            "max_retries": chain.max_retries,
            "final_rejection_reason": REJECTED_RETRY_EXHAUSTED,
        }
        self._escalations.append(escalation_event)

        # Update aggregation
        self._record_aggregate(chain)

        return SubmissionResult(
            accepted=False,
            rejection_reason=REJECTED_RETRY_EXHAUSTED,
            detail=(
                f"retry budget exhausted for chain {chain.root_denial_id} — "
                f"max {chain.max_retries} retries reached — chain closed"
            ),
            escalated=True,
            escalation_event=escalation_event,
        )

    # -------------------------------------------------------------------
    # Internal — identical-state detection (WQ-157 §3.3)
    # -------------------------------------------------------------------

    @staticmethod
    def _hash_evidence(
        proposed_changes: List[Dict[str, Any]],
        new_evidence: List[Dict[str, Any]],
    ) -> str:
        """
        Produce a deterministic fingerprint for proposed changes + evidence.

        Used to detect identical resubmissions within a chain.
        """
        import hashlib
        import json

        payload = {
            "proposed_changes": sorted(
                [
                    {
                        "target_field": c.get("target_field", ""),
                        "prior_value": c.get("prior_value", ""),
                        "proposed_value": c.get("proposed_value", ""),
                    }
                    for c in proposed_changes
                ],
                key=lambda x: x["target_field"],
            ),
            "new_evidence": sorted(
                [
                    {
                        "evidence_type": e.get("evidence_type", ""),
                        "description": e.get("description", ""),
                        "grounding_reference": e.get("grounding_reference", ""),
                    }
                    for e in new_evidence
                ],
                key=lambda x: x["grounding_reference"],
            ),
        }
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    @staticmethod
    def _is_identical_state(
        proposed_changes: List[Dict[str, Any]],
        current_state: Dict[str, Any],
    ) -> bool:
        """
        True if every proposed_change.prior_value matches the current state
        for the corresponding target_field — meaning nothing has changed.
        """
        if not proposed_changes:
            return True
        for change in proposed_changes:
            target = change.get("target_field", "")
            prior = change.get("prior_value", "")
            # Navigate dotted path in current_state
            current_val = _resolve_dotted_path(current_state, target)
            if str(current_val) != str(prior):
                return False  # Something changed — not identical
        return True  # All prior_values still match current state

    # -------------------------------------------------------------------
    # Internal — aggregation
    # -------------------------------------------------------------------

    def _record_aggregate(self, chain: ChainState) -> None:
        """Update denial aggregate for this chain's failure type."""
        key = DenialKey(
            bind_point=chain.bind_point,
            blocked_stage=chain.blocked_stage,
            admissibility_reason=chain.admissibility_reason,
        )
        now = datetime.now(timezone.utc).isoformat()
        if key not in self._aggregates:
            self._aggregates[key] = DenialAggregate(
                key=key,
                count=0,
                first_seen=now,
            )
        agg = self._aggregates[key]
        if chain.root_denial_id not in agg.chain_ids:
            agg.chain_ids.append(chain.root_denial_id)
            agg.count += 1
        agg.last_seen = now


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _resolve_dotted_path(state: Dict[str, Any], path: str) -> Any:
    """
    Resolve a dotted field path (e.g. 'state.last_admissibility_result')
    against a nested dict. Returns None if any segment is missing.
    """
    parts = path.split(".")
    current: Any = state
    for part in parts:
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current
