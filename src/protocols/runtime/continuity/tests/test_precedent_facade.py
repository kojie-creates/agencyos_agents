"""WQ-UNI-3417 — facade re-export contract for runtime.continuity.precedent.

Asserts the continuity facade exposes the actual WQ-UNI-3274 cross-layer
evidence envelope symbols and re-exports them object-identically.
Behavior tests for the underlying envelope live in
tests/cross_layer/test_envelope.py and are not duplicated here.
"""
from __future__ import annotations

import runtime.continuity.precedent as facade
from src.protocols.runtime.cross_layer import envelope as src_envelope


ENVELOPE_EXPORTS = [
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

SPECULATIVE_NAMES = ["CrossLayerEnvelope", "emit_cross_layer_evidence"]


def test_package_import():
    from src.protocols.runtime.continuity import precedent as imported

    assert imported is facade


def test_facade_exposes_envelope_exports():
    for name in ENVELOPE_EXPORTS:
        assert hasattr(facade, name), f"facade missing {name}"


def test_facade_all_covers_exports():
    expected = set(ENVELOPE_EXPORTS)
    assert expected.issubset(set(facade.__all__))


def test_envelope_exports_object_identity():
    assert facade.Envelope is src_envelope.Envelope
    assert facade.SubjectRef is src_envelope.SubjectRef
    assert facade.EvidenceRef is src_envelope.EvidenceRef
    assert facade.EventKind is src_envelope.EventKind
    assert facade.Layer is src_envelope.Layer
    assert facade.FetchPolicy is src_envelope.FetchPolicy
    assert facade.GapMarker is src_envelope.GapMarker
    assert facade.LocalPayload is src_envelope.LocalPayload
    assert facade.LanPayload is src_envelope.LanPayload
    assert facade.EnterprisePayload is src_envelope.EnterprisePayload
    assert facade.RegulatoryAttention is src_envelope.RegulatoryAttention
    assert facade.RegulatoryDiscoveryPayload is src_envelope.RegulatoryDiscoveryPayload
    assert facade.canonical_json is src_envelope.canonical_json
    assert facade.compute_envelope_hash is src_envelope.compute_envelope_hash
    assert facade.compute_payload_hash is src_envelope.compute_payload_hash


def test_no_speculative_names_exported():
    for name in SPECULATIVE_NAMES:
        assert not hasattr(facade, name), f"facade unexpectedly exposes {name}"
        assert name not in facade.__all__


def test_no_runtime_memory_path_used():
    src_file = (facade.__file__ or "").replace("\\", "/")
    assert "runtime/memory/" not in src_file
    for name in ENVELOPE_EXPORTS:
        obj = getattr(facade, name)
        mod = getattr(obj, "__module__", "")
        assert not mod.startswith("runtime.memory"), f"{name} sourced from src.protocols.runtime.memory"
