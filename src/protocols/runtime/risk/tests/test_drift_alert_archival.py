"""Tests for DriftAlert → receipt-archival adapter.

WQ-UNI-3400 (REQ-3400-001, REQ-3400-002, REQ-3400-003).
"""
from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from src.protocols.runtime.governance.infrastructure.receipt_archival import (
    archive_window,
)
from src.protocols.runtime.governance.infrastructure.retention_policy import RetentionPolicy
from src.protocols.runtime.governance.infrastructure.store import InfrastructureStore
from src.protocols.runtime.risk import RiskLevel
from src.protocols.runtime.risk.drift_alert_receipt_adapter import (
    DRIFT_ALERT_KIND,
    archive_drift_alerts,
    drift_alert_to_receipt,
)
from src.protocols.runtime.risk.drift_detector import DriftAlert, DriftDetector, DriftType


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class _MockSnapshotStore:
    def __init__(self, latest, previous):
        self._latest = latest
        self._previous = previous

    def get_latest(self):
        return self._latest

    def get_previous(self):
        return self._previous


def _alert(
    *,
    alert_id: str = "alert-001",
    control_id: str = "CTRL-001",
    framework_id: str = "SOC2_TSC",
    drift_type: DriftType = DriftType.EFFECTIVENESS_DECAY,
    detected_at: str = "2026-05-18T00:00:00+00:00",
) -> DriftAlert:
    return DriftAlert(
        alert_id=alert_id,
        control_id=control_id,
        framework_id=framework_id,
        drift_type=drift_type,
        previous_value=0.9,
        current_value=0.7,
        magnitude=0.2,
        detected_at=detected_at,
        severity=RiskLevel.HIGH,
    )


@pytest.fixture
def tmp_store(tmp_path: Path) -> InfrastructureStore:
    return InfrastructureStore(base_path=tmp_path)


# ---------------------------------------------------------------------------
# REQ-3400-001: adapter exists, emits kind=drift_alert
# ---------------------------------------------------------------------------


class TestAdapter:
    def test_kind_is_drift_alert(self):
        receipt = drift_alert_to_receipt(_alert())
        assert receipt["kind"] == DRIFT_ALERT_KIND
        assert DRIFT_ALERT_KIND == "drift_alert"

    def test_receipt_id_maps_from_alert_id(self):
        receipt = drift_alert_to_receipt(_alert(alert_id="abc-123"))
        assert receipt["receipt_id"] == "abc-123"

    def test_recorded_at_maps_from_detected_at(self):
        receipt = drift_alert_to_receipt(
            _alert(detected_at="2026-05-18T12:34:56+00:00")
        )
        assert receipt["recorded_at"] == "2026-05-18T12:34:56+00:00"

    def test_defaults_sync_and_ack_true(self):
        receipt = drift_alert_to_receipt(_alert())
        assert receipt["is_synced"] is True
        assert receipt["is_acknowledged"] is True

    def test_flags_overridable(self):
        receipt = drift_alert_to_receipt(
            _alert(), is_synced=False, is_acknowledged=False
        )
        assert receipt["is_synced"] is False
        assert receipt["is_acknowledged"] is False

    def test_payload_contains_full_alert(self):
        receipt = drift_alert_to_receipt(_alert(alert_id="x"))
        payload = receipt["payload"]
        assert payload["alert_id"] == "x"
        assert payload["drift_type"] == DriftType.EFFECTIVENESS_DECAY.value
        assert payload["severity"] == RiskLevel.HIGH.value


# ---------------------------------------------------------------------------
# REQ-3400-002: integration — detect → archive → readback has drift_alert
# ---------------------------------------------------------------------------


class TestArchivalIntegration:
    def test_archive_window_accepts_adapter_output(self, tmp_store):
        alerts = [_alert(alert_id="a1"), _alert(alert_id="a2")]
        manifest = archive_drift_alerts(
            alerts, window_key="2026Q2-drift", store=tmp_store
        )
        assert manifest.record_count == 2

        # Readback the gzipped archive and confirm kind=drift_alert.
        with gzip.open(manifest.archive_path, "rb") as f:
            lines = [json.loads(line) for line in f.read().decode().splitlines() if line.strip()]
        assert len(lines) == 2
        assert all(line["kind"] == "drift_alert" for line in lines)
        assert {line["receipt_id"] for line in lines} == {"a1", "a2"}

    def test_full_detect_to_archive_pipeline(self, tmp_store):
        previous = [{
            "control_id": "CTRL-X",
            "framework_id": "EU_AI_ACT",
            "effectiveness_score": 0.90,
            "coverage_gap_risk": 0.10,
            "violation_severity": 0.05,
            "attestation_freshness": 0.95,
            "composite_risk": 0.15,
        }]
        latest = [{
            "control_id": "CTRL-X",
            "framework_id": "EU_AI_ACT",
            "effectiveness_score": 0.40,  # decay 0.50 > 0.10 threshold
            "coverage_gap_risk": 0.10,
            "violation_severity": 0.05,
            "attestation_freshness": 0.95,
            "composite_risk": 0.60,
        }]
        store = _MockSnapshotStore(latest=latest, previous=previous)
        detector = DriftDetector(snapshot_store=store)
        alerts = detector.detect()
        assert len(alerts) == 1
        assert alerts[0].drift_type == DriftType.EFFECTIVENESS_DECAY

        manifest = archive_drift_alerts(
            alerts, window_key="pipeline-window", store=tmp_store
        )
        with gzip.open(manifest.archive_path, "rb") as f:
            payloads = [json.loads(line) for line in f.read().decode().splitlines() if line.strip()]
        assert len(payloads) == 1
        assert payloads[0]["kind"] == "drift_alert"
        assert payloads[0]["payload"]["drift_type"] == "effectiveness_decay"

    def test_archive_window_idempotent_on_window_key(self, tmp_store):
        alerts = [_alert(alert_id="dup")]
        m1 = archive_drift_alerts(alerts, window_key="dup-win", store=tmp_store)
        m2 = archive_drift_alerts(alerts, window_key="dup-win", store=tmp_store)
        # archive_window REQ 3297-R4: re-invocation returns the existing manifest.
        assert m1.sha256 == m2.sha256
        assert m1.record_count == m2.record_count == 1

    def test_explicit_policy_threaded(self, tmp_store):
        alerts = [_alert()]
        policy = RetentionPolicy(default_days=180)
        manifest = archive_drift_alerts(
            alerts,
            window_key="explicit-policy",
            policy=policy,
            store=tmp_store,
        )
        assert manifest.policy_snapshot["default_days"] == 180

    def test_empty_alerts_produces_empty_archive(self, tmp_store):
        manifest = archive_drift_alerts(
            [], window_key="empty-win", store=tmp_store
        )
        assert manifest.record_count == 0
