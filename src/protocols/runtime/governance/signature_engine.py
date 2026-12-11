"""
WQ-UNI-082 — Qualified Signature & Non-Repudiation Engine (eIDAS2): Service

Orchestrates qualified signature operations and non-repudiation validation.

Design constraints:
  - Deterministic: Same signature operations produce same results
  - Explicit: All signatures must be explicitly verified
  - Failure on missing: Unsigned actions result in explicit failure
  - Traceable: All signature operations emit trace events for audit
  - eIDAS2 aligned: Compliant with EU qualified signature requirements
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter
    from src.protocols.runtime.governance.identity_store import IdentityStore

from .signature_schema import (
    SignatureRecord,
    SignatureValidationResult,
    SignatureValidationReport,
    NonRepudiationProof,
    SignatureType,
    KeyType,
    HashAlgorithm,
    SignatureVerificationState,
    SIGNATURE_TYPES,
    KEY_TYPES,
    HASH_ALGORITHMS,
    SIGNATURE_VERIFICATION_STATES,
    QUALIFIED_SIGNATURE_TYPES,
    TimestampProvider,
    TimestampToken,
    TimestampProviderError,
    WallClockProvider,
    SignatureError,
    # WQ-UNI-2958 — Art 34 long-term archival re-stamp
    ReStampRecord,
    ReStampDueEvent,
    DuplicateOperatorAttestation,
    TSAAuthorityHistory,
    StubTSAAuthorityHistory,
)
from .restamp_policy import ReStampPolicy
from .signature_store import SignatureStore, get_signature_store
from .identity_schema import TrustLevel, VerificationState
from .signature_validator import (
    CertificateChainValidator,
    ChainValidationResult,
    ChainValidationStatus,
    NullValidator,
    OCSPRequest,
    ValidatorUnavailableError,
)

logger = logging.getLogger(__name__)


# Minimum trust level per signature type (eIDAS 2.0 Art 26(a)(b))
_MIN_TRUST_LEVEL_BY_SIGTYPE: Dict[str, TrustLevel] = {
    "qes": TrustLevel.QUALIFIED_TRUST,
    "qualified_seal": TrustLevel.QUALIFIED_TRUST,
    "ades": TrustLevel.LOA_SUBSTANTIAL,
    "advanced_seal": TrustLevel.LOA_SUBSTANTIAL,
    "ses": TrustLevel.LOA_LOW,
}

_TRUST_STRENGTH_ORDER = [
    TrustLevel.LOA_LOW,
    TrustLevel.LOA_SUBSTANTIAL,
    TrustLevel.QUALIFIED_TRUST,
]


# ---------------------------------------------------------------------------
# Signature Requirement Matrix (eIDAS2 aligned)
# ---------------------------------------------------------------------------

# Maps action type to required signature type and minimum key type
_SIGNATURE_REQUIREMENT_MATRIX: Dict[str, Dict[str, Any]] = {
    "critical_decision": {
        "required_signature_type": SignatureType.QES,
        "min_key_type": KeyType.RSA_3072,
    },
    "financial_transaction": {
        "required_signature_type": SignatureType.ADES,
        "min_key_type": KeyType.RSA_2048,
    },
    "governance_action": {
        "required_signature_type": SignatureType.QES,
        "min_key_type": KeyType.RSA_3072,
    },
    "audit_log_entry": {
        "required_signature_type": SignatureType.ADES,
        "min_key_type": KeyType.RSA_2048,
    },
    "routine_operation": {
        "required_signature_type": SignatureType.SES,
        "min_key_type": KeyType.RSA_2048,
    },
}

# Key type strength ordering (weakest to strongest)
_KEY_STRENGTH_ORDER = [
    KeyType.RSA_2048,
    KeyType.ECDSA_P256,
    KeyType.ED25519,
    KeyType.RSA_3072,
    KeyType.ECDSA_P384,
    KeyType.RSA_4096,
    KeyType.ECDSA_P521,
    KeyType.ED448,
]


# ---------------------------------------------------------------------------
# QualifiedSignatureEngine
# ---------------------------------------------------------------------------

class QualifiedSignatureEngine:
    """
    Qualified Signature Engine with traceability emission.

    Signs documents, verifies signatures, and validates non-repudiation.
    All operations are deterministic and emit trace events.

    Usage:
        engine = QualifiedSignatureEngine(store, trace_emitter)
        record = engine.sign_document(document, signer_identity_id, ...)
        result = engine.verify_signature(signature_id, verified_by)
    """

    def __init__(
        self,
        store: Optional[SignatureStore] = None,
        trace_emitter: Optional[TraceEmitter] = None,
        identity_store: Optional[IdentityStore] = None,
        chain_validator: Optional[CertificateChainValidator] = None,
        production_mode: bool = False,
        timestamp_provider: Optional[TimestampProvider] = None,
    ) -> None:
        self._store = store or get_signature_store()
        self._trace_emitter = trace_emitter
        self._identity_store = identity_store
        self._production_mode = production_mode
        # WQ-UNI-383: Art 32 pluggable chain validator.
        # production_mode=True with no validator -> fail-closed at verify_signature.
        # Otherwise default to NullValidator to preserve existing behaviour.
        if chain_validator is None and not production_mode:
            self._chain_validator: Optional[CertificateChainValidator] = NullValidator()
        else:
            self._chain_validator = chain_validator
        # WQ-UNI-384: Art 42 qualified-timestamp provider. Defaults to
        # WallClockProvider (legally_binding=False) — acceptable for
        # non-qualified signatures; QES/QUALIFIED_SEAL will fail sign-time.
        self._timestamp_provider: TimestampProvider = (
            timestamp_provider if timestamp_provider is not None else WallClockProvider()
        )
        # WQ-UNI-2958: Art 34 long-term archival re-stamp state.
        # In-memory ReStampStore keyed by signature_id, chain ordered by
        # generation. Architect approved in-memory; persistence is a later
        # ticket's decision.
        self._restamp_chains: Dict[str, List[ReStampRecord]] = {}
        # operator_attestation -> stamped_at datetime, for rolling-window
        # dedup (Section 4 / fence 4 in architect design).
        self._operator_attestations: Dict[str, datetime] = {}
        self._operator_attestation_window_hours: int = 24
        # TSAAuthorityHistory seam (WQ-UNI-2956 will replace the stub).
        self._tsa_authority_history: TSAAuthorityHistory = StubTSAAuthorityHistory()
        # Provider registry keyed by authority_id for chain-walk verify.
        self._provider_registry: Dict[str, TimestampProvider] = {}
        if self._timestamp_provider is not None:
            self._provider_registry[self._timestamp_provider.authority_id] = (
                self._timestamp_provider
            )
        # Default re-stamp policy (operator can replace via set_restamp_policy).
        self._restamp_policy: ReStampPolicy = ReStampPolicy()
        # Expiry catalogue populated when operator wants alerts on specific
        # signature_ids. Keeps the policy pure — no live TSA polling here.
        self._signature_expiry_catalogue: Dict[str, Optional[str]] = {}

    # ------------------------------------------------------------------
    # WQ-UNI-2958 — Art 34 re-stamp configuration seams
    # ------------------------------------------------------------------

    def set_tsa_authority_history(self, history: TSAAuthorityHistory) -> None:
        """Inject a TSAAuthorityHistory (WQ-UNI-2956 replaces stub)."""
        self._tsa_authority_history = history

    def register_timestamp_provider(self, provider: TimestampProvider) -> None:
        """Register an additional TimestampProvider for chain-walk verify."""
        self._provider_registry[provider.authority_id] = provider

    def set_restamp_policy(self, policy: ReStampPolicy) -> None:
        """Replace the ReStampPolicy (e.g. for frozen-clock tests)."""
        self._restamp_policy = policy

    def track_signature_expiry(
        self, signature_id: str, cert_expires_at: Optional[str]
    ) -> None:
        """Register the latest TSA cert expiry for a signature (alerts seam)."""
        self._signature_expiry_catalogue[signature_id] = cert_expires_at

    def sign_document(
        self,
        document_or_action: Dict[str, Any],
        signer_identity_id: str,
        signature_type: SignatureType,
        key_type: KeyType,
        hash_algorithm: HashAlgorithm,
        signed_by: str,
        certificate_info: Dict[str, Any],
        trace_id: Optional[str] = None,
        expires_at: Optional[str] = None,
        document_bytes: Optional[bytes] = None,
        document_hash: Optional[str] = None,
        qscd_sole_control_attested: bool = False,
    ) -> SignatureRecord:
        """
        Sign a document or action.

        Args:
            document_or_action: Document or action to sign
            signer_identity_id: Identity of signer (WQ-UNI-081)
            signature_type: Type of signature (eIDAS2 aligned)
            key_type: Cryptographic key type used
            hash_algorithm: Hash algorithm used
            signed_by: Actor performing the signing
            certificate_info: Certificate information (serial, issuer)
            trace_id: Optional trace ID for correlation
            expires_at: Optional certificate expiration timestamp

        Returns:
            SignatureRecord with deterministic hash
        """
        # Validate inputs
        failure_reasons = self._validate_signature_inputs(
            signer_identity_id, signature_type, key_type, hash_algorithm, certificate_info
        )

        # eIDAS 2.0 Art 26(a)(b): verify signer identity is uniquely linked and
        # capable of identifying the signatory via the configured identity_store.
        identity_failures = self._validate_signer_identity(
            signer_identity_id, signature_type
        )
        failure_reasons.extend(identity_failures)

        # WQ-UNI-385: eIDAS 2.0 Art 26(c) — QES and QUALIFIED_SEAL require the
        # signature creation data to be under the sole control of the signatory.
        # Caller must explicitly pass qscd_sole_control_attested=True. This is
        # a declaration, not cryptographic QSCD hardware proof (separate track).
        if (
            signature_type in QUALIFIED_SIGNATURE_TYPES
            and not qscd_sole_control_attested
        ):
            raise SignatureError(
                f"eIDAS Art 26(c): signature_type {signature_type.value} requires "
                f"qscd_sole_control_attested=True (sole-control declaration)"
            )

        # WQ-UNI-384: eIDAS 2.0 Art 42 — QES and QUALIFIED_SEAL require a
        # legally-binding qualified-timestamp provider. Fail-closed at creation
        # so the store cannot hold an unqualified-timestamp qualified signature.
        if (
            signature_type in QUALIFIED_SIGNATURE_TYPES
            and not self._timestamp_provider.legally_binding
        ):
            raise SignatureError(
                f"eIDAS Art 42: signature_type {signature_type.value} requires a "
                f"legally_binding TimestampProvider; got "
                f"authority_id={self._timestamp_provider.authority_id!r} "
                f"(legally_binding=False)"
            )

        # WQ-UNI-382: eIDAS 2.0 Art 26(d) — the signature must be linked to the
        # signed data so any subsequent change is detectable. Compute the
        # canonical document hash from provided bytes (or accept a pre-computed
        # hex digest). QES/QUALIFIED_SEAL require one or the other; other
        # signature types fall back to the legacy metadata digest for
        # backward compatibility with pre-382 callers.
        computed_document_hash: Optional[str]
        if document_bytes is not None:
            computed_document_hash = hashlib.sha256(document_bytes).hexdigest()
            if document_hash is not None and document_hash != computed_document_hash:
                raise SignatureError(
                    "eIDAS Art 26(d): provided document_hash does not match "
                    "SHA-256 of document_bytes"
                )
        elif document_hash is not None:
            computed_document_hash = document_hash
        else:
            # Backward-compatible fallback: derive the document hash from the
            # canonical JSON serialization of ``document_or_action``. Any
            # change to the document dict changes the hash, satisfying the
            # Art 26(d) detectability requirement even when the caller has not
            # yet migrated to the explicit ``document_bytes`` parameter.
            computed_document_hash = hashlib.sha256(
                json.dumps(document_or_action, sort_keys=True, default=str).encode()
            ).hexdigest()

        # WQ-UNI-384: stamp once per sign-call so the pre-hash and post-hash
        # records carry the SAME token and the deterministic hash binds it.
        # WQ-UNI-382: payload_hash is now the real document digest when
        # available (Art 26(d)); falls back to the legacy metadata digest only
        # for non-qualified signatures that did not pass document bytes.
        if computed_document_hash is not None:
            payload_hash = computed_document_hash
        else:
            payload_hash = hashlib.sha256(
                json.dumps(
                    {
                        "document_or_action_id": document_or_action.get("id", "unknown"),
                        "signer_identity_id": signer_identity_id,
                    },
                    sort_keys=True,
                ).encode()
            ).hexdigest()
        try:
            ts_token = self._timestamp_provider.stamp(payload_hash)
        except TimestampProviderError as exc:
            if signature_type in QUALIFIED_SIGNATURE_TYPES:
                raise SignatureError(
                    f"eIDAS Art 42: TimestampProvider failed for qualified signature: {exc}"
                ) from exc
            logger.warning("TimestampProvider failed; falling back to wall-clock: %s", exc)
            ts_token = WallClockProvider().stamp(payload_hash)

        if failure_reasons:
            # Return unsigned record with failure
            signature_id = f"sig_{uuid.uuid4().hex[:16]}"
            return SignatureRecord(
                signature_id=signature_id,
                document_or_action_id=document_or_action.get("id", "unknown"),
                signature_type=signature_type,
                key_type=key_type,
                hash_algorithm=hash_algorithm,
                verification_state=SignatureVerificationState.INVALID,
                signer_identity_id=signer_identity_id,
                signature_value="",
                signature_timestamp=ts_token.stamped_at,
                certificate_serial=certificate_info.get("serial", ""),
                certificate_issuer=certificate_info.get("issuer", ""),
                expires_at=expires_at,
                trace_id=trace_id or f"trace_{uuid.uuid4().hex[:16]}",
                timestamp_token=ts_token.token or None,
                timestamp_authority=ts_token.authority_id,
                document_hash=computed_document_hash,
                qscd_sole_control_attested=qscd_sole_control_attested,
            )

        # Generate simulated signature value (in production, this would use crypto)
        signature_value = self._generate_signature_value(
            document_or_action, key_type, hash_algorithm, signer_identity_id
        )

        signature_id = f"sig_{uuid.uuid4().hex[:16]}"
        trace_id = trace_id or f"trace_{uuid.uuid4().hex[:16]}"

        record = SignatureRecord(
            signature_id=signature_id,
            document_or_action_id=document_or_action.get("id", "unknown"),
            signature_type=signature_type,
            key_type=key_type,
            hash_algorithm=hash_algorithm,
            verification_state=SignatureVerificationState.PENDING_VERIFICATION,
            signer_identity_id=signer_identity_id,
            signature_value=signature_value,
            signature_timestamp=ts_token.stamped_at,
            certificate_serial=certificate_info.get("serial", ""),
            certificate_issuer=certificate_info.get("issuer", ""),
            expires_at=expires_at,
            trace_id=trace_id,
            timestamp_token=ts_token.token or None,
            timestamp_authority=ts_token.authority_id,
            document_hash=computed_document_hash,
            qscd_sole_control_attested=qscd_sole_control_attested,
        )

        # Compute deterministic hash
        deterministic_hash = self._compute_hash(record)
        # Recreate record with hash (frozen dataclass)
        record = SignatureRecord(
            signature_id=signature_id,
            document_or_action_id=document_or_action.get("id", "unknown"),
            signature_type=signature_type,
            key_type=key_type,
            hash_algorithm=hash_algorithm,
            verification_state=SignatureVerificationState.PENDING_VERIFICATION,
            signer_identity_id=signer_identity_id,
            signature_value=signature_value,
            signature_timestamp=ts_token.stamped_at,
            certificate_serial=certificate_info.get("serial", ""),
            certificate_issuer=certificate_info.get("issuer", ""),
            expires_at=expires_at,
            trace_id=trace_id,
            deterministic_hash=deterministic_hash,
            timestamp_token=ts_token.token or None,
            timestamp_authority=ts_token.authority_id,
            document_hash=computed_document_hash,
            qscd_sole_control_attested=qscd_sole_control_attested,
        )

        # Persist to store
        self._store.append(record)

        # Emit trace event
        self._emit_signature_trace_event(record)

        logger.info(
            "Signed document: %s (signature_id=%s, type=%s, signer=%s)",
            record.document_or_action_id, signature_id, signature_type.value, signer_identity_id
        )

        return record

    def verify_signature(
        self,
        signature_id: str,
        verified_by: str,
        document_bytes: Optional[bytes] = None,
    ) -> SignatureValidationResult:
        """
        Verify an existing signature.

        Args:
            signature_id: Signature record to verify
            verified_by: Actor performing verification

        Returns:
            SignatureValidationResult with validation status
        """
        # Find signature
        signatures = self._store.get_all()
        signature = None
        for s in signatures:
            if s.signature_id == signature_id:
                signature = s
                break

        if signature is None:
            return SignatureValidationResult(
                validation_id=f"validation_{uuid.uuid4().hex[:16]}",
                signature_id=signature_id,
                validation_status="invalid",
                signature_type_verified=SignatureType.SES,
                key_verified=KeyType.RSA_2048,
                certificate_chain_valid=False,
                validated_at=datetime.now(timezone.utc).isoformat(),
                validated_by=verified_by,
                failure_reasons=[f"Signature {signature_id} not found"],
            )

        # Validate signature
        failure_reasons = []
        validation_status = "valid"

        # Check verification state
        if signature.verification_state == SignatureVerificationState.INVALID:
            failure_reasons.append("Signature marked as invalid")
            validation_status = "invalid"
        elif signature.verification_state == SignatureVerificationState.EXPIRED:
            failure_reasons.append("Certificate expired")
            validation_status = "expired"
        elif signature.verification_state == SignatureVerificationState.REVOKED_KEY:
            failure_reasons.append("Signing key revoked")
            validation_status = "revoked"
        elif signature.verification_state == SignatureVerificationState.UNSIGNED:
            failure_reasons.append("Document not signed")
            validation_status = "invalid"

        # WQ-UNI-382: eIDAS 2.0 Art 26(d) document-byte integrity.
        # If caller supplies document_bytes, re-hash and compare against the
        # document_hash bound at sign-time. Mismatch => tamper detected.
        if document_bytes is not None:
            recomputed = hashlib.sha256(document_bytes).hexdigest()
            if signature.document_hash is None:
                failure_reasons.append(
                    "Art 26(d): signature has no document_hash; cannot verify "
                    "document integrity"
                )
                validation_status = "invalid"
            elif recomputed != signature.document_hash:
                failure_reasons.append(
                    "Art 26(d): document bytes do not match signed document_hash "
                    "(tampering detected)"
                )
                validation_status = "invalid"

        # WQ-UNI-2958: Art 34 inductive archival re-stamp chain walk.
        # Backward-compatible: when no chain is present for this signature_id
        # AND restamp_chain_id is None, skip entirely (pre-Art-34 records).
        chain = self._restamp_chains.get(signature.signature_id, [])
        if signature.restamp_chain_id is not None or chain:
            chain_failures = self._verify_restamp_chain(signature, chain)
            if chain_failures:
                failure_reasons.extend(chain_failures)
                if validation_status == "valid":
                    validation_status = "invalid"

        # WQ-UNI-383: Art 32(1)(a-d) pluggable chain validation.
        # Fail-closed in production_mode when no validator is injected.
        if self._chain_validator is None:
            certificate_chain_valid = False
            failure_reasons.append(
                "Art 32: no chain validator configured in production mode"
            )
            if validation_status == "valid":
                validation_status = "invalid"
        else:
            ocsp_request = OCSPRequest(
                certificate_serial=signature.certificate_serial,
                certificate_issuer=signature.certificate_issuer,
                expires_at=signature.expires_at,
            )
            try:
                chain_result = self._chain_validator.validate(ocsp_request)
            except ValidatorUnavailableError as exc:
                chain_result = ChainValidationResult(
                    status=ChainValidationStatus.VALIDATOR_UNAVAILABLE,
                    valid=False,
                    checked_at=datetime.now(timezone.utc).isoformat(),
                    validator_id=self._chain_validator.validator_id,
                    failure_reasons=[f"Validator unavailable: {exc}"],
                    issuer_verified=False,
                    not_expired=False,
                    not_revoked=False,
                    integrity_verified=False,
                )

            certificate_chain_valid = chain_result.valid
            if not certificate_chain_valid:
                failure_reasons.extend(
                    chain_result.failure_reasons
                    or [f"Certificate chain {chain_result.status.value}"]
                )
                status_map = {
                    ChainValidationStatus.EXPIRED: "expired",
                    ChainValidationStatus.REVOKED: "revoked",
                    ChainValidationStatus.UNTRUSTED_ISSUER: "invalid",
                    ChainValidationStatus.UNKNOWN: "invalid",
                    ChainValidationStatus.VALIDATOR_UNAVAILABLE: "invalid",
                }
                mapped = status_map.get(chain_result.status, "invalid")
                if validation_status == "valid":
                    validation_status = mapped

        return SignatureValidationResult(
            validation_id=f"validation_{uuid.uuid4().hex[:16]}",
            signature_id=signature_id,
            validation_status=validation_status,
            signature_type_verified=signature.signature_type,
            key_verified=signature.key_type,
            certificate_chain_valid=certificate_chain_valid,
            validated_at=datetime.now(timezone.utc).isoformat(),
            validated_by=verified_by,
            failure_reasons=failure_reasons,
        )

    def validate_non_repudiation(
        self,
        signature_id: str,
    ) -> NonRepudiationProof:
        """
        Validate non-repudiation for a signature.

        Args:
            signature_id: Signature to validate

        Returns:
            NonRepudiationProof with proof data
        """
        signatures = self._store.get_all()
        signature = None
        for s in signatures:
            if s.signature_id == signature_id:
                signature = s
                break

        if signature is None:
            return NonRepudiationProof(
                proof_id=f"proof_{uuid.uuid4().hex[:16]}",
                signature_id=signature_id,
                proof_type="none",
                proof_data={"error": "Signature not found"},
                generated_at=datetime.now(timezone.utc).isoformat(),
                generated_by="system",
                legally_binding=False,
            )

        # WQ-UNI-384: eIDAS 2.0 Art 42 — legally_binding predicate tightened.
        # A qualified signature type is necessary but NOT sufficient; the record
        # must also carry a timestamp_token (sign-time invariant re-asserted at
        # validate-time to cover records loaded from persistence).
        legally_binding = (
            signature.signature_type in QUALIFIED_SIGNATURE_TYPES
            and signature.timestamp_token is not None
        )

        # Generate proof data
        proof_data = {
            "signature_value": signature.signature_value,
            "signature_timestamp": signature.signature_timestamp,
            "certificate_serial": signature.certificate_serial,
            "certificate_issuer": signature.certificate_issuer,
            "signer_identity_id": signature.signer_identity_id,
            "deterministic_hash": signature.deterministic_hash,
        }

        proof = NonRepudiationProof(
            proof_id=f"proof_{uuid.uuid4().hex[:16]}",
            signature_id=signature_id,
            proof_type="cryptographic" if legally_binding else "standard",
            proof_data=proof_data,
            generated_at=datetime.now(timezone.utc).isoformat(),
            generated_by="signature_engine",
            legally_binding=legally_binding,
        )

        logger.info(
            "Generated non-repudiation proof for signature %s (legally_binding=%s)",
            signature_id, legally_binding
        )

        return proof

    def enforce_signature_requirement(
        self,
        document_or_action_id: str,
        required_signature_type: SignatureType,
        action_type: str,
    ) -> bool:
        """
        Check if a document/action has the required signature.

        Args:
            document_or_action_id: Document or action to check
            required_signature_type: Required signature type
            action_type: Type of action (for requirement matrix)

        Returns:
            True if properly signed with required signature type
        """
        signatures = self._store.get_by_document_id(document_or_action_id)

        if not signatures:
            logger.warning("No signatures found for document %s", document_or_action_id)
            return False

        # Get verified signatures
        verified = [
            s for s in signatures
            if s.verification_state == SignatureVerificationState.VERIFIED
        ]

        if not verified:
            logger.warning("No verified signatures for document %s", document_or_action_id)
            return False

        # Check signature type requirement
        signature_type_order = [
            SignatureType.SES,
            SignatureType.ADES,
            SignatureType.ADVANCED_SEAL,
            SignatureType.QES,
            SignatureType.QUALIFIED_SEAL,
        ]

        required_index = signature_type_order.index(required_signature_type)

        for sig in verified:
            sig_index = signature_type_order.index(sig.signature_type)
            if sig_index >= required_index:
                return True

        logger.warning(
            "Document %s does not meet required signature type %s",
            document_or_action_id, required_signature_type.value
        )

        return False

    def get_unsigned_actions(self) -> List[Dict[str, Any]]:
        """
        Get all actions without valid signatures.

        Returns:
            List of unsigned action dictionaries
        """
        return self._store.get_unsigned_actions()

    def generate_validation_report(self) -> SignatureValidationReport:
        """
        Generate signature validation report.

        Returns:
            SignatureValidationReport with validation statistics
        """
        report = self._store.generate_validation_report()

        logger.info(
            "Generated signature validation report: total=%d, compliance=%.2f",
            report.total_signatures, report.compliance_rate
        )

        return report

    def _validate_signature_inputs(
        self,
        signer_identity_id: str,
        signature_type: SignatureType,
        key_type: KeyType,
        hash_algorithm: HashAlgorithm,
        certificate_info: Dict[str, Any],
    ) -> List[str]:
        """Validate signature inputs. Returns list of errors."""
        errors = []

        if not signer_identity_id:
            errors.append("signer_identity_id is required")

        if signature_type not in SIGNATURE_TYPES:
            errors.append(f"Invalid signature_type: {signature_type}")

        if key_type not in KEY_TYPES:
            errors.append(f"Invalid key_type: {key_type}")

        if hash_algorithm not in HASH_ALGORITHMS:
            errors.append(f"Invalid hash_algorithm: {hash_algorithm}")

        if not certificate_info.get("serial"):
            errors.append("certificate serial is required")

        if not certificate_info.get("issuer"):
            errors.append("certificate issuer is required")

        return errors

    def _validate_signer_identity(
        self,
        signer_identity_id: str,
        signature_type: SignatureType,
    ) -> List[str]:
        """
        eIDAS 2.0 Art 26(a)(b) enforcement.

        Verify that the signer_identity_id resolves to a VERIFIED binding in
        the configured identity_store whose trust_level meets the floor for
        the requested signature_type.

        Returns an empty list when no identity_store is configured (backward
        compatible with callers that have not wired one yet), or when the
        signer identity satisfies the floor. Otherwise returns one or more
        failure reasons.
        """
        if self._identity_store is None:
            return []
        if not signer_identity_id:
            return []  # already reported by _validate_signature_inputs

        bindings = self._identity_store.get_by_identity_id(signer_identity_id)
        if not bindings:
            return [
                f"eIDAS Art 26(a): signer_identity_id '{signer_identity_id}' "
                f"not present in identity_store"
            ]

        verified = [b for b in bindings if b.verification_state == VerificationState.VERIFIED]
        if not verified:
            return [
                f"eIDAS Art 26(b): signer_identity_id '{signer_identity_id}' "
                f"has no VERIFIED binding"
            ]

        required = _MIN_TRUST_LEVEL_BY_SIGTYPE.get(
            signature_type.value, TrustLevel.LOA_LOW
        )
        required_idx = _TRUST_STRENGTH_ORDER.index(required)
        for binding in verified:
            if binding.trust_level in _TRUST_STRENGTH_ORDER:
                if _TRUST_STRENGTH_ORDER.index(binding.trust_level) >= required_idx:
                    return []

        return [
            f"eIDAS Art 26(b): signer_identity_id '{signer_identity_id}' "
            f"trust level below required {required.value} for "
            f"signature_type {signature_type.value}"
        ]

    def _generate_signature_value(
        self,
        document: Dict[str, Any],
        key_type: KeyType,
        hash_algorithm: HashAlgorithm,
        signer_identity_id: str,
    ) -> str:
        """Generate simulated signature value (deterministic for testing)."""
        hash_input = json.dumps({
            "document": document,
            "key_type": key_type.value,
            "hash_algorithm": hash_algorithm.value,
            "signer_identity_id": signer_identity_id,
        }, sort_keys=True)
        # In production, this would use actual cryptographic signing
        return hashlib.sha256(hash_input.encode()).hexdigest()[:128]

    def _compute_hash(self, record: SignatureRecord) -> str:
        """Compute deterministic hash for replay validation.

        WQ-UNI-384: timestamp_token and timestamp_authority are included so the
        qualified-timestamp is bound into the deterministic hash.
        WQ-UNI-382: document_hash is included so the integrity chain runs
        document -> document_hash -> timestamp_token -> deterministic_hash.
        WQ-UNI-385: qscd_sole_control_attested is included so tampering with
        the Art 26(c) attestation invalidates the deterministic hash.
        """
        hash_input = json.dumps({
            "document_or_action_id": record.document_or_action_id,
            "signature_type": record.signature_type.value,
            "key_type": record.key_type.value,
            "signer_identity_id": record.signer_identity_id,
            "signature_timestamp": record.signature_timestamp,
            "timestamp_token": record.timestamp_token,
            "timestamp_authority": record.timestamp_authority,
            "document_hash": record.document_hash,
            "qscd_sole_control_attested": record.qscd_sole_control_attested,
        }, sort_keys=True)
        return hashlib.sha256(hash_input.encode()).hexdigest()

    def _emit_signature_trace_event(self, record: SignatureRecord) -> None:
        """Emit trace event for signature."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="document_signed",
                actor="signature_engine",
                input_state={
                    "document_or_action_id": record.document_or_action_id,
                    "signer_identity_id": record.signer_identity_id,
                },
                output_state={
                    "signature_id": record.signature_id,
                    "signature_type": record.signature_type.value,
                    "deterministic_hash": record.deterministic_hash,
                },
                verdict="pass" if record.verification_state != SignatureVerificationState.INVALID else "fail",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)


    # ------------------------------------------------------------------
    # WQ-UNI-2958 — Art 34 long-term archival re-stamp
    # ------------------------------------------------------------------

    def restamp_signature(
        self,
        signature_id: str,
        operator_identity_id: str,
        operator_attestation: str,
        timestamp_provider: TimestampProvider,
    ) -> ReStampRecord:
        """
        Re-stamp a qualified signature before its current TSA cert expires
        (eIDAS 2.0 Art 34 long-term archival).

        Architect-fenced single-id API. No bulk variant is or will be
        exposed here; scripted fan-out must call this once per signature_id
        and supply a unique operator_attestation each time.

        Args:
            signature_id: The SignatureRecord to re-stamp (single id, no lists).
            operator_identity_id: VERIFIED identity (Art 26(c)-style echo);
                when identity_store is configured must resolve to trust_level
                >= LOA_SUBSTANTIAL.
            operator_attestation: Non-empty unique declaration; rejected if
                replayed within the rolling dedup window.
            timestamp_provider: Flows through WQ-UNI-2957's transport; no
                parallel retry path.

        Returns:
            Frozen ReStampRecord appended to the chain.

        Raises:
            SignatureError: signature missing, non-qualified, non-binding TSA,
                or operator sole-control check fails.
            DuplicateOperatorAttestation: operator_attestation replayed in
                the rolling window.
            TimestampProviderError: TSA call failed after 2957's retries.
        """
        if not operator_identity_id:
            raise SignatureError(
                "WQ-UNI-2958: operator_identity_id is required for re-stamp"
            )
        if not operator_attestation:
            raise SignatureError(
                "WQ-UNI-2958: operator_attestation is required for re-stamp"
            )
        if not timestamp_provider.legally_binding:
            raise SignatureError(
                "eIDAS Art 34: re-stamp requires a legally_binding TimestampProvider; "
                f"got authority_id={timestamp_provider.authority_id!r}"
            )

        # Rolling-window dedup — makes scripted replay visible.
        now = datetime.now(timezone.utc)
        window = self._operator_attestation_window_hours * 3600
        prior = self._operator_attestations.get(operator_attestation)
        if prior is not None and (now - prior).total_seconds() < window:
            raise DuplicateOperatorAttestation(
                f"operator_attestation replayed within "
                f"{self._operator_attestation_window_hours}h window"
            )

        # Locate the SignatureRecord being re-stamped.
        signature: Optional[SignatureRecord] = None
        for s in self._store.get_all():
            if s.signature_id == signature_id:
                signature = s
                break
        if signature is None:
            raise SignatureError(
                f"WQ-UNI-2958: signature_id {signature_id!r} not found"
            )

        # Art 34 scope: only qualified signature types.
        if signature.signature_type not in QUALIFIED_SIGNATURE_TYPES:
            raise SignatureError(
                f"eIDAS Art 34: re-stamp scope is QES / QUALIFIED_SEAL; got "
                f"{signature.signature_type.value}"
            )

        # Art 26(c)-style operator sole-control echo (only when store wired).
        op_failures = self._validate_signer_identity(
            operator_identity_id, signature.signature_type
        )
        if op_failures:
            raise SignatureError(
                f"WQ-UNI-2958: operator sole-control check failed: {op_failures[0]}"
            )

        # Determine prior token/authority — tail of the chain or the original.
        chain = self._restamp_chains.get(signature_id, [])
        if chain:
            tail = chain[-1]
            prior_token = tail.token
            prior_authority_id = tail.authority_id
            generation = tail.generation + 1
        else:
            prior_token = signature.timestamp_token or ""
            prior_authority_id = signature.timestamp_authority or ""
            generation = 1

        original_payload_hash = signature.document_hash or ""
        inductive_payload = hashlib.sha256(
            (prior_token + original_payload_hash).encode()
        ).hexdigest()

        # Perform the TSA call via whatever transport the caller supplied
        # (WQ-UNI-2957 owns the retry/queue path). On failure, propagate —
        # do NOT persist a partial ReStampRecord.
        ts_token = timestamp_provider.stamp(inductive_payload)

        restamp_record = ReStampRecord(
            restamp_id=f"rst_{uuid.uuid4().hex[:16]}",
            signature_id=signature_id,
            generation=generation,
            prior_token=prior_token,
            prior_authority_id=prior_authority_id,
            payload_hash=inductive_payload,
            token=ts_token.token,
            authority_id=ts_token.authority_id,
            algorithm=ts_token.algorithm,
            stamped_at=ts_token.stamped_at,
            operator_identity_id=operator_identity_id,
            operator_attestation=operator_attestation,
        )

        # Record acceptance — attestation-dedup + chain append + provider reg.
        self._operator_attestations[operator_attestation] = now
        self._restamp_chains.setdefault(signature_id, []).append(restamp_record)
        self._provider_registry[ts_token.authority_id] = timestamp_provider

        # Trace emission — advisory (PRISM/dashboards consume).
        if self._trace_emitter is not None:
            try:
                self._trace_emitter.emit(
                    event_type="restamp_applied",
                    actor="signature_engine",
                    input_state={
                        "signature_id": signature_id,
                        "generation": generation,
                    },
                    output_state={
                        "restamp_id": restamp_record.restamp_id,
                        "authority_id": restamp_record.authority_id,
                    },
                    verdict="pass",
                )
            except Exception as exc:
                logger.warning("restamp_applied trace emission failed: %s", exc)

        logger.info(
            "Art 34 re-stamp applied: signature_id=%s generation=%d authority=%s",
            signature_id, generation, restamp_record.authority_id,
        )

        return restamp_record

    def get_restamp_chain(self, signature_id: str) -> List[ReStampRecord]:
        """Return the ordered re-stamp chain for a signature (may be empty)."""
        return list(self._restamp_chains.get(signature_id, []))

    def list_restamp_due(self) -> List[ReStampDueEvent]:
        """
        Synchronous operator-poll API. No side effects, no writes. Returns
        a ReStampDueEvent for every tracked signature whose latest-generation
        cert is within the ReStampPolicy warn window.
        """
        events: List[ReStampDueEvent] = []
        for signature in self._store.get_all():
            expiry = self._signature_expiry_catalogue.get(signature.signature_id)
            chain = self._restamp_chains.get(signature.signature_id, [])
            event = self._restamp_policy.event_for(signature, chain, expiry)
            if event is not None:
                events.append(event)
                logger.info(
                    "ReStampDueEvent: signature_id=%s authority=%s expires_at=%s "
                    "days=%d",
                    event.signature_id,
                    event.current_authority_id,
                    event.current_cert_expires_at,
                    event.days_until_expiry,
                )
                if self._trace_emitter is not None:
                    try:
                        self._trace_emitter.emit(
                            event_type="restamp_due",
                            actor="signature_engine",
                            input_state={"signature_id": event.signature_id},
                            output_state={
                                "current_authority_id": event.current_authority_id,
                                "current_cert_expires_at": event.current_cert_expires_at,
                                "days_until_expiry": event.days_until_expiry,
                            },
                            verdict="advisory",
                        )
                    except Exception as exc:
                        logger.warning("restamp_due trace emission failed: %s", exc)
        return events

    def _verify_restamp_chain(
        self,
        signature: SignatureRecord,
        chain: List[ReStampRecord],
    ) -> List[str]:
        """
        Inductive chain walk with Art 34 temporal invariant.

        For each link:
          - payload_hash == sha256(prior_token || original_payload_hash)
          - link.stamped_at < prior_cert_expires_at (temporal monotonicity)
          - tsa_authority_history.was_qualified(link.authority_id, link.stamped_at)
          - provider_registry[link.authority_id].verify(link.token, link.payload_hash)
        """
        failures: List[str] = []

        history = self._tsa_authority_history
        registry = self._provider_registry

        original_payload_hash = signature.document_hash or ""

        # Anchor — original stamp. was_qualified historical check.
        anchor_authority = signature.timestamp_authority or ""
        anchor_stamped_at = signature.signature_timestamp
        if not history.was_qualified(anchor_authority, anchor_stamped_at):
            failures.append(
                f"Art 34: anchor TSA {anchor_authority} was not qualified at "
                f"{anchor_stamped_at}"
            )

        prev_token = signature.timestamp_token or ""
        prev_authority = anchor_authority
        prev_cert_expires_at = history.cert_expiry(anchor_authority, anchor_stamped_at)

        for link in chain:
            # 1a. inductive payload binding.
            expected = hashlib.sha256(
                (prev_token + original_payload_hash).encode()
            ).hexdigest()
            if link.payload_hash != expected:
                failures.append(
                    f"Art 34 gen {link.generation}: inductive payload binding broken"
                )
                break

            # 1b. temporal invariant — re-stamp taken before prior cert expiry.
            if prev_cert_expires_at is not None:
                try:
                    link_at = datetime.fromisoformat(
                        link.stamped_at.replace("Z", "+00:00")
                    )
                    prev_exp = datetime.fromisoformat(
                        prev_cert_expires_at.replace("Z", "+00:00")
                    )
                    if link_at >= prev_exp:
                        failures.append(
                            f"Art 34 gen {link.generation}: re-stamp taken after "
                            f"prior cert expiry ({prev_cert_expires_at}); "
                            f"chain broken"
                        )
                        break
                except ValueError:
                    failures.append(
                        f"Art 34 gen {link.generation}: unparsable timestamp"
                    )
                    break

            # 1c. historical qualified-TSA check at THIS link's stamp time.
            if not history.was_qualified(link.authority_id, link.stamped_at):
                failures.append(
                    f"Art 34 gen {link.generation}: TSA {link.authority_id} "
                    f"not qualified at {link.stamped_at}"
                )
                break

            # 1d. cryptographic verify.
            provider = registry.get(link.authority_id)
            if provider is None:
                failures.append(
                    f"Art 34 gen {link.generation}: TSA {link.authority_id} "
                    f"not in provider_registry"
                )
                break
            if not provider.verify(link.token, link.payload_hash):
                failures.append(
                    f"Art 34 gen {link.generation}: token verify failed"
                )
                break

            prev_token = link.token
            prev_authority = link.authority_id
            prev_cert_expires_at = history.cert_expiry(
                prev_authority, link.stamped_at
            )

        return failures


# ---------------------------------------------------------------------------
# Module-level convenience
# ---------------------------------------------------------------------------

def get_qualified_signature_engine(
    trace_emitter: Optional[TraceEmitter] = None,
    identity_store: Optional[IdentityStore] = None,
    chain_validator: Optional[CertificateChainValidator] = None,
    production_mode: bool = False,
    timestamp_provider: Optional[TimestampProvider] = None,
) -> QualifiedSignatureEngine:
    """Get a QualifiedSignatureEngine instance with optional dependencies."""
    return QualifiedSignatureEngine(
        trace_emitter=trace_emitter,
        identity_store=identity_store,
        chain_validator=chain_validator,
        production_mode=production_mode,
        timestamp_provider=timestamp_provider,
    )
