"""
runtime.scope — Governance Scope Declaration & Boundary Definition (WQ-276, WQ-294).

Public exports for consumers of the scope subsystem.
"""

from src.protocols.runtime.scope.schema import ScopeEntryType, ScopeEntry, ScopeDeclaration
from src.protocols.runtime.scope.registry import ScopeRegistry
from src.protocols.runtime.scope.gap_detector import ScopeGapDetector, DiscoverySource, NullDiscoverySource
from src.protocols.runtime.scope.discovery import RuntimeRegistryDiscoverySource
from src.protocols.runtime.scope.tracker import WorkflowScopeTracker, WorkflowScopeRegistration
from src.protocols.runtime.scope.coverage import GovernanceCoverageChecker, CoverageReport, BlindSpot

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
