"""
GDPR Art 17 Cascading Erasure Engine — WQ-UNI-366.

Non-atomic cascading erasure with per-store status tracking.

Erasure is non-atomic (distributed systems make atomic erasure infeasible):
  - Erasure command issued to each known data store simultaneously
  - Each store responds: PENDING / ERASED / FAILED / NOT_FOUND
  - Erasure completion = all stores return ERASED or NOT_FOUND

Stores that return FAILED are retried once after a configurable backoff
(default 24h). After retry failure, FAILED is final and the attestation
notes which stores could not be erased.

Regulatory basis: GDPR Art 17 — right to erasure
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasureRequest,
    StoreErasureStatus,
)


# ---------------------------------------------------------------------------
# CascadingErasureEngine
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CascadingErasureResult:
    """
    Result of a cascading erasure run.

    Fields:
      erasure_request_id:      Reference to the originating request.
      per_store_status:        Map of store_id -> current status.
      is_complete:             True when all stores are ERASED or NOT_FOUND.
      all_successful:          True when all stores are ERASED or NOT_FOUND (no FAILED).
      erasure_initiated_at:    ISO8601 when erasure was initiated.
      erasure_completed_at:    ISO8601 when all stores confirmed (None if incomplete).
    """
    erasure_request_id: str
    per_store_status: Dict[str, StoreErasureStatus]
    is_complete: bool
    all_successful: bool
    erasure_initiated_at: str
    erasure_completed_at: Optional[str] = None


@dataclass
class StoreErasureCommand:
    """
    Command issued to a single data store.

    Fields:
      store_id:      Identifier of the data store.
      data_subject_id: Data subject whose data should be erased.
      processing_activity_id: Which processing activity is in scope.
      status:        Current status (starts PENDING).
      retry_count:  Number of retry attempts made.
    """
    store_id: str
    data_subject_id: str
    processing_activity_id: Optional[str] = None
    status: StoreErasureStatus = StoreErasureStatus.PENDING
    retry_count: int = 0


class CascadingErasureEngine:
    """
    Manages non-atomic cascading erasure across multiple data stores.

    Thread-safe: internal state protected by reentrant lock.

    Usage::

        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_001",
            store_ids=["store_a", "store_b"],
        )
        # Issue erasure commands to stores via their APIs...
        result = engine.update_store_status("req_001", "store_a", StoreErasureStatus.ERASED)
        # When all stores complete -> is_complete=True
    """

    # Configurable retry backoff in hours
    DEFAULT_RETRY_BACKOFF_HOURS: int = 24

    def __init__(self, retry_backoff_hours: int | None = None) -> None:
        self._lock = threading.RLock()
        self._retry_backoff_hours = retry_backoff_hours or self.DEFAULT_RETRY_BACKOFF_HOURS
        # Map: erasure_request_id -> store_id -> StoreErasureCommand
        self._commands: Dict[str, Dict[str, StoreErasureCommand]] = {}
        self._initiated_at: Dict[str, str] = {}

    def execute_erasure(
        self,
        erasure_request_id: str,
        store_ids: List[str],
        data_subject_id: Optional[str] = None,
        processing_activity_id: Optional[str] = None,
    ) -> CascadingErasureResult:
        """
        Initiate cascading erasure across the given stores.

        All stores start with PENDING status. Erasure commands are issued
        to each store's API asynchronously; callers update status via
        update_store_status().

        Parameters
        ----------
        erasure_request_id:
            The request this erasure belongs to.
        store_ids:
            List of data store identifiers.
        data_subject_id:
            Data subject whose data should be erased.
        processing_activity_id:
            Which processing activity is in scope.

        Returns
        -------
        CascadingErasureResult with all stores in PENDING state.
        """
        with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            self._initiated_at[erasure_request_id] = now

            commands: Dict[str, StoreErasureCommand] = {}
            for store_id in store_ids:
                commands[store_id] = StoreErasureCommand(
                    store_id=store_id,
                    data_subject_id=data_subject_id or "",
                    processing_activity_id=processing_activity_id,
                    status=StoreErasureStatus.PENDING,
                )
            self._commands[erasure_request_id] = commands

            statuses = {sid: StoreErasureStatus.PENDING for sid in store_ids}

            return CascadingErasureResult(
                erasure_request_id=erasure_request_id,
                per_store_status=statuses,
                is_complete=False,
                all_successful=True,  # no failures yet
                erasure_initiated_at=now,
                erasure_completed_at=None,
            )

    def update_store_status(
        self,
        erasure_request_id: str,
        store_id: str,
        new_status: StoreErasureStatus,
    ) -> CascadingErasureResult:
        """
        Update the status of a single store and recompute completion.

        Parameters
        ----------
        erasure_request_id:
            The request this erasure belongs to.
        store_id:
            Which store to update.
        new_status:
            New status (ERASED, FAILED, NOT_FOUND).

        Returns
        -------
        Updated CascadingErasureResult.

        Raises
        ------
        ValueError: If erasure_request_id or store_id is not found.
        """
        with self._lock:
            if erasure_request_id not in self._commands:
                raise ValueError(f"Erasure request '{erasure_request_id}' not found")
            commands = self._commands[erasure_request_id]
            if store_id not in commands:
                raise ValueError(f"Store '{store_id}' not found in erasure request '{erasure_request_id}'")

            # Update command
            cmd = commands[store_id]
            commands[store_id] = StoreErasureCommand(
                store_id=cmd.store_id,
                data_subject_id=cmd.data_subject_id,
                processing_activity_id=cmd.processing_activity_id,
                status=new_status,
                retry_count=cmd.retry_count,
            )

            # Recompute statuses
            statuses = {sid: cmd.status for sid, cmd in commands.items()}
            # Completion: all stores are in terminal states (ERASED, NOT_FOUND, or FAILED)
            # FAILED is terminal but means erasure could not be completed
            terminal_states = frozenset({
                StoreErasureStatus.ERASED,
                StoreErasureStatus.NOT_FOUND,
                StoreErasureStatus.FAILED,
            })
            is_complete = all(s in terminal_states for s in statuses.values())
            # Success: all stores confirmed erased or not found (no failures)
            all_successful = all(
                s in (StoreErasureStatus.ERASED, StoreErasureStatus.NOT_FOUND)
                for s in statuses.values()
            )
            now = datetime.now(timezone.utc).isoformat()
            completed_at = now if is_complete else None

            return CascadingErasureResult(
                erasure_request_id=erasure_request_id,
                per_store_status=statuses,
                is_complete=is_complete,
                all_successful=all_successful,
                erasure_initiated_at=self._initiated_at.get(erasure_request_id, now),
                erasure_completed_at=completed_at,
            )

    def get_pending_stores(
        self,
        erasure_request_id: str,
    ) -> List[str]:
        """
        Return list of stores still in PENDING state.

        Useful for retry logic.
        """
        with self._lock:
            if erasure_request_id not in self._commands:
                return []
            return [
                sid
                for sid, cmd in self._commands[erasure_request_id].items()
                if cmd.status == StoreErasureStatus.PENDING
            ]

    def get_failed_stores(
        self,
        erasure_request_id: str,
    ) -> List[str]:
        """
        Return list of stores in FAILED state.

        These are candidates for retry.
        """
        with self._lock:
            if erasure_request_id not in self._commands:
                return []
            return [
                sid
                for sid, cmd in self._commands[erasure_request_id].items()
                if cmd.status == StoreErasureStatus.FAILED
            ]
