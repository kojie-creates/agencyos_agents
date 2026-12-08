"""
runtime.boundary — Execution Boundary Enforcement Reporting (WQ-268).

Exports:
    BoundaryVerdict           — enum: enforced | violated | not_applicable
    BoundaryCheckRecord       — frozen dataclass: per-check record
    BoundaryEnforcementWriter — writes boundary_check events to ImmutableEventLog
    BoundaryReporter          — reads and groups boundary_check events by decision_id
"""

from runtime.boundary.schema import BoundaryCheckRecord, BoundaryVerdict
from runtime.boundary.writer import BoundaryEnforcementWriter
from runtime.boundary.reporter import BoundaryReporter, BoundaryDecisionSummary
from runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode

__all__ = [
    "BoundaryVerdict",
    "BoundaryCheckRecord",
    "BoundaryEnforcementWriter",
    "BoundaryReporter",
    "BoundaryDecisionSummary",
    "ExecutionBoundaryState",
    "SimulationMode",
    "BoundaryResult",
]
