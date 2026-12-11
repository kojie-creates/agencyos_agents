"""
WQ-UNI-2958 — eIDAS 2.0 Art 34 long-term archival re-stamp tests.

Covers the architect-mandated 7-test contract:

    T1. Single re-stamp round-trip.
    T2. Two-generation chain verifies.
    T3. Expired-chain invalidation (temporal invariant breach).
    T4. Alert fires at threshold.
    T5. Bulk-action rejected (single-id API only).
    T6. Non-qualified TSA at stamping time (historical check).
    T7. Pre-Art-34 backward compat (records without restamp_chain_id).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import pytest

from src.protocols.runtime.governance.restamp_policy import ReStampPolicy
from src.protocols.runtime.governance.signature_engine import QualifiedSignatureEngine
from src.protocols.runtime.governance.signature_schema import (
    DuplicateOperatorAttestation,
    HashAlgorithm,
    KeyType,
    ReStampDueEvent,
    ReStampRecord,
    SignatureError,
    SignatureRecord,
    SignatureType,
    StubTSAAuthorityHistory,
    TimestampToken,
    TSAAuthorityHistory,
)
from src.protocols.runtime.governance.signature_store import SignatureStore


# ---------------------------------------------------------------------------
# Fixtures / stubs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _StubBindingTSA:
    """Qualified-stub TSA; deterministic token value."""
    authority_id: str = "tsa:test-qtsp"
    legally_binding: bool = True
    algorithm: str = "rfc3161-sha256"
    _stamp_at: str = "2026-04-21T00:00:00+00:00"

    def stamp(self, payload_hash: str) -> TimestampToken:
        return TimestampToken(
            token=f"b64token::{payload_hash[:12]}",
            authority_id=self.authority_id,
            legally_binding=self.legally_binding,
            algorithm=self.algorithm,
            stamped_at=self._stamp_at,
        )

    def verify(self, token: str, payload_hash: str) -> bool:
        return token == f"b64token::{payload_hash[:12]}"


@dataclass(frozen=True)
class _StubBindingTSA2:
    """Second qualified-stub TSA with distinct authority_id."""
    authority_id: str = "tsa:test-qtsp-2"
    legally_binding: bool = True
    algorithm: str = "rfc3161-sha256"
    _stamp_at: str = "2027-01-01T00:00:00+00:00"

    def stamp(self, payload_hash: str) -> TimestampToken:
        return TimestampToken(
            token=f"b64tokenB::{payload_hash[:12]}",
            authority_id=self.authority_id,
            legally_binding=self.legally_binding,
            algorithm=self.algorithm,
            stamped_at=self._stamp_at,
        )

    def verify(self, token: str, payload_hash: str) -> bool:
        return token == f"b64tokenB::{payload_hash[:12]}"


@dataclass(frozen=True)
class _StubBindingTSA3:
    """Third TSA — used for expired-chain test; stamped AFTER prior expiry."""
    authority_id: str = "tsa:test-qtsp-3"
    legally_binding: bool = True
    algorithm: str = "rfc3161-sha256"
    _stamp_at: str = "2030-01-01T00:00:00+00:00"

    def stamp(self, payload_hash: str) -> TimestampToken:
        return TimestampToken(
            token=f"b64tokenC::{payload_hash[:12]}",
            authority_id=self.authority_id,
            legally_binding=self.legally_binding,
            algorithm=self.algorithm,
            stamped_at=self._stamp_at,
        )

    def verify(self, token: str, payload_hash: str) -> bool:
        return token == f"b64tokenC::{payload_hash[:12]}"


@dataclass
class _FakeHistory:
    """TSAAuthorityHistory test double with per-authority configuration."""
    qualified_map: dict
    expiry_map: dict

    def was_qualified(self, authority_id: str, at: str) -> bool:
        return self.qualified_map.get(authority_id, True)

    def cert_expiry(self, authority_id: str, at: str) -> Optional[str]:
        return self.expiry_map.get(authority_id)


_CERT_INFO = {"serial": "SN-1", "issuer": "Test-CA"}
_DOC_BYTES = b"hello-art-34"


def _make_engine(tmp_path, provider) -> QualifiedSignatureEngine:
    store = SignatureStore(storage_path=tmp_path / "sigs.jsonl")
    return QualifiedSignatureEngine(store=store, timestamp_provider=provider)


def _sign_qes(engine: QualifiedSignatureEngine) -> SignatureRecord:
    return engine.sign_document(
        document_or_action={"id": "doc-2958-1", "payload": "hello"},
        signer_identity_id="id-1",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        document_bytes=_DOC_BYTES,
        qscd_sole_control_attested=True,
    )


# ---------------------------------------------------------------------------
# T1 — Single re-stamp round-trip
# ---------------------------------------------------------------------------


def test_t1_single_restamp_round_trip(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)

    rst = engine.restamp_signature(
        signature_id=record.signature_id,
        operator_identity_id="op-alice",
        operator_attestation="attest-T1",
        timestamp_provider=_StubBindingTSA2(),
    )

    assert isinstance(rst, ReStampRecord)
    assert rst.signature_id == record.signature_id
    assert rst.generation == 1
    assert rst.prior_token == record.timestamp_token
    assert rst.prior_authority_id == record.timestamp_authority
    assert rst.authority_id == "tsa:test-qtsp-2"
    # Inductive payload_hash matches sha256(prior_token || original_payload_hash).
    expected_payload = hashlib.sha256(
        ((record.timestamp_token or "") + (record.document_hash or "")).encode()
    ).hexdigest()
    assert rst.payload_hash == expected_payload

    chain = engine.get_restamp_chain(record.signature_id)
    assert len(chain) == 1

    # Round-trip dict.
    again = ReStampRecord.from_dict(rst.to_dict())
    assert again == rst

    # Verify passes (future cert expiry).
    engine.set_tsa_authority_history(
        _FakeHistory(
            qualified_map={},  # defaults True
            expiry_map={
                "tsa:test-qtsp": "2040-01-01T00:00:00+00:00",
                "tsa:test-qtsp-2": "2040-01-01T00:00:00+00:00",
            },
        )
    )
    result = engine.verify_signature(record.signature_id, verified_by="tester")
    assert result.validation_status == "valid", result.failure_reasons


# ---------------------------------------------------------------------------
# T2 — Two-generation chain verifies
# ---------------------------------------------------------------------------


def test_t2_two_generation_chain_verifies(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)

    engine.restamp_signature(
        signature_id=record.signature_id,
        operator_identity_id="op-alice",
        operator_attestation="attest-T2-a",
        timestamp_provider=_StubBindingTSA2(),
    )
    engine.restamp_signature(
        signature_id=record.signature_id,
        operator_identity_id="op-alice",
        operator_attestation="attest-T2-b",
        timestamp_provider=_StubBindingTSA3(),
    )

    chain = engine.get_restamp_chain(record.signature_id)
    assert [link.generation for link in chain] == [1, 2]
    # Gen 2 prior_token binds to gen 1's token.
    assert chain[1].prior_token == chain[0].token
    # Gen 2 payload_hash = sha256(gen1.token || original_payload_hash).
    expected = hashlib.sha256(
        (chain[0].token + (record.document_hash or "")).encode()
    ).hexdigest()
    assert chain[1].payload_hash == expected

    engine.set_tsa_authority_history(
        _FakeHistory(
            qualified_map={},
            expiry_map={
                "tsa:test-qtsp": "2040-01-01T00:00:00+00:00",
                "tsa:test-qtsp-2": "2040-01-01T00:00:00+00:00",
                "tsa:test-qtsp-3": "2040-01-01T00:00:00+00:00",
            },
        )
    )
    result = engine.verify_signature(record.signature_id, verified_by="tester")
    assert result.validation_status == "valid", result.failure_reasons


# ---------------------------------------------------------------------------
# T3 — Expired-chain invalidation (temporal invariant breach)
# ---------------------------------------------------------------------------


def test_t3_expired_chain_invalidates(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())  # stamped_at 2026-04-21
    record = _sign_qes(engine)

    # Re-stamp at 2030-01-01 but mark original cert as expired on 2027-01-01.
    engine.restamp_signature(
        signature_id=record.signature_id,
        operator_identity_id="op-alice",
        operator_attestation="attest-T3",
        timestamp_provider=_StubBindingTSA3(),  # stamped_at 2030-01-01
    )

    engine.set_tsa_authority_history(
        _FakeHistory(
            qualified_map={},
            expiry_map={
                # Original cert expired BEFORE gen1 re-stamp at 2030.
                "tsa:test-qtsp": "2027-01-01T00:00:00+00:00",
                "tsa:test-qtsp-3": "2040-01-01T00:00:00+00:00",
            },
        )
    )
    result = engine.verify_signature(record.signature_id, verified_by="tester")
    assert result.validation_status != "valid"
    assert any(
        "re-stamp taken after prior cert expiry" in r
        for r in result.failure_reasons
    ), result.failure_reasons


# ---------------------------------------------------------------------------
# T4 — Alert fires at threshold
# ---------------------------------------------------------------------------


def test_t4_alert_fires_at_threshold(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)

    frozen_now = datetime(2026, 10, 1, tzinfo=timezone.utc)
    policy = ReStampPolicy(warn_window_days=90, clock=lambda: frozen_now)
    engine.set_restamp_policy(policy)

    # In-window: cert expires in 30 days -> alert.
    engine.track_signature_expiry(
        record.signature_id,
        (frozen_now + timedelta(days=30)).isoformat(),
    )
    events = engine.list_restamp_due()
    assert len(events) == 1
    assert isinstance(events[0], ReStampDueEvent)
    assert events[0].signature_id == record.signature_id
    assert events[0].current_generation == 0  # no re-stamps yet -> anchor

    # Out-of-window: cert expires in 200 days -> no alert.
    engine.track_signature_expiry(
        record.signature_id,
        (frozen_now + timedelta(days=200)).isoformat(),
    )
    assert engine.list_restamp_due() == []

    # Unknown expiry -> no alert (absence of data is not a trigger).
    engine.track_signature_expiry(record.signature_id, None)
    assert engine.list_restamp_due() == []


# ---------------------------------------------------------------------------
# T5 — Bulk-action rejected (single-id API only)
# ---------------------------------------------------------------------------


def test_t5_bulk_action_rejected(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())

    # (a) The API surface is single-id — passing a list is not a valid call.
    #     Naive fan-out with one shared attestation must trip the dedup.
    rec_a = _sign_qes(engine)
    rec_b = engine.sign_document(
        document_or_action={"id": "doc-2958-B", "payload": "other"},
        signer_identity_id="id-1",
        signature_type=SignatureType.QES,
        key_type=KeyType.RSA_3072,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
        document_bytes=b"other-bytes",
        qscd_sole_control_attested=True,
    )

    # First re-stamp with shared attestation succeeds.
    engine.restamp_signature(
        signature_id=rec_a.signature_id,
        operator_identity_id="op-alice",
        operator_attestation="SHARED-ATTESTATION",
        timestamp_provider=_StubBindingTSA2(),
    )
    # Second re-stamp with the SAME attestation within the dedup window is
    # rejected — scripted fan-out is visible.
    with pytest.raises(DuplicateOperatorAttestation):
        engine.restamp_signature(
            signature_id=rec_b.signature_id,
            operator_identity_id="op-alice",
            operator_attestation="SHARED-ATTESTATION",
            timestamp_provider=_StubBindingTSA2(),
        )

    # (b) No bulk method is exposed on the engine surface.
    assert not hasattr(engine, "restamp_signatures_bulk")
    assert not hasattr(engine, "restamp_all")
    assert not hasattr(engine, "restamp_by_query")


# ---------------------------------------------------------------------------
# T6 — Non-qualified TSA at stamping time (historical check)
# ---------------------------------------------------------------------------


def test_t6_non_qualified_tsa_at_stamping_time(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)
    engine.restamp_signature(
        signature_id=record.signature_id,
        operator_identity_id="op-alice",
        operator_attestation="attest-T6",
        timestamp_provider=_StubBindingTSA2(),
    )

    # LOTL stub says tsa:test-qtsp-2 was NOT qualified at its stamp time.
    engine.set_tsa_authority_history(
        _FakeHistory(
            qualified_map={
                "tsa:test-qtsp": True,
                "tsa:test-qtsp-2": False,
            },
            expiry_map={
                "tsa:test-qtsp": "2040-01-01T00:00:00+00:00",
                "tsa:test-qtsp-2": "2040-01-01T00:00:00+00:00",
            },
        )
    )
    result = engine.verify_signature(record.signature_id, verified_by="tester")
    assert result.validation_status != "valid"
    assert any(
        "not qualified at" in r for r in result.failure_reasons
    ), result.failure_reasons


# ---------------------------------------------------------------------------
# T7 — Pre-Art-34 backward compatibility
# ---------------------------------------------------------------------------


def test_t7_pre_art34_backward_compat(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)

    # No re-stamp applied. restamp_chain_id is None, chain store is empty.
    assert record.restamp_chain_id is None
    assert engine.get_restamp_chain(record.signature_id) == []

    # Verify takes the original single-token path unchanged.
    result = engine.verify_signature(record.signature_id, verified_by="tester")
    assert result.validation_status == "valid", result.failure_reasons

    # Dict round-trip includes the new field as None.
    d = record.to_dict()
    assert d["restamp_chain_id"] is None
    revived = SignatureRecord.from_dict(d)
    assert revived.restamp_chain_id is None


# ---------------------------------------------------------------------------
# Supplementary coverage for ReStampPolicy pure branches + error paths
# (kept minimal; T1-T7 remain the architect's canonical contract).
# ---------------------------------------------------------------------------


def test_policy_needs_restamp_none_expiry_returns_false(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)
    policy = ReStampPolicy(
        warn_window_days=90,
        clock=lambda: datetime(2026, 10, 1, tzinfo=timezone.utc),
    )
    assert policy.needs_restamp(record, [], None) is False
    assert policy.event_for(record, [], None) is None


def test_policy_event_for_uses_chain_tail_when_present(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)
    engine.restamp_signature(
        signature_id=record.signature_id,
        operator_identity_id="op-alice",
        operator_attestation="attest-tail",
        timestamp_provider=_StubBindingTSA2(),
    )
    chain = engine.get_restamp_chain(record.signature_id)
    frozen_now = datetime(2026, 10, 1, tzinfo=timezone.utc)
    policy = ReStampPolicy(warn_window_days=90, clock=lambda: frozen_now)
    event = policy.event_for(
        record,
        chain,
        (frozen_now + timedelta(days=10)).isoformat(),
    )
    assert event is not None
    assert event.current_generation == 1
    assert event.current_authority_id == "tsa:test-qtsp-2"
    assert event.days_until_expiry == 10


def test_restamp_rejects_non_qualified_signature(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    # Non-qualified SES signature.
    sig = engine.sign_document(
        document_or_action={"id": "doc-ses", "payload": "x"},
        signer_identity_id="id-1",
        signature_type=SignatureType.SES,
        key_type=KeyType.RSA_2048,
        hash_algorithm=HashAlgorithm.SHA256,
        signed_by="tester",
        certificate_info=_CERT_INFO,
    )
    with pytest.raises(SignatureError, match="Art 34"):
        engine.restamp_signature(
            signature_id=sig.signature_id,
            operator_identity_id="op-alice",
            operator_attestation="attest-x",
            timestamp_provider=_StubBindingTSA2(),
        )


def test_restamp_rejects_unknown_signature(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    with pytest.raises(SignatureError, match="not found"):
        engine.restamp_signature(
            signature_id="sig_missing",
            operator_identity_id="op-alice",
            operator_attestation="attest-missing",
            timestamp_provider=_StubBindingTSA2(),
        )


def test_restamp_rejects_empty_operator_identity(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)
    with pytest.raises(SignatureError, match="operator_identity_id"):
        engine.restamp_signature(
            signature_id=record.signature_id,
            operator_identity_id="",
            operator_attestation="attest-empty",
            timestamp_provider=_StubBindingTSA2(),
        )


def test_restamp_rejects_empty_attestation(tmp_path):
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)
    with pytest.raises(SignatureError, match="operator_attestation"):
        engine.restamp_signature(
            signature_id=record.signature_id,
            operator_identity_id="op-alice",
            operator_attestation="",
            timestamp_provider=_StubBindingTSA2(),
        )


def test_restamp_rejects_non_binding_provider(tmp_path):
    from src.protocols.runtime.governance.signature_schema import WallClockProvider
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)
    with pytest.raises(SignatureError, match="legally_binding"):
        engine.restamp_signature(
            signature_id=record.signature_id,
            operator_identity_id="op-alice",
            operator_attestation="attest-nb",
            timestamp_provider=WallClockProvider(),
        )


def test_policy_default_clock_and_naive_branches(tmp_path):
    # Default clock () — exercises _utcnow.
    policy = ReStampPolicy(warn_window_days=90)
    engine = _make_engine(tmp_path, _StubBindingTSA())
    record = _sign_qes(engine)
    # Very-far-future expiry -> False.
    assert policy.needs_restamp(record, [], "2099-01-01T00:00:00+00:00") is False

    # Naive-clock + naive-expiry branches.
    naive_clock = lambda: datetime(2026, 10, 1)  # no tzinfo
    policy2 = ReStampPolicy(warn_window_days=90, clock=naive_clock)
    naive_expiry = "2026-10-10T00:00:00"  # no tz -> treated as UTC
    assert policy2.needs_restamp(record, [], naive_expiry) is True
    event = policy2.event_for(record, [], naive_expiry)
    assert event is not None
    assert event.days_until_expiry == 9


def test_stub_tsa_authority_history_defaults():
    stub = StubTSAAuthorityHistory()
    assert stub.was_qualified("any", "2026-01-01T00:00:00+00:00") is True
    assert stub.cert_expiry("any", "2026-01-01T00:00:00+00:00") is None
    stub2 = StubTSAAuthorityHistory(default_cert_expiry="2040-01-01T00:00:00+00:00")
    assert stub2.cert_expiry("any", "x") == "2040-01-01T00:00:00+00:00"
