"""
Tests for WQ-UNI-188 — Shadow Graduation Workflow
=================================================

Verifies:
  1. GraduatedControls.transition_to_candidate() — eligibility check
  2. GraduatedControls.graduate() — explicit PS sign-off
  3. GraduatedControls.retire() — removal from active governance
  4. GraduatedControls.force_retire() — max duration auto-retirement
  5. T1 controls cannot graduate to enforced
  6. Transition events emitted to ImmutableEventLog
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
    EnforcementMode,
    ShadowControlRegistry,
    ShadowControlEntry,
    GraduationEligibility,
)
from src.protocols.runtime.compliance.invariant.shadow_graduation import (
    GraduatedControls,
    LifecycleState,
    is_t1_control,
    can_graduate_to_enforced,
    OBEXGATE_MIN_SHADOW_DAYS,
    OBEXGATE_MAX_SHADOW_DURATION_DAYS,
    OBEXGATE_MIN_ALLOW_RATE,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _days_ago(days: float) -> str:
    """Return ISO timestamp N days in the past."""
    delta = timedelta(days=days)
    past = datetime.now(tz=timezone.utc) - delta
    return past.isoformat()


def _make_mock_event_log():
    """Create a mock ImmutableEventLog that tracks appended events."""
    mock = MagicMock()
    mock_events = []

    def mock_append_event(
        trace_id,
        turn_number,
        sequence,
        event_type,
        payload,
        *,
        region="",
        jurisdiction="",
        ai_system_id,
        event_id=None,
    ):
        mock_events.append({
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
            "event_type": event_type,
            "payload": payload,
            "event_id": event_id,
            "ai_system_id": ai_system_id,
        })
        return event_id or str(uuid.uuid4())

    mock.append_event.side_effect = mock_append_event
    mock._events = mock_events
    return mock


# ---------------------------------------------------------------------------
# GraduatedControls — transition_to_candidate
# ---------------------------------------------------------------------------

class TestTransitionToCandidate:
    def test_transitions_to_candidate_when_eligible(self):
        """transition_to_candidate succeeds when eligibility criteria are met."""
        registry = ShadowControlRegistry()
        # Set up a control with enough time and good FPR
        old_time = _days_ago(OBEXGATE_MIN_SHADOW_DAYS + 1)
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=old_time,
            last_evaluated_at=_now_iso(),
            would_block_count=2,
            would_allow_count=8,  # 80% allow rate
            graduation_deadline=(_now_iso()),
        )

        event_log = _make_mock_event_log()
        gc = GraduatedControls(shadow_registry=registry, event_log=event_log)

        gc.transition_to_candidate("UCL-003", reason="Acceptable FPR after evaluation period")

        # Verify transition event was emitted
        assert len(event_log._events) == 1
        event = event_log._events[0]
        assert event["event_type"] == "shadow_mode_transition"
        assert event["payload"]["control_id"] == "UCL-003"
        assert event["payload"]["from_mode"] == "shadow"
        assert event["payload"]["to_mode"] == "candidate"
        assert event["payload"]["trigger"] == "candidate"

    def test_transition_to_candidate_fails_when_not_eligible(self):
        """transition_to_candidate raises ValueError when criteria not met."""
        registry = ShadowControlRegistry()
        # Set up a control with NOT enough time
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=_now_iso(),  # Just now — not enough time
            last_evaluated_at=_now_iso(),
            would_block_count=0,
            would_allow_count=10,
            graduation_deadline=(_now_iso()),
        )

        event_log = _make_mock_event_log()
        gc = GraduatedControls(shadow_registry=registry, event_log=event_log)

        with pytest.raises(ValueError, match="not eligible"):
            gc.transition_to_candidate("UCL-003", reason="Too soon")

    def test_transition_to_candidate_fails_when_not_shadow(self):
        """transition_to_candidate raises ValueError when control not in shadow."""
        registry = ShadowControlRegistry()
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.ENFORCED,
            shadow_started_at=_now_iso(),
            last_evaluated_at=_now_iso(),
            would_block_count=0,
            would_allow_count=0,
            graduation_deadline=(_now_iso()),
        )

        event_log = _make_mock_event_log()
        gc = GraduatedControls(shadow_registry=registry, event_log=event_log)

        with pytest.raises(ValueError, match="not.*shadow"):
            gc.transition_to_candidate("UCL-003", reason="Not in shadow")


# ---------------------------------------------------------------------------
# GraduatedControls — graduate
# ---------------------------------------------------------------------------

class TestGraduate:
    def test_graduate_emits_transition_event(self):
        """graduate() emits a shadow_mode_transition event with trigger=graduated."""
        registry = ShadowControlRegistry()
        old_time = _days_ago(OBEXGATE_MIN_SHADOW_DAYS + 1)
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=old_time,
            last_evaluated_at=_now_iso(),
            would_block_count=2,
            would_allow_count=8,
            graduation_deadline=(_now_iso()),
        )

        event_log = _make_mock_event_log()
        gc = GraduatedControls(shadow_registry=registry, event_log=event_log)

        gc.graduate("UCL-003", approved_by="product-steward", reason="Acceptable risk")

        # Verify transition event was emitted
        assert len(event_log._events) == 1
        event = event_log._events[0]
        assert event["event_type"] == "shadow_mode_transition"
        assert event["payload"]["control_id"] == "UCL-003"
        assert event["payload"]["from_mode"] == "shadow"
        assert event["payload"]["to_mode"] == "enforced"
        assert event["payload"]["trigger"] == "graduated"
        assert event["payload"]["graduated_by"] == "product-steward"

        # Verify registry was updated to ENFORCED
        assert registry.get_mode("UCL-003") == EnforcementMode.ENFORCED


# ---------------------------------------------------------------------------
# GraduatedControls — retire
# ---------------------------------------------------------------------------

class TestRetire:
    def test_retire_emits_transition_event(self):
        """retire() emits a shadow_mode_transition event with trigger=retired."""
        registry = ShadowControlRegistry()
        old_time = _days_ago(OBEXGATE_MIN_SHADOW_DAYS + 1)
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=old_time,
            last_evaluated_at=_now_iso(),
            would_block_count=5,
            would_allow_count=5,  # 50% FPR — not good enough
            graduation_deadline=(_now_iso()),
        )

        event_log = _make_mock_event_log()
        gc = GraduatedControls(shadow_registry=registry, event_log=event_log)

        gc.retire("UCL-003", approved_by="product-steward", reason="Too many false positives")

        # Verify transition event was emitted
        assert len(event_log._events) == 1
        event = event_log._events[0]
        assert event["event_type"] == "shadow_mode_transition"
        assert event["payload"]["control_id"] == "UCL-003"
        assert event["payload"]["trigger"] == "retired"
        assert event["payload"]["graduated_by"] == "product-steward"


# ---------------------------------------------------------------------------
# GraduatedControls — force_retire
# ---------------------------------------------------------------------------

class TestForceRetire:
    def test_force_retire_emits_transition_event(self):
        """force_retire() emits a shadow_mode_transition event with trigger=forced."""
        registry = ShadowControlRegistry()
        # Shadow started more than max duration ago
        old_time = _days_ago(OBEXGATE_MAX_SHADOW_DURATION_DAYS + 1)
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=old_time,
            last_evaluated_at=_now_iso(),
            would_block_count=3,
            would_allow_count=7,
            graduation_deadline=(_now_iso()),
        )

        event_log = _make_mock_event_log()
        gc = GraduatedControls(shadow_registry=registry, event_log=event_log)

        gc.force_retire("UCL-003", reason="Max shadow duration exceeded")

        # Verify transition event was emitted
        assert len(event_log._events) == 1
        event = event_log._events[0]
        assert event["event_type"] == "shadow_mode_transition"
        assert event["payload"]["control_id"] == "UCL-003"
        assert event["payload"]["trigger"] == "forced"
        assert event["payload"]["graduated_by"] is None  # System-initiated


# ---------------------------------------------------------------------------
# GraduatedControls — get_candidates
# ---------------------------------------------------------------------------

class TestGetCandidates:
    def test_get_candidates_returns_transitioned_controls(self):
        """get_candidates returns controls in candidate state."""
        registry = ShadowControlRegistry()
        old_time = _days_ago(OBEXGATE_MIN_SHADOW_DAYS + 1)
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=old_time,
            last_evaluated_at=_now_iso(),
            would_block_count=2,
            would_allow_count=8,
            graduation_deadline=(_now_iso()),
        )
        registry._entries["UCL-004"] = ShadowControlEntry(
            control_id="UCL-004",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=old_time,
            last_evaluated_at=_now_iso(),
            would_block_count=1,
            would_allow_count=9,
            graduation_deadline=(_now_iso()),
        )

        gc = GraduatedControls(shadow_registry=registry)

        gc.transition_to_candidate("UCL-003", reason="Test candidate 1")
        gc.transition_to_candidate("UCL-004", reason="Test candidate 2")

        candidates = gc.get_candidates()
        assert "UCL-003" in candidates
        assert "UCL-004" in candidates


# ---------------------------------------------------------------------------
# T1 controls — cannot graduate
# ---------------------------------------------------------------------------

class TestT1ControlsCannotGraduate:
    def test_t1_control_cannot_graduate(self):
        """T1 controls (never-exceptionable) cannot graduate to enforced."""
        # UCL-001 is T1
        assert can_graduate_to_enforced("UCL-001") is False
        assert can_graduate_to_enforced("UCL-002") is False
        assert can_graduate_to_enforced("UCL-006") is False
        assert can_graduate_to_enforced("UCL-011") is False
        assert can_graduate_to_enforced("UCL-012") is False
        assert can_graduate_to_enforced("UCL-013") is False
        assert can_graduate_to_enforced("UCL-014") is False
        assert can_graduate_to_enforced("UCL-018") is False
        assert can_graduate_to_enforced("UCL-019") is False
        assert can_graduate_to_enforced("UCL-020") is False

    def test_t2_t3_controls_can_graduate(self):
        """T2 and T3 controls can graduate to enforced."""
        assert can_graduate_to_enforced("UCL-003") is True
        assert can_graduate_to_enforced("UCL-004") is True
        assert can_graduate_to_enforced("UCL-005") is True
        assert can_graduate_to_enforced("UCL-007") is True
        assert can_graduate_to_enforced("UCL-008") is True
        assert can_graduate_to_enforced("UCL-009") is True  # T3
        assert can_graduate_to_enforced("UCL-010") is True
        assert can_graduate_to_enforced("UCL-015") is True
        assert can_graduate_to_enforced("UCL-016") is True
        assert can_graduate_to_enforced("UCL-017") is True


# ---------------------------------------------------------------------------
# Configuration constants
# ---------------------------------------------------------------------------

class TestGraduationConfiguration:
    def test_default_min_shadow_days(self):
        """OBEXGATE_MIN_SHADOW_DAYS defaults to 7."""
        assert OBEXGATE_MIN_SHADOW_DAYS == 7.0

    def test_default_max_shadow_duration_days(self):
        """OBEXGATE_MAX_SHADOW_DURATION_DAYS defaults to 30."""
        assert OBEXGATE_MAX_SHADOW_DURATION_DAYS == 30

    def test_default_min_allow_rate(self):
        """OBEXGATE_MIN_ALLOW_RATE defaults to 0.80."""
        assert OBEXGATE_MIN_ALLOW_RATE == 0.80
