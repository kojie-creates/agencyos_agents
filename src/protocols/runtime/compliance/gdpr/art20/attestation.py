"""
GDPR Art 20 Portability Attestation — WQ-UNI-401.

HMAC-SHA256 signed attestation embedded in export metadata.

Attestation covers:
  - request_id
  - subject_pseudonym
  - data_scope (categories included/excluded, record counts)
  - legal_basis_verification (Art 20(1) conditions)
  - export_format
  - schema_version
  - export_digest (SHA-256 of export file)
  - verification_method
  - controller_identity
  - attestation_timestamp

Supervisory authority verification method:
  1. Extract signature from export metadata
  2. Recompute HMAC over attested fields using controller's verification key
  3. Compare recomputed value against stored signature

Regulatory basis: GDPR Art 20(1)-(3)
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.gdpr.art20.schema import (
    ControllerIdentity,
    DataScope,
    ExportFormat,
    LegalBasisVerification,
    PortabilityAttestation,
    VerificationMethod,
)


class HMACVerificationError(ValueError):
    """Raised when HMAC signature verification fails."""
    pass


# ---------------------------------------------------------------------------
# Attestation Builder
# ---------------------------------------------------------------------------

class PortabilityAttestationBuilder:
    """
    Builds and verifies HMAC-SHA256 signed PortabilityAttestation records.

    Usage::

        builder = PortabilityAttestationBuilder(attestation_key="secret-key")

        attestation = builder.build(
            request_id=uuid.uuid4(),
            subject_pseudonym="subject_abc",
            data_scope=DataScope(...),
            legal_basis_verification=LegalBasisVerification(...),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="sha256_abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=ControllerIdentity(...),
        )

        # Verify attestation
        assert builder.verify(attestation) is True
    """

    def __init__(self, attestation_key: str) -> None:
        """
        Initialize the attestation builder.

        Parameters
        ----------
        attestation_key: Secret key for HMAC signing. Must be kept secure.
        """
        self._attestation_key = attestation_key

    def build(
        self,
        request_id: uuid.UUID,
        subject_pseudonym: str,
        data_scope: DataScope,
        legal_basis_verification: LegalBasisVerification,
        export_format: ExportFormat,
        schema_version: str,
        export_digest: str,
        verification_method: VerificationMethod,
        controller_identity: ControllerIdentity,
    ) -> PortabilityAttestation:
        """
        Build a signed PortabilityAttestation.

        Parameters
        ----------
        request_id: The portability request this attestation is for.
        subject_pseudonym: Pseudonymized subject identifier.
        data_scope: Summary of included/excluded data.
        legal_basis_verification: Art 20(1) conditions verification.
        export_format: Format of the exported data.
        schema_version: EVF schema version.
        export_digest: SHA-256 digest of export file.
        verification_method: How subject identity was verified.
        controller_identity: Controller information.

        Returns
        -------
        PortabilityAttestation with HMAC signature.
        """
        now = datetime.now(timezone.utc)
        attestation_id = uuid.uuid4()

        # Build the attestation first (without signature)
        attestation = PortabilityAttestation(
            attestation_id=attestation_id,
            request_id=request_id,
            subject_pseudonym=subject_pseudonym,
            data_scope=data_scope,
            legal_basis_verification=legal_basis_verification,
            export_format=export_format,
            schema_version=schema_version,
            export_digest=export_digest,
            verification_method=verification_method,
            controller_identity=controller_identity,
            attestation_timestamp=now,
            signature="",  # Will be set below
            embedded_in="json_export" if export_format == ExportFormat.JSON else "xml_export",
        )

        # Compute HMAC signature over the attested fields
        signature = self._compute_signature(attestation)

        # Return attestation with signature
        return PortabilityAttestation(
            attestation_id=attestation_id,
            request_id=request_id,
            subject_pseudonym=subject_pseudonym,
            data_scope=data_scope,
            legal_basis_verification=legal_basis_verification,
            export_format=export_format,
            schema_version=schema_version,
            export_digest=export_digest,
            verification_method=verification_method,
            controller_identity=controller_identity,
            attestation_timestamp=now,
            signature=signature,
            embedded_in="json_export" if export_format == ExportFormat.JSON else "xml_export",
        )

    def _compute_signature(self, attestation: PortabilityAttestation) -> str:
        """
        Compute HMAC-SHA256 signature over attestation fields.

        The signature covers these fields in order:
          1. request_id
          2. subject_pseudonym
          3. export_digest
          4. data_scope (serialized)
          5. legal_basis_verification (serialized)
          6. export_format
          7. schema_version
          8. verification_method
          9. attestation_timestamp

        Parameters
        ----------
        attestation: The attestation to sign (signature field should be empty).

        Returns
        -------
        Base64-encoded HMAC-SHA256 signature.
        """
        # Build canonical string to sign
        parts = [
            str(attestation.request_id),
            attestation.subject_pseudonym,
            attestation.export_digest,
            json_canonicalize(attestation.data_scope.to_dict()),
            json_canonicalize(attestation.legal_basis_verification.to_dict()),
            attestation.export_format.value,
            attestation.schema_version,
            attestation.verification_method.value,
            attestation.attestation_timestamp.isoformat(),
        ]

        canonical_string = "|".join(parts)

        # Compute HMAC-SHA256
        signature_bytes = hmac.new(
            self._attestation_key.encode("utf-8"),
            canonical_string.encode("utf-8"),
            hashlib.sha256,
        ).digest()

        # Encode as base64
        return base64.b64encode(signature_bytes).decode("utf-8")

    def verify(self, attestation: PortabilityAttestation) -> bool:
        """
        Verify an attestation's HMAC signature.

        Parameters
        ----------
        attestation: The attestation to verify.

        Returns
        -------
        True if signature is valid, False otherwise.
        """
        try:
            # Recompute signature with same fields
            expected_signature = self._compute_signature(attestation)

            # Compare in constant time
            return hmac.compare_digest(expected_signature, attestation.signature)
        except (KeyError, ValueError, TypeError):
            return False


def json_canonicalize(data: dict) -> str:
    """
    Create a canonical JSON string for HMAC signing.

    Parameters
    ----------
    data: Dictionary to canonicalize.

    Returns
    -------
    Canonical JSON string (sorted keys, no extra whitespace).
    """
    import json
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)
