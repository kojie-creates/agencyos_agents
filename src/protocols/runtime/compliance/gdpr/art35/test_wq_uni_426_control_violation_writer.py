"""
ControlViolationWriter wiring tests for GDPR Art 35 DPIA Engine — WQ-UNI-426.

Tests:
  - test_violation_path: stage returns BLOCKED -> writer.write() called
  - test_compliant_path: stage returns COMPLETED -> writer.write() not called
  - test_none_writer: writer=None -> no crash
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock
from datetime import datetime, timezone

from src.protocols.runtime.compliance.gdpr.art35.engine import DPIAWorkflowEngine
from src.protocols.runtime.compliance.gdpr.art35.schema import (
    DPIAStage,
    StageStatus,
)
from src.protocols.runtime.compliance.gdpr.art35.triggers import (
    DPIARequirementResult,
    DPIARequirementStatus,
    TriggerCriterion,
)
from src.protocols.runtime.compliance.gdpr.art35.stages import (
    Stage1Input,
    Stage2Input,
)


class TestArt35ControlViolationWriter:
    """WQ-UNI-426: DPIAWorkflowEngine control_violation_writer wiring."""

    def _start_workflow(self, engine: DPIAWorkflowEngine) -> str:
        """Start a DPIA workflow that is required."""
        trigger_result = DPIARequirementResult(
            processing_activity_id="pa-001",
            status=DPIARequirementStatus.REQUIRED,
            trigger_criteria=(TriggerCriterion.SYSTEMATIC_MONITORING,),
        )
        workflow_id = engine.start_from_trigger(
            processing_activity_id="pa-001",
            trigger_result=trigger_result,
        )
        return workflow_id

    # ---- Violation path: stage returns BLOCKED ----

    def test_violation_path(self):
        """Stage returns BLOCKED -> writer.write() is called."""
        mock_writer = MagicMock()
        engine = DPIAWorkflowEngine()
        engine.set_control_writer(mock_writer)

        workflow_id = self._start_workflow(engine)

        # Stage 1 with empty data_categories -> BLOCKED
        stage1_input = Stage1Input(
            processing_activity_id="pa-001",
            data_categories=[],  # empty -> BLOCKED by describe_processing gate
            processing_operations=["storage"],
            purpose="service_delivery",
            retention_period="2_years",
        )

        result = engine.advance(workflow_id, stage1_input)

        # Stage should be BLOCKED
        assert result.status == StageStatus.BLOCKED

        # writer.write() should have been called
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args[1]
        violation = call_kwargs["violation"]
        assert violation.control_id == "UCL-036"
        assert violation.violation_type == "gdpr_art35_dpia_violation"
        assert violation.actor_id == "pa-001"
        assert violation.rule_id == "art35-stage-block"

    # ---- Compliant path: stage returns COMPLETED ----

    def test_compliant_path(self):
        """Stage returns COMPLETED -> writer.write() is not called."""
        mock_writer = MagicMock()
        engine = DPIAWorkflowEngine()
        engine.set_control_writer(mock_writer)

        workflow_id = self._start_workflow(engine)

        # Stage 1 with valid data -> COMPLETED
        stage1_input = Stage1Input(
            processing_activity_id="pa-001",
            data_categories=["operational"],
            processing_operations=["storage"],
            purpose="service_delivery",
            retention_period="2_years",
        )

        result = engine.advance(workflow_id, stage1_input)

        # Stage should be COMPLETED
        assert result.status == StageStatus.COMPLETED

        # writer.write() should NOT have been called
        mock_writer.write.assert_not_called()

    # ---- None writer ----

    def test_none_writer(self):
        """writer=None -> no crash."""
        engine = DPIAWorkflowEngine()
        engine.set_control_writer(None)

        workflow_id = self._start_workflow(engine)

        # Stage 1 with empty data_categories -> BLOCKED
        stage1_input = Stage1Input(
            processing_activity_id="pa-001",
            data_categories=[],  # empty -> BLOCKED
            processing_operations=["storage"],
            purpose="service_delivery",
            retention_period="2_years",
        )

        # Should not raise
        result = engine.advance(workflow_id, stage1_input)
        assert result.status == StageStatus.BLOCKED
