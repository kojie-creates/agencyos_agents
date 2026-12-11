"""
runtime/secrets/tests/test_hybrid_crypto.py -- WQ-UNI-019

Unit tests for Cryptographic Agility & Hybrid Mode.

Coverage:
  - HybridAlgorithmPair construction (valid + all invalid paths)
  - HybridSignatureBundle construction (valid + all invalid paths)
  - AlgorithmSwitchRecord construction (valid + all invalid paths)
  - HybridCryptoEngine.register_pair (happy path, duplicate rejection)
  - HybridCryptoEngine.switch_pair (happy path, unregistered pair, naive datetime)
  - HybridCryptoEngine.sign (happy path, no active pair, empty payload, signer error)
  - HybridCryptoEngine.verify (both valid, classical only, pqc only, both invalid,
    unknown pair, verification error from signer, naive datetime)
  - Algorithm switching: old bundles verifiable after switch
  - Deterministic replay: identical inputs → identical outputs
  - Temporal validity context present on all results
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.secrets_management.hybrid_crypto import (
    AlgorithmSwitchRecord,
    HybridAlgorithmPair,
    HybridCryptoEngine,
    HybridCryptoError,
    HybridSignatureBundle,
    HybridVerificationStatus,
    Signer,
)


# ---------------------------------------------------------------------------
# Test signers
# ---------------------------------------------------------------------------

class StubSigner:
    """
    Deterministic stub signer.  Signs by XORing each byte with a fixed mask,
    verifies by checking the same XOR property.  Entirely fake crypto —
    suitable only for unit testing the hybrid layer.
    """

    def __init__(self, algorithm_id: str, mask: int = 0xAA) -> None:
        self._algorithm_id = algorithm_id
        self._mask = mask & 0xFF

    @property
    def algorithm_id(self) -> str:
        return self._algorithm_id

    def sign(self, payload: bytes) -> bytes:
        return bytes(b ^ self._mask for b in payload)

    def verify(self, payload: bytes, signature: bytes) -> bool:
        if len(payload) != len(signature):
            return False
        return all((p ^ self._mask) == s for p, s in zip(payload, signature))


class RaisingSignerOnSign:
    """Signer that raises on sign()."""

    @property
    def algorithm_id(self) -> str:
        return "RAISING-SIGN"

    def sign(self, payload: bytes) -> bytes:
        raise RuntimeError("deliberate sign failure")

    def verify(self, payload: bytes, signature: bytes) -> bool:
        return False


class RaisingSignerOnVerify:
    """Signer that raises on verify()."""

    @property
    def algorithm_id(self) -> str:
        return "RAISING-VERIFY"

    def sign(self, payload: bytes) -> bytes:
        return b"sig"

    def verify(self, payload: bytes, signature: bytes) -> bool:
        raise HybridCryptoError("deliberate verify failure")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

FIXED_NOW = datetime(2026, 4, 14, 12, 0, 0, tzinfo=timezone.utc)
PAYLOAD = b"hello hybrid world"


def make_pair(
    pair_id: str = "pair-A",
    classical_id: str = "ECDSA-P256",
    pqc_id: str = "ML-DSA-65",
    classical_mask: int = 0xAA,
    pqc_mask: int = 0x55,
) -> HybridAlgorithmPair:
    return HybridAlgorithmPair(
        classical_signer=StubSigner(classical_id, classical_mask),
        pqc_signer=StubSigner(pqc_id, pqc_mask),
        pair_id=pair_id,
    )


def make_engine_with_pair(pair_id: str = "pair-A") -> tuple[HybridCryptoEngine, HybridAlgorithmPair]:
    engine = HybridCryptoEngine()
    pair = make_pair(pair_id)
    engine.register_pair(pair)
    engine.switch_pair(pair_id, switched_by="test", reason="initial", now=FIXED_NOW)
    return engine, pair


# ---------------------------------------------------------------------------
# HybridAlgorithmPair construction
# ---------------------------------------------------------------------------

class TestHybridAlgorithmPair:
    def test_valid_construction(self) -> None:
        pair = make_pair()
        assert pair.pair_id == "pair-A"
        assert pair.classical_signer.algorithm_id == "ECDSA-P256"
        assert pair.pqc_signer.algorithm_id == "ML-DSA-65"

    def test_empty_pair_id_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="pair_id must not be empty"):
            HybridAlgorithmPair(
                classical_signer=StubSigner("ECDSA-P256"),
                pqc_signer=StubSigner("ML-DSA-65"),
                pair_id="",
            )

    def test_whitespace_pair_id_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="pair_id must not be empty"):
            HybridAlgorithmPair(
                classical_signer=StubSigner("ECDSA-P256"),
                pqc_signer=StubSigner("ML-DSA-65"),
                pair_id="   ",
            )

    def test_duplicate_algorithm_ids_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="distinct algorithm_ids"):
            HybridAlgorithmPair(
                classical_signer=StubSigner("SAME-ALG"),
                pqc_signer=StubSigner("SAME-ALG"),
                pair_id="pair-dup",
            )

    def test_non_signer_protocol_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="classical_signer must implement"):
            HybridAlgorithmPair(
                classical_signer="not-a-signer",  # type: ignore[arg-type]
                pqc_signer=StubSigner("ML-DSA-65"),
                pair_id="pair-bad",
            )


# ---------------------------------------------------------------------------
# HybridSignatureBundle construction
# ---------------------------------------------------------------------------

class TestHybridSignatureBundle:
    def test_valid_construction(self) -> None:
        bundle = HybridSignatureBundle(
            payload=PAYLOAD,
            classical_algorithm_id="ECDSA-P256",
            pqc_algorithm_id="ML-DSA-65",
            classical_signature=b"classical_sig",
            pqc_signature=b"pqc_sig",
            pair_id="pair-A",
            signed_at=FIXED_NOW,
        )
        assert bundle.signed_at.tzinfo is not None

    def test_empty_payload_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="payload must not be empty"):
            HybridSignatureBundle(
                payload=b"",
                classical_algorithm_id="ECDSA-P256",
                pqc_algorithm_id="ML-DSA-65",
                classical_signature=b"sig",
                pqc_signature=b"sig",
                pair_id="pair-A",
                signed_at=FIXED_NOW,
            )

    def test_empty_classical_signature_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="classical_signature must not be empty"):
            HybridSignatureBundle(
                payload=PAYLOAD,
                classical_algorithm_id="ECDSA-P256",
                pqc_algorithm_id="ML-DSA-65",
                classical_signature=b"",
                pqc_signature=b"sig",
                pair_id="pair-A",
                signed_at=FIXED_NOW,
            )

    def test_empty_pqc_signature_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="pqc_signature must not be empty"):
            HybridSignatureBundle(
                payload=PAYLOAD,
                classical_algorithm_id="ECDSA-P256",
                pqc_algorithm_id="ML-DSA-65",
                classical_signature=b"sig",
                pqc_signature=b"",
                pair_id="pair-A",
                signed_at=FIXED_NOW,
            )

    def test_naive_signed_at_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="signed_at must be timezone-aware"):
            HybridSignatureBundle(
                payload=PAYLOAD,
                classical_algorithm_id="ECDSA-P256",
                pqc_algorithm_id="ML-DSA-65",
                classical_signature=b"sig",
                pqc_signature=b"sig",
                pair_id="pair-A",
                signed_at=datetime(2026, 4, 14, 12, 0, 0),  # naive
            )


# ---------------------------------------------------------------------------
# AlgorithmSwitchRecord construction
# ---------------------------------------------------------------------------

class TestAlgorithmSwitchRecord:
    def test_valid_with_previous(self) -> None:
        rec = AlgorithmSwitchRecord(
            previous_pair_id="pair-old",
            new_pair_id="pair-new",
            switched_at=FIXED_NOW,
            switched_by="admin",
            reason="PQC migration",
        )
        assert rec.previous_pair_id == "pair-old"

    def test_valid_no_previous(self) -> None:
        rec = AlgorithmSwitchRecord(
            previous_pair_id=None,
            new_pair_id="pair-first",
            switched_at=FIXED_NOW,
            switched_by="system",
            reason="initial setup",
        )
        assert rec.previous_pair_id is None

    def test_naive_switched_at_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="switched_at must be timezone-aware"):
            AlgorithmSwitchRecord(
                previous_pair_id=None,
                new_pair_id="pair-A",
                switched_at=datetime(2026, 4, 14),  # naive
                switched_by="admin",
                reason="test",
            )

    def test_empty_switched_by_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="switched_by must not be empty"):
            AlgorithmSwitchRecord(
                previous_pair_id=None,
                new_pair_id="pair-A",
                switched_at=FIXED_NOW,
                switched_by="",
                reason="test",
            )

    def test_empty_reason_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="reason must not be empty"):
            AlgorithmSwitchRecord(
                previous_pair_id=None,
                new_pair_id="pair-A",
                switched_at=FIXED_NOW,
                switched_by="admin",
                reason="",
            )

    def test_same_previous_and_new_raises(self) -> None:
        with pytest.raises(HybridCryptoError, match="must differ"):
            AlgorithmSwitchRecord(
                previous_pair_id="pair-A",
                new_pair_id="pair-A",
                switched_at=FIXED_NOW,
                switched_by="admin",
                reason="test",
            )


# ---------------------------------------------------------------------------
# HybridCryptoEngine — registration and switching
# ---------------------------------------------------------------------------

class TestEngineRegistration:
    def test_register_pair(self) -> None:
        engine = HybridCryptoEngine()
        pair = make_pair()
        engine.register_pair(pair)
        assert engine.get_pair("pair-A") is pair

    def test_duplicate_registration_raises(self) -> None:
        engine = HybridCryptoEngine()
        pair = make_pair()
        engine.register_pair(pair)
        with pytest.raises(HybridCryptoError, match="already registered"):
            engine.register_pair(pair)

    def test_active_pair_none_before_switch(self) -> None:
        engine = HybridCryptoEngine()
        assert engine.active_pair is None

    def test_switch_sets_active_pair(self) -> None:
        engine = HybridCryptoEngine()
        pair = make_pair()
        engine.register_pair(pair)
        engine.switch_pair("pair-A", switched_by="admin", reason="initial", now=FIXED_NOW)
        assert engine.active_pair is pair

    def test_switch_unregistered_pair_raises(self) -> None:
        engine = HybridCryptoEngine()
        with pytest.raises(HybridCryptoError, match="not registered"):
            engine.switch_pair("ghost", switched_by="admin", reason="test", now=FIXED_NOW)

    def test_switch_naive_datetime_raises(self) -> None:
        engine = HybridCryptoEngine()
        pair = make_pair()
        engine.register_pair(pair)
        with pytest.raises(HybridCryptoError, match="timezone-aware"):
            engine.switch_pair(
                "pair-A",
                switched_by="admin",
                reason="test",
                now=datetime(2026, 4, 14),
            )

    def test_switch_history_recorded(self) -> None:
        engine = HybridCryptoEngine()
        pair_a = make_pair("pair-A")
        pair_b = make_pair("pair-B", classical_id="RSA-PSS-2048", pqc_id="SLH-DSA-128s")
        engine.register_pair(pair_a)
        engine.register_pair(pair_b)
        t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        t2 = datetime(2026, 2, 1, tzinfo=timezone.utc)
        engine.switch_pair("pair-A", switched_by="admin", reason="initial", now=t1)
        engine.switch_pair("pair-B", switched_by="admin", reason="upgrade", now=t2)
        history = engine.switch_history()
        assert len(history) == 2
        assert history[0].previous_pair_id is None
        assert history[0].new_pair_id == "pair-A"
        assert history[1].previous_pair_id == "pair-A"
        assert history[1].new_pair_id == "pair-B"

    def test_switch_history_returns_copy(self) -> None:
        engine, _ = make_engine_with_pair()
        h1 = engine.switch_history()
        h1.clear()
        assert len(engine.switch_history()) == 1


# ---------------------------------------------------------------------------
# HybridCryptoEngine — signing
# ---------------------------------------------------------------------------

class TestEngineSigning:
    def test_sign_returns_bundle(self) -> None:
        engine, pair = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert bundle.payload == PAYLOAD
        assert bundle.pair_id == pair.pair_id
        assert bundle.signed_at == FIXED_NOW
        assert bundle.classical_algorithm_id == pair.classical_signer.algorithm_id
        assert bundle.pqc_algorithm_id == pair.pqc_signer.algorithm_id
        assert len(bundle.classical_signature) == len(PAYLOAD)
        assert len(bundle.pqc_signature) == len(PAYLOAD)

    def test_sign_no_active_pair_raises(self) -> None:
        engine = HybridCryptoEngine()
        with pytest.raises(HybridCryptoError, match="no active algorithm pair"):
            engine.sign(PAYLOAD, now=FIXED_NOW)

    def test_sign_empty_payload_raises(self) -> None:
        engine, _ = make_engine_with_pair()
        with pytest.raises(HybridCryptoError, match="payload must not be empty"):
            engine.sign(b"", now=FIXED_NOW)

    def test_sign_naive_datetime_raises(self) -> None:
        engine, _ = make_engine_with_pair()
        with pytest.raises(HybridCryptoError, match="timezone-aware"):
            engine.sign(PAYLOAD, now=datetime(2026, 4, 14))

    def test_sign_classical_signer_raises_wraps_error(self) -> None:
        engine = HybridCryptoEngine()
        pair = HybridAlgorithmPair(
            classical_signer=RaisingSignerOnSign(),
            pqc_signer=StubSigner("ML-DSA-65"),
            pair_id="pair-bad-sign",
        )
        engine.register_pair(pair)
        engine.switch_pair("pair-bad-sign", switched_by="test", reason="test", now=FIXED_NOW)
        with pytest.raises(HybridCryptoError, match="classical signer.*raised"):
            engine.sign(PAYLOAD, now=FIXED_NOW)

    def test_sign_deterministic(self) -> None:
        """Identical inputs → identical outputs."""
        engine, _ = make_engine_with_pair()
        b1 = engine.sign(PAYLOAD, now=FIXED_NOW)
        b2 = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert b1.classical_signature == b2.classical_signature
        assert b1.pqc_signature == b2.pqc_signature
        assert b1.signed_at == b2.signed_at


# ---------------------------------------------------------------------------
# HybridCryptoEngine — verification
# ---------------------------------------------------------------------------

class TestEngineVerification:
    def test_verify_both_valid(self) -> None:
        engine, _ = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        result = engine.verify(bundle, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.BOTH_VALID
        assert result.classical_valid is True
        assert result.pqc_valid is True
        assert result.is_fully_valid is True
        assert result.failure_reason is None
        assert result.verified_at == FIXED_NOW

    def test_verify_classical_only(self) -> None:
        """Tamper with PQC signature — classical still valid."""
        engine, _ = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        tampered = HybridSignatureBundle(
            payload=bundle.payload,
            classical_algorithm_id=bundle.classical_algorithm_id,
            pqc_algorithm_id=bundle.pqc_algorithm_id,
            classical_signature=bundle.classical_signature,
            pqc_signature=b"\x00" * len(bundle.pqc_signature),  # tampered
            pair_id=bundle.pair_id,
            signed_at=bundle.signed_at,
        )
        result = engine.verify(tampered, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.CLASSICAL_ONLY
        assert result.classical_valid is True
        assert result.pqc_valid is False
        assert result.is_fully_valid is False

    def test_verify_pqc_only(self) -> None:
        """Tamper with classical signature — PQC still valid."""
        engine, _ = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        tampered = HybridSignatureBundle(
            payload=bundle.payload,
            classical_algorithm_id=bundle.classical_algorithm_id,
            pqc_algorithm_id=bundle.pqc_algorithm_id,
            classical_signature=b"\x00" * len(bundle.classical_signature),  # tampered
            pqc_signature=bundle.pqc_signature,
            pair_id=bundle.pair_id,
            signed_at=bundle.signed_at,
        )
        result = engine.verify(tampered, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.PQC_ONLY
        assert result.classical_valid is False
        assert result.pqc_valid is True
        assert result.is_fully_valid is False

    def test_verify_both_invalid(self) -> None:
        """Tamper with both signatures."""
        engine, _ = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        tampered = HybridSignatureBundle(
            payload=bundle.payload,
            classical_algorithm_id=bundle.classical_algorithm_id,
            pqc_algorithm_id=bundle.pqc_algorithm_id,
            classical_signature=b"\x00" * len(bundle.classical_signature),
            pqc_signature=b"\x00" * len(bundle.pqc_signature),
            pair_id=bundle.pair_id,
            signed_at=bundle.signed_at,
        )
        result = engine.verify(tampered, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.BOTH_INVALID
        assert result.classical_valid is False
        assert result.pqc_valid is False
        assert result.is_fully_valid is False

    def test_verify_unknown_pair_is_error(self) -> None:
        engine, _ = make_engine_with_pair()
        ghost_bundle = HybridSignatureBundle(
            payload=PAYLOAD,
            classical_algorithm_id="ECDSA-P256",
            pqc_algorithm_id="ML-DSA-65",
            classical_signature=b"sig1",
            pqc_signature=b"sig2",
            pair_id="ghost-pair",
            signed_at=FIXED_NOW,
        )
        result = engine.verify(ghost_bundle, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.VERIFICATION_ERROR
        assert result.failure_reason is not None
        assert "ghost-pair" in result.failure_reason

    def test_verify_naive_datetime_raises(self) -> None:
        engine, _ = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        with pytest.raises(HybridCryptoError, match="timezone-aware"):
            engine.verify(bundle, now=datetime(2026, 4, 14))

    def test_verify_signer_raises_returns_error_status(self) -> None:
        engine = HybridCryptoEngine()
        raising = RaisingSignerOnVerify()
        pair = HybridAlgorithmPair(
            classical_signer=raising,
            pqc_signer=StubSigner("ML-DSA-65"),
            pair_id="pair-raising-verify",
        )
        engine.register_pair(pair)
        engine.switch_pair("pair-raising-verify", switched_by="test", reason="test", now=FIXED_NOW)
        # Produce a bundle by calling sign (classical signer raises on verify but
        # has a real sign implementation here)
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        result = engine.verify(bundle, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.VERIFICATION_ERROR
        assert "deliberate verify failure" in (result.failure_reason or "")

    def test_verify_result_carries_temporal_context(self) -> None:
        engine, _ = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        verify_time = datetime(2026, 6, 1, tzinfo=timezone.utc)
        result = engine.verify(bundle, now=verify_time)
        assert result.verified_at == verify_time


# ---------------------------------------------------------------------------
# Algorithm switching — old bundles verifiable
# ---------------------------------------------------------------------------

class TestAlgorithmSwitching:
    def test_old_bundle_verifiable_after_switch(self) -> None:
        """
        After switching to a new pair, bundles produced with the old pair
        must still verify successfully (old pair remains registered).
        """
        engine = HybridCryptoEngine()
        pair_a = make_pair("pair-A")
        pair_b = make_pair(
            "pair-B",
            classical_id="RSA-PSS-2048",
            pqc_id="SLH-DSA-128s",
            classical_mask=0x11,
            pqc_mask=0x22,
        )
        engine.register_pair(pair_a)
        engine.register_pair(pair_b)

        t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        t2 = datetime(2026, 2, 1, tzinfo=timezone.utc)

        engine.switch_pair("pair-A", switched_by="admin", reason="initial", now=t1)
        old_bundle = engine.sign(PAYLOAD, now=t1)

        engine.switch_pair("pair-B", switched_by="admin", reason="upgrade", now=t2)
        new_bundle = engine.sign(PAYLOAD, now=t2)

        # Old bundle still verifiable
        old_result = engine.verify(old_bundle, now=t2)
        assert old_result.is_fully_valid, (
            f"Old bundle should verify after switch; status={old_result.status}"
        )

        # New bundle verifiable
        new_result = engine.verify(new_bundle, now=t2)
        assert new_result.is_fully_valid

        # Active pair is now pair-B
        assert engine.active_pair is not None
        assert engine.active_pair.pair_id == "pair-B"

    def test_switch_history_is_complete(self) -> None:
        engine = HybridCryptoEngine()
        pair_a = make_pair("pair-A")
        pair_b = make_pair("pair-B", classical_id="RSA-PSS-2048", pqc_id="SLH-DSA-128s")
        engine.register_pair(pair_a)
        engine.register_pair(pair_b)
        engine.switch_pair("pair-A", switched_by="sys", reason="r1", now=FIXED_NOW)
        engine.switch_pair("pair-B", switched_by="sys", reason="r2", now=FIXED_NOW)
        history = engine.switch_history()
        assert len(history) == 2
        assert [r.new_pair_id for r in history] == ["pair-A", "pair-B"]


# ---------------------------------------------------------------------------
# Deterministic replay
# ---------------------------------------------------------------------------

class TestDeterministicReplay:
    def test_sign_replay_identical(self) -> None:
        """
        Two engines with identical pair configuration and same inputs produce
        identical bundles (modulo any non-determinism in the underlying signer —
        StubSigner is deterministic).
        """
        e1 = HybridCryptoEngine()
        e2 = HybridCryptoEngine()
        p1 = make_pair()
        p2 = make_pair()
        e1.register_pair(p1)
        e2.register_pair(p2)
        e1.switch_pair("pair-A", switched_by="sys", reason="r", now=FIXED_NOW)
        e2.switch_pair("pair-A", switched_by="sys", reason="r", now=FIXED_NOW)

        b1 = e1.sign(PAYLOAD, now=FIXED_NOW)
        b2 = e2.sign(PAYLOAD, now=FIXED_NOW)
        assert b1.classical_signature == b2.classical_signature
        assert b1.pqc_signature == b2.pqc_signature

    def test_verify_replay_identical(self) -> None:
        """Verifying the same bundle twice at the same time produces same result."""
        engine, _ = make_engine_with_pair()
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        r1 = engine.verify(bundle, now=FIXED_NOW)
        r2 = engine.verify(bundle, now=FIXED_NOW)
        assert r1.status == r2.status
        assert r1.classical_valid == r2.classical_valid
        assert r1.pqc_valid == r2.pqc_valid
        assert r1.verified_at == r2.verified_at
