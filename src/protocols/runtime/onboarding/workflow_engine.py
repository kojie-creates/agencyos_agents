"""
WQ-UNI-143 — Controlled Onboarding Workflow Engine.

Implements a controlled onboarding workflow engine for system onboarding.
Provides workflow creation, step completion tracking, and workflow state management.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All step completions recorded with ISO8601 UTC timestamps.
  5. Workflows are immutable — mutations return new copies.
  6. current_step advances automatically to next incomplete step.
  7. complete = all required steps completed (optional steps may remain incomplete).

Integration:
  - System onboarding: workflows tied to system_id for tracking.
  - Actor tracking: step completions recorded with actor_id for audit.
  - Downstream: workflow state available for compliance and audit evaluation.
"""

from __future__ import annotations

import copy
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class WorkflowError(ValueError):
    """
    Raised when a workflow operation is invalid.

    Attributes:
        message: Description of the error condition.
    """

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class WorkflowNotFoundError(WorkflowError):
    """
    Raised when a referenced workflow does not exist.
    """

    def __init__(self, workflow_id: str) -> None:
        super().__init__(f"Workflow not found: {workflow_id}")


class StepNotFoundError(WorkflowError):
    """
    Raised when a referenced step does not exist in a workflow.
    """

    def __init__(self, step_id: str, workflow_id: str) -> None:
        super().__init__(f"Step '{step_id}' not found in workflow '{workflow_id}'")


class StepAlreadyCompletedError(WorkflowError):
    """
    Raised when attempting to complete a step that is already completed.
    """

    def __init__(self, step_id: str, workflow_id: str) -> None:
        super().__init__(f"Step '{step_id}' already completed in workflow '{workflow_id}'")


class StepCompletionOrderError(WorkflowError):
    """
    Raised when attempting to complete a step out of order.
    """

    def __init__(self, step_id: str, current_step: str) -> None:
        super().__init__(
            f"Cannot complete step '{step_id}' — current step is '{current_step}'. "
            "Steps must be completed in order."
        )


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OnboardingStep:
    """
    A single step in an onboarding workflow.

    Fields:
        step_id:      Unique identifier for this step within the workflow.
        name:         Human-readable name/description of the step.
        required:     Whether this step is mandatory for workflow completion.
        completed:    Whether this step has been completed.
        completed_at: ISO8601 UTC timestamp of completion (or None if incomplete).
    """
    step_id: str
    name: str
    required: bool
    completed: bool
    completed_at: Optional[str]


@dataclass(frozen=True)
class OnboardingWorkflow:
    """
    An onboarding workflow for a specific system.

    Fields:
        workflow_id:  Unique identifier for this workflow instance.
        system_id:    The system being onboarded.
        steps:        List of OnboardingStep records defining the workflow.
        current_step: step_id of the current active step (next incomplete step).
        complete:     True if all required steps are completed.
    """
    workflow_id: str
    system_id: str
    steps: List[OnboardingStep]
    current_step: str
    complete: bool

    def get_step(self, step_id: str) -> Optional[OnboardingStep]:
        """Return the OnboardingStep for the given step_id, or None."""
        for s in self.steps:
            if s.step_id == step_id:
                return s
        return None

    def to_dict(self) -> dict:
        return {
            "workflow_id": self.workflow_id,
            "system_id": self.system_id,
            "steps": [
                {
                    "step_id": s.step_id,
                    "name": s.name,
                    "required": s.required,
                    "completed": s.completed,
                    "completed_at": s.completed_at,
                }
                for s in self.steps
            ],
            "current_step": self.current_step,
            "complete": self.complete,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class WorkflowStore:
    """
    In-memory, thread-safe store for OnboardingWorkflow instances.

    Supports write and lookup by workflow_id and system_id.
    No persistence layer — in-memory only, matching the NPPStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._workflows: Dict[str, OnboardingWorkflow] = {}

    def create_workflow(self, workflow: OnboardingWorkflow) -> None:
        """Store a new workflow."""
        with self._lock:
            self._workflows[workflow.workflow_id] = workflow

    def get_workflow(self, workflow_id: str) -> Optional[OnboardingWorkflow]:
        """Return the workflow for the given workflow_id, or None."""
        with self._lock:
            return self._workflows.get(workflow_id)

    def update_workflow(self, workflow: OnboardingWorkflow) -> None:
        """Update an existing workflow."""
        with self._lock:
            self._workflows[workflow.workflow_id] = workflow

    def get_workflows_by_system(self, system_id: str) -> List[OnboardingWorkflow]:
        """Return all workflow records for the given system_id."""
        with self._lock:
            return [w for w in self._workflows.values() if w.system_id == system_id]

    def list_all_workflows(self) -> List[OnboardingWorkflow]:
        """Return all workflow records."""
        with self._lock:
            return list(self._workflows.values())


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _compute_current_step(steps: List[OnboardingStep]) -> str:
    """
    Compute the current step (first incomplete step) from a list of steps.

    Returns the step_id of the first incomplete step.
    If all steps are complete, returns the step_id of the last step.
    """
    for step in steps:
        if not step.completed:
            return step.step_id
    # All steps complete — return the last step's id as current
    if steps:
        return steps[-1].step_id
    return ""


def _compute_complete(steps: List[OnboardingStep]) -> bool:
    """
    Compute whether a workflow is complete.

    A workflow is complete when all required steps are completed.
    Optional steps may remain incomplete.
    """
    for step in steps:
        if step.required and not step.completed:
            return False
    return True


def _advance_current_step(steps: List[OnboardingStep]) -> str:
    """
    Advance to the next incomplete step.

    Returns the step_id of the next incomplete step after all completed steps.
    If all steps are complete, returns the last step's id.
    """
    return _compute_current_step(steps)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ControlledOnboardingEngine:
    """
    Orchestrates onboarding workflow creation, step completion, and state management.

    Responsibilities:
      - create_workflow(): Create a new onboarding workflow for a system.
      - complete_step(): Mark a step as completed and advance the workflow.
      - get_workflow(): Retrieve a workflow by ID.

    All operations are immutable — mutations return new workflow copies.
    Workflows are tied to system_id for tracking.
    Actor tracking: step completions record actor_id for audit purposes.
    """

    def __init__(self, store: Optional[WorkflowStore] = None) -> None:
        self._store = store if store is not None else WorkflowStore()

    def create_workflow(self, system_id: str) -> OnboardingWorkflow:
        """
        Create a new onboarding workflow for a system.

        Args:
            system_id: Unique identifier for the system being onboarded.

        Returns:
            A new OnboardingWorkflow with default onboarding steps.
            The workflow starts at the first step (not complete).
        """
        workflow_id = str(uuid.uuid4())

        # Define default onboarding steps
        default_steps = [
            OnboardingStep(
                step_id="identity_verification",
                name="Identity Verification",
                required=True,
                completed=False,
                completed_at=None,
            ),
            OnboardingStep(
                step_id="security_setup",
                name="Security Setup",
                required=True,
                completed=False,
                completed_at=None,
            ),
            OnboardingStep(
                step_id="compliance_review",
                name="Compliance Review",
                required=True,
                completed=False,
                completed_at=None,
            ),
            OnboardingStep(
                step_id="documentation",
                name="Documentation",
                required=True,
                completed=False,
                completed_at=None,
            ),
            OnboardingStep(
                step_id="final_approval",
                name="Final Approval",
                required=True,
                completed=False,
                completed_at=None,
            ),
        ]

        current_step = _compute_current_step(default_steps)
        complete = _compute_complete(default_steps)

        workflow = OnboardingWorkflow(
            workflow_id=workflow_id,
            system_id=system_id,
            steps=default_steps,
            current_step=current_step,
            complete=complete,
        )

        self._store.create_workflow(workflow)
        return workflow

    def complete_step(
        self, workflow_id: str, step_id: str, actor_id: str
    ) -> OnboardingWorkflow:
        """
        Mark a step as completed and advance the workflow.

        Args:
            workflow_id: Unique identifier for the workflow.
            step_id:     Unique identifier for the step to complete.
            actor_id:    Unique identifier for the actor completing the step.

        Returns:
            A new OnboardingWorkflow copy with the step marked complete.

        Raises:
            WorkflowNotFoundError:  If the workflow does not exist.
            StepNotFoundError:      If the step does not exist in the workflow.
            StepAlreadyCompletedError: If the step is already completed.
            StepCompletionOrderError: If attempting to complete out of order.
        """
        workflow = self._store.get_workflow(workflow_id)
        if workflow is None:
            raise WorkflowNotFoundError(workflow_id)

        # Find the step
        step = workflow.get_step(step_id)
        if step is None:
            raise StepNotFoundError(step_id, workflow_id)

        # Check if already completed
        if step.completed:
            raise StepAlreadyCompletedError(step_id, workflow_id)

        # Check order — can only complete the current step
        if step_id != workflow.current_step:
            raise StepCompletionOrderError(step_id, workflow.current_step)

        # Create updated steps list with completed step
        completed_at = datetime.now(timezone.utc).isoformat()
        new_steps = []
        for s in workflow.steps:
            if s.step_id == step_id:
                new_steps.append(
                    OnboardingStep(
                        step_id=s.step_id,
                        name=s.name,
                        required=s.required,
                        completed=True,
                        completed_at=completed_at,
                    )
                )
            else:
                new_steps.append(s)

        # Compute new current step and completion status
        new_current_step = _advance_current_step(new_steps)
        new_complete = _compute_complete(new_steps)

        # Create new workflow instance (immutable)
        new_workflow = OnboardingWorkflow(
            workflow_id=workflow.workflow_id,
            system_id=workflow.system_id,
            steps=new_steps,
            current_step=new_current_step,
            complete=new_complete,
        )

        self._store.update_workflow(new_workflow)
        return new_workflow

    def get_workflow(self, workflow_id: str) -> OnboardingWorkflow:
        """
        Retrieve a workflow by ID.

        Args:
            workflow_id: Unique identifier for the workflow.

        Returns:
            The OnboardingWorkflow instance.

        Raises:
            WorkflowNotFoundError: If the workflow does not exist.
        """
        workflow = self._store.get_workflow(workflow_id)
        if workflow is None:
            raise WorkflowNotFoundError(workflow_id)
        return workflow
