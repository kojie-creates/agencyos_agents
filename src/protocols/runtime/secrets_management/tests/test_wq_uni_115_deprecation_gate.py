"""
runtime/secrets/tests/test_wq_uni_115_deprecation_gate.py -- WQ-UNI-115

Unit tests for DeprecationEngine pre-signing gate in HybridCryptoEngine.

Coverage:
  - HybridCryptoEngine with no registry: sign proceeds unimpeded (backward compat)
  - ACTIVE algorithm: sign proceeds, deprecation_warnings is empty
  - DEPRECATED algorithm (classical): sign proceeds, deprecation_warnings populated
  - DEPRECATED algorithm (pqc): sign proceeds, deprecation_warnings populated
  - DEPRECATED both algorithms: sign proceeds, two warnings populated
  - FORBIDDEN algorithm (classical): sign raises DeprecationViolationError
  - FORBIDDEN algorithm (pqc): sign raises DeprecationViolationError
  - FORBIDDEN algorithm: no partial bundle returned
  - Unregistered algorithm: sign raises DeprecationViolationError
  - DeprecationViolationError is a subclass of HybridCryptoError
  - Registry injected at construction (not mutated after construction)
  - Bundle.deprecation_warnings is a tuple (immutable)
  - Existing sign/verify paths unaffected when algorithms are ACTIVE
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.secrets_management.crypto_timeline import (
    AlgorithmRegistry,
    CryptoAlgorithmRecord,
)
from src.protocols.runtime.secrets_management.hybrid_crypto import (
    DeprecationViolationError,
    HybridAlgorithmPair,
    HybridCryptoEngine,
    HybridCryptoError,
    HybridVerificationStatus,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FIXED_NOW = datetime(2026, 4, 14, 12, 0, 0, tzinfo=timezone.utc)
PAYLOAD = b"test payload for deprecation gate"

# Algorithm identifiers matching the StubSigner algorithm_ids below.
ALG_CLASSICAL = "ECDSA-P256"
ALG_PQC = "ML-DSA-65"


# ---------------------------------------------------------------------------
# Stub signer (identical to test_hybrid_crypto.py — self-contained)
# ---------------------------------------------------------------------------

class StubSigner:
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


# ---------------------------------------------------------------------------
# Registry factories
# ---------------------------------------------------------------------------

def _make_record(
    algorithm_id: str,
    *,
    activation: datetime,
    sunset: datetime,
    hard_deadline: datetime,
    display_name: str | None = None,
) -> CryptoAlgorithmRecord:
    return CryptoAlgorithmRecord(
        algorithm_id=algorithm_id,
        display_name=display_name or algorithm_id,
        activation_date=activation,
        sunset_date=sunset,
        hard_deadline=hard_deadline,
    )


# Reference dates relative to FIXED_NOW (2026-04-14)
_EPOCH      = datetime(2000, 1, 1, tzinfo=timezone.utc)   # far past
_PAST       = datetime(2025, 1, 1, tzinfo=timezone.utc)   # before FIXED_NOW
_FUTURE_1   = datetime(2027, 1, 1, tzinfo=timezone.utc)   # after FIXED_NOW
_FUTURE_2   = datetime(2028, 1, 1, tzinfo=timezone.utc)   # after FUTURE_1


def make_active_registry() -> AlgorithmRegistry:
    """Both algorithms are ACTIVE at FIXED_NOW."""
    reg = AlgorithmRegistry()
    for alg in (ALG_CLASSICAL, ALG_PQC):
        reg.register(_make_record(
            alg,
            activation=_EPOCH,
            sunset=_FUTURE_1,
            hard_deadline=_FUTURE_2,
        ))
    return reg


def make_deprecated_registry(deprecated_alg: str) -> AlgorithmRegistry:
    """One algorithm is DEPRECATED (past sunset, before hard deadline) at FIXED_NOW."""
    reg = AlgorithmRegistry()
    for alg in (ALG_CLASSICAL, ALG_PQC):
        if alg == deprecated_alg:
            # sunset < FIXED_NOW <= hard_deadline
            reg.register(_make_record(
                alg,
                activation=_EPOCH,
                sunset=_PAST,
                hard_deadline=_FUTURE_1,
            ))
        else:
            reg.register(_make_record(
                alg,
                activation=_EPOCH,
                sunset=_FUTURE_1,
                hard_deadline=_FUTURE_2,
            ))
    return reg


def make_both_deprecated_registry() -> AlgorithmRegistry:
    """Both algorithms are DEPRECATED at FIXED_NOW."""
    reg = AlgorithmRegistry()
    for alg in (ALG_CLASSICAL, ALG_PQC):
        reg.register(_make_record(
            alg,
            activation=_EPOCH,
            sunset=_PAST,
            hard_deadline=_FUTURE_1,
        ))
    return reg


def make_forbidden_registry(forbidden_alg: str) -> AlgorithmRegistry:
    """One algorithm is FORBIDDEN (past hard deadline) at FIXED_NOW."""
    reg = AlgorithmRegistry()
    for alg in (ALG_CLASSICAL, ALG_PQC):
        if alg == forbidden_alg:
            # hard_deadline < FIXED_NOW
            reg.register(_make_record(
                alg,
                activation=_EPOCH,
                sunset=datetime(2020, 1, 1, tzinfo=timezone.utc),
                hard_deadline=datetime(2021, 1, 1, tzinfo=timezone.utc),
            ))
        else:
            reg.register(_make_record(
                alg,
                activation=_EPOCH,
                sunset=_FUTURE_1,
                hard_deadline=_FUTURE_2,
            ))
    return reg


def make_partial_registry(registered_alg: str) -> AlgorithmRegistry:
    """Only one algorithm is registered (the other is absent)."""
    reg = AlgorithmRegistry()
    reg.register(_make_record(
        registered_alg,
        activation=_EPOCH,
        sunset=_FUTURE_1,
        hard_deadline=_FUTURE_2,
    ))
    return reg


# ---------------------------------------------------------------------------
# Engine factory
# ---------------------------------------------------------------------------

def make_engine(
    registry: AlgorithmRegistry | None = None,
    pair_id: str = "pair-A",
) -> HybridCryptoEngine:
    engine = HybridCryptoEngine(algorithm_registry=registry)
    pair = HybridAlgorithmPair(
        classical_signer=StubSigner(ALG_CLASSICAL, mask=0xAA),
        pqc_signer=StubSigner(ALG_PQC, mask=0x55),
        pair_id=pair_id,
    )
    engine.register_pair(pair)
    engine.switch_pair(pair_id, switched_by="test", reason="setup", now=FIXED_NOW)
    return engine


# ---------------------------------------------------------------------------
# DeprecationViolationError hierarchy
# ---------------------------------------------------------------------------

class TestDeprecationViolationErrorHierarchy:
    def test_is_subclass_of_hybrid_crypto_error(self) -> None:
        assert issubclass(DeprecationViolationError, HybridCryptoError)

    def test_can_be_raised_and_caught_as_hybrid_crypto_error(self) -> None:
        with pytest.raises(HybridCryptoError):
            raise DeprecationViolationError("test")


# ---------------------------------------------------------------------------
# No registry (backward-compatible default)
# ---------------------------------------------------------------------------

class TestNoRegistry:
    def test_sign_without_registry_succeeds(self) -> None:
        engine = make_engine(registry=None)
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert bundle.payload == PAYLOAD
        assert bundle.deprecation_warnings == ()

    def test_verify_without_registry_succeeds(self) -> None:
        engine = make_engine(registry=None)
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        result = engine.verify(bundle, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.BOTH_VALID


# ---------------------------------------------------------------------------
# ACTIVE algorithms
# ---------------------------------------------------------------------------

class TestActiveAlgorithms:
    def test_sign_active_algorithms_succeeds(self) -> None:
        engine = make_engine(registry=make_active_registry())
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert bundle.payload == PAYLOAD

    def test_sign_active_algorithms_no_warnings(self) -> None:
        engine = make_engine(registry=make_active_registry())
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert bundle.deprecation_warnings == ()

    def test_verify_after_active_sign_succeeds(self) -> None:
        engine = make_engine(registry=make_active_registry())
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        result = engine.verify(bundle, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.BOTH_VALID


# ---------------------------------------------------------------------------
# DEPRECATED algorithms
# ---------------------------------------------------------------------------

class TestDeprecatedAlgorithms:
    def test_sign_deprecated_classical_succeeds(self) -> None:
        """Deprecated classical algorithm: sign proceeds."""
        engine = make_engine(registry=make_deprecated_registry(ALG_CLASSICAL))
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert bundle.payload == PAYLOAD

    def test_sign_deprecated_classical_produces_warning(self) -> None:
        engine = make_engine(registry=make_deprecated_registry(ALG_CLASSICAL))
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert len(bundle.deprecation_warnings) == 1
        assert ALG_CLASSICAL in bundle.deprecation_warnings[0]

    def test_sign_deprecated_pqc_succeeds(self) -> None:
        """Deprecated PQC algorithm: sign proceeds."""
        engine = make_engine(registry=make_deprecated_registry(ALG_PQC))
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert bundle.payload == PAYLOAD

    def test_sign_deprecated_pqc_produces_warning(self) -> None:
        engine = make_engine(registry=make_deprecated_registry(ALG_PQC))
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert len(bundle.deprecation_warnings) == 1
        assert ALG_PQC in bundle.deprecation_warnings[0]

    def test_sign_both_deprecated_produces_two_warnings(self) -> None:
        engine = make_engine(registry=make_both_deprecated_registry())
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert len(bundle.deprecation_warnings) == 2
        warning_text = " ".join(bundle.deprecation_warnings)
        assert ALG_CLASSICAL in warning_text
        assert ALG_PQC in warning_text

    def test_deprecation_warnings_is_tuple(self) -> None:
        engine = make_engine(registry=make_deprecated_registry(ALG_CLASSICAL))
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert isinstance(bundle.deprecation_warnings, tuple)

    def test_deprecated_warning_contains_deprecated_keyword(self) -> None:
        engine = make_engine(registry=make_deprecated_registry(ALG_CLASSICAL))
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        assert "DEPRECATED" in bundle.deprecation_warnings[0]

    def test_verify_still_works_after_deprecated_sign(self) -> None:
        engine = make_engine(registry=make_deprecated_registry(ALG_CLASSICAL))
        bundle = engine.sign(PAYLOAD, now=FIXED_NOW)
        result = engine.verify(bundle, now=FIXED_NOW)
        assert result.status == HybridVerificationStatus.BOTH_VALID


# ---------------------------------------------------------------------------
# FORBIDDEN algorithms
# ---------------------------------------------------------------------------

class TestForbiddenAlgorithms:
    def test_sign_forbidden_classical_raises(self) -> None:
        engine = make_engine(registry=make_forbidden_registry(ALG_CLASSICAL))
        with pytest.raises(DeprecationViolationError, match="FORBIDDEN"):
            engine.sign(PAYLOAD, now=FIXED_NOW)

    def test_sign_forbidden_pqc_raises(self) -> None:
        engine = make_engine(registry=make_forbidden_registry(ALG_PQC))
        with pytest.raises(DeprecationViolationError, match="FORBIDDEN"):
            engine.sign(PAYLOAD, now=FIXED_NOW)

    def test_sign_forbidden_raises_as_hybrid_crypto_error(self) -> None:
        engine = make_engine(registry=make_forbidden_registry(ALG_CLASSICAL))
        with pytest.raises(HybridCryptoError):
            engine.sign(PAYLOAD, now=FIXED_NOW)

    def test_sign_forbidden_no_partial_bundle(self) -> None:
        """Ensure no bundle is returned when forbidden — exception is the only outcome."""
        engine = make_engine(registry=make_forbidden_registry(ALG_PQC))
        result = None
        try:
            result = engine.sign(PAYLOAD, now=FIXED_NOW)
        except DeprecationViolationError:
            pass
        assert result is None

    def test_sign_forbidden_error_contains_algorithm_id(self) -> None:
        engine = make_engine(registry=make_forbidden_registry(ALG_CLASSICAL))
        with pytest.raises(DeprecationViolationError) as exc_info:
            engine.sign(PAYLOAD, now=FIXED_NOW)
        assert ALG_CLASSICAL in str(exc_info.value)


# ---------------------------------------------------------------------------
# Unregistered algorithm
# ---------------------------------------------------------------------------

class TestUnregisteredAlgorithm:
    def test_sign_unregistered_classical_raises(self) -> None:
        """Classical algorithm not in registry → fail safe (DeprecationViolationError)."""
        engine = make_engine(registry=make_partial_registry(ALG_PQC))
        with pytest.raises(DeprecationViolationError, match="not registered"):
            engine.sign(PAYLOAD, now=FIXED_NOW)

    def test_sign_unregistered_pqc_raises(self) -> None:
        """PQC algorithm not in registry → fail safe (DeprecationViolationError)."""
        engine = make_engine(registry=make_partial_registry(ALG_CLASSICAL))
        with pytest.raises(DeprecationViolationError, match="not registered"):
            engine.sign(PAYLOAD, now=FIXED_NOW)


# ---------------------------------------------------------------------------
# Registry is injectable at construction, not mutable after
# ---------------------------------------------------------------------------

class TestRegistryInjection:
    def test_registry_injected_at_construction(self) -> None:
        registry = make_active_registry()
        engine = HybridCryptoEngine(algorithm_registry=registry)
        assert engine._algorithm_registry is registry

    def test_no_registry_none_by_default(self) -> None:
        engine = HybridCryptoEngine()
        assert engine._algorithm_registry is None

    def test_two_engines_with_different_registries_independent(self) -> None:
        """Injected registries must not be shared between engine instances."""
        engine_active = make_engine(registry=make_active_registry())
        engine_forbidden = make_engine(registry=make_forbidden_registry(ALG_CLASSICAL))

        # engine_active signs normally
        bundle = engine_active.sign(PAYLOAD, now=FIXED_NOW)
        assert bundle.deprecation_warnings == ()

        # engine_forbidden raises
        with pytest.raises(DeprecationViolationError):
            engine_forbidden.sign(PAYLOAD, now=FIXED_NOW)
