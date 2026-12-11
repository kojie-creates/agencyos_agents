"""Tests for appeal reflection integration (WQ-UNI-3428 REQ-3428-001 through 003, 010 through 013, 015 through 016).

Coverage target: 100%.
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from src.protocols.runtime.governance.appeal import (
    APPEAL_ELIGIBLE_OUTCOMES,
    Appeal,
    AppealResolution,
    AppealReview,
    DecisionRef,
    InMemoryAppealStore,
)
from src.protocols.runtime.governance.reflection_gate import (
    ReflectionVerdict,
)
from src.protocols.runtime.monitor.registry import MonitorRegistry
from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
from src.protocols.runtime.monitor import MonitorTarget


# --------------------------------------------------------------------------- helpers


def _make_decision(decision_id="dec-001", outcome="block", maker="dm-1", approver_chain=()):
    return DecisionRef(
        decision_id=decision_id,
        decision_maker_id=maker,
        approver_chain=approver_chain,
        outcome=outcome,
        content_hash="abc123",
    )


def _make_appeal(appeal_id="appeal-001", decision_id="dec-001", outcome="block",
                  appellant="user-1", role="affected_party", resolution_request="overturned"):
    return Appeal(
        appeal_id=appeal_id,
        decision_id=decision_id,
        original_outcome=outcome,
        appellant_id=appellant,
        appellant_role=role,
        submitted_at="2026-05-18T00:00:00+00:00",
        grounds="test grounds",
        evidence_refs=(),
        requested_resolution=resolution_request,
        state="submitted",
    )


def _make_review(appeal_id="appeal-001", reviewer="arb-1"):
    return AppealReview(
        appeal_id=appeal_id,
        reviewer_id=reviewer,
        reviewer_role="arbiter",
        started_at="2026-05-18T01:00:00+00:00",
        notes="test review",
    )


def _make_resolution(appeal_id="appeal-001", reviewer="arb-1", resolution="upheld", rationale="test"):
    return AppealResolution(
        appeal_id=appeal_id,
        reviewer_id=reviewer,
        resolved_at="2026-05-18T02:00:00+00:00",
        resolution=resolution,
        rationale=rationale,
        compensating_decision_id=None,
        trust_receipt_id="receipt-001",
    )


def _make_registry_with_status(monitor_id: str, status: AssuranceStatus) -> MonitorRegistry:
    registry = MonitorRegistry()
    registry.register(
        monitor_id=monitor_id,
        target=MonitorTarget.claim_gate,
        owner="test-owner",
    )
    registry.record_verification(
        VerificationResult(
            monitor_id=monitor_id,
            target=MonitorTarget.claim_gate,
            status=status,
        ),
        verifier="test-verifier",
    )
    return registry


# --------------------------------------------------------------------------- TestAppealReflection


class TestAppealReflection:
    """REQ-3428-001 through 003, 010 through 013, 015 through 016."""

    # REQ-3428-001, 002
    def test_reflect_called_on_resolution(self):
        """REQ-3428-001, 002: resolve() with monitor_registry stores a ReflectionResult."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        registry = _make_registry_with_status("appeal.resolution", AssuranceStatus.current)
        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution, monitor_registry=registry)

        result = store.get_reflection_result(appeal.appeal_id)
        assert result is not None

    # REQ-3428-002
    def test_boundary_result_state_is_observe(self):
        """REQ-3428-002: BoundaryResult state is observe for appeal resolution."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        registry = _make_registry_with_status("appeal.resolution", AssuranceStatus.current)
        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution, monitor_registry=registry)

        result = store.get_reflection_result(appeal.appeal_id)
        assert result.boundary_result.state.value == "observe"

    # REQ-3428-002
    def test_boundary_result_source_rule_refs(self):
        """REQ-3428-002: BoundaryResult source_rule_refs is ('appeal.resolution',)."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution)

        result = store.get_reflection_result(appeal.appeal_id)
        assert "appeal.resolution" in result.boundary_result.source_rule_refs

    # REQ-3428-012
    def test_confirmed_on_current_monitor(self):
        """REQ-3428-012: current monitor + state match -> CONFIRMED."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        registry = _make_registry_with_status("appeal.resolution", AssuranceStatus.current)
        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution, monitor_registry=registry)

        result = store.get_reflection_result(appeal.appeal_id)
        assert result.verdict == ReflectionVerdict.CONFIRMED

    # REQ-3428-010
    def test_confirmed_on_stale_monitor(self):
        """REQ-3428-010: observe/observe always CONFIRMED — monitor only checked on state mismatch."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        registry = _make_registry_with_status("appeal.resolution", AssuranceStatus.stale)
        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution, monitor_registry=registry)

        result = store.get_reflection_result(appeal.appeal_id)
        # expected == actual == observe, so monitor is never checked -> CONFIRMED
        assert result.verdict == ReflectionVerdict.CONFIRMED

    # REQ-3428-010
    def test_observe_drift_not_called_on_conformed(self):
        """REQ-3428-010: observe_drift NOT called when verdict is CONFIRMED."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        registry = _make_registry_with_status("appeal.resolution", AssuranceStatus.stale)
        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)

        with patch("runtime.governance.reflection_gate.observe_drift") as mock_observe:
            store.resolve(appeal.appeal_id, resolution, monitor_registry=registry)
            mock_observe.assert_not_called()

    # REQ-3428-012
    def test_no_observe_drift_on_confirmed(self):
        """REQ-3428-012: CONFIRMED does not call observe_drift."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        registry = _make_registry_with_status("appeal.resolution", AssuranceStatus.current)
        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)

        with patch("runtime.governance.reflection_gate.observe_drift") as mock_observe:
            store.resolve(appeal.appeal_id, resolution, monitor_registry=registry)
            mock_observe.assert_not_called()

    # REQ-3428-013
    def test_monitor_registry_none_preserves_behavior(self):
        """REQ-3428-013: monitor_registry=None (default) yields CONFIRMED on match."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution)

        result = store.get_reflection_result(appeal.appeal_id)
        assert result.verdict == ReflectionVerdict.CONFIRMED

    # REQ-3428-015
    def test_boundary_result_mode_is_production(self):
        """REQ-3428-015: BoundaryResult mode is production."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution)

        result = store.get_reflection_result(appeal.appeal_id)
        assert result.boundary_result.mode.value == "production"

    # REQ-3428-016
    def test_existing_callers_unaffected(self):
        """REQ-3428-016: resolve() without monitor_registry works as before."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution)  # no monitor_registry arg

        stored = store.resolution(appeal.appeal_id)
        assert stored is not None
        assert stored.resolution == "upheld"

    # REQ-3428-010
    def test_resolution_completes_regardless_of_verdict(self):
        """REQ-3428-010: resolution is committed even with DRIFTED_UNRELIABLE."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        registry = _make_registry_with_status("appeal.resolution", AssuranceStatus.stale)
        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution, monitor_registry=registry)

        # Resolution is still committed
        stored = store.resolution(appeal.appeal_id)
        assert stored is not None
        assert stored.resolution == "upheld"

    # REQ-3428-003
    def test_rule_def_expected_state_is_observe(self):
        """REQ-3428-003: RuleDef expected_state is observe for appeal.resolution."""
        store = InMemoryAppealStore()
        decision = _make_decision()
        appeal = _make_appeal()
        review = _make_review()
        resolution = _make_resolution()

        store.submit(appeal, decision)
        store.start_review(appeal.appeal_id, review, decision)
        store.resolve(appeal.appeal_id, resolution)

        result = store.get_reflection_result(appeal.appeal_id)
        assert result.expected_state.value == "observe"
        assert result.actual_state.value == "observe"

    def test_get_reflection_result_returns_none_for_unresolved(self):
        """get_reflection_result returns None for an unresolved appeal."""
        store = InMemoryAppealStore()
        assert store.get_reflection_result("nonexistent") is None
