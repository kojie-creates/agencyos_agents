"""Hash chain tests (WQ-UNI-3296)."""
from __future__ import annotations

import hashlib

from src.protocols.runtime.decision_artifact.storage.hash_chain import (
    ReceiptHashChain,
    canonical_fields,
)
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)


def _make(**overrides) -> LocalReceipt:
    base = dict(
        receipt_id="r-1",
        layer_id="local",
        action_hash="ah-1",
        action_type="tool",
        decision=ReceiptDecision.allow,
        policy_version="v1",
        policy_hash="ph-1",
        evaluator_id="eval-1",
        device_site_id="dev-1",
        timestamp="2026-05-18T00:00:00+00:00",
    )
    base.update(overrides)
    return LocalReceipt(**base)


class TestCanonicalFields:
    def test_includes_sequence_number(self):
        r = _make()
        s = canonical_fields(r, sequence_number=42)
        assert "42" in s

    def test_empty_optional_serialises_as_empty(self):
        r = _make(consent_hash=None)
        s = canonical_fields(r, sequence_number=1)
        # Two consecutive separators around the empty consent_hash field
        assert "\x1f\x1f" in s

    def test_status_serialises_value(self):
        r = _make(status=ReceiptStatus.synced)
        s = canonical_fields(r, sequence_number=1)
        assert "synced" in s

    def test_booleans_serialise_as_0_or_1(self):
        r = _make(provisional=True, offline=False)
        s = canonical_fields(r, sequence_number=1)
        parts = s.split("\x1f")
        # canonical order ends with status, provisional, offline
        assert parts[-2] == "1"  # provisional
        assert parts[-1] == "0"  # offline


class TestReceiptHashChain:
    def test_returns_sha256_hex(self):
        chain = ReceiptHashChain()
        h = chain.compute(_make(), sequence_number=1, previous_receipt_hash=None)
        assert len(h) == 64
        int(h, 16)  # hex parseable

    def test_deterministic(self):
        chain = ReceiptHashChain()
        r = _make()
        h1 = chain.compute(r, sequence_number=1, previous_receipt_hash=None)
        h2 = chain.compute(r, sequence_number=1, previous_receipt_hash=None)
        assert h1 == h2

    def test_previous_hash_changes_output(self):
        chain = ReceiptHashChain()
        r = _make()
        h_none = chain.compute(r, sequence_number=1, previous_receipt_hash=None)
        h_prev = chain.compute(r, sequence_number=1, previous_receipt_hash="abc")
        assert h_none != h_prev

    def test_sequence_change_propagates(self):
        chain = ReceiptHashChain()
        r = _make()
        h1 = chain.compute(r, sequence_number=1, previous_receipt_hash=None)
        h2 = chain.compute(r, sequence_number=2, previous_receipt_hash=None)
        assert h1 != h2

    def test_hash_matches_manual_computation(self):
        chain = ReceiptHashChain()
        r = _make()
        expected_input = canonical_fields(r, 5).encode() + b"\x1f" + b"prev"
        expected = hashlib.sha256(expected_input).hexdigest()
        assert chain.compute(
            r, sequence_number=5, previous_receipt_hash="prev"
        ) == expected
