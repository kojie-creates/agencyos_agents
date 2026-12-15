"""
Tests for GDPRArt25Engine — GDPR Art 25 Privacy by Design dedicated engine.

Coverage targets:
  - evaluate_privacy_by_design: compliant, violation (each flag)
  - evaluate_privacy_by_default: compliant, violation (each flag)
  - evaluate: aggregate pass, aggregate fail
  - ControlViolationWriter emit / no-emit
  - Art25EvaluationRecord is frozen (immutable)
  - evaluated_at is ISO 8601 UTC
"""

from __future__ import annotations

import re
from dataclasses import FrozenInstanceError
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.compliance.gdpr.art25.engine import (
    Art25EvaluationRecord,
    ComplianceResult,
    GDPRArt25Engine,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ISO8601_UTC = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00$"
)


def _engine(writer=None) -> GDPRArt25Engine:
    return GDPRArt25Engine(control_writer=writer)


def _all_true_design():
    return dict(
        design_measures_applied=True,
        pseudonymisation_used=True,
        data_minimisation_applied=True,
    )


def _all_true_default():
    return dict(
        default_privacy_configured=True,
        storage_minimised=True,
        access_minimised=True,
    )


# ---------------------------------------------------------------------------
# evaluate_privacy_by_design
# ---------------------------------------------------------------------------


class TestEvaluatePrivacyByDesign:
    def test_compliant(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_design(
            system_id="sys-1", **_all_true_design()
        )
        assert result.compliant is True
        assert result.reason == ""

    def test_violation_design_measures_not_applied(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_design(
            system_id="sys-1",
            design_measures_applied=False,
            pseudonymisation_used=True,
            data_minimisation_applied=True,
        )
        assert result.compliant is False
        assert "design_measures_applied" in result.reason

    def test_violation_pseudonymisation_not_used(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_design(
            system_id="sys-1",
            design_measures_applied=True,
            pseudonymisation_used=False,
            data_minimisation_applied=True,
        )
        assert result.compliant is False
        assert "pseudonymisation_used" in result.reason

    def test_violation_data_minimisation_not_applied(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_design(
            system_id="sys-1",
            design_measures_applied=True,
            pseudonymisation_used=True,
            data_minimisation_applied=False,
        )
        assert result.compliant is False
        assert "data_minimisation_applied" in result.reason


# ---------------------------------------------------------------------------
# evaluate_privacy_by_default
# ---------------------------------------------------------------------------


class TestEvaluatePrivacyByDefault:
    def test_compliant(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_default(
            system_id="sys-2", **_all_true_default()
        )
        assert result.compliant is True
        assert result.reason == ""

    def test_violation_default_privacy_not_configured(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_default(
            system_id="sys-2",
            default_privacy_configured=False,
            storage_minimised=True,
            access_minimised=True,
        )
        assert result.compliant is False
        assert "default_privacy_configured" in result.reason

    def test_violation_storage_not_minimised(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_default(
            system_id="sys-2",
            default_privacy_configured=True,
            storage_minimised=False,
            access_minimised=True,
        )
        assert result.compliant is False
        assert "storage_minimised" in result.reason

    def test_violation_access_not_minimised(self):
        engine = _engine()
        result = engine.evaluate_privacy_by_default(
            system_id="sys-2",
            default_privacy_configured=True,
            storage_minimised=True,
            access_minimised=False,
        )
        assert result.compliant is False
        assert "access_minimised" in result.reason


# ---------------------------------------------------------------------------
# evaluate (aggregate)
# ---------------------------------------------------------------------------


class TestEvaluateAggregate:
    def test_aggregate_pass(self):
        engine = _engine()
        record = engine.evaluate(
            system_id="sys-agg",
            **_all_true_design(),
            **_all_true_default(),
        )
        assert record.overall_compliant is True

    def test_aggregate_fail_design(self):
        engine = _engine()
        record = engine.evaluate(
            system_id="sys-agg",
            design_measures_applied=False,
            pseudonymisation_used=True,
            data_minimisation_applied=True,
            **_all_true_default(),
        )
        assert record.overall_compliant is False

    def test_aggregate_fail_default(self):
        engine = _engine()
        record = engine.evaluate(
            system_id="sys-agg",
            **_all_true_design(),
            default_privacy_configured=False,
            storage_minimised=True,
            access_minimised=True,
        )
        assert record.overall_compliant is False

    def test_aggregate_record_fields(self):
        engine = _engine()
        record = engine.evaluate(
            system_id="sys-fields",
            **_all_true_design(),
            **_all_true_default(),
        )
        assert record.system_id == "sys-fields"
        assert record.design_measures_applied is True
        assert record.pseudonymisation_used is True
        assert record.data_minimisation_applied is True
        assert record.default_privacy_configured is True
        assert record.storage_minimised is True
        assert record.access_minimised is True


# ---------------------------------------------------------------------------
# ISO8601 timestamp
# ---------------------------------------------------------------------------


class TestTimestamp:
    def test_evaluated_at_is_iso8601_utc(self):
        engine = _engine()
        record = engine.evaluate(
            system_id="sys-ts",
            **_all_true_design(),
            **_all_true_default(),
        )
        assert _ISO8601_UTC.match(record.evaluated_at), (
            f"evaluated_at does not match ISO 8601 UTC: {record.evaluated_at!r}"
        )


# ---------------------------------------------------------------------------
# Frozen record
# ---------------------------------------------------------------------------


class TestFrozenRecord:
    def test_art25_evaluation_record_is_frozen(self):
        engine = _engine()
        record = engine.evaluate(
            system_id="sys-frozen",
            **_all_true_design(),
            **_all_true_default(),
        )
        with pytest.raises((FrozenInstanceError, AttributeError)):
            record.overall_compliant = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ControlViolationWriter emit / no-emit
# ---------------------------------------------------------------------------


class TestControlViolationWriter:
    def test_no_emit_on_compliant(self):
        writer = MagicMock()
        engine = _engine(writer=writer)
        engine.evaluate(
            system_id="sys-ok",
            **_all_true_design(),
            **_all_true_default(),
        )
        writer.write.assert_not_called()

    def test_emit_on_design_violation(self):
        writer = MagicMock()
        engine = _engine(writer=writer)
        engine.evaluate_privacy_by_design(
            system_id="sys-viol",
            design_measures_applied=False,
            pseudonymisation_used=True,
            data_minimisation_applied=True,
        )
        writer.write.assert_called_once()
        call_kwargs = writer.write.call_args
        violation = call_kwargs.kwargs.get("violation") or call_kwargs[1].get("violation") or call_kwargs[0][0]
        assert violation.control_id == "GDPR-ART25"
        assert violation.violation_type == "gdpr_art25_violation"

    def test_emit_on_default_violation(self):
        writer = MagicMock()
        engine = _engine(writer=writer)
        engine.evaluate_privacy_by_default(
            system_id="sys-viol",
            default_privacy_configured=False,
            storage_minimised=True,
            access_minimised=True,
        )
        writer.write.assert_called_once()

    def test_no_emit_without_writer(self):
        """Engine with no writer must not raise when violation occurs."""
        engine = _engine(writer=None)
        result = engine.evaluate_privacy_by_design(
            system_id="sys-no-writer",
            design_measures_applied=False,
            pseudonymisation_used=True,
            data_minimisation_applied=True,
        )
        assert result.compliant is False

    def test_aggregate_emits_on_first_failing_sub_criteria(self):
        """evaluate() delegates to sub-evaluators; writer gets at least one call on failure."""
        writer = MagicMock()
        engine = _engine(writer=writer)
        engine.evaluate(
            system_id="sys-agg-viol",
            design_measures_applied=False,
            pseudonymisation_used=True,
            data_minimisation_applied=True,
            **_all_true_default(),
        )
        assert writer.write.call_count >= 1
