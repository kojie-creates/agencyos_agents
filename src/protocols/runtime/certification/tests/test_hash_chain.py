"""
test_hash_chain.py — WQ-3544: Unit tests for runtime.certification.hash_chain.

Covers: HashChain append, get_head, verify_chain (intact + tampered),
        durable-write errors, position gaps, custom paths.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.certification.hash_chain import HashChain, _sha256, _canonical_json
from src.protocols.runtime.certification.schema import (
    GENESIS_HASH,
    CertificationError,
    CertifiedRecord,
    ChainHead,
)


def _make_record(
    record_id: str = "evt-1",
    chain_position: int = 0,
    previous_hash: str | None = None,
    record_dict: dict | None = None,
) -> CertifiedRecord:
    """Build a CertifiedRecord with computed hashes from a record_dict."""
    from datetime import datetime, timezone

    if record_dict is None:
        record_dict = {"event_id": record_id, "type": "test"}
    prev = previous_hash or GENESIS_HASH
    rec_hash = _sha256(_canonical_json(record_dict))
    link = _sha256(prev + rec_hash)
    return CertifiedRecord(
        record_id=record_id,
        record_hash=rec_hash,
        previous_hash=prev,
        link_hash=link,
        chain_position=chain_position,
        certified_at=datetime.now(timezone.utc).isoformat(),
    )


class TestHashChainAppend:
    def test_append_first_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            chain_path = Path(tmp) / "chain.jsonl"
            head_path = Path(tmp) / "head.json"
            hc = HashChain(chain_path, head_path)

            rec = hc.append({"event_id": "evt-1", "type": "test"}, "evt-1")
            assert rec.record_id == "evt-1"
            assert rec.chain_position == 0
            assert rec.previous_hash == GENESIS_HASH
            assert len(rec.link_hash) == 64

    def test_append_second_record_links_to_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            chain_path = Path(tmp) / "chain.jsonl"
            head_path = Path(tmp) / "head.json"
            hc = HashChain(chain_path, head_path)

            r1 = hc.append({"event_id": "evt-1"}, "evt-1")
            r2 = hc.append({"event_id": "evt-2"}, "evt-2")

            assert r2.previous_hash == r1.link_hash
            assert r2.chain_position == 1

    def test_get_head_empty_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            hc = HashChain(Path(tmp) / "chain.jsonl", Path(tmp) / "head.json")
            assert hc.get_head() is None

    def test_get_head_after_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            chain_path = Path(tmp) / "chain.jsonl"
            head_path = Path(tmp) / "head.json"
            hc = HashChain(chain_path, head_path)

            r1 = hc.append({"a": 1}, "evt-1")
            head = hc.get_head()
            assert head is not None
            assert head.head_hash == r1.link_hash
            assert head.chain_length == 1

    def test_append_write_failure_raises_certification_error(self):
        """Writing to a path that is actually a directory should fail."""
        with tempfile.TemporaryDirectory() as tmp:
            chain_path = Path(tmp) / "chain.jsonl"
            # Turn chain_path into a directory so append fails
            chain_path.mkdir()
            hc = HashChain(chain_path, Path(tmp) / "head.json")

            with pytest.raises(CertificationError):
                hc.append({"x": 1}, "evt-1")

    def test_custom_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            chain_path = Path(tmp) / "custom" / "chain.jsonl"
            head_path = Path(tmp) / "custom" / "head.json"
            hc = HashChain(chain_path, head_path)

            rec = hc.append({"custom": True}, "evt-c")
            assert chain_path.exists()
            assert head_path.exists()
            assert rec.chain_position == 0


class TestHashChainVerifyChain:
    def test_empty_chain_passes(self):
        assert HashChain.verify_chain([]) is True

    def test_single_record_passes(self):
        rec = _make_record("evt-1", 0, GENESIS_HASH)
        assert HashChain.verify_chain([rec]) is True

    def test_intact_chain_passes(self):
        r1 = _make_record("evt-1", 0, GENESIS_HASH)
        r2 = _make_record("evt-2", 1, r1.link_hash)
        r3 = _make_record("evt-3", 2, r2.link_hash)
        assert HashChain.verify_chain([r1, r2, r3]) is True

    def test_unsorted_input_still_passes(self):
        r1 = _make_record("evt-1", 0, GENESIS_HASH)
        r2 = _make_record("evt-2", 1, r1.link_hash)
        r3 = _make_record("evt-3", 2, r2.link_hash)
        # Feed in reverse order
        assert HashChain.verify_chain([r3, r1, r2]) is True

    def test_detects_broken_link_hash(self):
        r1 = _make_record("evt-1", 0, GENESIS_HASH)
        r2 = _make_record("evt-2", 1, r1.link_hash)
        # Tamper with r2's link_hash
        tampered = CertifiedRecord(
            record_id=r2.record_id,
            record_hash=r2.record_hash,
            previous_hash=r2.previous_hash,
            link_hash="b" * 64,  # wrong
            chain_position=r2.chain_position,
            certified_at=r2.certified_at,
        )
        assert HashChain.verify_chain([r1, tampered]) is False

    def test_detects_broken_previous_hash(self):
        r1 = _make_record("evt-1", 0, GENESIS_HASH)
        r2 = _make_record("evt-2", 1, r1.link_hash)
        # Tamper with r2's previous_hash AND recompute the link_hash so the
        # link_hash check passes but the previous_hash continuity check fails.
        wrong_prev = "a" * 64
        tampered_link = _sha256(wrong_prev + r2.record_hash)
        tampered = CertifiedRecord(
            record_id=r2.record_id,
            record_hash=r2.record_hash,
            previous_hash=wrong_prev,
            link_hash=tampered_link,  # recalculated so link check passes
            chain_position=r2.chain_position,
            certified_at=r2.certified_at,
        )
        assert HashChain.verify_chain([r1, tampered]) is False

    def test_detects_position_gap(self):
        r1 = _make_record("evt-1", 0, GENESIS_HASH)
        r2 = _make_record("evt-2", 1, r1.link_hash)
        r3 = _make_record("evt-3", 3, r2.link_hash)  # skipped 2
        assert HashChain.verify_chain([r1, r2, r3]) is False

    def test_chain_with_genesis_previous_passes(self):
        """First record using GENESIS_HASH as previous_hash verifies correctly."""
        rec = _make_record("evt-1", 0, GENESIS_HASH)
        assert rec.previous_hash == GENESIS_HASH
        assert HashChain.verify_chain([rec]) is True


class TestHashChainReadHeadFailure:
    def test_corrupt_head_returns_none(self):
        """When the head file contains invalid JSON, get_head returns None."""
        with tempfile.TemporaryDirectory() as tmp:
            head_path = Path(tmp) / "head.json"
            head_path.write_text("not valid json", encoding="utf-8")
            hc = HashChain(Path(tmp) / "chain.jsonl", head_path)
            assert hc.get_head() is None


class TestHashChainWriteHeadFailure:
    def test_write_head_failure_raises_certification_error(self):
        """When head_path is a directory, the replace() fails, raising CertificationError."""
        with tempfile.TemporaryDirectory() as tmp:
            chain_path = Path(tmp) / "chain.jsonl"
            head_path = Path(tmp) / "head.json"
            # Make head_path a directory so the tmp.replace() fails
            head_path.mkdir()
            hc = HashChain(chain_path, head_path)
            with pytest.raises(CertificationError):
                hc.append({"x": 1}, "evt-1")
