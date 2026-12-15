"""continuity.drift.sentinel — re-export of runtime.governance.drift_sentinel (WQ-UNI-3365).

Infrastructure-drift surface (model upgrade / provider behavior / tool
routing / connector / API contract). Surface re-exported verbatim; no
behavior duplication.
"""
from __future__ import annotations

from src.protocols.runtime.governance.drift_sentinel import (  # noqa: F401
    DRIFT_VECTORS,
    SEVERITIES,
    ApiContractDetector,
    ConnectorDetector,
    DriftAnnotation,
    DriftAnnotator,
    DriftDetector,
    DriftSentinelError,
    DriftSentinelStore,
    DriftSignal,
    DriftSummary,
    InvalidSignal,
    ModelUpgradeDetector,
    ProviderBehaviorDetector,
    ReceiptRef,
    ToolRoutingDetector,
    UnknownVector,
    diff_schemas,
)

__all__ = [
    "DRIFT_VECTORS",
    "SEVERITIES",
    "DriftSentinelError",
    "UnknownVector",
    "InvalidSignal",
    "DriftSignal",
    "DriftSummary",
    "DriftSentinelStore",
    "DriftDetector",
    "ModelUpgradeDetector",
    "ProviderBehaviorDetector",
    "ToolRoutingDetector",
    "ConnectorDetector",
    "diff_schemas",
    "ApiContractDetector",
    "DriftAnnotation",
    "ReceiptRef",
    "DriftAnnotator",
]
