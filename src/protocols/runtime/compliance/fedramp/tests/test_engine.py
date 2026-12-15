"""
WQ-UNI-3083 — FedRAMP assessment engine tests.

Verifies:
1. assess() with all satisfied -> overall status "satisfied".
2. assess() with gaps emits ControlViolationRecord.
3. assess() no gaps -> no violation emission.
4. Missing control_writer (None) does not crash with gaps.
5. Baseline selection: Low, Moderate, High produce expected control sets.
6. Single control assessment via assess_control().
7. Cross-reference lookup delegated to FedRAMPCrossReferenceEngine.
8. Report generation produces valid FedRAMPAssessmentResult.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.fedramp.controls import (
    get_controls_for_baseline,
)
from src.protocols.runtime.compliance.fedramp.engine import FedRAMPAssessmentEngine
from src.protocols.runtime.compliance.fedramp.schema import (
    FedRAMPAssessmentResult,
    FedRAMPBaseline,
    FedRAMPControl,
    FedRAMPControlStatus,
    FedRAMPPackageType,
)


class TestFedRAMPAssessmentEngine:
    """Test suite for FedRAMPAssessmentEngine."""

    def setup_method(self) -> None:
        self.engine = FedRAMPAssessmentEngine()

    # --- assess() ---

    def test_assess_all_satisfied(self) -> None:
        """All controls satisfied -> overall status satisfied."""
        baseline_controls = get_controls_for_baseline("low")
        assessments = tuple(
            (ctrl, FedRAMPControlStatus.SATISFIED)
            for ctrl in baseline_controls
        )
        result = self.engine.assess(
            system_id="test-001",
            baseline=FedRAMPBaseline.LOW,
            control_assessments=assessments,
        )
        assert result.overall_status == "satisfied"
        assert isinstance(result, FedRAMPAssessmentResult)
        assert result.assessment_id is not None

    def test_assess_with_gaps_emits_violation(self) -> None:
        """Partial/Failed assessments emit ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = FedRAMPAssessmentEngine(control_writer=mock_writer)

        baseline_controls = get_controls_for_baseline("low")
        assessments = tuple(
            (ctrl, FedRAMPControlStatus.NOT_SATISFIED)
            for ctrl in baseline_controls
        )
        result = engine.assess(
            system_id="test-002",
            baseline=FedRAMPBaseline.LOW,
            control_assessments=assessments,
        )
        assert result.overall_status == "not_satisfied"
        mock_writer._emit.assert_called_once()

    def test_assess_no_gap_no_violation(self) -> None:
        """No gaps -> no violation emission."""
        mock_writer = MagicMock()
        engine = FedRAMPAssessmentEngine(control_writer=mock_writer)

        baseline_controls = get_controls_for_baseline("low")
        assessments = tuple(
            (ctrl, FedRAMPControlStatus.SATISFIED)
            for ctrl in baseline_controls
        )
        result = engine.assess(
            system_id="test-003",
            baseline=FedRAMPBaseline.LOW,
            control_assessments=assessments,
        )
        assert result.overall_status == "satisfied"
        mock_writer._emit.assert_not_called()

    def test_missing_control_writer_no_crash(self) -> None:
        """control_writer=None does not crash when gaps detected."""
        engine = FedRAMPAssessmentEngine(control_writer=None)

        baseline_controls = get_controls_for_baseline("low")
        assessments = tuple(
            (ctrl, FedRAMPControlStatus.NOT_SATISFIED)
            for ctrl in baseline_controls
        )
        result = engine.assess(
            system_id="test-004",
            baseline=FedRAMPBaseline.LOW,
            control_assessments=assessments,
        )
        assert result is not None
        assert result.overall_status == "not_satisfied"

    def test_assess_defaults_not_assessed(self) -> None:
        """Default (no assessments provided) -> overall not_assessed."""
        result = self.engine.assess(
            system_id="test-005",
            baseline=FedRAMPBaseline.LOW,
        )
        assert result.overall_status == "not_assessed"

    def test_assess_partial_satisfied_detected(self) -> None:
        """Partially satisfied controls -> overall partially_satisfied."""
        baseline_controls = get_controls_for_baseline("low")
        assessments = tuple(
            (ctrl, FedRAMPControlStatus.PARTIALLY_SATISFIED)
            for ctrl in baseline_controls
        )
        result = self.engine.assess(
            system_id="test-006",
            baseline=FedRAMPBaseline.LOW,
            control_assessments=assessments,
        )
        assert result.overall_status == "partially_satisfied"

    def test_assess_return_type(self) -> None:
        """assess() returns a FedRAMPAssessmentResult with expected fields."""
        result = self.engine.assess(
            system_id="test-surface",
            baseline=FedRAMPBaseline.MODERATE,
            package_type=FedRAMPPackageType.PROVISIONAL_AUTHORIZATION,
            provider_name="Test Provider",
        )
        assert result.system_id == "test-surface"
        assert result.baseline == FedRAMPBaseline.MODERATE
        assert result.package_type == FedRAMPPackageType.PROVISIONAL_AUTHORIZATION
        assert result.provider_name == "Test Provider"
        assert result.assessed_at != ""
        assert result.cross_references is not None

    # --- assess_control() ---

    def test_assess_control_single(self) -> None:
        """assess_control returns (control, status) tuple."""
        ctrl, status = self.engine.assess_control(
            "AC-1", FedRAMPControlStatus.SATISFIED
        )
        assert ctrl.control_id == "AC-1"
        assert status == FedRAMPControlStatus.SATISFIED

    def test_assess_control_default_status(self) -> None:
        """assess_control defaults to NOT_ASSESSED."""
        ctrl, status = self.engine.assess_control("AC-1")
        assert status == FedRAMPControlStatus.NOT_ASSESSED

    def test_assess_control_raises_key_error(self) -> None:
        """assess_control raises KeyError for unknown control."""
        with pytest.raises(KeyError, match="Unknown FedRAMP/NIST control_id"):
            self.engine.assess_control("NONEXISTENT-99")

    # --- Cross-references ---

    def test_get_cross_references(self) -> None:
        """get_cross_references returns refs for known control."""
        refs = self.engine.get_cross_references("AC-2")
        assert len(refs) > 0
        assert any(r.target_framework == "SOC_2" for r in refs)

    def test_get_cross_references_filtered(self) -> None:
        """get_cross_references can be filtered by framework."""
        refs = self.engine.get_cross_references("AC-2", target_framework="ISO_27001")
        assert len(refs) > 0
        assert all(r.target_framework == "ISO_27001" for r in refs)

    def test_get_cross_references_unknown(self) -> None:
        """get_cross_references for unknown control returns empty tuple."""
        refs = self.engine.get_cross_references("NONEXISTENT-99")
        assert refs == ()

    def test_get_all_cross_references(self) -> None:
        """get_all_cross_references returns dict grouped by framework."""
        all_refs = self.engine.get_all_cross_references("AC-1")
        assert isinstance(all_refs, dict)
        assert "SOC_2" in all_refs
        assert "ISO_27001" in all_refs
        assert "NIST_CSF" in all_refs

    # --- Gap detection ---

    def test_detect_gaps_returns_gaps(self) -> None:
        """detect_gaps returns controls with non-satisfied statuses."""
        baseline_controls = get_controls_for_baseline("low")
        assessments = tuple(
            (ctrl, FedRAMPControlStatus.NOT_ASSESSED)
            for ctrl in baseline_controls
        )
        gaps = self.engine.detect_gaps(assessments)
        assert len(gaps) == len(baseline_controls)

    def test_detect_gaps_all_satisfied(self) -> None:
        """detect_gaps returns empty for all satisfied."""
        baseline_controls = get_controls_for_baseline("low")
        assessments = tuple(
            (ctrl, FedRAMPControlStatus.SATISFIED)
            for ctrl in baseline_controls
        )
        gaps = self.engine.detect_gaps(assessments)
        assert len(gaps) == 0

    # --- Report ---

    def test_generate_report_returns_assessment_result(self) -> None:
        """generate_report returns a FedRAMPAssessmentResult."""
        report = self.engine.generate_report(
            system_id="report-test",
            baseline=FedRAMPBaseline.HIGH,
        )
        assert isinstance(report, FedRAMPAssessmentResult)
        assert report.system_id == "report-test"
        assert report.baseline == FedRAMPBaseline.HIGH
        assert report.assessment_id is not None

    # --- Baseline selection ---

    def test_baseline_selection_low(self) -> None:
        """Low baseline includes only Low controls."""
        result = self.engine.assess(baseline=FedRAMPBaseline.LOW)
        low_ids = {c.control_id for c in get_controls_for_baseline("low")}
        assessed_ids = {c.control_id for c, _ in result.control_assessments}
        assert assessed_ids == low_ids

    def test_baseline_selection_moderate(self) -> None:
        """Moderate baseline includes Low + Moderate controls."""
        result = self.engine.assess(baseline=FedRAMPBaseline.MODERATE)
        moderate_ids = {c.control_id for c in get_controls_for_baseline("moderate")}
        assessed_ids = {c.control_id for c, _ in result.control_assessments}
        assert assessed_ids == moderate_ids

    def test_baseline_selection_high(self) -> None:
        """High baseline includes Low + Moderate + High controls."""
        result = self.engine.assess(baseline=FedRAMPBaseline.HIGH)
        high_ids = {c.control_id for c in get_controls_for_baseline("high")}
        assessed_ids = {c.control_id for c, _ in result.control_assessments}
        assert assessed_ids == high_ids

    # --- Introspection ---

    def test_list_controls(self) -> None:
        """list_controls returns all controls in catalogue."""
        controls = self.engine.list_controls()
        assert len(controls) >= 20

    def test_get_control_count(self) -> None:
        """get_control_count returns the catalogue size."""
        count = self.engine.get_control_count()
        assert count >= 20
