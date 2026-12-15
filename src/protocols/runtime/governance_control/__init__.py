"""
Governance Control Plane — WQ-286.

Read-only aggregation layer providing a system-wide view of governance posture.

Modules:
    schema      — Frozen dataclass types for the control plane state model.
    aggregator — GovernanceControlPlane that reads from existing runtime stores
                 and produces GovernanceControlState summaries.
"""

from .schema import (
    ActiveOverride,
    ActiveViolation,
    GovernanceControlState,
    OrgPostureSummary,
    OrgRiskLevel,
    ViolationSeverity,
    WorkflowStateSummary,
)
from .aggregator import GovernanceControlPlane

__all__ = [
    "ActiveOverride",
    "ActiveViolation",
    "GovernanceControlState",
    "GovernanceControlPlane",
    "OrgPostureSummary",
    "OrgRiskLevel",
    "ViolationSeverity",
    "WorkflowStateSummary",
]
