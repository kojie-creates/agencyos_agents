"""
Tests for runtime/compliance/hipaa_contingency.py — WQ-UNI-094.

Covers:
  - DataBackupPlan.validate()
  - DisasterRecoveryPlan.validate()
  - EmergencyModeOperationPlan.validate()
  - TestingAndRevisionProcedure.validate() and is_test_overdue()
  - ApplicationDataCriticalityAnalysis construction
  - ContingencyPlan composition
  - evaluate_contingency_readiness() — pass and fail paths
  - ContingencyPlanStore.save() / load() / list_plan_ids() round-trip
"""

from __future__ import annotations

import json
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.hipaa_contingency import (
    ApplicationDataCriticalityAnalysis,
    CBOM_CONTROL_REFS,
    ContingencyPlan,
    ContingencyPlanStore,
    ContingencyReadinessReport,
    CriticalityTier,
    DataBackupPlan,
    DisasterRecoveryPlan,
    EmergencyModeOperationPlan,
    SpecificationResult,
    TestingAndRevisionProcedure,
    UCL_CONTROL_REFS,
    evaluate_contingency_readiness,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_backup_plan(**overrides) -> DataBackupPlan:
    defaults = dict(
        backup_frequency_hours=24,
        encryption_control_refs=("UCL-001", "CBOM-006"),
        storage_destination="encrypted-local",
        retention_days=90,
    )
    defaults.update(overrides)
    return DataBackupPlan(**defaults)


def _make_dr_plan(**overrides) -> DisasterRecoveryPlan:
    defaults = dict(
        rto_hours=4,
        rpo_hours=1,
        recovery_steps=(
            "Declare incident and notify compliance officer.",
            "Restore from most recent backup using RestoreEngine.",
            "Run post-restore integrity checks.",
            "Return to SLATier.FULL and record sign-off.",
        ),
    )
    defaults.update(overrides)
    return DisasterRecoveryPlan(**defaults)


def _make_em_plan(**overrides) -> EmergencyModeOperationPlan:
    defaults = dict(
        activation_conditions=(
            "Primary database unreachable for > 5 minutes.",
            "SLATier transitions to DEGRADED or UNAVAILABLE.",
        ),
    )
    defaults.update(overrides)
    return EmergencyModeOperationPlan(**defaults)


def _make_testing_procedure(last_tested: str | None = "2026-01-01", **overrides) -> TestingAndRevisionProcedure:
    defaults = dict(
        cadence_days=365,
        test_type="tabletop",
        last_tested_date=last_tested,
    )
    defaults.update(overrides)
    return TestingAndRevisionProcedure(**defaults)


def _make_criticality_analysis(**overrides) -> ApplicationDataCriticalityAnalysis:
    defaults = dict(
        component_id="runtime-core",
        component_name="InnerLight Runtime Core",
        criticality=CriticalityTier.CRITICAL,
        contains_phi=True,
        rto_hours=4,
        rpo_hours=1,
        data_categories=("session_evidence", "snapshot", "event_log"),
    )
    defaults.update(overrides)
    return ApplicationDataCriticalityAnalysis(**defaults)


_SENTINEL = object()


def _make_plan(
    plan_id: str = "plan-001",
    backup: DataBackupPlan | None = None,
    dr: DisasterRecoveryPlan | None = None,
    em: EmergencyModeOperationPlan | None = None,
    tp: TestingAndRevisionProcedure | None = None,
    analyses=_SENTINEL,
) -> ContingencyPlan:
    if analyses is _SENTINEL:
        analyses = (_make_criticality_analysis(),)
    return ContingencyPlan(
        plan_id=plan_id,
        version="1.0.0",
        effective_date="2026-01-01",
        crypto_control_refs=("UCL-001", "UCL-002", "UCL-003", "CBOM-006", "CBOM-007"),
        data_backup_plan=backup or _make_backup_plan(),
        disaster_recovery_plan=dr or _make_dr_plan(),
        emergency_mode_plan=em or _make_em_plan(),
        testing_procedure=tp or _make_testing_procedure(),
        criticality_analyses=analyses,
    )


# ---------------------------------------------------------------------------
# DataBackupPlan
# ---------------------------------------------------------------------------


class TestDataBackupPlan:
    def test_valid_plan_has_no_errors(self):
        plan = _make_backup_plan()
        assert plan.validate() == []

    def test_invalid_frequency(self):
        plan = _make_backup_plan(backup_frequency_hours=0)
        errors = plan.validate()
        assert any("backup_frequency_hours" in e for e in errors)

    def test_empty_encryption_refs(self):
        plan = _make_backup_plan(encryption_control_refs=())
        errors = plan.validate()
        assert any("encryption_control_refs" in e for e in errors)

    def test_unrecognised_encryption_ref(self):
        plan = _make_backup_plan(encryption_control_refs=("AES-CUSTOM-999",))
        errors = plan.validate()
        assert any("UCL" in e or "CBOM" in e for e in errors)

    def test_ucl_ref_is_recognised(self):
        for ref in UCL_CONTROL_REFS:
            plan = _make_backup_plan(encryption_control_refs=(ref,))
            assert plan.validate() == [], f"UCL ref {ref} should be accepted"

    def test_cbom_ref_is_recognised(self):
        for ref in CBOM_CONTROL_REFS:
            plan = _make_backup_plan(encryption_control_refs=(ref,))
            assert plan.validate() == [], f"CBOM ref {ref} should be accepted"

    def test_short_retention_rejected(self):
        plan = _make_backup_plan(retention_days=10)
        errors = plan.validate()
        assert any("retention_days" in e for e in errors)

    def test_retention_30_accepted(self):
        plan = _make_backup_plan(retention_days=30)
        assert plan.validate() == []


# ---------------------------------------------------------------------------
# DisasterRecoveryPlan
# ---------------------------------------------------------------------------


class TestDisasterRecoveryPlan:
    def test_valid_plan_has_no_errors(self):
        plan = _make_dr_plan()
        assert plan.validate() == []

    def test_zero_rto_rejected(self):
        plan = _make_dr_plan(rto_hours=0)
        errors = plan.validate()
        assert any("rto_hours" in e for e in errors)

    def test_zero_rpo_rejected(self):
        plan = _make_dr_plan(rpo_hours=0)
        errors = plan.validate()
        assert any("rpo_hours" in e for e in errors)

    def test_empty_steps_rejected(self):
        plan = _make_dr_plan(recovery_steps=())
        errors = plan.validate()
        assert any("recovery_steps" in e for e in errors)

    def test_default_engine_refs(self):
        plan = _make_dr_plan()
        assert "RestoreEngine" in plan.restore_engine_module
        assert "orchestrator_recovery" in plan.orchestrator_recovery_module


# ---------------------------------------------------------------------------
# EmergencyModeOperationPlan
# ---------------------------------------------------------------------------


class TestEmergencyModeOperationPlan:
    def test_valid_plan_has_no_errors(self):
        plan = _make_em_plan()
        assert plan.validate() == []

    def test_empty_activation_conditions_rejected(self):
        plan = _make_em_plan(activation_conditions=())
        errors = plan.validate()
        assert any("activation_conditions" in e for e in errors)

    def test_empty_phi_controls_rejected(self):
        plan = EmergencyModeOperationPlan(
            activation_conditions=("system down",),
            minimum_phi_access_controls=(),
        )
        errors = plan.validate()
        assert any("minimum_phi_access_controls" in e for e in errors)

    def test_empty_roles_rejected(self):
        plan = EmergencyModeOperationPlan(
            activation_conditions=("system down",),
            authorized_emergency_roles=(),
        )
        errors = plan.validate()
        assert any("authorized_emergency_roles" in e for e in errors)

    def test_default_controls_are_populated(self):
        plan = _make_em_plan()
        assert len(plan.minimum_phi_access_controls) > 0
        assert len(plan.authorized_emergency_roles) > 0
        assert len(plan.deactivation_criteria) > 0


# ---------------------------------------------------------------------------
# TestingAndRevisionProcedure
# ---------------------------------------------------------------------------


class TestTestingAndRevisionProcedure:
    def test_valid_procedure_has_no_errors(self):
        proc = _make_testing_procedure()
        assert proc.validate() == []

    def test_cadence_below_minimum_rejected(self):
        proc = _make_testing_procedure(cadence_days=180)
        errors = proc.validate()
        assert any("cadence_days" in e for e in errors)

    def test_minimum_cadence_accepted(self):
        proc = _make_testing_procedure(cadence_days=365)
        assert proc.validate() == []

    def test_empty_test_type_rejected(self):
        proc = _make_testing_procedure(test_type="")
        errors = proc.validate()
        assert any("test_type" in e for e in errors)

    def test_never_tested_is_overdue(self):
        proc = _make_testing_procedure(last_tested=None)
        assert proc.is_test_overdue(as_of=date(2026, 4, 14)) is True

    def test_recent_test_not_overdue(self):
        # Tested today — cannot be overdue
        today = date(2026, 4, 14)
        proc = _make_testing_procedure(last_tested=today.isoformat())
        assert proc.is_test_overdue(as_of=today) is False

    def test_elapsed_cadence_is_overdue(self):
        last = date(2025, 4, 14)
        as_of = date(2026, 4, 14)  # exactly 365 days later
        proc = _make_testing_procedure(last_tested=last.isoformat(), cadence_days=365)
        assert proc.is_test_overdue(as_of=as_of) is True

    def test_not_yet_elapsed_not_overdue(self):
        last = date(2026, 1, 1)
        as_of = date(2026, 4, 14)  # 103 days later
        proc = _make_testing_procedure(last_tested=last.isoformat(), cadence_days=365)
        assert proc.is_test_overdue(as_of=as_of) is False


# ---------------------------------------------------------------------------
# ApplicationDataCriticalityAnalysis
# ---------------------------------------------------------------------------


class TestApplicationDataCriticalityAnalysis:
    def test_construction(self):
        a = _make_criticality_analysis()
        assert a.criticality == CriticalityTier.CRITICAL
        assert a.contains_phi is True
        assert "session_evidence" in a.data_categories

    def test_standard_tier(self):
        a = _make_criticality_analysis(
            component_id="audit-log",
            criticality=CriticalityTier.STANDARD,
            contains_phi=False,
            rto_hours=72,
            rpo_hours=24,
        )
        assert a.criticality == CriticalityTier.STANDARD

    def test_criticality_tier_values(self):
        assert CriticalityTier.CRITICAL.value == "critical"
        assert CriticalityTier.HIGH.value == "high"
        assert CriticalityTier.STANDARD.value == "standard"


# ---------------------------------------------------------------------------
# evaluate_contingency_readiness
# ---------------------------------------------------------------------------


class TestEvaluateContingencyReadiness:
    def test_fully_valid_plan_is_ready(self):
        plan = _make_plan()
        # Use a date well within testing cadence
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        assert isinstance(report, ContingencyReadinessReport)
        assert report.is_ready is True
        assert "ready" in report.summary.lower()

    def test_five_spec_results_returned(self):
        plan = _make_plan()
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        assert len(report.spec_results) == 5

    def test_spec_refs_are_correct(self):
        plan = _make_plan()
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        refs = {r.spec_ref for r in report.spec_results}
        assert "§164.308(a)(7)(ii)(A)" in refs
        assert "§164.308(a)(7)(ii)(B)" in refs
        assert "§164.308(a)(7)(ii)(C)" in refs
        assert "§164.308(a)(7)(ii)(D)" in refs
        assert "§164.308(a)(7)(ii)(E)" in refs

    def test_invalid_backup_plan_fails_readiness(self):
        bad_backup = _make_backup_plan(backup_frequency_hours=0)
        plan = _make_plan(backup=bad_backup)
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        assert report.is_ready is False
        a_result = next(r for r in report.spec_results if r.spec_ref == "§164.308(a)(7)(ii)(A)")
        assert a_result.passed is False

    def test_overdue_test_fails_readiness(self):
        overdue_proc = _make_testing_procedure(last_tested=None)
        plan = _make_plan(tp=overdue_proc)
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        assert report.test_overdue is True
        assert report.is_ready is False
        d_result = next(r for r in report.spec_results if r.spec_ref == "§164.308(a)(7)(ii)(D)")
        assert d_result.passed is False

    def test_empty_criticality_analyses_fails(self):
        plan = _make_plan(analyses=())
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        assert report.is_ready is False
        e_result = next(r for r in report.spec_results if r.spec_ref == "§164.308(a)(7)(ii)(E)")
        assert e_result.passed is False

    def test_summary_lists_failing_specs(self):
        bad_backup = _make_backup_plan(backup_frequency_hours=0)
        plan = _make_plan(backup=bad_backup)
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        assert "Data Backup Plan" in report.summary

    def test_report_plan_id_matches(self):
        plan = _make_plan(plan_id="hipaa-plan-2026")
        report = evaluate_contingency_readiness(plan, as_of=date(2026, 4, 14))
        assert report.plan_id == "hipaa-plan-2026"


# ---------------------------------------------------------------------------
# ContingencyPlanStore
# ---------------------------------------------------------------------------


class TestContingencyPlanStore:
    def test_save_and_load_round_trip(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        plan = _make_plan(plan_id="plan-rt-001")
        store.save(plan)
        loaded = store.load("plan-rt-001")
        assert loaded.plan_id == "plan-rt-001"
        assert loaded.version == "1.0.0"

    def test_save_preserves_backup_plan(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        plan = _make_plan(plan_id="plan-rt-002")
        store.save(plan)
        loaded = store.load("plan-rt-002")
        assert loaded.data_backup_plan.backup_frequency_hours == 24
        assert "UCL-001" in loaded.data_backup_plan.encryption_control_refs

    def test_save_preserves_dr_plan(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        plan = _make_plan(plan_id="plan-rt-003")
        store.save(plan)
        loaded = store.load("plan-rt-003")
        assert loaded.disaster_recovery_plan.rto_hours == 4

    def test_save_preserves_criticality_analyses(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        plan = _make_plan(plan_id="plan-rt-004")
        store.save(plan)
        loaded = store.load("plan-rt-004")
        assert len(loaded.criticality_analyses) == 1
        assert loaded.criticality_analyses[0].criticality == CriticalityTier.CRITICAL

    def test_load_missing_raises_key_error(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        with pytest.raises(KeyError):
            store.load("nonexistent-plan")

    def test_list_plan_ids(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        store.save(_make_plan(plan_id="plan-z"))
        store.save(_make_plan(plan_id="plan-a"))
        ids = store.list_plan_ids()
        assert ids == ["plan-a", "plan-z"]

    def test_overwrite_same_plan_id(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        plan_v1 = _make_plan(plan_id="plan-ov")
        store.save(plan_v1)

        # Create plan_v2 with a different version
        plan_v2 = ContingencyPlan(
            plan_id="plan-ov",
            version="2.0.0",
            effective_date="2026-06-01",
            crypto_control_refs=("UCL-001",),
            data_backup_plan=_make_backup_plan(),
            disaster_recovery_plan=_make_dr_plan(),
            emergency_mode_plan=_make_em_plan(),
            testing_procedure=_make_testing_procedure(),
            criticality_analyses=(_make_criticality_analysis(),),
        )
        store.save(plan_v2)
        loaded = store.load("plan-ov")
        assert loaded.version == "2.0.0"

    def test_multiple_plans_coexist(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        store.save(_make_plan(plan_id="plan-A"))
        store.save(_make_plan(plan_id="plan-B"))
        assert store.load("plan-A").plan_id == "plan-A"
        assert store.load("plan-B").plan_id == "plan-B"

    def test_json_file_is_valid(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        store.save(_make_plan(plan_id="plan-json"))
        raw = store_path.read_text(encoding="utf-8")
        parsed = json.loads(raw)
        assert "plan-json" in parsed

    def test_empty_store_returns_empty_list(self, tmp_path):
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)
        assert store.list_plan_ids() == []


# ---------------------------------------------------------------------------
# Integration: full plan readiness
# ---------------------------------------------------------------------------


class TestFullPlanIntegration:
    def test_full_lifecycle_plan_passes_readiness(self, tmp_path):
        """Construct, persist, reload, and evaluate a complete plan."""
        store_path = tmp_path / "hipaa_contingency_plan.json"
        store = ContingencyPlanStore(state_path=store_path)

        plan = ContingencyPlan(
            plan_id="hipaa-2026",
            version="1.0.0",
            effective_date="2026-01-01",
            crypto_control_refs=("UCL-001", "UCL-002", "UCL-003", "CBOM-006", "CBOM-007"),
            data_backup_plan=DataBackupPlan(
                backup_frequency_hours=24,
                encryption_control_refs=("UCL-001", "UCL-002", "CBOM-006"),
                storage_destination="offsite-encrypted",
                retention_days=90,
            ),
            disaster_recovery_plan=DisasterRecoveryPlan(
                rto_hours=4,
                rpo_hours=1,
                recovery_steps=(
                    "Assess scope of failure.",
                    "Restore from last verified backup via RestoreEngine.",
                    "Validate integrity with audit_completeness_fn.",
                    "Return to full SLA tier and record operator sign-off.",
                ),
            ),
            emergency_mode_plan=EmergencyModeOperationPlan(
                activation_conditions=(
                    "Core database unavailable > 5 minutes.",
                    "SLATier transitions to DEGRADED or UNAVAILABLE.",
                ),
            ),
            testing_procedure=TestingAndRevisionProcedure(
                cadence_days=365,
                test_type="full-dr-exercise",
                last_tested_date="2026-01-15",
            ),
            criticality_analyses=(
                ApplicationDataCriticalityAnalysis(
                    component_id="runtime-core",
                    component_name="InnerLight Runtime Core",
                    criticality=CriticalityTier.CRITICAL,
                    contains_phi=True,
                    rto_hours=4,
                    rpo_hours=1,
                    data_categories=("session_evidence", "snapshot", "event_log"),
                ),
                ApplicationDataCriticalityAnalysis(
                    component_id="audit-trail",
                    component_name="Immutable Event Log",
                    criticality=CriticalityTier.HIGH,
                    contains_phi=False,
                    rto_hours=24,
                    rpo_hours=4,
                    data_categories=("event_log",),
                ),
            ),
        )

        store.save(plan)
        reloaded = store.load("hipaa-2026")
        report = evaluate_contingency_readiness(reloaded, as_of=date(2026, 4, 14))

        assert report.is_ready is True
        assert len(report.spec_results) == 5
        assert all(r.passed for r in report.spec_results)
