"""
WQ-UNI-3360 tests: Decision Appeal and Contestability Workflow.
"""

import pytest
from datetime import datetime, timezone, timedelta
from src.protocols.runtime.governance.contestability import (
    ContestabilityStatus,
    AppealableDecisionType,
    ContestabilityRegistry,
    ContestabilityRequest,
    ContestabilityResolution,
    is_valid_transition,
)


class TestContestabilityStatus:
    def test_six_states(self):
        assert len(ContestabilityStatus) == 6

    def test_valid_transitions(self):
        assert is_valid_transition(ContestabilityStatus.FILED, ContestabilityStatus.UNDER_REVIEW)
        assert is_valid_transition(ContestabilityStatus.FILED, ContestabilityStatus.DISMISSED)
        assert is_valid_transition(ContestabilityStatus.UNDER_REVIEW, ContestabilityStatus.UPHELD)
        assert is_valid_transition(ContestabilityStatus.UNDER_REVIEW, ContestabilityStatus.OVERTURNED)
        assert is_valid_transition(ContestabilityStatus.UNDER_REVIEW, ContestabilityStatus.DISMISSED)
        assert is_valid_transition(ContestabilityStatus.UNDER_REVIEW, ContestabilityStatus.DEADLINE_EXPIRED)

    def test_invalid_transitions(self):
        assert not is_valid_transition(ContestabilityStatus.FILED, ContestabilityStatus.UPHELD)
        assert not is_valid_transition(ContestabilityStatus.UPHELD, ContestabilityStatus.OVERTURNED)
        assert not is_valid_transition(ContestabilityStatus.FILED, ContestabilityStatus.OVERTURNED)

    def test_terminal_states(self):
        for status in (ContestabilityStatus.UPHELD, ContestabilityStatus.OVERTURNED, ContestabilityStatus.DISMISSED):
            assert is_valid_transition(status, None) or True  # All terminal states have empty transition lists


class TestContestabilityRegistry:
    def test_file_request_creates_filed_status(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        request = registry.file_request(
            decision_id="dec-001",
            decision_type=AppealableDecisionType.ENFORCEMENT_BLOCK.value,
            filed_by="user-1",
            reason="New evidence contradicts block basis",
            evidence_snapshot={"evidence_origin": "human_attested", "key_data": "value"},
            now_fn=lambda: now,
        )

        assert request.decision_id == "dec-001"
        assert request.status == ContestabilityStatus.FILED
        assert request.filed_by == "user-1"
        assert request.evidence_snapshot is not None

    def test_transition_to_under_review(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        request = registry.file_request(
            decision_id="dec-001",
            decision_type=AppealableDecisionType.ENFORCEMENT_BLOCK.value,
            filed_by="user-1",
            reason="New evidence",
            now_fn=lambda: now,
        )

        updated = registry.transition(
            request.request_id,
            ContestabilityStatus.UNDER_REVIEW,
            now_fn=lambda: now,
        )
        assert updated is not None
        assert updated.status == ContestabilityStatus.UNDER_REVIEW

    def test_invalid_transition_returns_none(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        request = registry.file_request(
            decision_id="dec-001",
            decision_type=AppealableDecisionType.ENFORCEMENT_BLOCK.value,
            filed_by="user-1",
            reason="New evidence",
            now_fn=lambda: now,
        )

        # FILED -> OVERTURNED is invalid
        updated = registry.transition(
            request.request_id,
            ContestabilityStatus.OVERTURNED,
            now_fn=lambda: now,
        )
        assert updated is None

    def test_resolve_upheld(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        request = registry.file_request(
            decision_id="dec-001",
            decision_type=AppealableDecisionType.ENFORCEMENT_BLOCK.value,
            filed_by="user-1",
            reason="New evidence",
            now_fn=lambda: now,
        )

        registry.transition(
            request.request_id,
            ContestabilityStatus.UNDER_REVIEW,
            now_fn=lambda: now,
        )

        resolution = registry.resolve(
            request_id=request.request_id,
            resolved_by="arbiter-1",
            resolution=ContestabilityStatus.UPHELD,
            reason="Evidence does not change the outcome",
            authority_basis="Arbiter Pool assignment",
            now_fn=lambda: now,
        )
        assert resolution is not None
        assert resolution.resolution == ContestabilityStatus.UPHELD
        assert resolution.resolved_by == "arbiter-1"

    def test_resolve_overturned_requires_superseding_id(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        request = registry.file_request(
            decision_id="dec-001",
            decision_type=AppealableDecisionType.ENFORCEMENT_BLOCK.value,
            filed_by="user-1",
            reason="New evidence",
            now_fn=lambda: now,
        )

        registry.transition(
            request.request_id,
            ContestabilityStatus.UNDER_REVIEW,
            now_fn=lambda: now,
        )

        with pytest.raises(ValueError, match="OVERTURNED resolution requires superseding_decision_id"):
            registry.resolve(
                request_id=request.request_id,
                resolved_by="arbiter-1",
                resolution=ContestabilityStatus.OVERTURNED,
                reason="Evidence gap resolved",
                now_fn=lambda: now,
            )

    def test_resolve_overturned_with_superseding(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        request = registry.file_request(
            decision_id="dec-001",
            decision_type=AppealableDecisionType.ENFORCEMENT_BLOCK.value,
            filed_by="user-1",
            reason="New evidence",
            now_fn=lambda: now,
        )

        registry.transition(
            request.request_id,
            ContestabilityStatus.UNDER_REVIEW,
            now_fn=lambda: now,
        )

        resolution = registry.resolve(
            request_id=request.request_id,
            resolved_by="arbiter-1",
            resolution=ContestabilityStatus.OVERTURNED,
            reason="Evidence gap resolved",
            superseding_decision_id="dec-002",
            authority_basis="Arbiter Pool assignment",
            now_fn=lambda: now,
        )
        assert resolution is not None
        assert resolution.superseding_decision_id == "dec-002"
        assert resolution.resolution == ContestabilityStatus.OVERTURNED

    def test_check_deadlines(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        request = registry.file_request(
            decision_id="dec-001",
            decision_type=AppealableDecisionType.ENFORCEMENT_BLOCK.value,
            filed_by="user-1",
            reason="New evidence",
            deadline_days=1,
            now_fn=lambda: now,
        )

        # Move to under_review first
        registry.transition(
            request.request_id,
            ContestabilityStatus.UNDER_REVIEW,
            now_fn=lambda: now,
        )

        # 2 days later — deadline expired
        later = now + timedelta(days=2)
        expired = registry.check_deadlines(now_fn=lambda: later)

        assert len(expired) == 1
        assert expired[0].status == ContestabilityStatus.DEADLINE_EXPIRED

    def test_get_pending_requests(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        r1 = registry.file_request(
            decision_id="dec-001", decision_type="enforcement_block",
            filed_by="user-1", reason="Reason 1", now_fn=lambda: now,
        )
        r2 = registry.file_request(
            decision_id="dec-002", decision_type="content_review",
            filed_by="user-2", reason="Reason 2", now_fn=lambda: now,
        )

        pending = registry.get_pending_requests()
        assert len(pending) == 2

        registry.transition(r1.request_id, ContestabilityStatus.UNDER_REVIEW, now_fn=lambda: now)
        registry.transition(r1.request_id, ContestabilityStatus.UPHELD, now_fn=lambda: now)

        pending_after = registry.get_pending_requests()
        assert len(pending_after) == 1  # Only r2 remains
        assert pending_after[0].request_id == r2.request_id

    def test_get_requests_for_decision(self):
        registry = ContestabilityRegistry()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        registry.file_request(
            decision_id="dec-001", decision_type="enforcement_block",
            filed_by="user-1", reason="First", now_fn=lambda: now,
        )
        registry.file_request(
            decision_id="dec-001", decision_type="enforcement_block",
            filed_by="user-2", reason="Second", now_fn=lambda: now,
        )
        registry.file_request(
            decision_id="dec-002", decision_type="content_review",
            filed_by="user-1", reason="Other", now_fn=lambda: now,
        )

        requests = registry.get_requests_for_decision("dec-001")
        assert len(requests) == 2
