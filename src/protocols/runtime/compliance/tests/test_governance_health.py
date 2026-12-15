"""
WQ-UNI-3540 — Tests for GovernanceHealthCheck.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.governance_health import (
    HealthCheckResult,
    HealthReport,
    HealthStatus,
    GovernanceHealthCheck,
)


# --- Helpers ---

def _recent_heartbeat() -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=2)


def _stale_heartbeat() -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=30)


def _always_zero(*args, **kwargs) -> int:
    return 0


def _always_five(*args, **kwargs) -> int:
    return 5


def _all_steps_executed() -> dict[str, int]:
    return {"validate": 3, "enforce": 3, "report": 1}


def _partial_steps() -> dict[str, int]:
    return {"validate": 3, "enforce": 0, "report": 1}


# --- HealthCheckResult ---


class TestHealthCheckResult:
    def test_to_dict(self):
        r = HealthCheckResult(
            check_id="test_1",
            check_name="Test check",
            status=HealthStatus.HEALTHY,
            passed=True,
            expected=">= 1",
            actual="5",
            detail="All good.",
            critical=False,
        )
        d = r.to_dict()
        assert d["check_id"] == "test_1"
        assert d["status"] == "healthy"
        assert d["passed"] is True


# --- HealthReport ---


class TestHealthReport:
    def test_to_dict(self):
        checks = (
            HealthCheckResult(
                check_id="c1", check_name="Check 1", status=HealthStatus.HEALTHY,
                passed=True, expected="ok", actual="ok", detail="", critical=False,
            ),
        )
        report = HealthReport(
            report_id="r1",
            generated_at="2026-05-21T00:00:00Z",
            overall_status=HealthStatus.HEALTHY,
            checks=checks,
            passed_count=1,
            failed_count=0,
            critical_failures=(),
        )
        d = report.to_dict()
        assert d["report_id"] == "r1"
        assert d["overall_status"] == "healthy"
        assert len(d["checks"]) == 1


# --- GovernanceHealthCheck ---


class TestGovernanceHealthCheck:
    def test_all_checks_pass_when_system_healthy(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            artifact_counter=_always_five,
            pipeline_step_checker=_all_steps_executed,
        )
        report = hc.run_all_checks(
            artifact_types=("evf_report",),
            expected_pipeline_steps=("validate", "enforce", "report"),
        )
        assert report.overall_status == HealthStatus.HEALTHY
        assert report.failed_count == 0
        assert len(report.checks) == 5  # 1 engine + 1 artifact + 3 pipeline

    def test_engine_not_running_detected(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_stale_heartbeat)
        report = hc.run_all_checks()
        assert report.overall_status == HealthStatus.UNHEALTHY
        engine_check = [c for c in report.checks if c.check_id == "engine_running"][0]
        assert engine_check.passed is False
        assert engine_check.critical is True
        assert "engine_running" in report.critical_failures

    def test_engine_just_ran_is_healthy(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_recent_heartbeat)
        report = hc.run_all_checks()
        engine_check = [c for c in report.checks if c.check_id == "engine_running"][0]
        assert engine_check.passed is True
        assert engine_check.status == HealthStatus.HEALTHY

    def test_engine_never_run_detected(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=lambda: None)
        report = hc.run_all_checks()
        engine_check = [c for c in report.checks if c.check_id == "engine_running"][0]
        assert engine_check.passed is False
        assert engine_check.actual == "never run"

    def test_no_heartbeat_callable_configured(self):
        hc = GovernanceHealthCheck()
        report = hc.run_all_checks()
        engine_check = [c for c in report.checks if c.check_id == "engine_running"][0]
        assert engine_check.passed is False
        assert "no heartbeat callable configured" == engine_check.actual

    def test_artifacts_not_generated_detected(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            artifact_counter=_always_zero,
        )
        report = hc.run_all_checks(artifact_types=("evf_report",))
        art_check = [c for c in report.checks if c.check_id == "artifacts_evf_report"][0]
        assert art_check.passed is False
        assert art_check.status == HealthStatus.DEGRADED

    def test_artifacts_sufficient_count(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            artifact_counter=_always_five,
        )
        report = hc.run_all_checks(artifact_types=("evf_report",), min_artifact_count=3)
        art_check = [c for c in report.checks if c.check_id == "artifacts_evf_report"][0]
        assert art_check.passed is True
        assert art_check.status == HealthStatus.HEALTHY

    def test_artifacts_below_minimum_detected(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            artifact_counter=_always_zero,
        )
        report = hc.run_all_checks(artifact_types=("evf_report",), min_artifact_count=1)
        art_check = [c for c in report.checks if c.check_id == "artifacts_evf_report"][0]
        assert art_check.passed is False

    def test_no_artifact_counter_configured(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_recent_heartbeat)
        report = hc.run_all_checks(artifact_types=("evf_report",))
        art_check = [c for c in report.checks if c.check_id == "artifacts_evf_report"][0]
        assert art_check.passed is False
        assert "no artifact counter configured" == art_check.actual

    def test_pipeline_step_skipped_detected(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            pipeline_step_checker=_partial_steps,
        )
        report = hc.run_all_checks(expected_pipeline_steps=("validate", "enforce", "report"))
        enforce_check = [c for c in report.checks if c.check_id == "pipeline_enforce"][0]
        assert enforce_check.passed is False
        assert enforce_check.status == HealthStatus.DEGRADED

    def test_pipeline_all_steps_present(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            pipeline_step_checker=_all_steps_executed,
        )
        report = hc.run_all_checks(expected_pipeline_steps=("validate", "enforce", "report"))
        pipeline_checks = [c for c in report.checks if c.check_id.startswith("pipeline_")]
        assert all(c.passed for c in pipeline_checks)

    def test_overall_status_unhealthy_on_critical(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_stale_heartbeat)
        report = hc.run_all_checks()
        assert report.overall_status == HealthStatus.UNHEALTHY

    def test_overall_status_degraded_on_noncritical(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            artifact_counter=_always_zero,
        )
        report = hc.run_all_checks(artifact_types=("evf_report",))
        assert report.overall_status == HealthStatus.DEGRADED

    def test_report_produced_when_monitored_system_down(self):
        """Callable returns None → report still generated without crashing."""
        hc = GovernanceHealthCheck(rule_engine_last_run=lambda: None)
        report = hc.run_all_checks()
        assert report.report_id is not None
        assert report.overall_status == HealthStatus.UNHEALTHY

    def test_no_pipeline_steps_configured_skips_check(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_recent_heartbeat)
        report = hc.run_all_checks()
        pipeline_checks = [c for c in report.checks if c.check_id.startswith("pipeline_")]
        assert len(pipeline_checks) == 0

    def test_no_pipeline_checker_configured(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_recent_heartbeat)
        report = hc.run_all_checks(expected_pipeline_steps=("validate",))
        step_check = [c for c in report.checks if c.check_id == "pipeline_validate"][0]
        assert step_check.passed is False
        assert "no pipeline checker configured" == step_check.actual

    def test_expected_vs_actual_in_result(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            artifact_counter=_always_five,
        )
        report = hc.run_all_checks(artifact_types=("evf_report",))
        art_check = [c for c in report.checks if c.check_id == "artifacts_evf_report"][0]
        assert art_check.expected is not None
        assert art_check.actual is not None

    def test_report_to_dict_roundtrip(self):
        hc = GovernanceHealthCheck(
            rule_engine_last_run=_recent_heartbeat,
            artifact_counter=_always_five,
            pipeline_step_checker=_all_steps_executed,
        )
        report = hc.run_all_checks(
            artifact_types=("evf_report",),
            expected_pipeline_steps=("validate",),
        )
        d = report.to_dict()
        assert d["overall_status"] in ("healthy", "degraded", "unhealthy")
        json.dumps(d)

    def test_critical_failure_populates_failures_tuple(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_stale_heartbeat)
        report = hc.run_all_checks()
        assert "engine_running" in report.critical_failures

    def test_no_critical_failures_when_all_pass(self):
        hc = GovernanceHealthCheck(rule_engine_last_run=_recent_heartbeat)
        report = hc.run_all_checks()
        assert report.critical_failures == ()
