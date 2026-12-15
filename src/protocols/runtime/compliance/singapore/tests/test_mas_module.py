# coding: utf-8
"""
Tests for runtime/compliance/singapore/mas_module.py -- WQ-UNI-3068.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.singapore.mas_module import (
    record_mas_governance,
    assess_fairness,
    assess_explainability,
    assess_accountability,
    get_mas_governance_record,
    MASGovernanceGap,
    MASExplainabilityGap,
    MASFairnessGap,
    MASAccountabilityGap,
    configure_mas_control_writer,
    _emit_mas_violation,
)
from src.protocols.runtime.compliance.singapore.schema import MASGovernanceRecord


class TestMASGovernanceRegistration:
    """Tests for MAS governance record registration."""

    def test_record_governance_non_financial(self):
        """MAS record for non-financial entity is stored but not enforced."""
        record = MASGovernanceRecord(
            entity_id="entity-non-fin",
            fairness_assessment="not_assessed",
            explainability_assessment="not_assessed",
            accountability_assessment="not_assessed",
            governance_framework_ref="",
            model_risk_alignment="",
        )
        record_mas_governance(record, is_financial_services=False)

        result = get_mas_governance_record("entity-non-fin")
        assert result is not None
        assert result.entity_id == "entity-non-fin"

    def test_record_governance_financial_compliant(self):
        """MAS record for fully compliant financial entity succeeds."""
        record = MASGovernanceRecord(
            entity_id="entity-fin-compliant",
            fairness_assessment="compliant",
            explainability_assessment="compliant",
            accountability_assessment="compliant",
            governance_framework_ref="MAS-GOV-FW-001",
            model_risk_alignment="aligned",
        )
        record_mas_governance(record, is_financial_services=True)

        result = get_mas_governance_record("entity-fin-compliant")
        assert result is not None
        assert result.fairness_assessment == "compliant"

    def test_record_financial_missing_governance_framework_raises(self):
        """Financial entity without governance framework raises MASGovernanceGap."""
        record = MASGovernanceRecord(
            entity_id="entity-no-gov",
            fairness_assessment="compliant",
            explainability_assessment="compliant",
            accountability_assessment="compliant",
            governance_framework_ref="",
            model_risk_alignment="",
        )
        with pytest.raises(MASGovernanceGap):
            record_mas_governance(record, is_financial_services=True)

    def test_record_financial_fairness_non_compliant_raises(self):
        """Financial entity with non-compliant fairness raises MASFairnessGap."""
        record = MASGovernanceRecord(
            entity_id="entity-bad-fairness",
            fairness_assessment="non_compliant",
            explainability_assessment="compliant",
            accountability_assessment="compliant",
            governance_framework_ref="MAS-GOV-FW-002",
            model_risk_alignment="aligned",
        )
        with pytest.raises(MASFairnessGap):
            record_mas_governance(record, is_financial_services=True)

    def test_record_financial_explainability_non_compliant_raises(self):
        """Financial entity with non-compliant explainability raises MASExplainabilityGap."""
        record = MASGovernanceRecord(
            entity_id="entity-bad-explain",
            fairness_assessment="compliant",
            explainability_assessment="non_compliant",
            accountability_assessment="compliant",
            governance_framework_ref="MAS-GOV-FW-003",
            model_risk_alignment="aligned",
        )
        with pytest.raises(MASExplainabilityGap):
            record_mas_governance(record, is_financial_services=True)

    def test_record_financial_accountability_non_compliant_raises(self):
        """Financial entity with non-compliant accountability raises MASAccountabilityGap."""
        record = MASGovernanceRecord(
            entity_id="entity-bad-account",
            fairness_assessment="compliant",
            explainability_assessment="compliant",
            accountability_assessment="non_compliant",
            governance_framework_ref="MAS-GOV-FW-004",
            model_risk_alignment="aligned",
        )
        with pytest.raises(MASAccountabilityGap):
            record_mas_governance(record, is_financial_services=True)

    def test_record_financial_partial_compliance(self):
        """Financial entity with partial compliance stores record with advisory violations."""
        record = MASGovernanceRecord(
            entity_id="entity-partial",
            fairness_assessment="partially_compliant",
            explainability_assessment="partially_compliant",
            accountability_assessment="partially_compliant",
            governance_framework_ref="MAS-GOV-FW-005",
            model_risk_alignment="partial",
        )
        record_mas_governance(record, is_financial_services=True)

        result = get_mas_governance_record("entity-partial")
        assert result is not None
        assert result.fairness_assessment == "partially_compliant"


class TestMASQuery:
    """Tests for MAS query operations."""

    def test_get_mas_governance_record_not_found(self):
        """Returns None for unregistered entity."""
        result = get_mas_governance_record("nonexistent")
        assert result is None


class TestMASAssessmentFunctions:
    """Tests for individual MAS assessment functions."""

    def test_assess_fairness(self):
        """assess_fairness returns the result from assessment dict."""
        result = assess_fairness({
            "entity_id": "entity-fairness",
            "result": "compliant",
        })
        assert result == "compliant"

    def test_assess_fairness_default(self):
        """assess_fairness returns 'not_assessed' when no result key."""
        result = assess_fairness({
            "entity_id": "entity-fairness-default",
        })
        assert result == "not_assessed"

    def test_assess_explainability(self):
        """assess_explainability returns the result from assessment dict."""
        result = assess_explainability({
            "entity_id": "entity-explain",
            "result": "partially_compliant",
        })
        assert result == "partially_compliant"

    def test_assess_accountability(self):
        """assess_accountability returns the result from assessment dict."""
        result = assess_accountability({
            "entity_id": "entity-account",
            "result": "non_compliant",
        })
        assert result == "non_compliant"


class TestMASControlViolationWriter:
    """Tests for ControlViolationWriter wiring."""

    def test_emit_violation_no_writer(self):
        """_emit_mas_violation is no-op when no writer configured."""
        _emit_mas_violation(
            entity_id="test-entity-mas",
            violation_type="sg_mas_test",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_mas_violation writes violation record when writer configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-mas-001"

        import runtime.compliance.singapore.mas_module as mod
        with patch.object(mod, "_mas_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_mas_violation(
                    entity_id="test-entity-mas-cv",
                    violation_type="sg_mas_test",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040d"
        assert record.violation_type == "sg_mas_test"
        assert record.actor_id == "test-entity-mas-cv"

    def test_configure_control_writer(self):
        """configure_mas_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_mas_control_writer(mock_writer)
        import runtime.compliance.singapore.mas_module as mod
        assert mod._mas_control_writer is mock_writer


# ---------------------------------------------------------------------------
# WQ-ATTEST-24: mas_module 87% -> >=90% — event-emission bodies via mocked log.
# ---------------------------------------------------------------------------

class TestMASEventEmission:
    def _log(self):
        log = MagicMock(); log.append_event.return_value = "evt-1"; return log

    def test_record_governance_emits_event(self):
        log = self._log()
        with patch("runtime.compliance.singapore.mas_module._get_event_log", return_value=log):
            record_mas_governance(MASGovernanceRecord(
                entity_id="ent-emit", fairness_assessment="compliant",
                explainability_assessment="compliant", accountability_assessment="compliant",
                governance_framework_ref="FW", model_risk_alignment="aligned",
            ), is_financial_services=True)
        assert any(c.kwargs.get("event_type") == "sg_mas_governance_recorded"
                   for c in log.append_event.call_args_list)

    def test_assess_fairness_explainability_accountability_emit(self):
        log = self._log()
        with patch("runtime.compliance.singapore.mas_module._get_event_log", return_value=log):
            assert assess_fairness({"entity_id": "e", "result": "compliant"}) == "compliant"
            assert assess_explainability({"entity_id": "e", "result": "compliant"}) == "compliant"
            assert assess_accountability({"entity_id": "e", "result": "compliant"}) == "compliant"
        types = {c.kwargs.get("event_type") for c in log.append_event.call_args_list}
        assert {"sg_mas_fairness_assessed","sg_mas_explainability_assessed","sg_mas_accountability_assessed"} <= types
