"""
runtime/secrets/hybrid_crypto.py -- WQ-UNI-019, WQ-UNI-115

Cryptographic Agility & Hybrid Mode.

Enables dual cryptographic operation: classical algorithm + post-quantum
cryptography (PQC) algorithm.  Supports:
  - Dual signatures (classical + PQC produced atomically in a single call)
  - Algorithm switching (HybridAlgorithmPair can be swapped at runtime without
    breaking existing verified bundles)
  - Integration with AlgorithmRegistry / DeprecationEngine from WQ-UNI-018
  - Pre-signing deprecation gate: signing is blocked when any algorithm in the
    active pair is FORBIDDEN; a deprecation warning is attached to the result
    bundle metadata when any algorithm is DEPRECATED (WQ-UNI-115)

Design constraints (from ticket admissibility criteria):
  - All outputs strictly derived from validated inputs and execution paths.
  - Outputs are deterministic and reproducible under identical conditions.
  - No implicit assumptions or inferred states.
  - Every system state is explicitly validated before accepted.
  - Missing/unknown/unverifiable data produces a failure state, not a pass.
  - Every result carries temporal validity context.
  - Conforms to upstream schema contracts (AlgorithmRegistry, SecretKey).
  - No downstream dependency may rely on inferred or missing data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Protocol, runtime_checkable

from src.protocols.runtime.secrets_management.crypto_timeline import (  # WQ-UNI-115
    AlgorithmPhase,
    AlgorithmRegistry,
    DeprecationEngine,
)


# ---------------------------------------------------------------------------
# Failure sentinel
# ---------------------------------------------------------------------------

class HybridCryptoError(Exception):
    """Raised when hybrid crypto operation encounters an unrecoverable error."""


# ---------------------------------------------------------------------------
# Deprecation violation sentinel -- WQ-UNI-115
# ---------------------------------------------------------------------------

class DeprecationViolationError(HybridCryptoError):
    """
    Raised when a signing operation is attempted using an algorithm that is
    in the FORBIDDEN phase according to the active AlgorithmRegistry.

    This is a hard enforcement error: the signing operation is not performed
    and no partial bundle is returned.
    """


# ---------------------------------------------------------------------------
# Signer / Verifier protocol
# ---------------------------------------------------------------------------

@runtime_checkable
class Signer(Protocol):
    """
    Protocol for a signing primitive.

    Implementations must be deterministic given identical key material and
    payload.  Implementations are responsible for owning key material
    internally; only the algorithm_id is visible to the hybrid layer.
    """

    @property
    def algorithm_id(self) -> str:
        """Return the algorithm identifier registered in AlgorithmRegistry."""
        ...

    def sign(self, payload: bytes) -> bytes:
        """
        Produce a signature over payload.

        Args:
            payload: Raw bytes to sign.  Must not be empty.

        Returns:
            Signature bytes.

        Raises:
            HybridCryptoError: if signing fails.
        """
        ...

    def verify(self, payload: bytes, signature: bytes) -> bool:
        """
        Verify a signature over payload.

        Args:
            payload:   Raw bytes that were signed.
            signature: Signature bytes to verify.

        Returns:
            True if and only if the signature is valid.

        Raises:
            HybridCryptoError: if verification cannot be performed.
        """
        ...


# ---------------------------------------------------------------------------
# Hybrid algorithm pair
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HybridAlgorithmPair:
    """
    Immutable pairing of a classical signer and a PQC signer.

    Fields
    ------
    classical_signer  : Signer implementing a classical algorithm
                        (e.g. ECDSA-P256, RSA-PSS-2048).
    pqc_signer        : Signer implementing a post-quantum algorithm
                        (e.g. ML-DSA-65, SLH-DSA-SHA2-128s).
    pair_id           : Stable identifier for this pair (used in bundles).
    """

    classical_signer: Signer
    pqc_signer: Signer
    pair_id: str

    def __post_init__(self) -> None:
        if not self.pair_id or not self.pair_id.strip():
            raise HybridCryptoError("HybridAlgorithmPair: pair_id must not be empty")
        if not isinstance(self.classical_signer, Signer):
            raise HybridCryptoError(
                "HybridAlgorithmPair: classical_signer must implement the Signer protocol"
            )
        if not isinstance(self.pqc_signer, Signer):
            raise HybridCryptoError(
                "HybridAlgorithmPair: pqc_signer must implement the Signer protocol"
            )
        if self.classical_signer.algorithm_id == self.pqc_signer.algorithm_id:
            raise HybridCryptoError(
                "HybridAlgorithmPair: classical_signer and pqc_signer must use "
                "distinct algorithm_ids"
            )


# ---------------------------------------------------------------------------
# Hybrid signature bundle
# ---------------------------------------------------------------------------

class HybridVerificationStatus(str, Enum):
    """
    Verification outcome for a HybridSignatureBundle.

    BOTH_VALID        -- Classical and PQC signatures both verified.
    CLASSICAL_ONLY    -- Classical valid; PQC invalid or missing.
    PQC_ONLY          -- PQC valid; classical invalid or missing.
    BOTH_INVALID      -- Neither signature verified.
    VERIFICATION_ERROR -- Verification could not complete (see failure_reason).
    """

    BOTH_VALID = "both_valid"
    CLASSICAL_ONLY = "classical_only"
    PQC_ONLY = "pqc_only"
    BOTH_INVALID = "both_invalid"
    VERIFICATION_ERROR = "verification_error"


@dataclass(frozen=True)
class HybridSignatureBundle:
    """
    Immutable bundle carrying both classical and PQC signatures for a payload.

    Fields
    ------
    payload              : The bytes that were signed.
    classical_algorithm_id: Algorithm ID for the classical signature.
    pqc_algorithm_id     : Algorithm ID for the PQC signature.
    classical_signature  : Signature bytes from the classical signer.
    pqc_signature        : Signature bytes from the PQC signer.
    pair_id              : Identifier of the HybridAlgorithmPair that produced
                           this bundle.
    signed_at            : UTC timestamp at which the bundle was produced.
    deprecation_warnings : List of human-readable deprecation warning messages,
                           one per algorithm in the active pair that is in the
                           DEPRECATED phase at the time of signing.  Empty list
                           when no algorithms are deprecated.  (WQ-UNI-115)
    """

    payload: bytes
    classical_algorithm_id: str
    pqc_algorithm_id: str
    classical_signature: bytes
    pqc_signature: bytes
    pair_id: str
    signed_at: datetime
    deprecation_warnings: tuple[str, ...] = field(default_factory=tuple)  # WQ-UNI-115

    def __post_init__(self) -> None:
        if not self.payload:
            raise HybridCryptoError("HybridSignatureBundle: payload must not be empty")
        if not self.classical_signature:
            raise HybridCryptoError(
                "HybridSignatureBundle: classical_signature must not be empty"
            )
        if not self.pqc_signature:
            raise HybridCryptoError(
                "HybridSignatureBundle: pqc_signature must not be empty"
            )
        if self.signed_at.tzinfo is None:
            raise HybridCryptoError(
                "HybridSignatureBundle: signed_at must be timezone-aware"
            )


# ---------------------------------------------------------------------------
# Verification result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HybridVerificationResult:
    """
    Result of verifying a HybridSignatureBundle.

    Fields
    ------
    bundle               : The bundle that was verified.
    status               : HybridVerificationStatus outcome.
    classical_valid      : True if classical signature verified.
    pqc_valid            : True if PQC signature verified.
    verified_at          : UTC timestamp of this verification.
    failure_reason       : If verification errored, the reason; None otherwise.
    """

    bundle: HybridSignatureBundle
    status: HybridVerificationStatus
    classical_valid: bool
    pqc_valid: bool
    verified_at: datetime
    failure_reason: Optional[str]

    @property
    def is_fully_valid(self) -> bool:
        """True only when both classical and PQC signatures verified."""
        return self.status == HybridVerificationStatus.BOTH_VALID


# ---------------------------------------------------------------------------
# Algorithm switch record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AlgorithmSwitchRecord:
    """
    Immutable record of a runtime algorithm pair switch.

    Fields
    ------
    previous_pair_id  : pair_id of the pair that was active before the switch.
    new_pair_id       : pair_id of the pair now active.
    switched_at       : UTC timestamp of the switch.
    switched_by       : Identity of actor who triggered the switch.
    reason            : Human-readable reason for the switch.
    """

    previous_pair_id: Optional[str]
    new_pair_id: str
    switched_at: datetime
    switched_by: str
    reason: str

    def __post_init__(self) -> None:
        if self.switched_at.tzinfo is None:
            raise HybridCryptoError(
                "AlgorithmSwitchRecord: switched_at must be timezone-aware"
            )
        if not self.switched_by or not self.switched_by.strip():
            raise HybridCryptoError(
                "AlgorithmSwitchRecord: switched_by must not be empty"
            )
        if not self.reason or not self.reason.strip():
            raise HybridCryptoError(
                "AlgorithmSwitchRecord: reason must not be empty"
            )
        if self.previous_pair_id is not None and self.previous_pair_id == self.new_pair_id:
            raise HybridCryptoError(
                "AlgorithmSwitchRecord: previous_pair_id and new_pair_id must differ"
            )


# ---------------------------------------------------------------------------
# Hybrid crypto engine
# ---------------------------------------------------------------------------

class HybridCryptoEngine:
    """
    Engine for dual cryptographic operations (classical + PQC).

    Supports:
      - Atomic dual signing (both algorithms sign in a single call).
      - Dual verification with per-algorithm outcome reporting.
      - Runtime algorithm pair switching without breaking existing bundles
        (old bundles can still be verified if the old pair is registered).
      - Full algorithm switch history for auditability.

    All operations require an explicit `now` parameter (or default to
    datetime.now(timezone.utc)).  This ensures deterministic replay in tests.

    Usage::

        engine = HybridCryptoEngine()
        engine.register_pair(pair)
        engine.switch_pair(pair.pair_id, switched_by="system", reason="initial setup")
        bundle = engine.sign(payload)
        result = engine.verify(bundle)
        assert result.is_fully_valid
    """

    def __init__(
        self,
        *,
        algorithm_registry: Optional[AlgorithmRegistry] = None,  # WQ-UNI-115
    ) -> None:
        """
        Initialise the HybridCryptoEngine.

        Args:
            algorithm_registry: Optional AlgorithmRegistry used as a
                                 pre-signing deprecation gate (WQ-UNI-115).
                                 When provided, sign() checks both algorithms
                                 in the active pair before producing signatures:
                                   - FORBIDDEN phase → raises DeprecationViolationError
                                   - DEPRECATED phase → signing proceeds, but the
                                     bundle's deprecation_warnings list is populated.
                                 When None, no phase check is performed (backward-
                                 compatible default; suitable for environments where
                                 algorithm lifecycle is managed externally).
        """
        self._pairs: dict[str, HybridAlgorithmPair] = {}
        self._active_pair_id: Optional[str] = None
        self._switch_history: list[AlgorithmSwitchRecord] = []
        self._algorithm_registry: Optional[AlgorithmRegistry] = algorithm_registry  # WQ-UNI-115

    # ------------------------------------------------------------------
    # Pair registration
    # ------------------------------------------------------------------

    def register_pair(self, pair: HybridAlgorithmPair) -> None:
        """
        Register a HybridAlgorithmPair.

        A pair must be registered before it can be made active.

        Args:
            pair: HybridAlgorithmPair to register.

        Raises:
            HybridCryptoError: if a pair with the same pair_id is already
                               registered.
        """
        if pair.pair_id in self._pairs:
            raise HybridCryptoError(
                f"HybridCryptoEngine: pair_id '{pair.pair_id}' is already registered"
            )
        self._pairs[pair.pair_id] = pair

    def get_pair(self, pair_id: str) -> Optional[HybridAlgorithmPair]:
        """Return a registered pair by pair_id, or None if not registered."""
        return self._pairs.get(pair_id)

    # ------------------------------------------------------------------
    # Algorithm switching
    # ------------------------------------------------------------------

    def switch_pair(
        self,
        pair_id: str,
        *,
        switched_by: str,
        reason: str,
        now: Optional[datetime] = None,
    ) -> AlgorithmSwitchRecord:
        """
        Switch the active algorithm pair to the given pair_id.

        The pair must already be registered.  Emits an AlgorithmSwitchRecord
        into the switch history.

        Args:
            pair_id:     pair_id of the pair to activate.
            switched_by: Identity of the actor triggering this switch.
            reason:      Human-readable justification for the switch.
            now:         UTC datetime (defaults to datetime.now(timezone.utc)).

        Returns:
            AlgorithmSwitchRecord describing this transition.

        Raises:
            HybridCryptoError: if pair_id is not registered, or if `now` is
                               not timezone-aware.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise HybridCryptoError(
                "HybridCryptoEngine.switch_pair: 'now' must be timezone-aware"
            )

        if pair_id not in self._pairs:
            raise HybridCryptoError(
                f"HybridCryptoEngine.switch_pair: pair_id '{pair_id}' is not registered; "
                "register the pair before switching to it"
            )

        record = AlgorithmSwitchRecord(
            previous_pair_id=self._active_pair_id,
            new_pair_id=pair_id,
            switched_at=now,
            switched_by=switched_by,
            reason=reason,
        )
        self._active_pair_id = pair_id
        self._switch_history.append(record)
        return record

    @property
    def active_pair(self) -> Optional[HybridAlgorithmPair]:
        """Return the currently active pair, or None if none has been set."""
        if self._active_pair_id is None:
            return None
        return self._pairs.get(self._active_pair_id)

    def switch_history(self) -> list[AlgorithmSwitchRecord]:
        """Return a copy of the algorithm switch history, ordered oldest-first."""
        return list(self._switch_history)

    # ------------------------------------------------------------------
    # Signing
    # ------------------------------------------------------------------

    def sign(
        self,
        payload: bytes,
        *,
        now: Optional[datetime] = None,
    ) -> HybridSignatureBundle:
        """
        Sign payload using both signers of the active algorithm pair.

        Both signatures are produced atomically (same payload, same timestamp).
        If either signer raises, the whole operation fails — a partial bundle
        is never returned.

        Args:
            payload: Raw bytes to sign.  Must not be empty.
            now:     UTC datetime (defaults to datetime.now(timezone.utc)).

        Returns:
            HybridSignatureBundle carrying both signatures.

        Raises:
            HybridCryptoError: if no active pair is set, payload is empty,
                               or a signer raises.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise HybridCryptoError(
                "HybridCryptoEngine.sign: 'now' must be timezone-aware"
            )

        if not payload:
            raise HybridCryptoError(
                "HybridCryptoEngine.sign: payload must not be empty"
            )

        pair = self._require_active_pair()

        # ------------------------------------------------------------------ #
        # WQ-UNI-115: Pre-signing deprecation gate                            #
        # Check each algorithm in the active pair against the registry.       #
        # FORBIDDEN → hard block (DeprecationViolationError, no partial sig). #
        # DEPRECATED → soft warning attached to the result bundle.            #
        # ------------------------------------------------------------------ #
        deprecation_warnings: list[str] = []
        if self._algorithm_registry is not None:
            for alg_id in (
                pair.classical_signer.algorithm_id,
                pair.pqc_signer.algorithm_id,
            ):
                record = self._algorithm_registry.get(alg_id)
                if record is None:
                    # Algorithm not registered — treat as unverifiable; fail safe.
                    raise DeprecationViolationError(
                        f"HybridCryptoEngine.sign: algorithm '{alg_id}' is not "
                        "registered in the AlgorithmRegistry; signing cannot proceed "
                        "without an explicit algorithm timeline"
                    )
                phase = record.phase_at(now)
                if phase == AlgorithmPhase.FORBIDDEN:
                    raise DeprecationViolationError(
                        f"HybridCryptoEngine.sign: algorithm '{alg_id}' is in "
                        f"FORBIDDEN phase (hard deadline passed); signing is blocked"
                    )
                if phase == AlgorithmPhase.DEPRECATED:
                    deprecation_warnings.append(
                        f"algorithm '{alg_id}' is DEPRECATED (past sunset_date); "
                        "new signing should migrate to an approved replacement"
                    )

        try:
            classical_sig = pair.classical_signer.sign(payload)
        except HybridCryptoError:
            raise
        except Exception as exc:
            raise HybridCryptoError(
                f"HybridCryptoEngine.sign: classical signer "
                f"'{pair.classical_signer.algorithm_id}' raised: {exc}"
            ) from exc

        try:
            pqc_sig = pair.pqc_signer.sign(payload)
        except HybridCryptoError:
            raise
        except Exception as exc:
            raise HybridCryptoError(
                f"HybridCryptoEngine.sign: PQC signer "
                f"'{pair.pqc_signer.algorithm_id}' raised: {exc}"
            ) from exc

        return HybridSignatureBundle(
            payload=payload,
            classical_algorithm_id=pair.classical_signer.algorithm_id,
            pqc_algorithm_id=pair.pqc_signer.algorithm_id,
            classical_signature=classical_sig,
            pqc_signature=pqc_sig,
            pair_id=pair.pair_id,
            signed_at=now,
            deprecation_warnings=tuple(deprecation_warnings),  # WQ-UNI-115
        )

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------

    def verify(
        self,
        bundle: HybridSignatureBundle,
        *,
        now: Optional[datetime] = None,
    ) -> HybridVerificationResult:
        """
        Verify a HybridSignatureBundle.

        Looks up the pair by bundle.pair_id.  If the pair is not registered
        (e.g. it was a previous pair that has since been switched away),
        the result is VERIFICATION_ERROR — not a silent pass.

        Each algorithm is verified independently.  The overall status reflects
        the combination: BOTH_VALID / CLASSICAL_ONLY / PQC_ONLY / BOTH_INVALID.

        Args:
            bundle: HybridSignatureBundle to verify.
            now:    UTC datetime for temporal validity context.

        Returns:
            HybridVerificationResult carrying per-algorithm outcomes.

        Raises:
            HybridCryptoError: if `now` is not timezone-aware.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise HybridCryptoError(
                "HybridCryptoEngine.verify: 'now' must be timezone-aware"
            )

        pair = self._pairs.get(bundle.pair_id)
        if pair is None:
            return HybridVerificationResult(
                bundle=bundle,
                status=HybridVerificationStatus.VERIFICATION_ERROR,
                classical_valid=False,
                pqc_valid=False,
                verified_at=now,
                failure_reason=(
                    f"pair_id '{bundle.pair_id}' is not registered in this engine; "
                    "cannot verify without the original signer"
                ),
            )

        classical_valid, classical_failure = self._verify_one(
            signer=pair.classical_signer,
            payload=bundle.payload,
            signature=bundle.classical_signature,
        )
        pqc_valid, pqc_failure = self._verify_one(
            signer=pair.pqc_signer,
            payload=bundle.payload,
            signature=bundle.pqc_signature,
        )

        if classical_failure or pqc_failure:
            failure_parts = []
            if classical_failure:
                failure_parts.append(f"classical: {classical_failure}")
            if pqc_failure:
                failure_parts.append(f"pqc: {pqc_failure}")
            return HybridVerificationResult(
                bundle=bundle,
                status=HybridVerificationStatus.VERIFICATION_ERROR,
                classical_valid=False,
                pqc_valid=False,
                verified_at=now,
                failure_reason="; ".join(failure_parts),
            )

        if classical_valid and pqc_valid:
            status = HybridVerificationStatus.BOTH_VALID
        elif classical_valid:
            status = HybridVerificationStatus.CLASSICAL_ONLY
        elif pqc_valid:
            status = HybridVerificationStatus.PQC_ONLY
        else:
            status = HybridVerificationStatus.BOTH_INVALID

        return HybridVerificationResult(
            bundle=bundle,
            status=status,
            classical_valid=classical_valid,
            pqc_valid=pqc_valid,
            verified_at=now,
            failure_reason=None,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _require_active_pair(self) -> HybridAlgorithmPair:
        """
        Return the active pair, or raise HybridCryptoError if none is set.
        """
        if self._active_pair_id is None:
            raise HybridCryptoError(
                "HybridCryptoEngine: no active algorithm pair; "
                "call switch_pair() before signing"
            )
        pair = self._pairs.get(self._active_pair_id)
        if pair is None:
            raise HybridCryptoError(
                f"HybridCryptoEngine: active pair_id '{self._active_pair_id}' "
                "is no longer registered — state is inconsistent"
            )
        return pair

    @staticmethod
    def _verify_one(
        signer: Signer,
        payload: bytes,
        signature: bytes,
    ) -> tuple[bool, Optional[str]]:
        """
        Verify a single signature.

        Returns (is_valid, failure_reason).  failure_reason is None unless
        the verification call itself raised (as opposed to returning False).
        """
        try:
            result = signer.verify(payload, signature)
            return result, None
        except HybridCryptoError as exc:
            return False, str(exc)
        except Exception as exc:
            return False, (
                f"signer '{signer.algorithm_id}' raised unexpected error: {exc}"
            )
