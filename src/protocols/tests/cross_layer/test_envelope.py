"""Envelope round-trip + required-field tests (WQ-UNI-3274 §2 + §4)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.cross_layer.envelope import (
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


def _subject() -> SubjectRef:
    return SubjectRef(
        type="model_run", id="run-1", uri="ilg://t/run/1",
        integrity_hash="deadbeef",
    )


def _local_payload(decision: str = "allow", user_ack=None) -> LocalPayload:
    return LocalPayload(
        device_fingerprint="dev-1",
        capture_mode="passive",
        local_policy_decision=decision,
        sealed_evidence=True,
        user_ack=user_ack,
    )


def _build_local_envelope() -> Envelope:
    payload = _local_payload()
    p_hash = compute_payload_hash(payload)
    env = Envelope(
        envelope_id="env-1",
        envelope_version="1.0.0",
        tenant_id="tenant-a",
        layer=Layer.LOCAL,
        emitter_id="emitter-1",
        emitted_at="2026-05-17T00:00:00Z",
        received_at="2026-05-17T00:00:01Z",
        event_kind=EventKind.GOVERNANCE,
        subject_ref=_subject(),
        evidence_refs=[],
        payload=payload,
        payload_hash=p_hash,
        envelope_hash="placeholder",
        regulatory_attention=RegulatoryAttention.NONE,
        correlation_id="corr-1",
        gap_marker=GapMarker.NONE,
    )
    env.envelope_hash = compute_envelope_hash(env)
    return env


def test_local_envelope_roundtrip_and_hash_stable():
    env = _build_local_envelope()
    d = env.to_dict()
    h1 = Envelope.envelope_hash_for(d)
    h2 = Envelope.envelope_hash_for(d)
    assert h1 == h2
    assert env.payload_hash == compute_payload_hash(env.payload)
    assert d["layer"] == "local"
    assert d["payload"]["device_fingerprint"] == "dev-1"


def test_canonical_json_is_sorted_and_compact():
    out = canonical_json({"b": 1, "a": [3, 2]})
    assert out == '{"a":[3,2],"b":1}'


def test_missing_required_field_raises():
    payload = _local_payload()
    with pytest.raises(ValueError, match="envelope_id"):
        Envelope(
            envelope_id="",
            envelope_version="1.0.0",
            tenant_id="t",
            layer=Layer.LOCAL,
            emitter_id="e",
            emitted_at="t1",
            received_at="t2",
            event_kind=EventKind.GOVERNANCE,
            subject_ref=_subject(),
            evidence_refs=[],
            payload=payload,
            payload_hash="x",
            envelope_hash="y",
            regulatory_attention=RegulatoryAttention.NONE,
            correlation_id="c",
            gap_marker=GapMarker.NONE,
        )


def test_layer_payload_mismatch_raises():
    payload = _local_payload()
    with pytest.raises(ValueError, match="does not match payload"):
        Envelope(
            envelope_id="e1",
            envelope_version="1.0.0",
            tenant_id="t",
            layer=Layer.ENTERPRISE,  # mismatch
            emitter_id="e",
            emitted_at="t1",
            received_at="t2",
            event_kind=EventKind.GOVERNANCE,
            subject_ref=_subject(),
            evidence_refs=[],
            payload=payload,
            payload_hash="x",
            envelope_hash="y",
            regulatory_attention=RegulatoryAttention.NONE,
            correlation_id="c",
            gap_marker=GapMarker.NONE,
        )


def test_subject_ref_validation():
    with pytest.raises(ValueError):
        SubjectRef(type="bogus", id="x", uri="u")
    with pytest.raises(ValueError):
        SubjectRef(type="model_run", id="", uri="u")


def test_evidence_ref_validation():
    ref = EvidenceRef(
        kind="log", uri="u", hash="h", size_bytes=10,
        retrieval_layer=Layer.LOCAL, fetch_policy=FetchPolicy.SEALED,
    )
    assert ref.algo == "sha256"
    with pytest.raises(ValueError):
        EvidenceRef(
            kind="bad", uri="u", hash="h", size_bytes=1,
            retrieval_layer=Layer.LOCAL, fetch_policy=FetchPolicy.EAGER,
        )
    with pytest.raises(ValueError):
        EvidenceRef(
            kind="log", uri="u", hash="h", size_bytes=-1,
            retrieval_layer=Layer.LOCAL, fetch_policy=FetchPolicy.EAGER,
        )


def test_local_payload_hold_requires_user_ack():
    with pytest.raises(ValueError, match="user_ack required"):
        LocalPayload(
            device_fingerprint="d",
            capture_mode="passive",
            local_policy_decision="hold",
            sealed_evidence=False,
        )
    # Valid when ack provided
    LocalPayload(
        device_fingerprint="d",
        capture_mode="instrumented",
        local_policy_decision="hold",
        sealed_evidence=False,
        user_ack={"who": "user-1"},
    )


def test_local_payload_invalid_capture_and_decision():
    with pytest.raises(ValueError):
        LocalPayload(
            device_fingerprint="d", capture_mode="bogus",
            local_policy_decision="allow", sealed_evidence=False,
        )
    with pytest.raises(ValueError):
        LocalPayload(
            device_fingerprint="d", capture_mode="passive",
            local_policy_decision="bogus", sealed_evidence=False,
        )


def test_lan_payload_validation():
    p = LanPayload(
        segment_id="seg-1",
        device_set=("d1", "d2"),
        correlation_window_start="t0",
        correlation_window_end="t1",
        aggregation_kind="count",
        upstream_filter={"redact": ["pii"]},
    )
    assert p.layer == Layer.LAN
    with pytest.raises(ValueError):
        LanPayload(
            segment_id="s", device_set=(),
            correlation_window_start="a", correlation_window_end="b",
            aggregation_kind="bogus", upstream_filter={},
        )


def test_enterprise_payload_validation():
    p = EnterprisePayload(
        policy_ref={"id": "p"},
        decision="allow",
        invariant_refs=("inv-1",),
        signer_id="signer-x",
        escalation_target="none",
        attribution={"actor_id": "a", "role": "r", "authority_chain": []},
    )
    assert p.layer == Layer.ENTERPRISE
    with pytest.raises(ValueError):
        EnterprisePayload(
            policy_ref={}, decision="bogus", invariant_refs=(),
            signer_id="s", escalation_target="none", attribution={},
        )
    with pytest.raises(ValueError):
        EnterprisePayload(
            policy_ref={}, decision="allow", invariant_refs=(),
            signer_id="s", escalation_target="bogus", attribution={},
        )


def test_regulatory_discovery_payload_validation():
    p = RegulatoryDiscoveryPayload(
        jurisdiction="EU",
        framework_refs=("eu_ai_act_art_26",),
        disclosure_class="regulator_only",
        retention_policy_ref="ret-1",
        projection_of=("env-1", "env-2"),
        redaction_manifest={"redacted_fields": ["payload.signer_id"]},
    )
    assert p.layer == Layer.REGULATORY_DISCOVERY
    with pytest.raises(ValueError):
        RegulatoryDiscoveryPayload(
            jurisdiction="EU", framework_refs=(),
            disclosure_class="bogus", retention_policy_ref="r",
            projection_of=(), redaction_manifest={},
        )


def test_envelope_with_evidence_refs_and_signatures():
    payload = _local_payload()
    ev = EvidenceRef(
        kind="receipt", uri="u", hash="h", size_bytes=1,
        retrieval_layer=Layer.LOCAL, fetch_policy=FetchPolicy.LAZY,
    )
    env = Envelope(
        envelope_id="e2",
        envelope_version="1.0.0",
        tenant_id="t",
        layer=Layer.LOCAL,
        emitter_id="em",
        emitted_at="t1",
        received_at="t2",
        event_kind=EventKind.ATTESTATION,
        subject_ref=_subject(),
        evidence_refs=[ev],
        payload=payload,
        payload_hash=compute_payload_hash(payload),
        envelope_hash="h",
        regulatory_attention=RegulatoryAttention.NONE,
        correlation_id="c",
        gap_marker=GapMarker.NONE,
        signatures=[{"signer": "x", "sig": "abc"}],
        supersedes="env-prev",
    )
    d = env.to_dict()
    assert d["supersedes"] == "env-prev"
    assert d["signatures"][0]["signer"] == "x"
    assert d["evidence_refs"][0]["kind"] == "receipt"


def test_unregistered_payload_type_raises():
    class WeirdPayload:
        layer = Layer.LOCAL

    with pytest.raises(ValueError, match="not registered"):
        Envelope(
            envelope_id="e",
            envelope_version="1.0.0",
            tenant_id="t",
            layer=Layer.LOCAL,
            emitter_id="em",
            emitted_at="t1",
            received_at="t2",
            event_kind=EventKind.GOVERNANCE,
            subject_ref=_subject(),
            evidence_refs=[],
            payload=WeirdPayload(),
            payload_hash="h",
            envelope_hash="h",
            regulatory_attention=RegulatoryAttention.NONE,
            correlation_id="c",
            gap_marker=GapMarker.NONE,
        )


def test_canonical_json_normalises_nested_dataclass():
    payload = _local_payload()
    j = canonical_json(payload)
    assert '"device_fingerprint":"dev-1"' in j


def test_canonical_json_normalises_tuple_and_enum():
    out = canonical_json({"l": Layer.LOCAL, "t": (1, 2)})
    assert out == '{"l":"local","t":[1,2]}'
