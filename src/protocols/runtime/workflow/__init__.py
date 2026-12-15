"""
Workflow lifecycle state model, version history store, and record persistence.

Modules:
    lifecycle      -- WorkflowState enum and validate_transition guard.
    version_store  -- WorkflowVersionEntry and WorkflowVersionStore (WQ-359).
    record         -- WorkflowEvaluation, WorkflowRecord, WorkflowRecordStore.
    record_store   -- JSONFileWorkflowRecordStore (monitor path backend).
"""

from .lifecycle import (
    WorkflowState,
    WorkflowLifecycleTransitionError,
    validate_transition,
)
from .version_store import (
    WorkflowVersionEntry,
    WorkflowVersionStore,
)
from .record import (
    WorkflowEvaluation,
    WorkflowRecord,
    WorkflowRecordStore,
)
from .record_store import JSONFileWorkflowRecordStore

__all__ = [
    "WorkflowState",
    "WorkflowLifecycleTransitionError",
    "validate_transition",
    "WorkflowVersionEntry",
    "WorkflowVersionStore",
    "WorkflowEvaluation",
    "WorkflowRecord",
    "WorkflowRecordStore",
    "JSONFileWorkflowRecordStore",
]
