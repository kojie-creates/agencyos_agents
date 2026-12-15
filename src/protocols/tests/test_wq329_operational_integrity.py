"""
WQ-329 - Operational integrity monitor tests.

Covers the nine QA gates:
    1. Score aggregation uses weighted sub-scores and banker's rounding to 4dp.
    2. Band classification honours thresholds (0.90 / 0.70) at boundaries.
    3. sample_failure_rate & sample_missing_log_rate clamp and handle zero.
    4. sample_config_validity reflects DeploymentContract validation outcome.
    5. IntegrityMonitor.sample_once clears the pending window after sampling.
    6. IntegrityMonitor attestations include env id, org id, deployment mode.
    7. AttestationStore is append-only; get_latest returns the last record.
    8. IntegrityMonitor emits HIGH alert on DEGRADED, CRITICAL on CRITICAL,
       no alert on HEALTHY.
    9. MonitoringAlert is constructed directly (no alert_engine dependency).
"""

from __future__ import annotations

import inspect
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.deployment.contract import DeploymentContract, DeploymentMode
from src.protocols.runtime.deployment.metadata import EnvironmentMetadata
from src.protocols.runtime.governance_monitor.schema import AlertSeverity, MonitoringAlert
from src.protocols.runtime.operational_integrity import (
    AttestationStore,
    IntegrityAttestation,
    IntegrityBand,
    IntegrityMonitor,
    IntegrityMonitorConfig,
    IntegritySubScores,
    classify_band,
    clamp01,
    compute_integrity_score,
    sample_config_validity,
    sample_failure_rate,
    sample_missing_log_rate,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def _single_org_contract() -> DeploymentContract:
    return DeploymentContract(
        deployment_mode=DeploymentMode.single_org,
        org_isolation=True,
        data_separation=True,
        environment_scoped=True,
        cross_org_access_allowed=False,
    )


def _single_org_metadata() -> EnvironmentMetadata:
    return EnvironmentMetadata(
        environment_id="test-env",
        deployment_mode=DeploymentMode.single_org,
        org_id="acme",
    )


def _invalid_multi_org_contract() -> DeploymentContract:
    # deliberately invalid: multi-org without isolation/separation
    return DeploymentContract(
        deployment_mode=DeploymentMode.multi_org,
        org_isolation=False,
        data_separation=False,
        environment_scoped=True,
        cross_org_access_allowed=False,
    )


def _frozen_clock() -> datetime:
    return datetime(2026, 4, 13, 12, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Gate 1 - score aggregation
# ---------------------------------------------------------------------------


def test_compute_integrity_score_weighted_and_rounded():
    cfg = IntegrityMonitorConfig(
        failure_weight=0.4,
        missing_log_weight=0.3,
        config_weight=0.3,
    )
    subs = IntegritySubScores(
        failure_rate_score=1.0,
        missing_log_rate_score=0.5,
        config_validity_score=0.8,
    )
    # 0.4*1.0 + 0.3*0.5 + 0.3*0.8 = 0.79
    assert compute_integrity_score(subs, cfg) == 0.79


def test_compute_integrity_score_banker_rounding_half_even():
    # Choose inputs that force a half-case at 4dp.
    cfg = IntegrityMonitorConfig(
        failure_weight=1.0, missing_log_weight=0.0, config_weight=0.0,
    )
    subs = IntegritySubScores(
        failure_rate_score=0.12345,  # exactly halfway at 4dp
        missing_log_rate_score=0.0,
        config_validity_score=0.0,
    )
    result = compute_integrity_score(subs, cfg)
    # Half-even rounds 0.12345 -> 0.1234 (4 is even)
    assert result == 0.1234


def test_compute_integrity_score_renormalises_weights():
    cfg = IntegrityMonitorConfig(
        failure_weight=2.0, missing_log_weight=2.0, config_weight=2.0,
    )
    subs = IntegritySubScores(0.6, 0.6, 0.6)
    assert compute_integrity_score(subs, cfg) == 0.6


def test_compute_integrity_score_clamps_sub_scores():
    cfg = IntegrityMonitorConfig()
    subs = IntegritySubScores(
        failure_rate_score=5.0,
        missing_log_rate_score=-3.0,
        config_validity_score=0.5,
    )
    # clamped: 1.0, 0.0, 0.5
    # 0.4*1.0 + 0.3*0.0 + 0.3*0.5 = 0.55
    assert compute_integrity_score(subs, cfg) == 0.55


# ---------------------------------------------------------------------------
# Gate 2 - band classification boundaries
# ---------------------------------------------------------------------------


def test_classify_band_thresholds():
    assert classify_band(0.90) == IntegrityBand.HEALTHY
    assert classify_band(0.8999) == IntegrityBand.DEGRADED
    assert classify_band(0.70) == IntegrityBand.DEGRADED
    assert classify_band(0.6999) == IntegrityBand.CRITICAL
    assert classify_band(0.0) == IntegrityBand.CRITICAL
    assert classify_band(1.0) == IntegrityBand.HEALTHY


def test_clamp01_handles_extremes():
    assert clamp01(-1.0) == 0.0
    assert clamp01(2.0) == 1.0
    assert clamp01(0.5) == 0.5
    assert clamp01(float("nan")) == 0.0


# ---------------------------------------------------------------------------
# Gate 3 - failure / missing log collectors
# ---------------------------------------------------------------------------


def test_sample_failure_rate_zero_total_is_healthy():
    assert sample_failure_rate(0, 0) == 1.0
    assert sample_failure_rate(5, 0) == 1.0


def test_sample_failure_rate_clamping():
    assert sample_failure_rate(0, 10) == 1.0
    assert sample_failure_rate(10, 10) == 0.0
    assert sample_failure_rate(20, 10) == 0.0  # clamped
    assert sample_failure_rate(-1, 10) == 1.0
    assert sample_failure_rate(3, 10) == pytest.approx(0.7)


def test_sample_missing_log_rate_zero_expected_is_healthy():
    assert sample_missing_log_rate(0, 0) == 1.0
    assert sample_missing_log_rate(4, 0) == 1.0


def test_sample_missing_log_rate_clamping():
    assert sample_missing_log_rate(2, 10) == pytest.approx(0.8)
    assert sample_missing_log_rate(100, 10) == 0.0


# ---------------------------------------------------------------------------
# Gate 4 - config validity collector
# ---------------------------------------------------------------------------


def test_sample_config_validity_passes_on_valid_single_org():
    score = sample_config_validity(_single_org_contract(), _single_org_metadata())
    assert score == 1.0


def test_sample_config_validity_drops_on_invalid_contract():
    meta = EnvironmentMetadata(
        environment_id="default",
        deployment_mode=DeploymentMode.multi_org,
        org_id=None,
    )
    score = sample_config_validity(_invalid_multi_org_contract(), meta)
    assert 0.0 <= score < 1.0


# ---------------------------------------------------------------------------
# Gate 5 - monitor.sample_once resets the pending window
# ---------------------------------------------------------------------------


def test_sample_once_resets_pending_window():
    mon = IntegrityMonitor(
        config=IntegrityMonitorConfig(),
        contract=_single_org_contract(),
        metadata=_single_org_metadata(),
        clock=_frozen_clock,
    )
    for _ in range(10):
        mon.record_failure(failed=True)
        mon.record_log_expectation(missing=True)
    first = mon.sample_once()
    assert first.sub_scores.failure_rate_score == 0.0
    assert first.sub_scores.missing_log_rate_score == 0.0

    # Window cleared - next sample has no failures/missing logs recorded.
    second = mon.sample_once()
    assert second.sub_scores.failure_rate_score == 1.0
    assert second.sub_scores.missing_log_rate_score == 1.0


# ---------------------------------------------------------------------------
# Gate 6 - attestation metadata
# ---------------------------------------------------------------------------


def test_attestation_includes_env_org_and_mode():
    mon = IntegrityMonitor(
        config=IntegrityMonitorConfig(),
        contract=_single_org_contract(),
        metadata=_single_org_metadata(),
        clock=_frozen_clock,
    )
    att = mon.sample_once()
    assert att.environment_id == "test-env"
    assert att.org_id == "acme"
    assert att.deployment_mode == DeploymentMode.single_org.value
    assert att.sampled_at == _frozen_clock().isoformat()
    assert isinstance(att.band, IntegrityBand)
    # to_dict round-trip sanity
    d = att.to_dict()
    assert d["environment_id"] == "test-env"
    assert d["deployment_mode"] == "single-org"
    assert d["band"] == att.band.value


# ---------------------------------------------------------------------------
# Gate 7 - AttestationStore append-only
# ---------------------------------------------------------------------------


def test_attestation_store_is_append_only(tmp_path: Path):
    store = AttestationStore(tmp_path / "att.jsonl")
    assert not hasattr(store, "update")
    assert not hasattr(store, "delete")
    assert not hasattr(store, "replace")
    # Public method inventory must not contain mutating verbs besides append.
    public = [
        n for n, _ in inspect.getmembers(store, predicate=lambda x: callable(x))
        if not n.startswith("_")
    ]
    forbidden = {"update", "delete", "remove", "replace", "overwrite", "clear"}
    assert forbidden.isdisjoint(set(public)), public


def test_attestation_store_append_and_get_latest(tmp_path: Path):
    path = tmp_path / "att.jsonl"
    store = AttestationStore(path)
    assert store.get_latest() is None

    mon = IntegrityMonitor(
        config=IntegrityMonitorConfig(),
        contract=_single_org_contract(),
        metadata=_single_org_metadata(),
        store=store,
        clock=_frozen_clock,
    )
    a1 = mon.sample_once()
    mon.record_failure(True)
    mon.record_failure(False)
    a2 = mon.sample_once()

    latest = store.get_latest()
    assert latest is not None
    assert latest.attestation_id == a2.attestation_id
    assert latest.attestation_id != a1.attestation_id

    # JSONL: two lines, each a valid JSON object
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2
    for ln in lines:
        obj = json.loads(ln)
        assert "attestation_id" in obj
        assert "score" in obj


# ---------------------------------------------------------------------------
# Gate 8 - alert severity mapping
# ---------------------------------------------------------------------------


def _run_monitor_with_score(target_score: float) -> list[MonitoringAlert]:
    """
    Drive a monitor so the aggregated score lands in a chosen band.
    We use the failure-rate sub-score alone (weight=1.0) to get a clean
    score equal to (total-failures)/total.
    """
    captured: list[MonitoringAlert] = []
    cfg = IntegrityMonitorConfig(
        failure_weight=1.0, missing_log_weight=0.0, config_weight=0.0,
    )
    mon = IntegrityMonitor(
        config=cfg,
        contract=_single_org_contract(),
        metadata=_single_org_metadata(),
        alert_sink=captured.append,
        clock=_frozen_clock,
    )
    total = 100
    failures = int(round((1.0 - target_score) * total))
    for i in range(total):
        mon.record_failure(failed=(i < failures))
    mon.sample_once()
    return captured


def test_healthy_emits_no_alert():
    alerts = _run_monitor_with_score(0.95)
    assert alerts == []


def test_degraded_emits_high_severity():
    alerts = _run_monitor_with_score(0.80)
    assert len(alerts) == 1
    assert alerts[0].severity == AlertSeverity.HIGH
    assert alerts[0].workflow_name == "operational_integrity"
    assert alerts[0].snapshot_id  # linked to attestation


def test_critical_emits_critical_severity():
    alerts = _run_monitor_with_score(0.50)
    assert len(alerts) == 1
    assert alerts[0].severity == AlertSeverity.CRITICAL


# ---------------------------------------------------------------------------
# Gate 9 - alerts constructed directly (no alert_engine dependency)
# ---------------------------------------------------------------------------


def test_monitor_module_does_not_import_alert_engine():
    import runtime.operational_integrity.monitor as monitor_mod

    src = Path(monitor_mod.__file__).read_text(encoding="utf-8")
    # Reject any import line that pulls in alert_engine.
    for line in src.splitlines():
        stripped = line.strip()
        if stripped.startswith("import ") or stripped.startswith("from "):
            assert "alert_engine" not in stripped, (
                "IntegrityMonitor must construct MonitoringAlert directly, "
                "not via runtime.governance_monitor.alert_engine."
            )
    # But MonitoringAlert must be the type emitted.
    alerts = _run_monitor_with_score(0.50)
    assert isinstance(alerts[0], MonitoringAlert)
