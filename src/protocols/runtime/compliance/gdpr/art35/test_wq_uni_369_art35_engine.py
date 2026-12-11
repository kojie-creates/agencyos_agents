"""
Tests for GDPR Art 35 DPIA Engine — WQ-UNI-369.
TDD: write tests before implementation.

DPIAWorkflowEngine — orchestrates all 7 stages + attestation.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.gdpr.art35.engine import (
    DPIAWorkflowEngine,
    DPIAWorkflowStatus,
    DPIAWorkflowError,
    StartDPIAError,
    AdvanceDPIAError,
)
from src.protocols.runtime.compliance.gdpr.art35.triggers import (
    DPIARequirementResult,
    DPIARequirementStatus,
    TriggerCriterion,
)


class TestDPIAWorkflowEngine:
    """DPIAWorkflowEngine — full workflow orchestration."""

    def test_engine_initializes_empty(self):
        engine = DPIAWorkflowEngine()
        assert engine.get_workflow_status("nonexistent") is None

    def test_start_dpia_from_trigger(self):
        from src.protocols.runtime.compliance.gdpr.art35.triggers import DPIARequirementResult, DPIARequirementStatus, TriggerCriterion

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_001",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.SYSTEMATIC_MONITORING],
        )

        workflow_id = engine.start_from_trigger(
            processing_activity_id="act_001",
            trigger_result=trigger_result,
        )

        assert workflow_id is not None
        status = engine.get_workflow_status(workflow_id)
        assert status == DPIAWorkflowStatus.INITIATED

    def test_start_dpia_not_required_raises(self):
        from src.protocols.runtime.compliance.gdpr.art35.triggers import DPIARequirementResult, DPIARequirementStatus

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_002",
            status=DPIARequirementStatus.NOT_REQUIRED,
            trigger_criteria=[],
        )

        with pytest.raises(StartDPIAError):
            engine.start_from_trigger(
                processing_activity_id="act_002",
                trigger_result=trigger_result,
            )

    def test_advance_stage_1(self):
        from src.protocols.runtime.compliance.gdpr.art35.stages import Stage1Input

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_003",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.VULNERABLE_SUBJECTS],
        )
        workflow_id = engine.start_from_trigger(
            processing_activity_id="act_003",
            trigger_result=trigger_result,
        )

        stage_input = Stage1Input(
            processing_activity_id="act_003",
            data_categories=["personal_data"],
            processing_operations=["collection"],
            purpose="youth_service",
            retention_period="2 years",
        )

        result = engine.advance(workflow_id, stage_input)
        assert result.status.value == "completed"

    def test_advance_accepts_any_stage_input_based_on_state(self):
        """Engine accepts stage input if it's the next expected stage."""
        from src.protocols.runtime.compliance.gdpr.art35.stages import Stage1Input, Stage3Input

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_004",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.SYSTEMATIC_MONITORING],
        )
        workflow_id = engine.start_from_trigger(
            processing_activity_id="act_004",
            trigger_result=trigger_result,
        )

        # Stage 1 — next expected is DESCRIBE_PROCESSING
        stage1_input = Stage1Input(
            processing_activity_id="act_004",
            data_categories=["personal_data"],
            processing_operations=["collection"],
            purpose="monitoring",
            retention_period="2 years",
        )
        result = engine.advance(workflow_id, stage1_input)
        # Stage 1 returns COMPLETED (auto-generated risks from storage/collection ops)
        assert result.status.value == "completed"

    def test_get_workflow_returns_record(self):
        from src.protocols.runtime.compliance.gdpr.art35.stages import Stage1Input, Stage2Input
        from src.protocols.runtime.compliance.gdpr.art35.schema import ProcessingDescription

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_005",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.PROFILING_LEGAL_SIGNIFICANT],
        )
        workflow_id = engine.start_from_trigger(
            processing_activity_id="act_005",
            trigger_result=trigger_result,
        )

        # Stage 1
        stage1_input = Stage1Input(
            processing_activity_id="act_005",
            data_categories=["personal_data"],
            processing_operations=["profiling"],
            purpose="credit_decision",
            retention_period="5 years",
        )
        engine.advance(workflow_id, stage1_input)

        # Stage 2
        desc = ProcessingDescription(
            processing_activity_id="act_005",
            data_categories=["personal_data"],
            processing_operations=["profiling"],
            purpose="credit_decision",
            retention_period="5 years",
        )
        stage2_input = Stage2Input(
            processing_description=desc,
            justification="Necessary for credit risk assessment — legal obligation",
            necessity_basis="legal_obligation",
        )
        result = engine.advance(workflow_id, stage2_input)
        assert result.status.value == "completed"

    def test_blocked_stage_returns_blocked_result(self):
        from src.protocols.runtime.compliance.gdpr.art35.stages import Stage1Input

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_006",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.LARGE_SCALE_SPECIAL_CATEGORY],
        )
        workflow_id = engine.start_from_trigger(
            processing_activity_id="act_006",
            trigger_result=trigger_result,
        )

        # Missing required fields → blocked
        stage1_input = Stage1Input(
            processing_activity_id="act_006",
            data_categories=[],  # required
            processing_operations=["collection"],
            purpose="health",
            retention_period="",  # required
        )
        result = engine.advance(workflow_id, stage1_input)
        assert result.status.value == "blocked"

    def test_complete_all_stages_produces_attestation(self):
        """Full workflow: stages 1-8 with all required mitigations."""
        from src.protocols.runtime.compliance.gdpr.art35.stages import (
            Stage1Input, Stage2Input, Stage3Input, Stage4Input,
            Stage5Input, Stage6Input, Stage8Input,
        )
        from src.protocols.runtime.compliance.gdpr.art35.schema import (
            ProcessingDescription, Risk, RiskAssessment,
            MitigationMeasure, DPIAStage, StageStatus, StageResult,
            RiskLevel, Likelihood, Severity, DPOOpinion,
        )

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_full_001",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.LARGE_SCALE_SPECIAL_CATEGORY],
        )
        workflow_id = engine.start_from_trigger(
            processing_activity_id="act_full_001",
            trigger_result=trigger_result,
        )

        # Stage 1
        s1 = engine.advance(workflow_id, Stage1Input(
            processing_activity_id="act_full_001",
            data_categories=["health_data"],
            processing_operations=["storage", "analysis"],
            purpose="medical research",
            retention_period="10 years",
        ))
        assert s1.status.value == "completed"

        # Stage 2
        desc = engine._workflows[workflow_id].processing_description
        s2 = engine.advance(workflow_id, Stage2Input(
            processing_description=desc,
            justification="Necessary for medical research with appropriate safeguards",
            necessity_basis="legal_obligation",
        ))
        assert s2.status.value == "completed"

        # Stage 3
        s3 = engine.advance(workflow_id, Stage3Input(
            processing_description=desc,
            additional_risk_factors=["cross_border_transfer"],
        ))
        assert s3.status.value == "completed"
        risks = s3.output.get("risks", [])
        assert len(risks) >= 1

        # Stage 4
        s4 = engine.advance(workflow_id, Stage4Input(
            processing_description=desc,
            risks=risks,
        ))
        assert s4.status.value == "completed"
        assessments = s4.output.get("risk_assessments", [])

        # Stage 5 - provide mitigations for ALL non-low risks
        non_low = [a for a in assessments if a.initial_risk_level not in (RiskLevel.LOW,)]
        mitigations = [
            MitigationMeasure(
                measure_id=f"mm_{a.risk_id}",
                risk_ids=[a.risk_id],
                description=f"Mitigation for {a.risk_id}",
                owner="security_team",
                evidence_ref="doc://policy.pdf",
                verification_method="annual_audit",
            )
            for a in non_low
        ]
        s5 = engine.advance(workflow_id, Stage5Input(
            processing_description=desc,
            risk_assessments=assessments,
            proposed_mitigations=mitigations,
        ))
        assert s5.status.value == "completed", f"Stage 5 blocked: {s5.block_reason}"
        output_mitigations = s5.output.get("mitigation_measures", [])
        assert len(output_mitigations) >= len(non_low)

        # Stage 6
        s6 = engine.advance(workflow_id, Stage6Input(
            processing_description=desc,
            risk_assessments=assessments,
            mitigation_measures=output_mitigations,
        ))
        assert s6.status.value == "completed"
        residual = s6.output.get("residual_risk_assessments", [])

        # Check if DPO consultation was needed
        stage7_needed = any(
            r.residual_risk_level == RiskLevel.CRITICAL
            for r in residual
        )

        # Stage 8
        stage_results = engine._workflows[workflow_id].stage_results
        s8 = engine.advance(workflow_id, Stage8Input(
            processing_activity_id="act_full_001",
            stage_results=stage_results,
            risk_assessments=assessments,
            mitigation_measures=output_mitigations,
            residual_risks=residual,
            dpo_opinion=DPOOpinion(dpo_id="dpo_001", opinion="approved", notes="")
            if not stage7_needed else None,
            overall_assessment="medium_risk",
        ))
        assert s8.status.value == "completed", f"Stage 8 blocked: {s8.block_reason}"

    def test_get_workflow_returns_record(self):
        from src.protocols.runtime.compliance.gdpr.art35.triggers import DPIARequirementResult, DPIARequirementStatus, TriggerCriterion

        engine = DPIAWorkflowEngine()
        trigger_result = DPIARequirementResult(
            processing_activity_id="act_007",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=[TriggerCriterion.SYSTEMATIC_MONITORING],
        )
        workflow_id = engine.start_from_trigger(
            processing_activity_id="act_007",
            trigger_result=trigger_result,
        )

        record = engine.get_workflow(workflow_id)
        assert record.workflow_id == workflow_id
        assert record.processing_activity_id == "act_007"
        assert len(record.trigger_criteria) == 1
        assert record.trigger_criteria[0] == TriggerCriterion.SYSTEMATIC_MONITORING

    def test_list_workflows(self):
        engine = DPIAWorkflowEngine()
        assert len(engine.list_workflows()) == 0


class TestDPIAWorkflowStatus:
    def test_status_values(self):
        assert DPIAWorkflowStatus.INITIATED.value == "initiated"
        assert DPIAWorkflowStatus.IN_PROGRESS.value == "in_progress"
        assert DPIAWorkflowStatus.BLOCKED.value == "blocked"
        assert DPIAWorkflowStatus.COMPLETED.value == "completed"
        assert DPIAWorkflowStatus.ATTESTATION_READY.value == "attestation_ready"