"""
runtime.scope — Governance Scope Declaration & Boundary Definition (WQ-276, WQ-294).

Public exports for consumers of the scope subsystem.
"""

from runtime.scope.schema import ScopeEntryType, ScopeEntry, ScopeDeclaration
from runtime.scope.registry import ScopeRegistry
from runtime.scope.gap_detector import ScopeGapDetector, DiscoverySource, NullDiscoverySource
from runtime.scope.discovery import RuntimeRegistryDiscoverySource
from runtime.scope.tracker import WorkflowScopeTracker, WorkflowScopeRegistration
from runtime.scope.coverage import GovernanceCoverageChecker, CoverageReport, BlindSpot

__all__ = [
    "ScopeEntryType",
    "ScopeEntry",
    "ScopeDeclaration",
    "ScopeRegistry",
    "ScopeGapDetector",
    "DiscoverySource",
    "NullDiscoverySource",
    "RuntimeRegistryDiscoverySource",
    "WorkflowScopeTracker",
    "WorkflowScopeRegistration",
    "GovernanceCoverageChecker",
    "CoverageReport",
    "BlindSpot",
]
