# WQ-UNI-451
"""
Tests for runtime/compliance/soc2/confidentiality_c1.py — WQ-UNI-451.

Coverage target: 100%
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.soc2.confidentiality_c1 import (
    ComplianceResult,
    ConfidentialityC1Engine,
    C1EvaluationRecord,
)


# ---------------------------------------------------------------------------
# ComplianceResult
# ---------------------------------------------------------------------------

class TestComplianceResult:
    """Tests for module-local ComplianceResult dataclass."""

    def test_compliant_defaults(self):
        r = ComplianceResult(compliant=True)
        assert r.compliant is True
        assert r.reason == ""

    def test_non_compliant_with_reason(self):
        r = ComplianceResult(compliant=False, reason="missing label")
        assert r.compliant is False
        assert r.reason == "missing label"


# ---------------------------------------------------------------------------
# C1EvaluationRecord
# ---------------------------------------------------------------------------

class TestC1EvaluationRecord:
    """Tests for frozen C1EvaluationRecord dataclass."""

    def _make_record(self, **overrides):
        defaults = dict(
            evaluation_id="eval-001",
            asset_id="asset-001",
            classification_label="Confidential",
            policy_documented=True,
            inventory_current=True,
            compliant=True,
            reason="",
            evaluated_at="2026-04-23T00:00:00+00:00",
        )
        defaults.update(overrides)
        return C1EvaluationRecord(**defaults)

    def test_record_fields_present(self):
        rec = self._make_record()
        assert rec.evaluation_id == "eval-001"
        assert rec.asset_id == "asset-001"
        assert rec.classification_label == "Confidential"
        assert rec.policy_documented is True
        assert rec.inventory_current is True
        assert rec.compliant is True
        assert rec.reason == ""
        assert rec.evaluated_at == "2026-04-23T00:00:00+00:00"

    def test_record_is_frozen(self):
        rec = self._make_record()
        with pytest.raises((AttributeError, TypeError)):
            rec.compliant = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ConfidentialityC1Engine — happy path
# ---------------------------------------------------------------------------

class TestConfidentialityC1EngineCompliant:
    """Tests for compliant evaluation paths."""

    def setup_method(self):
        self.engine = ConfidentialityC1Engine()

    def test_compliant_asset(self):
        result = self.engine.evaluate_asset(
            asset_id="asset-001",
            classification_label="Confidential",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is True
        assert result.reason == ""

    def test_compliant_increments_counter(self):
        self.engine.evaluate_asset("a", "Restricted", True, True)
        self.engine.evaluate_asset("b", "Internal", True, True)
        assert self.engine.compliant_count() == 2
        assert self.engine.violation_count() == 0

    def test_list_evaluations_returns_records(self):
        self.engine.evaluate_asset("a", "Confidential", True, True)
        recs = self.engine.list_evaluations()
        assert len(recs) == 1
        assert recs[0].asset_id == "a"
        assert recs[0].compliant is True

    def test_list_evaluations_is_copy(self):
        self.engine.evaluate_asset("a", "Confidential", True, True)
        recs1 = self.engine.list_evaluations()
        recs2 = self.engine.list_evaluations()
        assert recs1 is not recs2


# ---------------------------------------------------------------------------
# ConfidentialityC1Engine — violation paths
# ---------------------------------------------------------------------------

class TestConfidentialityC1EngineViolations:
    """Tests for each violation condition."""

    def setup_method(self):
        self.engine = ConfidentialityC1Engine()

    def test_empty_asset_id_is_violation(self):
        result = self.engine.evaluate_asset(
            asset_id="",
            classification_label="Confidential",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "asset_id" in result.reason

    def test_whitespace_asset_id_is_violation(self):
        result = self.engine.evaluate_asset(
            asset_id="   ",
            classification_label="Confidential",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "asset_id" in result.reason

    def test_empty_classification_label_is_violation(self):
        result = self.engine.evaluate_asset(
            asset_id="asset-001",
            classification_label="",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "classification_label" in result.reason

    def test_whitespace_label_is_violation(self):
        result = self.engine.evaluate_asset(
            asset_id="asset-001",
            classification_label="  ",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "classification_label" in result.reason

    def test_policy_not_documented_is_violation(self):
        result = self.engine.evaluate_asset(
            asset_id="asset-001",
            classification_label="Confidential",
            policy_documented=False,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "policy" in result.reason

    def test_inventory_not_current_is_violation(self):
        result = self.engine.evaluate_asset(
            asset_id="asset-001",
            classification_label="Confidential",
            policy_documented=True,
            inventory_current=False,
        )
        assert result.compliant is False
        assert "inventory" in result.reason

    def test_violation_increments_counter(self):
        self.engine.evaluate_asset("", "Confidential", True, True)
        self.engine.evaluate_asset("a", "", True, True)
        assert self.engine.violation_count() == 2
        assert self.engine.compliant_count() == 0

    def test_violation_stored_in_records(self):
        self.engine.evaluate_asset("asset-x", "", True, True)
        recs = self.engine.list_evaluations()
        assert len(recs) == 1
        assert recs[0].compliant is False
        assert recs[0].asset_id == "asset-x"


# ---------------------------------------------------------------------------
# ConfidentialityC1Engine — ControlViolationWriter integration
# ---------------------------------------------------------------------------

class TestConfidentialityC1EngineWriter:
    """Tests for ControlViolationWriter emission."""

    def test_violation_emits_to_writer(self):
        writer = MagicMock()
        engine = ConfidentialityC1Engine(control_writer=writer)
        engine.evaluate_asset("asset-001", "", True, True)
        writer.write.assert_called_once()
        call_kwargs = writer.write.call_args[1]
        assert call_kwargs["violation"].control_id == "SOC2-CONF-C1"

    def test_compliant_does_not_emit(self):
        writer = MagicMock()
        engine = ConfidentialityC1Engine(control_writer=writer)
        engine.evaluate_asset("asset-001", "Confidential", True, True)
        writer.write.assert_not_called()

    def test_no_writer_does_not_raise_on_violation(self):
        engine = ConfidentialityC1Engine(control_writer=None)
        result = engine.evaluate_asset("asset-001", "", True, True)
        assert result.compliant is False

    def test_emit_violation_skips_when_module_unavailable(self):
        writer = MagicMock()
        engine = ConfidentialityC1Engine(control_writer=writer)
        with patch(
            "runtime.compliance.soc2.confidentiality_c1._CONTROL_VIOLATION_AVAILABLE",
            False,
        ):
            engine._emit_violation("asset-x", "some reason")
        writer.write.assert_not_called()

    def test_multiple_violations_emit_multiple_times(self):
        writer = MagicMock()
        engine = ConfidentialityC1Engine(control_writer=writer)
        engine.evaluate_asset("a", "", True, True)
        engine.evaluate_asset("b", "Label", False, True)
        assert writer.write.call_count == 2

    def test_violation_record_fields(self):
        writer = MagicMock()
        engine = ConfidentialityC1Engine(control_writer=writer)
        engine.evaluate_asset("asset-z", "", True, True)
        record = writer.write.call_args[1]["violation"]
        assert record.control_id == "SOC2-CONF-C1"
        assert record.actor_id == "asset-z"
        assert record.violation_type == "confidential_information_identification_violation"
        assert record.blocked is False
        assert record.consequence_owner == "Engineering"


# ---------------------------------------------------------------------------
# ConfidentialityC1Engine — CONTROL_ID constant
# ---------------------------------------------------------------------------

class TestConfidentialityC1EngineConstant:
    def test_control_id(self):
        assert ConfidentialityC1Engine.CONTROL_ID == "SOC2-CONF-C1"
