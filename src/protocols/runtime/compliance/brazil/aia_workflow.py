# coding: utf-8
"""
runtime/compliance/brazil/aia_workflow.py -- WQ-BRA-001

Brazil PL-2338/2023 Algorithmic Impact Assessment (AIA) Workflow Integration.

Provides integration between Brazil risk classification and the AIA workflow
system. When a system is classified as HIGH risk, this module handles:
    - AIA workflow initiation
    - Artifact collection tracking
    - Completion verification
    - Deployment gate enforcement

Design constraints:
    - Additive only -- does not modify existing workflow systems
    - AIA mandatory for all HIGH risk classifications
    - Deployment blocked until AIA completed for HIGH risk
    - All artifacts tracked with temporal validity
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.brazil.schema import (
    BrazilRiskLevel,
    BrazilClassificationResult,
    BrazilClassificationError,
    AIAWorkflowTrigger,
)


# ---------------------------------------------------------------------------
# AIA Workflow status enum
# ---------------------------------------------------------------------------


class AIAWorkflowStatus(str, Enum):
    """
    Status of AIA workflow progression.

    Values:
        INITIATED    -- AIA workflow triggered, not yet started.
        IN_PROGRESS  -- AIA assessment underway.
        UNDER_REVIEW -- AIA artifacts submitted, under regulatory review.
        COMPLETED    -- AIA completed and approved.
        BLOCKED      -- AIA blocked due to missing artifacts or issues.
        EXPIRED      -- AIA expired (validity period elapsed).
    """
    INITIATED = "initiated"
    IN_PROGRESS = "in_progress"
    UNDER_REVIEW = "under_review"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    EXPIRED = "expired"


# ---------------------------------------------------------------------------
# AIA Artifact types
# ---------------------------------------------------------------------------


class AIAArtifactType(str, Enum):
    """
    Types of AIA artifacts required under PL-2338/2023.

    Values:
        RIGHTS_IMPACT        -- Fundamental rights impact assessment.
        TRANSPARENCY_DOC     -- Algorithmic transparency documentation.
        BIAS_EVALUATION      -- Bias and fairness evaluation report.
        OVERSIGHT_MEASURES   -- Human oversight measures documentation.
        INCIDENT_RESPONSE    -- Incident response plan.
        THIRD_PARTY_AUDIT    -- Third-party audit report (enhanced AIA only).
        STAKEHOLDER_CONSULT  -- Stakeholder consultation record.
        MONITORING_PLAN      -- Continuous monitoring plan.
    """
    RIGHTS_IMPACT = "rights_impact"
    TRANSPARENCY_DOC = "transparency_doc"
    BIAS_EVALUATION = "bias_evaluation"
    OVERSIGHT_MEASURES = "oversight_measures"
    INCIDENT_RESPONSE = "incident_response"
    THIRD_PARTY_AUDIT = "third_party_audit"
    STAKEHOLDER_CONSULT = "stakeholder_consult"
    MONITORING_PLAN = "monitoring_plan"


# ---------------------------------------------------------------------------
# AIA Artifact record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AIAArtifact:
    """
    Immutable record of an AIA artifact submission.

    Fields:
        artifact_id:     Unique identifier for this artifact.
        artifact_type:   AIAArtifactType classification.
        system_id:       AI system this artifact relates to.
        submitted_at:    ISO8601 UTC timestamp of submission.
        submitted_by:    Identifier of submitting party.
        document_ref:    Reference to stored document (path, URL, or hash).
        status:          "submitted", "approved", "rejected", "pending_review".
        reviewer_notes:  Optional notes from reviewer.
    """
    artifact_id: str
    artifact_type: AIAArtifactType
    system_id: str
    submitted_at: str
    submitted_by: str
    document_ref: str
    status: str
    reviewer_notes: Optional[str] = None

    def __post_init__(self) -> None:
        valid_statuses = frozenset({"submitted", "approved", "rejected", "pending_review"})
        if self.status not in valid_statuses:
            raise BrazilClassificationError(
                f"artifact status must be one of {valid_statuses}, got '{self.status}'"
            )

    def to_dict(self) -> dict:
        return {
            "artifact_id": self.artifact_id,
            "artifact_type": self.artifact_type.value,
            "system_id": self.system_id,
            "submitted_at": self.submitted_at,
            "submitted_by": self.submitted_by,
            "document_ref": self.document_ref,
            "status": self.status,
            "reviewer_notes": self.reviewer_notes,
        }


# ---------------------------------------------------------------------------
# AIA Workflow record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AIAWorkflowRecord:
    """
    Immutable record of an AIA workflow instance.

    Fields:
        workflow_id:         Unique workflow identifier.
        system_id:           AI system under assessment.
        trigger_ref:         Reference to AIAWorkflowTrigger that initiated this.
        status:              Current AIAWorkflowStatus.
        required_artifacts:  Set of required AIAArtifactType values.
        submitted_artifacts: Map of artifact_type to submitted AIAArtifact.
        initiated_at:        ISO8601 UTC timestamp of workflow initiation.
        completed_at:        ISO8601 UTC timestamp of completion (if completed).
        deadline:            ISO8601 UTC deadline for completion.
        validity_until:      ISO8601 UTC date when AIA expires and re-assessment needed.
    """
    workflow_id: str
    system_id: str
    trigger_ref: str
    status: AIAWorkflowStatus
    required_artifacts: Tuple[AIAArtifactType, ...]
    submitted_artifacts: Tuple[AIAArtifact, ...]
    initiated_at: str
    completed_at: Optional[str]
    deadline: str
    validity_until: str

    def to_dict(self) -> dict:
        return {
            "workflow_id": self.workflow_id,
            "system_id": self.system_id,
            "trigger_ref": self.trigger_ref,
            "status": self.status.value,
            "required_artifacts": [a.value for a in self.required_artifacts],
            "submitted_artifacts": [a.to_dict() for a in self.submitted_artifacts],
            "initiated_at": self.initiated_at,
            "completed_at": self.completed_at,
            "deadline": self.deadline,
            "validity_until": self.validity_until,
        }


# ---------------------------------------------------------------------------
# AIA Workflow Engine
# ---------------------------------------------------------------------------


class AIAWorkflowEngine:
    """
    Manages AIA workflow lifecycle for HIGH risk Brazil classifications.

    Usage::

        from src.protocols.runtime.compliance.brazil import AIAWorkflowEngine, AIAWorkflowTrigger

        engine = AIAWorkflowEngine()

        # Initiate workflow from trigger
        workflow = engine.initiate_workflow(trigger)

        # Submit artifacts
        artifact = engine.submit_artifact(...)
        engine.update_workflow_artifacts(workflow.workflow_id, artifact)

        # Check completion
        if engine.is_workflow_complete(workflow.workflow_id):
            engine.mark_completed(workflow.workflow_id)

        # Check deployment eligibility
        if engine.is_deployment_permitted(system_id):
            # Proceed with deployment
            pass

    Thread-safe: internal state protected by reentrant lock.
    """

    # AIA validity period (1 year from completion)
    _AIA_VALIDITY_PERIOD = timedelta(days=365)

    # Required artifacts for standard AIA
    _STANDARD_AIA_ARTIFACTS: Tuple[AIAArtifactType, ...] = (
        AIAArtifactType.RIGHTS_IMPACT,
        AIAArtifactType.TRANSPARENCY_DOC,
        AIAArtifactType.BIAS_EVALUATION,
        AIAArtifactType.OVERSIGHT_MEASURES,
        AIAArtifactType.INCIDENT_RESPONSE,
    )

    # Additional artifacts for enhanced AIA
    _ENHANCED_AIA_ARTIFACTS: Tuple[AIAArtifactType, ...] = (
        AIAArtifactType.THIRD_PARTY_AUDIT,
        AIAArtifactType.STAKEHOLDER_CONSULT,
        AIAArtifactType.MONITORING_PLAN,
    )

    def __init__(self) -> None:
        """Initialize the AIA workflow engine."""
        self._lock = threading.RLock()
        self._workflows: Dict[str, AIAWorkflowRecord] = {}
        self._system_to_workflow: Dict[str, str] = {}  # system_id -> workflow_id

    def initiate_workflow(
        self,
        trigger: AIAWorkflowTrigger,
    ) -> AIAWorkflowRecord:
        """
        Initiate AIA workflow from trigger.

        Args:
            trigger: AIAWorkflowTrigger from HIGH risk classification.

        Returns:
            AIAWorkflowRecord with INITIATED status.

        Raises:
            BrazilClassificationError: If trigger status is not "pending".
        """
        if trigger.status != "pending":
            raise BrazilClassificationError(
                f"Can only initiate workflow from 'pending' trigger, got '{trigger.status}'"
            )

        workflow_id = f"aia-wf-{trigger.trigger_id}"

        # Determine required artifacts based on AIA type
        required = list(self._STANDARD_AIA_ARTIFACTS)
        if trigger.aia_type == "enhanced":
            required.extend(self._ENHANCED_AIA_ARTIFACTS)

        validity_until = (
            datetime.fromisoformat(trigger.deadline) + self._AIA_VALIDITY_PERIOD
        ).isoformat()

        record = AIAWorkflowRecord(
            workflow_id=workflow_id,
            system_id=trigger.system_id,
            trigger_ref=trigger.trigger_id,
            status=AIAWorkflowStatus.INITIATED,
            required_artifacts=tuple(required),
            submitted_artifacts=(),
            initiated_at=trigger.triggered_at,
            completed_at=None,
            deadline=trigger.deadline,
            validity_until=validity_until,
        )

        with self._lock:
            self._workflows[workflow_id] = record
            self._system_to_workflow[trigger.system_id] = workflow_id

        return record

    def submit_artifact(
        self,
        workflow_id: str,
        artifact: AIAArtifact,
    ) -> AIAWorkflowRecord:
        """
        Submit an artifact to an AIA workflow.

        Args:
            workflow_id: Target workflow identifier.
            artifact: AIAArtifact to submit.

        Returns:
            Updated AIAWorkflowRecord.

        Raises:
            BrazilClassificationError: If workflow not found or artifact type not required.
        """
        with self._lock:
            if workflow_id not in self._workflows:
                raise BrazilClassificationError(
                    f"Workflow '{workflow_id}' not found"
                )

            record = self._workflows[workflow_id]

            # Verify artifact type is required
            if artifact.artifact_type not in record.required_artifacts:
                raise BrazilClassificationError(
                    f"Artifact type '{artifact.artifact_type.value}' not required for this workflow"
                )

            # Verify artifact references correct system
            if artifact.system_id != record.system_id:
                raise BrazilClassificationError(
                    f"Artifact system_id '{artifact.system_id}' does not match "
                    f"workflow system_id '{record.system_id}'"
                )

            # Add artifact to submitted list (replaces existing if same type)
            updated_artifacts = [
                a for a in record.submitted_artifacts
                if a.artifact_type != artifact.artifact_type
            ]
            updated_artifacts.append(artifact)

            # Update status to IN_PROGRESS if first artifact submitted
            new_status = record.status
            if record.status == AIAWorkflowStatus.INITIATED:
                new_status = AIAWorkflowStatus.IN_PROGRESS

            # Check if all required artifacts submitted
            submitted_types = {a.artifact_type for a in updated_artifacts}
            if submitted_types == set(record.required_artifacts):
                new_status = AIAWorkflowStatus.UNDER_REVIEW

            updated_record = AIAWorkflowRecord(
                workflow_id=record.workflow_id,
                system_id=record.system_id,
                trigger_ref=record.trigger_ref,
                status=new_status,
                required_artifacts=record.required_artifacts,
                submitted_artifacts=tuple(updated_artifacts),
                initiated_at=record.initiated_at,
                completed_at=record.completed_at,
                deadline=record.deadline,
                validity_until=record.validity_until,
            )

            self._workflows[workflow_id] = updated_record
            return updated_record

    def approve_artifact(
        self,
        workflow_id: str,
        artifact_id: str,
        reviewer_notes: Optional[str] = None,
    ) -> AIAWorkflowRecord:
        """
        Approve a submitted artifact.

        Args:
            workflow_id: Target workflow identifier.
            artifact_id: Artifact to approve.
            reviewer_notes: Optional notes from reviewer.

        Returns:
            Updated AIAWorkflowRecord.
        """
        with self._lock:
            if workflow_id not in self._workflows:
                raise BrazilClassificationError(f"Workflow '{workflow_id}' not found")

            record = self._workflows[workflow_id]

            # Find and update artifact
            updated_artifacts = []
            for artifact in record.submitted_artifacts:
                if artifact.artifact_id == artifact_id:
                    updated_artifacts.append(AIAArtifact(
                        artifact_id=artifact.artifact_id,
                        artifact_type=artifact.artifact_type,
                        system_id=artifact.system_id,
                        submitted_at=artifact.submitted_at,
                        submitted_by=artifact.submitted_by,
                        document_ref=artifact.document_ref,
                        status="approved",
                        reviewer_notes=reviewer_notes,
                    ))
                else:
                    updated_artifacts.append(artifact)

            updated_record = AIAWorkflowRecord(
                workflow_id=record.workflow_id,
                system_id=record.system_id,
                trigger_ref=record.trigger_ref,
                status=record.status,
                required_artifacts=record.required_artifacts,
                submitted_artifacts=tuple(updated_artifacts),
                initiated_at=record.initiated_at,
                completed_at=record.completed_at,
                deadline=record.deadline,
                validity_until=record.validity_until,
            )

            self._workflows[workflow_id] = updated_record
            return updated_record

    def mark_completed(
        self,
        workflow_id: str,
    ) -> AIAWorkflowRecord:
        """
        Mark workflow as completed (all artifacts approved).

        Args:
            workflow_id: Target workflow identifier.

        Returns:
            Updated AIAWorkflowRecord with COMPLETED status.

        Raises:
            BrazilClassificationError: If not all artifacts approved.
        """
        with self._lock:
            if workflow_id not in self._workflows:
                raise BrazilClassificationError(f"Workflow '{workflow_id}' not found")

            record = self._workflows[workflow_id]

            # Verify all artifacts approved
            approved_types = {
                a.artifact_type for a in record.submitted_artifacts
                if a.status == "approved"
            }

            if approved_types != set(record.required_artifacts):
                missing = set(record.required_artifacts) - approved_types
                raise BrazilClassificationError(
                    f"Cannot complete workflow: {len(missing)} artifacts not approved: "
                    f"{[t.value for t in missing]}"
                )

            completed_at = datetime.now(timezone.utc).isoformat()

            updated_record = AIAWorkflowRecord(
                workflow_id=record.workflow_id,
                system_id=record.system_id,
                trigger_ref=record.trigger_ref,
                status=AIAWorkflowStatus.COMPLETED,
                required_artifacts=record.required_artifacts,
                submitted_artifacts=record.submitted_artifacts,
                initiated_at=record.initiated_at,
                completed_at=completed_at,
                deadline=record.deadline,
                validity_until=record.validity_until,
            )

            self._workflows[workflow_id] = updated_record
            return updated_record

    def get_workflow(self, workflow_id: str) -> AIAWorkflowRecord:
        """Get workflow record by ID."""
        with self._lock:
            if workflow_id not in self._workflows:
                raise BrazilClassificationError(f"Workflow '{workflow_id}' not found")
            return self._workflows[workflow_id]

    def get_workflow_for_system(
        self,
        system_id: str,
    ) -> Optional[AIAWorkflowRecord]:
        """Get workflow record for a system ID, if exists."""
        with self._lock:
            workflow_id = self._system_to_workflow.get(system_id)
            if workflow_id:
                return self._workflows.get(workflow_id)
            return None

    def is_deployment_permitted(self, system_id: str) -> bool:
        """
        Check if deployment is permitted for a system.

        Deployment is permitted when:
            - No AIA required (STANDARD risk), OR
            - AIA completed and not expired (HIGH risk)

        Args:
            system_id: AI system identifier.

        Returns:
            True if deployment permitted, False otherwise.
        """
        with self._lock:
            workflow_id = self._system_to_workflow.get(system_id)
            if not workflow_id:
                # No workflow = no AIA required = deployment permitted
                return True

            record = self._workflows.get(workflow_id)
            if not record:
                return False

            if record.status != AIAWorkflowStatus.COMPLETED:
                return False

            # Check validity
            validity = datetime.fromisoformat(record.validity_until)
            if datetime.now(timezone.utc) > validity:
                return False  # Expired

            return True

    def list_workflows(
        self,
        status: Optional[AIAWorkflowStatus] = None,
    ) -> List[AIAWorkflowRecord]:
        """
        List workflows, optionally filtered by status.

        Args:
            status: Optional AIAWorkflowStatus filter.

        Returns:
            List of matching AIAWorkflowRecord items.
        """
        with self._lock:
            workflows = list(self._workflows.values())

        if status:
            workflows = [w for w in workflows if w.status == status]

        return workflows
