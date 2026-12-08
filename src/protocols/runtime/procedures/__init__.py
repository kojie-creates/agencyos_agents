"""
runtime.procedures — Operational Procedures & Incident Governance Framework (WQ-308).

Public surface
--------------
Schema:
    ProcedureType       — enumeration of supported procedure kinds
    ProcedureRecord     — frozen dataclass representing a defined procedure
    ProcedureExecution  — frozen dataclass representing one triggered execution

Registry:
    ProcedureRegistry   — register(), get(), list_all()

Executor:
    ProcedureExecutor   — trigger(event_type, context) -> ProcedureExecution | None
"""

from .schema import ProcedureType, ProcedureRecord, ProcedureExecution
from .registry import ProcedureRegistry
from .executor import ProcedureExecutor

__all__ = [
    "ProcedureType",
    "ProcedureRecord",
    "ProcedureExecution",
    "ProcedureRegistry",
    "ProcedureExecutor",
]
