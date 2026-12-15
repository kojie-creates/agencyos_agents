"""WQ-UNI-3459 — Tests for NIST AI RMF decommission (Govern §1.7 + Manage §2.4)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.nist.ai_rmf_decommission import (
    DecommissionAttestationBridge,
    DecommissionPlan,
    DecommissionViolationEmitter,
    OrphanedSystemDetector,
    OrphanedSystemRecord,
    SunsetRecommendation,
)
from src.protocols.runtime.compliance.nist.ai_rmf_manage import (
    AIRMFSManageEngine,
    ManageElement,
)
from src.protocols.runtime.governance.kill_switch import KillSwitchEvent


_NOW = datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)


def _clock():
    return _NOW


class FakeWriter:
    """Fake ControlViolationWriter capturing write() kwargs."""

    def __init__(self) -> None:
        self.calls: list = []

    def write(self, **kwargs) -> str:
        self.calls.append(kwargs)
        return f"evt-{len(self.calls)}"


class RecordingIncidentEngine:
    def __init__(self) -> None:
        self.calls: list = []

    def record(self, *args, **kwargs) -> None:  # pragma: no cover - defensive
        self.calls.append((args, kwargs))


def _valid_plan(**overrides) -> DecommissionPlan:
    base = dict(
        system_id="sys-1",
        planned_sunset_date=_NOW + timedelta(days=30),
        data_retention_policy="retain 7y per policy",
        downstream_dependency_inventory=("sys-2",),
        rollback_plan="restore from snapshot",
        successor_system_id="sys-replacement",
        approval_chain=("alice",),
        created_at=_NOW,
        created_by="kojie",
    )
    base.update(overrides)
    return DecommissionPlan(**base)


# ---------------------------------------------------------------------------
# Test 1 — REQ-001 plan validation
# ---------------------------------------------------------------------------


def test_decommission_plan_rejects_naive_datetime():
    naive = datetime(2026, 6, 1, 12, 0, 0)
    with pytest.raises(ValueError, match="planned_sunset_date"):
        _valid_plan(planned_sunset_date=naive)
    with pytest.raises(ValueError, match="created_at"):
        _valid_plan(created_at=naive)
    with pytest.raises(ValueError, match="system_id"):
        _valid_plan(system_id="")
    with pytest.raises(ValueError, match="system_id"):
        _valid_plan(system_id="   ")
    with pytest.raises(ValueError, match="data_retention_policy"):
        _valid_plan(data_retention_policy="")
    with pytest.raises(ValueError, match="data_retention_policy"):
        _valid_plan(data_retention_policy="  ")
    with pytest.raises(ValueError, match="rollback_plan"):
        _valid_plan(rollback_plan="")
    with pytest.raises(ValueError, match="rollback_plan"):
        _valid_plan(rollback_plan="  ")
    with pytest.raises(ValueError, match="created_by"):
        _valid_plan(created_by="")
    with pytest.raises(ValueError, match="created_by"):
        _valid_plan(created_by="  ")
    with pytest.raises(ValueError, match="approval_chain"):
        _valid_plan(approval_chain=())

    plan = _valid_plan()
    d = plan.to_dict()
    assert d["system_id"] == "sys-1"
    assert d["approval_chain"] == ["alice"]
    assert d["downstream_dependency_inventory"] == ["sys-2"]


# ---------------------------------------------------------------------------
# Test 2 — REQ-003, 004 thresholds
# ---------------------------------------------------------------------------


def test_sunset_recommendation_thresholds():
    detector = OrphanedSystemDetector(clock=_clock)
    inventory = [
        {  # exactly 180 days idle
            "system_id": "s180",
            "last_activity_at": _NOW - timedelta(days=180),
            "has_active_dependents": False,
        },
        {  # 181 days idle
            "system_id": "s181",
            "last_activity_at": _NOW - timedelta(days=181),
            "has_active_dependents": False,
        },
        {  # 365 days idle, no deps
            "system_id": "s365",
            "last_activity_at": _NOW - timedelta(days=365),
            "has_active_dependents": False,
        },
        {  # 366 days idle, no deps
            "system_id": "s366",
            "last_activity_at": _NOW - timedelta(days=366),
            "has_active_dependents": False,
        },
        {  # 400 days idle, with deps
            "system_id": "s400",
            "last_activity_at": _NOW - timedelta(days=400),
            "has_active_dependents": True,
        },
    ]
    results = {r.system_id: r.recommendation for r in detector.scan(inventory)}
    assert results["s180"] == SunsetRecommendation.KEEP_ACTIVE
    assert results["s181"] == SunsetRecommendation.FLAG_FOR_REVIEW
    assert results["s365"] == SunsetRecommendation.FLAG_FOR_REVIEW
    assert results["s366"] == SunsetRecommendation.IMMEDIATE_DECOMMISSION
    assert results["s400"] == SunsetRecommendation.FLAG_FOR_REVIEW


# ---------------------------------------------------------------------------
# Test 3 — REQ-002, 004 ordering + days_idle + to_dict + default clock
# ---------------------------------------------------------------------------


def test_orphaned_detector_scan_returns_one_record_per_input():
    detector = OrphanedSystemDetector(clock=_clock)
    inventory = [
        {
            "system_id": "alpha",
            "last_activity_at": _NOW - timedelta(days=50),
            "has_active_dependents": True,
        },
        {
            "system_id": "beta",
            "last_activity_at": _NOW - timedelta(days=200),
            "has_active_dependents": False,
        },
        {
            "system_id": "gamma",
            "last_activity_at": _NOW + timedelta(days=5),  # future -> 0 days idle
            "has_active_dependents": False,
        },
    ]
    results = detector.scan(inventory)
    assert [r.system_id for r in results] == ["alpha", "beta", "gamma"]
    assert results[0].days_idle == 50
    assert results[1].days_idle == 200
    assert results[2].days_idle == 0  # clamped via max(0, ...)
    d = results[1].to_dict()
    assert d["recommendation"] == "flag_for_review"
    assert d["has_active_dependents"] is False

    # default clock branch — detector built with no args still scans empty input
    default_detector = OrphanedSystemDetector()
    assert default_detector.scan([]) == []


# ---------------------------------------------------------------------------
# Test 4 — REQ-006 path A orphan-without-plan
# ---------------------------------------------------------------------------


def test_violation_emitter_path_a_orphan_without_plan():
    writer = FakeWriter()
    emitter = DecommissionViolationEmitter(control_writer=writer, clock=_clock)
    orphans = [
        OrphanedSystemRecord(
            system_id="sys-orphan",
            last_activity_at=_NOW - timedelta(days=200),
            days_idle=200,
            has_active_dependents=False,
            recommendation=SunsetRecommendation.FLAG_FOR_REVIEW,
        ),
        OrphanedSystemRecord(
            system_id="sys-keep",
            last_activity_at=_NOW - timedelta(days=10),
            days_idle=10,
            has_active_dependents=False,
            recommendation=SunsetRecommendation.KEEP_ACTIVE,
        ),
    ]
    emitted = emitter.evaluate(orphans=orphans, plans={})
    assert len(emitted) == 1
    v = emitted[0]
    assert v.control_id == "UCL-049"
    assert v.rule_id == "nist-rmf-decommission-orphaned-no-plan"
    assert v.violation_type == "nist_rmf_decommission_violation"
    assert v.actor_id == "sys-orphan"
    assert v.blocked is False
    assert v.consequence_owner == "Engineering"
    assert v.accountable_role == "Architect"
    assert len(writer.calls) == 1

    # Flagged orphan WITH a registered plan -> no path-A emission
    plan = _valid_plan(system_id="sys-orphan")
    writer2 = FakeWriter()
    emitter2 = DecommissionViolationEmitter(control_writer=writer2, clock=_clock)
    emitted2 = emitter2.evaluate(orphans=[orphans[0]], plans={"sys-orphan": plan})
    assert emitted2 == []


# ---------------------------------------------------------------------------
# Test 5 — REQ-006 path B sunset-overdue + incident_engine bridge
# ---------------------------------------------------------------------------


def test_violation_emitter_path_b_sunset_overdue(monkeypatch):
    writer = FakeWriter()
    incident_calls: list = []

    def fake_incident_emit(*, violation, engine):
        incident_calls.append((violation, engine))

    monkeypatch.setattr(
        "runtime.compliance.nist.ai_rmf_decommission.canonical_incident_emit",
        fake_incident_emit,
    )

    incident_engine = RecordingIncidentEngine()
    emitter = DecommissionViolationEmitter(
        control_writer=writer,
        incident_engine=incident_engine,
        clock=_clock,
    )

    overdue_plan = _valid_plan(
        system_id="sys-overdue",
        planned_sunset_date=_NOW - timedelta(days=5),
    )
    future_plan = _valid_plan(
        system_id="sys-future",
        planned_sunset_date=_NOW + timedelta(days=30),
    )

    orphans = [
        OrphanedSystemRecord(
            system_id="sys-overdue",
            last_activity_at=_NOW - timedelta(days=1),
            days_idle=1,
            has_active_dependents=True,
            recommendation=SunsetRecommendation.KEEP_ACTIVE,
        ),
        OrphanedSystemRecord(
            system_id="sys-future",
            last_activity_at=_NOW - timedelta(days=1),
            days_idle=1,
            has_active_dependents=True,
            recommendation=SunsetRecommendation.KEEP_ACTIVE,
        ),
    ]
    emitted = emitter.evaluate(
        orphans=orphans,
        plans={"sys-overdue": overdue_plan, "sys-future": future_plan},
    )
    assert len(emitted) == 1
    v = emitted[0]
    assert v.rule_id == "nist-rmf-decommission-sunset-overdue"
    assert v.actor_id == "sys-overdue"
    assert len(incident_calls) == 1
    assert incident_calls[0][1] is incident_engine

    # Plan overdue but system no longer present in inventory -> no emit
    writer2 = FakeWriter()
    emitter2 = DecommissionViolationEmitter(control_writer=writer2, clock=_clock)
    emitted2 = emitter2.evaluate(orphans=[], plans={"sys-overdue": overdue_plan})
    assert emitted2 == []


# ---------------------------------------------------------------------------
# Test 6 — REQ-006 silent without writer
# ---------------------------------------------------------------------------


def test_violation_emitter_silent_without_writer():
    emitter = DecommissionViolationEmitter(control_writer=None, clock=_clock)
    orphan = OrphanedSystemRecord(
        system_id="sys-x",
        last_activity_at=_NOW - timedelta(days=400),
        days_idle=400,
        has_active_dependents=False,
        recommendation=SunsetRecommendation.IMMEDIATE_DECOMMISSION,
    )
    overdue_plan = _valid_plan(
        system_id="sys-x",
        planned_sunset_date=_NOW - timedelta(days=10),
    )
    result = emitter.evaluate(orphans=[orphan], plans={"sys-x": overdue_plan})
    assert result == []


# ---------------------------------------------------------------------------
# Test 7 — REQ-005 attestation bridge
# ---------------------------------------------------------------------------


def test_attestation_bridge_records_manage_record_mn2_4():
    engine = AIRMFSManageEngine()
    assert ManageElement.MANAGE_2_2 in engine.missing_elements()

    event = KillSwitchEvent(
        event_id="kse_test01",
        switch_id="global",
        scope="global",
        action="activate",
        actor_id="admin-1",
        reason="emergency halt drill",
        timestamp=_NOW.isoformat(),
    )

    bridge = DecommissionAttestationBridge()
    record = bridge.record_attestation(
        kill_switch_event=event,
        manage_engine=engine,
    )

    assert record.element == ManageElement.MANAGE_2_2
    assert record.article_ref == "NIST AI RMF Mn2.4"
    assert record.provided is True
    assert "global" in record.description
    assert "admin-1" in record.description
    assert "activate" in record.description

    assert ManageElement.MANAGE_2_2 not in engine.missing_elements()
