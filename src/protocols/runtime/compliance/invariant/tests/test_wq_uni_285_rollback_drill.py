"""
Tests for WQ-UNI-285 — Rollback Drill Gate on shadow → enforce graduation.

Coverage targets:
  - RollbackDrillArtifact dataclass construction
  - RollbackDrillRegistry.register() + has_drill()
  - has_drill() returns False for unknown control
  - GraduatedControls.graduate() blocked when drill_registry set and no drill
  - GraduatedControls.graduate() passes when drill exists
  - GraduatedControls.graduate() passes when drill_registry is None (backwards compat)
  - GraduationBlockedError is raised with informative message
  - Multiple artifacts for same control — has_drill still True
  - Thread-safety: register from multiple threads
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.invariant.rollback_drill_registry import (
    RollbackDrillArtifact,
    RollbackDrillRegistry,
)
from src.protocols.runtime.compliance.invariant.shadow_graduation import (
    GraduatedControls,
    GraduationBlockedError,
)
from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
    EnforcementMode,
    ShadowControlRegistry,
    ShadowControlEntry,
    GraduationEligibility,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _days_ago(days: float) -> str:
    return (datetime.now(tz=timezone.utc) - timedelta(days=days)).isoformat()


def _make_artifact(control_id: str = "UCL-999", outcome: str = "pass") -> RollbackDrillArtifact:
    return RollbackDrillArtifact(
        control_id=control_id,
        drilled_at=_now_iso(),
        outcome=outcome,
        operator="test-operator",
    )


def _make_shadow_registry(control_id: str = "UCL-999") -> ShadowControlRegistry:
    """Return a mock ShadowControlRegistry wired for a single control."""
    registry = MagicMock(spec=ShadowControlRegistry)

    entry = MagicMock()
    entry.control_id = control_id
    entry.mode = EnforcementMode.SHADOW
    entry.shadow_started_at = _days_ago(10)
    entry.would_block_count = 5
    entry.would_allow_count = 20

    registry.get_entry.return_value = entry
    registry.check_graduation_eligibility.return_value = GraduationEligibility(
        eligible=True,
        reason="ok",
        days_in_shadow=10.0,
        false_positive_rate=0.9,
    )
    return registry


# ---------------------------------------------------------------------------
# RollbackDrillArtifact
# ---------------------------------------------------------------------------

class TestRollbackDrillArtifact:
    def test_fields_stored(self):
        ts = _now_iso()
        a = RollbackDrillArtifact(
            control_id="UCL-001",
            drilled_at=ts,
            outcome="pass",
            operator="alice",
        )
        assert a.control_id == "UCL-001"
        assert a.drilled_at == ts
        assert a.outcome == "pass"
        assert a.operator == "alice"

    def test_fail_outcome_stored(self):
        a = RollbackDrillArtifact(
            control_id="UCL-002",
            drilled_at=_now_iso(),
            outcome="fail",
            operator="bob",
        )
        assert a.outcome == "fail"


# ---------------------------------------------------------------------------
# RollbackDrillRegistry
# ---------------------------------------------------------------------------

class TestRollbackDrillRegistry:
    def test_has_drill_false_initially(self):
        reg = RollbackDrillRegistry()
        assert reg.has_drill("UCL-999") is False

    def test_register_then_has_drill_true(self):
        reg = RollbackDrillRegistry()
        reg.register(_make_artifact("UCL-999"))
        assert reg.has_drill("UCL-999") is True

    def test_has_drill_false_for_different_control(self):
        reg = RollbackDrillRegistry()
        reg.register(_make_artifact("UCL-001"))
        assert reg.has_drill("UCL-002") is False

    def test_multiple_artifacts_same_control(self):
        reg = RollbackDrillRegistry()
        reg.register(_make_artifact("UCL-010"))
        reg.register(_make_artifact("UCL-010"))
        assert reg.has_drill("UCL-010") is True

    def test_thread_safety(self):
        reg = RollbackDrillRegistry()
        errors = []

        def register_many():
            try:
                for _ in range(50):
                    reg.register(_make_artifact("UCL-T"))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=register_many) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert reg.has_drill("UCL-T") is True


# ---------------------------------------------------------------------------
# GraduationBlockedError
# ---------------------------------------------------------------------------

class TestGraduationBlockedError:
    def test_is_exception(self):
        err = GraduationBlockedError("test msg")
        assert isinstance(err, Exception)
        assert "test msg" in str(err)


# ---------------------------------------------------------------------------
# GraduatedControls.graduate() gate
# ---------------------------------------------------------------------------

class TestGraduateGate:
    def _gc(self, control_id="UCL-999", drill_registry=None):
        shadow_reg = _make_shadow_registry(control_id)
        return GraduatedControls(
            shadow_registry=shadow_reg,
            event_log=None,
            drill_registry=drill_registry,
        )

    def test_graduate_blocked_when_no_drill(self):
        drill_reg = RollbackDrillRegistry()
        gc = self._gc(drill_registry=drill_reg)

        with pytest.raises(GraduationBlockedError) as exc_info:
            gc.graduate("UCL-999", approved_by="ps", reason="ready")

        assert "UCL-999" in str(exc_info.value)

    def test_graduate_blocked_message_contains_control_id(self):
        drill_reg = RollbackDrillRegistry()
        gc = self._gc("UCL-042", drill_registry=drill_reg)

        with pytest.raises(GraduationBlockedError) as exc_info:
            gc.graduate("UCL-042", approved_by="ps", reason="ready")

        assert "UCL-042" in str(exc_info.value)

    def test_graduate_passes_when_drill_exists(self):
        drill_reg = RollbackDrillRegistry()
        drill_reg.register(_make_artifact("UCL-999"))
        gc = self._gc(drill_registry=drill_reg)

        # Should not raise
        gc.graduate("UCL-999", approved_by="ps", reason="ready")

    def test_graduate_passes_without_drill_registry_backwards_compat(self):
        gc = self._gc(drill_registry=None)

        # drill_registry=None means gate is disabled; should not raise
        gc.graduate("UCL-999", approved_by="ps", reason="ready")

    def test_fail_outcome_drill_still_satisfies_gate(self):
        """A 'fail' outcome drill is still recorded evidence; gate only checks presence."""
        drill_reg = RollbackDrillRegistry()
        drill_reg.register(_make_artifact("UCL-999", outcome="fail"))
        gc = self._gc(drill_registry=drill_reg)

        # Gate checks has_drill, not outcome — should not raise
        gc.graduate("UCL-999", approved_by="ps", reason="ready")
