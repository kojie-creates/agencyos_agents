"""
runtime/certification/signer.py — WQ-274.

Export signing and offline verification using Ed25519.

Dependencies:
    cryptography >= 2.6   (Ed25519PrivateKey, Ed25519PublicKey)

The private key is never stored in memory beyond the scope of sign_export().
Verification requires only the public key embedded in ExportManifest.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from src.protocols.runtime.certification.schema import CertificationError, CertifiedRecord, ExportManifest

_log = logging.getLogger(__name__)


def _root_hash(records: List[CertifiedRecord]) -> str:
    """
    Compute SHA-256 of the concatenated record_hashes in chain_position order.
    """
    sorted_records = sorted(records, key=lambda r: r.chain_position)
    combined = "".join(r.record_hash for r in sorted_records)
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


class ExportSigner:
    """
    Signs and verifies export manifests using Ed25519 asymmetric keys.

    All methods are stateless class-level operations exposed as instance methods
    to allow future constructor injection of key discovery strategies.
    """

    def sign_export(
        self,
        records: List[CertifiedRecord],
        private_key_path: Path,
    ) -> ExportManifest:
        """
        Produce a signed ExportManifest covering the given records.

        Args:
            records:          CertifiedRecord list (may be unsorted; will be sorted).
            private_key_path: Path to a PEM-encoded Ed25519 private key file.

        Returns:
            ExportManifest with signature and embedded public key PEM.

        Raises:
            CertificationError: if the key cannot be loaded or signing fails.
        """
        try:
            from cryptography.hazmat.primitives.serialization import (
                Encoding,
                PublicFormat,
                load_pem_private_key,
            )
        except ImportError as exc:  # pragma: no cover — cryptography is a hard dep
            raise CertificationError(
                "cryptography library is required for export signing"
            ) from exc

        try:
            pem_bytes = Path(private_key_path).read_bytes()
            private_key = load_pem_private_key(pem_bytes, password=None)
        except Exception as exc:
            raise CertificationError(
                f"ExportSigner: failed to load private key from {private_key_path}"
            ) from exc

        rh = _root_hash(records)

        try:
            raw_sig = private_key.sign(rh.encode("utf-8"))
            sig_b64 = base64.b64encode(raw_sig).decode("ascii")
            pub_pem = private_key.public_key().public_bytes(
                Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
            ).decode("ascii")
        except Exception as exc:  # pragma: no cover — defensive; Ed25519 sign on valid key is infallible
            raise CertificationError(
                "ExportSigner: signing operation failed"
            ) from exc

        return ExportManifest(
            export_id=str(uuid.uuid4()),
            exported_at=datetime.now(timezone.utc).isoformat(),
            record_count=len(records),
            root_hash=rh,
            signature=sig_b64,
            public_key_pem=pub_pem,
        )

    def verify_export(self, manifest: ExportManifest) -> bool:
        """
        Verify the signature on an ExportManifest using the embedded public key.

        No private key is required.

        Args:
            manifest: ExportManifest produced by sign_export().

        Returns:
            True if the signature is valid; False otherwise.
        """
        if manifest.signature is None or manifest.public_key_pem is None:
            _log.warning("ExportSigner.verify_export: manifest is unsigned")
            return False

        try:
            from cryptography.hazmat.primitives.serialization import load_pem_public_key
            from cryptography.exceptions import InvalidSignature
        except ImportError:
            _log.exception("ExportSigner.verify_export: cryptography library missing")
            return False

        try:
            pub_key = load_pem_public_key(manifest.public_key_pem.encode("ascii"))
            raw_sig = base64.b64decode(manifest.signature)
            pub_key.verify(raw_sig, manifest.root_hash.encode("utf-8"))
            return True
        except Exception:
            _log.warning(
                "ExportSigner.verify_export: signature verification failed for export_id=%s",
                manifest.export_id,
            )
            return False
