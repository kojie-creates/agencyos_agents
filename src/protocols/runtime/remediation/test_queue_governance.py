"""
Tests for WQ-158 — Remediation Queue Governance.

Validates:
  - Bounded retry enforcement per WQ-157 §4.1
  - Identical-state rejection per WQ-157 §3.3
  - Chain closure and escalation per WQ-157 §4.4
  - Failure aggregation
  - No infinite retry patterns
"""
import pytest

from src.protocols.runtime.remediation.queue_governance import (
    DEFAULT_RETRY_LIMIT,
    REJECTED_CHAIN_CLOSED,
    REJECTED_IDENTICAL_STATE,
    REJECTED_NO_NEW_EVIDENCE,
    REJECTED_RETRY_EXHAUSTED,
    REJECTED_SEQUENCE_MISMATCH,
    RemediationQueue,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_proposal(
    denial_ref: str,
    retry_sequence: int,
    bind_point: str = "commit_boundary",
    blocked_stage: str = "admissibility_gate_commit_boundary",
    denial_reason: str = "state_unevaluated",
    remediation_id: str = "",
    proposed_changes: list | None = None,
    new_evidence: list | None = None,
) -> dict:
    return {
        "remediation_id": remediation_id or f"remediation_{retry_sequence:04x}",
        "denial_reference": denial_ref,
        "denial_bind_point": bind_point,
        "blocked_stage": blocked_stage,
        "denial_reason": denial_reason,
        "retry_sequence": retry_sequence,
        "proposed_changes": proposed_changes if proposed_changes is not None else [
            {
                "target_field": "state.last_admissibility_result",
                "prior_value": "None",
                "proposed_value": f"evaluated_{retry_sequence}",
                "change_justification": "state was evaluated after denial",
            }
        ],
        "new_evidence": new_evidence if new_evidence is not None else [
            {
                "evidence_type": "state_change",
                "description": f"state evaluated after denial — attempt {retry_sequence}",
                "grounding_reference": f"event_log/evaluation_{retry_sequence}",
            }
        ],
        "status": "pending",
    }


# ---------------------------------------------------------------------------
# Test: successful submission
# ---------------------------------------------------------------------------

class TestSuccessfulSubmission:

    def test_first_retry_accepted(self):
        queue = RemediationQueue()
        proposal = _make_proposal("denial_abc123", retry_sequence=1)
        result = queue.submit(proposal)
        assert result.accepted is True
        assert result.rejection_reason is None
        assert not result.escalated

    def test_multiple_retries_within_budget(self):
        """commit_boundary / admissibility_gate_commit_boundary allows 3 retries."""
        queue = RemediationQueue()
        for seq in range(1, 4):
            proposal = _make_proposal("denial_abc123", retry_sequence=seq)
            result = queue.submit(proposal)
            assert result.accepted is True, f"retry {seq} should be accepted"

    def test_queue_depth_increases(self):
        queue = RemediationQueue()
        assert queue.queue_depth() == 0
        queue.submit(_make_proposal("denial_001", 1))
        assert queue.queue_depth() == 1
        queue.submit(_make_proposal("denial_002", 1))
        assert queue.queue_depth() == 2


# ---------------------------------------------------------------------------
# Test: retry budget enforcement — WQ-157 §4.1 / §4.3
# ---------------------------------------------------------------------------

class TestRetryBudget:

    def test_commit_boundary_limit_3(self):
        queue = RemediationQueue()
        for seq in range(1, 4):
            result = queue.submit(_make_proposal("denial_cb", seq))
            assert result.accepted is True
        # 4th attempt exceeds limit
        result = queue.submit(_make_proposal("denial_cb", 4))
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_RETRY_EXHAUSTED
        assert result.escalated is True

    def test_pre_routing_limit_2(self):
        queue = RemediationQueue()
        for seq in range(1, 3):
            result = queue.submit(_make_proposal(
                "denial_pr", seq,
                bind_point="pre_routing",
                blocked_stage="admissibility_gate_pre_routing",
            ))
            assert result.accepted is True
        result = queue.submit(_make_proposal(
            "denial_pr", 3,
            bind_point="pre_routing",
            blocked_stage="admissibility_gate_pre_routing",
        ))
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_RETRY_EXHAUSTED

    def test_execution_lock_limit_1(self):
        queue = RemediationQueue()
        result = queue.submit(_make_proposal(
            "denial_el", 1,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
        ))
        assert result.accepted is True
        result = queue.submit(_make_proposal(
            "denial_el", 2,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
        ))
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_RETRY_EXHAUSTED

    def test_confirmation_denied_limit_0(self):
        """User explicitly denied — no retries allowed."""
        queue = RemediationQueue()
        result = queue.submit(_make_proposal(
            "denial_cd", 1,
            bind_point="commit_boundary",
            blocked_stage="ask_confirmation_denied",
        ))
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_RETRY_EXHAUSTED


# ---------------------------------------------------------------------------
# Test: identical-state rejection — WQ-157 §3.3
# ---------------------------------------------------------------------------

class TestIdenticalStateRejection:

    def test_duplicate_evidence_rejected(self):
        queue = RemediationQueue()
        proposal = _make_proposal("denial_dup", 1)
        result = queue.submit(proposal)
        assert result.accepted is True

        # Same evidence again with sequence 2
        dup_proposal = _make_proposal(
            "denial_dup", 2,
            proposed_changes=proposal["proposed_changes"],
            new_evidence=proposal["new_evidence"],
        )
        result = queue.submit(dup_proposal)
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_IDENTICAL_STATE

    def test_identical_current_state_rejected(self):
        queue = RemediationQueue()
        current_state = {
            "state": {"last_admissibility_result": "None"},
        }
        proposal = _make_proposal("denial_is", 1)
        # prior_value matches current_state → identical
        result = queue.submit(proposal, current_state=current_state)
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_IDENTICAL_STATE

    def test_changed_state_accepted(self):
        queue = RemediationQueue()
        current_state = {
            "state": {"last_admissibility_result": "evaluated_recently"},
        }
        proposal = _make_proposal("denial_cs", 1)
        # prior_value="None" != current="evaluated_recently" → changed
        result = queue.submit(proposal, current_state=current_state)
        assert result.accepted is True


# ---------------------------------------------------------------------------
# Test: no new evidence
# ---------------------------------------------------------------------------

class TestNoNewEvidence:

    def test_empty_evidence_rejected(self):
        queue = RemediationQueue()
        proposal = _make_proposal("denial_ne", 1, new_evidence=[])
        result = queue.submit(proposal)
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_NO_NEW_EVIDENCE


# ---------------------------------------------------------------------------
# Test: chain closure — WQ-157 §4.4
# ---------------------------------------------------------------------------

class TestChainClosure:

    def test_closed_chain_rejects_all(self):
        queue = RemediationQueue()
        # Exhaust a 1-retry chain
        queue.submit(_make_proposal(
            "denial_cl", 1,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
        ))
        result = queue.submit(_make_proposal(
            "denial_cl", 2,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
        ))
        assert result.accepted is False
        assert result.escalated is True

        # Any further attempt is rejected as chain closed
        result = queue.submit(_make_proposal(
            "denial_cl", 3,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
        ))
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_CHAIN_CLOSED

    def test_closed_chain_appears_in_closed_list(self):
        queue = RemediationQueue()
        queue.submit(_make_proposal(
            "denial_ccl", 1,
            bind_point="commit_boundary",
            blocked_stage="ask_confirmation_denied",
        ))
        closed = queue.get_closed_chains()
        assert len(closed) == 1
        assert closed[0].root_denial_id == "denial_ccl"


# ---------------------------------------------------------------------------
# Test: escalation events — WQ-157 §4.4
# ---------------------------------------------------------------------------

class TestEscalation:

    def test_escalation_event_emitted(self):
        queue = RemediationQueue()
        # Use execution_lock (limit=1): submit 1 ok, 2 exhausts
        queue.submit(_make_proposal(
            "denial_esc", 1,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
        ))
        result = queue.submit(_make_proposal(
            "denial_esc", 2,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
        ))
        assert result.escalated is True
        assert result.escalation_event is not None
        assert result.escalation_event["event_type"] == "admissibility_remediation_exhausted"
        assert result.escalation_event["root_denial_id"] == "denial_esc"

        escalations = queue.get_escalations()
        assert len(escalations) == 1

    def test_escalation_contains_full_chain(self):
        queue = RemediationQueue()
        queue.submit(_make_proposal(
            "denial_fc", 1,
            bind_point="pre_routing",
            blocked_stage="admissibility_gate_pre_routing",
            remediation_id="rem_001",
        ))
        queue.submit(_make_proposal(
            "denial_fc", 2,
            bind_point="pre_routing",
            blocked_stage="admissibility_gate_pre_routing",
            remediation_id="rem_002",
        ))
        result = queue.submit(_make_proposal(
            "denial_fc", 3,
            bind_point="pre_routing",
            blocked_stage="admissibility_gate_pre_routing",
            remediation_id="rem_003",
        ))
        event = result.escalation_event
        assert "denial_fc" in event["denial_chain"]
        assert "rem_001" in event["remediation_chain"]
        assert "rem_002" in event["remediation_chain"]


# ---------------------------------------------------------------------------
# Test: failure aggregation
# ---------------------------------------------------------------------------

class TestAggregation:

    def test_aggregates_group_by_type(self):
        queue = RemediationQueue()
        # Two separate chains with same failure type
        queue.submit(_make_proposal("denial_a1", 1))
        queue.submit(_make_proposal("denial_a2", 1))

        aggs = queue.get_aggregates()
        key = "commit_boundary/admissibility_gate_commit_boundary/state_unevaluated"
        assert key in aggs
        assert aggs[key].count == 2

    def test_different_types_separate_aggregates(self):
        queue = RemediationQueue()
        queue.submit(_make_proposal("denial_d1", 1))
        queue.submit(_make_proposal(
            "denial_d2", 1,
            bind_point="pre_routing",
            blocked_stage="execution_lock",
            denial_reason="authority_violation",
        ))
        aggs = queue.get_aggregates()
        assert len(aggs) == 2


# ---------------------------------------------------------------------------
# Test: sequence mismatch
# ---------------------------------------------------------------------------

class TestSequenceMismatch:

    def test_skipping_sequence_rejected(self):
        queue = RemediationQueue()
        queue.submit(_make_proposal("denial_sm", 1))
        # Skip to 3 — should expect 2
        result = queue.submit(_make_proposal("denial_sm", 3))
        assert result.accepted is False
        assert result.rejection_reason == REJECTED_SEQUENCE_MISMATCH


# ---------------------------------------------------------------------------
# Test: denial chain linking
# ---------------------------------------------------------------------------

class TestDenialChainLinking:

    def test_register_subsequent_denial(self):
        queue = RemediationQueue()
        queue.submit(_make_proposal("denial_link", 1))
        queue.register_denial(
            {"denial_id": "denial_link_2"},
            parent_denial_id="denial_link",
        )
        chain = queue.get_chain("denial_link_2")
        assert chain is not None
        assert chain.root_denial_id == "denial_link"
        assert "denial_link_2" in chain.denial_ids


# ---------------------------------------------------------------------------
# Test: query interface
# ---------------------------------------------------------------------------

class TestQueryInterface:

    def test_get_retry_budget(self):
        queue = RemediationQueue()
        queue.submit(_make_proposal("denial_rb", 1))
        budget = queue.get_retry_budget("denial_rb")
        assert budget is not None
        assert budget["max_retries"] == 3
        assert budget["used"] == 1
        assert budget["remaining"] == 2
        assert budget["closed"] == 0

    def test_get_chain_returns_none_for_unknown(self):
        queue = RemediationQueue()
        assert queue.get_chain("nonexistent") is None

    def test_get_retry_budget_returns_none_for_unknown(self):
        queue = RemediationQueue()
        assert queue.get_retry_budget("nonexistent") is None


# ---------------------------------------------------------------------------
# Test: no infinite retry — the core invariant
# ---------------------------------------------------------------------------

class TestNoInfiniteRetry:

    def test_cannot_retry_beyond_limit_any_type(self):
        """Exhaustively verify that every known denial type is bounded."""
        from src.protocols.runtime.remediation.queue_governance import RETRY_LIMITS
        for (bp, bs), limit in RETRY_LIMITS.items():
            queue = RemediationQueue()
            denial_id = f"denial_{bp}_{bs}"
            for seq in range(1, limit + 2):
                result = queue.submit(_make_proposal(
                    denial_id, seq,
                    bind_point=bp,
                    blocked_stage=bs,
                ))
                if seq <= limit:
                    assert result.accepted is True, (
                        f"retry {seq} should be accepted for {bp}/{bs} (limit={limit})"
                    )
                else:
                    assert result.accepted is False, (
                        f"retry {seq} should be rejected for {bp}/{bs} (limit={limit})"
                    )
                    assert result.rejection_reason == REJECTED_RETRY_EXHAUSTED

    def test_closed_chain_permanently_blocks(self):
        """After exhaustion, even 100 more attempts are all rejected."""
        queue = RemediationQueue()
        # Exhaust immediately (limit=0)
        queue.submit(_make_proposal(
            "denial_inf", 1,
            bind_point="commit_boundary",
            blocked_stage="ask_confirmation_denied",
        ))
        for attempt in range(2, 102):
            result = queue.submit(_make_proposal(
                "denial_inf", attempt,
                bind_point="commit_boundary",
                blocked_stage="ask_confirmation_denied",
            ))
            assert result.accepted is False
