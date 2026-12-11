"""
GDPR Art 35 DPIA Workflow Engine — WQ-UNI-369.

Orchestrates all 7 stages + attestation to produce DPIAAttestation artifact.

Usage::

    engine = DPIAWorkflowEngine()

    # Start from trigger evaluation result
    workflow_id = engine.start_from_trigger(
        processing_activity_id="act_001",
        trigger_result=is_dpia_required(activity),
    )

    # Advance through stages
    result = engine.advance(workflow_id, Stage1Input(...))
    result = engine.advance(workflow_id, Stage2Input(...))
    ...

    # Get attestation when complete
    attestation = engine.get_attestation(workflow_id)
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple

# WQ-UNI-426: Import control violation writer
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
except ImportError:
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.gdpr.art35.schema import (
    DPIAStage,
    StageStatus,
    StageResult,
    Risk,
    RiskAssessment,
    MitigationMeasure,
    ProcessingDescription,
    DPOOpinion,
    DPIAAttestation,
)
from src.protocols.runtime.compliance.gdpr.art35.triggers import (
    DPIARequirementResult,
    DPIARequirementStatus,
    TriggerCriterion,
)
from src.protocols.runtime.compliance.gdpr.art35.stages import (
    Stage1Input,
    Stage2Input,
    Stage3Input,
    Stage4Input,
    Stage5Input,
    Stage6Input,
    Stage8Input,
    describe_processing,
    assess_necessity_proportionality,
    identify_risks,
    evaluate_risks,
    define_mitigation_measures,
    re_evaluate_residual_risk,
    attest,
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class DPIAWorkflowError(Exception):
    """Base exception for DPIA workflow errors."""
    pass


class StartDPIAError(DPIAWorkflowError):
    """Raised when DPIA cannot be started (e.g., not required)."""
    pass


class AdvanceDPIAError(DPIAWorkflowError):
    """Raised when workflow stage cannot be advanced."""
    pass


# ---------------------------------------------------------------------------
# Workflow status
# ---------------------------------------------------------------------------

class DPIAWorkflowStatus(str, Enum):
    """Status of the overall DPIA workflow."""
    INITIATED = "initiated"          # DPIA started, no stages complete
    IN_PROGRESS = "in_progress"       # At least one stage complete
    BLOCKED = "blocked"               # A stage returned BLOCKED
    COMPLETED = "completed"           # All stages complete, attestation produced
    ATTESTATION_READY = "attestation_ready"  # Ready for attestation (Stage 8)


# ---------------------------------------------------------------------------
# Workflow record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DPIAWorkflowRecord:
    """
    Immutable record of a DPIA workflow instance.

    Fields:
        workflow_id: Unique identifier.
        processing_activity_id: Processing activity under assessment.
        status: Current workflow status.
        trigger_criteria: Criteria that triggered DPIA requirement.
        current_stage: Stage currently being worked on.
        stage_results: Map of stage → StageResult.
        processing_description: Stage 1 output.
        necessity_result: Stage 2 output.
        risks: Stage 3 output.
        risk_assessments: Stage 4 output.
        mitigation_measures: Stage 5 output.
        residual_risks: Stage 6 output.
        dpo_opinion: Stage 7 output.
        attestation: Final attestation (when completed).
        window_end: ISO8601 validity end.
        initiated_at: ISO8601 initiation time.
        completed_at: ISO8601 completion time (if completed).
    """
    workflow_id: str
    processing_activity_id: str
    status: DPIAWorkflowStatus
    trigger_criteria: Tuple[TriggerCriterion, ...]
    current_stage: DPIAStage
    stage_results: Dict[str, StageResult]
    processing_description: Optional[ProcessingDescription] = None
    necessity_result: Optional[object] = None
    risks: Optional[List[Risk]] = None
    risk_assessments: Optional[List[RiskAssessment]] = None
    mitigation_measures: Optional[List[MitigationMeasure]] = None
    residual_risks: Optional[List[RiskAssessment]] = None
    dpo_opinion: Optional[DPOOpinion] = None
    attestation: Optional[DPIAAttestation] = None
    window_end: Optional[str] = None
    initiated_at: Optional[str] = None
    completed_at: Optional[str] = None


# ---------------------------------------------------------------------------
# Workflow Engine
# ---------------------------------------------------------------------------

class DPIAWorkflowEngine:
    """
    Manages DPIA workflow lifecycle.

    Thread-safe: internal state protected by reentrant lock.

    Usage::

        engine = DPIAWorkflowEngine()
        workflow_id = engine.start_from_trigger("act_001", trigger_result)
        result = engine.advance(workflow_id, Stage1Input(...))
        ...
        attestation = engine.get_attestation(workflow_id)
    """

    # Stage sequence for enforcement
    _STAGE_SEQUENCE: Tuple[DPIAStage, ...] = (
        DPIAStage.DESCRIBE_PROCESSING,
        DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY,
        DPIAStage.IDENTIFY_RISKS,
        DPIAStage.EVALUATE_RISKS,
        DPIAStage.DEFINE_MITIGATION,
        DPIAStage.RE_EVALUATE_RESIDUAL_RISK,
        DPIAStage.DPO_CONSULTATION,
        DPIAStage.ATTEST,
    )

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._workflows: Dict[str, DPIAWorkflowRecord] = {}
        self._activity_to_workflow: Dict[str, str] = {}

    def start_from_trigger(
        self,
        processing_activity_id: str,
        trigger_result: DPIARequirementResult,
    ) -> str:
        """
        Start a DPIA workflow from a trigger evaluation result.

        Parameters
        ----------
        processing_activity_id: Processing activity identifier.
        trigger_result: DPIARequirementResult from is_dpia_required().

        Returns
        -------
        workflow_id: Unique workflow identifier.

        Raises
        ------
        StartDPIAError: If DPIA is not required.
        """
        if trigger_result.status != DPIARequirementStatus.REQUIRED:
            raise StartDPIAError(
                f"DPIA not required for '{processing_activity_id}' — "
                f"status is {trigger_result.status.value}"
            )

        workflow_id = f"dpia_wf_{processing_activity_id}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

        now = datetime.now(timezone.utc).isoformat()
        window_end = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()

        record = DPIAWorkflowRecord(
            workflow_id=workflow_id,
            processing_activity_id=processing_activity_id,
            status=DPIAWorkflowStatus.INITIATED,
            trigger_criteria=trigger_result.trigger_criteria,
            current_stage=DPIAStage.DESCRIBE_PROCESSING,
            stage_results={},
            initiated_at=now,
            window_end=window_end,
        )

        with self._lock:
            self._workflows[workflow_id] = record
            self._activity_to_workflow[processing_activity_id] = workflow_id

        return workflow_id

    def set_control_writer(self, control_writer: "ControlViolationWriter") -> None:
        """Set the control violation writer (WQ-UNI-426)."""
        self._control_writer = control_writer

    def _emit_violation(
        self,
        workflow_id: str,
        processing_activity_id: str,
        stage: str,
        block_reason: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art 35 DPIA stage blocks."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-036",
            rule_id="art35-stage-block",
            actor_id=processing_activity_id,
            violation_type="gdpr_art35_dpia_violation",
            detected_at=detected_at,
            blocked=True,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; Art 35 engine emission",
        )
        trace_id = f"art35-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def advance(self, workflow_id: str, stage_input) -> StageResult:
        """
        Advance workflow to the next stage.

        Parameters
        ----------
        workflow_id: Workflow identifier.
        stage_input: Stage-specific input dataclass.

        Returns
        -------
        StageResult: Result of stage execution (COMPLETED or BLOCKED).

        Raises
        ------
        AdvanceDPIAError: If workflow not found or wrong stage order.
        """
        with self._lock:
            if workflow_id not in self._workflows:
                raise AdvanceDPIAError(f"Workflow '{workflow_id}' not found")

            record = self._workflows[workflow_id]

            # Determine expected stage
            expected_stage = self._expected_next_stage(record)
            stage_name = expected_stage.value

            # Dispatch to stage handler
            if isinstance(stage_input, Stage1Input):
                result = describe_processing(stage_input)
            elif isinstance(stage_input, Stage2Input):
                result = assess_necessity_proportionality(stage_input)
            elif isinstance(stage_input, Stage3Input):
                result = identify_risks(stage_input)
            elif isinstance(stage_input, Stage4Input):
                result = evaluate_risks(stage_input)
            elif isinstance(stage_input, Stage5Input):
                result = define_mitigation_measures(stage_input)
            elif isinstance(stage_input, Stage6Input):
                result = re_evaluate_residual_risk(stage_input)
            elif isinstance(stage_input, Stage8Input):
                result = attest(stage_input)
            else:
                raise AdvanceDPIAError(f"Unknown stage input type: {type(stage_input)}")

            # Update workflow record
            updated_record = self._update_record(record, stage_name, result, stage_input)
            self._workflows[workflow_id] = updated_record

            # Emit violation when stage is BLOCKED
            if result.status == StageStatus.BLOCKED:
                detected_at = datetime.now(timezone.utc).isoformat()
                self._emit_violation(
                    workflow_id=workflow_id,
                    processing_activity_id=record.processing_activity_id,
                    stage=stage_name,
                    block_reason=result.block_reason or "unknown",
                    detected_at=detected_at,
                )

            return result

    def _expected_next_stage(self, record: DPIAWorkflowRecord) -> DPIAStage:
        """Determine the expected next stage given current state."""
        # If workflow is completed or attested, no further advance
        if record.status in (DPIAWorkflowStatus.COMPLETED, DPIAWorkflowStatus.ATTESTATION_READY):
            return DPIAStage.ATTEST  # already done

        # Find first non-completed stage
        for stage in self._STAGE_SEQUENCE:
            if stage.value not in record.stage_results:
                return stage
            result = record.stage_results[stage.value]
            if result.status != StageStatus.COMPLETED:
                return stage

        # All stages complete — return ATTEST
        return DPIAStage.ATTEST

    def _update_record(
        self,
        record: DPIAWorkflowRecord,
        stage_name: str,
        result: StageResult,
        stage_input,
    ) -> DPIAWorkflowRecord:
        """Update workflow record after stage completion."""
        now = datetime.now(timezone.utc).isoformat()
        new_stage_results = dict(record.stage_results)
        new_stage_results[stage_name] = result

        new_status = record.status
        new_current = record.current_stage
        new_processing_desc = record.processing_description
        new_necessity = record.necessity_result
        new_risks = record.risks
        new_assessments = record.risk_assessments
        new_mitigations = record.mitigation_measures
        new_residual = record.residual_risks
        new_dpo = record.dpo_opinion
        new_attestation = record.attestation
        new_completed_at = record.completed_at

        if result.status == StageStatus.COMPLETED:
            new_status = DPIAWorkflowStatus.IN_PROGRESS

            # Capture stage outputs
            if isinstance(stage_input, Stage1Input):
                new_processing_desc = result.output.get("processing_description")
            elif isinstance(stage_input, Stage2Input):
                new_necessity = result.output.get("necessity_result")
            elif isinstance(stage_input, Stage3Input):
                new_risks = result.output.get("risks", [])
            elif isinstance(stage_input, Stage4Input):
                new_assessments = result.output.get("risk_assessments", [])
            elif isinstance(stage_input, Stage5Input):
                new_mitigations = result.output.get("mitigation_measures", [])
            elif isinstance(stage_input, Stage6Input):
                new_residual = result.output.get("residual_risk_assessments", [])
                dpo_required = result.output.get("dpo_consultation_required", False)
                if dpo_required:
                    new_current = DPIAStage.DPO_CONSULTATION
                # If no DPO required, skip to ATTEST
                if not dpo_required and stage_name == DPIAStage.RE_EVALUATE_RESIDUAL_RISK.value:
                    new_current = DPIAStage.ATTEST
            elif isinstance(stage_input, Stage8Input):
                new_attestation = result.output.get("attestation")
                new_status = DPIAWorkflowStatus.COMPLETED
                new_completed_at = now

            # Advance current stage
            if stage_name == new_current.value:
                seq = list(self._STAGE_SEQUENCE)
                idx = seq.index(new_current) if new_current in seq else 0
                if idx + 1 < len(seq):
                    new_current = seq[idx + 1]

        elif result.status == StageStatus.BLOCKED:
            new_status = DPIAWorkflowStatus.BLOCKED

        return DPIAWorkflowRecord(
            workflow_id=record.workflow_id,
            processing_activity_id=record.processing_activity_id,
            status=new_status,
            trigger_criteria=record.trigger_criteria,
            current_stage=new_current,
            stage_results=new_stage_results,
            processing_description=new_processing_desc,
            necessity_result=new_necessity,
            risks=new_risks,
            risk_assessments=new_assessments,
            mitigation_measures=new_mitigations,
            residual_risks=new_residual,
            dpo_opinion=new_dpo,
            attestation=new_attestation,
            window_end=record.window_end,
            initiated_at=record.initiated_at,
            completed_at=new_completed_at,
        )

    def get_workflow_status(self, workflow_id: str) -> Optional[DPIAWorkflowStatus]:
        """Get workflow status by ID."""
        with self._lock:
            record = self._workflows.get(workflow_id)
            return record.status if record else None

    def get_workflow(self, workflow_id: str) -> Optional[DPIAWorkflowRecord]:
        """Get full workflow record by ID."""
        with self._lock:
            return self._workflows.get(workflow_id)

    def get_attestation(self, workflow_id: str) -> Optional[DPIAAttestation]:
        """Get attestation if workflow is complete."""
        with self._lock:
            record = self._workflows.get(workflow_id)
            return record.attestation if record else None

    def list_workflows(
        self,
        status: Optional[DPIAWorkflowStatus] = None,
    ) -> List[DPIAWorkflowRecord]:
        """List all workflows, optionally filtered by status."""
        with self._lock:
            workflows = list(self._workflows.values())
        if status:
            workflows = [w for w in workflows if w.status == status]
        return workflows

    def is_complete(self, workflow_id: str) -> bool:
        """Check if workflow is completed."""
        with self._lock:
            record = self._workflows.get(workflow_id)
            if not record:
                return False
            return record.status == DPIAWorkflowStatus.COMPLETED