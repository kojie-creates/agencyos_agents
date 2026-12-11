"""
Tests for runtime/deployment/incentive_inversion.py — WQ-UNI-039.

Coverage:
  - test_no_inversion_when_all_signals_clear
  - test_signal1_fires_on_empty_cbom_ref
  - test_signal1_fires_on_auto_generated_ref
  - test_signal1_clear_on_explicit_ref
  - test_signal2_fires_when_artifacts_absent
  - test_signal2_clear_when_artifacts_present
  - test_signal3_fires_when_boundary_owner_undeclared
  - test_signal3_clear_when_boundary_owner_declared
  - test_inversion_detected_when_any_signal_fires
  - test_inversion_not_detected_when_no_signals_fire
  - test_inversion_mitigated_when_declaration_present
  - test_inversion_not_mitigated_without_declaration
  - test_inversion_mitigated_false_when_no_inversion
  - test_log_is_non_empty
  - test_log_contains_temporal_context
  - test_log_contains_result_line
  - test_log_all_strings
  - test_deterministic_same_context_same_outcome
  - test_output_type
  - test_context_is_frozen
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.deployment.incentive_inversion import (
    IncentiveInversionDetector,
    InversionInspectionContext,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ctx(
    cbom_ref: str = "cbom-explicit-001",
    all_artifacts_present: bool = True,
    boundary_owner_declared: bool = True,
    mitigation_declaration: str = "",
) -> InversionInspectionContext:
    return InversionInspectionContext(
        cbom_ref=cbom_ref,
        all_artifacts_present=all_artifacts_present,
        boundary_owner_declared=boundary_owner_declared,
        mitigation_declaration=mitigation_declaration,
    )


# ---------------------------------------------------------------------------
# No-inversion path
# ---------------------------------------------------------------------------


def test_no_inversion_when_all_signals_clear():
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=True,
        boundary_owner_declared=True,
    )
    inversion_detected, inversion_mitigated, log = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is False
    assert inversion_mitigated is False


# ---------------------------------------------------------------------------
# Signal 1 — CBOM ref quality
# ---------------------------------------------------------------------------


def test_signal1_fires_on_empty_cbom_ref():
    ctx = _ctx(cbom_ref="")
    inversion_detected, _, log = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is True
    assert any("signal 1" in line and "FIRED" in line for line in log)


def test_signal1_fires_on_whitespace_cbom_ref():
    ctx = _ctx(cbom_ref="   ")
    inversion_detected, _, _ = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is True


def test_signal1_fires_on_auto_generated_ref():
    ctx = _ctx(cbom_ref="evf-auto-20260414")
    inversion_detected, _, log = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is True
    assert any("signal 1" in line and "FIRED" in line for line in log)


def test_signal1_clear_on_explicit_ref():
    """Explicit ref does not trigger signal-1 alone (other signals may fire)."""
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=True,
        boundary_owner_declared=True,
    )
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    assert any("signal 1" in line and "clear" in line for line in log)


# ---------------------------------------------------------------------------
# Signal 2 — Artifact integrity
# ---------------------------------------------------------------------------


def test_signal2_fires_when_artifacts_absent():
    ctx = _ctx(all_artifacts_present=False)
    inversion_detected, _, log = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is True
    assert any("signal 2" in line and "FIRED" in line for line in log)


def test_signal2_clear_when_artifacts_present():
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=True,
        boundary_owner_declared=True,
    )
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    assert any("signal 2" in line and "clear" in line for line in log)


# ---------------------------------------------------------------------------
# Signal 3 — Execution boundary owner
# ---------------------------------------------------------------------------


def test_signal3_fires_when_boundary_owner_undeclared():
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=True,
        boundary_owner_declared=False,
    )
    inversion_detected, _, log = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is True
    assert any("signal 3" in line and "FIRED" in line for line in log)


def test_signal3_clear_when_boundary_owner_declared():
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=True,
        boundary_owner_declared=True,
    )
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    assert any("signal 3" in line and "clear" in line for line in log)


# ---------------------------------------------------------------------------
# Inversion detection — aggregate
# ---------------------------------------------------------------------------


def test_inversion_detected_when_any_signal_fires():
    # Signal 2 only fires
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=False,
        boundary_owner_declared=True,
    )
    inversion_detected, _, _ = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is True


def test_inversion_not_detected_when_no_signals_fire():
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=True,
        boundary_owner_declared=True,
    )
    inversion_detected, _, _ = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is False


# ---------------------------------------------------------------------------
# Mitigation
# ---------------------------------------------------------------------------


def test_inversion_mitigated_when_declaration_present():
    ctx = _ctx(
        cbom_ref="evf-auto-20260414",
        all_artifacts_present=True,
        boundary_owner_declared=False,
        mitigation_declaration="Boundary owner acknowledged; mitigation on record as MR-2026-001",
    )
    inversion_detected, inversion_mitigated, log = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is True
    assert inversion_mitigated is True
    assert any("inversion_mitigated=True" in line for line in log)


def test_inversion_not_mitigated_without_declaration():
    ctx = _ctx(
        cbom_ref="evf-auto-20260414",
        mitigation_declaration="",
    )
    _, inversion_mitigated, log = IncentiveInversionDetector.inspect(ctx)
    assert inversion_mitigated is False
    assert any("inversion_mitigated=False" in line for line in log)


def test_inversion_mitigated_false_when_no_inversion():
    """mitigation_declaration is ignored when inversion is not detected."""
    ctx = _ctx(
        cbom_ref="cbom-explicit-001",
        all_artifacts_present=True,
        boundary_owner_declared=True,
        mitigation_declaration="This declaration is irrelevant",
    )
    inversion_detected, inversion_mitigated, _ = IncentiveInversionDetector.inspect(ctx)
    assert inversion_detected is False
    assert inversion_mitigated is False


def test_inversion_mitigated_false_for_whitespace_declaration():
    ctx = _ctx(
        cbom_ref="evf-auto-20260414",
        mitigation_declaration="   ",
    )
    _, inversion_mitigated, _ = IncentiveInversionDetector.inspect(ctx)
    assert inversion_mitigated is False


# ---------------------------------------------------------------------------
# Log quality
# ---------------------------------------------------------------------------


def test_log_is_non_empty():
    ctx = _ctx()
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    assert len(log) > 0


def test_log_contains_temporal_context():
    ctx = _ctx()
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    log_text = " ".join(log)
    assert "temporal validity" in log_text or "UTC" in log_text


def test_log_contains_result_line():
    ctx = _ctx()
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    assert any("result" in line and "inversion_detected=" in line for line in log)


def test_log_all_strings():
    ctx = _ctx()
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    assert all(isinstance(entry, str) for entry in log)


def test_log_no_empty_strings():
    ctx = _ctx()
    _, _, log = IncentiveInversionDetector.inspect(ctx)
    assert all(entry.strip() for entry in log)


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


def test_deterministic_same_context_same_outcome():
    """Identical context must produce identical classification fields.
    Timestamp in log is permitted to differ."""
    ctx = _ctx(
        cbom_ref="cbom-det-001",
        all_artifacts_present=True,
        boundary_owner_declared=False,
    )
    d1, m1, log1 = IncentiveInversionDetector.inspect(ctx)
    d2, m2, log2 = IncentiveInversionDetector.inspect(ctx)
    assert d1 == d2
    assert m1 == m2
    assert len(log1) == len(log2)


# ---------------------------------------------------------------------------
# Output type
# ---------------------------------------------------------------------------


def test_output_type():
    ctx = _ctx()
    result = IncentiveInversionDetector.inspect(ctx)
    inversion_detected, inversion_mitigated, log = result
    assert isinstance(inversion_detected, bool)
    assert isinstance(inversion_mitigated, bool)
    assert isinstance(log, list)


# ---------------------------------------------------------------------------
# InversionInspectionContext immutability
# ---------------------------------------------------------------------------


def test_context_is_frozen():
    ctx = _ctx()
    with pytest.raises((AttributeError, TypeError)):
        ctx.cbom_ref = "mutated"  # type: ignore[misc]
