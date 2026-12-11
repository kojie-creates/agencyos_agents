# runtime/compliance/invariant/pssi/__init__.py
# PSSI — Pre-Symbolic Signal Interface
# OBEXGATE WQ-UNI-403 Phase 1 + WQ-UNI-406 Phase 3
#
# PSSI captures behavioral signals and derives a Decision Stability Index (DSI)
# used as an advisory governance input in the Assess layer.
#
# PSSI is NOT a peer package, NOT an EVF subcomponent, NOT part of PRISM.
# Orthogonal to EVF — no import dependency, only shared schema type coupling.
#
# Phase 1 (WQ-UNI-403): DSI derivation, Assess gateway schema, integration doc.
# Phase 3 (WQ-UNI-406): Persistent storage and access control.

from src.protocols.runtime.compliance.invariant.pssi.dsi_derivation import (
    DSISignalVector,
    DSIOutput,
    DSIWeights,
    derive_dsi,
    DEFAULT_DSI_WEIGHTS,
)

from src.protocols.runtime.compliance.invariant.pssi.assess_gateway_schema import (
    DSISignalForAssess,
    DSIConsultationOption,
    PSSIAssessGatewayContract,
)

from src.protocols.runtime.compliance.invariant.pssi.storage_schema import (
    # Retention policy types
    DSILogType,
    DSIRetentionTier,
    DSIAccessRole,
    DSIComplianceFramework,
    DSIRetentionPeriod,
    DSIRetentionPolicy,
    # Signal record types
    DSISignalRecord,
    DSIAccessAuditEntry,
    DSIKeyStoreLinkage,
)

from src.protocols.runtime.compliance.invariant.pssi.dsi_signal_store import DSISignalStore

from src.protocols.runtime.compliance.invariant.pssi.capture import (
    HesitationTracker,
    RevisionTracker,
    ConfidenceCapture,
    PSICaptureSession,
    PSICaptureState,
    HESITATION_CAP_MS,
    REVISION_COUNT_CAP,
    REVISION_DENSITY_CAP,
)

__all__ = [
    # dsi_derivation
    "DSISignalVector",
    "DSIOutput",
    "DSIWeights",
    "derive_dsi",
    "DEFAULT_DSI_WEIGHTS",
    # assess_gateway_schema
    "DSISignalForAssess",
    "DSIConsultationOption",
    "PSSIAssessGatewayContract",
    # storage_schema
    "DSILogType",
    "DSIRetentionTier",
    "DSIAccessRole",
    "DSIComplianceFramework",
    "DSIRetentionPeriod",
    "DSIRetentionPolicy",
    "DSISignalRecord",
    "DSIAccessAuditEntry",
    "DSIKeyStoreLinkage",
    # dsi_signal_store
    "DSISignalStore",
    # capture (Phase 2 — WQ-UNI-405)
    "HesitationTracker",
    "RevisionTracker",
    "ConfidenceCapture",
    "PSICaptureSession",
    "PSICaptureState",
    "HESITATION_CAP_MS",
    "REVISION_COUNT_CAP",
    "REVISION_DENSITY_CAP",
]
