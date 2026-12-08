"""
runtime.regulatory_interpretation — Regulatory Interpretation Validation & Dispute Tracking (WQ-309).

Public surface
--------------
Schema:
    InterpretationStatus    — enumeration of interpretation lifecycle states
    DisputeStatus           — enumeration of dispute lifecycle states
    RegulatoryInterpretation — frozen dataclass for a versioned interpretation
    RegulatorInteraction    — frozen dataclass for a regulator interaction log entry
    InterpretationDispute   — frozen dataclass for a dispute record
    InterpretationArtifactRef — frozen dataclass for artifact reference

Store:
    InterpretationStore     — add(), get(), list_all(), list_by_framework(), list_by_policy(),
                              list_by_rule(), list_by_status(), get_version_chain()

    DisputeStore            — add(), get(), list_all(), list_by_interpretation(),
                              list_by_status()

Service:
    DisputeRevalidationService — WQ-328: wires dispute lifecycle to framework revalidation
                              and override creation
"""

from .schema import (
    InterpretationStatus,
    DisputeStatus,
    RegulatoryInterpretation,
    RegulatorInteraction,
    InterpretationDispute,
    InterpretationArtifactRef,
)
from .store import InterpretationStore, DisputeStore
from .dispute_service import DisputeRevalidationService
from .engagement_bridge import (
    DisputeEngagementBridge,
    default_dispute_bridge,
    default_dispute_store,
    _reset_default_dispute_bridge,
)

__all__ = [
    "InterpretationStatus",
    "DisputeStatus",
    "RegulatoryInterpretation",
    "RegulatorInteraction",
    "InterpretationDispute",
    "InterpretationArtifactRef",
    "InterpretationStore",
    "DisputeStore",
    "DisputeRevalidationService",
    "DisputeEngagementBridge",
    "default_dispute_bridge",
    "default_dispute_store",
]
