"""Cross-layer evidence envelope, custody, sync, conflict, and regulatory
attention helpers per WQ-UNI-3274 design doc.

Scope: schema + protocol stubs only. No transport, no storage backend.
"""

from src.protocols.runtime.cross_layer.envelope import (
    Envelope,
    EventKind,
    EvidenceRef,
    FetchPolicy,
    GapMarker,
    Layer,
    LocalPayload,
    LanPayload,
    EnterprisePayload,
    RegulatoryDiscoveryPayload,
    RegulatoryAttention,
    SubjectRef,
    canonical_json,
    compute_payload_hash,
    compute_envelope_hash,
)
from src.protocols.runtime.cross_layer.custody import (
    CustodyChain,
    CustodyHop,
    Transport,
)
from src.protocols.runtime.cross_layer.conflict import (
    ConflictClass,
    ConflictEnvelope,
    QuarantineState,
)
from src.protocols.runtime.cross_layer.sync import (
    BackfillState,
    SyncProtocol,
    SyncOperation,
    INVALID_TRANSITION_MSG,
)
from src.protocols.runtime.cross_layer.regulatory_attention import (
    RegulatoryAttentionPropagator,
    DowngradeNotAllowed,
)

__all__ = [
    "Envelope",
    "EventKind",
    "EvidenceRef",
    "FetchPolicy",
    "GapMarker",
    "Layer",
    "LocalPayload",
    "LanPayload",
    "EnterprisePayload",
    "RegulatoryDiscoveryPayload",
    "RegulatoryAttention",
    "SubjectRef",
    "canonical_json",
    "compute_payload_hash",
    "compute_envelope_hash",
    "CustodyChain",
    "CustodyHop",
    "Transport",
    "ConflictClass",
    "ConflictEnvelope",
    "QuarantineState",
    "BackfillState",
    "SyncProtocol",
    "SyncOperation",
    "INVALID_TRANSITION_MSG",
    "RegulatoryAttentionPropagator",
    "DowngradeNotAllowed",
]
