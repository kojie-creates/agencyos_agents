"""
test_signer.py — WQ-3544: Unit tests for runtime.certification.signer.

Covers: ExportSigner sign_export + verify_export round-trip,
        unsigned manifest, tampered root_hash, missing key file,
        missing cryptography library (graceful degradation).
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest import mock

import pytest

from src.protocols.runtime.certification.hash_chain import _sha256, _canonical_json
from src.protocols.runtime.certification.schema import (
    GENESIS_HASH,
    CertificationError,
    CertifiedRecord,
    ExportManifest,
)
from src.protocols.runtime.certification.signer import ExportSigner


def _make_certified_record(
    record_id: str,
    chain_position: int,
    previous_hash: str,
) -> CertifiedRecord:
    from datetime import datetime, timezone

    record_dict = {"event_id": record_id, "type": "test"}
    rec_hash = _sha256(_canonical_json(record_dict))
    link = _sha256(previous_hash + rec_hash)
    return CertifiedRecord(
        record_id=record_id,
        record_hash=rec_hash,
        previous_hash=previous_hash,
        link_hash=link,
        chain_position=chain_position,
        certified_at=datetime.now(timezone.utc).isoformat(),
    )


def _generate_temp_keypair() -> tuple[Path, Path]:
    """Generate a temporary Ed25519 key pair. Returns (priv_path, pub_path)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        NoEncryption,
        PrivateFormat,
        PublicFormat,
    )

    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    priv_pem = private_key.private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
    )
    pub_pem = public_key.public_bytes(
        Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
    )

    # Write to temp files
    import tempfile as tmp_mod
    priv_path = Path(tmp_mod.mkdtemp()) / "test_key.pem"
    pub_path = priv_path.with_name("test_key.pub.pem")
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)
    return priv_path, pub_path


class TestExportSignerRoundTrip:
    def test_sign_and_verify_round_trip(self):
        priv_path, _ = _generate_temp_keypair()
        signer = ExportSigner()

        r1 = _make_certified_record("evt-1", 0, GENESIS_HASH)
        r2 = _make_certified_record("evt-2", 1, r1.link_hash)

        manifest = signer.sign_export([r1, r2], priv_path)
        assert manifest.signature is not None
        assert manifest.public_key_pem is not None
        assert manifest.record_count == 2

        assert signer.verify_export(manifest) is True

    def test_sign_with_missing_key_file_raises(self):
        signer = ExportSigner()
        missing_path = Path("/nonexistent/key.pem")
        r1 = _make_certified_record("evt-1", 0, GENESIS_HASH)

        with pytest.raises(CertificationError, match="failed to load"):
            signer.sign_export([r1], missing_path)


class TestExportSignerVerify:
    def test_unsigned_manifest_returns_false(self):
        signer = ExportSigner()
        manifest = ExportManifest(
            export_id="uid",
            exported_at="2026-05-21T00:00:00Z",
            record_count=0,
            root_hash="a" * 64,
            signature=None,
            public_key_pem=None,
        )
        assert signer.verify_export(manifest) is False

    def test_tampered_root_hash_returns_false(self):
        priv_path, _ = _generate_temp_keypair()
        signer = ExportSigner()
        r1 = _make_certified_record("evt-1", 0, GENESIS_HASH)

        manifest = signer.sign_export([r1], priv_path)
        # Tamper the root_hash
        tampered = ExportManifest(
            export_id=manifest.export_id,
            exported_at=manifest.exported_at,
            record_count=manifest.record_count,
            root_hash="b" * 64,  # wrong
            signature=manifest.signature,
            public_key_pem=manifest.public_key_pem,
        )
        assert signer.verify_export(tampered) is False

    def test_verify_with_missing_cryptography_returns_false(self):
        """When cryptography is not importable, verify_export returns False."""
        import builtins

        signer = ExportSigner()
        manifest = ExportManifest(
            export_id="uid",
            exported_at="2026-05-21T00:00:00Z",
            record_count=0,
            root_hash="0" * 64,
            signature="fake",
            public_key_pem="-----BEGIN PUBLIC KEY-----\nfake\n-----END PUBLIC KEY-----",
        )

        _original_import = builtins.__import__

        def _block_crypto(name, *a, **kw):
            if name.startswith("cryptography"):
                raise ImportError(f"No module named {name!r}")
            return _original_import(name, *a, **kw)

        with mock.patch("builtins.__import__", side_effect=_block_crypto):
            assert signer.verify_export(manifest) is False
