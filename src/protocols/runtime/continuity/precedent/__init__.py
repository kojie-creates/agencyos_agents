"""continuity.precedent — facade re-export of cross-layer evidence envelope.

REQ-3412-005. Re-exports the cross-layer evidence primitives from the
existing implementation at ``runtime/cross_layer/envelope.py``
(WQ-UNI-3274), so consumers can import the Memory-node precedent surface
via ``from src.protocols.runtime.continuity import precedent``.

The cross-layer envelope IS the precedent-carrying primitive across
boundaries (Local / LAN / Enterprise / RegulatoryDiscovery) — it is the
unit of institutional precedent that node 6 (Continuity) preserves.

Design/code naming reconciliation
---------------------------------
The architect design (WQ-UNI-3412 §4.3) speculatively named the class
``CrossLayerEnvelope`` and a function ``emit_cross_layer_evidence`` that
do not exist on disk. The actual on-disk surface uses ``Envelope`` (the
canonical dataclass) and ``compute_envelope_hash`` (the deterministic
hash helper); there is no separate ``emit_*`` transport function — the
envelope is pure-Python and transport-agnostic per the WQ-UNI-3274 design.
This facade re-exports the actual symbols. The design-vs-code naming
drift is flagged in team/handoffs/WQ-UNI-3412_implementation_report.md
and should be reconciled by the per-family engineering ticket
WQ-UNI-3416.

Source module: runtime/cross_layer/envelope.py
"""
from __future__ import annotations

from src.protocols.runtime.cross_layer.envelope import (  # noqa: F401
    EnterprisePayload,
    Envelope,
    EventKind,
    EvidenceRef,
    FetchPolicy,
    GapMarker,
    LanPayload,
    Layer,
    LocalPayload,
    RegulatoryAttention,
    RegulatoryDiscoveryPayload,
    SubjectRef,
    canonical_json,
    compute_envelope_hash,
    compute_payload_hash,
)

__all__ = [
    "EnterprisePayload",
    "Envelope",
    "EventKind",
    "EvidenceRef",
    "FetchPolicy",
    "GapMarker",
    "LanPayload",
    "Layer",
    "LocalPayload",
    "RegulatoryAttention",
    "RegulatoryDiscoveryPayload",
    "SubjectRef",
    "canonical_json",
    "compute_envelope_hash",
    "compute_payload_hash",
]
