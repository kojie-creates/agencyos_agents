"""
Transaction boundary context manager — WQ-332.

Provides a context manager that wraps critical multi-step flows with:
  - Step registration with per-step rollback callables
  - LIFO rollback execution on failure
  - Partial failure detection and logging
  - Emission of TransactionRecord and PartialFailureRecord on exit

Usage
-----
    with TransactionBoundary("txn-001", "governance_change") as tx:
        tx.register_step("write_policy", rollback_fn=undo_write_policy)
        write_policy(...)

        tx.register_step("update_version", rollback_fn=undo_version_update)
        update_version(...)

        tx.register_step("emit_event")   # no rollback needed for append-only log
        emit_event(...)

On success the context manager emits a committed TransactionRecord.
On any exception mid-flow:
  1. A PartialFailureRecord is constructed from completed steps.
  2. Registered rollback callables are executed in LIFO order.
  3. A rolled_back (or partial_failure) TransactionRecord is emitted.
  4. The original exception is re-raised.

Authority: WQ-332
"""

from __future__ import annotations

import logging
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Callable, Dict, Generator, List, Optional, Tuple

from .schema import (
    PartialFailureRecord,
    StepRecord,
    TransactionRecord,
    TransactionStatus,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Step entry (internal)
# ---------------------------------------------------------------------------


class _StepEntry:
    """Internal mutable record for a registered step."""

    def __init__(self, name: str, rollback_fn: Optional[Callable[[], None]]) -> None:
        self.name = name
        self.rollback_fn = rollback_fn
        self.completed: bool = False
        self.failed: bool = False
        self.completed_at: Optional[str] = None
        self.error: Optional[str] = None

    def mark_complete(self) -> None:
        self.completed = True
        self.completed_at = datetime.now(timezone.utc).isoformat()

    def mark_failed(self, error: str) -> None:
        self.failed = True
        self.error = error

    def to_step_record(self) -> StepRecord:
        return StepRecord(
            step_name=self.name,
            completed_at=self.completed_at,
            failed=self.failed,
            error=self.error,
        )


# ---------------------------------------------------------------------------
# TransactionBoundary
# ---------------------------------------------------------------------------


class TransactionBoundary:
    """
    Transaction boundary guard for critical multi-step flows.

    Tracks registered steps, executes LIFO rollback on failure, detects
    partial failures, and emits structured TransactionRecord artifacts.

    Parameters
    ----------
    transaction_id : str
        Unique identifier for this transaction instance.  If not provided,
        a random token is generated.
    flow_name : str
        Human-readable name for the critical flow being protected.
    emit_fn : callable, optional
        ``(record: TransactionRecord) -> None`` — called on exit with the
        terminal TransactionRecord.  No-op if not supplied.
    """

    def __init__(
        self,
        flow_name: str,
        *,
        transaction_id: Optional[str] = None,
        emit_fn: Optional[Callable[[TransactionRecord], None]] = None,
    ) -> None:
        self.transaction_id: str = transaction_id or secrets.token_hex(8)
        self.flow_name: str = flow_name
        self._emit_fn = emit_fn
        self._steps: List[_StepEntry] = []
        self._started_at: str = datetime.now(timezone.utc).isoformat()

    # ------------------------------------------------------------------
    # Step management
    # ------------------------------------------------------------------

    def register_step(
        self,
        name: str,
        *,
        rollback_fn: Optional[Callable[[], None]] = None,
    ) -> None:
        """
        Register a named step in this transaction.

        Call this immediately before executing the step so that a failure
        during the step is correctly attributed.

        Parameters
        ----------
        name : str
            Human-readable step name (unique within this transaction).
        rollback_fn : callable, optional
            ``() -> None`` — called on rollback for this step.  Steps without
            a rollback_fn are skipped during rollback (e.g. append-only ops).
        """
        self._steps.append(_StepEntry(name, rollback_fn))

    def mark_step_complete(self, name: str) -> None:
        """
        Explicitly mark the most recently registered step with *name* as
        complete.

        When using the context manager interface, callers may call this after
        each step completes to enable fine-grained partial failure reporting.
        If not called, the step is assumed incomplete until the transaction
        commits cleanly.
        """
        for entry in reversed(self._steps):
            if entry.name == name and not entry.completed and not entry.failed:
                entry.mark_complete()
                return
        logger.warning(
            "mark_step_complete: no pending step named %r in transaction %s",
            name,
            self.transaction_id,
        )

    # ------------------------------------------------------------------
    # Context manager protocol
    # ------------------------------------------------------------------

    def __enter__(self) -> "TransactionBoundary":
        logger.debug(
            "Transaction started: id=%s flow=%s",
            self.transaction_id,
            self.flow_name,
        )
        return self

    def __exit__(
        self,
        exc_type: Optional[type],
        exc_val: Optional[BaseException],
        exc_tb: object,
    ) -> bool:
        ended_at = datetime.now(timezone.utc).isoformat()

        if exc_type is None:
            # Clean commit — mark all registered steps that weren't explicitly
            # marked complete as complete now.
            for entry in self._steps:
                if not entry.completed and not entry.failed:
                    entry.mark_complete()

            record = TransactionRecord(
                transaction_id=self.transaction_id,
                flow_name=self.flow_name,
                status=TransactionStatus.committed,
                steps=[e.to_step_record() for e in self._steps],
                started_at=self._started_at,
                ended_at=ended_at,
                partial_failure=None,
            )
            self._emit(record)
            logger.debug(
                "Transaction committed: id=%s flow=%s",
                self.transaction_id,
                self.flow_name,
            )
            return False  # do not suppress exceptions (none present)

        # Exception path — determine the failing step
        error_msg = f"{exc_type.__name__}: {exc_val}"
        failed_step_name: str = "unknown"

        # The failing step is the last registered step that is neither
        # complete nor already marked failed.
        for entry in reversed(self._steps):
            if not entry.completed:
                entry.mark_failed(error_msg)
                failed_step_name = entry.name
                break

        completed_steps = [e.name for e in self._steps if e.completed]

        # Execute rollback in LIFO order — only steps with a rollback_fn
        rollback_status = "not_attempted"
        if completed_steps:
            rollback_status = "succeeded"
            for entry in reversed(self._steps):
                if entry.completed and entry.rollback_fn is not None:
                    try:
                        entry.rollback_fn()
                    except Exception as rb_exc:
                        rollback_status = "failed"
                        logger.error(
                            "Rollback failed for step %r in transaction %s: %s",
                            entry.name,
                            self.transaction_id,
                            rb_exc,
                        )

        # Build partial failure record when completed steps exist
        partial_failure: Optional[PartialFailureRecord] = None
        if completed_steps:
            partial_failure = PartialFailureRecord(
                transaction_id=self.transaction_id,
                flow_name=self.flow_name,
                failed_step=failed_step_name,
                completed_steps=completed_steps,
                error=error_msg,
                detected_at=ended_at,
                rollback_status=rollback_status,
            )
            logger.warning(
                "Partial failure detected: transaction=%s flow=%s failed_step=%s "
                "completed=%s rollback=%s",
                self.transaction_id,
                self.flow_name,
                failed_step_name,
                completed_steps,
                rollback_status,
            )

        status = (
            TransactionStatus.rolled_back
            if rollback_status in ("succeeded", "not_attempted") and completed_steps
            else TransactionStatus.partial_failure
            if rollback_status == "failed"
            else TransactionStatus.partial_failure
        )

        record = TransactionRecord(
            transaction_id=self.transaction_id,
            flow_name=self.flow_name,
            status=status,
            steps=[e.to_step_record() for e in self._steps],
            started_at=self._started_at,
            ended_at=ended_at,
            partial_failure=partial_failure,
        )
        self._emit(record)

        return False  # do not suppress the original exception

    # ------------------------------------------------------------------
    # Emission
    # ------------------------------------------------------------------

    def _emit(self, record: TransactionRecord) -> None:
        """Emit a TransactionRecord via the injected callable. No-op if unset."""
        if self._emit_fn is None:
            return
        try:
            self._emit_fn(record)
        except Exception as exc:
            logger.warning(
                "TransactionBoundary emit_fn raised for transaction %s: %s",
                self.transaction_id,
                exc,
            )
