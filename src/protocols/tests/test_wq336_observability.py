"""
Tests for WQ-336 — System Observability & Runtime Metrics.

Covers:
  - RequestMetricsCollector: record(), track(), snapshot()
  - OperationMetrics: latency percentiles, error rate, throughput
  - CriticalEventLogger: emit(), read_recent()
  - get_metrics_summary() module-level helper
"""

from __future__ import annotations

import time
import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.metrics.collector import (
    RequestMetricsCollector,
    OperationMetrics,
    get_metrics_summary,
)
from src.protocols.runtime.metrics.event_logger import CriticalEventLogger, CriticalEventKind


# ---------------------------------------------------------------------------
# RequestMetricsCollector
# ---------------------------------------------------------------------------


class TestRequestMetricsCollector:
    def test_empty_snapshot_returns_empty_list(self):
        collector = RequestMetricsCollector()
        assert collector.snapshot() == []

    def test_single_record_produces_snapshot(self):
        collector = RequestMetricsCollector()
        collector.record("op_a", 25.0, success=True)
        snapshots = collector.snapshot()
        assert len(snapshots) == 1
        m = snapshots[0]
        assert isinstance(m, OperationMetrics)
        assert m.label == "op_a"
        assert m.total_calls == 1
        assert m.error_count == 0
        assert m.error_rate == 0.0
        assert m.latency_p50_ms == 25.0

    def test_error_record_counted(self):
        collector = RequestMetricsCollector()
        collector.record("op_b", 10.0, success=False)
        collector.record("op_b", 20.0, success=True)
        m = collector.snapshot("op_b")[0]
        assert m.total_calls == 2
        assert m.error_count == 1
        assert m.error_rate == pytest.approx(0.5)

    def test_multiple_labels_returned_sorted(self):
        collector = RequestMetricsCollector()
        collector.record("zzz", 1.0)
        collector.record("aaa", 2.0)
        labels = [s.label for s in collector.snapshot()]
        assert labels == ["aaa", "zzz"]

    def test_snapshot_by_label_filters_correctly(self):
        collector = RequestMetricsCollector()
        collector.record("x", 5.0)
        collector.record("y", 10.0)
        result = collector.snapshot("x")
        assert len(result) == 1
        assert result[0].label == "x"

    def test_snapshot_unknown_label_returns_empty(self):
        collector = RequestMetricsCollector()
        assert collector.snapshot("nonexistent") == []

    def test_latency_percentiles(self):
        collector = RequestMetricsCollector()
        # 100 samples from 1..100 ms
        for i in range(1, 101):
            collector.record("perf", float(i))
        m = collector.snapshot("perf")[0]
        assert m.latency_min_ms == pytest.approx(1.0)
        assert m.latency_max_ms == pytest.approx(100.0)
        # p50 should be ~50, p95 ~95, p99 ~99 (nearest-rank)
        assert 48.0 <= m.latency_p50_ms <= 52.0
        assert 93.0 <= m.latency_p95_ms <= 97.0
        assert 97.0 <= m.latency_p99_ms <= 100.0

    def test_track_context_manager_records_success(self):
        collector = RequestMetricsCollector()
        with collector.track("ctx_op"):
            time.sleep(0.001)  # small but non-zero
        m = collector.snapshot("ctx_op")[0]
        assert m.total_calls == 1
        assert m.error_count == 0
        assert m.latency_p50_ms is not None
        assert m.latency_p50_ms > 0.0

    def test_track_context_manager_records_failure_on_exception(self):
        collector = RequestMetricsCollector()
        with pytest.raises(ValueError):
            with collector.track("ctx_fail"):
                raise ValueError("boom")
        m = collector.snapshot("ctx_fail")[0]
        assert m.error_count == 1

    def test_to_dict_is_json_serialisable(self):
        import json
        collector = RequestMetricsCollector()
        collector.record("serial", 15.5)
        m = collector.snapshot("serial")[0]
        payload = m.to_dict()
        # Must not raise
        json.dumps(payload)
        assert payload["label"] == "serial"

    def test_labels_property(self):
        collector = RequestMetricsCollector()
        collector.record("beta", 1.0)
        collector.record("alpha", 2.0)
        assert collector.labels == ["alpha", "beta"]


# ---------------------------------------------------------------------------
# get_metrics_summary (module-level helper)
# ---------------------------------------------------------------------------


class TestGetMetricsSummary:
    def test_returns_dict_with_expected_keys(self):
        summary = get_metrics_summary()
        assert "collected_at" in summary
        assert "operations" in summary
        assert isinstance(summary["operations"], list)


# ---------------------------------------------------------------------------
# CriticalEventLogger
# ---------------------------------------------------------------------------


class TestCriticalEventLogger:
    def test_emit_returns_event_id(self, tmp_path):
        log = tmp_path / "events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        eid = logger.emit(CriticalEventKind.STARTUP, detail="test start")
        assert isinstance(eid, str) and len(eid) > 0

    def test_log_file_created_on_emit(self, tmp_path):
        log = tmp_path / "sub" / "events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        logger.emit(CriticalEventKind.GENERIC, detail="init")
        assert log.exists()

    def test_emitted_record_is_valid_json(self, tmp_path):
        import json
        log = tmp_path / "events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        logger.emit(CriticalEventKind.ERROR, detail="something failed")
        lines = log.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["kind"] == "error"
        assert record["detail"] == "something failed"
        assert "event_id" in record
        assert "timestamp" in record

    def test_multiple_emits_are_appended(self, tmp_path):
        log = tmp_path / "events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        logger.emit(CriticalEventKind.STARTUP)
        logger.emit(CriticalEventKind.HEALTH_DEGRADED, detail="cpu high")
        logger.emit(CriticalEventKind.SHUTDOWN)
        lines = log.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 3

    def test_read_recent_returns_reverse_chronological(self, tmp_path):
        import json
        log = tmp_path / "events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        for i in range(5):
            logger.emit(CriticalEventKind.GENERIC, detail=f"event_{i}")
        recent = logger.read_recent(limit=5)
        assert recent[0]["detail"] == "event_4"
        assert recent[-1]["detail"] == "event_0"

    def test_read_recent_respects_limit(self, tmp_path):
        log = tmp_path / "events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        for i in range(10):
            logger.emit(CriticalEventKind.GENERIC)
        recent = logger.read_recent(limit=3)
        assert len(recent) == 3

    def test_read_recent_empty_when_no_log(self, tmp_path):
        log = tmp_path / "missing_events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        assert logger.read_recent() == []

    def test_extra_fields_included_in_record(self, tmp_path):
        import json
        log = tmp_path / "events.jsonl"
        logger = CriticalEventLogger(log_path=log)
        logger.emit(CriticalEventKind.ERROR, extra={"exc_type": "RuntimeError", "trace": "..."})
        lines = log.read_text(encoding="utf-8").strip().splitlines()
        record = json.loads(lines[0])
        assert record["exc_type"] == "RuntimeError"

    def test_service_id_embedded_in_record(self, tmp_path):
        import json
        log = tmp_path / "events.jsonl"
        logger = CriticalEventLogger(log_path=log, service_id="test_svc")
        logger.emit(CriticalEventKind.STARTUP)
        record = json.loads(log.read_text(encoding="utf-8").strip())
        assert record["service_id"] == "test_svc"
