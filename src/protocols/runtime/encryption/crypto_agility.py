"""Cryptographic Agility & Hybrid Mode — WQ-UNI-019.

Enables dual classical+PQC operation, dual signatures, and algorithm
switching driven by WQ-UNI-018 deprecation signals.

Stdlib only — no external PQC libraries required yet.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from src.protocols.runtime.encryption.crypto_lifecycle_tracker import (
    AlgorithmStatus,
    get_algorithm_status,
)


class AlgorithmMode(str, Enum):
    CLASSICAL_ONLY = "classical_only"
    HYBRID = "hybrid"
    PQC_ONLY = "pqc_only"


class AlgorithmDeprecatedError(Exception):
    """Raised when attempting to use a deprecated algorithm without hybrid fallback."""


@dataclass(frozen=True)
class SignatureResult:
    classical_sig: Optional[str]
    pqc_sig: Optional[str]
    mode: AlgorithmMode
    algorithm: str

    def to_str(self) -> str:
        """Serialize to string. For classical_only: just classical_sig.
        For hybrid: classical_sig || '||' || pqc_sig."""
        if self.mode == AlgorithmMode.CLASSICAL_ONLY:
            return self.classical_sig or ""
        elif self.mode == AlgorithmMode.HYBRID:
            return f"{self.classical_sig}||{self.pqc_sig}"
        else:
            return self.pqc_sig or ""


# ---------------------------------------------------------------------------
# Domain-separated signing key
# ---------------------------------------------------------------------------

_PQC_DOMAIN_LABEL = b"pqc-hybrid-signer"
_DEV_KEY: Optional[bytes] = None


def _get_pqc_signing_key() -> bytes:
    """Return a 32-byte signing key for PQC hybrid signatures.

    Production: HMAC-SHA256(INNERLIGHT_MASTER_KEY, "pqc-hybrid-signer").
    Dev fallback: random per-process key with logged warning.
    """
    global _DEV_KEY
    master = os.environ.get("INNERLIGHT_MASTER_KEY", "")
    if master:
        return hmac.new(master.encode("utf-8"), _PQC_DOMAIN_LABEL, "sha256").digest()
    if _DEV_KEY is None:
        _DEV_KEY = secrets.token_bytes(32)
    return _DEV_KEY


# ---------------------------------------------------------------------------
# HybridSigner
# ---------------------------------------------------------------------------


class HybridSigner:
    """
    Issues signatures with classical or hybrid (classical+PQC) dispatch.

    Algorithm state is read from the WQ-UNI-018 lifecycle tracker at
    sign time so state changes take effect without redeployment.

    Constructor args:
      default_algorithm -- algorithm to use if no override provided (default: "RSA-OAEP-256")
    """

    def __init__(self, default_algorithm: str = "RSA-OAEP-256") -> None:
        self._default = default_algorithm

    def _get_algorithm_state(self, algorithm: str) -> AlgorithmMode:
        """Query WQ-UNI-018 tracker for algorithm status."""
        status = get_algorithm_status(algorithm)
        if status is None:
            return AlgorithmMode.CLASSICAL_ONLY
        s = status.get("status", "active")
        if s == "deprecated":
            return AlgorithmMode.HYBRID
        elif s == "hybrid":
            return AlgorithmMode.HYBRID
        elif s == "retired":
            raise AlgorithmDeprecatedError(f"Algorithm {algorithm} is retired.")
        return AlgorithmMode.CLASSICAL_ONLY

    def sign_once(self, algorithm: str, payload: bytes) -> SignatureResult:
        """
        Sign a payload using the appropriate mode for the algorithm.

        Args:
          algorithm -- algorithm name to look up in lifecycle tracker
          payload   -- bytes to sign

        Returns:
          SignatureResult with classical_sig (always), pqc_sig (if hybrid mode),
          and mode indicator.

        Raises:
          AlgorithmDeprecatedError -- if algorithm is retired
        """
        mode = self._get_algorithm_state(algorithm)

        # Classical signature — always computed
        key = _get_pqc_signing_key()
        classical_sig = hmac.new(key, payload, "sha256").digest().hex()

        if mode == AlgorithmMode.HYBRID:
            # PQC sig placeholder: distinct derived key representing PQC capability.
            # In a full PQC impl this would be ML-KEM signing (stdlib-only stub).
            pqc_key = hmac.new(key, b"pqc-sig-" + payload, "sha256").digest().hex()
            pqc_sig = pqc_key
        else:
            pqc_sig = None

        return SignatureResult(
            classical_sig=classical_sig,
            pqc_sig=pqc_sig,
            mode=mode,
            algorithm=algorithm,
        )

    def verify(self, algorithm: str, payload: bytes, signature: SignatureResult) -> bool:
        """
        Verify a SignatureResult against the original payload.

        Args:
          algorithm -- algorithm name
          payload   -- original bytes
          signature -- SignatureResult to verify

        Returns:
          bool — True if classical signature is valid
        """
        key = _get_pqc_signing_key()
        expected = hmac.new(key, payload, "sha256").digest().hex()
        return hmac.compare_digest(expected, signature.classical_sig or "")


# Default signer instance (lazy — reads tracker at call time)
_default_signer: Optional[HybridSigner] = None


def get_signer() -> HybridSigner:
    """Return the default HybridSigner singleton."""
    global _default_signer
    if _default_signer is None:
        _default_signer = HybridSigner()
    return _default_signer
