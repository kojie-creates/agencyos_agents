# coding: utf-8
# WQ-UNI-210
"""
tests -- runtime.compliance.eu_ai_act.art72_post_market_monitoring (WQ-UNI-210)

Covers:
    - Schema immutability (frozen dataclasses)
    - Engine construction and thread-safe state
    - Monitoring plan registration + supersede semantics
    - Telemetry collection with PII-discipline and validation
    - Adapter surfaces: exception_analytics, drift_detection, EVF
    - Art-73 serious-incident report assembly with 15-day deadline
    - supersede_incident_report + mark_authority_notified immutability
    - Art-9 trigger_review round-trip
    - WQ-UNI-204 region/jurisdiction propagation on every append_event
    - Regulator-readable package generation
"""

from __future__ import annotations

import dataclasses
import hashlib
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring import (
    ART72PostMarketMonitoringEngine,
    ART73_REPORTING_WINDOW_DAYS,
    _compute_reportable_deadline,
)
from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring_schema import (
    ART72MonitoringPackage,
    IncidentSeverity,
    MonitoringPlan,
    REPORTABLE_SEVERITIES,
    SeriousIncidentReport,
    TelemetryRecord,
    TelemetrySourceKind,
)


# ---------------------------------------------------------------------------
# In-memory ImmutableEventLog mocks (mirrors WQ-UNI-206 pattern)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _MockEventRecord:
    event_id: str
    trace_id: str
    turn_number: int
    sequence: int
    event_type: str
    payload: dict
    timestamp: str
    region: str
    jurisdiction: str


class MockImmutableEventLog:
    """Permissive mock accepting any region/jurisdiction (including empty)."""

    def __init__(self) -> None:
        self._events: list = []
        self._lock = threading.Lock()

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        ai_system_id: str = "test-system",
        event_id: str | None = None,
    ) -> str:
        import uuid as _uuid
        eid = event_id or str(_uuid.uuid4())
        record = _MockEventRecord(
            event_id=eid,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=dict(payload),
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=region,
            jurisdiction=jurisdiction,
        )
        with self._lock:
            self._events.append(record)
        return eid

    def get_events(self, trace_id: str | None = None) -> list:
        with self._lock:
            events = list(self._events)
        if trace_id is not None:
            events = [e for e in events if e.trace_id == trace_id]
        return events


class FailClosedMockImmutableEventLog(MockImmutableEventLog):
    """Mock that emulates WQ-UNI-204 fail-closed behavior on empty bindings."""

    def append_event(self, trace_id, turn_number, sequence, event_type, payload,
                     *, region="EU", jurisdiction="EU", ai_system_id: str = "test-system", event_id=None):
        if not region or not jurisdiction:
            raise RuntimeError(
                "WQ-UNI-204 jurisdiction boundary violation: "
                f"region={region!r} jurisdiction={jurisdiction!r}"
            )
        return super().append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            region=region,
            jurisdiction=jurisdiction,
            event_id=event_id,
        )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def event_log() -> MockImmutableEventLog:
    return MockImmutableEventLog()


@pytest.fixture
def engine(event_log: MockImmutableEventLog) -> ART72PostMarketMonitoringEngine:
    return ART72PostMarketMonitoringEngine(
        event_log=event_log,  # type: ignore[arg-type]
        provider_name="Acme AI Ltd",
        system_id="sys-art72-test-001",
    )


# ---------------------------------------------------------------------------
# Schema: immutability
# ---------------------------------------------------------------------------

def test_telemetry_record_is_frozen() -> None:
    rec = TelemetryRecord(
        record_id="r1",
        source=TelemetrySourceKind.FIELD_REPORT,
        observed_at="2026-04-16T00:00:00+00:00",
        summary="summary",
        severity=0.5,
        payload_hash="hash",
        trace_id="t",
        entry_hash="h",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        rec.summary = "mutated"  # type: ignore[misc]


def test_monitoring_plan_is_frozen() -> None:
    plan = MonitoringPlan(
        plan_id="p1",
        ai_system_id="s",
        provider_name="p",
        data_collection_sources=(TelemetrySourceKind.DRIFT_DETECTION,),
        collection_cadence="continuous",
        performance_metrics=("accuracy",),
        thresholds=(("accuracy", 0.9),),
        reportable_incident_types=("safety_breach",),
        art9_feedback_channel=True,
        created_at="2026-04-16T00:00:00+00:00",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.collection_cadence = "daily"  # type: ignore[misc]


def test_serious_incident_report_is_frozen() -> None:
    report = SeriousIncidentReport(
        report_id="r",
        ai_system_id="s",
        provider_name="p",
        incident_type="harm",
        description="d",
        circumstances="c",
        corrective_actions="",
        severity=IncidentSeverity.SERIOUS,
        detected_at="2026-04-16T00:00:00+00:00",
        reportable_deadline="2026-05-01T00:00:00+00:00",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        report.corrective_actions = "patched"  # type: ignore[misc]


def test_reportable_severities_set_is_exactly_serious_and_critical() -> None:
    assert REPORTABLE_SEVERITIES == frozenset({
        IncidentSeverity.SERIOUS,
        IncidentSeverity.CRITICAL,
    })


# ---------------------------------------------------------------------------
# Plan registration + supersede
# ---------------------------------------------------------------------------

def test_register_monitoring_plan_creates_active_plan(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    plan = engine.register_monitoring_plan(
        data_collection_sources=(TelemetrySourceKind.EXCEPTION_ANALYTICS,),
        collection_cadence="continuous",
        performance_metrics=("accuracy", "precision"),
        thresholds=(("accuracy", 0.9),),
        reportable_incident_types=("harm_event",),
        art9_feedback_channel=True,
    )
    assert plan.superseded_by is None
    assert plan.entry_hash != ""
    assert plan.ai_system_id == "sys-art72-test-001"
    assert plan.provider_name == "Acme AI Ltd"
    assert TelemetrySourceKind.EXCEPTION_ANALYTICS in plan.data_collection_sources


def test_register_second_plan_supersedes_first(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    p1 = engine.register_monitoring_plan(
        data_collection_sources=(TelemetrySourceKind.EVF_VERIFICATION,),
        collection_cadence="daily",
        performance_metrics=("latency",),
        thresholds=(("latency", 250.0),),
        reportable_incident_types=(),
        art9_feedback_channel=False,
    )
    p2 = engine.register_monitoring_plan(
        data_collection_sources=(TelemetrySourceKind.DRIFT_DETECTION,),
        collection_cadence="continuous",
        performance_metrics=("accuracy",),
        thresholds=(("accuracy", 0.95),),
        reportable_incident_types=("drift_alert",),
        art9_feedback_channel=True,
    )
    # The second plan is active; first is now superseded
    pkg = engine.generate_package()
    assert pkg.monitoring_plan is not None
    assert pkg.monitoring_plan.plan_id == p2.plan_id
    # The first-plan record in the internal list must now carry superseded_by
    stored_first = [p for p in engine._plans if p.plan_id == p1.plan_id][0]
    assert stored_first.superseded_by == p2.plan_id


# ---------------------------------------------------------------------------
# Telemetry collection
# ---------------------------------------------------------------------------

def test_collect_telemetry_validates_inputs(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    with pytest.raises(ValueError):
        engine.collect_telemetry(
            source=TelemetrySourceKind.FIELD_REPORT,
            summary="",
            severity=0.5,
            payload_hash="h",
            trace_id="t",
        )
    with pytest.raises(ValueError):
        engine.collect_telemetry(
            source=TelemetrySourceKind.FIELD_REPORT,
            summary="s",
            severity=0.5,
            payload_hash="",
            trace_id="t",
        )
    with pytest.raises(ValueError):
        engine.collect_telemetry(
            source=TelemetrySourceKind.FIELD_REPORT,
            summary="s",
            severity=1.5,
            payload_hash="h",
            trace_id="t",
        )
    with pytest.raises(ValueError):
        engine.collect_telemetry(
            source=TelemetrySourceKind.FIELD_REPORT,
            summary="s",
            severity=0.5,
            payload_hash="h",
            trace_id="",
        )


def test_collect_telemetry_appends_record_with_hash(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    rec = engine.collect_telemetry(
        source=TelemetrySourceKind.FIELD_REPORT,
        summary="deployer reported edge case",
        severity=0.4,
        payload_hash=hashlib.sha256(b"raw-payload").hexdigest(),
        trace_id="trace-001",
    )
    assert rec.entry_hash != ""
    assert rec.source == TelemetrySourceKind.FIELD_REPORT
    assert rec.severity == 0.4


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------

def test_observe_exception_pattern_severities(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    from src.protocols.runtime.compliance.invariant.exception_analytics import ViolationPattern
    from src.protocols.runtime.compliance.invariant.exception_registry import (
        ExceptionEscalationState,
    )

    exhausted = ViolationPattern(
        violation_id="v1",
        control_id="c1",
        exception_count=10,
        flags=("exhausted",),
        authorizers=("actor-1",),
        escalation_state=ExceptionEscalationState.EXHAUSTED,
        latest_exception_at="2026-04-16T00:00:00+00:00",
        temporal_context="ctx",
    )
    r_exh = engine.observe_exception_pattern(exhausted, trace_id="t-exh")
    assert r_exh.severity == 1.0
    assert r_exh.source == TelemetrySourceKind.EXCEPTION_ANALYTICS

    elevated = ViolationPattern(
        violation_id="v2",
        control_id="c2",
        exception_count=3,
        flags=("approaching_limit",),
        authorizers=("actor-2",),
        escalation_state=ExceptionEscalationState.ELEVATED,
        latest_exception_at="2026-04-16T00:00:00+00:00",
        temporal_context="ctx",
    )
    r_elev = engine.observe_exception_pattern(elevated, trace_id="t-elev")
    assert r_elev.severity == 0.6


def test_observe_drift_maps_detected_flag_to_severity(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    from src.protocols.runtime.diagnostics.drift_events import DriftReport

    detected = DriftReport(
        report_id="rep-1",
        trace_id="trace-drift",
        baseline_id="bl-1",
        drift_detected=True,
        drift_events=[],
        comparison_timestamp="2026-04-16T00:00:00+00:00",
    )
    # DriftReport.__post_init__ recomputes drift_detected from events; keep it honest
    object.__setattr__(detected, "drift_detected", True)

    rec = engine.observe_drift(detected)
    assert rec.severity == 0.8
    assert rec.source == TelemetrySourceKind.DRIFT_DETECTION

    undetected = DriftReport(
        report_id="rep-2",
        trace_id="trace-drift-2",
        baseline_id=None,
        drift_detected=False,
        drift_events=[],
        comparison_timestamp="2026-04-16T00:00:00+00:00",
    )
    rec2 = engine.observe_drift(undetected)
    assert rec2.severity == 0.1


def test_observe_evf_signal_records_telemetry(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    rec = engine.observe_evf_signal(
        verification_status="degraded",
        severity=0.55,
        trace_id="trace-evf-1",
    )
    assert rec.source == TelemetrySourceKind.EVF_VERIFICATION
    assert rec.severity == 0.55


# ---------------------------------------------------------------------------
# Incident report assembly (Art 73)
# ---------------------------------------------------------------------------

def test_assemble_incident_validates_required_fields(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    with pytest.raises(ValueError):
        engine.assemble_incident_report(
            incident_type="",
            description="d",
            circumstances="c",
            corrective_actions="",
            severity=IncidentSeverity.MINOR,
        )
    with pytest.raises(ValueError):
        engine.assemble_incident_report(
            incident_type="t",
            description="",
            circumstances="c",
            corrective_actions="",
            severity=IncidentSeverity.MINOR,
        )
    with pytest.raises(ValueError):
        engine.assemble_incident_report(
            incident_type="t",
            description="d",
            circumstances="",
            corrective_actions="",
            severity=IncidentSeverity.MINOR,
        )


def test_serious_incident_carries_15_day_deadline(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    detected = "2026-04-16T00:00:00+00:00"
    report = engine.assemble_incident_report(
        incident_type="harm_event",
        description="system produced unsafe output",
        circumstances="during production",
        corrective_actions="",
        severity=IncidentSeverity.SERIOUS,
        detected_at=detected,
    )
    assert report.reportable_deadline
    deadline = datetime.fromisoformat(report.reportable_deadline)
    detected_dt = datetime.fromisoformat(detected)
    assert deadline - detected_dt == timedelta(days=ART73_REPORTING_WINDOW_DAYS)


def test_non_reportable_incident_has_no_deadline(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    report = engine.assemble_incident_report(
        incident_type="minor_anomaly",
        description="small variance",
        circumstances="staging environment",
        corrective_actions="monitored",
        severity=IncidentSeverity.MINOR,
    )
    assert report.reportable_deadline == ""


def test_supersede_incident_report_updates_and_preserves_old(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    original = engine.assemble_incident_report(
        incident_type="harm_event",
        description="system produced unsafe output",
        circumstances="during production",
        corrective_actions="",
        severity=IncidentSeverity.SERIOUS,
        detected_at="2026-04-16T00:00:00+00:00",
    )
    updated = engine.supersede_incident_report(
        original.report_id,
        corrective_actions="deployed safety filter v2",
    )
    assert updated.corrective_actions == "deployed safety filter v2"
    assert updated.reportable_deadline == original.reportable_deadline  # unchanged
    # Old record still exists with superseded_by set
    stored_old = [r for r in engine._incidents if r.report_id == original.report_id][0]
    assert stored_old.superseded_by == updated.report_id


def test_supersede_escalation_computes_deadline(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    original = engine.assemble_incident_report(
        incident_type="anomaly",
        description="unexpected behavior",
        circumstances="edge case",
        corrective_actions="",
        severity=IncidentSeverity.MINOR,
        detected_at="2026-04-16T00:00:00+00:00",
    )
    assert original.reportable_deadline == ""
    escalated = engine.supersede_incident_report(
        original.report_id,
        severity=IncidentSeverity.CRITICAL,
    )
    assert escalated.severity == IncidentSeverity.CRITICAL
    assert escalated.reportable_deadline != ""


def test_mark_authority_notified_supersedes_with_flag_set(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    report = engine.assemble_incident_report(
        incident_type="harm_event",
        description="d",
        circumstances="c",
        corrective_actions="",
        severity=IncidentSeverity.SERIOUS,
    )
    assert report.notified_authority is False
    notified = engine.mark_authority_notified(report.report_id)
    assert notified.notified_authority is True
    assert notified.report_id != report.report_id


def test_supersede_raises_for_unknown_report(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    with pytest.raises(ValueError):
        engine.supersede_incident_report("missing-id")


# ---------------------------------------------------------------------------
# Art-9 trigger_review round-trip
# ---------------------------------------------------------------------------

def test_trigger_art9_review_round_trip_with_wired_engine(
    event_log: MockImmutableEventLog,
) -> None:
    from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import (
        AnnexIIICategory,
        AnnexIIIClassificationResult,
    )
    from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management import (
        ART9RiskManagementEngine,
    )
    from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management_schema import (
        RiskEntry,
        RiskManagementPhase,
    )

    art9 = ART9RiskManagementEngine(
        event_log=event_log,
        provider_name="Acme AI Ltd",
        system_id="sys-art72-test-001",
    )

    # Register an Art-9 review trigger that returns a synthetic RiskEntry.
    def _on_art72_signal() -> RiskEntry:
        return RiskEntry(
            risk_id="risk-from-art72",
            phase=RiskManagementPhase.IDENTIFICATION,
            description="post-market evidence suggests new risk",
            likelihood=0.0,
            severity=0.0,
            consequence_owner="Product Steward",
            ownership_basis="post-market-derived",
            annex_category=AnnexIIICategory.CRITICAL_INFRASTRUCTURE.value,
            created_at="2026-04-16T00:00:00+00:00",
            superseded_by=None,
            entry_hash="",
        )

    art9.register_review_trigger("threshold_breach", _on_art72_signal)

    art72 = ART72PostMarketMonitoringEngine(
        event_log=event_log,
        provider_name="Acme AI Ltd",
        system_id="sys-art72-test-001",
        art9_engine=art9,
    )

    risk = art72.trigger_art9_review("threshold_breach", trace_id="t-feedback")
    assert risk is not None
    assert risk.risk_id == "risk-from-art72"
    pkg = art72.generate_package()
    assert pkg.review_triggers_fired == 1


def test_trigger_art9_review_without_wired_engine_still_counts(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    result = engine.trigger_art9_review("threshold_breach")
    assert result is None
    pkg = engine.generate_package()
    assert pkg.review_triggers_fired == 1


# ---------------------------------------------------------------------------
# WQ-UNI-204 region/jurisdiction propagation
# ---------------------------------------------------------------------------

def test_all_emitted_events_carry_region_and_jurisdiction() -> None:
    event_log = FailClosedMockImmutableEventLog()
    engine = ART72PostMarketMonitoringEngine(
        event_log=event_log,  # type: ignore[arg-type]
        provider_name="Acme AI Ltd",
        system_id="sys-x",
        region="EU",
        jurisdiction="DE",
    )
    engine.register_monitoring_plan(
        data_collection_sources=(TelemetrySourceKind.FIELD_REPORT,),
        collection_cadence="continuous",
        performance_metrics=("ok",),
        thresholds=(),
        reportable_incident_types=(),
        art9_feedback_channel=False,
    )
    engine.collect_telemetry(
        source=TelemetrySourceKind.FIELD_REPORT,
        summary="s",
        severity=0.1,
        payload_hash="h",
        trace_id="t-1",
    )
    engine.assemble_incident_report(
        incident_type="minor",
        description="d",
        circumstances="c",
        corrective_actions="",
        severity=IncidentSeverity.MINOR,
    )
    engine.generate_package()

    # No ImmutableLogError raised => every append_event supplied region+jurisdiction.
    # Cross-check event count exceeds zero (plan + telemetry + incident + package).
    events = event_log.get_events()
    assert len(events) >= 4


def test_missing_region_or_jurisdiction_would_fail_closed() -> None:
    event_log = FailClosedMockImmutableEventLog()
    # Construct with empty region -> append will fail-closed on first event.
    engine = ART72PostMarketMonitoringEngine(
        event_log=event_log,  # type: ignore[arg-type]
        provider_name="Acme AI Ltd",
        system_id="sys-x",
        region="",
        jurisdiction="EU",
    )
    with pytest.raises(Exception):
        engine.collect_telemetry(
            source=TelemetrySourceKind.FIELD_REPORT,
            summary="s",
            severity=0.1,
            payload_hash="h",
            trace_id="t-1",
        )


# ---------------------------------------------------------------------------
# Package generation
# ---------------------------------------------------------------------------

def test_generate_package_aggregates_state(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    engine.register_monitoring_plan(
        data_collection_sources=(TelemetrySourceKind.FIELD_REPORT,),
        collection_cadence="continuous",
        performance_metrics=("accuracy",),
        thresholds=(("accuracy", 0.9),),
        reportable_incident_types=("harm_event",),
        art9_feedback_channel=True,
    )
    engine.collect_telemetry(
        source=TelemetrySourceKind.FIELD_REPORT,
        summary="s1",
        severity=0.2,
        payload_hash="h1",
        trace_id="t1",
    )
    engine.collect_telemetry(
        source=TelemetrySourceKind.DRIFT_DETECTION,
        summary="s2",
        severity=0.3,
        payload_hash="h2",
        trace_id="t2",
    )
    incident = engine.assemble_incident_report(
        incident_type="harm_event",
        description="d",
        circumstances="c",
        corrective_actions="",
        severity=IncidentSeverity.SERIOUS,
    )

    package = engine.generate_package()
    assert isinstance(package, ART72MonitoringPackage)
    assert package.monitoring_plan is not None
    # Telemetry summary captures both sources
    summary_map = dict(package.telemetry_summary)
    assert summary_map.get(TelemetrySourceKind.FIELD_REPORT.value) == 1
    assert summary_map.get(TelemetrySourceKind.DRIFT_DETECTION.value) == 1
    # Active incident list contains the serious one (non-superseded)
    assert any(i.report_id == incident.report_id for i in package.active_incidents)


def test_superseded_incidents_not_in_active_set(
    engine: ART72PostMarketMonitoringEngine,
) -> None:
    first = engine.assemble_incident_report(
        incident_type="harm",
        description="d",
        circumstances="c",
        corrective_actions="",
        severity=IncidentSeverity.SERIOUS,
    )
    engine.supersede_incident_report(first.report_id, corrective_actions="fixed")

    package = engine.generate_package()
    active_ids = {i.report_id for i in package.active_incidents}
    assert first.report_id not in active_ids
    # Exactly one active incident (the successor)
    assert len(package.active_incidents) == 1


# ---------------------------------------------------------------------------
# Deadline helper
# ---------------------------------------------------------------------------

def test_compute_reportable_deadline_uses_utc_and_15_days() -> None:
    detected = "2026-04-16T00:00:00+00:00"
    out = _compute_reportable_deadline(detected)
    parsed = datetime.fromisoformat(out)
    assert parsed.tzinfo is not None
    assert parsed - datetime.fromisoformat(detected) == timedelta(
        days=ART73_REPORTING_WINDOW_DAYS
    )


def test_compute_reportable_deadline_normalizes_naive_input() -> None:
    # Naive input is treated as UTC
    detected = "2026-04-16T00:00:00"
    out = _compute_reportable_deadline(detected)
    parsed = datetime.fromisoformat(out)
    assert parsed.tzinfo is not None
    assert parsed - datetime(2026, 4, 16, tzinfo=timezone.utc) == timedelta(
        days=ART73_REPORTING_WINDOW_DAYS
    )
