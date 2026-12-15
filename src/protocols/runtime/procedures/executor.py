"""
Procedure Executor — WQ-308.

Triggers procedures matched by event_type and logs each execution as an
immutable ProcedureExecution record in an append-only execution log.

Design constraints:
    - Logging only: no workflow automation is performed.
    - Each trigger generates one ProcedureExecution per matched procedure.
    - Execution log is in-memory (list); callers may inject a persist callback.
    - No I/O in this module.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from .registry import ProcedureRegistry
from .schema import ProcedureExecution


class ProcedureExecutor:
    """
    Matches events to registered procedures and logs executions.

    Args:
        registry     : ProcedureRegistry to look up procedures from.
        on_execution : Optional callback invoked with each ProcedureExecution
                       immediately after it is appended. Useful for persistence
                       or external notification without coupling this module to I/O.

    Methods
    -------
    trigger(event_type, context, actor, notes) -> List[ProcedureExecution]
        Find all procedures whose trigger_events include event_type.
        For each match, create and log a ProcedureExecution.
        Returns the list of executions created (empty list if no procedures matched).

    list_executions() -> List[ProcedureExecution]
        Return all logged executions in insertion order.

    list_executions_for_procedure(procedure_id) -> List[ProcedureExecution]
        Return all executions for a specific procedure.
    """

    def __init__(
        self,
        registry: ProcedureRegistry,
        on_execution: Optional[Callable[[ProcedureExecution], None]] = None,
    ) -> None:
        self._registry = registry
        self._on_execution = on_execution
        self._lock = threading.Lock()
        self._executions: List[ProcedureExecution] = []

    def trigger(
        self,
        event_type: str,
        context: Optional[Dict[str, Any]] = None,
        actor: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> List[ProcedureExecution]:
        """
        Trigger all procedures registered for event_type.

        Returns a list of ProcedureExecution records — one per matched procedure.
        Returns an empty list if no procedures are registered for the event.
        """
        matched = self._registry.get_by_event(event_type)
        executions: List[ProcedureExecution] = []
        now = datetime.now(timezone.utc).isoformat()

        for procedure in matched:
            execution = ProcedureExecution(
                execution_id=str(uuid.uuid4()),
                procedure_id=procedure.procedure_id,
                triggered_by=event_type,
                event_context=context or {},
                executed_at=now,
                actor=actor,
                notes=notes,
            )
            with self._lock:
                self._executions.append(execution)
            if self._on_execution is not None:
                self._on_execution(execution)
            executions.append(execution)

        return executions

    def list_executions(self) -> List[ProcedureExecution]:
        with self._lock:
            return list(self._executions)

    def list_executions_for_procedure(
        self, procedure_id: str
    ) -> List[ProcedureExecution]:
        with self._lock:
            return [
                e for e in self._executions
                if e.procedure_id == procedure_id
            ]
