"""
Tests for WQ-UNI-188 — ShadowControlRegistry
=============================================

Verifies:
  1. get/set mode for per-control enforcement mode
  2. Shadow evaluation recording and counter increment
  3. Telemetry aggregation (would_block_count, would_allow_count, false_positive_rate)
  4. Graduation eligibility logic (time minimum + false-positive rate threshold)
  5. T1 controls cannot graduate to enforced
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone, timedelta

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
    ShadowTelemetry,
    GraduationEligibility,
    OBEXGATE_MIN_SHADOW_DAYS,
    OBEXGATE_MAX_SHADOW_DURATION_DAYS,
    OBEXGATE_MIN_ALLOW_RATE,
)
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import CriticalityTier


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


# ---------------------------------------------------------------------------
# EnforcementMode enum
# ---------------------------------------------------------------------------

class TestEnforcementMode:
    def test_shadow_value(self):
        assert EnforcementMode.SHADOW.value == "shadow"

    def test_enforced_value(self):
        assert EnforcementMode.ENFORCED.value == "enforced"

    def test_is_str_subclass(self):
        """EnforcementMode extends str for JSON serialisation compatibility."""
        assert isinstance(EnforcementMode.SHADOW, str)
        assert isinstance(EnforcementMode.ENFORCED, str)


# ---------------------------------------------------------------------------
# ShadowControlRegistry — mode management
# ---------------------------------------------------------------------------

class TestShadowControlRegistryMode:
    def test_default_mode_is_enforced(self):
        """Controls not in registry default to ENFORCED."""
        registry = ShadowControlRegistry()
        assert registry.get_mode("UCL-003") == EnforcementMode.ENFORCED
        assert registry.get_mode("UCL-999") == EnforcementMode.ENFORCED

    def test_set_mode_to_shadow(self):
        """set_mode can transition a control to SHADOW."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        assert registry.get_mode("UCL-003") == EnforcementMode.SHADOW

    def test_set_mode_to_enforced(self):
        """set_mode can transition a control to ENFORCED."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        registry.set_mode("UCL-003", EnforcementMode.ENFORCED, transitioned_by="test")
        assert registry.get_mode("UCL-003") == EnforcementMode.ENFORCED

    def test_get_entry_returns_shadow_entry(self):
        """get_entry returns the full ShadowControlEntry for shadow controls."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        entry = registry.get_entry("UCL-003")
        assert entry is not None
        assert entry.control_id == "UCL-003"
        assert entry.mode == EnforcementMode.SHADOW
        assert entry.would_block_count == 0
        assert entry.would_allow_count == 0
        assert entry.graduation_deadline != ""

    def test_get_entry_returns_none_for_unregistered(self):
        """get_entry returns None for controls not in registry."""
        registry = ShadowControlRegistry()
        assert registry.get_entry("UCL-999") is None

    def test_get_all_shadow_controls(self):
        """get_all_shadow_controls returns all controls in shadow mode."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        registry.set_mode("UCL-004", EnforcementMode.SHADOW, transitioned_by="test")
        registry.set_mode("UCL-005", EnforcementMode.ENFORCED, transitioned_by="test")
        shadow_controls = registry.get_all_shadow_controls()
        control_ids = {e.control_id for e in shadow_controls}
        assert "UCL-003" in control_ids
        assert "UCL-004" in control_ids
        assert "UCL-005" not in control_ids


# ---------------------------------------------------------------------------
# ShadowControlRegistry — shadow evaluation recording
# ---------------------------------------------------------------------------

class TestShadowEvaluationRecording:
    def test_record_shadow_evaluation_increments_allow_count(self):
        """record_shadow_evaluation increments would_allow_count for ALLOWED."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        registry.record_shadow_evaluation("UCL-003", EnforcementState.ALLOWED)
        entry = registry.get_entry("UCL-003")
        assert entry is not None
        assert entry.would_allow_count == 1
        assert entry.would_block_count == 0

    def test_record_shadow_evaluation_increments_block_count(self):
        """record_shadow_evaluation increments would_block_count for non-ALLOWED."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        registry.record_shadow_evaluation("UCL-003", EnforcementState.BLOCKED_WITH_PATH)
        entry = registry.get_entry("UCL-003")
        assert entry is not None
        assert entry.would_block_count == 1
        assert entry.would_allow_count == 0

    def test_record_shadow_evaluation_creates_entry_on_demand(self):
        """record_shadow_evaluation creates shadow entry if not registered."""
        registry = ShadowControlRegistry()
        registry.record_shadow_evaluation("UCL-003", EnforcementState.ALLOWED)
        entry = registry.get_entry("UCL-003")
        assert entry is not None
        assert entry.mode == EnforcementMode.SHADOW
        assert entry.would_allow_count == 1

    def test_multiple_evaluations_accumulate(self):
        """Multiple shadow evaluations accumulate counters correctly."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        for _ in range(5):
            registry.record_shadow_evaluation("UCL-003", EnforcementState.ALLOWED)
        for _ in range(3):
            registry.record_shadow_evaluation("UCL-003", EnforcementState.BLOCKED_WITH_PATH)
        entry = registry.get_entry("UCL-003")
        assert entry is not None
        assert entry.would_allow_count == 5
        assert entry.would_block_count == 3

    def test_record_shadow_evaluation_updates_last_evaluated_at(self):
        """record_shadow_evaluation updates last_evaluated_at timestamp."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        entry_before = registry.get_entry("UCL-003")
        before = entry_before.last_evaluated_at

        import time
        time.sleep(0.01)  # Small delay to ensure timestamp differs

        registry.record_shadow_evaluation("UCL-003", EnforcementState.ALLOWED)
        entry_after = registry.get_entry("UCL-003")
        assert entry_after.last_evaluated_at > before


# ---------------------------------------------------------------------------
# ShadowControlRegistry — telemetry
# ---------------------------------------------------------------------------

class TestShadowTelemetry:
    def test_get_telemetry_for_unregistered_control(self):
        """Telemetry for unregistered control returns zeros/defaults."""
        registry = ShadowControlRegistry()
        telemetry = registry.get_telemetry("UCL-999")
        assert telemetry.control_id == "UCL-999"
        assert telemetry.would_block_count == 0
        assert telemetry.would_allow_count == 0
        assert telemetry.total_evaluations == 0
        assert telemetry.false_positive_rate == 1.0
        assert telemetry.mode == EnforcementMode.ENFORCED

    def test_get_telemetry_calculates_false_positive_rate(self):
        """Telemetry correctly calculates false_positive_rate."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        # 80% allow rate
        for _ in range(8):
            registry.record_shadow_evaluation("UCL-003", EnforcementState.ALLOWED)
        for _ in range(2):
            registry.record_shadow_evaluation("UCL-003", EnforcementState.BLOCKED_WITH_PATH)

        telemetry = registry.get_telemetry("UCL-003")
        assert telemetry.total_evaluations == 10
        assert telemetry.false_positive_rate == 0.8
        assert telemetry.would_allow_count == 8
        assert telemetry.would_block_count == 2

    def test_get_telemetry_zero_evaluations_returns_fpr_1(self):
        """Zero total evaluations returns false_positive_rate of 1.0."""
        registry = ShadowControlRegistry()
        registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
        telemetry = registry.get_telemetry("UCL-003")
        assert telemetry.total_evaluations == 0
        assert telemetry.false_positive_rate == 1.0


# ---------------------------------------------------------------------------
# ShadowControlRegistry — graduation eligibility
# ---------------------------------------------------------------------------

class TestGraduationEligibility:
    def test_not_shadow_not_eligible(self):
        """Control not in shadow mode is not eligible."""
        registry = ShadowControlRegistry()
        eligibility = registry.check_graduation_eligibility("UCL-003")
        assert not eligibility.eligible
        assert "not in shadow mode" in eligibility.reason

    def test_not_enough_time_not_eligible(self):
        """Control in shadow less than MIN_SHADOW_DAYS is not eligible."""
        registry = ShadowControlRegistry()
        # Set shadow mode with recent start (less than minimum)
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=_now_iso(),  # Just now
            last_evaluated_at=_now_iso(),
            would_block_count=0,
            would_allow_count=10,
            graduation_deadline=(_now_iso()),
        )
        eligibility = registry.check_graduation_eligibility("UCL-003")
        assert not eligibility.eligible
        assert "Not enough time" in eligibility.reason or "days" in eligibility.reason

    def test_too_high_fpr_not_eligible(self):
        """Control with FPR below MIN_ALLOW_RATE is not eligible."""
        registry = ShadowControlRegistry()
        # Set shadow mode with enough time but poor FPR (20%)
        old_time = _days_ago(OBEXGATE_MIN_SHADOW_DAYS + 1)
        registry._entries["UCL-003"] = ShadowControlEntry(
            control_id="UCL-003",
            mode=EnforcementMode.SHADOW,
            shadow_started_at=old_time,
            last_evaluated_at=_now_iso(),
            would_block_count=8,  # 80% block rate = 20% allow rate
            would_allow_count=2,
            graduation_deadline=(_now_iso()),
        )
        eligibility = registry.check_graduation_eligibility("UCL-003")
        assert not eligibility.eligible
        assert "False-positive rate too high" in eligibility.reason

    def test_eligible_meets_both_criteria(self):
        """Control meeting both time and FPR criteria is eligible."""
        registry = ShadowControlRegistry()
        # Set shadow mode with enough time and good FPR (80%+)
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
        eligibility = registry.check_graduation_eligibility("UCL-003")
        assert eligibility.eligible
        assert "Meets both" in eligibility.reason
        assert eligibility.false_positive_rate == 0.8


# ---------------------------------------------------------------------------
# ShadowControlRegistry — T1 controls
# ---------------------------------------------------------------------------

class TestT1ControlsCannotGraduate:
    def test_t1_controls_are_identified(self):
        """T1 controls (never-exceptionable) are correctly identified."""
        # UCL-001 is T1
        from src.protocols.runtime.compliance.invariant.shadow_graduation import is_t1_control, can_graduate_to_enforced
        assert is_t1_control("UCL-001") is True
        assert is_t1_control("UCL-002") is True
        assert is_t1_control("UCL-006") is True
        # T2 controls
        assert is_t1_control("UCL-003") is False
        assert is_t1_control("UCL-005") is False
        # T3 controls
        assert is_t1_control("UCL-009") is False

    def test_t1_controls_cannot_graduate(self):
        """T1 controls cannot graduate to enforced mode."""
        from src.protocols.runtime.compliance.invariant.shadow_graduation import can_graduate_to_enforced
        assert can_graduate_to_enforced("UCL-001") is False
        assert can_graduate_to_enforced("UCL-002") is False
        assert can_graduate_to_enforced("UCL-006") is False
        # T2/T3 can graduate
        assert can_graduate_to_enforced("UCL-003") is True
        assert can_graduate_to_enforced("UCL-009") is True


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestShadowControlRegistryThreadSafety:
    def test_concurrent_record_writes(self):
        """Concurrent record_shadow_evaluation calls from multiple threads."""
        registry = ShadowControlRegistry()
        n_threads = 20
        n_per_thread = 50
        errors: list[Exception] = []

        def write_records():
            try:
                for _ in range(n_per_thread):
                    registry.record_shadow_evaluation("UCL-003", EnforcementState.ALLOWED)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=write_records) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        entry = registry.get_entry("UCL-003")
        assert entry is not None
        assert entry.would_allow_count == n_threads * n_per_thread

    def test_concurrent_mode_changes(self):
        """Concurrent set_mode calls are thread-safe."""
        registry = ShadowControlRegistry()
        n_threads = 10
        errors: list[Exception] = []

        def toggle_mode():
            try:
                for _ in range(20):
                    registry.set_mode("UCL-003", EnforcementMode.SHADOW, transitioned_by="test")
                    registry.set_mode("UCL-003", EnforcementMode.ENFORCED, transitioned_by="test")
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=toggle_mode) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        # Final state should be consistent
        entry = registry.get_entry("UCL-003")
        assert entry is not None
