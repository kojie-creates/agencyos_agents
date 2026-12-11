"""
Tests for workflow lifecycle state transitions.

Covers: WQ-347
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.workflow import (
    WorkflowState,
    WorkflowLifecycleTransitionError,
    validate_transition,
)


class TestWorkflowStateValues:
    """WorkflowState enum has expected values."""

    def test_active_value(self):
        assert WorkflowState.ACTIVE.value == "ACTIVE"

    def test_inactive_value(self):
        assert WorkflowState.INACTIVE.value == "INACTIVE"

    def test_archived_value(self):
        assert WorkflowState.ARCHIVED.value == "ARCHIVED"

    def test_deleted_value(self):
        assert WorkflowState.DELETED.value == "DELETED"


class TestLegalTransitions:
    """Legal transitions are permitted."""

    def test_active_to_inactive(self):
        validate_transition(WorkflowState.ACTIVE, WorkflowState.INACTIVE)

    def test_active_to_archived(self):
        validate_transition(WorkflowState.ACTIVE, WorkflowState.ARCHIVED)

    def test_inactive_to_active(self):
        validate_transition(WorkflowState.INACTIVE, WorkflowState.ACTIVE)

    def test_inactive_to_archived(self):
        validate_transition(WorkflowState.INACTIVE, WorkflowState.ARCHIVED)

    def test_archived_to_deleted(self):
        validate_transition(WorkflowState.ARCHIVED, WorkflowState.DELETED)


class TestIllegalTransitions:
    """Illegal transitions raise WorkflowLifecycleTransitionError."""

    def test_active_to_deleted_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.ACTIVE, WorkflowState.DELETED)

    def test_deleted_to_any_raises(self):
        for target in WorkflowState:
            if target != WorkflowState.DELETED:
                with pytest.raises(WorkflowLifecycleTransitionError):
                    validate_transition(WorkflowState.DELETED, target)

    def test_archived_to_active_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.ARCHIVED, WorkflowState.ACTIVE)

    def test_archived_to_inactive_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.ARCHIVED, WorkflowState.INACTIVE)

    def test_inactive_to_deleted_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.INACTIVE, WorkflowState.DELETED)

    def test_active_to_active_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.ACTIVE, WorkflowState.ACTIVE)


class TestDeletedIsTerminal:
    """DELETED is terminal — no outbound transitions allowed."""

    def test_deleted_to_active_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.DELETED, WorkflowState.ACTIVE)

    def test_deleted_to_inactive_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.DELETED, WorkflowState.INACTIVE)

    def test_deleted_to_archived_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.DELETED, WorkflowState.ARCHIVED)

    def test_deleted_to_deleted_raises(self):
        with pytest.raises(WorkflowLifecycleTransitionError):
            validate_transition(WorkflowState.DELETED, WorkflowState.DELETED)
