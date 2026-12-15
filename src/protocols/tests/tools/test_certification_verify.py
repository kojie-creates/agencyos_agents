"""
test_certification_verify.py — WQ-3544: Unit tests for tools/certification_verify.py.

Covers: --chain mode (valid + tampered + missing), --manifest mode (valid + unsigned),
        bundle-dir mode (missing), exit codes 0/1/2.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

import pytest

from tools.certification_verify import (
    verify_chain_file,
    verify_manifest_file,
    verify_bundle_dir,
    main,
)


class TestVerifyChainFile:
    def test_missing_file_returns_false(self):
        ok, errors = verify_chain_file(Path("/nonexistent/chain.jsonl"))
        assert ok is False
        assert any("not found" in e for e in errors)

    def test_empty_chain_file_passes(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False
        ) as f:
            f.write("")
            chain_path = Path(f.name)
        try:
            ok, errors = verify_chain_file(chain_path)
            assert ok is True
            assert errors == []
        finally:
            chain_path.unlink()

    def test_invalid_json_returns_false(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False
        ) as f:
            f.write("not valid json\n")
            chain_path = Path(f.name)
        try:
            ok, errors = verify_chain_file(chain_path)
            assert ok is False
        finally:
            chain_path.unlink()

    def test_tampered_chain_returns_false(self):
        """Write a chain with a broken link_hash and verify it fails."""
        from src.protocols.runtime.certification.hash_chain import _sha256, _canonical_json
        from src.protocols.runtime.certification.schema import GENESIS_HASH
        from datetime import datetime, timezone

        # Build a valid-looking record with a tampered link_hash
        rec_dict = {"event_id": "evt-1", "type": "test"}
        rec_hash = _sha256(_canonical_json(rec_dict))
        tampered_link = _sha256(GENESIS_HASH + "wronghash")
        record = {
            "record_id": "evt-1",
            "record_hash": rec_hash,
            "previous_hash": GENESIS_HASH,
            "link_hash": tampered_link,  # wrong
            "chain_position": 0,
            "certified_at": datetime.now(timezone.utc).isoformat(),
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False
        ) as f:
            f.write(json.dumps(record) + "\n")
            chain_path = Path(f.name)
        try:
            ok, errors = verify_chain_file(chain_path)
            assert ok is False
        finally:
            chain_path.unlink()

    def test_intact_chain_passes(self):
        """Write a valid chain using HashChain.append and verify."""
        with tempfile.TemporaryDirectory() as tmp:
            from src.protocols.runtime.certification.hash_chain import HashChain
            chain_path = Path(tmp) / "chain.jsonl"
            head_path = Path(tmp) / "head.json"
            hc = HashChain(chain_path, head_path)
            hc.append({"e": 1}, "evt-1")
            hc.append({"e": 2}, "evt-2")

            ok, errors = verify_chain_file(chain_path)
            assert ok is True
            assert errors == []

    def test_blank_lines_are_skipped(self):
        """Blank lines in the JSONL chain file are ignored."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False
        ) as f:
            f.write("\n")
            chain_path = Path(f.name)
        try:
            ok, errors = verify_chain_file(chain_path)
            assert ok is True
        finally:
            chain_path.unlink()


class TestVerifyManifestFile:
    def test_missing_file_returns_false(self):
        ok, errors = verify_manifest_file(Path("/nonexistent/manifest.json"))
        assert ok is False

    def test_unsigned_manifest_returns_false(self):
        manifest = {
            "export_id": "uid",
            "exported_at": "2026-05-21T00:00:00Z",
            "record_count": 0,
            "root_hash": "0" * 64,
            "signature": None,
            "public_key_pem": None,
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            json.dump(manifest, f)
            manifest_path = Path(f.name)
        try:
            ok, errors = verify_manifest_file(manifest_path)
            assert ok is False
            assert any("unsigned" in e for e in errors)
        finally:
            manifest_path.unlink()

    def test_invalid_json_returns_false(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            f.write("{not json")
            manifest_path = Path(f.name)
        try:
            ok, _ = verify_manifest_file(manifest_path)
            assert ok is False
        finally:
            manifest_path.unlink()

    def test_signed_manifest_verifies(self):
        """Create a signed manifest via ExportSigner and verify it."""
        with tempfile.TemporaryDirectory() as tmp:
            # Generate a key pair
            from tools.certification_keygen import generate_ed25519_keypair
            priv_path, _ = generate_ed25519_keypair(Path(tmp))

            # Build records
            from src.protocols.runtime.certification.hash_chain import _sha256, _canonical_json
            from src.protocols.runtime.certification.schema import GENESIS_HASH, CertifiedRecord
            from src.protocols.runtime.certification.signer import ExportSigner
            from datetime import datetime, timezone

            rec_dict = {"event_id": "evt-1"}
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

            manifest_path = Path(tmp) / "manifest.json"
            manifest_path.write_text(
                json.dumps(manifest.to_dict()), encoding="utf-8"
            )

            ok, errors = verify_manifest_file(manifest_path)
            assert ok is True
            assert errors == []

    def test_bogus_signature_returns_false(self):
        """Manifest with invalid signature fails verification."""
        manifest = {
            "export_id": "uid",
            "exported_at": "2026-05-21T00:00:00Z",
            "record_count": 0,
            "root_hash": "0" * 64,
            "signature": "bogus_invalid_base64==",
            "public_key_pem": "-----BEGIN PUBLIC KEY-----\ninvalid\n-----END PUBLIC KEY-----",
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            json.dump(manifest, f)
            manifest_path = Path(f.name)
        try:
            ok, errors = verify_manifest_file(manifest_path)
            assert ok is False
            assert any("failed" in e.lower() for e in errors)
        finally:
            manifest_path.unlink()


class TestVerifyBundleDir:
    def test_missing_directory_returns_false(self):
        ok, errors = verify_bundle_dir(Path("/nonexistent/bundle"))
        assert ok is False


class TestMainExitCodes:
    def test_no_args_returns_2(self):
        with mock.patch.object(sys, "argv", ["certification_verify.py"]):
            rc = main([])
            assert rc == 2

    def test_chain_flag_missing_file_returns_1(self):
        rc = main(["--chain", "/nonexistent/chain.jsonl"])
        assert rc == 1

    def test_manifest_flag_missing_file_returns_1(self):
        rc = main(["--manifest", "/nonexistent/manifest.json"])
        assert rc == 1

    def test_bundle_missing_returns_1(self):
        rc = main(["/nonexistent/bundle"])
        assert rc == 1

    def test_chain_pass_returns_0(self):
        """main() with --chain on a valid chain returns 0."""
        with tempfile.TemporaryDirectory() as tmp:
            from src.protocols.runtime.certification.hash_chain import HashChain
            chain_path = Path(tmp) / "chain.jsonl"
            head_path = Path(tmp) / "head.json"
            hc = HashChain(chain_path, head_path)
            hc.append({"e": 1}, "evt-1")

            rc = main(["--chain", str(chain_path)])
            assert rc == 0
