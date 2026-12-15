"""Tests for ISO 42001 Clause 10 Improvement Engine (WQ-UNI-3531)."""

from __future__ import annotations

from src.protocols.runtime.compliance.iso_42001.improvement import (
    ImprovementEngine,
    ImprovementRecord,
    ImprovementStatus,
    ImprovementStore,
    NonconformityRecord,
    NonconformitySeverity,
    NonconformityStatus,
    NonconformityStore,
)


# -- Nonconformity store tests ----------------------------------------------

def test_nc_store_add_and_get() -> None:
    store = NonconformityStore()
    record = NonconformityRecord(
        nc_id="nc-001",
        clause_ref="10.2",
        severity=NonconformitySeverity.minor,
        description="test nc",
        detected_at="2026-05-22T00:00:00Z",
        detected_by="qa",
        status=NonconformityStatus.detected,
        root_cause=None,
        corrective_action=None,
        action_responsible=None,
        action_target_date=None,
        action_completed_at=None,
        effectiveness_review_result=None,
        effectiveness_reviewed_at=None,
        risk_opportunity_updated=False,
        evidence_refs=[],
    )
    store.add(record)
    assert store.get("nc-001") is record
    assert store.count() == 1


def test_nc_store_by_status() -> None:
    store = NonconformityStore()
    r1 = NonconformityRecord(
        nc_id="nc-001", clause_ref="10.2", severity=NonconformitySeverity.minor,
        description="nc1", detected_at="t", detected_by="x",
        status=NonconformityStatus.detected, root_cause=None,
        corrective_action=None, action_responsible=None, action_target_date=None,
        action_completed_at=None, effectiveness_review_result=None,
        effectiveness_reviewed_at=None, risk_opportunity_updated=False,
        evidence_refs=[],
    )
    r2 = NonconformityRecord(
        nc_id="nc-002", clause_ref="10.2", severity=NonconformitySeverity.major,
        description="nc2", detected_at="t", detected_by="x",
        status=NonconformityStatus.closed, root_cause="bug",
        corrective_action="fix", action_responsible="eng", action_target_date="t",
        action_completed_at="t", effectiveness_review_result="effective",
        effectiveness_reviewed_at="t", risk_opportunity_updated=True,
        evidence_refs=["ev1"],
    )
    store.add(r1)
    store.add(r2)
    assert len(store.by_status(NonconformityStatus.detected)) == 1
    assert len(store.by_status(NonconformityStatus.closed)) == 1
    assert len(store.by_status(NonconformityStatus.evaluating)) == 0


def test_nc_to_dict() -> None:
    record = NonconformityRecord(
        nc_id="nc-001", clause_ref="10.2", severity=NonconformitySeverity.minor,
        description="test", detected_at="t", detected_by="x",
        status=NonconformityStatus.detected, root_cause=None,
        corrective_action=None, action_responsible=None, action_target_date=None,
        action_completed_at=None, effectiveness_review_result=None,
        effectiveness_reviewed_at=None, risk_opportunity_updated=False,
        evidence_refs=[],
    )
    d = record.to_dict()
    assert d["nc_id"] == "nc-001"
    assert d["severity"] == "minor"
    assert d["status"] == "detected"


# -- Improvement store tests ------------------------------------------------

def test_imp_store_add_and_get() -> None:
    store = ImprovementStore()
    record = ImprovementRecord(
        imp_id="imp-001", title="Better monitoring", source="audit",
        description="Add more metrics", identified_at="t", identified_by="x",
        status=ImprovementStatus.identified, expected_benefit="faster detection",
        affected_clause="9.1", implementation_plan=None, implemented_at=None,
        measurement_result=None, sustained_since=None, evidence_refs=[],
    )
    store.add(record)
    assert store.get("imp-001") is record
    assert store.count() == 1


def test_imp_store_by_status() -> None:
    store = ImprovementStore()
    r1 = ImprovementRecord(
        imp_id="imp-001", title="X", source="s", description="d",
        identified_at="t", identified_by="x", status=ImprovementStatus.identified,
        expected_benefit="b", affected_clause="9.1",
        implementation_plan=None, implemented_at=None, measurement_result=None,
        sustained_since=None, evidence_refs=[],
    )
    r2 = ImprovementRecord(
        imp_id="imp-002", title="Y", source="s", description="d",
        identified_at="t", identified_by="x", status=ImprovementStatus.sustained,
        expected_benefit="b", affected_clause="10.1",
        implementation_plan="p", implemented_at="t", measurement_result="ok",
        sustained_since="t", evidence_refs=["ev1"],
    )
    store.add(r1)
    store.add(r2)
    assert len(store.by_status(ImprovementStatus.identified)) == 1
    assert len(store.by_status(ImprovementStatus.sustained)) == 1


def test_imp_to_dict() -> None:
    record = ImprovementRecord(
        imp_id="imp-001", title="X", source="s", description="d",
        identified_at="t", identified_by="x", status=ImprovementStatus.identified,
        expected_benefit="b", affected_clause="9.1",
        implementation_plan=None, implemented_at=None, measurement_result=None,
        sustained_since=None, evidence_refs=[],
    )
    d = record.to_dict()
    assert d["imp_id"] == "imp-001"
    assert d["status"] == "identified"


# -- Nonconformity lifecycle tests (10.2) -----------------------------------


def test_engine_detect_nonconformity() -> None:
    engine = ImprovementEngine()
    record = engine.detect_nonconformity(
        clause_ref="8.1",
        severity=NonconformitySeverity.major,
        description="Operational control breach in deployment stage",
        detected_by="qa_tester",
    )
    assert record.clause_ref == "8.1"
    assert record.severity == NonconformitySeverity.major
    assert record.status == NonconformityStatus.detected
    assert record.detected_by == "qa_tester"
    assert record.root_cause is None


def test_engine_full_nonconformity_lifecycle() -> None:
    """Walk through 10.2(a)-(e) lifecycle end-to-end."""
    engine = ImprovementEngine()

    # 10.2(a): Detect
    nc = engine.detect_nonconformity(
        clause_ref="9.2",
        severity=NonconformitySeverity.minor,
        description="Audit finding not documented within required timeline",
        detected_by="internal_auditor",
    )
    assert nc.status == NonconformityStatus.detected

    # 10.2(b): Evaluate / root cause
    nc = engine.evaluate_nonconformity(
        nc.nc_id,
        root_cause="Missing automated reminder for audit finding documentation deadline",
    )
    assert nc is not None
    assert nc.status == NonconformityStatus.evaluating
    assert nc.root_cause is not None

    # 10.2(c): Define and implement corrective action
    nc = engine.define_corrective_action(
        nc.nc_id,
        corrective_action="Add deadline tracking to InternalAuditEngine with automated notifications",
        action_responsible="engineering",
        action_target_date="2026-06-21",
    )
    assert nc is not None
    assert nc.status == NonconformityStatus.corrective_action_defined

    nc = engine.implement_corrective_action(
        nc.nc_id,
        evidence_refs=["commit-abc123", "test-audit-notify.py"],
    )
    assert nc is not None
    assert nc.status == NonconformityStatus.corrective_action_implemented
    assert len(nc.evidence_refs) == 2

    # 10.2(d): Review effectiveness
    nc = engine.review_corrective_action_effectiveness(
        nc.nc_id,
        result="Effective -- notifications now sent 7 days before deadline",
    )
    assert nc is not None
    assert nc.status == NonconformityStatus.effectiveness_reviewed

    # 10.2(e): Update risks and opportunities
    nc = engine.update_risk_after_nonconformity(nc.nc_id)
    assert nc is not None
    assert nc.risk_opportunity_updated is True

    # Close
    nc = engine.close_nonconformity(nc.nc_id)
    assert nc is not None
    assert nc.status == NonconformityStatus.closed


def test_engine_nonconformity_unknown_id_returns_none() -> None:
    engine = ImprovementEngine()
    result = engine.evaluate_nonconformity("nonexistent", "cause")
    assert result is None


def test_engine_nonconformity_severity_levels() -> None:
    engine = ImprovementEngine()
    for sev in NonconformitySeverity:
        nc = engine.detect_nonconformity(
            clause_ref="7.2", severity=sev,
            description="test", detected_by="test",
        )
        assert nc.severity == sev


# -- Continual improvement lifecycle tests (10.1) ---------------------------


def test_engine_identify_improvement() -> None:
    engine = ImprovementEngine()
    imp = engine.identify_improvement(
        title="Automate audit finding tracking",
        source="audit_findings",
        description="Internal audits revealed manual tracking causes missed deadlines",
        identified_by="management_review",
        expected_benefit="Reduce missed audit finding deadlines from 30% to 0%",
        affected_clause="9.2",
    )
    assert imp.title == "Automate audit finding tracking"
    assert imp.status == ImprovementStatus.identified
    assert imp.source == "audit_findings"
    assert imp.evidence_refs == []


def test_engine_full_improvement_lifecycle() -> None:
    """Walk through 10.1 improvement lifecycle end-to-end."""
    engine = ImprovementEngine()

    # Identify
    imp = engine.identify_improvement(
        title="Add drift detection to monitoring engine",
        source="metrics_trends",
        description="Monitoring data shows 2% drift in enforcement integrity over 90 days",
        identified_by="monitoring_engine",
        expected_benefit="Detect enforcement drift within 24h instead of 30 days",
        affected_clause="9.1",
    )
    assert imp.status == ImprovementStatus.identified

    # Select
    imp = engine.select_improvement(
        imp.imp_id,
        implementation_plan="Add drift threshold metric to MonitoringEngine; wire to evaluation loop",
    )
    assert imp is not None
    assert imp.status == ImprovementStatus.selected
    assert imp.implementation_plan is not None

    # Implement
    imp = engine.implement_improvement(
        imp.imp_id,
        evidence_refs=["commit-def456", "test-drift.py"],
    )
    assert imp is not None
    assert imp.status == ImprovementStatus.implemented
    assert len(imp.evidence_refs) == 2

    # Measure
    imp = engine.measure_improvement(
        imp.imp_id,
        result="Drift now detected within 1 measurement cycle (30 days); target 24h not yet met",
    )
    assert imp is not None
    assert imp.status == ImprovementStatus.measured

    # Sustain
    imp = engine.sustain_improvement(imp.imp_id)
    assert imp is not None
    assert imp.status == ImprovementStatus.sustained


def test_engine_improvement_unknown_id_returns_none() -> None:
    engine = ImprovementEngine()
    result = engine.select_improvement("nonexistent", "plan")
    assert result is None


# -- Clause 10 summary -----------------------------------------------------


def test_clause_10_summary_empty() -> None:
    engine = ImprovementEngine()
    summary = engine.clause_10_summary()
    assert summary["clause"] == "10"
    assert summary["nonconformities_total"] == 0
    assert summary["nonconformities_open"] == 0
    assert summary["nonconformities_closed"] == 0
    assert summary["improvements_total"] == 0
    assert summary["improvements_sustained"] == 0


def test_clause_10_summary_with_data() -> None:
    engine = ImprovementEngine()

    # Add and close one nonconformity
    nc = engine.detect_nonconformity("8.1", NonconformitySeverity.minor, "d", "x")
    engine.evaluate_nonconformity(nc.nc_id, "cause")
    engine.define_corrective_action(nc.nc_id, "fix", "eng", "2026-12-01")
    engine.implement_corrective_action(nc.nc_id, ["ev"])
    engine.review_corrective_action_effectiveness(nc.nc_id, "ok")
    engine.update_risk_after_nonconformity(nc.nc_id)
    engine.close_nonconformity(nc.nc_id)

    # Add and sustain one improvement
    imp = engine.identify_improvement("X", "s", "d", "x", "b", "9.1")
    engine.select_improvement(imp.imp_id, "plan")
    engine.implement_improvement(imp.imp_id, ["ev"])
    engine.measure_improvement(imp.imp_id, "ok")
    engine.sustain_improvement(imp.imp_id)

    summary = engine.clause_10_summary()
    assert summary["nonconformities_total"] == 1
    assert summary["nonconformities_closed"] == 1
    assert summary["improvements_total"] == 1
    assert summary["improvements_sustained"] == 1


# -- Engine independence ---------------------------------------------------


def test_engine_custom_stores() -> None:
    nc_store = NonconformityStore()
    imp_store = ImprovementStore()
    engine = ImprovementEngine(nc_store=nc_store, improvement_store=imp_store)

    engine.detect_nonconformity("10.2", NonconformitySeverity.minor, "d", "x")
    engine.identify_improvement("X", "s", "d", "x", "b", "10.1")

    assert nc_store.count() == 1
    assert imp_store.count() == 1


def test_engine_store_isolation() -> None:
    engine1 = ImprovementEngine()
    engine2 = ImprovementEngine()

    engine1.detect_nonconformity("10.2", NonconformitySeverity.minor, "d", "x")
    engine2.identify_improvement("X", "s", "d", "x", "b", "10.1")

    assert engine1.nonconformity_count() == 1
    assert engine2.nonconformity_count() == 0
    assert engine1.improvement_count() == 0
    assert engine2.improvement_count() == 1
