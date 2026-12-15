"""
Tests for WQ-UNI-143 — Controlled Onboarding Workflow Engine.

Tests cover:
  - Workflow creation
  - Step completion
  - current_step advancement
  - Required vs optional step handling
  - Workflow completion detection
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.onboarding.workflow_engine import (
    ControlledOnboardingEngine,
    OnboardingStep,
    OnboardingWorkflow,
    WorkflowStore,
    WorkflowError,
    WorkflowNotFoundError,
    StepNotFoundError,
    StepAlreadyCompletedError,
    StepCompletionOrderError,
    _compute_current_step,
    _compute_complete,
)


class TestOnboardingStep:
    """Tests for OnboardingStep dataclass."""

    def test_step_creation(self):
        """Test basic step creation."""
        step = OnboardingStep(
            step_id="test_step",
            name="Test Step",
            required=True,
            completed=False,
            completed_at=None,
        )
        assert step.step_id == "test_step"
        assert step.name == "Test Step"
        assert step.required is True
        assert step.completed is False
        assert step.completed_at is None

    def test_step_frozen(self):
        """Test that OnboardingStep is frozen (immutable)."""
        step = OnboardingStep(
            step_id="test_step",
            name="Test Step",
            required=True,
            completed=False,
            completed_at=None,
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            step.step_id = "modified"

    def test_step_with_completed_at(self):
        """Test step with completion timestamp."""
        timestamp = "2026-04-14T12:00:00+00:00"
        step = OnboardingStep(
            step_id="test_step",
            name="Test Step",
            required=True,
            completed=True,
            completed_at=timestamp,
        )
        assert step.completed is True
        assert step.completed_at == timestamp


class TestOnboardingWorkflow:
    """Tests for OnboardingWorkflow dataclass."""

    def test_workflow_creation(self):
        """Test basic workflow creation."""
        steps = [
            OnboardingStep(
                step_id="step1",
                name="Step 1",
                required=True,
                completed=False,
                completed_at=None,
            ),
        ]
        workflow = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=steps,
            current_step="step1",
            complete=False,
        )
        assert workflow.workflow_id == "wf-123"
        assert workflow.system_id == "sys-456"
        assert len(workflow.steps) == 1
        assert workflow.current_step == "step1"
        assert workflow.complete is False

    def test_workflow_frozen(self):
        """Test that OnboardingWorkflow is frozen (immutable)."""
        steps = [
            OnboardingStep(
                step_id="step1",
                name="Step 1",
                required=True,
                completed=False,
                completed_at=None,
            ),
        ]
        workflow = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=steps,
            current_step="step1",
            complete=False,
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            workflow.workflow_id = "modified"

    def test_get_step(self):
        """Test retrieving a step by ID."""
        steps = [
            OnboardingStep(
                step_id="step1",
                name="Step 1",
                required=True,
                completed=False,
                completed_at=None,
            ),
            OnboardingStep(
                step_id="step2",
                name="Step 2",
                required=False,
                completed=False,
                completed_at=None,
            ),
        ]
        workflow = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=steps,
            current_step="step1",
            complete=False,
        )
        step = workflow.get_step("step2")
        assert step is not None
        assert step.step_id == "step2"
        assert step.required is False

    def test_get_step_not_found(self):
        """Test retrieving a non-existent step."""
        steps = [
            OnboardingStep(
                step_id="step1",
                name="Step 1",
                required=True,
                completed=False,
                completed_at=None,
            ),
        ]
        workflow = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=steps,
            current_step="step1",
            complete=False,
        )
        step = workflow.get_step("nonexistent")
        assert step is None

    def test_to_dict(self):
        """Test workflow serialization."""
        steps = [
            OnboardingStep(
                step_id="step1",
                name="Step 1",
                required=True,
                completed=False,
                completed_at=None,
            ),
        ]
        workflow = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=steps,
            current_step="step1",
            complete=False,
        )
        d = workflow.to_dict()
        assert d["workflow_id"] == "wf-123"
        assert d["system_id"] == "sys-456"
        assert len(d["steps"]) == 1
        assert d["steps"][0]["step_id"] == "step1"
        assert d["current_step"] == "step1"
        assert d["complete"] is False


class TestHelperFunctions:
    """Tests for helper functions."""

    def test_compute_current_step_first_incomplete(self):
        """Test computing current step returns first incomplete."""
        steps = [
            OnboardingStep("s1", "Step 1", True, True, "2026-04-14T12:00:00+00:00"),
            OnboardingStep("s2", "Step 2", True, False, None),
            OnboardingStep("s3", "Step 3", True, False, None),
        ]
        current = _compute_current_step(steps)
        assert current == "s2"

    def test_compute_current_step_all_complete(self):
        """Test computing current step when all are complete."""
        steps = [
            OnboardingStep("s1", "Step 1", True, True, "2026-04-14T12:00:00+00:00"),
            OnboardingStep("s2", "Step 2", True, True, "2026-04-14T12:01:00+00:00"),
        ]
        current = _compute_current_step(steps)
        assert current == "s2"  # Last step

    def test_compute_current_step_empty(self):
        """Test computing current step with empty steps."""
        current = _compute_current_step([])
        assert current == ""

    def test_compute_complete_all_required_done(self):
        """Test workflow complete when all required steps done."""
        steps = [
            OnboardingStep("s1", "Step 1", True, True, "2026-04-14T12:00:00+00:00"),
            OnboardingStep("s2", "Step 2", True, True, "2026-04-14T12:01:00+00:00"),
        ]
        complete = _compute_complete(steps)
        assert complete is True

    def test_compute_complete_required_pending(self):
        """Test workflow incomplete when required step pending."""
        steps = [
            OnboardingStep("s1", "Step 1", True, True, "2026-04-14T12:00:00+00:00"),
            OnboardingStep("s2", "Step 2", True, False, None),
        ]
        complete = _compute_complete(steps)
        assert complete is False

    def test_compute_complete_optional_pending(self):
        """Test workflow complete with optional steps pending."""
        steps = [
            OnboardingStep("s1", "Step 1", True, True, "2026-04-14T12:00:00+00:00"),
            OnboardingStep("s2", "Step 2", False, False, None),  # Optional
        ]
        complete = _compute_complete(steps)
        assert complete is True  # Optional doesn't block completion

    def test_compute_complete_empty(self):
        """Test workflow complete with empty steps."""
        complete = _compute_complete([])
        assert complete is True  # No required steps to complete


class TestControlledOnboardingEngine:
    """Tests for ControlledOnboardingEngine."""

    def test_create_workflow(self):
        """Test workflow creation."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        assert workflow.workflow_id is not None
        assert workflow.system_id == "system-123"
        assert len(workflow.steps) == 5  # Default steps
        assert workflow.current_step == "identity_verification"  # First step
        assert workflow.complete is False

    def test_create_workflow_generates_unique_ids(self):
        """Test that each workflow gets a unique ID."""
        engine = ControlledOnboardingEngine()
        wf1 = engine.create_workflow("system-123")
        wf2 = engine.create_workflow("system-123")

        assert wf1.workflow_id != wf2.workflow_id

    def test_get_workflow(self):
        """Test retrieving a workflow."""
        engine = ControlledOnboardingEngine()
        created = engine.create_workflow("system-123")
        retrieved = engine.get_workflow(created.workflow_id)

        assert retrieved.workflow_id == created.workflow_id
        assert retrieved.system_id == created.system_id

    def test_get_workflow_not_found(self):
        """Test retrieving non-existent workflow."""
        engine = ControlledOnboardingEngine()
        with pytest.raises(WorkflowNotFoundError):
            engine.get_workflow("nonexistent")

    def test_complete_step(self):
        """Test completing a step."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        completed = engine.complete_step(
            workflow.workflow_id,
            "identity_verification",
            "actor-456",
        )

        # Original workflow unchanged (immutability via store update)
        assert completed.workflow_id == workflow.workflow_id

        # First step should be completed
        first_step = completed.get_step("identity_verification")
        assert first_step is not None
        assert first_step.completed is True
        assert first_step.completed_at is not None

        # Current step should advance
        assert completed.current_step == "security_setup"

        # Should not be complete yet
        assert completed.complete is False

    def test_complete_step_records_iso8601_timestamp(self):
        """Test that completion timestamp is ISO8601 UTC."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        completed = engine.complete_step(
            workflow.workflow_id,
            "identity_verification",
            "actor-456",
        )

        step = completed.get_step("identity_verification")
        assert step is not None
        assert step.completed_at is not None
        # Verify ISO8601 format by parsing
        dt = datetime.fromisoformat(step.completed_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_complete_step_advances_current_step(self):
        """Test that current_step advances automatically."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        # Complete step 1
        wf1 = engine.complete_step(
            workflow.workflow_id, "identity_verification", "actor-456"
        )
        assert wf1.current_step == "security_setup"

        # Complete step 2
        wf2 = engine.complete_step(
            wf1.workflow_id, "security_setup", "actor-456"
        )
        assert wf2.current_step == "compliance_review"

        # Complete step 3
        wf3 = engine.complete_step(
            wf2.workflow_id, "compliance_review", "actor-456"
        )
        assert wf3.current_step == "documentation"

        # Complete step 4
        wf4 = engine.complete_step(
            wf3.workflow_id, "documentation", "actor-456"
        )
        assert wf4.current_step == "final_approval"

    def test_complete_step_workflow_completion(self):
        """Test workflow completion after all required steps."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        # Complete all steps
        wf = workflow
        for step_id in ["identity_verification", "security_setup", "compliance_review",
                        "documentation", "final_approval"]:
            wf = engine.complete_step(wf.workflow_id, step_id, "actor-456")

        assert wf.complete is True
        assert wf.current_step == "final_approval"  # Last step

    def test_complete_step_out_of_order(self):
        """Test that completing steps out of order raises error."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        # Try to complete step 2 before step 1
        with pytest.raises(StepCompletionOrderError) as exc_info:
            engine.complete_step(
                workflow.workflow_id,
                "security_setup",
                "actor-456",
            )
        assert "current step is 'identity_verification'" in str(exc_info.value)

    def test_complete_step_already_completed(self):
        """Test that completing an already-completed step raises error."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        # Complete step 1
        engine.complete_step(
            workflow.workflow_id,
            "identity_verification",
            "actor-456",
        )

        # Try to complete it again
        with pytest.raises(StepAlreadyCompletedError) as exc_info:
            engine.complete_step(
                workflow.workflow_id,
                "identity_verification",
                "actor-456",
            )
        assert "already completed" in str(exc_info.value)

    def test_complete_step_not_found(self):
        """Test completing non-existent step."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        with pytest.raises(StepNotFoundError) as exc_info:
            engine.complete_step(
                workflow.workflow_id,
                "nonexistent_step",
                "actor-456",
            )
        assert "not found in workflow" in str(exc_info.value)

    def test_complete_workflow_not_found(self):
        """Test completing step in non-existent workflow."""
        engine = ControlledOnboardingEngine()

        with pytest.raises(WorkflowNotFoundError):
            engine.complete_step(
                "nonexistent-wf",
                "identity_verification",
                "actor-456",
            )

    def test_required_vs_optional_steps(self):
        """Test that optional steps don't block completion."""
        store = WorkflowStore()
        engine = ControlledOnboardingEngine(store)

        # Create custom workflow with optional steps
        custom_steps = [
            OnboardingStep("req1", "Required 1", True, False, None),
            OnboardingStep("opt1", "Optional 1", False, False, None),
            OnboardingStep("req2", "Required 2", True, False, None),
        ]

        workflow = OnboardingWorkflow(
            workflow_id="custom-wf",
            system_id="system-123",
            steps=custom_steps,
            current_step="req1",
            complete=False,
        )
        store.create_workflow(workflow)

        # Complete required step 1
        wf1 = engine.complete_step("custom-wf", "req1", "actor-456")
        assert wf1.current_step == "opt1"  # Advances to optional
        assert wf1.complete is False

        # Complete optional step
        wf2 = engine.complete_step("custom-wf", "opt1", "actor-456")
        assert wf2.current_step == "req2"
        assert wf2.complete is False  # Still not complete (req2 pending)

        # Complete required step 2
        wf3 = engine.complete_step("custom-wf", "req2", "actor-456")
        assert wf3.complete is True  # Now complete (all required done)

    def test_workflow_immutability(self):
        """Test that workflows are immutable (complete_step returns new copy)."""
        engine = ControlledOnboardingEngine()
        workflow = engine.create_workflow("system-123")

        original_steps = list(workflow.steps)
        original_current = workflow.current_step
        original_complete = workflow.complete

        # Complete a step
        completed = engine.complete_step(
            workflow.workflow_id,
            "identity_verification",
            "actor-456",
        )

        # Verify original workflow unchanged in store
        retrieved = engine.get_workflow(workflow.workflow_id)
        # The store has the updated version, but the original object is unchanged
        assert workflow.current_step == original_current
        assert workflow.complete == original_complete
        assert workflow.steps == original_steps

        # The returned workflow is different
        assert completed is not workflow

    def test_get_workflows_by_system(self):
        """Test retrieving workflows by system ID."""
        store = WorkflowStore()
        engine = ControlledOnboardingEngine(store)

        wf1 = engine.create_workflow("system-123")
        wf2 = engine.create_workflow("system-123")
        wf3 = engine.create_workflow("system-456")

        system_123_workflows = store.get_workflows_by_system("system-123")
        assert len(system_123_workflows) == 2
        assert wf1.workflow_id in [w.workflow_id for w in system_123_workflows]
        assert wf2.workflow_id in [w.workflow_id for w in system_123_workflows]

        system_456_workflows = store.get_workflows_by_system("system-456")
        assert len(system_456_workflows) == 1

    def test_list_all_workflows(self):
        """Test listing all workflows."""
        engine = ControlledOnboardingEngine()
        engine.create_workflow("system-123")
        engine.create_workflow("system-456")
        engine.create_workflow("system-789")

        all_workflows = engine._store.list_all_workflows()
        assert len(all_workflows) == 3


class TestWorkflowStore:
    """Tests for WorkflowStore."""

    def test_create_and_get_workflow(self):
        """Test basic store operations."""
        store = WorkflowStore()
        step = OnboardingStep("s1", "Step 1", True, False, None)
        workflow = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=[step],
            current_step="s1",
            complete=False,
        )

        store.create_workflow(workflow)
        retrieved = store.get_workflow("wf-123")

        assert retrieved is not None
        assert retrieved.workflow_id == "wf-123"

    def test_get_nonexistent_workflow(self):
        """Test retrieving non-existent workflow returns None."""
        store = WorkflowStore()
        result = store.get_workflow("nonexistent")
        assert result is None

    def test_update_workflow(self):
        """Test updating a workflow."""
        store = WorkflowStore()
        step = OnboardingStep("s1", "Step 1", True, False, None)
        workflow = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=[step],
            current_step="s1",
            complete=False,
        )

        store.create_workflow(workflow)

        # Update with new step
        new_step = OnboardingStep("s1", "Step 1", True, True, "2026-04-14T12:00:00+00:00")
        updated = OnboardingWorkflow(
            workflow_id="wf-123",
            system_id="sys-456",
            steps=[new_step],
            current_step="s1",
            complete=True,
        )

        store.update_workflow(updated)
        retrieved = store.get_workflow("wf-123")

        assert retrieved is not None
        assert retrieved.complete is True

    def test_thread_safety(self):
        """Test that store operations are thread-safe."""
        import threading
        import time

        store = WorkflowStore()
        results = []
        errors = []

        def create_workflow(i):
            try:
                step = OnboardingStep(f"s{i}", f"Step {i}", True, False, None)
                workflow = OnboardingWorkflow(
                    workflow_id=f"wf-{i}",
                    system_id="sys-123",
                    steps=[step],
                    current_step=f"s{i}",
                    complete=False,
                )
                store.create_workflow(workflow)
                results.append(i)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=create_workflow, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(results) == 10
        assert len(store.list_all_workflows()) == 10
