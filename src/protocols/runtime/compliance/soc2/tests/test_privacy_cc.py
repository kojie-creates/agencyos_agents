# WQ-UNI-434
"""
Tests for runtime/compliance/soc2/privacy_cc.py -- WQ-UNI-434.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.soc2.privacy_cc import (
    PrivacyCCEngine,
    PrivacyCriterion,
    PrivacyCriterionRecord,
    PrivacyComplianceReport,
)


class TestPrivacyCriterionEnum:
    """Tests for PrivacyCriterion enumeration."""

    def test_all_criteria_present(self):
        """All 8 SOC 2 Privacy criteria are present."""
        expected = {
            "p1_notice", "p2_choice", "p3_collection",
            "p4_use_retention", "p5_access_disclosure",
            "p6_quality_integrity", "p7_monitoring_enforcement",
            "p8_risk_assessment",
        }
        actual = {c.value for c in PrivacyCriterion}
        assert actual == expected

    @pytest.mark.parametrize("criterion", list(PrivacyCriterion))
    def test_criterion_values(self, criterion):
        """Each criterion has a string value."""
        assert isinstance(criterion.value, str)
        assert len(criterion.value) > 0


class TestPrivacyCriterionRecord:
    """Tests for PrivacyCriterionRecord."""

    def test_record_fields(self):
        """PrivacyCriterionRecord has all required fields."""
        record = PrivacyCriterionRecord(
            criterion=PrivacyCriterion.P1_NOTICE,
            satisfied=True,
            evidence_ref="notice-v1",
            notes="Notice provided to users",
            assessed_at="2026-04-22T00:00:00Z",
        )
        assert record.criterion == PrivacyCriterion.P1_NOTICE
        assert record.satisfied is True
        assert record.evidence_ref == "notice-v1"
        assert record.notes == "Notice provided to users"
        assert record.assessed_at == "2026-04-22T00:00:00Z"


class TestPrivacyCCEngineInit:
    """Tests for PrivacyCCEngine initialization."""

    def test_init_with_defaults(self):
        """Engine initializes with no control_writer."""
        engine = PrivacyCCEngine()
        assert engine._control_writer is None
        assert engine.FRAMEWORK_ID == "SOC2-PRIVACY-CC"

    def test_init_with_control_writer(self):
        """Engine accepts optional control_writer."""
        mock_writer = MagicMock()
        engine = PrivacyCCEngine(control_writer=mock_writer)
        assert engine._control_writer is mock_writer


class TestSetCriterion:
    """Tests for set_criterion()."""

    def test_set_criterion_returns_record(self):
        """set_criterion returns a PrivacyCriterionRecord."""
        engine = PrivacyCCEngine()
        record = engine.set_criterion(
            criterion=PrivacyCriterion.P1_NOTICE,
            satisfied=True,
            evidence_ref="notice-evidence",
        )
        assert isinstance(record, PrivacyCriterionRecord)
        assert record.criterion == PrivacyCriterion.P1_NOTICE
        assert record.satisfied is True
        assert record.evidence_ref == "notice-evidence"

    def test_set_criterion_replaces_existing(self):
        """Setting the same criterion twice replaces the previous value."""
        engine = PrivacyCCEngine()
        engine.set_criterion(
            PrivacyCriterion.P1_NOTICE, True, "evidence-v1"
        )
        record2 = engine.set_criterion(
            PrivacyCriterion.P1_NOTICE, False, "evidence-v2", "Gap found"
        )
        assert record2.satisfied is False
        assert record2.evidence_ref == "evidence-v2"
        assert record2.notes == "Gap found"

    @pytest.mark.parametrize("criterion", list(PrivacyCriterion))
    def test_set_all_criteria(self, criterion):
        """All 8 criteria can be set."""
        engine = PrivacyCCEngine()
        record = engine.set_criterion(
            criterion=criterion,
            satisfied=True,
            evidence_ref=f"evidence-{criterion.value}",
        )
        assert record.criterion == criterion
        assert record.satisfied is True


class TestIsCompliant:
    """Tests for is_compliant()."""

    def test_is_compliant_no_criteria_returns_false(self):
        """is_compliant() returns False when no criteria set."""
        engine = PrivacyCCEngine()
        assert engine.is_compliant() is False

    def test_is_compliant_all_satisfied(self):
        """is_compliant() returns True when all criteria are satisfied."""
        engine = PrivacyCCEngine()
        for criterion in PrivacyCriterion:
            engine.set_criterion(criterion, True, "evidence")
        assert engine.is_compliant() is True

    def test_is_compliant_one_not_satisfied(self):
        """is_compliant() returns False when one criterion is not satisfied."""
        engine = PrivacyCCEngine()
        for criterion in PrivacyCriterion:
            if criterion == PrivacyCriterion.P1_NOTICE:
                engine.set_criterion(criterion, False, "evidence")
            else:
                engine.set_criterion(criterion, True, "evidence")
        assert engine.is_compliant() is False


class TestGenerateReport:
    """Tests for generate_report()."""

    def test_generate_report_all_satisfied(self):
        """Report with all criteria satisfied has overall_compliant=True."""
        engine = PrivacyCCEngine()
        for criterion in PrivacyCriterion:
            engine.set_criterion(criterion, True, "evidence")
        report = engine.generate_report("test-system")
        assert report.system_id == "test-system"
        assert report.overall_compliant is True
        assert len(report.criteria) == 8

    def test_generate_report_with_gap(self):
        """Report with a gap has overall_compliant=False."""
        engine = PrivacyCCEngine()
        for criterion in PrivacyCriterion:
            engine.set_criterion(criterion, True, "evidence")
        engine.set_criterion(PrivacyCriterion.P3_COLLECTION, False, "no-evidence")
        report = engine.generate_report("test-system-gap")
        assert report.overall_compliant is False

    def test_generate_report_has_timestamp(self):
        """Report has generated_at ISO8601 timestamp."""
        engine = PrivacyCCEngine()
        for criterion in PrivacyCriterion:
            engine.set_criterion(criterion, True, "evidence")
        report = engine.generate_report("test-system")
        assert report.generated_at is not None
        assert "T" in report.generated_at

    def test_generate_report_criteria_tuple(self):
        """Report criteria is a tuple (immutable)."""
        engine = PrivacyCCEngine()
        for criterion in PrivacyCriterion:
            engine.set_criterion(criterion, True, "evidence")
        report = engine.generate_report("test-system")
        assert isinstance(report.criteria, tuple)


class TestEmitViolation:
    """Tests for control_violation_writer integration."""

    def test_violation_not_emitted_when_compliant(self):
        """No violation emitted when all criteria satisfied."""
        mock_writer = MagicMock()
        engine = PrivacyCCEngine(control_writer=mock_writer)
        for criterion in PrivacyCriterion:
            engine.set_criterion(criterion, True, "evidence")
        engine.generate_report("test-system")
        mock_writer.write.assert_not_called()

    def test_violation_emitted_when_not_compliant(self):
        """Violation emitted when any criterion is not satisfied."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-privacy-cv-001"
        engine = PrivacyCCEngine(control_writer=mock_writer)
        engine.set_criterion(PrivacyCriterion.P1_NOTICE, True, "evidence")
        engine.set_criterion(PrivacyCriterion.P2_CHOICE, False, "no-evidence")
        engine.generate_report("test-system")

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-044"
        assert record.violation_type == "soc2_privacy_cc_violation"
        assert record.actor_id == "test-system"
        assert record.rule_id == "soc2-privacy-cc-gap"

    def test_violation_not_emitted_when_no_writer(self):
        """No violation emitted when control_writer is None."""
        engine = PrivacyCCEngine(control_writer=None)
        engine.set_criterion(PrivacyCriterion.P1_NOTICE, False, "evidence")
        # Should not raise
        report = engine.generate_report("test-system")
        assert report.overall_compliant is False

    def test_violation_fields_complete(self):
        """Violation record has all required fields."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-privacy-cv-002"
        engine = PrivacyCCEngine(control_writer=mock_writer)
        engine.set_criterion(PrivacyCriterion.P1_NOTICE, False, "evidence")
        engine.generate_report("test-system-p1")

        record = mock_writer.write.call_args.kwargs["violation"]
        assert record.control_id == "UCL-044"
        assert record.rule_id == "soc2-privacy-cc-gap"
        assert record.actor_id == "test-system-p1"
        assert record.violation_type == "soc2_privacy_cc_violation"
        assert record.detected_at is not None
        assert record.blocked is False
        assert record.consequence_owner == "Engineering"
        assert record.accountable_role == "Engineering"
        assert "Engineering" in record.ownership_basis


class TestPrivacyComplianceReportFields:
    """Tests for PrivacyComplianceReport fields."""

    def test_report_fields(self):
        """PrivacyComplianceReport has expected fields."""
        report = PrivacyComplianceReport(
            system_id="test-system",
            criteria=(),
            overall_compliant=True,
            generated_at="2026-04-22T00:00:00Z",
        )
        assert report.system_id == "test-system"
        assert report.overall_compliant is True
        assert report.generated_at == "2026-04-22T00:00:00Z"
