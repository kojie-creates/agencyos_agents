"""
test_schema.py — WQ-3544: Unit tests for runtime.certification.schema.

Covers: CertifiedRecord, ChainHead, ExportManifest, CertificationError, GENESIS_HASH.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.certification.schema import (
    GENESIS_HASH,
    CertificationError,
    CertifiedRecord,
    ChainHead,
    ExportManifest,
)


class TestGenesisHash:
    def test_genesis_hash_is_64_zeros(self):
        assert GENESIS_HASH == "0" * 64
        assert len(GENESIS_HASH) == 64


class TestCertificationError:
    def test_is_exception(self):
        with pytest.raises(CertificationError):
            raise CertificationError("test error")

    def test_message_preserved(self):
        try:
            raise CertificationError("something went wrong")
        except CertificationError as exc:
            assert str(exc) == "something went wrong"


class TestCertifiedRecord:
    def test_to_dict_round_trip(self):
        original = CertifiedRecord(
            record_id="evt-001",
            record_hash="a" * 64,
            previous_hash="b" * 64,
            link_hash="c" * 64,
            chain_position=0,
            certified_at="2026-05-21T00:00:00Z",
        )
        restored = CertifiedRecord.from_dict(original.to_dict())
        assert restored == original

    def test_is_frozen(self):
        rec = CertifiedRecord(
            record_id="evt-001",
            record_hash="a" * 64,
            previous_hash="b" * 64,
            link_hash="c" * 64,
            chain_position=0,
            certified_at="2026-05-21T00:00:00Z",
        )
        with pytest.raises(Exception):
            rec.record_id = "changed"  # type: ignore[misc]

    def test_defaults_not_allowed(self):
        """CertifiedRecord has no default fields — all are required."""
        with pytest.raises(TypeError):
            CertifiedRecord()  # type: ignore[call-arg]


class TestChainHead:
    def test_to_dict_round_trip(self):
        original = ChainHead(
            head_hash="d" * 64,
            chain_length=5,
            updated_at="2026-05-21T00:00:00Z",
        )
        restored = ChainHead.from_dict(original.to_dict())
        assert restored == original

    def test_is_frozen(self):
        head = ChainHead(
            head_hash="d" * 64,
            chain_length=1,
            updated_at="2026-05-21T00:00:00Z",
        )
        with pytest.raises(Exception):
            head.chain_length = 99  # type: ignore[misc]


class TestExportManifest:
    def test_to_dict_round_trip_signed(self):
        original = ExportManifest(
            export_id="uuid-1234",
            exported_at="2026-05-21T00:00:00Z",
            record_count=10,
            root_hash="e" * 64,
            signature="base64sig==",
            public_key_pem="-----BEGIN PUBLIC KEY-----\n...",
        )
        d = original.to_dict()
        restored = ExportManifest(
            export_id=d["export_id"],
            exported_at=d["exported_at"],
            record_count=d["record_count"],
            root_hash=d["root_hash"],
            signature=d["signature"],
            public_key_pem=d["public_key_pem"],
        )
        assert restored == original
        assert restored.signature == "base64sig=="

    def test_to_dict_round_trip_unsigned(self):
        original = ExportManifest(
            export_id="uuid-5678",
            exported_at="2026-05-21T00:00:00Z",
            record_count=0,
            root_hash="f" * 64,
            signature=None,
            public_key_pem=None,
        )
        d = original.to_dict()
        assert d["signature"] is None
        assert d["public_key_pem"] is None

    def test_is_frozen(self):
        manifest = ExportManifest(
            export_id="uid",
            exported_at="2026-05-21T00:00:00Z",
            record_count=0,
            root_hash="ff" * 32,
            signature=None,
            public_key_pem=None,
        )
        with pytest.raises(Exception):
            manifest.root_hash = "tampered"  # type: ignore[misc]
