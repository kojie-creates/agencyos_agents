from __future__ import annotations
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional
from unittest.mock import MagicMock, patch
import pytest
from audit.schema import WorkflowAuditInput, WorkflowStep, InputSource, VerificationMethod, HandoffType
from src.protocols.runtime.governance_monitor.config import MonitoringConfig, OrgMonitoringConfig, PlanTier
from src.protocols.runtime.governance_monitor.schema import (
    MonitoringSnapshot, MonitoringAlert, MonitoringEvent, MonitoringEventKind, AlertSeverity
)
from src.protocols.runtime.governance_monitor.snapshot_store import SnapshotStore
from src.protocols.runtime.governance_monitor.alert_engine import AlertEngine, _compute_severity
from src.protocols.runtime.governance_monitor.monitor_loop import MonitorLoop, _detect_drift


def _make_step(step_id='s1'):
    return WorkflowStep(
        step_id=step_id, step_name='Test Step',
        input_source=InputSource.HUMAN_PROVIDED,
        input_fields=['field_a'], transformation='none',
        output_fields=['result'], output_consumer='downstream',
        verification_method=VerificationMethod.NONE,
        handoff_type=HandoffType.IMPLICIT, authority_binding=None,
    )

def _make_workflow(name='wf_a'):
    return WorkflowAuditInput(workflow_name=name, description='Test workflow', steps=[_make_step()])

def _make_snapshot(org_id, workflow_name, gap_labels, total_weight,
                   drift_detected=False, new_gaps=None, weight_delta=0.0):
    return MonitoringSnapshot(
        snapshot_id=str(uuid.uuid4()), org_id=org_id, workflow_name=workflow_name,
        gap_labels=gap_labels, total_weight=total_weight,
        assessed_at=datetime.now(timezone.utc).isoformat(),
        created_at=datetime.now(timezone.utc).isoformat(),
        new_gaps=new_gaps or [], weight_delta=weight_delta, drift_detected=drift_detected,
    )

class TestPollingLoopRunsAutonomously:
    def test_run_once_processes_due_workflows(self):
        events = []
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig(org_id='org_auto', plan_tier=PlanTier.PRO,
            workflow_names=['wf_auto'], frequency_override_seconds=60))
        fetcher_calls = []
        def fetcher(org_id, wf_name):
            fetcher_calls.append((org_id, wf_name))
            return _make_workflow(wf_name)
        loop = MonitorLoop(config=config, workflow_fetcher=fetcher, event_sink=events.append)
        loop.run_once(now=datetime.now(timezone.utc))
        assert ("org_auto", "wf_auto") in fetcher_calls
        kinds = [e.kind for e in events]
        assert MonitoringEventKind.CYCLE_START in kinds
        assert MonitoringEventKind.CYCLE_COMPLETE in kinds

    def test_run_once_skips_workflows_not_yet_due(self):
        calls = []
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig(org_id="org_skip", plan_tier=PlanTier.PRO,
            workflow_names=["wf_skip"], frequency_override_seconds=3600))
        loop = MonitorLoop(config=config, workflow_fetcher=lambda o, w: calls.append((o,w)) or _make_workflow(w))
        t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        loop.run_once(now=t0)
        n = len(calls)
        loop.run_once(now=t0 + timedelta(seconds=10))
        assert len(calls) == n

    def test_disabled_org_not_evaluated(self):
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig(org_id="org_off", plan_tier=PlanTier.FREE,
            workflow_names=["wf_x"], enabled=False))
        calls = []
        loop = MonitorLoop(config=config, workflow_fetcher=lambda o, w: calls.append((o,w)) or None)
        loop.run_once()
        assert calls == []

    def test_no_data_degrades_gracefully(self):
        events = []
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig(org_id="org_nd", plan_tier=PlanTier.FREE,
            workflow_names=["wf_nd"]))
        loop = MonitorLoop(config=config, workflow_fetcher=lambda o, w: None, event_sink=events.append)
        alerts = loop.run_once()
        assert alerts == []
        assert any(e.kind == MonitoringEventKind.NO_DATA for e in events)

class TestDriftDetection:
    def test_no_prior_no_drift(self):
        ng, delta, drift = _detect_drift(["gap_a"], 1.5, None)
        assert ng == [] and delta == 0.0 and drift is False

    def test_new_gap_detected(self):
        prior = _make_snapshot("o", "w", ["gap_a"], 1.0)
        ng, delta, drift = _detect_drift(["gap_a", "gap_b"], 2.0, prior)
        assert "gap_b" in ng and "gap_a" not in ng and drift is True

    def test_weight_increase_triggers_drift(self):
        prior = _make_snapshot("o", "w", ["gap_a"], 1.0)
        ng, delta, drift = _detect_drift(["gap_a"], 1.5, prior)
        assert ng == [] and delta > 0 and drift is True

    def test_same_state_no_drift(self):
        prior = _make_snapshot("o", "w", ["gap_a"], 1.0)
        _, _, drift = _detect_drift(["gap_a"], 1.0, prior)
        assert drift is False

    def test_loop_detects_new_gap_on_second_run(self):
        alerts = []
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig(org_id="org_d", plan_tier=PlanTier.ENTERPRISE,
            workflow_names=["wf_d"], frequency_override_seconds=1))
        r1 = MagicMock()
        r1.gap_summary = []
        r1.assessed_at = datetime.now(timezone.utc).isoformat()
        gm = MagicMock()
        gm.gap_label = "TRANSPARENCY_GAP"
        gm.total_weight = 1.5
        r2 = MagicMock()
        r2.gap_summary = [gm]
        r2.assessed_at = datetime.now(timezone.utc).isoformat()
        with patch("runtime.governance_monitor.monitor_loop.run_audit", side_effect=[r1, r2]):
            loop = MonitorLoop(config=config, workflow_fetcher=lambda o, w: _make_workflow(w),
                               alert_sink=alerts.append)
            t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
            loop.run_once(now=t0)
            loop.run_once(now=t0 + timedelta(seconds=2))
        assert len(alerts) == 1 and "TRANSPARENCY_GAP" in alerts[0].new_gaps

class TestOrgIsolation:
    def test_snapshot_store_isolates_orgs(self):
        store_data = {}
        store = SnapshotStore()
        snap_a = _make_snapshot("org_a", "wf", ["gap_a"], 1.0)
        snap_b = _make_snapshot("org_b", "wf", ["gap_b"], 2.0)
        with patch("runtime.governance_monitor.snapshot_store._load_org_file",
                   side_effect=lambda oid: store_data.get(oid, {})),              patch("runtime.governance_monitor.snapshot_store._save_org_file",
                   side_effect=lambda oid, d: store_data.__setitem__(oid, d)):
            store.save(snap_a)
            store.save(snap_b)
            la = store.get_latest("org_a", "wf")
            lb = store.get_latest("org_b", "wf")
        assert la is not None and la.org_id == "org_a" and la.gap_labels == ["gap_a"]
        assert lb is not None and lb.org_id == "org_b" and lb.gap_labels == ["gap_b"]

    def test_loop_orgs_do_not_share_state(self):
        by_org = {"org_x": [], "org_y": []}
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig(org_id="org_x", plan_tier=PlanTier.PRO,
            workflow_names=["wf"], frequency_override_seconds=1))
        config.add_org(OrgMonitoringConfig(org_id="org_y", plan_tier=PlanTier.PRO,
            workflow_names=["wf"], frequency_override_seconds=1))
        gx = MagicMock(); gx.gap_label = "GAP_X"; gx.total_weight = 1.0
        rwg = MagicMock(); rwg.gap_summary = [gx]; rwg.assessed_at = datetime.now(timezone.utc).isoformat()
        cl = MagicMock(); cl.gap_summary = []; cl.assessed_at = datetime.now(timezone.utc).isoformat()
        def sink(a): by_org[a.org_id].append(a)
        with patch("runtime.governance_monitor.monitor_loop.run_audit",
                   side_effect=[cl, cl, rwg, cl]):
            loop = MonitorLoop(config=config, workflow_fetcher=lambda o,w: _make_workflow(w), alert_sink=sink)
            t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
            loop.run_once(now=t0)
            loop.run_once(now=t0 + timedelta(seconds=2))
        assert len(by_org["org_x"]) == 1 and len(by_org["org_y"]) == 0

    def test_config_returns_correct_org(self):
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig("org_aa", PlanTier.FREE, []))
        config.add_org(OrgMonitoringConfig("org_bb", PlanTier.ENTERPRISE, []))
        assert config.get_org("org_aa").plan_tier == PlanTier.FREE
        assert config.get_org("org_bb").plan_tier == PlanTier.ENTERPRISE
        assert config.get_org("org_cc") is None

class TestAlertGeneration:
    def test_no_alert_when_no_drift(self):
        engine = AlertEngine()
        snap = _make_snapshot("o", "w", ["g"], 1.0, drift_detected=False)
        assert engine.evaluate(snap) is None

    def test_alert_returned_when_drift(self):
        engine = AlertEngine()
        snap = _make_snapshot("org1", "wf1", ["g_a", "g_b"], 2.0,
            drift_detected=True, new_gaps=["g_b"], weight_delta=1.0)
        alert = engine.evaluate(snap)
        assert alert is not None and isinstance(alert, MonitoringAlert)
        assert alert.org_id == "org1" and "g_b" in alert.new_gaps

    def test_severity_scales_with_gap_count(self):
        assert _compute_severity(["a","b","c","d","e"], 0.0) == AlertSeverity.CRITICAL
        assert _compute_severity(["a","b","c"], 0.0) == AlertSeverity.HIGH
        assert _compute_severity(["a"], 0.0) == AlertSeverity.MEDIUM
        assert _compute_severity([], 0.5) == AlertSeverity.MEDIUM
        assert _compute_severity([], 0.0) == AlertSeverity.LOW

    def test_alert_has_valid_uuid_and_timestamp(self):
        engine = AlertEngine()
        snap = _make_snapshot("o", "w", ["g"], 0.5,
            drift_detected=True, new_gaps=["g"], weight_delta=0.5)
        alert = engine.evaluate(snap)
        assert alert is not None
        uuid.UUID(alert.alert_id)
        datetime.fromisoformat(alert.triggered_at)

    def test_alert_sink_called_on_drift(self):
        received = []
        config = MonitoringConfig()
        config.add_org(OrgMonitoringConfig(org_id="org_s", plan_tier=PlanTier.ENTERPRISE,
            workflow_names=["wf_s"], frequency_override_seconds=1))
        g1 = MagicMock(); g1.gap_label = "GAP_A"; g1.total_weight = 0.5
        g2 = MagicMock(); g2.gap_label = "GAP_NEW"; g2.total_weight = 0.5
        r1 = MagicMock(); r1.gap_summary = [g1]; r1.assessed_at = datetime.now(timezone.utc).isoformat()
        r2 = MagicMock(); r2.gap_summary = [g1, g2]; r2.assessed_at = datetime.now(timezone.utc).isoformat()
        with patch("runtime.governance_monitor.monitor_loop.run_audit", side_effect=[r1, r2]):
            loop = MonitorLoop(config=config, workflow_fetcher=lambda o,w: _make_workflow(w),
                               alert_sink=received.append)
            t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
            loop.run_once(now=t0)
            loop.run_once(now=t0 + timedelta(seconds=2))
        assert len(received) == 1 and "GAP_NEW" in received[0].new_gaps

    def test_plan_tier_frequencies(self):
        assert OrgMonitoringConfig("o", PlanTier.FREE, []).poll_interval_seconds == 3600
        assert OrgMonitoringConfig("o", PlanTier.PRO, []).poll_interval_seconds == 900
        assert OrgMonitoringConfig("o", PlanTier.ENTERPRISE, []).poll_interval_seconds == 300
        assert OrgMonitoringConfig("o", PlanTier.FREE, [], frequency_override_seconds=120).poll_interval_seconds == 120
