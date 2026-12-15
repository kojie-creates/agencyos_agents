"""
Transaction boundary schema — WQ-332.

Defines immutable records for transaction lifecycle and partial failure events.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional


class TransactionStatus(str, Enum):
    """Terminal status of a transaction boundary."""

    committed = "committed"
    rolled_back = "rolled_back"
    partial_failure = "partial_failure"


@dataclass(frozen=True)
class StepRecord:
    """
    Record of a single step within a transaction boundary.

    Fields:
        step_name:    Human-readable name for the step.
        completed_at: ISO8601 UTC timestamp; None if the step never completed.
        failed:       True if this step raised an exception.
        error:        Exception message if failed; None otherwise.
    """

    step_name: str
    completed_at: Optional[str]
    failed: bool
    error: Optional[str]

    def to_dict(self) -> dict:
        return {
            "step_name": self.step_name,
            "completed_at": self.completed_at,
            "failed": self.failed,
            "error": self.error,
        }


@dataclass(frozen=True)
class PartialFailureRecord:
    """
    Immutable record of a partial failure within a transaction boundary.

    Emitted when a transaction fails after one or more steps have already
    completed, leaving the potential for inconsistent state.

    Fields:
        transaction_id:   Unique identifier for the transaction.
        flow_name:        Name of the critical flow being protected.
        failed_step:      Name of the step that failed.
        completed_steps:  Names of steps that completed before the failure.
        error:            Exception message from the failing step.
        detected_at:      ISO8601 UTC timestamp of detection.
        rollback_status:  'succeeded' | 'failed' | 'not_attempted'
    """

    transaction_id: str
    flow_name: str
    failed_step: str
    completed_steps: List[str]
    error: str
    detected_at: str
    rollback_status: str

    def to_dict(self) -> dict:
        return {
            "transaction_id": self.transaction_id,
            "flow_name": self.flow_name,
            "failed_step": self.failed_step,
            "completed_steps": list(self.completed_steps),
            "error": self.error,
            "detected_at": self.detected_at,
            "rollback_status": self.rollback_status,
        }


@dataclass(frozen=True)
class TransactionRecord:
    """
    Immutable record of a completed transaction boundary.

    Emitted on clean commit or after rollback.

    Fields:
        transaction_id:  Unique identifier for the transaction.
        flow_name:       Name of the critical flow.
        status:          TransactionStatus (committed | rolled_back | partial_failure).
        steps:           Ordered list of StepRecords.
        started_at:      ISO8601 UTC timestamp.
        ended_at:        ISO8601 UTC timestamp.
        partial_failure: PartialFailureRecord if a partial failure was detected; None otherwise.
    """

    transaction_id: str
    flow_name: str
    status: TransactionStatus
    steps: List[StepRecord]
    started_at: str
    ended_at: str
    partial_failure: Optional[PartialFailureRecord]

    def to_dict(self) -> dict:
        return {
            "transaction_id": self.transaction_id,
            "flow_name": self.flow_name,
            "status": self.status.value,
            "steps": [s.to_dict() for s in self.steps],
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "partial_failure": self.partial_failure.to_dict() if self.partial_failure else None,
        }
