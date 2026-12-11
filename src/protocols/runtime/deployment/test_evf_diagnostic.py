"""
Tests for runtime/deployment/evf_diagnostic.py — WQ-UNI-034.

Coverage:
  - test_run_no_ref_generates_auto_ref
  - test_run_explicit_ref_preserved
  - test_all_inputs_validated_true_when_artifacts_present
  - test_all_inputs_validated_false_when_artifact_missing
  - test_all_inputs_validated_false_when_artifact_empty
  - test_incentive_inversion_always_false
  - test_inversion_mitigated_always_false
  - test_inspection_log_non_empty
  - test_inspection_log_contains_artifact_ok
  - test_inspection_log_contains_inversion_deferral
  - test_inspection_log_contains_summary
  - test_derived_at_is_iso8601
  - test_result_is_frozen
  - test_cbom_output_type
  - test_full_pipeline_produces_deployable_verdict
  - test_determinism_same_state_same_outcome
"""

from __future__ import annotations

import os
import tempfile
import unittest.mock as mock

import pytest

from src.protocols.runtime.deployment.evf_diagnostic import EvfDiagnosticEngine, EvfDiagnosticResult, _REQUIRED_ARTIFACTS
from src.protocols.runtime.deployment.preflight_gate import CBOMOutput, PreFlightGate


# ---------------------------------------------------------------------------
# cbom_ref handling
# ---------------------------------------------------------------------------


def test_run_no_ref_generates_auto_ref():
    result = EvfDiagnosticEngine.run()
    assert result.cbom_output.cbom_ref
    assert result.cbom_output.cbom_ref.startswith("evf-auto-")


def test_run_whitespace_ref_generates_auto_ref():
    result = EvfDiagnosticEngine.run(cbom_ref="   ")
    assert result.cbom_output.cbom_ref.startswith("evf-auto-")


def test_run_explicit_ref_preserved():
    result = EvfDiagnosticEngine.run(cbom_ref="cbom-custom-001")
    assert result.cbom_output.cbom_ref == "cbom-custom-001"


# ---------------------------------------------------------------------------
# all_inputs_validated — happy path (real files present)
# ---------------------------------------------------------------------------


def test_all_inputs_validated_true_when_artifacts_present():
    """All required files exist in this repo — should be True."""
    result = EvfDiagnosticEngine.run()
    assert result.cbom_output.all_inputs_validated is True


# ---------------------------------------------------------------------------
# all_inputs_validated — sad paths (monkeypatched)
# ---------------------------------------------------------------------------


def test_all_inputs_validated_false_when_artifact_missing():
    """Replace one required artifact path with a non-existent path."""
    # Patch _REQUIRED_ARTIFACTS to include a missing file
    fake_artifacts = _REQUIRED_ARTIFACTS + (("ghost.py", "/nonexistent/path/ghost.py"),)
    with mock.patch("runtime.deployment.evf_diagnostic._REQUIRED_ARTIFACTS", fake_artifacts):
        result = EvfDiagnosticEngine.run()
    assert result.cbom_output.all_inputs_validated is False


def test_all_inputs_validated_false_when_artifact_empty():
    """Replace one required artifact with a real but zero-byte temp file."""
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False) as tmp:
        tmp_path = tmp.name  # zero bytes

    try:
        fake_artifacts = _REQUIRED_ARTIFACTS + (("empty_module.py", tmp_path),)
        with mock.patch("runtime.deployment.evf_diagnostic._REQUIRED_ARTIFACTS", fake_artifacts):
            result = EvfDiagnosticEngine.run()
        assert result.cbom_output.all_inputs_validated is False
    finally:
        os.unlink(tmp_path)


def test_inspection_log_mentions_missing_when_missing():
    fake_artifacts = _REQUIRED_ARTIFACTS + (("ghost.py", "/nonexistent/path/ghost.py"),)
    with mock.patch("runtime.deployment.evf_diagnostic._REQUIRED_ARTIFACTS", fake_artifacts):
        result = EvfDiagnosticEngine.run()
    log_text = " ".join(result.inspection_log)
    assert "MISSING" in log_text


def test_inspection_log_mentions_empty_when_zero_bytes():
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        fake_artifacts = _REQUIRED_ARTIFACTS + (("empty_module.py", tmp_path),)
        with mock.patch("runtime.deployment.evf_diagnostic._REQUIRED_ARTIFACTS", fake_artifacts):
            result = EvfDiagnosticEngine.run()
        log_text = " ".join(result.inspection_log)
        assert "EMPTY" in log_text
    finally:
        os.unlink(tmp_path)


# ---------------------------------------------------------------------------
# incentive inversion — WQ-UNI-039 delivered; real detection active
# ---------------------------------------------------------------------------


def test_incentive_inversion_detected_with_auto_ref():
    """Auto-generated cbom_ref fires signal-1; boundary_owner_declared=False fires
    signal-3 → inversion_detected=True when no explicit ref is supplied."""
    result = EvfDiagnosticEngine.run()
    assert result.cbom_output.incentive_inversion_detected is True


def test_inversion_not_mitigated_without_declaration():
    """No mitigation_declaration is wired into EvfDiagnosticEngine → inversion_mitigated=False."""
    result = EvfDiagnosticEngine.run()
    assert result.cbom_output.inversion_mitigated is False


def test_incentive_inversion_detected_with_explicit_ref():
    """Explicit cbom_ref clears signal-1; signal-3 still fires (boundary_owner_declared=False)
    until WQ-UNI-001 delivers full CBOM — inversion_detected stays True."""
    result = EvfDiagnosticEngine.run(cbom_ref="cbom-explicit-test")
    assert result.cbom_output.incentive_inversion_detected is True


# ---------------------------------------------------------------------------
# inspection_log content
# ---------------------------------------------------------------------------


def test_inspection_log_non_empty():
    result = EvfDiagnosticEngine.run()
    assert len(result.inspection_log) > 0


def test_inspection_log_contains_artifact_ok():
    result = EvfDiagnosticEngine.run()
    log_text = " ".join(result.inspection_log)
    assert "OK" in log_text


def test_inspection_log_contains_inversion_signal_fired():
    """WQ-UNI-039 delivered — log now contains real signal firing, not deferral text."""
    result = EvfDiagnosticEngine.run()
    log_text = " ".join(result.inspection_log)
    assert "signal" in log_text
    assert "inversion DETECTED" in log_text or "no inversion detected" in log_text


def test_inspection_log_contains_summary():
    result = EvfDiagnosticEngine.run()
    log_text = " ".join(result.inspection_log)
    assert "summary:" in log_text


def test_inspection_log_is_tuple_of_strings():
    result = EvfDiagnosticEngine.run()
    assert isinstance(result.inspection_log, tuple)
    assert all(isinstance(entry, str) for entry in result.inspection_log)


# ---------------------------------------------------------------------------
# derived_at
# ---------------------------------------------------------------------------


def test_derived_at_is_iso8601():
    result = EvfDiagnosticEngine.run()
    assert result.derived_at
    assert "T" in result.derived_at
    # UTC offset present
    assert "+00:00" in result.derived_at or result.derived_at.endswith("Z")


# ---------------------------------------------------------------------------
# Immutability
# ---------------------------------------------------------------------------


def test_result_is_frozen():
    result = EvfDiagnosticEngine.run()
    with pytest.raises((AttributeError, TypeError)):
        result.derived_at = "mutated"  # type: ignore[misc]


def test_cbom_output_is_frozen():
    result = EvfDiagnosticEngine.run()
    with pytest.raises((AttributeError, TypeError)):
        result.cbom_output.cbom_ref = "mutated"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Type checks
# ---------------------------------------------------------------------------


def test_result_type():
    result = EvfDiagnosticEngine.run()
    assert isinstance(result, EvfDiagnosticResult)


def test_cbom_output_type():
    result = EvfDiagnosticEngine.run()
    assert isinstance(result.cbom_output, CBOMOutput)


# ---------------------------------------------------------------------------
# Full pipeline: engine → PreFlightGate
# ---------------------------------------------------------------------------


def test_full_pipeline_produces_non_deployable_due_to_inversion():
    """WQ-UNI-039 delivered: boundary_owner_declared=False fires inversion signal.
    Unmitigated inversion → NON_DEPLOYABLE at PreFlightGate."""
    result = EvfDiagnosticEngine.run()
    verdict = PreFlightGate.evaluate(result.cbom_output)
    assert verdict.verdict == "NON_DEPLOYABLE"
    assert len(verdict.blocking_conditions) > 0


def test_full_pipeline_propagates_cbom_ref():
    result = EvfDiagnosticEngine.run(cbom_ref="cbom-pipeline-test")
    verdict = PreFlightGate.evaluate(result.cbom_output)
    assert verdict.cbom_ref == "cbom-pipeline-test"


def test_full_pipeline_non_deployable_when_artifact_missing():
    fake_artifacts = _REQUIRED_ARTIFACTS + (("ghost.py", "/nonexistent/path/ghost.py"),)
    with mock.patch("runtime.deployment.evf_diagnostic._REQUIRED_ARTIFACTS", fake_artifacts):
        result = EvfDiagnosticEngine.run()
    verdict = PreFlightGate.evaluate(result.cbom_output)
    assert verdict.verdict == "NON_DEPLOYABLE"


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


def test_determinism_same_state_same_outcome():
    """Two consecutive runs on the same system state must produce identical
    non-temporal fields.  inspection_log may differ in timestamps but all
    classification fields must be identical."""
    r1 = EvfDiagnosticEngine.run(cbom_ref="det-test")
    r2 = EvfDiagnosticEngine.run(cbom_ref="det-test")
    assert r1.cbom_output.cbom_ref == r2.cbom_output.cbom_ref
    assert r1.cbom_output.all_inputs_validated == r2.cbom_output.all_inputs_validated
    assert r1.cbom_output.incentive_inversion_detected == r2.cbom_output.incentive_inversion_detected
    assert r1.cbom_output.inversion_mitigated == r2.cbom_output.inversion_mitigated
    assert len(r1.inspection_log) == len(r2.inspection_log)
