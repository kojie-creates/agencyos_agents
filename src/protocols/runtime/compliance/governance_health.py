"""
WQ-UNI-3540 — Governance System Self-Integrity Monitoring.

Monitors governance system health from a separate check path. Detects:
1. Rule engine not running (stale heartbeat)
2. Expected artifacts not being generated
3. Pipeline steps silently skipped

Design:
    - HealthStatus: Closed enum (healthy / degraded / unhealthy).
    - HealthCheckResult / HealthReport: Frozen dataclasses.
    - GovernanceHealthCheck: Callable-injection pattern enforces separate check path.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass(frozen=True)
class HealthCheckResult:
    check_id: str
    check_name: str
    status: HealthStatus
    passed: bool
    expected: Any
    actual: Any
    detail: str
    critical: bool

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "check_name": self.check_name,
            "status": self.status.value,
            "passed": self.passed,
            "expected": self.expected,
            "actual": self.actual,
            "detail": self.detail,
            "critical": self.critical,
        }


@dataclass(frozen=True)
class HealthReport:
    report_id: str
    generated_at: str
    overall_status: HealthStatus
    checks: tuple[HealthCheckResult, ...]
    passed_count: int
    failed_count: int
    critical_failures: tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "overall_status": self.overall_status.value,
            "checks": [c.to_dict() for c in self.checks],
            "passed_count": self.passed_count,
            "failed_count": self.failed_count,
            "critical_failures": list(self.critical_failures),
        }


class GovernanceHealthCheck:
    """Monitor governance system integrity from a separate check path.

    All monitored functions are injected as callables. The health checker
    never imports the modules it monitors.
    """

    def __init__(
        self,
        rule_engine_last_run: Callable[[], datetime | None] | None = None,
        artifact_counter: Callable[[str, datetime, datetime], int] | None = None,
        pipeline_step_checker: Callable[[], dict[str, int]] | None = None,
    ):
        self._rule_engine_last_run = rule_engine_last_run
        self._artifact_counter = artifact_counter
        self._pipeline_step_checker = pipeline_step_checker

    def run_all_checks(
        self,
        max_idle_minutes: int = 15,
        artifact_types: tuple[str, ...] | None = None,
        min_artifact_count: int = 1,
        window_hours: int = 24,
        expected_pipeline_steps: tuple[str, ...] | None = None,
    ) -> HealthReport:
        generated_at = datetime.now(timezone.utc).isoformat()
        report_id = str(uuid.uuid4())
        checks: list[HealthCheckResult] = []

        checks.append(self.check_engine_running(max_idle_minutes=max_idle_minutes))

        for atype in (artifact_types or ()):
            checks.append(self.check_artifacts_generated(
                artifact_type=atype,
                min_count=min_artifact_count,
                window_hours=window_hours,
            ))

        if expected_pipeline_steps is not None:
            checks.extend(self.check_pipeline_completeness(expected_steps=expected_pipeline_steps))

        passed_count = sum(1 for c in checks if c.passed)
        failed_count = len(checks) - passed_count
        critical_failures = tuple(c.check_id for c in checks if c.critical and not c.passed)

        if any(not c.passed and c.critical for c in checks):
            overall_status = HealthStatus.UNHEALTHY
        elif failed_count > 0:
            overall_status = HealthStatus.DEGRADED
        else:
            overall_status = HealthStatus.HEALTHY

        return HealthReport(
            report_id=report_id,
            generated_at=generated_at,
            overall_status=overall_status,
            checks=tuple(checks),
            passed_count=passed_count,
            failed_count=failed_count,
            critical_failures=critical_failures,
        )

    def check_engine_running(self, max_idle_minutes: int = 15) -> HealthCheckResult:
        check_id = "engine_running"
        if self._rule_engine_last_run is None:
            return HealthCheckResult(
                check_id=check_id,
                check_name="Rule engine heartbeat",
                status=HealthStatus.UNHEALTHY,
                passed=False,
                expected=f"last run within {max_idle_minutes} minutes",
                actual="no heartbeat callable configured",
                detail="Rule engine last-run callable is not configured.",
                critical=True,
            )

        last_run = self._rule_engine_last_run()
        if last_run is None:
            return HealthCheckResult(
                check_id=check_id,
                check_name="Rule engine heartbeat",
                status=HealthStatus.UNHEALTHY,
                passed=False,
                expected=f"last run within {max_idle_minutes} minutes",
                actual="never run",
                detail="Rule engine has never run — no heartbeat recorded.",
                critical=True,
            )

        idle_minutes = (datetime.now(timezone.utc) - last_run).total_seconds() / 60.0
        passed = idle_minutes <= max_idle_minutes

        return HealthCheckResult(
            check_id=check_id,
            check_name="Rule engine heartbeat",
            status=HealthStatus.HEALTHY if passed else HealthStatus.UNHEALTHY,
            passed=passed,
            expected=f"last run within {max_idle_minutes} minutes",
            actual=f"last run {idle_minutes:.1f} minutes ago",
            detail=f"Rule engine last run at {last_run.isoformat()} ({idle_minutes:.1f} min ago).",
            critical=True,
        )

    def check_artifacts_generated(
        self,
        artifact_type: str,
        min_count: int = 1,
        window_hours: int = 24,
    ) -> HealthCheckResult:
        check_id = f"artifacts_{artifact_type}"
        if self._artifact_counter is None:
            return HealthCheckResult(
                check_id=check_id,
                check_name=f"Artifact generation: {artifact_type}",
                status=HealthStatus.DEGRADED,
                passed=False,
                expected=f">= {min_count} in {window_hours}h",
                actual="no artifact counter configured",
                detail=f"Artifact counter callable not configured for '{artifact_type}'.",
                critical=False,
            )

        now = datetime.now(timezone.utc)
        window_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
        count = self._artifact_counter(artifact_type, window_start, now)
        passed = count >= min_count

        return HealthCheckResult(
            check_id=check_id,
            check_name=f"Artifact generation: {artifact_type}",
            status=HealthStatus.HEALTHY if passed else HealthStatus.DEGRADED,
            passed=passed,
            expected=f">= {min_count} in {window_hours}h",
            actual=str(count),
            detail=f"'{artifact_type}' artifacts in window: {count} (min expected: {min_count}).",
            critical=False,
        )

    def check_pipeline_completeness(
        self,
        expected_steps: tuple[str, ...],
    ) -> tuple[HealthCheckResult, ...]:
        results: list[HealthCheckResult] = []

        if self._pipeline_step_checker is None:
            for step in expected_steps:
                results.append(HealthCheckResult(
                    check_id=f"pipeline_{step}",
                    check_name=f"Pipeline step: {step}",
                    status=HealthStatus.DEGRADED,
                    passed=False,
                    expected="executed",
                    actual="no pipeline checker configured",
                    detail=f"Cannot verify pipeline step '{step}' — checker not configured.",
                    critical=False,
                ))
            return tuple(results)

        step_counts = self._pipeline_step_checker()
        for step in expected_steps:
            count = step_counts.get(step, 0)
            passed = count > 0
            results.append(HealthCheckResult(
                check_id=f"pipeline_{step}",
                check_name=f"Pipeline step: {step}",
                status=HealthStatus.HEALTHY if passed else HealthStatus.DEGRADED,
                passed=passed,
                expected="executed at least once",
                actual=f"executed {count} times",
                detail=f"Pipeline step '{step}' executed {count} time(s).",
                critical=False,
            ))

        return tuple(results)
