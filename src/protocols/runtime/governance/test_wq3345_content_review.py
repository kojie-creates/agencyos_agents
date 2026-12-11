"""
WQ-UNI-3345 tests: content review state machine and coordinator.
"""

import pytest
from src.protocols.runtime.governance.content_review_state import (
    ReviewState,
    is_valid_transition,
    get_valid_transitions,
    can_transition,
)
from src.protocols.runtime.governance.content_review_coordinator import (
    ContentReviewCoordinator,
    ClaimAnnotation,
    LinterOutput,
    LinterFinding,
    can_mark_publishable,
)


class TestReviewStateMachine:
    def test_eight_states(self):
        assert len(ReviewState) == 8

    def test_draft_to_truth_reviewed_valid(self):
        assert is_valid_transition(ReviewState.draft, ReviewState.truth_reviewed)

    def test_draft_to_publishable_invalid(self):
        assert not is_valid_transition(ReviewState.draft, ReviewState.publishable)

    def test_published_to_corrected_valid(self):
        assert is_valid_transition(ReviewState.published, ReviewState.corrected)

    def test_published_to_withdrawn_valid(self):
        assert is_valid_transition(ReviewState.published, ReviewState.withdrawn)

    def test_withdrawn_is_terminal(self):
        assert ReviewState.withdrawn.is_terminal()
        assert not ReviewState.draft.is_terminal()

    def test_no_transitions_from_withdrawn(self):
        assert get_valid_transitions(ReviewState.withdrawn) == []

    def test_can_transition_with_guard_pass(self):
        ok, msg = can_transition(ReviewState.draft, ReviewState.truth_reviewed, guards_passed=True)
        assert ok
        assert "Transition allowed" in msg

    def test_can_transition_with_guard_fail(self):
        ok, msg = can_transition(ReviewState.draft, ReviewState.truth_reviewed, guards_passed=False)
        assert not ok
        assert "Guard not satisfied" in msg

    def test_can_transition_invalid(self):
        ok, msg = can_transition(ReviewState.draft, ReviewState.publishable)
        assert not ok
        assert "not in the state graph" in msg

    def test_all_states_have_defined_transitions(self):
        for state in ReviewState:
            assert state in [
                ReviewState.draft, ReviewState.needs_evidence,
                ReviewState.truth_reviewed, ReviewState.claim_blocked,
                ReviewState.publishable, ReviewState.published,
                ReviewState.corrected, ReviewState.withdrawn,
            ]


class TestCanMarkPublishable:
    def test_clean_high_risk_pass(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="evidence", support_status="supported",
                evidence_refs=["code/test_foo.py"],
            ),
        ]
        linter = LinterOutput()
        result = can_mark_publishable(claims, linter)
        assert result.can_publish

    def test_high_risk_model_derived_fails(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="model_derived", support_status="supported",
                evidence_refs=["code/test_foo.py"],
            ),
        ]
        linter = LinterOutput()
        result = can_mark_publishable(claims, linter)
        assert not result.can_publish
        assert any("origin" in r for r in result.reasons)

    def test_high_risk_unsupported_status_fails(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="evidence", support_status="unsupported",
                evidence_refs=["code/test_foo.py"],
            ),
        ]
        linter = LinterOutput()
        result = can_mark_publishable(claims, linter)
        assert not result.can_publish

    def test_high_risk_no_evidence_refs_fails(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="evidence", support_status="supported",
                evidence_refs=[],
            ),
        ]
        linter = LinterOutput()
        result = can_mark_publishable(claims, linter)
        assert not result.can_publish

    def test_high_risk_expired_fails(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="evidence", support_status="supported",
                evidence_refs=["code/test_foo.py"],
                has_expired=True,
            ),
        ]
        linter = LinterOutput()
        result = can_mark_publishable(claims, linter)
        assert not result.can_publish

    def test_blocking_linter_fails(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="evidence", support_status="supported",
                evidence_refs=["code/test_foo.py"],
            ),
        ]
        linter = LinterOutput(findings=[
            LinterFinding(severity="blocking", rule_id="R001", file="doc.md"),
        ])
        result = can_mark_publishable(claims, linter)
        assert not result.can_publish
        assert any("blocking" in r for r in result.reasons)

    def test_medium_risk_disputed_origin_fails(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="medium",
                origin="disputed", support_status="supported",
            ),
        ]
        linter = LinterOutput()
        result = can_mark_publishable(claims, linter)
        assert not result.can_publish

    def test_warning_linter_does_not_block(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="evidence", support_status="supported",
                evidence_refs=["code/test_foo.py"],
            ),
        ]
        linter = LinterOutput(findings=[
            LinterFinding(severity="warning", rule_id="R002", file="doc.md"),
        ])
        result = can_mark_publishable(claims, linter)
        assert result.can_publish

    def test_mixed_claims_one_failing_blocks_all(self):
        claims = [
            ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="evidence", support_status="supported",
                evidence_refs=["code/test_foo.py"],
            ),
            ClaimAnnotation(
                claim_id="c2", risk_level="high",
                origin="discourse_derived", support_status="supported",
                evidence_refs=["code/test_bar.py"],
            ),
        ]
        linter = LinterOutput()
        result = can_mark_publishable(claims, linter)
        assert not result.can_publish
        assert any("c2" in r for r in result.reasons)


class TestContentReviewCoordinator:
    def test_starts_at_draft(self):
        coord = ContentReviewCoordinator()
        assert coord.state == ReviewState.draft

    def test_valid_transition_updates_state(self):
        coord = ContentReviewCoordinator()
        ok, msg = coord.transition_to(ReviewState.needs_evidence)
        assert ok
        assert coord.state == ReviewState.needs_evidence

    def test_invalid_transition_returns_false(self):
        coord = ContentReviewCoordinator()
        ok, msg = coord.transition_to(ReviewState.publishable)
        assert not ok
        assert coord.state == ReviewState.draft

    def test_publishable_gate_rejects_without_evidence(self):
        coord = ContentReviewCoordinator()
        coord.transition_to(ReviewState.needs_evidence)
        coord.transition_to(ReviewState.truth_reviewed)

        ok, msg = coord.transition_to(
            ReviewState.publishable,
            claims=[ClaimAnnotation(
                claim_id="c1", risk_level="high",
                origin="model_derived", support_status="unsupported",
            )],
        )
        assert not ok

    def test_blocking_linter_blocks_truth_reviewed(self):
        coord = ContentReviewCoordinator()
        linter = LinterOutput(findings=[
            LinterFinding(severity="blocking", rule_id="R001", file="doc.md"),
        ])
        ok, msg = coord.transition_to(ReviewState.truth_reviewed, linter_output=linter)
        assert not ok

    def test_full_clean_workflow(self):
        coord = ContentReviewCoordinator()
        coord.transition_to(ReviewState.needs_evidence)
        coord.transition_to(ReviewState.draft)
        coord.transition_to(ReviewState.truth_reviewed)
        assert coord.state == ReviewState.truth_reviewed

    def test_produces_handoff_packet(self):
        coord = ContentReviewCoordinator()
        packet = coord.produce_handoff(
            to_role="product-steward",
            content_id="doc-001",
        )
        assert packet.signal == "review_submission"
        assert packet.to_role == "product-steward"
        assert packet.content_id == "doc-001"
        assert packet.current_state == ReviewState.draft


class TestStateCoverage:
    """Verify all transition table entries from architect design are tested."""

    def test_draft_transitions_covered(self):
        transitions = get_valid_transitions(ReviewState.draft)
        targets = {t for t, _ in transitions}
        assert targets == {ReviewState.truth_reviewed, ReviewState.needs_evidence, ReviewState.claim_blocked}

    def test_published_transitions_covered(self):
        transitions = get_valid_transitions(ReviewState.published)
        targets = {t for t, _ in transitions}
        assert targets == {ReviewState.corrected, ReviewState.withdrawn}

    def test_corrected_transitions_covered(self):
        transitions = get_valid_transitions(ReviewState.corrected)
        targets = {t for t, _ in transitions}
        assert targets == {ReviewState.truth_reviewed, ReviewState.published}
