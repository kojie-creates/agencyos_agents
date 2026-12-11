"""LocalReceipt dataclass tests (WQ-UNI-3296)."""
from __future__ import annotations

import pytest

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
        action_type="browser_automation",
        decision=ReceiptDecision.allow,
        policy_version="v1",
        policy_hash="ph-1",
        evaluator_id="eval-1",
        device_site_id="dev-1",
    )
    base.update(overrides)
    return LocalReceipt(**base)


def test_defaults_are_provisional_and_unsynced():
    r = _make()
    assert r.status is ReceiptStatus.local_provisional
    assert r.provisional is True
    assert r.unsynced is True
    assert r.offline is False
    assert r.evidence_origin == "system_observed"


def test_timestamp_is_iso():
    r = _make()
    assert "T" in r.timestamp


def test_blank_receipt_id_rejected():
    with pytest.raises(ValueError, match="receipt_id"):
        _make(receipt_id="")


def test_blank_layer_id_rejected():
    with pytest.raises(ValueError, match="layer_id"):
        _make(layer_id="")


def test_blank_action_hash_rejected():
    with pytest.raises(ValueError, match="action_hash"):
        _make(action_hash="")


def test_decision_enum_values():
    assert ReceiptDecision.allow.value == "allow"
    assert ReceiptDecision.cache_offline.value == "cache_offline"


def test_status_enum_values():
    assert ReceiptStatus.draft.value == "draft"
    assert ReceiptStatus.conflicted.value == "conflicted"
