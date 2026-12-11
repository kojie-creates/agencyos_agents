"""
WQ-UNI-082 — Qualified Signature & Non-Repudiation Engine (eIDAS2): Schema

Defines the schema for qualified signatures and non-repudiation.

Design constraints:
  - Closed taxonomy: Signature types, key types, verification states cannot be extended
  - Explicit verification: All signatures must be explicitly verified
  - Deterministic: Signature verification is reproducible under identical conditions
  - Failure on missing: Unsigned actions result in explicit failure state
  - eIDAS2 aligned: Compliant with EU qualified signature requirements
  - Full auditability: All signatures are traceable and non-repudiable
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable


class SignatureType(str, Enum):
    """
    Closed taxonomy of signature types based on eIDAS2.

    Cannot be extended without a new WQ item.
    Aligned with eIDAS2 Regulation (EU) 2024/1183.
    """
    QES = "qes"                      # Qualified Electronic Signature
    ADES = "ades"                    # Advanced Electronic Signature
    SES = "ses"                      # Simple Electronic Signature
    QUALIFIED_SEAL = "qualified_seal"  # Qualified electronic seal
    ADVANCED_SEAL = "advanced_seal"    # Advanced electronic seal
    # WQ-UNI-380: eIDAS 2.0 Art 3 taxonomy extensions (additive, schema-only).
    # TIMESTAMP and QUALIFIED_TIMESTAMP correspond to Art 3(33)/(34); PRESERVATION
    # corresponds to Art 3(44) qualified preservation service for electronic
    # signatures. Runtime enforcement is owned by WQ-UNI-381/384.
    TIMESTAMP = "timestamp"                      # Electronic time stamp (Art 3(33))
    QUALIFIED_TIMESTAMP = "qualified_timestamp"  # Qualified electronic time stamp (Art 3(34))
    PRESERVATION = "preservation"                # Qualified preservation service (Art 3(44))


SIGNATURE_TYPES = frozenset({
    SignatureType.QES,
    SignatureType.ADES,
    SignatureType.SES,
    SignatureType.QUALIFIED_SEAL,
    SignatureType.ADVANCED_SEAL,
    # WQ-UNI-380: Art 3 taxonomy extensions.
    SignatureType.TIMESTAMP,
    SignatureType.QUALIFIED_TIMESTAMP,
    SignatureType.PRESERVATION,
})


# WQ-UNI-384: eIDAS 2.0 Art 42 qualified signature types that require a
# legally-binding qualified timestamp. Enforced at sign-time and re-asserted
# in validate_non_repudiation.
QUALIFIED_SIGNATURE_TYPES = frozenset({
    SignatureType.QES,
    SignatureType.QUALIFIED_SEAL,
})


class KeyType(str, Enum):
    """
    Closed taxonomy of cryptographic key types.

    Cannot be extended without a new WQ item.
    """
    RSA_2048 = "rsa_2048"
    RSA_3072 = "rsa_3072"
    RSA_4096 = "rsa_4096"
    ECDSA_P256 = "ecdsa_p256"
    ECDSA_P384 = "ecdsa_p384"
    ECDSA_P521 = "ecdsa_p521"
    ED25519 = "ed25519"
    ED448 = "ed448"


KEY_TYPES = frozenset({
    KeyType.RSA_2048,
    KeyType.RSA_3072,
    KeyType.RSA_4096,
    KeyType.ECDSA_P256,
    KeyType.ECDSA_P384,
    KeyType.ECDSA_P521,
    KeyType.ED25519,
    KeyType.ED448,
})


class SignatureVerificationState(str, Enum):
    """
    Closed taxonomy of signature verification states.

    Cannot be extended without a new WQ item.
    """
    UNSIGNED = "unsigned"                  # Not yet signed
    PENDING_VERIFICATION = "pending_verification"  # Signature pending verification
    VERIFIED = "verified"                  # Successfully verified
    INVALID = "invalid"                    # Signature verification failed
    EXPIRED = "expired"                    # Certificate expired
    REVOKED_KEY = "revoked_key"            # Signing key revoked


SIGNATURE_VERIFICATION_STATES = frozenset({
    SignatureVerificationState.UNSIGNED,
    SignatureVerificationState.PENDING_VERIFICATION,
    SignatureVerificationState.VERIFIED,
    SignatureVerificationState.INVALID,
    SignatureVerificationState.EXPIRED,
    SignatureVerificationState.REVOKED_KEY,
})


class HashAlgorithm(str, Enum):
    """
    Closed taxonomy of hash algorithms for signatures.

    Cannot be extended without a new WQ item.
    """
    SHA256 = "sha256"
    SHA384 = "sha384"
    SHA512 = "sha512"
    SHA3_256 = "sha3_256"
    SHA3_384 = "sha3_384"
    SHA3_512 = "sha3_512"


HASH_ALGORITHMS = frozenset({
    HashAlgorithm.SHA256,
    HashAlgorithm.SHA384,
    HashAlgorithm.SHA512,
    HashAlgorithm.SHA3_256,
    HashAlgorithm.SHA3_384,
    HashAlgorithm.SHA3_512,
})


@dataclass(frozen=True)
class SignatureRecord:
    """
    Immutable record of a cryptographic signature.

    Created by QualifiedSignatureEngine.sign_document().
    Stored in SignatureStore for audit and non-repudiation.

    Fields:
        signature_id: Unique identifier for this signature
        document_or_action_id: Identifier of what was signed
        signature_type: Type of signature (eIDAS2 aligned)
        key_type: Cryptographic key type used
        hash_algorithm: Hash algorithm used
        verification_state: Current verification state
        signer_identity_id: Identity of signer (links to WQ-UNI-081)
        signature_value: Base64-encoded signature
        signature_timestamp: ISO8601 timestamp of signing
        certificate_serial: Certificate serial number
        certificate_issuer: Certificate authority name
        expires_at: Optional certificate expiration timestamp
        deterministic_hash: SHA256 hash for replay validation
        trace_id: Correlation to causal trace for audit
    """
    signature_id: str
    document_or_action_id: str
    signature_type: SignatureType
    key_type: KeyType
    hash_algorithm: HashAlgorithm
    verification_state: SignatureVerificationState
    signer_identity_id: str
    signature_value: str
    signature_timestamp: str
    certificate_serial: str
    certificate_issuer: str
    expires_at: Optional[str] = None
    deterministic_hash: str = ""
    trace_id: str = ""
    # WQ-UNI-384: eIDAS 2.0 Art 42 qualified timestamp (additive, backward-compatible).
    # timestamp_token is an opaque base64 TSA token (e.g. RFC 3161 TimeStampToken)
    # or None for non-qualified / wall-clock signatures.
    # timestamp_authority is the provider authority_id for audit/query.
    timestamp_token: Optional[str] = None
    timestamp_authority: Optional[str] = None
    # WQ-UNI-382: eIDAS 2.0 Art 26(d) document-byte integrity. Hex digest of
    # the signed document bytes (SHA-256). Additive, backward-compatible.
    # Required at sign-time for QES/QUALIFIED_SEAL; optional otherwise.
    document_hash: Optional[str] = None
    # WQ-UNI-385: eIDAS 2.0 Art 26(c) QSCD sole-control attestation.
    # Caller-supplied declaration that signature creation data is under the
    # sole control of the signatory (Qualified Signature Creation Device).
    # Required True for QES/QUALIFIED_SEAL at sign-time; ignored otherwise.
    # This is a declaration, not cryptographic QSCD hardware proof (real
    # hardware integration is a separate Arts 29-31 track).
    qscd_sole_control_attested: bool = False
    # WQ-UNI-2958: eIDAS 2.0 Art 34 long-term archival re-stamp chain ID.
    # Additive, backward-compatible. When None, verify uses the original
    # single-token path unchanged. When set, verify walks the inductive
    # ReStampRecord chain keyed by this signature_id via ReStampStore.
    restamp_chain_id: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "signature_id": self.signature_id,
            "document_or_action_id": self.document_or_action_id,
            "signature_type": self.signature_type.value,
            "key_type": self.key_type.value,
            "hash_algorithm": self.hash_algorithm.value,
            "verification_state": self.verification_state.value,
            "signer_identity_id": self.signer_identity_id,
            "signature_value": self.signature_value,
            "signature_timestamp": self.signature_timestamp,
            "certificate_serial": self.certificate_serial,
            "certificate_issuer": self.certificate_issuer,
            "expires_at": self.expires_at,
            "deterministic_hash": self.deterministic_hash,
            "trace_id": self.trace_id,
            "timestamp_token": self.timestamp_token,
            "timestamp_authority": self.timestamp_authority,
            "document_hash": self.document_hash,
            "qscd_sole_control_attested": self.qscd_sole_control_attested,
            "restamp_chain_id": self.restamp_chain_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SignatureRecord":
        """Create SignatureRecord from dict."""
        return cls(
            signature_id=data["signature_id"],
            document_or_action_id=data["document_or_action_id"],
            signature_type=SignatureType(data["signature_type"]),
            key_type=KeyType(data["key_type"]),
            hash_algorithm=HashAlgorithm(data["hash_algorithm"]),
            verification_state=SignatureVerificationState(data["verification_state"]),
            signer_identity_id=data["signer_identity_id"],
            signature_value=data["signature_value"],
            signature_timestamp=data["signature_timestamp"],
            certificate_serial=data["certificate_serial"],
            certificate_issuer=data["certificate_issuer"],
            expires_at=data.get("expires_at"),
            deterministic_hash=data.get("deterministic_hash", ""),
            trace_id=data.get("trace_id", ""),
            timestamp_token=data.get("timestamp_token"),
            timestamp_authority=data.get("timestamp_authority"),
            document_hash=data.get("document_hash"),
            qscd_sole_control_attested=data.get("qscd_sole_control_attested", False),
            restamp_chain_id=data.get("restamp_chain_id"),
        )


@dataclass(frozen=True)
class SignatureValidationResult:
    """
    Result of signature validation.

    Created by QualifiedSignatureEngine.verify_signature().
    Provides validation status with failure reasons if invalid.

    Fields:
        validation_id: Unique identifier for this validation
        signature_id: Signature that was validated
        validation_status: Status (valid, invalid, expired, revoked)
        signature_type_verified: Signature type that was verified
        key_verified: Key type that was verified
        certificate_chain_valid: Whether certificate chain is valid
        validated_at: ISO8601 timestamp of validation
        validated_by: Actor who performed validation
        failure_reasons: List of failure reasons (empty if valid)
    """
    validation_id: str
    signature_id: str
    validation_status: str
    signature_type_verified: SignatureType
    key_verified: KeyType
    certificate_chain_valid: bool
    validated_at: str
    validated_by: str
    failure_reasons: List[str]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "validation_id": self.validation_id,
            "signature_id": self.signature_id,
            "validation_status": self.validation_status,
            "signature_type_verified": self.signature_type_verified.value,
            "key_verified": self.key_verified.value,
            "certificate_chain_valid": self.certificate_chain_valid,
            "validated_at": self.validated_at,
            "validated_by": self.validated_by,
            "failure_reasons": self.failure_reasons,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SignatureValidationResult":
        """Create SignatureValidationResult from dict."""
        return cls(
            validation_id=data["validation_id"],
            signature_id=data["signature_id"],
            validation_status=data["validation_status"],
            signature_type_verified=SignatureType(data["signature_type_verified"]),
            key_verified=KeyType(data["key_verified"]),
            certificate_chain_valid=data["certificate_chain_valid"],
            validated_at=data["validated_at"],
            validated_by=data["validated_by"],
            failure_reasons=data["failure_reasons"],
        )


@dataclass(frozen=True)
class NonRepudiationProof:
    """
    Non-repudiation proof for a signature.

    Created by QualifiedSignatureEngine.validate_non_repudiation().
    Provides cryptographic proof that cannot be denied by signer.

    Fields:
        proof_id: Unique identifier for this proof
        signature_id: Reference to the signature
        proof_type: Type of proof (cryptographic, timestamp, witness)
        proof_data: Cryptographic proof data
        generated_at: ISO8601 timestamp of proof generation
        generated_by: Actor who generated the proof
        legally_binding: True if QES or qualified seal (eIDAS2 legal value)
    """
    proof_id: str
    signature_id: str
    proof_type: str
    proof_data: Dict[str, Any]
    generated_at: str
    generated_by: str
    legally_binding: bool

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "proof_id": self.proof_id,
            "signature_id": self.signature_id,
            "proof_type": self.proof_type,
            "proof_data": self.proof_data,
            "generated_at": self.generated_at,
            "generated_by": self.generated_by,
            "legally_binding": self.legally_binding,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "NonRepudiationProof":
        """Create NonRepudiationProof from dict."""
        return cls(
            proof_id=data["proof_id"],
            signature_id=data["signature_id"],
            proof_type=data["proof_type"],
            proof_data=data["proof_data"],
            generated_at=data["generated_at"],
            generated_by=data["generated_by"],
            legally_binding=data["legally_binding"],
        )


@dataclass(frozen=True)
class SignatureValidationReport:
    """
    Aggregated signature validation report.

    Created by QualifiedSignatureEngine.generate_validation_report().
    Provides high-level view of signature compliance.

    Fields:
        report_id: Unique identifier for this report
        generated_at: ISO8601 timestamp of report generation
        total_signatures: Total number of signatures
        verified_signatures: Count of verified signatures
        invalid_signatures: Count of invalid signatures
        unsigned_actions: Count of unsigned actions
        by_signature_type: Count by signature type
        by_key_type: Count by key type
        expired_count: Count of expired signatures
        compliance_rate: Ratio of verified signatures (0.0 to 1.0)
    """
    report_id: str
    generated_at: str
    total_signatures: int
    verified_signatures: int
    invalid_signatures: int
    unsigned_actions: int
    by_signature_type: Dict[str, int]
    by_key_type: Dict[str, int]
    expired_count: int
    compliance_rate: float

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_signatures": self.total_signatures,
            "verified_signatures": self.verified_signatures,
            "invalid_signatures": self.invalid_signatures,
            "unsigned_actions": self.unsigned_actions,
            "by_signature_type": self.by_signature_type,
            "by_key_type": self.by_key_type,
            "expired_count": self.expired_count,
            "compliance_rate": self.compliance_rate,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SignatureValidationReport":
        """Create SignatureValidationReport from dict."""
        return cls(
            report_id=data["report_id"],
            generated_at=data["generated_at"],
            total_signatures=data["total_signatures"],
            verified_signatures=data["verified_signatures"],
            invalid_signatures=data["invalid_signatures"],
            unsigned_actions=data["unsigned_actions"],
            by_signature_type=data["by_signature_type"],
            by_key_type=data["by_key_type"],
            expired_count=data["expired_count"],
            compliance_rate=data["compliance_rate"],
        )


# ---------------------------------------------------------------------------
# WQ-UNI-384 — eIDAS 2.0 Art 42 Qualified Timestamp surface
# ---------------------------------------------------------------------------


class SignatureError(Exception):
    """Raised when a signature operation violates a structural invariant."""


class TimestampProviderError(Exception):
    """Raised when a TimestampProvider cannot produce a token.

    WQ-UNI-2957 extension: ``reason`` disambiguates transport-layer outcomes
    surfaced by ``RetryingTransport`` (GAP-RETRY). Legal values:

      - ``"deferred"``    -- in-call retries exhausted; request enqueued for
                             later operator-invoked drain. QES must be
                             rejected by signature_engine (no silent success).
      - ``"unreachable"`` -- transport failure and queue disabled/unavailable.
      - ``"queue_full"``  -- offline queue has reached its bounded capacity;
                             new enqueue refused (fail-closed, no eviction).

    ``reason`` is ``None`` for all pre-2957 callers so the surface stays
    backward-compatible with WQ-UNI-2955 / signature_engine.
    """

    def __init__(self, *args: object, reason: Optional[str] = None) -> None:
        super().__init__(*args)
        self.reason: Optional[str] = reason


@dataclass(frozen=True)
class TimestampToken:
    """
    Value object returned by TimestampProvider.stamp().

    Fields:
        token: Opaque base64 token payload (empty for wall-clock fallback).
        authority_id: Provider authority identifier (e.g. "wallclock:local").
        legally_binding: True only for eIDAS-qualified TSAs.
        algorithm: Token algorithm identifier (e.g. "rfc3161-sha256").
        stamped_at: ISO8601 timestamp of stamping (also used as
            SignatureRecord.signature_timestamp when token is applied).
    """
    token: str
    authority_id: str
    legally_binding: bool
    algorithm: str
    stamped_at: str


@runtime_checkable
class TimestampProvider(Protocol):
    """
    Protocol for qualified-timestamp providers (eIDAS 2.0 Art 42).

    Input is ``payload_hash: str`` — a hex digest of the content to be bound,
    not raw bytes. GAP-3 (WQ-UNI-382) defines what bytes feed that hash.

    Implementations:
        - ``WallClockProvider``: local clock, ``legally_binding=False``.
        - ``RFC3161Provider``: real RFC 3161 TSA client (WQ-UNI-2955).
    """

    authority_id: str
    legally_binding: bool
    algorithm: str

    def stamp(self, payload_hash: str) -> TimestampToken:  # pragma: no cover - protocol
        ...

    def verify(self, token: str, payload_hash: str) -> bool:  # pragma: no cover - protocol
        ...


@dataclass(frozen=True)
class WallClockProvider:
    """
    Default local-clock TimestampProvider.

    Produces a non-binding token (legally_binding=False). Acceptable for
    non-qualified signatures (ADES/SES/ADVANCED_SEAL); rejected at sign-time
    for QES/QUALIFIED_SEAL.
    """
    authority_id: str = "wallclock:local"
    legally_binding: bool = False
    algorithm: str = "wallclock"

    def stamp(self, payload_hash: str) -> TimestampToken:
        from datetime import datetime, timezone  # local import to avoid module-level cost
        return TimestampToken(
            token="",
            authority_id=self.authority_id,
            legally_binding=self.legally_binding,
            algorithm=self.algorithm,
            stamped_at=datetime.now(timezone.utc).isoformat(),
        )

    def verify(self, token: str, payload_hash: str) -> bool:
        # Wall-clock tokens carry no cryptographic verification; always accept.
        return True


# WQ-UNI-2955: RFC3161Provider promoted from NotImplementedError stub to a
# real RFC 3161 TSA client (runtime.governance.rfc3161_client).
# Defined here as a thin lazy shim to preserve all existing import sites
# (e.g. test_signature_engine_timestamp.py lines 31, 291, 301) while
# avoiding a circular import between signature_schema and rfc3161_client.


class RFC3161Provider:
    """
    RFC 3161 qualified-timestamp provider (eIDAS 2.0 Art 42).

    This is a thin shim that delegates to
    ``runtime.governance.rfc3161_client.RFC3161Provider``.  The real
    implementation lives in a separate module to avoid a circular import.

    For full documentation and constructor arguments see
    ``runtime.governance.rfc3161_client.RFC3161Provider``.

    legally_binding is an operator assertion.  Automated validation against
    the EU List of Trusted Lists (LOTL) is OUT OF SCOPE for WQ-UNI-2955 and
    is tracked as GAP-LOTL (WQ-UNI-2956).
    """

    def __new__(cls, *args, **kwargs):
        from src.protocols.runtime.governance.rfc3161_client import (
            RFC3161Provider as _RealProvider,
        )
        return _RealProvider(*args, **kwargs)


# ---------------------------------------------------------------------------
# WQ-UNI-2958 — eIDAS 2.0 Art 34 long-term archival re-stamp
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReStampRecord:
    """
    Frozen value-object describing a single re-stamp generation in an Art 34
    inductive archival chain (WQ-UNI-2958).

    Each link covers ``sha256(prior_token || original_payload_hash)``. The
    chain is reconstructed externally (by signature_id, ordered by generation).
    Kept separate from SignatureRecord so the Art 26(d) deterministic_hash
    invariant from WQ-UNI-382/384 is not disturbed.
    """
    restamp_id: str
    signature_id: str
    generation: int
    prior_token: str
    prior_authority_id: str
    payload_hash: str
    token: str
    authority_id: str
    algorithm: str
    stamped_at: str
    operator_identity_id: str
    operator_attestation: str

    def to_dict(self) -> dict:
        return {
            "restamp_id": self.restamp_id,
            "signature_id": self.signature_id,
            "generation": self.generation,
            "prior_token": self.prior_token,
            "prior_authority_id": self.prior_authority_id,
            "payload_hash": self.payload_hash,
            "token": self.token,
            "authority_id": self.authority_id,
            "algorithm": self.algorithm,
            "stamped_at": self.stamped_at,
            "operator_identity_id": self.operator_identity_id,
            "operator_attestation": self.operator_attestation,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ReStampRecord":
        return cls(
            restamp_id=data["restamp_id"],
            signature_id=data["signature_id"],
            generation=data["generation"],
            prior_token=data["prior_token"],
            prior_authority_id=data["prior_authority_id"],
            payload_hash=data["payload_hash"],
            token=data["token"],
            authority_id=data["authority_id"],
            algorithm=data["algorithm"],
            stamped_at=data["stamped_at"],
            operator_identity_id=data["operator_identity_id"],
            operator_attestation=data["operator_attestation"],
        )


@dataclass(frozen=True)
class ReStampDueEvent:
    """Advisory event — alert only; no auto-enforcement (WQ-UNI-2958 fence)."""
    signature_id: str
    current_generation: int
    current_authority_id: str
    current_cert_expires_at: str
    days_until_expiry: int
    detected_at: str


class DuplicateOperatorAttestation(Exception):
    """Raised when the same operator_attestation replays within dedup window."""


@runtime_checkable
class TSAAuthorityHistory(Protocol):
    """
    Protocol for HISTORICAL qualified-TSA status lookups (eIDAS LOTL over
    time). WQ-UNI-2956 will land the real LOTL-backed implementation.

    Art 34 verification asks "was this TSA qualified AT the moment it
    stamped?" — a temporal query over historical LOTL state.
    """

    def was_qualified(self, authority_id: str, at: str) -> bool: ...  # pragma: no cover - protocol

    def cert_expiry(self, authority_id: str, at: str) -> Optional[str]: ...  # pragma: no cover - protocol


@dataclass(frozen=True)
class StubTSAAuthorityHistory:
    """
    WQ-UNI-2958 stub seam. Unconditionally returns was_qualified=True.
    Clearly marked as a seam: WQ-UNI-2956 replaces this with real LOTL.
    """
    default_cert_expiry: Optional[str] = None

    def was_qualified(self, authority_id: str, at: str) -> bool:
        return True

    def cert_expiry(self, authority_id: str, at: str) -> Optional[str]:
        return self.default_cert_expiry
