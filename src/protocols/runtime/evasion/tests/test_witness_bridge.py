"""Tests for runtime.evasion.witness_bridge (WQ-UNI-3541)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from src.protocols.runtime.evasion.detector import EvasionEvent
from src.protocols.runtime.evasion.witness_bridge import EvasionWitnessBridge


def _make_event(anomaly_score: float = 0.30) -> EvasionEvent:
    return EvasionEvent(
        actor_id="test-actor",
        timestamp=1234567890.0,
        pattern="near_threshold",
        anomaly_score=anomaly_score,
        details="test evasion details",
    )


def _emit_evasion_event(**kwargs):
    """Lazy import wrapper to avoid triggering runtime.witness.__init__ chain."""
    from src.protocols.runtime.witness.emitter import emit_evasion_event as _fn

    return _fn(**kwargs)


def _emit_evasion_event_ack(**kwargs):
    """Lazy import wrapper to avoid triggering runtime.witness.__init__ chain."""
    from src.protocols.runtime.witness.emitter import emit_evasion_event_ack as _fn

    return _fn(**kwargs)


class TestEvasionWitnessBridge:
    def test_below_threshold_returns_none(self):
        bridge = EvasionWitnessBridge(min_score_for_witness=0.20)
        event = _make_event(anomaly_score=0.10)
        result = bridge.bridge(event)
        assert result is None

    def test_at_threshold_emits(self, tmp_path):
        witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
        bridge = EvasionWitnessBridge(
            min_score_for_witness=0.20,
            project_root=str(tmp_path),
        )
        event = _make_event(anomaly_score=0.20)
        result = bridge.bridge(event)
        assert result is not None
        assert witness_log.exists()
        with open(witness_log, "r", encoding="utf-8") as fh:
            data = json.loads(fh.readline())
        assert data["event_type"] == "evasion.detected"
        assert data["actor_id"] == "test-actor"
        assert data["anomaly_score"] == 0.20
        assert data["severity"] == "medium"
        assert data["pattern"] == "near_threshold"

    def test_above_threshold_emits(self, tmp_path):
        witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
        bridge = EvasionWitnessBridge(
            min_score_for_witness=0.20,
            project_root=str(tmp_path),
        )
        event = _make_event(anomaly_score=0.75)
        result = bridge.bridge(event)
        assert result is not None
        assert witness_log.exists()
        with open(witness_log, "r", encoding="utf-8") as fh:
            data = json.loads(fh.readline())
        assert data["event_type"] == "evasion.detected"
        assert data["severity"] == "critical"

    def test_event_has_all_required_fields(self, tmp_path):
        bridge = EvasionWitnessBridge(
            min_score_for_witness=0.20,
            project_root=str(tmp_path),
        )
        event = _make_event(anomaly_score=0.45)
        bridge.bridge(event)
        witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
        with open(witness_log, "r", encoding="utf-8") as fh:
            data = json.loads(fh.readline())
        required_fields = [
            "event_id",
            "event_type",
            "emitted_at",
            "emitted_by",
            "ticket_ref",
            "actor_id",
            "pattern",
            "anomaly_score",
            "severity",
            "details",
            "audit_record_id",
        ]
        for field in required_fields:
            assert field in data, f"Missing required field: {field}"

    def test_default_threshold_is_low_threshold(self):
        bridge = EvasionWitnessBridge()
        event = _make_event(anomaly_score=0.19)
        assert bridge.bridge(event) is None
        event2 = _make_event(anomaly_score=0.20)
        result = bridge.bridge(event2)
        assert result is not None

    def test_custom_threshold(self):
        bridge = EvasionWitnessBridge(min_score_for_witness=0.50)
        event_below = _make_event(anomaly_score=0.45)
        assert bridge.bridge(event_below) is None
        event_above = _make_event(anomaly_score=0.55)
        result = bridge.bridge(event_above)
        assert result is not None

    def test_fail_soft_on_filesystem_error(self):
        bridge = EvasionWitnessBridge(min_score_for_witness=0.20)
        event = _make_event(anomaly_score=0.50)
        # Patch the lazy import inside the bridge method
        with patch(
            "runtime.witness.emitter.emit_evasion_event",
            side_effect=OSError("disk full"),
        ):
            result = bridge.bridge(event)
            assert result is None


class TestEmitEvasionEvent:
    def test_emit_evasion_event_writes_to_log(self, tmp_path):
        witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
        event_id = _emit_evasion_event(
            actor_id="actor-1",
            pattern="malformed",
            anomaly_score=0.55,
            severity="high",
            details="malformed data: null_bytes",
            project_root=tmp_path,
        )
        assert event_id is not None
        assert witness_log.exists()
        with open(witness_log, "r", encoding="utf-8") as fh:
            data = json.loads(fh.readline())
        assert data["event_type"] == "evasion.detected"
        assert data["actor_id"] == "actor-1"
        assert data["pattern"] == "malformed"
        assert data["anomaly_score"] == 0.55
        assert data["severity"] == "high"
        assert data["details"] == "malformed data: null_bytes"
        assert data["ticket_ref"] == "WQ-UNI-3541"
        assert data["emitted_by"] == "runtime.evasion.witness_bridge"

    def test_emit_evasion_event_with_audit_record_id(self, tmp_path):
        event_id = _emit_evasion_event(
            actor_id="actor-1",
            pattern="probe_burst",
            anomaly_score=0.80,
            severity="critical",
            details="probe burst detected",
            audit_record_id="audit-123",
            project_root=tmp_path,
        )
        assert event_id is not None
        witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
        with open(witness_log, "r", encoding="utf-8") as fh:
            data = json.loads(fh.readline())
        assert data["audit_record_id"] == "audit-123"

    def test_emit_evasion_event_fail_soft(self, tmp_path):
        # Use a path that's actually a file to trigger a write error
        bad_dir = tmp_path / "bad"
        bad_dir.write_text("not a dir")
        event_id = _emit_evasion_event(
            actor_id="actor-1",
            pattern="near_threshold",
            anomaly_score=0.30,
            severity="medium",
            details="test",
            project_root=bad_dir,
        )
        assert event_id is not None

    def test_emit_evasion_event_ack_success(self, tmp_path):
        event_id, ack_ok = _emit_evasion_event_ack(
            actor_id="actor-1",
            pattern="near_threshold",
            anomaly_score=0.30,
            severity="medium",
            details="test ack",
            project_root=tmp_path,
            timeout=5.0,
        )
        assert event_id is not None
        assert ack_ok is True
        witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
        with open(witness_log, "r", encoding="utf-8") as fh:
            data = json.loads(fh.readline())
        assert data["event_type"] == "evasion.detected"

    def test_emit_evasion_event_ack_with_audit_record_id(self, tmp_path):
        event_id, ack_ok = _emit_evasion_event_ack(
            actor_id="actor-2",
            pattern="malformed",
            anomaly_score=0.60,
            severity="high",
            details="unicode surrogates",
            audit_record_id="audit-456",
            project_root=tmp_path,
        )
        assert ack_ok is True
        witness_log = tmp_path / "runtime_state" / "witness_events.jsonl"
        with open(witness_log, "r", encoding="utf-8") as fh:
            data = json.loads(fh.readline())
        assert data["audit_record_id"] == "audit-456"
