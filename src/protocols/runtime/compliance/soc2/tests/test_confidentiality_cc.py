# WQ-UNI-451
"""
Tests for runtime/compliance/soc2/confidentiality_cc.py — WQ-UNI-451.

Coverage target: 100%
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.soc2.confidentiality_c1 import (
    ComplianceResult,
    ConfidentialityC1Engine,
)
from src.protocols.runtime.compliance.soc2.confidentiality_cc import (
    ConfidentialityCC,
    ConfidentialityCCReport,
)


# ---------------------------------------------------------------------------
# ConfidentialityCCReport
# ---------------------------------------------------------------------------

class TestConfidentialityCCReport:
    """Tests for frozen ConfidentialityCCReport dataclass."""

    def _make_report(self, **overrides):
        defaults = dict(
            report_id="report-001",
            generated_at="2026-04-23T00:00:00+00:00",
            c1_evaluations=(),
            c1_compliant_count=0,
            c1_violation_count=0,
            c2_covered=True,
            overall_compliant=True,
        )
        defaults.update(overrides)
        return ConfidentialityCCReport(**defaults)

    def test_fields_present(self):
        rep = self._make_report()
        assert rep.report_id == "report-001"
        assert rep.generated_at == "2026-04-23T00:00:00+00:00"
        assert rep.c1_evaluations == ()
        assert rep.c1_compliant_count == 0
        assert rep.c1_violation_count == 0
        assert rep.c2_covered is True
        assert rep.overall_compliant is True

    def test_report_is_frozen(self):
        rep = self._make_report()
        with pytest.raises((AttributeError, TypeError)):
            rep.overall_compliant = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ConfidentialityCC — construction and accessors
# ---------------------------------------------------------------------------

class TestConfidentialityCCConstruction:
    """Tests for ConfidentialityCC construction and property accessors."""

    def test_c1_engine_property(self):
        c1 = ConfidentialityC1Engine()
        cc = ConfidentialityCC(c1_engine=c1)
        assert cc.c1_engine is c1

    def test_disposal_engine_property_when_provided(self):
        c1 = ConfidentialityC1Engine()
        disposal = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, disposal_engine=disposal)
        assert cc.disposal_engine is disposal

    def test_disposal_engine_property_when_none(self):
        c1 = ConfidentialityC1Engine()
        cc = ConfidentialityCC(c1_engine=c1)
        assert cc.disposal_engine is None

    def test_control_id_constant(self):
        assert ConfidentialityCC.CONTROL_ID == "SOC2-CONF-CC"


# ---------------------------------------------------------------------------
# ConfidentialityCC — evaluate_identification delegation
# ---------------------------------------------------------------------------

class TestConfidentialityCCEvaluateIdentification:
    """Tests for evaluate_identification — C1 delegation."""

    def setup_method(self):
        self.c1 = ConfidentialityC1Engine()
        self.cc = ConfidentialityCC(c1_engine=self.c1)

    def test_compliant_identification(self):
        result = self.cc.evaluate_identification(
            asset_id="asset-001",
            classification_label="Confidential",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is True
        assert result.reason == ""

    def test_violation_empty_label(self):
        result = self.cc.evaluate_identification(
            asset_id="asset-002",
            classification_label="",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "classification_label" in result.reason

    def test_violation_policy_not_documented(self):
        result = self.cc.evaluate_identification(
            asset_id="asset-003",
            classification_label="Restricted",
            policy_documented=False,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "policy" in result.reason

    def test_violation_inventory_not_current(self):
        result = self.cc.evaluate_identification(
            asset_id="asset-004",
            classification_label="Restricted",
            policy_documented=True,
            inventory_current=False,
        )
        assert result.compliant is False
        assert "inventory" in result.reason

    def test_violation_empty_asset_id(self):
        result = self.cc.evaluate_identification(
            asset_id="",
            classification_label="Confidential",
            policy_documented=True,
            inventory_current=True,
        )
        assert result.compliant is False
        assert "asset_id" in result.reason

    def test_delegates_to_c1_engine(self):
        """evaluate_identification delegates record storage to C1 engine."""
        self.cc.evaluate_identification("a", "Confidential", True, True)
        self.cc.evaluate_identification("b", "Restricted", True, True)
        assert self.c1.compliant_count() == 2


# ---------------------------------------------------------------------------
# ConfidentialityCC — ControlViolationWriter for CC-level violations
# ---------------------------------------------------------------------------

class TestConfidentialityCCWriter:
    """Tests for CC-level ControlViolationWriter emission."""

    def test_cc_violation_emits_to_writer_on_identification_failure(self):
        c1 = ConfidentialityC1Engine()
        writer = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, control_writer=writer)
        cc.evaluate_identification("asset-001", "", True, True)
        # At minimum one write call — may be two (C1 + CC)
        assert writer.write.called

    def test_cc_no_write_on_compliant(self):
        c1 = ConfidentialityC1Engine()
        writer = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, control_writer=writer)
        cc.evaluate_identification("asset-001", "Confidential", True, True)
        writer.write.assert_not_called()

    def test_cc_emit_skipped_when_no_writer(self):
        c1 = ConfidentialityC1Engine()
        cc = ConfidentialityCC(c1_engine=c1, control_writer=None)
        result = cc.evaluate_identification("asset-001", "", True, True)
        assert result.compliant is False  # No error raised

    def test_emit_cc_violation_skips_when_module_unavailable(self):
        c1 = ConfidentialityC1Engine()
        writer = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, control_writer=writer)
        with patch(
            "runtime.compliance.soc2.confidentiality_cc._CONTROL_VIOLATION_AVAILABLE",
            False,
        ):
            cc._emit_cc_violation("asset-x", "some reason")
        writer.write.assert_not_called()

    def test_cc_violation_record_control_id(self):
        c1 = ConfidentialityC1Engine()
        writer = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, control_writer=writer)
        # Emit CC-level violation directly
        cc._emit_cc_violation("asset-z", "test reason")
        record = writer.write.call_args[1]["violation"]
        assert record.control_id == "SOC2-CONF-CC"
        assert record.actor_id == "asset-z"
        assert record.violation_type == "confidentiality_cc_surface_violation"


# ---------------------------------------------------------------------------
# ConfidentialityCC — generate_report
# ---------------------------------------------------------------------------

class TestConfidentialityCCGenerateReport:
    """Tests for generate_report aggregation."""

    def test_empty_report_no_disposal(self):
        c1 = ConfidentialityC1Engine()
        cc = ConfidentialityCC(c1_engine=c1)
        report = cc.generate_report()
        assert isinstance(report, ConfidentialityCCReport)
        assert report.c1_evaluations == ()
        assert report.c1_compliant_count == 0
        assert report.c1_violation_count == 0
        assert report.c2_covered is False
        assert report.overall_compliant is False  # no C2 + no evals

    def test_report_with_disposal_no_evaluations(self):
        c1 = ConfidentialityC1Engine()
        disposal = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, disposal_engine=disposal)
        report = cc.generate_report()
        assert report.c2_covered is True
        assert report.overall_compliant is True  # no violations, C2 covered

    def test_report_with_violations_not_overall_compliant(self):
        c1 = ConfidentialityC1Engine()
        disposal = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, disposal_engine=disposal)
        cc.evaluate_identification("a", "", True, True)
        report = cc.generate_report()
        assert report.c1_violation_count == 1
        assert report.overall_compliant is False

    def test_report_with_compliant_evals_and_disposal(self):
        c1 = ConfidentialityC1Engine()
        disposal = MagicMock()
        cc = ConfidentialityCC(c1_engine=c1, disposal_engine=disposal)
        cc.evaluate_identification("a", "Confidential", True, True)
        cc.evaluate_identification("b", "Restricted", True, True)
        report = cc.generate_report()
        assert report.c1_compliant_count == 2
        assert report.c1_violation_count == 0
        assert report.c2_covered is True
        assert report.overall_compliant is True
        assert len(report.c1_evaluations) == 2

    def test_report_id_is_unique(self):
        c1 = ConfidentialityC1Engine()
        cc = ConfidentialityCC(c1_engine=c1)
        r1 = cc.generate_report()
        r2 = cc.generate_report()
        assert r1.report_id != r2.report_id

    def test_report_generated_at_is_string(self):
        c1 = ConfidentialityC1Engine()
        cc = ConfidentialityCC(c1_engine=c1)
        report = cc.generate_report()
        assert isinstance(report.generated_at, str)
        assert "T" in report.generated_at  # ISO format indicator
