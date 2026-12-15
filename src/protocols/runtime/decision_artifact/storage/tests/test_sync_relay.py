"""SyncRelayReader tests (WQ-UNI-3405)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.jsonl_bridge import (
    RETRY_LADDER,
    JsonlSyncBridge,
)
from src.protocols.runtime.decision_artifact.storage.sync_relay import SyncRelayReader


def _backdate_last_line(path: Path, timestamp: str) -> None:
    """Overwrite the timestamp on the last JSONL line (test helper)."""
    lines = path.read_text(encoding="utf-8").strip().split("\n")
    entry = json.loads(lines[-1])
    entry["timestamp"] = timestamp
    lines[-1] = json.dumps(entry, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def bridge_and_cursor(tmp_path: Path):
    bridge = JsonlSyncBridge(tmp_path / "bridge")
    cursor_path = tmp_path / "cursor.json"
    return bridge, cursor_path


def _reader(bridge, cursor_path):
    return SyncRelayReader(bridge, cursor_path)


# ------------------------------------------------------------------- cursor


class TestCursorPersistence:
    def test_cursor_none_when_no_file(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        reader = SyncRelayReader(bridge, cursor_path)
        assert reader.cursor is None

    def test_cursor_loads_from_file(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        cursor_path.parent.mkdir(parents=True, exist_ok=True)
        cursor_path.write_text(
            '{"last_receipt_id":"r5"}', encoding="utf-8"
        )
        reader = SyncRelayReader(bridge, cursor_path)
        assert reader.cursor == "r5"

    def test_cursor_saved_after_transmit(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        reader = SyncRelayReader(bridge, cursor_path)
        reader.run_once(lambda r: True)
        assert reader.cursor == "r1"
        assert cursor_path.exists()
        data = json.loads(cursor_path.read_text(encoding="utf-8"))
        assert data["last_receipt_id"] == "r1"

    def test_reset_cursor_clears_state(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        reader = SyncRelayReader(bridge, cursor_path)
        reader.run_once(lambda r: True)
        reader.reset_cursor()
        assert reader.cursor is None
        assert not cursor_path.exists()

    def test_corrupt_cursor_file_handled(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        cursor_path.parent.mkdir(parents=True, exist_ok=True)
        cursor_path.write_text("not json", encoding="utf-8")
        reader = SyncRelayReader(bridge, cursor_path)
        assert reader.cursor is None


# ------------------------------------------------------------------- run_once


class TestRunOnce:
    def test_transmits_and_acks_single(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        reader = SyncRelayReader(bridge, cursor_path)
        summary = reader.run_once(lambda r: True)
        assert summary == {"transmitted": 1, "failed": 0, "permanent_failures": 0}
        assert list(bridge.iter_unacked()) == []

    def test_transmits_multiple(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        bridge.append_receipt({"receipt_id": "r3"})
        reader = SyncRelayReader(bridge, cursor_path)
        summary = reader.run_once(lambda r: True)
        assert summary["transmitted"] == 3
        assert summary["failed"] == 0
        assert list(bridge.iter_unacked()) == []

    def test_marks_failed_on_false(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        reader = SyncRelayReader(bridge, cursor_path)
        summary = reader.run_once(lambda r: False)
        assert summary == {"transmitted": 0, "failed": 1, "permanent_failures": 0}
        assert bridge.failed_entry_count("r1") == 1

    def test_marks_failed_on_exception(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        reader = SyncRelayReader(bridge, cursor_path)

        def explode(_r):
            raise RuntimeError("boom")

        summary = reader.run_once(explode)
        assert summary["transmitted"] == 0
        assert summary["failed"] == 1
        assert bridge.failed_entry_count("r1") == 1

    def test_cursor_does_not_advance_on_failure(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        reader = SyncRelayReader(bridge, cursor_path)

        def fail_first(r):
            return r.get("receipt_id") != "r1"

        summary = reader.run_once(fail_first)
        assert summary["transmitted"] == 1
        assert summary["failed"] == 1
        assert reader.cursor == "r2"  # cursor advanced past r1 (failed) to r2 (acked)

    def test_permanent_failure_detected(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        # Pre-fill failures to just below permanent threshold, backdated
        # so retry windows have elapsed.
        for i in range(len(RETRY_LADDER) - 1):
            bridge.mark_failed("r1", f"fail {i}")
            _backdate_last_line(bridge.path, "2020-01-01T00:00:00+00:00")
        reader = SyncRelayReader(bridge, cursor_path)
        summary = reader.run_once(lambda r: False)
        assert summary["permanent_failures"] == 1
        assert list(bridge.iter_unacked()) == []

    def test_resumes_from_cursor(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        bridge.append_receipt({"receipt_id": "r3"})

        # Seed cursor so run_once skips r1, processes r2+r3 only.
        cursor_path.parent.mkdir(parents=True, exist_ok=True)
        cursor_path.write_text(
            '{"last_receipt_id":"r1"}', encoding="utf-8"
        )
        reader = SyncRelayReader(bridge, cursor_path)
        assert reader.cursor == "r1"

        summary = reader.run_once(lambda r: True)
        assert summary["transmitted"] == 2
        assert reader.cursor == "r3"

        # r1 was skipped by cursor — remains unacked
        unacked = [e["receipt_id"] for e in bridge.iter_unacked()]
        assert unacked == ["r1"]

    def test_empty_bridge_noop(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        reader = SyncRelayReader(bridge, cursor_path)
        summary = reader.run_once(lambda r: True)
        assert summary == {"transmitted": 0, "failed": 0, "permanent_failures": 0}

    def test_full_cycle_receipt_transmit_ack(self, bridge_and_cursor):
        """End-to-end: append receipt → transmit → ack → verify."""
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "rx", "decision": "allow"})
        reader = SyncRelayReader(bridge, cursor_path)

        transmitted_payload = None

        def capture(r):
            nonlocal transmitted_payload
            transmitted_payload = r
            return True

        summary = reader.run_once(capture)
        assert summary["transmitted"] == 1
        assert transmitted_payload is not None
        assert transmitted_payload["receipt_id"] == "rx"

        # Bridge now has: receipt → in_flight → ack
        entries = list(bridge.iter_entries())
        kinds = [e["kind"] for e in entries]
        assert kinds == ["receipt", "in_flight", "ack"]

    def test_idempotent_ack_handling(self, bridge_and_cursor):
        """Receipt already acked should be skipped by iter_unacked."""
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_ack("r1", ack_source="enterprise")
        reader = SyncRelayReader(bridge, cursor_path)
        summary = reader.run_once(lambda r: True)
        assert summary["transmitted"] == 0

    def test_mixed_success_and_failure(self, bridge_and_cursor):
        bridge, cursor_path = bridge_and_cursor
        bridge.append_receipt({"receipt_id": "good"})
        bridge.append_receipt({"receipt_id": "bad"})
        bridge.append_receipt({"receipt_id": "good2"})

        reader = SyncRelayReader(bridge, cursor_path)

        def only_good(r):
            return not r.get("receipt_id", "").startswith("bad")

        summary = reader.run_once(only_good)
        assert summary["transmitted"] == 2
        assert summary["failed"] == 1
        # bad is still pending
        assert bridge.failed_entry_count("bad") == 1
