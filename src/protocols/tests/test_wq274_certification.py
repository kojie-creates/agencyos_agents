"""
tests/test_wq274_certification.py — WQ-274: Cryptographic Evidence Certification.

Coverage:
  - CertifiedRecord / ChainHead / ExportManifest dataclasses (schema)
  - HashChain.append: record written, head updated, link hashes correct
  - HashChain.append: chain_position increments correctly across multiple appends
  - HashChain.verify_chain: intact chain returns True
  - HashChain.verify_chain: tampered record_hash returns False
  - HashChain.verify_chain: tampered link_hash returns False
  - HashChain.verify_chain: out-of-order / gap in chain_position returns False
  - HashChain.verify_chain: empty list returns True
  - EvidenceCertifier.certify: happy path returns CertifiedRecord
  - EvidenceCertifier.certify: fire-and-forget — I/O failure returns None, never raises
  - EvidenceCertifier.get_head: returns None on empty chain, ChainHead after append
  - ExportSigner.sign_export: produces valid manifest with embedded public key
  - ExportSigner.verify_export: valid manifest returns True
  - ExportSigner.verify_export: tampered root_hash returns False
  - ExportSigner.verify_export: unsigned manifest returns False
  - NormalizedEventStore: certifier.certify called after standalone write
  - NormalizedEventStore: no certifier injected — standalone write still works
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
from src.protocols.runtime.certification.schema import (
    GENESIS_HASH,
    CertificationError,
    CertifiedRecord,
    ChainHead,
    ExportManifest,
)


class TestSchema:
    def test_certified_record_to_dict_roundtrip(self):
        rec = CertifiedRecord(
            record_id="r1",
            record_hash="a" * 64,
            previous_hash=GENESIS_HASH,
            link_hash="b" * 64,
            chain_position=0,
            certified_at="2026-01-01T00:00:00+00:00",
        )
        d = rec.to_dict()
        assert CertifiedRecord.from_dict(d) == rec

    def test_chain_head_to_dict_roundtrip(self):
        head = ChainHead(head_hash="c" * 64, chain_length=1, updated_at="2026-01-01T00:00:00+00:00")
        assert ChainHead.from_dict(head.to_dict()) == head

    def test_export_manifest_to_dict(self):
        m = ExportManifest(
            export_id="x",
            exported_at="2026-01-01T00:00:00+00:00",
            record_count=2,
            root_hash="d" * 64,
            signature=None,
            public_key_pem=None,
        )
        d = m.to_dict()
        assert d["signature"] is None
        assert d["public_key_pem"] is None

    def test_genesis_hash_is_64_zeros(self):
        assert GENESIS_HASH == "0" * 64

    def test_certification_error_is_exception(self):
        with pytest.raises(CertificationError):
            raise CertificationError("boom")


# ---------------------------------------------------------------------------
# HashChain helpers
# ---------------------------------------------------------------------------

def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _canonical(d: dict) -> str:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _make_record_dict(i: int = 0) -> dict:
    return {"event_id": str(uuid.uuid4()), "source": "test", "index": i}


# ---------------------------------------------------------------------------
# HashChain
# ---------------------------------------------------------------------------
from src.protocols.runtime.certification.hash_chain import HashChain


class TestHashChain:
    def test_first_append_uses_genesis(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        rd = _make_record_dict()
        rec = hc.append(rd, "id-0")

        assert rec.previous_hash == GENESIS_HASH
        assert rec.chain_position == 0
        expected_rh = _sha256(_canonical(rd))
        assert rec.record_hash == expected_rh
        expected_link = _sha256(GENESIS_HASH + expected_rh)
        assert rec.link_hash == expected_link

    def test_second_append_chains_to_first(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        r0 = hc.append(_make_record_dict(0), "id-0")
        r1 = hc.append(_make_record_dict(1), "id-1")

        assert r1.previous_hash == r0.link_hash
        assert r1.chain_position == 1

    def test_head_updated_after_append(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        rec = hc.append(_make_record_dict(), "id-0")
        head = hc.get_head()
        assert head is not None
        assert head.head_hash == rec.link_hash
        assert head.chain_length == 1

    def test_chain_written_to_jsonl(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        hc.append(_make_record_dict(), "id-0")
        hc.append(_make_record_dict(), "id-1")

        lines = chain_path.read_text().strip().splitlines()
        assert len(lines) == 2

    def test_verify_chain_intact(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        records = [hc.append(_make_record_dict(i), f"id-{i}") for i in range(5)]
        assert HashChain.verify_chain(records) is True

    def test_verify_chain_empty(self):
        assert HashChain.verify_chain([]) is True

    def test_verify_chain_tampered_record_hash(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        records = [hc.append(_make_record_dict(i), f"id-{i}") for i in range(3)]
        # Tamper record_hash at position 1 without updating link_hash.
        tampered = CertifiedRecord(
            record_id=records[1].record_id,
            record_hash="f" * 64,  # tampered
            previous_hash=records[1].previous_hash,
            link_hash=records[1].link_hash,  # stale — mismatch will be detected
            chain_position=records[1].chain_position,
            certified_at=records[1].certified_at,
        )
        corrupted = [records[0], tampered, records[2]]
        assert HashChain.verify_chain(corrupted) is False

    def test_verify_chain_tampered_link_hash(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        records = [hc.append(_make_record_dict(i), f"id-{i}") for i in range(2)]
        tampered = CertifiedRecord(
            record_id=records[0].record_id,
            record_hash=records[0].record_hash,
            previous_hash=records[0].previous_hash,
            link_hash="e" * 64,  # tampered link_hash
            chain_position=0,
            certified_at=records[0].certified_at,
        )
        assert HashChain.verify_chain([tampered, records[1]]) is False

    def test_verify_chain_gap_in_position(self, tmp_path):
        chain_path = tmp_path / "chain.jsonl"
        head_path = tmp_path / "head.json"
        hc = HashChain(chain_path=chain_path, head_path=head_path)

        records = [hc.append(_make_record_dict(i), f"id-{i}") for i in range(3)]
        # Skip position 1 — create gap.
        assert HashChain.verify_chain([records[0], records[2]]) is False

    def test_get_head_none_on_empty(self, tmp_path):
        hc = HashChain(
            chain_path=tmp_path / "c.jsonl",
            head_path=tmp_path / "h.json",
        )
        assert hc.get_head() is None


# ---------------------------------------------------------------------------
# EvidenceCertifier
# ---------------------------------------------------------------------------
from src.protocols.runtime.certification.certifier import EvidenceCertifier


class TestEvidenceCertifier:
    def test_certify_returns_certified_record(self, tmp_path):
        ec = EvidenceCertifier(
            chain_store_path=tmp_path / "chain.jsonl",
            head_store_path=tmp_path / "head.json",
        )
        rd = _make_record_dict()
        result = ec.certify(rd, "ev-1")
        assert result is not None
        assert result.record_id == "ev-1"
        assert result.chain_position == 0

    def test_certify_fire_and_forget_returns_none_on_failure(self, tmp_path):
        ec = EvidenceCertifier(
            chain_store_path=tmp_path / "chain.jsonl",
            head_store_path=tmp_path / "head.json",
        )
        # Inject a broken HashChain by patching append to raise.
        with patch.object(ec._chain, "append", side_effect=Exception("disk full")):
            result = ec.certify({"x": 1}, "ev-bad")
        assert result is None  # fire-and-forget — no exception

    def test_certify_fire_and_forget_on_certification_error(self, tmp_path):
        ec = EvidenceCertifier(
            chain_store_path=tmp_path / "chain.jsonl",
            head_store_path=tmp_path / "head.json",
        )
        with patch.object(ec._chain, "append", side_effect=CertificationError("io")):
            result = ec.certify({"x": 1}, "ev-bad2")
        assert result is None

    def test_get_head_none_initially(self, tmp_path):
        ec = EvidenceCertifier(
            chain_store_path=tmp_path / "c.jsonl",
            head_store_path=tmp_path / "h.json",
        )
        assert ec.get_head() is None

    def test_get_head_after_certify(self, tmp_path):
        ec = EvidenceCertifier(
            chain_store_path=tmp_path / "c.jsonl",
            head_store_path=tmp_path / "h.json",
        )
        rec = ec.certify({"a": 1}, "ev-x")
        head = ec.get_head()
        assert head is not None
        assert head.head_hash == rec.link_hash
        assert head.chain_length == 1


# ---------------------------------------------------------------------------
# ExportSigner (requires cryptography library)
# ---------------------------------------------------------------------------
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        NoEncryption,
        PrivateFormat,
    )
    _cryptography_available = True
except ImportError:
    _cryptography_available = False

from src.protocols.runtime.certification.signer import ExportSigner

_skip_crypto = pytest.mark.skipif(
    not _cryptography_available,
    reason="cryptography library not installed",
)


def _generate_key_pem(tmp_path: Path) -> Path:
    """Generate an Ed25519 key pair and write the private key PEM to tmp_path."""
    private_key = Ed25519PrivateKey.generate()
    pem = private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    key_path = tmp_path / "test_key.pem"
    key_path.write_bytes(pem)
    return key_path


def _make_chain(tmp_path: Path, n: int = 3):
    hc = HashChain(
        chain_path=tmp_path / "chain.jsonl",
        head_path=tmp_path / "head.json",
    )
    return [hc.append(_make_record_dict(i), f"id-{i}") for i in range(n)]


@_skip_crypto
class TestExportSigner:
    def test_sign_export_returns_manifest(self, tmp_path):
        key_path = _generate_key_pem(tmp_path)
        records = _make_chain(tmp_path)
        signer = ExportSigner()
        manifest = signer.sign_export(records, key_path)
        assert manifest.signature is not None
        assert manifest.public_key_pem is not None
        assert manifest.record_count == 3

    def test_verify_export_valid(self, tmp_path):
        key_path = _generate_key_pem(tmp_path)
        records = _make_chain(tmp_path)
        signer = ExportSigner()
        manifest = signer.sign_export(records, key_path)
        assert signer.verify_export(manifest) is True

    def test_verify_export_tampered_root_hash(self, tmp_path):
        key_path = _generate_key_pem(tmp_path)
        records = _make_chain(tmp_path)
        signer = ExportSigner()
        manifest = signer.sign_export(records, key_path)
        # Tamper root_hash — signature no longer matches.
        bad_manifest = ExportManifest(
            export_id=manifest.export_id,
            exported_at=manifest.exported_at,
            record_count=manifest.record_count,
            root_hash="0" * 64,  # tampered
            signature=manifest.signature,
            public_key_pem=manifest.public_key_pem,
        )
        assert signer.verify_export(bad_manifest) is False

    def test_verify_export_unsigned_returns_false(self):
        signer = ExportSigner()
        manifest = ExportManifest(
            export_id="x",
            exported_at="2026-01-01T00:00:00+00:00",
            record_count=0,
            root_hash="0" * 64,
            signature=None,
            public_key_pem=None,
        )
        assert signer.verify_export(manifest) is False

    def test_sign_export_bad_key_path_raises(self, tmp_path):
        records = _make_chain(tmp_path)
        signer = ExportSigner()
        with pytest.raises(CertificationError):
            signer.sign_export(records, tmp_path / "nonexistent.pem")


# ---------------------------------------------------------------------------
# NormalizedEventStore integration
# ---------------------------------------------------------------------------
from src.protocols.runtime.evidence.store import NormalizedEventStore
from src.protocols.runtime.evidence.schema import NormalizedEvent


def _make_event() -> NormalizedEvent:
    return NormalizedEvent(
        event_id=str(uuid.uuid4()),
        source="test",
        event_type="test_event",
        occurred_at="2026-01-01T00:00:00+00:00",
        received_at="2026-01-01T00:00:00+00:00",
        payload={"key": "value"},
        correlation_id=None,
        submitted_by=None,
        normalization_version="1.0",
    )


class TestNormalizedEventStoreCertifierIntegration:
    def test_certifier_called_on_standalone_write(self, tmp_path):
        mock_event_log = MagicMock()
        mock_resolver = MagicMock(return_value=[])
        mock_certifier = MagicMock()

        store = NormalizedEventStore(
            event_log=mock_event_log,
            causal_trace_resolver=mock_resolver,
            store_path=tmp_path / "evidence.jsonl",
            certifier=mock_certifier,
        )

        event = _make_event()
        store.save(event)

        mock_certifier.certify.assert_called_once_with(event.to_dict(), event.event_id)

    def test_no_certifier_standalone_write_still_works(self, tmp_path):
        mock_event_log = MagicMock()
        mock_resolver = MagicMock(return_value=[])
        store_path = tmp_path / "evidence.jsonl"

        store = NormalizedEventStore(
            event_log=mock_event_log,
            causal_trace_resolver=mock_resolver,
            store_path=store_path,
            certifier=None,
        )

        event = _make_event()
        result = store.save(event)
        assert result is False  # no correlation_id — standalone
        assert store_path.exists()
        lines = store_path.read_text().strip().splitlines()
        assert len(lines) == 1

    def test_certifier_not_called_when_trace_attached(self, tmp_path):
        """Certifier should only fire on standalone writes, not trace attachments."""
        mock_event_log = MagicMock()
        # Resolver returns a non-empty list → trace_attached=True → standalone skipped.
        mock_resolver = MagicMock(return_value=[{"some": "trace"}])
        mock_certifier = MagicMock()

        store = NormalizedEventStore(
            event_log=mock_event_log,
            causal_trace_resolver=mock_resolver,
            store_path=tmp_path / "evidence.jsonl",
            certifier=mock_certifier,
        )

        event = NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source="test",
            event_type="linked",
            occurred_at="2026-01-01T00:00:00+00:00",
            received_at="2026-01-01T00:00:00+00:00",
            payload={},
            correlation_id="trace-abc",
            submitted_by=None,
            normalization_version="1.0",
        )
        result = store.save(event)
        assert result is True  # trace attached
        mock_certifier.certify.assert_not_called()
