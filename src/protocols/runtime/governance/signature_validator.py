"""
WQ-UNI-383 — eIDAS 2.0 Art 32 pluggable Certificate Chain Validator.

Defines the CertificateChainValidator abstract interface used by
QualifiedSignatureEngine.verify_signature to enforce Art 32(1)(a-d):
    (a) issuer qualification (issuer_verified)
    (b) validity period (not_expired)
    (c) revocation status (not_revoked)
    (d) signature integrity (integrity_verified)

Fences (out of scope per architect design):
    - Real CA trust bundle loading / path construction
    - Actual OCSP / CRL network I/O
    - QSCD device attestation (Arts 29-31)
    - Timestamp authority (TSA) validation
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional


class ChainValidationStatus(str, Enum):
    """Closed taxonomy of chain validation outcomes."""

    VALID = "valid"
    EXPIRED = "expired"
    REVOKED = "revoked"
    UNTRUSTED_ISSUER = "untrusted_issuer"
    UNKNOWN = "unknown"  # OCSP / CRL unreachable
    VALIDATOR_UNAVAILABLE = "validator_unavailable"


@dataclass(frozen=True)
class ChainValidationResult:
    """Result of a certificate chain validation.

    Art 32(1)(a-d) mandatory boolean fields are exposed so callers can
    surface per-criterion verdicts independently of the aggregate status.
    """

    status: ChainValidationStatus
    valid: bool
    checked_at: str
    validator_id: str
    failure_reasons: List[str]
    # Art 32(1) per-criterion booleans
    issuer_verified: bool
    not_expired: bool
    not_revoked: bool
    integrity_verified: bool


@dataclass(frozen=True)
class OCSPRequest:
    """Request payload passed to a CertificateChainValidator."""

    certificate_serial: str
    certificate_issuer: str
    expires_at: Optional[str]
    nonce: Optional[str] = None


@dataclass(frozen=True)
class OCSPResponse:
    """Contract-only OCSP response container.

    Mandatory fields: serial, status, produced_at, responder_id.
    Deferred: response signature, nonce echo, CRL fallback.
    """

    serial: str
    status: ChainValidationStatus
    produced_at: str
    responder_id: str
    next_update: Optional[str] = None


class ValidatorUnavailableError(RuntimeError):
    """Raised when a validator cannot reach its backing service.

    Engines should catch this and convert to
    ``ChainValidationStatus.VALIDATOR_UNAVAILABLE``.
    """


class CertificateChainValidator(ABC):
    """Abstract eIDAS 2.0 Art 32 chain validator."""

    @abstractmethod
    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        """Validate a certificate chain; MUST NOT raise on validation failure."""

    @property
    @abstractmethod
    def validator_id(self) -> str:
        """Stable identifier for audit trails (e.g. ``"null"``, ``"ocsp_stub"``)."""


# ---------------------------------------------------------------------------
# Reference implementations
# ---------------------------------------------------------------------------


class NullValidator(CertificateChainValidator):
    """Test-only default.

    Returns VALID when the certificate is non-expired (or has no expiry),
    EXPIRED otherwise. Does NOT perform issuer trust or revocation checks
    in any meaningful sense — both booleans are reported ``True`` to match
    the pre-383 simulated behaviour of the engine.
    """

    def __init__(self, preset: Optional[ChainValidationResult] = None) -> None:
        self._preset = preset

    @property
    def validator_id(self) -> str:
        return "null"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        if self._preset is not None:
            return self._preset

        now = datetime.now(timezone.utc)
        not_expired = True
        failure_reasons: List[str] = []

        if request.expires_at:
            try:
                exp = datetime.fromisoformat(request.expires_at.replace("Z", "+00:00"))
                not_expired = exp > now
            except ValueError:
                not_expired = False
                failure_reasons.append(
                    f"Unparseable expires_at: {request.expires_at!r}"
                )

        if not not_expired and not failure_reasons:
            failure_reasons.append("Certificate expired")

        status = (
            ChainValidationStatus.VALID if not_expired else ChainValidationStatus.EXPIRED
        )

        return ChainValidationResult(
            status=status,
            valid=(status == ChainValidationStatus.VALID),
            checked_at=now.isoformat(),
            validator_id=self.validator_id,
            failure_reasons=failure_reasons,
            issuer_verified=True,
            not_expired=not_expired,
            not_revoked=True,
            integrity_verified=True,
        )


class StubOCSPValidator(CertificateChainValidator):
    """Contract-only OCSP validator.

    ``validate`` raises ``NotImplementedError`` — real OCSP network I/O is
    deferred. Present so integration sites can accept the real production
    type signature without pulling in a network stack.
    """

    @property
    def validator_id(self) -> str:
        return "ocsp_stub"

    def validate(self, request: OCSPRequest) -> ChainValidationResult:
        raise NotImplementedError(
            "StubOCSPValidator does not perform real OCSP queries; "
            "inject a concrete CertificateChainValidator in production."
        )


__all__ = [
    "ChainValidationStatus",
    "ChainValidationResult",
    "OCSPRequest",
    "OCSPResponse",
    "CertificateChainValidator",
    "NullValidator",
    "StubOCSPValidator",
    "ValidatorUnavailableError",
]
