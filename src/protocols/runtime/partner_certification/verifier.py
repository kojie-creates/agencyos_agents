"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Credential Verifier.

Verifies credential status and cryptographic signature.

Supports both online verification (via store) and offline verification
(using only the embedded public key and signature per REQ-WQ-UNI-493-009).

Liability boundary (REQ-WQ-UNI-493-014):
    - OBEXGATE is liable for verification accuracy.
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.partner_certification.exceptions import NotFoundError, VerificationError
from src.protocols.runtime.partner_certification.schema import Credential, VerificationResult
from src.protocols.runtime.partner_certification.signing import PartnerCredentialSigner
from src.protocols.runtime.partner_certification.store import CertificationStore


class CredentialVerifier:
    """Verifies partner credentials.

    Supports:
        - Full verification: cryptographic signature + current status
        - Offline verification: signature only, using embedded public key
    """

    def __init__(self, store: CertificationStore) -> None:
        self._store = store

    def verify_credential(self, credential_id: str) -> VerificationResult:
        """Verify a credential by ID.

        Checks:
            1. Credential exists in store.
            2. Cryptographic signature is valid.
            3. Status: active, expired, or revoked (REQ-WQ-UNI-493-015).

        Args:
            credential_id: The credential to verify.

        Returns:
            VerificationResult with status and signature validity.

        Raises:
            VerificationError: If the credential is not found.
        """
        try:
            credential = self._store.get_credential(credential_id)
        except NotFoundError:
            raise VerificationError(f"Credential not found: {credential_id}")

        return self._verify(credential)

    def _verify(self, credential: Credential) -> VerificationResult:
        """Internal verification logic."""
        signature_valid = PartnerCredentialSigner.verify_signature(credential)

        now = datetime.now(timezone.utc).isoformat()

        if not credential.valid:
            status = "revoked"
        elif credential.expires_at < now:
            status = "expired"
        else:
            status = "active"

        return VerificationResult(
            valid=credential.valid and signature_valid,
            credential_id=credential.credential_id,
            tier_code=credential.tier_code,
            partner_name=credential.partner_name,
            issued_at=credential.issued_at,
            expires_at=credential.expires_at,
            signature_valid=signature_valid,
            status=status,
        )

    @staticmethod
    def verify_offline(
        credential_hash: str,
        signature: str,
        public_key_pem: str,
    ) -> bool:
        """Verify a credential offline using only embedded data.

        No store access is required. Verification uses the embedded
        public key and signature to cryptographically verify the
        credential hash (REQ-WQ-UNI-493-009).

        Args:
            credential_hash: SHA-256 hex digest of canonical credential data.
            signature: Base64-encoded Ed25519 signature.
            public_key_pem: PEM-encoded Ed25519 public key.

        Returns:
            True if the signature is cryptographically valid.
        """
        return PartnerCredentialSigner.verify_offline(
            credential_hash, signature, public_key_pem
        )
