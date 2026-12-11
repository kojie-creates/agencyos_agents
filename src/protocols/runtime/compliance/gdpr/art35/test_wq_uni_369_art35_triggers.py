"""
Tests for GDPR Art 35 DPIA Triggers — WQ-UNI-369.
TDD: write tests before implementation.

Nine trigger criteria per Art 35(1) + WP29 guidance:
1. Systematic monitoring of behaviour
2. Large-scale processing of special category data
3. Large-scale processing of data relating to criminal convictions
4. Public access processing at large scale
5. Profiling with legal/significant effects
6. Data minimization tech inference
7. Invisible processing / behavioral monitoring
8. Cross-border data transfers with inadequate safeguards
9. Vulnerable data subjects (children, mentally incapacitated)
"""

import pytest
from dataclasses import dataclass
from typing import List, Optional

from src.protocols.runtime.compliance.gdpr.art35.triggers import (
    DPIARequirementResult,
    DPIARequirementStatus,
    TriggerCriterion,
    is_dpia_required,
    DPIARequiredEvaluator,
)


@dataclass(frozen=True)
class ProcessingActivity:
    """Minimal processing activity for trigger testing."""
    processing_activity_id: str
    data_categories: tuple[str, ...]
    processing_operations: tuple[str, ...]
    is_systematic_monitoring: bool
    is_large_scale: bool
    involves_profiling: bool
    profiling_legal_significant_effect: bool
    uses_invisible_processing: bool
    involves_cross_border_transfer: bool
    transfer_adequacy: Optional[str]  # "adequate", "safeguards", "inadequate", None
    vulnerable_subjects: tuple[str, ...]  # e.g. "children", "mentally_incapacitated"
    purpose: str


class TestDPIARequirementStatus:
    def test_two_values(self):
        assert DPIARequirementStatus.REQUIRED in DPIARequirementStatus
        assert DPIARequirementStatus.NOT_REQUIRED in DPIARequirementStatus


class TestTriggerCriterion:
    def test_nine_criteria(self):
        assert len(TriggerCriterion) == 9

    def test_criterion_values(self):
        assert TriggerCriterion.SYSTEMATIC_MONITORING.value == "systematic_monitoring"
        assert TriggerCriterion.LARGE_SCALE_SPECIAL_CATEGORY.value == "large_scale_special_category"
        assert TriggerCriterion.LARGE_SCALE_CRIMINAL_DATA.value == "large_scale_criminal_data"
        assert TriggerCriterion.PUBLIC_ACCESS_LARGE_SCALE.value == "public_access_large_scale"
        assert TriggerCriterion.PROFILING_LEGAL_SIGNIFICANT.value == "profiling_legal_significant"
        assert TriggerCriterion.DATA_MINIMIZATION_INFERENCE.value == "data_minimization_inference"
        assert TriggerCriterion.INVISIBLE_PROCESSING.value == "invisible_processing"
        assert TriggerCriterion.CROSS_BORDER_INADEQUATE.value == "cross_border_inadequate"
        assert TriggerCriterion.VULNERABLE_SUBJECTS.value == "vulnerable_subjects"


class TestDPIARequirementResult:
    def test_not_required_empty_criteria(self):
        result = DPIARequirementResult(
            processing_activity_id="act_001",
            status=DPIARequirementStatus.NOT_REQUIRED,
            trigger_criteria=[],
        )
        assert result.status == DPIARequirementStatus.NOT_REQUIRED
        assert len(result.trigger_criteria) == 0

    def test_required_with_criteria(self):
        result = DPIARequirementResult(
            processing_activity_id="act_002",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.SYSTEMATIC_MONITORING, TriggerCriterion.VULNERABLE_SUBJECTS],
        )
        assert result.status == DPIARequirementStatus.REQUIRED
        assert len(result.trigger_criteria) == 2

    def test_to_dict(self):
        result = DPIARequirementResult(
            processing_activity_id="act_003",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.LARGE_SCALE_SPECIAL_CATEGORY],
        )
        d = result.to_dict()
        assert d["status"] == "required"
        assert len(d["trigger_criteria"]) == 1

    def test_summary_includes_all_criteria(self):
        result = DPIARequirementResult(
            processing_activity_id="act_004",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.SYSTEMATIC_MONITORING, TriggerCriterion.VULNERABLE_SUBJECTS],
        )
        summary = result.summary
        assert "systematic_monitoring" in summary
        assert "vulnerable_subjects" in summary


class TestIsDpiaRequired:
    """is_dpia_required() — top-level convenience function."""

    def test_standard_processing_not_required(self):
        activity = ProcessingActivity(
            processing_activity_id="act_001",
            data_categories=("personal_data",),
            processing_operations=("storage",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="operational",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.NOT_REQUIRED

    def test_systematic_monitoring_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_002",
            data_categories=("personal_data",),
            processing_operations=("collection",),
            is_systematic_monitoring=True,  # ← trigger
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="analytics",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.SYSTEMATIC_MONITORING in result.trigger_criteria

    def test_large_scale_special_category_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_003",
            data_categories=("health_data",),  # special category
            processing_operations=("processing",),
            is_systematic_monitoring=False,
            is_large_scale=True,  # ← trigger
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="healthcare",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.LARGE_SCALE_SPECIAL_CATEGORY in result.trigger_criteria

    def test_large_scale_criminal_data_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_004",
            data_categories=("criminal_conviction_data",),
            processing_operations=("processing",),
            is_systematic_monitoring=False,
            is_large_scale=True,  # ← trigger
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="justice",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.LARGE_SCALE_CRIMINAL_DATA in result.trigger_criteria

    def test_public_access_large_scale_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_005",
            data_categories=("personal_data",),
            processing_operations=("public_disclosure",),
            is_systematic_monitoring=False,
            is_large_scale=True,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="public_service",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.PUBLIC_ACCESS_LARGE_SCALE in result.trigger_criteria

    def test_profiling_legal_significant_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_006",
            data_categories=("personal_data",),
            processing_operations=("profiling",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=True,
            profiling_legal_significant_effect=True,  # ← trigger
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="credit_decision",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.PROFILING_LEGAL_SIGNIFICANT in result.trigger_criteria

    def test_profiling_legal_but_not_significant_not_trigger(self):
        activity = ProcessingActivity(
            processing_activity_id="act_007",
            data_categories=("personal_data",),
            processing_operations=("profiling",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=True,
            profiling_legal_significant_effect=False,  # not significant
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="marketing",
        )
        result = is_dpia_required(activity)
        # profiling alone without legal/significant effect is not a trigger
        assert TriggerCriterion.PROFILING_LEGAL_SIGNIFICANT not in result.trigger_criteria

    def test_data_minimization_inference_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_008",
            data_categories=("personal_data",),
            processing_operations=("inference",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="inference",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.DATA_MINIMIZATION_INFERENCE in result.trigger_criteria

    def test_invisible_processing_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_009",
            data_categories=("personal_data",),
            processing_operations=("collection",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=True,  # ← trigger
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="tracking",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.INVISIBLE_PROCESSING in result.trigger_criteria

    def test_cross_border_inadequate_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_010",
            data_categories=("personal_data",),
            processing_operations=("storage",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=True,
            transfer_adequacy="inadequate",  # ← trigger
            vulnerable_subjects=(),
            purpose="global_service",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.CROSS_BORDER_INADEQUATE in result.trigger_criteria

    def test_cross_border_with_adequate_safeguards_not_trigger(self):
        activity = ProcessingActivity(
            processing_activity_id="act_011",
            data_categories=("personal_data",),
            processing_operations=("storage",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=True,
            transfer_adequacy="adequate",  # adequate — not a trigger
            vulnerable_subjects=(),
            purpose="global_service",
        )
        result = is_dpia_required(activity)
        assert TriggerCriterion.CROSS_BORDER_INADEQUATE not in result.trigger_criteria

    def test_cross_border_with_safeguards_not_trigger(self):
        activity = ProcessingActivity(
            processing_activity_id="act_012",
            data_categories=("personal_data",),
            processing_operations=("storage",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=True,
            transfer_adequacy="safeguards",  # SCCs/BCRs — not a trigger
            vulnerable_subjects=(),
            purpose="global_service",
        )
        result = is_dpia_required(activity)
        assert TriggerCriterion.CROSS_BORDER_INADEQUATE not in result.trigger_criteria

    def test_vulnerable_subjects_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_013",
            data_categories=("personal_data",),
            processing_operations=("collection",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=("children",),  # ← trigger
            purpose="education",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert TriggerCriterion.VULNERABLE_SUBJECTS in result.trigger_criteria

    def test_mentally_incapacitated_triggers(self):
        activity = ProcessingActivity(
            processing_activity_id="act_014",
            data_categories=("health_data",),
            processing_operations=("processing",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=("mentally_incapacitated",),  # ← trigger
            purpose="healthcare",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED

    def test_multiple_triggers_accumulated(self):
        activity = ProcessingActivity(
            processing_activity_id="act_015",
            data_categories=("health_data", "biometric_data"),
            processing_operations=("collection", "storage", "profiling"),
            is_systematic_monitoring=True,
            is_large_scale=True,
            involves_profiling=True,
            profiling_legal_significant_effect=True,
            uses_invisible_processing=True,
            involves_cross_border_transfer=True,
            transfer_adequacy="inadequate",
            vulnerable_subjects=("children",),
            purpose="comprehensive_tracking",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.REQUIRED
        assert len(result.trigger_criteria) >= 3  # should hit many

    def test_special_category_not_large_scale_not_trigger(self):
        """Special category data without large scale is not a DPIA trigger."""
        activity = ProcessingActivity(
            processing_activity_id="act_016",
            data_categories=("health_data",),
            processing_operations=("processing",),
            is_systematic_monitoring=False,
            is_large_scale=False,  # not large scale
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="small_clinic",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.NOT_REQUIRED


class TestDPIARequiredEvaluator:
    """DPIARequiredEvaluator — full-featured evaluation class."""

    def test_evaluator_produces_result(self):
        evaluator = DPIARequiredEvaluator()
        activity = ProcessingActivity(
            processing_activity_id="act_eval_001",
            data_categories=("personal_data",),
            processing_operations=("collection",),
            is_systematic_monitoring=True,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="analytics",
        )
        result = evaluator.evaluate(activity)
        assert result.processing_activity_id == "act_eval_001"
        assert result.status == DPIARequirementStatus.REQUIRED

    def test_evaluator_default_functional(self):
        """is_dpia_required() uses the evaluator internally."""
        activity = ProcessingActivity(
            processing_activity_id="act_017",
            data_categories=("personal_data",),
            processing_operations=("collection",),
            is_systematic_monitoring=False,
            is_large_scale=False,
            involves_profiling=False,
            profiling_legal_significant_effect=False,
            uses_invisible_processing=False,
            involves_cross_border_transfer=False,
            transfer_adequacy=None,
            vulnerable_subjects=(),
            purpose="basic_service",
        )
        result = is_dpia_required(activity)
        assert result.status == DPIARequirementStatus.NOT_REQUIRED