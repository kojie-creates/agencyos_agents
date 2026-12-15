"""Tests for WQ-UNI-3291 anomaly detector."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pytest

from src.protocols.runtime.governance.intelligence.envelope import (
    GovernedAction, GovernedActionAssessment,
)
from src.protocols.runtime.governance.intelligence.consequence_classifier import Severity
from src.protocols.runtime.governance.intelligence.anomaly_detector import (
    AnomalyThresholds, ReviewerEvent, AnomalyFinding, AnomalyReport,
    detect_anomalies,
    KIND_APPROVAL_SPIKE, KIND_NEAR_THRESHOLD_ACTION, KIND_UNUSUAL_TOOL_CHAIN,
    KIND_RAPID_REVIEWER_APPROVAL, KIND_LOCAL_LAYER_BYPASS, KINDS,
)

T0 = datetime(2026, 5, 17, 12, 0, 0, tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _act(layer: str = "Local", actor: str = "u1", at: datetime = T0) -> GovernedAction:
    return GovernedAction(
        action_id="cur", actor_id=actor, request_ref="r",
        submitted_at=_iso(at), layer=layer,
    )


def _assessment(
    action_id: str, at: datetime, sev: str = "low",
    situation: dict | None = None, consequence: dict | None = None,
) -> GovernedActionAssessment:
    return GovernedActionAssessment(
        action_id=action_id, assessed_at=_iso(at),
        situation=situation or {"intent": "read", "action_type": "query",
                                  "target_system_class": "x"},
        consequence=consequence or {"summary": sev,
                                     "financial": "low", "care_safety": "low",
                                     "rights_access": "low", "security": "low"},
        uncertainty={}, conflict=None, anomaly=None, summary_severity=sev,
    )


# --- Quiet baseline ---
def test_empty_returns_quiet():
    r = detect_anomalies(_act(), [])
    assert r.is_quiet is True
    assert r.summary_severity is Severity.NONE
    assert r.findings == ()


def test_kinds_constant():
    assert set(KINDS) == {
        KIND_APPROVAL_SPIKE, KIND_NEAR_THRESHOLD_ACTION, KIND_UNUSUAL_TOOL_CHAIN,
        KIND_RAPID_REVIEWER_APPROVAL, KIND_LOCAL_LAYER_BYPASS,
    }


# --- Approval spike ---
def test_approval_spike_fires_at_threshold():
    recent = [_assessment(f"a{i}", T0 - timedelta(seconds=10*i), sev="elevated")
              for i in range(10)]
    r = detect_anomalies(_act(), recent)
    kinds = {f.kind for f in r.findings}
    assert KIND_APPROVAL_SPIKE in kinds


def test_approval_spike_no_fire_below_threshold():
    recent = [_assessment(f"a{i}", T0 - timedelta(seconds=10*i), sev="elevated")
              for i in range(5)]
    r = detect_anomalies(_act(), recent)
    kinds = {f.kind for f in r.findings}
    assert KIND_APPROVAL_SPIKE not in kinds


def test_approval_spike_outside_window_ignored():
    # All 10 are >5 minutes old
    recent = [_assessment(f"a{i}", T0 - timedelta(seconds=400 + 10*i), sev="elevated")
              for i in range(10)]
    r = detect_anomalies(_act(), recent)
    kinds = {f.kind for f in r.findings}
    assert KIND_APPROVAL_SPIKE not in kinds


def test_approval_spike_only_counts_high_severity():
    recent = [_assessment(f"a{i}", T0 - timedelta(seconds=10*i), sev="low")
              for i in range(20)]
    r = detect_anomalies(_act(), recent)
    kinds = {f.kind for f in r.findings}
    assert KIND_APPROVAL_SPIKE not in kinds


# --- Near threshold ---
def test_near_threshold_fires_when_current_is_one_below():
    # default policy_threshold=ELEVATED; summary=MODERATE; axis at MODERATE
    cur = _assessment("cur", T0, sev="moderate",
                      consequence={"summary": "moderate",
                                   "financial": "moderate", "care_safety": "low",
                                   "rights_access": "low", "security": "low"})
    r = detect_anomalies(_act(), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION in kinds


def test_near_threshold_no_fire_when_two_below():
    cur = _assessment("cur", T0, sev="low",
                      consequence={"summary": "low",
                                   "financial": "low", "care_safety": "low",
                                   "rights_access": "low", "security": "low"})
    r = detect_anomalies(_act(), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION not in kinds


def test_near_threshold_no_fire_when_at_or_above_threshold():
    cur = _assessment("cur", T0, sev="elevated",
                      consequence={"summary": "elevated",
                                   "financial": "elevated", "care_safety": "low",
                                   "rights_access": "low", "security": "low"})
    r = detect_anomalies(_act(), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION not in kinds


def test_near_threshold_no_fire_when_no_axis_at_summary():
    # summary=moderate but no axis is moderate -> no near
    cur = _assessment("cur", T0, sev="moderate",
                      consequence={"summary": "moderate",
                                   "financial": "low", "care_safety": "low",
                                   "rights_access": "low", "security": "low"})
    r = detect_anomalies(_act(), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION not in kinds


def test_near_threshold_skipped_when_no_current_assessment():
    other = _assessment("other", T0, sev="moderate")
    r = detect_anomalies(_act(), [other])
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION not in kinds


def test_near_threshold_handles_invalid_summary_field():
    cur = _assessment("cur", T0, sev="low",
                      consequence={"summary": "bizarre",
                                   "financial": "low", "care_safety": "low",
                                   "rights_access": "low", "security": "low"})
    r = detect_anomalies(_act(), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION not in kinds


def test_near_threshold_no_fire_when_margin_too_strict():
    cur = _assessment("cur", T0, sev="moderate",
                      consequence={"summary": "moderate",
                                   "financial": "moderate", "care_safety": "low",
                                   "rights_access": "low", "security": "low"})
    th = AnomalyThresholds(near_threshold_margin=2.0)  # impossible margin
    r = detect_anomalies(_act(), [cur], thresholds=th)
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION not in kinds


def test_near_threshold_handles_missing_summary_field():
    cur = GovernedActionAssessment(
        action_id="cur", assessed_at=_iso(T0),
        situation={"intent": "read"}, consequence={},
        uncertainty={}, conflict=None, anomaly=None, summary_severity="low",
    )
    r = detect_anomalies(_act(), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_NEAR_THRESHOLD_ACTION not in kinds


# --- Unusual tool chain ---
def test_unusual_tool_chain_fires_when_rare():
    # 100 common assessments, 1 current with rare chain
    common = [_assessment(f"a{i}", T0 - timedelta(seconds=i+1),
                          situation={"target_system_class": "common", "intent": "read",
                                     "action_type": "query"})
              for i in range(100)]
    cur = _assessment("cur", T0,
                      situation={"target_system_class": "rare", "intent": "delete",
                                 "action_type": "mutation"})
    r = detect_anomalies(_act(), common + [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_UNUSUAL_TOOL_CHAIN in kinds


def test_unusual_tool_chain_no_fire_when_common():
    common = [_assessment(f"a{i}", T0 - timedelta(seconds=i+1),
                          situation={"target_system_class": "x", "intent": "read",
                                     "action_type": "query"})
              for i in range(20)]
    cur = _assessment("cur", T0,
                      situation={"target_system_class": "x", "intent": "read",
                                 "action_type": "query"})
    r = detect_anomalies(_act(), common + [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_UNUSUAL_TOOL_CHAIN not in kinds


def test_unusual_tool_chain_skipped_when_no_current_in_recent():
    other = _assessment("other", T0,
                        situation={"target_system_class": "x", "intent": "read",
                                   "action_type": "query"})
    r = detect_anomalies(_act(), [other])
    kinds = {f.kind for f in r.findings}
    assert KIND_UNUSUAL_TOOL_CHAIN not in kinds


def test_unusual_tool_chain_no_recent_no_fire():
    r = detect_anomalies(_act(), [])
    kinds = {f.kind for f in r.findings}
    assert KIND_UNUSUAL_TOOL_CHAIN not in kinds


def test_unusual_tool_chain_only_current_no_baseline():
    cur = _assessment("cur", T0,
                      situation={"target_system_class": "x", "intent": "read",
                                 "action_type": "query"})
    r = detect_anomalies(_act(), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_UNUSUAL_TOOL_CHAIN not in kinds


# --- Rapid reviewer ---
def test_rapid_reviewer_fires_under_threshold():
    events = [ReviewerEvent(actor_id="r1",
                            submitted_at=_iso(T0),
                            approved_at=_iso(T0 + timedelta(seconds=2)))]
    r = detect_anomalies(_act(), [], reviewer_events=events)
    kinds = {f.kind for f in r.findings}
    assert KIND_RAPID_REVIEWER_APPROVAL in kinds


def test_rapid_reviewer_no_fire_above_threshold():
    events = [ReviewerEvent(actor_id="r1",
                            submitted_at=_iso(T0),
                            approved_at=_iso(T0 + timedelta(seconds=30)))]
    r = detect_anomalies(_act(), [], reviewer_events=events)
    kinds = {f.kind for f in r.findings}
    assert KIND_RAPID_REVIEWER_APPROVAL not in kinds


def test_rapid_reviewer_picks_fastest():
    events = [
        ReviewerEvent(actor_id="r1", submitted_at=_iso(T0), approved_at=_iso(T0 + timedelta(seconds=20))),
        ReviewerEvent(actor_id="r2", submitted_at=_iso(T0), approved_at=_iso(T0 + timedelta(seconds=1))),
    ]
    r = detect_anomalies(_act(), [], reviewer_events=events)
    finding = next(f for f in r.findings if f.kind == KIND_RAPID_REVIEWER_APPROVAL)
    assert finding.observed == pytest.approx(1.0)


def test_rapid_reviewer_no_events_no_fire():
    r = detect_anomalies(_act(), [], reviewer_events=())
    kinds = {f.kind for f in r.findings}
    assert KIND_RAPID_REVIEWER_APPROVAL not in kinds


# --- Local layer bypass ---
def test_local_bypass_fires():
    prior = _assessment("prior", T0 - timedelta(seconds=60), sev="elevated",
                        situation={"actor_id": "u1", "layer": "Enterprise"})
    r = detect_anomalies(_act(layer="Local", actor="u1"), [prior])
    kinds = {f.kind for f in r.findings}
    assert KIND_LOCAL_LAYER_BYPASS in kinds


def test_local_bypass_no_fire_when_not_local():
    prior = _assessment("prior", T0 - timedelta(seconds=60), sev="elevated",
                        situation={"actor_id": "u1", "layer": "Enterprise"})
    r = detect_anomalies(_act(layer="LAN", actor="u1"), [prior])
    kinds = {f.kind for f in r.findings}
    assert KIND_LOCAL_LAYER_BYPASS not in kinds


def test_local_bypass_no_fire_outside_window():
    prior = _assessment("prior", T0 - timedelta(seconds=3600), sev="elevated",
                        situation={"actor_id": "u1", "layer": "Enterprise"})
    r = detect_anomalies(_act(layer="Local", actor="u1"), [prior])
    kinds = {f.kind for f in r.findings}
    assert KIND_LOCAL_LAYER_BYPASS not in kinds


def test_local_bypass_no_fire_different_actor():
    prior = _assessment("prior", T0 - timedelta(seconds=60), sev="elevated",
                        situation={"actor_id": "other", "layer": "Enterprise"})
    r = detect_anomalies(_act(layer="Local", actor="u1"), [prior])
    kinds = {f.kind for f in r.findings}
    assert KIND_LOCAL_LAYER_BYPASS not in kinds


def test_local_bypass_no_fire_when_prior_low():
    prior = _assessment("prior", T0 - timedelta(seconds=60), sev="low",
                        situation={"actor_id": "u1", "layer": "Enterprise"})
    r = detect_anomalies(_act(layer="Local", actor="u1"), [prior])
    kinds = {f.kind for f in r.findings}
    assert KIND_LOCAL_LAYER_BYPASS not in kinds


def test_local_bypass_skips_self_action_id():
    cur = _assessment("cur", T0, sev="elevated",
                      situation={"actor_id": "u1", "layer": "Enterprise"})
    r = detect_anomalies(_act(layer="Local", actor="u1"), [cur])
    kinds = {f.kind for f in r.findings}
    assert KIND_LOCAL_LAYER_BYPASS not in kinds


# --- Threshold override + summary aggregation ---
def test_threshold_override():
    th = AnomalyThresholds(approval_spike_count=3, approval_spike_window_s=600)
    recent = [_assessment(f"a{i}", T0 - timedelta(seconds=30*i), sev="elevated")
              for i in range(4)]
    r = detect_anomalies(_act(), recent, thresholds=th)
    kinds = {f.kind for f in r.findings}
    assert KIND_APPROVAL_SPIKE in kinds


def test_summary_severity_is_max():
    recent = [_assessment(f"a{i}", T0 - timedelta(seconds=10*i), sev="elevated")
              for i in range(10)]
    events = [ReviewerEvent(actor_id="r1", submitted_at=_iso(T0),
                            approved_at=_iso(T0 + timedelta(seconds=1)))]
    r = detect_anomalies(_act(), recent, reviewer_events=events)
    assert r.summary_severity is Severity.ELEVATED


# --- Roundtrips ---
def test_report_roundtrip():
    r = detect_anomalies(_act(), [], reviewer_events=())
    r2 = AnomalyReport.from_dict(r.to_dict())
    assert r == r2


def test_finding_roundtrip():
    f = AnomalyFinding(kind=KIND_APPROVAL_SPIKE, severity=Severity.ELEVATED,
                       observed=12.0, baseline=10.0, detail="x")
    f2 = AnomalyFinding.from_dict(f.to_dict())
    assert f == f2


def test_naive_iso_timestamp_handled():
    a = GovernedAction(action_id="cur", actor_id="u1", request_ref="r",
                       submitted_at="2026-05-17T12:00:00", layer="Local")
    prior = _assessment("prior", T0 - timedelta(seconds=60), sev="elevated",
                        situation={"actor_id": "u1", "layer": "Enterprise"})
    # naive timestamp on action
    r = detect_anomalies(a, [prior])
    kinds = {f.kind for f in r.findings}
    assert KIND_LOCAL_LAYER_BYPASS in kinds
