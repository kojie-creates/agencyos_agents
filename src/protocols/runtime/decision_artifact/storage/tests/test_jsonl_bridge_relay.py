"""JsonlSyncBridge relay API tests (WQ-UNI-3433)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.jsonl_bridge import (
    RETRY_LADDER,
    JsonlSyncBridge,
)


def _backdate_last_entry(path: Path, timestamp: str) -> None:
    """Overwrite the timestamp on the last JSONL line (test helper)."""
    lines = path.read_text(encoding="utf-8").strip().split("\n")
    entry = json.loads(lines[-1])
    entry["timestamp"] = timestamp
    lines[-1] = json.dumps(entry, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def bridge(tmp_path: Path) -> JsonlSyncBridge:
    return JsonlSyncBridge(tmp_path)


# ------------------------------------------------------------------- mark_in_flight


class TestMarkInFlight:
    def test_appends_in_flight_entry(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.mark_in_flight("r1")
        entries = list(bridge.iter_entries())
        assert len(entries) == 2
        assert entries[1]["kind"] == "in_flight"
        assert entries[1]["receipt_id"] == "r1"
        assert "timestamp" in entries[1]

    def test_multiple_in_flight_appends(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.mark_in_flight("r1")
        bridge.mark_in_flight("r1")
        count = sum(
            1 for e in bridge.iter_entries() if e.get("kind") == "in_flight"
        )
        assert count == 2


# ------------------------------------------------------------------- mark_failed


class TestMarkFailed:
    def test_appends_failed_entry(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        rc = bridge.mark_failed("r1", "timeout")
        assert rc == 1
        entries = list(bridge.iter_entries())
        assert entries[-1]["kind"] == "failed"
        assert entries[-1]["receipt_id"] == "r1"
        assert entries[-1]["error"] == "timeout"
        assert entries[-1]["retry_count"] == 1

    def test_increments_retry_count(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        rc1 = bridge.mark_failed("r1", "timeout")
        rc2 = bridge.mark_failed("r1", "timeout again")
        rc3 = bridge.mark_failed("r1", "timeout again")
        assert rc1 == 1
        assert rc2 == 2
        assert rc3 == 3

    def test_permanent_failure_detected(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        for i in range(len(RETRY_LADDER)):
            rc = bridge.mark_failed("r1", f"fail {i}")
        assert rc >= len(RETRY_LADDER)


# ------------------------------------------------------------------- iter_unacked


class TestIterUnacked:
    def test_yields_pending_receipts(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        result = list(bridge.iter_unacked())
        assert len(result) == 2
        assert [e["receipt_id"] for e in result] == ["r1", "r2"]

    def test_skips_acked(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        bridge.append_receipt({"receipt_id": "r3"})
        bridge.append_ack("r2", ack_source="enterprise")
        result = list(bridge.iter_unacked())
        assert [e["receipt_id"] for e in result] == ["r1", "r3"]

    def test_skips_in_flight(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.mark_in_flight("r1")
        result = list(bridge.iter_unacked())
        assert result == []

    def test_yields_in_flight_after_stale_timeout(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        # Manually inject an old in_flight entry
        bridge.mark_in_flight("r1")
        # Overwrite the last line with an old timestamp
        lines = bridge.path.read_text(encoding="utf-8").strip().split("\n")
        entry = json.loads(lines[-1])
        entry["timestamp"] = "2020-01-01T00:00:00+00:00"
        lines[-1] = json.dumps(entry, separators=(",", ":"))
        bridge.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = list(bridge.iter_unacked())
        assert len(result) == 1
        assert result[0]["receipt_id"] == "r1"

    def test_in_flight_then_failed_yields(self, bridge):
        """Latest state is failed, not in_flight — should yield if retry ok."""
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.mark_in_flight("r1")
        bridge.mark_failed("r1", "timeout")
        # Backdate failed entry past retry window
        _backdate_last_entry(bridge.path, "2020-01-01T00:00:00+00:00")
        result = list(bridge.iter_unacked())
        assert len(result) == 1
        assert result[0]["receipt_id"] == "r1"

    def test_skips_permanently_failed(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        for i in range(len(RETRY_LADDER)):
            bridge.mark_failed("r1", f"fail {i}")
        result = list(bridge.iter_unacked())
        assert result == []

    def test_skips_failed_in_retry_window(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.mark_failed("r1", "timeout")
        result = list(bridge.iter_unacked())
        # Just failed — still in retry window (30s)
        assert result == []

    def test_yields_failed_after_retry_window(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.mark_failed("r1", "timeout")
        # Manually backdate the failed entry
        lines = bridge.path.read_text(encoding="utf-8").strip().split("\n")
        entry = json.loads(lines[-1])
        entry["timestamp"] = "2020-01-01T00:00:00+00:00"
        lines[-1] = json.dumps(entry, separators=(",", ":"))
        bridge.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = list(bridge.iter_unacked())
        assert len(result) == 1
        assert result[0]["receipt_id"] == "r1"

    def test_cursor_skips_earlier(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        bridge.append_receipt({"receipt_id": "r3"})
        result = list(bridge.iter_unacked(after="r1"))
        assert [e["receipt_id"] for e in result] == ["r2", "r3"]

    def test_cursor_none_treated_as_start(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        result = list(bridge.iter_unacked(after=None))
        assert len(result) == 2

    def test_empty_when_nonexistent(self, bridge):
        result = list(bridge.iter_unacked())
        assert result == []

    def test_all_acked_returns_empty(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        bridge.append_ack("r1", ack_source="lan")
        bridge.append_ack("r2", ack_source="lan")
        result = list(bridge.iter_unacked())
        assert result == []

    def test_complex_lifecycle(self, bridge):
        """r1: pending, r2: in_flight, r3: acked, r4: failed (retry ok)"""
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        bridge.append_receipt({"receipt_id": "r3"})
        bridge.append_receipt({"receipt_id": "r4"})
        bridge.mark_in_flight("r2")
        bridge.append_ack("r3", ack_source="lan")
        # r4: failed but backdated so retry window elapsed
        bridge.mark_failed("r4", "timeout")
        lines = bridge.path.read_text(encoding="utf-8").strip().split("\n")
        entry = json.loads(lines[-1])
        entry["timestamp"] = "2020-01-01T00:00:00+00:00"
        lines[-1] = json.dumps(entry, separators=(",", ":"))
        bridge.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = list(bridge.iter_unacked())
        ids = [e["receipt_id"] for e in result]
        assert "r1" in ids
        assert "r4" in ids
        assert "r2" not in ids  # in_flight
        assert "r3" not in ids  # acked

    def test_ignores_unknown_kinds(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        # Inject a kind iter_unacked doesn't track
        bridge.path.parent.mkdir(parents=True, exist_ok=True)
        with bridge.path.open("a", encoding="utf-8") as f:
            f.write(
                '{"kind":"bogus","receipt_id":"r1"}\n'
            )
        result = list(bridge.iter_unacked())
        # r1 still yielded — bogus kind doesn't become latest_state
        assert len(result) == 1
        assert result[0]["receipt_id"] == "r1"


# ------------------------------------------------------------------- failed_entry_count


class TestFailedEntryCount:
    def test_zero_for_no_failures(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        assert bridge.failed_entry_count("r1") == 0

    def test_counts_correctly(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.mark_failed("r1", "fail 1")
        bridge.mark_failed("r1", "fail 2")
        bridge.mark_failed("r1", "fail 3")
        assert bridge.failed_entry_count("r1") == 3

    def test_per_receipt_isolation(self, bridge):
        bridge.append_receipt({"receipt_id": "r1"})
        bridge.append_receipt({"receipt_id": "r2"})
        bridge.mark_failed("r1", "fail")
        bridge.mark_failed("r1", "fail")
        bridge.mark_failed("r2", "fail")
        assert bridge.failed_entry_count("r1") == 2
        assert bridge.failed_entry_count("r2") == 1
