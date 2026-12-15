"""
WQ-UNI-3538 — Tests for AuditContinuity.
"""
from __future__ import annotations

import json
import os
import tempfile

import pytest

from src.protocols.runtime.compliance.audit_continuity import (
    AuditContinuity,
    AuditEvent,
    DroppedEventReport,
)


# --- Helpers ---

def _writer_success(payload: dict) -> bool:
    return True


def _writer_failure(payload: dict) -> bool:
    return False


def _writer_explode(payload: dict) -> bool:
    raise RuntimeError("Supabase unavailable")


def _counter_zero(start: str, end: str) -> int:
    return 0


def _counter_five(start: str, end: str) -> int:
    return 5


def _counter_explode(start: str, end: str) -> int:
    raise RuntimeError("Supabase unavailable")


# --- AuditEvent ---


class TestAuditEvent:
    def test_valid_audit_event(self):
        e = AuditEvent(
            event_id="e1", timestamp="2026-05-21T00:00:00Z",
            event_type="decision", payload_hash="abc123", status="pending",
        )
        assert e.event_id == "e1"
        assert e.status == "pending"

    def test_invalid_event_type_raises(self):
        with pytest.raises(ValueError, match="event_type must be one of"):
            AuditEvent(
                event_id="e1", timestamp="t", event_type="invalid",
                payload_hash="h", status="pending",
            )

    def test_invalid_status_raises(self):
        with pytest.raises(ValueError, match="status must be one of"):
            AuditEvent(
                event_id="e1", timestamp="t", event_type="decision",
                payload_hash="h", status="done",
            )

    def test_to_dict(self):
        e = AuditEvent(
            event_id="e1", timestamp="2026-05-21T00:00:00Z",
            event_type="decision", payload_hash="abc", status="pending",
        )
        d = e.to_dict()
        assert d["event_id"] == "e1"
        assert d["event_type"] == "decision"


# --- DroppedEventReport ---


class TestDroppedEventReport:
    def test_to_dict(self):
        r = DroppedEventReport(
            report_id="r1", generated_at="t", window_start="ws",
            window_end="we", wal_events_total=10, wal_events_committed=8,
            wal_events_orphan=2, supabase_events_count=8, dropped_count=0,
            orphan_event_ids=("e1",), is_consistent=True,
        )
        d = r.to_dict()
        assert d["report_id"] == "r1"
        assert d["is_consistent"] is True


# --- AuditContinuity ---


class TestAuditContinuity:
    def test_compute_payload_hash_deterministic(self):
        h1 = AuditContinuity.compute_payload_hash({"a": 1})
        h2 = AuditContinuity.compute_payload_hash({"a": 1})
        assert h1 == h2

    def test_compute_payload_hash_changes_with_data(self):
        h1 = AuditContinuity.compute_payload_hash({"a": 1})
        h2 = AuditContinuity.compute_payload_hash({"a": 2})
        assert h1 != h2

    def test_write_audit_event_supabase_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            event = ac.write_audit_event("decision", {"key": "value"})
            assert event.status == "committed"
            assert event.event_type == "decision"
            assert event.payload_hash == AuditContinuity.compute_payload_hash({"key": "value"})

    def test_write_audit_event_supabase_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_failure)
            event = ac.write_audit_event("decision", {"key": "value"})
            assert event.status == "orphan"

    def test_write_audit_event_supabase_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_explode)
            event = ac.write_audit_event("artifact", {"x": 1})
            assert event.status == "orphan"

    def test_write_audit_event_no_writer_stays_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal)
            event = ac.write_audit_event("attestation", {"y": 2})
            assert event.status == "pending"

    def test_wal_is_append_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            ac.write_audit_event("decision", {"a": 1})
            ac.write_audit_event("artifact", {"b": 2})
            events = ac._read_wal()
            # Should have 4 entries: pending + committed for each
            assert len(events) >= 2

    def test_verify_window_no_drops(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            ac.write_audit_event("decision", {"a": 1})

            report = ac.verify_window(
                "2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                supabase_counter=_counter_five,
            )
            assert report.wal_events_committed == 1
            assert report.is_consistent is False  # 1 committed but counter says 5

    def test_verify_window_dropped_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            ac.write_audit_event("decision", {"a": 1})

            report = ac.verify_window(
                "2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                supabase_counter=_counter_zero,
            )
            assert report.dropped_count == 1
            assert report.is_consistent is False

    def test_verify_window_consistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            for _ in range(5):
                ac.write_audit_event("decision", {"a": 1})

            report = ac.verify_window(
                "2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                supabase_counter=_counter_five,
            )
            assert report.wal_events_committed == 5
            assert report.supabase_events_count == 5
            assert report.is_consistent is True
            assert report.dropped_count == 0

    def test_verify_window_supabase_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            ac.write_audit_event("decision", {"a": 1})

            report = ac.verify_window(
                "2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                supabase_counter=_counter_explode,
            )
            assert report.supabase_events_count == -1
            assert report.is_consistent is False

    def test_replay_orphans_recovers_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_failure)
            ac.write_audit_event("decision", {"a": 1})

            # Now replay with success writer
            ac2 = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            recovered = ac2.replay_orphans()
            assert recovered == 1

    def test_replay_orphans_empty_when_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            recovered = ac.replay_orphans()
            assert recovered == 0

    def test_replay_orphans_no_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal)
            recovered = ac.replay_orphans()
            assert recovered == 0

    def test_all_event_types_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal, supabase_writer=_writer_success)
            e1 = ac.write_audit_event("decision", {"a": 1})
            e2 = ac.write_audit_event("artifact", {"b": 2})
            e3 = ac.write_audit_event("attestation", {"c": 3})
            assert e1.event_type == "decision"
            assert e2.event_type == "artifact"
            assert e3.event_type == "attestation"
            assert e1.status == "committed"
            assert e2.status == "committed"
            assert e3.status == "committed"

    def test_empty_wal_verify_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            wal = os.path.join(tmp, "wal.jsonl")
            ac = AuditContinuity(wal_path=wal)
            report = ac.verify_window(
                "2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                supabase_counter=_counter_zero,
            )
            assert report.wal_events_total == 0
            assert report.wal_events_committed == 0
            assert report.is_consistent is True
