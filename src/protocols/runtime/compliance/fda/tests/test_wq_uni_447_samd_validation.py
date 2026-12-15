"""
WQ-UNI-447 — Tests for FDA SaMD Validation Framework.

Coverage requirements:
  - All evidence present → valid for each stage
  - Each individual missing item → caught and reported
  - Multiple missing items → all collected
  - Unknown stage → invalid with descriptive reason
  - ControlViolationWriter called once per missing item
  - writer=None does not raise
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch, call

import pytest

from src.protocols.runtime.compliance.fda.samd_validation import (
    LIFECYCLE_STAGES,
    SaMDValidationEngine,
    ValidationResult,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _engine(writer=None) -> SaMDValidationEngine:
    return SaMDValidationEngine(control_writer=writer)


def _full_evidence(stage: str) -> dict:
    """Return a dict with all required keys present for a stage."""
    return {key: f"artefact-{key}" for key in LIFECYCLE_STAGES[stage]}


# ---------------------------------------------------------------------------
# All evidence present → valid
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("stage", list(LIFECYCLE_STAGES))
def test_full_evidence_is_valid(stage: str) -> None:
    result = _engine().validate_lifecycle_stage("dev-001", stage, _full_evidence(stage))
    assert result.valid is True
    assert result.reasons == []


# ---------------------------------------------------------------------------
# Each missing item → caught
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("stage,missing_key", [
    (stage, key)
    for stage, keys in LIFECYCLE_STAGES.items()
    for key in keys
])
def test_single_missing_item_caught(stage: str, missing_key: str) -> None:
    evidence = _full_evidence(stage)
    del evidence[missing_key]
    result = _engine().validate_lifecycle_stage("dev-002", stage, evidence)
    assert result.valid is False
    assert any(missing_key in r for r in result.reasons)


# ---------------------------------------------------------------------------
# Multiple missing items → all collected
# ---------------------------------------------------------------------------

def test_multiple_missing_items_all_reported() -> None:
    stage = "release"
    result = _engine().validate_lifecycle_stage("dev-003", stage, {})
    assert result.valid is False
    expected = LIFECYCLE_STAGES[stage]
    assert len(result.reasons) == len(expected)
    for key in expected:
        assert any(key in r for r in result.reasons)


def test_verification_all_missing() -> None:
    stage = "verification"
    result = _engine().validate_lifecycle_stage("dev-004", stage, {})
    assert result.valid is False
    assert len(result.reasons) == len(LIFECYCLE_STAGES[stage])


# ---------------------------------------------------------------------------
# Unknown stage → invalid
# ---------------------------------------------------------------------------

def test_unknown_stage_returns_invalid() -> None:
    result = _engine().validate_lifecycle_stage("dev-010", "nonexistent_stage", {})
    assert result.valid is False


def test_unknown_stage_reason_mentions_stage() -> None:
    result = _engine().validate_lifecycle_stage("dev-011", "nonexistent_stage", {})
    assert "nonexistent_stage" in result.reasons[0]
    assert "unknown" in result.reasons[0].lower()


def test_unknown_stage_has_single_reason() -> None:
    result = _engine().validate_lifecycle_stage("dev-012", "not_a_stage", {})
    assert len(result.reasons) == 1


# ---------------------------------------------------------------------------
# ControlViolationWriter — called once per missing item
# ---------------------------------------------------------------------------

def test_writer_called_per_missing_item() -> None:
    writer = MagicMock()
    engine = _engine(writer=writer)
    stage = "design"
    with patch(
        "runtime.compliance.fda.samd_validation._CONTROL_VIOLATION_AVAILABLE", True
    ):
        engine.validate_lifecycle_stage("dev-020", stage, {})
    assert writer.write.call_count == len(LIFECYCLE_STAGES[stage])


def test_writer_not_called_when_valid() -> None:
    writer = MagicMock()
    engine = _engine(writer=writer)
    stage = "design"
    engine.validate_lifecycle_stage("dev-021", stage, _full_evidence(stage))
    writer.write.assert_not_called()


def test_writer_called_once_for_single_missing() -> None:
    writer = MagicMock()
    engine = _engine(writer=writer)
    stage = "validation"
    evidence = _full_evidence(stage)
    del evidence["usability_study"]
    with patch(
        "runtime.compliance.fda.samd_validation._CONTROL_VIOLATION_AVAILABLE", True
    ):
        engine.validate_lifecycle_stage("dev-022", stage, evidence)
    assert writer.write.call_count == 1


# ---------------------------------------------------------------------------
# writer=None does not raise
# ---------------------------------------------------------------------------

def test_writer_none_does_not_raise_on_missing() -> None:
    engine = _engine(writer=None)
    result = engine.validate_lifecycle_stage("dev-030", "design", {})
    assert result.valid is False


def test_writer_none_does_not_raise_on_valid() -> None:
    engine = _engine(writer=None)
    result = engine.validate_lifecycle_stage("dev-031", "design", _full_evidence("design"))
    assert result.valid is True


# ---------------------------------------------------------------------------
# ValidationResult dataclass
# ---------------------------------------------------------------------------

def test_validation_result_defaults() -> None:
    result = ValidationResult(valid=True)
    assert result.reasons == []


def test_validation_result_false_with_reasons() -> None:
    result = ValidationResult(valid=False, reasons=["missing: foo"])
    assert not result.valid
    assert len(result.reasons) == 1
