"""
WQ-UNI-441 — Tests for GPAIGovernanceEngine.

Coverage targets:
  - evaluate_model_card: all required fields present → compliant
  - evaluate_model_card: each missing field → violation
  - evaluate_incident_report: all required fields present → compliant
  - evaluate_incident_report: each missing field → violation
  - control_writer.write() called on violation
  - control_writer=None does not raise on violation
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.gpai_governance import GPAIGovernanceEngine
from src.protocols.runtime.compliance.eu_ai_act.art52_transparency import ComplianceResult

_FULL_MODEL_CARD = {
    "model_name": "TestModel-v1",
    "training_data_summary": "Curated public datasets with copyright review.",
    "copyright_policy": "CC-BY-4.0 with commercial use allowed.",
    "capability_description": "Text classification and summarisation.",
}

_MODEL_CARD_REQUIRED = list(_FULL_MODEL_CARD.keys())

_FULL_INCIDENT_REPORT = {
    "incident_id": "INC-2026-001",
    "severity": "high",
    "description": "Model produced biased output under adversarial prompt.",
    "reported_at": "2026-04-23T10:00:00+00:00",
}

_INCIDENT_REPORT_REQUIRED = list(_FULL_INCIDENT_REPORT.keys())


class TestGPAIGovernanceEngineModelCard:
    def test_all_fields_present_is_compliant(self):
        engine = GPAIGovernanceEngine()
        result = engine.evaluate_model_card("model-x", _FULL_MODEL_CARD.copy())
        assert result.compliant is True
        assert result.reason == ""

    @pytest.mark.parametrize("missing_field", _MODEL_CARD_REQUIRED)
    def test_each_missing_field_triggers_violation(self, missing_field):
        card = {k: v for k, v in _FULL_MODEL_CARD.items() if k != missing_field}
        engine = GPAIGovernanceEngine()
        result = engine.evaluate_model_card("model-x", card)
        assert result.compliant is False
        assert missing_field in result.reason

    @pytest.mark.parametrize("missing_field", _MODEL_CARD_REQUIRED)
    def test_writer_called_on_model_card_violation(self, missing_field):
        writer = MagicMock()
        card = {k: v for k, v in _FULL_MODEL_CARD.items() if k != missing_field}
        engine = GPAIGovernanceEngine(control_writer=writer)
        engine.evaluate_model_card("model-x", card)
        writer.write.assert_called_once()

    @pytest.mark.parametrize("missing_field", _MODEL_CARD_REQUIRED)
    def test_writer_none_does_not_raise_on_model_card_violation(self, missing_field):
        card = {k: v for k, v in _FULL_MODEL_CARD.items() if k != missing_field}
        engine = GPAIGovernanceEngine(control_writer=None)
        result = engine.evaluate_model_card("model-x", card)
        assert result.compliant is False

    def test_no_writer_call_when_model_card_compliant(self):
        writer = MagicMock()
        engine = GPAIGovernanceEngine(control_writer=writer)
        engine.evaluate_model_card("model-x", _FULL_MODEL_CARD.copy())
        writer.write.assert_not_called()


class TestGPAIGovernanceEngineIncidentReport:
    def test_all_fields_present_is_compliant(self):
        engine = GPAIGovernanceEngine()
        result = engine.evaluate_incident_report("model-x", _FULL_INCIDENT_REPORT.copy())
        assert result.compliant is True
        assert result.reason == ""

    @pytest.mark.parametrize("missing_field", _INCIDENT_REPORT_REQUIRED)
    def test_each_missing_field_triggers_violation(self, missing_field):
        report = {k: v for k, v in _FULL_INCIDENT_REPORT.items() if k != missing_field}
        engine = GPAIGovernanceEngine()
        result = engine.evaluate_incident_report("model-x", report)
        assert result.compliant is False
        assert missing_field in result.reason

    @pytest.mark.parametrize("missing_field", _INCIDENT_REPORT_REQUIRED)
    def test_writer_called_on_incident_report_violation(self, missing_field):
        writer = MagicMock()
        report = {k: v for k, v in _FULL_INCIDENT_REPORT.items() if k != missing_field}
        engine = GPAIGovernanceEngine(control_writer=writer)
        engine.evaluate_incident_report("model-x", report)
        writer.write.assert_called_once()

    @pytest.mark.parametrize("missing_field", _INCIDENT_REPORT_REQUIRED)
    def test_writer_none_does_not_raise_on_incident_report_violation(self, missing_field):
        report = {k: v for k, v in _FULL_INCIDENT_REPORT.items() if k != missing_field}
        engine = GPAIGovernanceEngine(control_writer=None)
        result = engine.evaluate_incident_report("model-x", report)
        assert result.compliant is False

    def test_no_writer_call_when_incident_report_compliant(self):
        writer = MagicMock()
        engine = GPAIGovernanceEngine(control_writer=writer)
        engine.evaluate_incident_report("model-x", _FULL_INCIDENT_REPORT.copy())
        writer.write.assert_not_called()


class TestGPAIGovernanceEngineResultType:
    def test_model_card_returns_compliance_result_instance(self):
        engine = GPAIGovernanceEngine()
        result = engine.evaluate_model_card("model-x", _FULL_MODEL_CARD.copy())
        assert isinstance(result, ComplianceResult)

    def test_incident_report_returns_compliance_result_instance(self):
        engine = GPAIGovernanceEngine()
        result = engine.evaluate_incident_report("model-x", _FULL_INCIDENT_REPORT.copy())
        assert isinstance(result, ComplianceResult)
