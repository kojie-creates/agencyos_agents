"""
WQ-UNI-386 — eIDAS 2.0 Art 33 qualified validation-service façade.

Thin composition over QualifiedSignatureEngine primitives + injected
CertificateChainValidator. Does NOT add validation semantics; names and
exposes an Art-33-shaped surface over existing behaviour.

Design constraints (architect_design, WQ-UNI-386):
    - New module; NOT a method on QualifiedSignatureEngine.
    - New dataclass QualifiedValidationReport (distinct from the fleet-level
      schema.SignatureValidationReport).
    - Collect-all semantics: verify_signature, chain_validator.validate, and
      validate_non_repudiation all run; failures accumulate in failure_reasons.
    - ValidatorUnavailableError is caught and surfaces as
      certificate_status="unavailable"; it is NOT re-raised.
    - Unknown signature_id raises ValueError (domain precondition).

Explicit out-of-scope fences:
    - No self-signing of the report (recursive Art 33; deferred).
    - No HTTP / remote surface.
    - No EU Trust List (LOTL) integration.
    - No persistence of reports.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

from .signature_engine import QualifiedSignatureEngine
from .signature_schema import SignatureVerificationState
from .signature_validator import (
    CertificateChainValidator,
    ChainValidationStatus,
    ValidatorUnavailableError,
)


_CERTIFICATE_STATUS_NOT_CHECKED = "not_checked"
_CERTIFICATE_STATUS_UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class QualifiedValidationReport:
    """Per-signature Art 33 qualified validation report.

    Distinct from src.protocols.runtime.governance.signature_schema.SignatureValidationReport
    (a fleet-compliance summary). Do not conflate.

    Fields:
        report_id: Unique id for this validation report.
        signature_id: Signature under validation.
        qualified_signature_valid: Aggregate Art 33 verdict (crypto VERIFIED
            AND (no chain_validator OR chain VALID) AND legally_binding AND
            timestamp_verified).
        certificate_status: ChainValidationStatus.value when a validator ran,
            "not_checked" when none supplied, "unavailable" when the validator
            raised ValidatorUnavailableError.
        signer_identity: signer_identity_id from the SignatureRecord.
        timestamp_verified: True iff the record carries a non-empty
            timestamp_token (re-asserts sign-time Art 42 invariant).
        non_repudiation_binding: NonRepudiationProof.legally_binding.
        validation_state: SignatureValidationResult.validation_status value.
        failure_reasons: Aggregate of per-stage failure reasons.
        report_signed_at: ISO8601 timestamp at which the report was assembled.
        report_digest: SHA-256 hex digest over canonical JSON of the report
            body (excluding report_signature).
        report_signature: Optional self-signature; always None in this ticket
            (recursive Art 33 self-signing deferred).
    """

    report_id: str
    signature_id: str
    qualified_signature_valid: bool
    certificate_status: str
    signer_identity: str
    timestamp_verified: bool
    non_repudiation_binding: bool
    validation_state: str
    failure_reasons: List[str]
    report_signed_at: str
    report_digest: str
    report_signature: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "signature_id": self.signature_id,
            "qualified_signature_valid": self.qualified_signature_valid,
            "certificate_status": self.certificate_status,
            "signer_identity": self.signer_identity,
            "timestamp_verified": self.timestamp_verified,
            "non_repudiation_binding": self.non_repudiation_binding,
            "validation_state": self.validation_state,
            "failure_reasons": list(self.failure_reasons),
            "report_signed_at": self.report_signed_at,
            "report_digest": self.report_digest,
            "report_signature": self.report_signature,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "QualifiedValidationReport":
        return cls(
            report_id=data["report_id"],
            signature_id=data["signature_id"],
            qualified_signature_valid=data["qualified_signature_valid"],
            certificate_status=data["certificate_status"],
            signer_identity=data["signer_identity"],
            timestamp_verified=data["timestamp_verified"],
            non_repudiation_binding=data["non_repudiation_binding"],
            validation_state=data["validation_state"],
            failure_reasons=list(data.get("failure_reasons", [])),
            report_signed_at=data["report_signed_at"],
            report_digest=data["report_digest"],
            report_signature=data.get("report_signature"),
        )


def _canonical_report_body(
    *,
    report_id: str,
    signature_id: str,
    qualified_signature_valid: bool,
    certificate_status: str,
    signer_identity: str,
    timestamp_verified: bool,
    non_repudiation_binding: bool,
    validation_state: str,
    failure_reasons: List[str],
    report_signed_at: str,
) -> str:
    """Canonical JSON encoding of the report body (excludes digest + signature)."""
    return json.dumps(
        {
            "report_id": report_id,
            "signature_id": signature_id,
            "qualified_signature_valid": qualified_signature_valid,
            "certificate_status": certificate_status,
            "signer_identity": signer_identity,
            "timestamp_verified": timestamp_verified,
            "non_repudiation_binding": non_repudiation_binding,
            "validation_state": validation_state,
            "failure_reasons": list(failure_reasons),
            "report_signed_at": report_signed_at,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


class QualifiedValidationService:
    """Art 33 qualified validation service façade.

    Composes QualifiedSignatureEngine primitives with an optional injected
    CertificateChainValidator. Stateless; safe to reuse.
    """

    def __init__(
        self,
        engine: QualifiedSignatureEngine,
        default_chain_validator: Optional[CertificateChainValidator] = None,
    ) -> None:
        self._engine = engine
        self._default_chain_validator = default_chain_validator

    def validate_qualified_signature(
        self,
        signature_id: str,
        verified_by: str,
        document_bytes: Optional[bytes] = None,
        chain_validator: Optional[CertificateChainValidator] = None,
    ) -> QualifiedValidationReport:
        """Run the Art 33 composite validation.

        Raises:
            ValueError: if ``signature_id`` is unknown to the engine's store.
                This is a domain precondition, not a validation failure.
        """
        # Domain precondition — locate the signature record up-front so we can
        # surface signer_identity and so unknown ids raise rather than producing
        # a phantom report.
        record = self._lookup_record(signature_id)

        # Resolve which chain_validator (if any) to run.
        effective_validator = (
            chain_validator
            if chain_validator is not None
            else self._default_chain_validator
        )

        failure_reasons: List[str] = []

        # (a) Cryptographic + Art 26(d) document-integrity verification.
        validation_result = self._engine.verify_signature(
            signature_id=signature_id,
            verified_by=verified_by,
            document_bytes=document_bytes,
        )
        crypto_verified = (
            validation_result.validation_status == "valid"
            or record.verification_state == SignatureVerificationState.VERIFIED
        )
        # verify_signature does not mutate the stored state; the aggregate
        # verdict relies on the returned validation_status being "valid".
        if validation_result.validation_status != "valid":
            failure_reasons.extend(
                validation_result.failure_reasons
                or [f"verify_signature status={validation_result.validation_status}"]
            )

        # (b) Pluggable Art 32 chain validation.
        certificate_status: str
        chain_valid_for_aggregate: bool
        if effective_validator is None:
            certificate_status = _CERTIFICATE_STATUS_NOT_CHECKED
            # No injected validator => do not gate aggregate on chain status.
            chain_valid_for_aggregate = True
        else:
            from .signature_validator import OCSPRequest  # local import to keep public surface minimal

            request = OCSPRequest(
                certificate_serial=record.certificate_serial,
                certificate_issuer=record.certificate_issuer,
                expires_at=record.expires_at,
            )
            try:
                chain_result = effective_validator.validate(request)
            except ValidatorUnavailableError as exc:
                certificate_status = _CERTIFICATE_STATUS_UNAVAILABLE
                chain_valid_for_aggregate = False
                failure_reasons.append(
                    f"Art 32: chain validator unavailable: {exc}"
                )
            else:
                certificate_status = chain_result.status.value
                chain_valid_for_aggregate = (
                    chain_result.status == ChainValidationStatus.VALID
                )
                if not chain_result.valid:
                    if chain_result.failure_reasons:
                        failure_reasons.extend(chain_result.failure_reasons)
                    else:
                        failure_reasons.append(
                            f"Art 32: chain status={chain_result.status.value}"
                        )

        # (c) Non-repudiation / legally_binding predicate (Art 42-tightened).
        proof = self._engine.validate_non_repudiation(signature_id=signature_id)
        non_repudiation_binding = bool(proof.legally_binding)
        if not non_repudiation_binding:
            failure_reasons.append(
                "Art 33: non-repudiation proof not legally_binding "
                "(signature is not QES/QUALIFIED_SEAL or lacks qualified timestamp)"
            )

        # timestamp_verified surfaces the sign-time Art 42 invariant at
        # validate-time. Use the record field directly so persistence round-trips
        # are reflected faithfully.
        timestamp_verified = record.timestamp_token is not None and record.timestamp_token != ""
        if not timestamp_verified:
            failure_reasons.append(
                "Art 42: signature record carries no qualified timestamp token"
            )

        # (d) Aggregate Art 33 verdict.
        qualified_signature_valid = bool(
            crypto_verified
            and chain_valid_for_aggregate
            and non_repudiation_binding
            and timestamp_verified
            and validation_result.validation_status == "valid"
        )

        report_id = f"qvr_{uuid.uuid4().hex[:16]}"
        report_signed_at = datetime.now(timezone.utc).isoformat()
        body = _canonical_report_body(
            report_id=report_id,
            signature_id=signature_id,
            qualified_signature_valid=qualified_signature_valid,
            certificate_status=certificate_status,
            signer_identity=record.signer_identity_id,
            timestamp_verified=timestamp_verified,
            non_repudiation_binding=non_repudiation_binding,
            validation_state=validation_result.validation_status,
            failure_reasons=failure_reasons,
            report_signed_at=report_signed_at,
        )
        report_digest = hashlib.sha256(body.encode("utf-8")).hexdigest()

        return QualifiedValidationReport(
            report_id=report_id,
            signature_id=signature_id,
            qualified_signature_valid=qualified_signature_valid,
            certificate_status=certificate_status,
            signer_identity=record.signer_identity_id,
            timestamp_verified=timestamp_verified,
            non_repudiation_binding=non_repudiation_binding,
            validation_state=validation_result.validation_status,
            failure_reasons=failure_reasons,
            report_signed_at=report_signed_at,
            report_digest=report_digest,
            report_signature=None,
        )

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    def _lookup_record(self, signature_id: str):
        """Locate the SignatureRecord or raise ValueError.

        The engine's store is the single source of truth. We read via the
        same ``get_all`` surface verify_signature uses so that the façade does
        not depend on the private attribute layout of QualifiedSignatureEngine.
        """
        store = getattr(self._engine, "_store", None)
        if store is None:
            raise ValueError(
                f"signature_id '{signature_id}' cannot be resolved: "
                "engine has no attached store"
            )
        for rec in store.get_all():
            if rec.signature_id == signature_id:
                return rec
        raise ValueError(f"signature_id '{signature_id}' not found in store")


__all__ = [
    "QualifiedValidationService",
    "QualifiedValidationReport",
]
