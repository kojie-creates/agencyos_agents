"""
test_certifier.py — WQ-3544: Unit tests for runtime.certification.certifier.

Covers: EvidenceCertifier.certify() fire-and-forget contract,
        get_head() on empty/non-empty chain, write-failure recovery.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.certification.certifier import EvidenceCertifier
from src.protocols.runtime.certification.schema import GENESIS_HASH, ChainHead


class TestEvidenceCertifierCertify:
    def test_certify_returns_certified_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            certifier = EvidenceCertifier(
                chain_store_path=Path(tmp) / "chain.jsonl",
                head_store_path=Path(tmp) / "head.json",
            )
            result = certifier.certify(
                {"event_id": "evt-1", "type": "test"}, "evt-1"
            )
            assert result is not None
            assert result.record_id == "evt-1"
            assert result.chain_position == 0
            assert result.previous_hash == GENESIS_HASH
            assert len(result.link_hash) == 64

    def test_certify_returns_none_on_write_failure(self):
        """Fire-and-forget: write failure returns None, never raises."""
        with tempfile.TemporaryDirectory() as tmp:
            chain_path = Path(tmp) / "chain.jsonl"
            # Turn chain_path into a directory so writes fail
            chain_path.mkdir()
            certifier = EvidenceCertifier(chain_path, Path(tmp) / "head.json")

            result = certifier.certify({"x": 1}, "evt-1")
            assert result is None

    def test_certify_second_record_links_correctly(self):
        with tempfile.TemporaryDirectory() as tmp:
            certifier = EvidenceCertifier(
                chain_store_path=Path(tmp) / "chain.jsonl",
                head_store_path=Path(tmp) / "head.json",
            )
            r1 = certifier.certify({"a": 1}, "evt-1")
            r2 = certifier.certify({"b": 2}, "evt-2")

            assert r2 is not None
            assert r2.previous_hash == r1.link_hash
            assert r2.chain_position == 1

    def test_certify_does_not_raise_on_exception(self):
        """certify() catches all exceptions — CertificationError and generic."""
        # Inject a certifier whose _chain.append raises a generic exception
        certifier = EvidenceCertifier.__new__(EvidenceCertifier)
        # Provide a broken _chain that raises on .append
        certifier._chain = None  # type: ignore[attr-defined]
        result = certifier.certify({"x": 1}, "evt-1")
        assert result is None


class TestEvidenceCertifierGetHead:
    def test_get_head_empty_chain_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            certifier = EvidenceCertifier(
                chain_store_path=Path(tmp) / "chain.jsonl",
                head_store_path=Path(tmp) / "head.json",
            )
            assert certifier.get_head() is None

    def test_get_head_after_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            certifier = EvidenceCertifier(
                chain_store_path=Path(tmp) / "chain.jsonl",
                head_store_path=Path(tmp) / "head.json",
            )
            r1 = certifier.certify({"evt": "one"}, "evt-1")
            head = certifier.get_head()
            assert head is not None
            assert isinstance(head, ChainHead)
            assert head.head_hash == r1.link_hash
            assert head.chain_length == 1

    def test_get_head_returns_none_on_read_failure(self):
        certifier = EvidenceCertifier.__new__(EvidenceCertifier)
        certifier._chain = None  # type: ignore[attr-defined]
        assert certifier.get_head() is None
