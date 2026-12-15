"""
Tests for WQ-UNI-287 — compute_derived_priority
================================================
100% coverage of runtime/compliance/invariant/derived_priority.py.

All registry and shadow registry calls are mocked — no live runtime state.
"""

from __future__ import annotations

import importlib
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

import runtime.compliance.invariant.derived_priority as dp_module
from src.protocols.runtime.compliance.invariant.derived_priority import (
    _BUMP_UP,
    _DEADLINE_WINDOW_DAYS,
    _REGULATORY_DEADLINES,
    _base_priority,
    _deadline_forces_p0,
    _is_in_shadow,
    compute_derived_priority,
)
from src.protocols.runtime.compliance.invariant.shadow_control_registry import EnforcementMode
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import CriticalityTier


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_entry(tier: CriticalityTier):
    entry = MagicMock()
    entry.tier = tier
    return entry


# ---------------------------------------------------------------------------
# _base_priority
# ---------------------------------------------------------------------------

class TestBasePriority:
    def test_t1_returns_p0(self):
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-001": _make_entry(CriticalityTier.T1)}):
            assert _base_priority("UCL-001") == "P0"

    def test_t2_returns_p1(self):
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-003": _make_entry(CriticalityTier.T2)}):
            assert _base_priority("UCL-003") == "P1"

    def test_t3_returns_p2(self):
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-009": _make_entry(CriticalityTier.T3)}):
            assert _base_priority("UCL-009") == "P2"

    def test_unknown_returns_p3(self):
        with patch.dict(dp_module._REGISTRY_INDEX, {}, clear=False):
            assert _base_priority("UCL-999") == "P3"


# ---------------------------------------------------------------------------
# _is_in_shadow
# ---------------------------------------------------------------------------

class TestIsInShadow:
    def _mock_registry(self, mode: EnforcementMode):
        reg = MagicMock()
        reg.get_mode.return_value = mode
        return reg

    def test_shadow_mode_returns_true(self):
        with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                   return_value=self._mock_registry(EnforcementMode.SHADOW)):
            assert _is_in_shadow("UCL-001") is True

    def test_enforced_mode_returns_false(self):
        with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                   return_value=self._mock_registry(EnforcementMode.ENFORCED)):
            assert _is_in_shadow("UCL-001") is False

    def test_candidate_mode_returns_false(self):
        with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                   return_value=self._mock_registry(EnforcementMode.CANDIDATE)):
            assert _is_in_shadow("UCL-001") is False

    def test_retired_mode_returns_false(self):
        with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                   return_value=self._mock_registry(EnforcementMode.RETIRED)):
            assert _is_in_shadow("UCL-001") is False


# ---------------------------------------------------------------------------
# _deadline_forces_p0
# ---------------------------------------------------------------------------

class TestDeadlineForcesP0:
    def test_no_deadline_entry_returns_false(self):
        # UCL-003 has no deadline mapping
        today = date(2026, 4, 23)
        assert _deadline_forces_p0("UCL-003", today) is False

    def test_deadline_within_window_returns_true(self):
        # Pin a fake deadline 30 days from today
        today = date(2026, 4, 23)
        deadline = date(2026, 5, 23)  # 30 days out
        with patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-TEST": deadline}):
            assert _deadline_forces_p0("UCL-TEST", today) is True

    def test_deadline_exactly_at_window_boundary_returns_true(self):
        today = date(2026, 4, 23)
        deadline = today + __import__("datetime").timedelta(days=_DEADLINE_WINDOW_DAYS)
        with patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-TEST": deadline}):
            assert _deadline_forces_p0("UCL-TEST", today) is True

    def test_deadline_beyond_window_returns_false(self):
        today = date(2026, 4, 23)
        deadline = today + __import__("datetime").timedelta(days=_DEADLINE_WINDOW_DAYS + 1)
        with patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-TEST": deadline}):
            assert _deadline_forces_p0("UCL-TEST", today) is False

    def test_deadline_today_returns_true(self):
        today = date(2026, 4, 23)
        with patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-TEST": today}):
            assert _deadline_forces_p0("UCL-TEST", today) is True

    def test_deadline_already_passed_returns_false(self):
        today = date(2026, 4, 23)
        past = date(2026, 4, 22)
        with patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-TEST": past}):
            assert _deadline_forces_p0("UCL-TEST", today) is False


# ---------------------------------------------------------------------------
# compute_derived_priority — integration paths
# ---------------------------------------------------------------------------

class TestComputeDerivedPriority:
    """Tests for the main public function covering all branching paths."""

    def _patch_all(self, tier=None, in_shadow=False, deadline_p0=False):
        """Return context managers for base_priority, shadow, and deadline."""
        patches = []

        if tier is not None:
            reg_index = {"UCL-X": _make_entry(tier)} if tier else {}
            patches.append(
                patch.dict(dp_module._REGISTRY_INDEX, reg_index, clear=False)
            )
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = (
            EnforcementMode.SHADOW if in_shadow else EnforcementMode.ENFORCED
        )
        patches.append(
            patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                  return_value=shadow_reg)
        )

        if deadline_p0:
            patches.append(
                patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-X": date(2026, 5, 1)})
            )

        return patches

    # --- unknown control ---
    def test_unknown_control_returns_p3(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.ENFORCED
        with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                   return_value=shadow_reg):
            result = compute_derived_priority("UCL-UNKNOWN", _today=date(2026, 4, 23))
        assert result == "P3"

    # --- tier only, no shadow, no deadline ---
    def test_t1_no_shadow_no_deadline_returns_p0(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.ENFORCED
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T1)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                result = compute_derived_priority("UCL-X", _today=date(2025, 1, 1))
        assert result == "P0"

    def test_t2_no_shadow_no_deadline_returns_p1(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.ENFORCED
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T2)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                result = compute_derived_priority("UCL-X", _today=date(2025, 1, 1))
        assert result == "P1"

    def test_t3_no_shadow_no_deadline_returns_p2(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.ENFORCED
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T3)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                result = compute_derived_priority("UCL-X", _today=date(2025, 1, 1))
        assert result == "P2"

    # --- shadow bump ---
    def test_t2_shadow_bumps_to_p0(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.SHADOW
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T2)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                result = compute_derived_priority("UCL-X", _today=date(2025, 1, 1))
        assert result == "P0"

    def test_t3_shadow_bumps_to_p1(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.SHADOW
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T3)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                result = compute_derived_priority("UCL-X", _today=date(2025, 1, 1))
        assert result == "P1"

    def test_unknown_shadow_bumps_to_p2(self):
        """Unknown control starts at P3; shadow bumps to P2."""
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.SHADOW
        with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                   return_value=shadow_reg):
            result = compute_derived_priority("UCL-NOPE", _today=date(2025, 1, 1))
        assert result == "P2"

    def test_t1_shadow_stays_p0(self):
        """T1 base is already P0; shadow bump stays P0."""
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.SHADOW
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T1)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                result = compute_derived_priority("UCL-X", _today=date(2025, 1, 1))
        assert result == "P0"

    # --- deadline override ---
    def test_t3_no_shadow_deadline_within_window_forces_p0(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.ENFORCED
        today = date(2026, 4, 23)
        deadline = date(2026, 5, 23)  # 30 days out
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T3)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                with patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-X": deadline}):
                    result = compute_derived_priority("UCL-X", _today=today)
        assert result == "P0"

    def test_deadline_beyond_window_does_not_force_p0(self):
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.ENFORCED
        today = date(2026, 4, 23)
        deadline = today + __import__("datetime").timedelta(days=_DEADLINE_WINDOW_DAYS + 10)
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-X": _make_entry(CriticalityTier.T3)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                with patch.dict(dp_module._REGULATORY_DEADLINES, {"UCL-X": deadline}):
                    result = compute_derived_priority("UCL-X", _today=today)
        assert result == "P2"

    # --- default today path ---
    def test_default_today_uses_date_today(self):
        """Calling without _today does not raise and returns a valid priority."""
        shadow_reg = MagicMock()
        shadow_reg.get_mode.return_value = EnforcementMode.ENFORCED
        with patch.dict(dp_module._REGISTRY_INDEX, {"UCL-001": _make_entry(CriticalityTier.T1)}):
            with patch("runtime.compliance.invariant.derived_priority.get_shadow_registry",
                       return_value=shadow_reg):
                result = compute_derived_priority("UCL-001")
        assert result in {"P0", "P1", "P2", "P3"}


# ---------------------------------------------------------------------------
# _REGULATORY_DEADLINES constant — verify expected entries exist
# ---------------------------------------------------------------------------

class TestRegulatoryDeadlinesDict:
    def test_known_deadlines_present(self):
        for cid in ("UCL-011", "UCL-013", "UCL-014", "UCL-037", "UCL-031"):
            assert cid in _REGULATORY_DEADLINES, f"{cid} missing from _REGULATORY_DEADLINES"

    def test_all_values_are_date_instances(self):
        for cid, d in _REGULATORY_DEADLINES.items():
            assert isinstance(d, date), f"{cid} deadline is not a date"


# ---------------------------------------------------------------------------
# _BUMP_UP mapping completeness
# ---------------------------------------------------------------------------

class TestBumpUpMapping:
    def test_all_priorities_covered(self):
        for p in ("P0", "P1", "P2", "P3"):
            assert p in _BUMP_UP

    def test_p0_stays_p0(self):
        assert _BUMP_UP["P0"] == "P0"

    def test_p3_becomes_p2(self):
        assert _BUMP_UP["P3"] == "P2"
