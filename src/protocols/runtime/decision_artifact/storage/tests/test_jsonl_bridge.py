"""JsonlSyncBridge tests (WQ-UNI-3296)."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.jsonl_bridge import JsonlSyncBridge


@pytest.fixture
def bridge(tmp_path: Path) -> JsonlSyncBridge:
    return JsonlSyncBridge(tmp_path)


def test_path_resolves_under_base(tmp_path):
    b = JsonlSyncBridge(tmp_path)
    assert b.path == tmp_path / "receipt_bridge.jsonl"


def test_empty_iter_on_missing_file(bridge):
    assert list(bridge.iter_entries()) == []


def test_append_receipt_then_read(bridge):
    bridge.append_receipt({"receipt_id": "r1", "decision": "allow"})
    entries = list(bridge.iter_entries())
    assert len(entries) == 1
    assert entries[0]["kind"] == "receipt"
    assert entries[0]["receipt_id"] == "r1"


def test_append_ack_and_pending(bridge):
    bridge.append_receipt({"receipt_id": "r1"})
    bridge.append_receipt({"receipt_id": "r2"})
    bridge.append_receipt({"receipt_id": "r3"})
    bridge.append_ack("r2", ack_source="enterprise")
    pending = bridge.pending_receipt_ids()
    assert pending == ["r1", "r3"]


def test_pending_ignores_unknown_kinds(bridge):
    bridge.append_receipt({"receipt_id": "r1"})
    bridge.append_ack("r1", ack_source="lan")
    assert bridge.pending_receipt_ids() == []


def test_blank_lines_skipped(bridge):
    bridge.append_receipt({"receipt_id": "r1"})
    bridge.path.parent.mkdir(parents=True, exist_ok=True)
    with bridge.path.open("a", encoding="utf-8") as f:
        f.write("\n\n")
    entries = list(bridge.iter_entries())
    assert len(entries) == 1


def test_creates_parent_dir(tmp_path):
    nested = tmp_path / "deep" / "nested"
    b = JsonlSyncBridge(nested)
    b.append_receipt({"receipt_id": "x"})
    assert b.path.exists()


def test_ack_without_receipt_id_silently_dropped(bridge):
    # Manually inject malformed line
    bridge.path.parent.mkdir(parents=True, exist_ok=True)
    bridge.path.write_text(
        '{"kind":"receipt","receipt_id":"r1"}\n{"kind":"ack"}\n', encoding="utf-8"
    )
    # ack with no receipt_id must not raise
    assert bridge.pending_receipt_ids() == ["r1"]


def test_receipt_without_receipt_id_silently_dropped(bridge):
    bridge.path.parent.mkdir(parents=True, exist_ok=True)
    bridge.path.write_text('{"kind":"receipt"}\n', encoding="utf-8")
    assert bridge.pending_receipt_ids() == []
