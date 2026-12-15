# WQ-UNI-106
"""
Tests for Availability SLA & Recovery Testing Module (WQ-UNI-106).

Coverage:
  - Schema enum completeness and string values
  - AvailabilitySLA frozen dataclass construction and methods
  - RecoveryTarget frozen dataclass construction
  - RecoveryTestRecord frozen dataclass construction
  - SLAReport frozen dataclass construction
  - AvailabilityEngine.track_sla() — with and without monitoring callback
  - AvailabilityEngine.schedule_recovery_test() — happy path and missing target
  - AvailabilityEngine.record_test_result() — update and validation
  - AvailabilityEngine.generate_sla_report() — compliance status computation
  - AvailabilityEngine.get_overdue_tests() — overdue detection
  - All timestamps are ISO8601 UTC
  - All dataclasses are frozen
  - Integration with WQ-UNI-006 monitoring infrastructure pattern
"""

from __future__ import annotations

import re
from datetime import datetime, timezone, timedelta

import pytest

from src.protocols.runtime.compliance.availability.schema import (
    AvailabilitySLA,
    AvailabilityTier,
    RecoveryTarget,
    RecoveryTestRecord,
    RecoveryTestType,
    SLAReport,
    TestResult,
)
from src.protocols.runtime.compliance.availability.engine import AvailabilityEngine


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ISO8601_UTC_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"  # date + time
    r"(\.\d+)?"                                 # optional fractional seconds
    r"(\+00:00|Z)$"                             # UTC offset
)


def _is_utc_iso8601(value: str) -> bool:
    """Check if a string is a valid UTC ISO8601 timestamp."""
    return bool(ISO8601_UTC_RE.match(value))


def _make_test_sla(**overrides) -> AvailabilitySLA:
    """Helper to create a test AvailabilitySLA."""
    defaults = dict(
        sla_id="test-sla",
        system_name="Test System",
        tier=AvailabilityTier.TIER_99_9,
        measurement_window="monthly",
        exclusions=("scheduled_maintenance", "force_majeure"),
        monitoring_source="wq-uni-006-monitor",
        created_at=datetime.now(timezone.utc).isoformat(),
        description="Test SLA for unit tests",
    )
    defaults.update(overrides)
    return AvailabilitySLA(**defaults)


def _make_test_target(**overrides) -> RecoveryTarget:
    """Helper to create a test RecoveryTarget."""
    defaults = dict(
        target_id="test-target",
        system_name="Test System",
        rto_hours=4.0,
        rpo_hours=1.0,
        recovery_priority=1,
        sla_id="test-sla",
        dependencies=(),
        last_validated=None,
        description="Test recovery target",
    )
    defaults.update(overrides)
    return RecoveryTarget(**defaults)


def _make_test_record(**overrides) -> RecoveryTestRecord:
    """Helper to create a test RecoveryTestRecord."""
    defaults = dict(
        test_id="test-001",
        target_id="test-target",
        test_type=RecoveryTestType.TABLETOP,
        scheduled_date=datetime.now(timezone.utc).isoformat(),
        executed_date=None,
        result=TestResult.NOT_RUN,
        rto_achieved_hours=None,
        rpo_achieved_hours=None,
        issues_found=(),
        remediation_plan="",
        tester_role="operator",
        evidence_location="",
        next_test_date=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
        notes="",
    )
    defaults.update(overrides)
    return RecoveryTestRecord(**defaults)


# ---------------------------------------------------------------------------
# Schema — AvailabilityTier enum
# ---------------------------------------------------------------------------

class TestAvailabilityTierEnum:
    def test_all_five_tiers_present(self):
        values = {t.value for t in AvailabilityTier}
        assert values == {"99.0", "99.9", "99.95", "99.99", "99.999"}

    def test_is_str_subclass(self):
        for tier in AvailabilityTier:
            assert isinstance(tier, str)

    def test_uptime_percentage_values(self):
        # uptime_percentage() is a method on AvailabilitySLA instances, not the enum
        # Verify enum values are correct strings
        assert AvailabilityTier.TIER_99.value == "99.0"
        assert AvailabilityTier.TIER_99_9.value == "99.9"
        assert AvailabilityTier.TIER_99_95.value == "99.95"
        assert AvailabilityTier.TIER_99_99.value == "99.99"
        assert AvailabilityTier.TIER_99_999.value == "99.999"


# ---------------------------------------------------------------------------
# Schema — RecoveryTestType enum
# ---------------------------------------------------------------------------

class TestRecoveryTestTypeEnum:
    def test_all_five_test_types_present(self):
        values = {t.value for t in RecoveryTestType}
        assert values == {
            "tabletop", "simulated_failover", "full_dr_exercise",
            "backup_restore", "component_recovery"
        }

    def test_is_str_subclass(self):
        for test_type in RecoveryTestType:
            assert isinstance(test_type, str)


# ---------------------------------------------------------------------------
# Schema — TestResult enum
# ---------------------------------------------------------------------------

class TestTestResultEnum:
    def test_all_five_results_present(self):
        values = {r.value for r in TestResult}
        assert values == {
            "passed", "passed_with_issues", "failed", "blocked", "not_run"
        }

    def test_is_str_subclass(self):
        for result in TestResult:
            assert isinstance(result, str)


# ---------------------------------------------------------------------------
# Schema — AvailabilitySLA
# ---------------------------------------------------------------------------

class TestAvailabilitySLA:
    def test_construction(self):
        sla = _make_test_sla()
        assert sla.sla_id == "test-sla"
        assert sla.system_name == "Test System"
        assert sla.tier == AvailabilityTier.TIER_99_9
        assert sla.measurement_window == "monthly"
        assert sla.monitoring_source == "wq-uni-006-monitor"

    def test_frozen(self):
        sla = _make_test_sla()
        with pytest.raises((AttributeError, TypeError)):
            sla.sla_id = "mutated"  # type: ignore[misc]

    def test_to_dict_keys(self):
        sla = _make_test_sla()
        d = sla.to_dict()
        assert set(d.keys()) == {
            "sla_id", "system_name", "tier", "measurement_window",
            "exclusions", "monitoring_source", "created_at", "description"
        }

    def test_to_dict_tier_is_string(self):
        sla = _make_test_sla()
        d = sla.to_dict()
        assert d["tier"] == "99.9"

    def test_uptime_percentage(self):
        sla = _make_test_sla(tier=AvailabilityTier.TIER_99_99)
        assert sla.uptime_percentage() == 99.99

    def test_max_downtime_minutes_annual_99_9(self):
        sla = _make_test_sla(tier=AvailabilityTier.TIER_99_9)
        # 99.9% = 0.1% downtime = 0.001 * 365 * 24 * 60 = 525.6 minutes
        downtime = sla.max_downtime_minutes(period_days=365)
        assert abs(downtime - 525.6) < 1.0  # Allow small rounding difference

    def test_max_downtime_minutes_monthly_99_9(self):
        sla = _make_test_sla(tier=AvailabilityTier.TIER_99_9)
        # 99.9% = 0.1% downtime = 0.001 * 30 * 24 * 60 = 43.2 minutes
        downtime = sla.max_downtime_minutes(period_days=30)
        assert abs(downtime - 43.2) < 1.0

    def test_exclusions_tuple(self):
        sla = _make_test_sla(exclusions=("maintenance", "force_majeure"))
        assert isinstance(sla.exclusions, tuple)

    def test_to_dict_exclusions_is_list(self):
        sla = _make_test_sla()
        d = sla.to_dict()
        assert isinstance(d["exclusions"], list)


# ---------------------------------------------------------------------------
# Schema — RecoveryTarget
# ---------------------------------------------------------------------------

class TestRecoveryTarget:
    def test_construction(self):
        target = _make_test_target()
        assert target.target_id == "test-target"
        assert target.system_name == "Test System"
        assert target.rto_hours == 4.0
        assert target.rpo_hours == 1.0
        assert target.recovery_priority == 1

    def test_frozen(self):
        target = _make_test_target()
        with pytest.raises((AttributeError, TypeError)):
            target.rto_hours = 8.0  # type: ignore[misc]

    def test_to_dict_keys(self):
        target = _make_test_target()
        d = target.to_dict()
        assert set(d.keys()) == {
            "target_id", "system_name", "rto_hours", "rpo_hours",
            "recovery_priority", "sla_id", "dependencies",
            "last_validated", "description"
        }

    def test_dependencies_tuple(self):
        target = _make_test_target(dependencies=("dep-1", "dep-2"))
        assert isinstance(target.dependencies, tuple)

    def test_to_dict_dependencies_is_list(self):
        target = _make_test_target(dependencies=("dep-1", "dep-2"))
        d = target.to_dict()
        assert isinstance(d["dependencies"], list)

    def test_last_validated_none(self):
        target = _make_test_target(last_validated=None)
        assert target.last_validated is None

    def test_last_validated_iso8601(self):
        ts = datetime.now(timezone.utc).isoformat()
        target = _make_test_target(last_validated=ts)
        assert target.last_validated == ts


# ---------------------------------------------------------------------------
# Schema — RecoveryTestRecord
# ---------------------------------------------------------------------------

class TestRecoveryTestRecord:
    def test_construction_not_run(self):
        record = _make_test_record()
        assert record.result == TestResult.NOT_RUN
        assert record.executed_date is None
        assert record.rto_achieved_hours is None

    def test_construction_passed(self):
        record = _make_test_record(
            result=TestResult.PASSED,
            executed_date=datetime.now(timezone.utc).isoformat(),
            rto_achieved_hours=3.5,
            rpo_achieved_hours=0.8,
        )
        assert record.result == TestResult.PASSED
        assert record.rto_achieved_hours == 3.5

    def test_frozen(self):
        record = _make_test_record()
        with pytest.raises((AttributeError, TypeError)):
            record.result = TestResult.PASSED  # type: ignore[misc]

    def test_to_dict_keys(self):
        record = _make_test_record()
        d = record.to_dict()
        assert set(d.keys()) == {
            "test_id", "target_id", "test_type", "scheduled_date",
            "executed_date", "result", "rto_achieved_hours",
            "rpo_achieved_hours", "issues_found", "remediation_plan",
            "tester_role", "evidence_location", "next_test_date", "notes"
        }

    def test_to_dict_test_type_is_string(self):
        record = _make_test_record(test_type=RecoveryTestType.FULL_DR_EXERCISE)
        d = record.to_dict()
        assert d["test_type"] == "full_dr_exercise"

    def test_to_dict_result_is_string(self):
        record = _make_test_record(result=TestResult.PASSED_WITH_ISSUES)
        d = record.to_dict()
        assert d["result"] == "passed_with_issues"

    def test_issues_found_tuple(self):
        record = _make_test_record(issues_found=("issue1", "issue2"))
        assert isinstance(record.issues_found, tuple)

    def test_to_dict_issues_found_is_list(self):
        record = _make_test_record(issues_found=("issue1", "issue2"))
        d = record.to_dict()
        assert isinstance(d["issues_found"], list)


# ---------------------------------------------------------------------------
# Schema — SLAReport
# ---------------------------------------------------------------------------

class TestSLAReport:
    def test_construction(self):
        sla = _make_test_sla()
        target = _make_test_target()
        ts = datetime.now(timezone.utc).isoformat()
        report = SLAReport(
            report_id="report-001",
            generated_at=ts,
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T23:59:59+00:00",
            slas=(sla,),
            recovery_targets=(target,),
            test_records=(),
            overall_availability=99.95,
            compliance_status="compliant",
        )
        assert report.report_id == "report-001"
        assert len(report.slas) == 1
        assert report.overall_availability == 99.95

    def test_frozen(self):
        ts = datetime.now(timezone.utc).isoformat()
        report = SLAReport(
            report_id="report-001",
            generated_at=ts,
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T23:59:59+00:00",
            slas=(),
            recovery_targets=(),
            test_records=(),
            overall_availability=99.9,
            compliance_status="partial",
        )
        with pytest.raises((AttributeError, TypeError)):
            report.compliance_status = "mutated"  # type: ignore[misc]

    def test_to_dict_structure(self):
        ts = datetime.now(timezone.utc).isoformat()
        report = SLAReport(
            report_id="report-001",
            generated_at=ts,
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T23:59:59+00:00",
            slas=(),
            recovery_targets=(),
            test_records=(),
            overall_availability=99.9,
            compliance_status="compliant",
        )
        d = report.to_dict()
        assert "report_id" in d
        assert "generated_at" in d
        assert "slas" in d
        assert "recovery_targets" in d
        assert "test_records" in d
        assert "overall_availability" in d
        assert "compliance_status" in d

    def test_generated_at_is_utc_iso8601(self):
        ts = datetime.now(timezone.utc).isoformat()
        report = SLAReport(
            report_id="report-001",
            generated_at=ts,
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T23:59:59+00:00",
            slas=(),
            recovery_targets=(),
            test_records=(),
            overall_availability=99.9,
            compliance_status="compliant",
        )
        assert _is_utc_iso8601(report.generated_at)


# ---------------------------------------------------------------------------
# Engine — AvailabilityEngine
# ---------------------------------------------------------------------------

class TestAvailabilityEngineInit:
    def test_construction_no_callback(self):
        engine = AvailabilityEngine()
        assert engine.cadence_days == 90

    def test_construction_with_callback(self):
        callback = lambda sla_id, start, end: 99.9
        engine = AvailabilityEngine(monitoring_callback=callback, cadence_days=30)
        assert engine.cadence_days == 30


class TestRegisterSLA:
    def setup_method(self):
        self.engine = AvailabilityEngine()

    def test_register_and_get_sla(self):
        sla = _make_test_sla()
        self.engine.register_sla(sla)
        retrieved = self.engine.get_sla("test-sla")
        assert retrieved == sla

    def test_get_unknown_sla(self):
        retrieved = self.engine.get_sla("unknown")
        assert retrieved is None

    def test_list_slas(self):
        sla1 = _make_test_sla(sla_id="sla-1")
        sla2 = _make_test_sla(sla_id="sla-2")
        self.engine.register_sla(sla1)
        self.engine.register_sla(sla2)
        slas = self.engine.list_slas()
        assert len(slas) == 2


class TestRegisterRecoveryTarget:
    def setup_method(self):
        self.engine = AvailabilityEngine()

    def test_register_and_get_target(self):
        target = _make_test_target()
        self.engine.register_recovery_target(target)
        retrieved = self.engine.get_recovery_target("test-target")
        assert retrieved == target

    def test_get_unknown_target(self):
        retrieved = self.engine.get_recovery_target("unknown")
        assert retrieved is None

    def test_list_recovery_targets(self):
        target1 = _make_test_target(target_id="target-1")
        target2 = _make_test_target(target_id="target-2")
        self.engine.register_recovery_target(target1)
        self.engine.register_recovery_target(target2)
        targets = self.engine.list_recovery_targets()
        assert len(targets) == 2


class TestTrackSLA:
    def setup_method(self):
        self.callback_calls = []

        def mock_callback(sla_id: str, start: str, end: str) -> float:
            self.callback_calls.append((sla_id, start, end))
            return 99.95

        self.engine = AvailabilityEngine(monitoring_callback=mock_callback)

    def test_track_sla_with_callback(self):
        sla = _make_test_sla()
        self.engine.register_sla(sla)
        availability = self.engine.track_sla(
            "test-sla",
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert availability == 99.95
        assert len(self.callback_calls) == 1
        assert self.callback_calls[0][0] == "test-sla"

    def test_track_sla_unknown_sla(self):
        availability = self.engine.track_sla(
            "unknown",
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert availability is None

    def test_track_sla_no_callback(self):
        engine_no_callback = AvailabilityEngine()
        sla = _make_test_sla()
        engine_no_callback.register_sla(sla)
        availability = engine_no_callback.track_sla(
            "test-sla",
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert availability is None


class TestScheduleRecoveryTest:
    def setup_method(self):
        self.engine = AvailabilityEngine()
        self.engine.register_recovery_target(_make_test_target())

    def test_schedule_test_returns_test_id(self):
        test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
        )
        assert test_id is not None
        assert test_id.startswith("test-")

    def test_schedule_test_unknown_target(self):
        test_id = self.engine.schedule_recovery_test(
            "unknown-target",
            RecoveryTestType.TABLETOP,
        )
        assert test_id is None

    def test_schedule_test_creates_not_run_record(self):
        test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.SIMULATED_FAILOVER,
        )
        records = self.engine.list_test_records()
        assert len(records) == 1
        assert records[0].test_id == test_id
        assert records[0].result == TestResult.NOT_RUN

    def test_schedule_test_with_explicit_date(self):
        scheduled = "2026-06-15T10:00:00+00:00"
        test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
            scheduled_date=scheduled,
        )
        records = self.engine.list_test_records()
        assert records[0].scheduled_date == scheduled

    def test_schedule_test_with_tester_role(self):
        test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
            tester_role="compliance-officer",
        )
        records = self.engine.list_test_records()
        assert records[0].tester_role == "compliance-officer"


class TestRecordTestResult:
    def setup_method(self):
        self.engine = AvailabilityEngine()
        self.engine.register_recovery_target(_make_test_target())
        self.test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
        )

    def test_record_passed_result(self):
        success = self.engine.record_test_result(
            self.test_id,
            TestResult.PASSED,
            rto_achieved_hours=3.5,
            rpo_achieved_hours=0.8,
        )
        assert success is True
        records = self.engine.list_test_records()
        assert records[0].result == TestResult.PASSED
        assert records[0].rto_achieved_hours == 3.5
        assert records[0].rpo_achieved_hours == 0.8
        assert records[0].executed_date is not None
        assert _is_utc_iso8601(records[0].executed_date)

    def test_record_with_issues(self):
        success = self.engine.record_test_result(
            self.test_id,
            TestResult.PASSED_WITH_ISSUES,
            issues_found=["Backup took longer than RTO", "Documentation outdated"],
            remediation_plan="Update runbook and optimize backup procedure",
        )
        assert success is True
        records = self.engine.list_test_records()
        assert len(records[0].issues_found) == 2

    def test_record_unknown_test_id(self):
        success = self.engine.record_test_result(
            "unknown-test-id",
            TestResult.PASSED,
        )
        assert success is False

    def test_record_updates_target_validation(self):
        self.engine.record_test_result(
            self.test_id,
            TestResult.PASSED,
        )
        target = self.engine.get_recovery_target("test-target")
        assert target.last_validated is not None

    def test_record_failed_result(self):
        self.engine.record_test_result(
            self.test_id,
            TestResult.FAILED,
            issues_found=["Failover did not complete within RTO"],
        )
        records = self.engine.list_test_records()
        assert records[0].result == TestResult.FAILED


class TestGetTestRecordsForTarget:
    def setup_method(self):
        self.engine = AvailabilityEngine()
        self.engine.register_recovery_target(_make_test_target())
        self.engine.schedule_recovery_test("test-target", RecoveryTestType.TABLETOP)
        self.engine.schedule_recovery_test("test-target", RecoveryTestType.BACKUP_RESTORE)

    def test_get_all_records_for_target(self):
        records = self.engine.get_test_records_for_target("test-target")
        assert len(records) == 2

    def test_filter_by_result(self):
        records = self.engine.get_test_records_for_target(
            "test-target",
            result_filter=TestResult.NOT_RUN,
        )
        assert len(records) == 2

    def test_filter_no_matches(self):
        records = self.engine.get_test_records_for_target(
            "test-target",
            result_filter=TestResult.PASSED,
        )
        assert len(records) == 0


class TestGetOverdueTests:
    def setup_method(self):
        self.engine = AvailabilityEngine()
        self.engine.register_recovery_target(_make_test_target())

    def test_overdue_not_run_test(self):
        past_date = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
            scheduled_date=past_date,
        )
        overdue = self.engine.get_overdue_tests()
        assert len(overdue) == 1
        assert overdue[0].result == TestResult.NOT_RUN

    def test_not_overdue_future_test(self):
        future_date = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
        self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
            scheduled_date=future_date,
        )
        overdue = self.engine.get_overdue_tests()
        assert len(overdue) == 0

    def test_overdue_completed_test(self):
        # Schedule and complete a test, then check if next_test_date is past
        past_date = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()
        test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
            scheduled_date=past_date,
        )
        self.engine.record_test_result(test_id, TestResult.PASSED)
        overdue = self.engine.get_overdue_tests()
        # Should be overdue since next_test_date is cadence_days after scheduled
        assert len(overdue) == 1


class TestGenerateSLAReport:
    def setup_method(self):
        self.engine = AvailabilityEngine()
        self.engine.register_sla(_make_test_sla())
        self.engine.register_recovery_target(_make_test_target())

    def test_generate_report_structure(self):
        report = self.engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert report.report_id is not None
        assert _is_utc_iso8601(report.generated_at)
        assert len(report.slas) == 1
        assert len(report.recovery_targets) == 1

    def test_generate_report_compliant(self):
        # Schedule and pass a test within the period
        test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
            scheduled_date="2026-01-15T10:00:00+00:00",
        )
        self.engine.record_test_result(
            test_id,
            TestResult.PASSED,
            rto_achieved_hours=3.0,
            rpo_achieved_hours=0.5,
            executed_date="2026-01-16T10:00:00+00:00",
        )
        report = self.engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert report.compliance_status == "compliant"

    def test_generate_report_non_compliant_failed_test(self):
        test_id = self.engine.schedule_recovery_test(
            "test-target",
            RecoveryTestType.TABLETOP,
            scheduled_date="2026-01-15T10:00:00+00:00",
        )
        self.engine.record_test_result(
            test_id,
            TestResult.FAILED,
            issues_found=["Test failed"],
            executed_date="2026-01-16T10:00:00+00:00",
        )
        report = self.engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert report.compliance_status == "non_compliant"

    def test_generate_report_partial_no_tests(self):
        # No tests executed in period
        report = self.engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert report.compliance_status == "partial"

    def test_generate_report_with_monitoring_callback(self):
        def mock_callback(sla_id, start, end):
            return 99.95

        engine = AvailabilityEngine(monitoring_callback=mock_callback)
        engine.register_sla(_make_test_sla())
        report = engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert report.overall_availability == 99.95

    def test_generate_report_explicit_report_id(self):
        report = self.engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
            report_id="custom-report-id",
        )
        assert report.report_id == "custom-report-id"

    def test_generate_report_to_dict(self):
        report = self.engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        d = report.to_dict()
        assert isinstance(d["slas"], list)
        assert isinstance(d["recovery_targets"], list)
        assert isinstance(d["test_records"], list)


class TestListTestRecords:
    def setup_method(self):
        self.engine = AvailabilityEngine()
        self.engine.register_recovery_target(_make_test_target())

    def test_list_test_records(self):
        self.engine.schedule_recovery_test("test-target", RecoveryTestType.TABLETOP)
        self.engine.schedule_recovery_test("test-target", RecoveryTestType.BACKUP_RESTORE)
        records = self.engine.list_test_records()
        assert len(records) == 2


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_full_workflow(self):
        """Test complete workflow from SLA registration to report generation."""
        # Setup monitoring callback simulating WQ-UNI-006 integration
        availability_data = {
            "sla-core": 99.95,
            "sla-dr": 99.9,
        }

        def monitoring_callback(sla_id, start, end):
            return availability_data.get(sla_id, 99.0)

        engine = AvailabilityEngine(monitoring_callback=monitoring_callback, cadence_days=90)

        # Register SLAs
        sla_core = AvailabilitySLA(
            sla_id="sla-core",
            system_name="Core Platform",
            tier=AvailabilityTier.TIER_99_9,
            measurement_window="monthly",
            exclusions=("scheduled_maintenance",),
            monitoring_source="wq-uni-006-monitor",
            created_at=datetime.now(timezone.utc).isoformat(),
            description="Core platform availability SLA",
        )
        sla_dr = AvailabilitySLA(
            sla_id="sla-dr",
            system_name="DR System",
            tier=AvailabilityTier.TIER_99,
            measurement_window="quarterly",
            exclusions=("force_majeure",),
            monitoring_source="wq-uni-006-monitor",
            created_at=datetime.now(timezone.utc).isoformat(),
            description="DR system availability SLA",
        )
        engine.register_sla(sla_core)
        engine.register_sla(sla_dr)

        # Register recovery targets
        target_core = RecoveryTarget(
            target_id="target-core",
            system_name="Core Platform",
            rto_hours=2.0,
            rpo_hours=0.5,
            recovery_priority=1,
            sla_id="sla-core",
            dependencies=(),
            last_validated=None,
        )
        target_dr = RecoveryTarget(
            target_id="target-dr",
            system_name="DR System",
            rto_hours=4.0,
            rpo_hours=1.0,
            recovery_priority=2,
            sla_id="sla-dr",
            dependencies=("target-core",),
            last_validated=None,
        )
        engine.register_recovery_target(target_core)
        engine.register_recovery_target(target_dr)

        # Schedule and execute recovery tests
        test_id_core = engine.schedule_recovery_test(
            "target-core",
            RecoveryTestType.SIMULATED_FAILOVER,
            scheduled_date="2026-01-15T10:00:00+00:00",
        )
        test_id_dr = engine.schedule_recovery_test(
            "target-dr",
            RecoveryTestType.TABLETOP,
            scheduled_date="2026-01-20T14:00:00+00:00",
        )

        engine.record_test_result(
            test_id_core,
            TestResult.PASSED,
            rto_achieved_hours=1.8,
            rpo_achieved_hours=0.4,
            executed_date="2026-01-16T10:00:00+00:00",
        )
        engine.record_test_result(
            test_id_dr,
            TestResult.PASSED_WITH_ISSUES,
            issues_found=["Runbook step 3 unclear"],
            remediation_plan="Update DR runbook section 3",
            executed_date="2026-01-21T14:00:00+00:00",
        )

        # Track SLA performance
        core_avail = engine.track_sla(
            "sla-core",
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )
        assert core_avail == 99.95

        # Generate report
        report = engine.generate_sla_report(
            "2026-01-01T00:00:00+00:00",
            "2026-01-31T23:59:59+00:00",
        )

        assert report.compliance_status == "compliant"
        assert report.overall_availability == 99.925  # Average of 99.95 and 99.9
        assert len(report.test_records) == 2
        assert len(report.slas) == 2
        assert len(report.recovery_targets) == 2


# ---------------------------------------------------------------------------
# WQ-ATTEST-18: AvailabilityEngine 84% -> >=90% — real behavior.
# Violation emit (non_compliant + overdue), compliance-status branches,
# next-test-date fallback, _emit_availability_violation incident path.
# ---------------------------------------------------------------------------

from unittest.mock import MagicMock  # noqa: E402


class TestAvailabilityAttest:
    def test_report_non_compliant_emits_violation(self):
        writer = MagicMock()
        # callback returns availability BELOW the 99.9 tier -> non_compliant
        engine = AvailabilityEngine(
            monitoring_callback=lambda *a: 50.0, control_writer=writer,
        )
        engine.register_sla(_make_test_sla())
        report = engine.generate_sla_report(
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T00:00:00+00:00",
        )
        assert report.compliance_status == "non_compliant"
        assert writer.write.called

    def test_report_overdue_test_emits_violation(self):
        writer = MagicMock()
        # high availability -> SLA itself compliant, but an overdue NOT_RUN test fires
        engine = AvailabilityEngine(
            monitoring_callback=lambda *a: 100.0, control_writer=writer,
        )
        engine.register_sla(_make_test_sla())
        overdue = _make_test_record(
            test_id="ov-1",
            scheduled_date="2020-01-01T00:00:00+00:00",  # long past
            executed_date=None, result=TestResult.NOT_RUN,
        )
        engine._test_records["ov-1"] = overdue
        engine.generate_sla_report(
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-12-31T00:00:00+00:00",
        )
        assert writer.write.called

    def test_compliance_status_no_slas_is_non_compliant(self):
        engine = AvailabilityEngine()
        report = engine.generate_sla_report(
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T00:00:00+00:00",
        )
        assert report.compliance_status == "non_compliant"

    def test_compliance_status_partial_no_tests(self):
        # SLA met (100%) but no test records in period -> partial
        engine = AvailabilityEngine(monitoring_callback=lambda *a: 100.0)
        engine.register_sla(_make_test_sla())
        report = engine.generate_sla_report(
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T00:00:00+00:00",
        )
        assert report.compliance_status == "partial"

    def test_compliance_status_compliant_passed_test(self):
        engine = AvailabilityEngine(monitoring_callback=lambda *a: 100.0)
        engine.register_sla(_make_test_sla())
        passed = _make_test_record(
            test_id="ok-1", executed_date="2026-01-15T00:00:00+00:00",
            result=TestResult.PASSED,
        )
        engine._test_records["ok-1"] = passed
        report = engine.generate_sla_report(
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T00:00:00+00:00",
        )
        assert report.compliance_status == "compliant"

    def test_compliance_status_failed_test_non_compliant(self):
        engine = AvailabilityEngine(monitoring_callback=lambda *a: 100.0)
        engine.register_sla(_make_test_sla())
        failed = _make_test_record(
            test_id="bad-1", executed_date="2026-01-15T00:00:00+00:00",
            result=TestResult.FAILED,
        )
        engine._test_records["bad-1"] = failed
        report = engine.generate_sla_report(
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T00:00:00+00:00",
        )
        assert report.compliance_status == "non_compliant"

    def test_next_test_date_bad_input_falls_back_to_now(self):
        engine = AvailabilityEngine(cadence_days=30)
        out = engine._compute_next_test_date("not-a-date")
        # falls back to now+cadence -> valid ISO string, no raise
        assert _is_utc_iso8601(out)

    def test_emit_violation_incident_path_non_blocking(self):
        writer = MagicMock()
        incident = MagicMock()
        incident.record_incident = MagicMock()
        engine = AvailabilityEngine(
            monitoring_callback=lambda *a: 10.0,
            control_writer=writer, incident_engine=incident,
        )
        engine.register_sla(_make_test_sla())
        # Must not raise even though incident engine is exercised
        engine.generate_sla_report(
            period_start="2026-01-01T00:00:00+00:00",
            period_end="2026-01-31T00:00:00+00:00",
        )
        assert writer.write.called
