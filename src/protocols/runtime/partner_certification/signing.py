"""
WQ-UNI-493 — OBEXGATE Referral Partner Certification Programme: Signing.

Ed25519 signing and verification for partner credentials.

Uses a dedicated partner credential Ed25519 key pair (separate from the
evidence chain key in runtime/certification/signer.py per ADR-003).

Dependencies:
    cryptography >= 2.6   (Ed25519PrivateKey, Ed25519PublicKey)
"""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from datetime import datetime, timezone

from src.protocols.runtime.partner_certification.exceptions import SigningError
from src.protocols.runtime.partner_certification.schema import Credential, Partner, PartnerCertification


class PartnerCredentialSigner:
    """Signs and verifies partner credentials using Ed25519.

    Uses a dedicated partner credential key pair, separate from the
    evidence chain key (REQ-WQ-UNI-493-008).

    The signing key is loaded on each call and never stored in memory
    beyond the scope of the signing operation.
    """

    SIGNING_KEY_ID = "partner-credential-key-v1"

    @staticmethod
    def _canonical_bytes(
        credential_id: str,
        cert_id: str,
        partner_id: str,
        tier_code: str,
        partner_name: str,
        issued_at: str,
        expires_at: str,
        valid: bool,
    ) -> bytes:
        """Build canonical bytes of credential data for hashing and signing.

        Uses sorted keys for deterministic output.
        """
        data = {
            "credential_id": credential_id,
            "cert_id": cert_id,
            "partner_id": partner_id,
            "tier_code": tier_code,
            "partner_name": partner_name,
            "issued_at": issued_at,
            "expires_at": expires_at,
            "valid": valid,
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def sign_credential(
        self,
        certification: PartnerCertification,
        partner: Partner,
        private_key_pem: str,
    ) -> Credential:
        """Create a signed Credential from a PartnerCertification and Partner.

        Args:
            certification: The PartnerCertification to create a credential for.
            partner: The Partner who holds the certification.
            private_key_pem: PEM-encoded Ed25519 private key string.

        Returns:
            A new Credential with signature and embedded public key.

        Raises:
            SigningError: If key loading or signing fails.
        """
        try:
            from cryptography.hazmat.primitives.serialization import (
                Encoding,
                PublicFormat,
                load_pem_private_key,
            )
        except ImportError as exc:  # pragma: no cover — cryptography always installed
            raise SigningError(
                "cryptography library is required for credential signing"
            ) from exc

        try:
            private_key = load_pem_private_key(private_key_pem.encode("utf-8"), password=None)
        except Exception as exc:
            raise SigningError(
                "PartnerCredentialSigner: failed to load private key"
            ) from exc

        credential_id = str(uuid.uuid4())

        canonical = self._canonical_bytes(
            credential_id=credential_id,
            cert_id=certification.cert_id,
            partner_id=certification.partner_id,
            tier_code=certification.tier_code,
            partner_name=partner.name,
            issued_at=certification.issued_at,
            expires_at=certification.expires_at,
            valid=certification.valid,
        )

        credential_hash = hashlib.sha256(canonical).hexdigest()

        try:
            # Sign the SHA-256 hash bytes (not the raw canonical data),
            # so offline verification only needs credential_hash + signature.
            hash_bytes = credential_hash.encode("utf-8")
            raw_sig = private_key.sign(hash_bytes)
            signature = base64.b64encode(raw_sig).decode("ascii")
            pub_pem = private_key.public_key().public_bytes(
                Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
            ).decode("ascii")
        except Exception as exc:  # pragma: no cover — valid Ed25519 key never raises here
            raise SigningError(
                "PartnerCredentialSigner: signing operation failed"
            ) from exc

        return Credential(
            credential_id=credential_id,
            cert_id=certification.cert_id,
            partner_id=certification.partner_id,
            tier_code=certification.tier_code,
            partner_name=partner.name,
            issued_at=certification.issued_at,
            expires_at=certification.expires_at,
            valid=certification.valid,
            credential_hash=credential_hash,
            signature=signature,
            signing_key_id=self.SIGNING_KEY_ID,
            public_key_pem=pub_pem,
        )

    @staticmethod
    def verify_signature(credential: Credential) -> bool:
        """Verify the Ed25519 signature on a Credential using its embedded public key.

        Args:
            credential: The credential to verify.

        Returns:
            True if the signature is cryptographically valid, False otherwise.
        """
        try:
            from cryptography.hazmat.primitives.serialization import load_pem_public_key
        except ImportError:  # pragma: no cover — cryptography always installed
            return False

        try:
            pub_key = load_pem_public_key(credential.public_key_pem.encode("ascii"))

            # Rebuild the canonical bytes that were signed
            canonical = PartnerCredentialSigner._canonical_bytes(
                credential_id=credential.credential_id,
                cert_id=credential.cert_id,
                partner_id=credential.partner_id,
                tier_code=credential.tier_code,
                partner_name=credential.partner_name,
                issued_at=credential.issued_at,
                expires_at=credential.expires_at,
                valid=credential.valid,
            )

            raw_sig = base64.b64decode(credential.signature)
            pub_key.verify(raw_sig, hashlib.sha256(canonical).hexdigest().encode("utf-8"))
            return True
        except Exception:
            return False

    @staticmethod
    def verify_offline(
        credential_hash: str,
        signature: str,
        public_key_pem: str,
    ) -> bool:
        """Verify an Ed25519 signature offline using the embedded public key.

        This enables offline verification without requiring access to the
        full credential record (REQ-WQ-UNI-493-009).

        Args:
            credential_hash: SHA-256 hex digest that was signed.
            signature: Base64-encoded Ed25519 signature.
            public_key_pem: PEM-encoded Ed25519 public key.

        Returns:
            True if the signature is valid, False otherwise.
        """
        try:
            from cryptography.hazmat.primitives.serialization import load_pem_public_key
        except ImportError:  # pragma: no cover — cryptography always installed
            return False

        try:
            pub_key = load_pem_public_key(public_key_pem.encode("ascii"))
            raw_sig = base64.b64decode(signature)
            pub_key.verify(raw_sig, credential_hash.encode("utf-8"))
            return True
        except Exception:
            return False
