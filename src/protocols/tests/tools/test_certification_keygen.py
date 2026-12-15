"""
test_certification_keygen.py — WQ-3544: Unit tests for tools/certification_keygen.py.

Covers: key generation, file-exists rejection, --overwrite flag,
        PEM compatibility with ExportSigner.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from tools.certification_keygen import generate_ed25519_keypair, main


class TestGenerateKeypair:
    def test_generates_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            priv_path, pub_path = generate_ed25519_keypair(output_dir)

            assert priv_path.exists()
            assert pub_path.exists()
            assert priv_path.name == "certification_private.pem"
            assert pub_path.name == "certification_public.pem"

    def test_private_key_is_pem(self):
        with tempfile.TemporaryDirectory() as tmp:
            priv_path, _ = generate_ed25519_keypair(Path(tmp))
            content = priv_path.read_text()
            assert "-----BEGIN PRIVATE KEY-----" in content

    def test_public_key_is_pem(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, pub_path = generate_ed25519_keypair(Path(tmp))
            content = pub_path.read_text()
            assert "-----BEGIN PUBLIC KEY-----" in content

    def test_rejects_overwrite_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            generate_ed25519_keypair(output_dir)

            with pytest.raises(FileExistsError, match="already exists"):
                generate_ed25519_keypair(output_dir)

    def test_overwrite_flag_replaces_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            first_priv, _ = generate_ed25519_keypair(output_dir)
            first_content = first_priv.read_bytes()

            second_priv, _ = generate_ed25519_keypair(output_dir, overwrite=True)
            second_content = second_priv.read_bytes()

            assert first_content != second_content

    def test_generated_keys_work_with_exportsigner(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            priv_path, _ = generate_ed25519_keypair(output_dir)

            from src.protocols.runtime.certification.hash_chain import _sha256, _canonical_json
            from src.protocols.runtime.certification.schema import (
                GENESIS_HASH,
                CertifiedRecord,
            )
            from src.protocols.runtime.certification.signer import ExportSigner
            from datetime import datetime, timezone

            # Build a simple record
            rec_dict = {"event_id": "evt-1", "type": "test"}
            rec_hash = _sha256(_canonical_json(rec_dict))
            link = _sha256(GENESIS_HASH + rec_hash)
            record = CertifiedRecord(
                record_id="evt-1",
                record_hash=rec_hash,
                previous_hash=GENESIS_HASH,
                link_hash=link,
                chain_position=0,
                certified_at=datetime.now(timezone.utc).isoformat(),
            )

            signer = ExportSigner()
            manifest = signer.sign_export([record], priv_path)
            assert manifest.signature is not None
            assert signer.verify_export(manifest) is True


class TestGenerateKeypairEdgeCases:
    def test_only_public_key_exists_raises(self):
        """When only the public key file exists (not private), FileExistsError is raised."""
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            pub_path = output_dir / "certification_public.pem"
            pub_path.write_text("fake public key")
            with pytest.raises(FileExistsError, match="Public key already exists"):
                generate_ed25519_keypair(output_dir)


class TestKeygenMain:
    def test_main_success_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc = main(["--output-dir", tmp])
            assert rc == 0

    def test_main_file_exists_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            main(["--output-dir", tmp])
            rc = main(["--output-dir", tmp])
            assert rc == 1

    def test_main_overwrite_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            main(["--output-dir", tmp])
            rc = main(["--output-dir", tmp, "--overwrite"])
            assert rc == 0
