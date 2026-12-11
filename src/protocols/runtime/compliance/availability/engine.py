# WQ-UNI-106
"""
WQ-UNI-106 — SOC 2 A1.1/A1.3 Availability SLAs & Recovery Testing Engine.

AvailabilityEngine — tracks availability SLA compliance, schedules recovery tests,
and generates compliance reports.

SOC 2 Trust Services Criteria:
  A1.1 — The entity maintains, monitors, and evaluates current processing
         capacity and use of system components to facilitate system
         availability for meeting availability commitments.
  A1.3 — The entity tests recovery plan procedures supporting system
         recovery to meet availability commitments.

Design constraints:
  - Constructor injection only. No module-level singletons.
  - Integrates with WQ-UNI-006 monitoring infrastructure via callback.
  - Does not modify governance rules.
  - All timestamps are ISO8601 UTC.
  - All dataclasses are frozen.

Usage:
    engine = AvailabilityEngine(
        monitoring_callback=wq_uni_006_monitor.get_availability_data,
        cadence_days=90,  # quarterly recovery tests
    )
    engine.register_sla(availability_sla)
    engine.register_recovery_target(recovery_target)
    engine.schedule_recovery_test(target_id, test_type)
    report = engine.generate_sla_report(period_start, period_end)
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import field
from datetime import datetime, timezone, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from .schema import (
    AvailabilitySLA,
    AvailabilityTier,
    RecoveryTarget,
    RecoveryTestRecord,
    RecoveryTestType,
    SLAReport,
    TestResult,
)

# WQ-UNI-408: ControlViolationWriter integration (additive — follows incident_response engine pattern)
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


def _utc_now() -> str:
    """Return current UTC timestamp as ISO8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _generate_id(prefix: str) -> str:
    """Generate a unique identifier with the given prefix."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


class AvailabilityEngine:
    """
    Engine for tracking availability SLA compliance and recovery testing.

    Integrates with WQ-UNI-006 monitoring infrastructure to compute
    availability metrics and generate compliance reports.

    Attributes:
        cadence_days: Default cadence in days for scheduling recovery tests.
    """

    def __init__(
        self,
        monitoring_callback: Optional[Callable[[str, str, str], float]] = None,
        cadence_days: int = 90,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the AvailabilityEngine.

        Args:
            monitoring_callback: Optional callback to fetch availability data
                from WQ-UNI-006 monitoring infrastructure. Signature:
                (sla_id, period_start, period_end) -> availability_percentage.
            cadence_days: Default cadence in days for scheduling recovery tests.
            control_writer: Optional ControlViolationWriter for OBEXGATE integration (WQ-UNI-408).
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
        """
        self._slas: Dict[str, AvailabilitySLA] = {}
        self._recovery_targets: Dict[str, RecoveryTarget] = {}
        self._test_records: Dict[str, RecoveryTestRecord] = {}
        self._test_schedule: Dict[str, List[str]] = {}  # target_id -> [test_ids]
        self._monitoring_callback = monitoring_callback
        self.cadence_days = cadence_days
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )
        self._lock = threading.Lock()

    def register_sla(self, sla: AvailabilitySLA) -> None:
        """
        Register an availability SLA for tracking.

        Args:
            sla: The AvailabilitySLA to register.
        """
        with self._lock:
            self._slas[sla.sla_id] = sla

    def register_recovery_target(self, target: RecoveryTarget) -> None:
        """
        Register a recovery target for tracking.

        Args:
            target: The RecoveryTarget to register.
        """
        with self._lock:
            self._recovery_targets[target.target_id] = target
            if target.target_id not in self._test_schedule:
                self._test_schedule[target.target_id] = []

    def get_sla(self, sla_id: str) -> Optional[AvailabilitySLA]:
        """
        Retrieve a registered SLA by ID.

        Args:
            sla_id: The SLA identifier.

        Returns:
            The AvailabilitySLA if found, None otherwise.
        """
        with self._lock:
            return self._slas.get(sla_id)

    def get_recovery_target(self, target_id: str) -> Optional[RecoveryTarget]:
        """
        Retrieve a registered recovery target by ID.

        Args:
            target_id: The target identifier.

        Returns:
            The RecoveryTarget if found, None otherwise.
        """
        with self._lock:
            return self._recovery_targets.get(target_id)

    def track_sla(
        self,
        sla_id: str,
        period_start: str,
        period_end: str,
    ) -> Optional[float]:
        """
        Track availability for an SLA over a specified period.

        Integrates with WQ-UNI-006 monitoring infrastructure to fetch
        actual availability data.

        Args:
            sla_id: The SLA identifier to track.
            period_start: ISO8601 UTC start of the measurement period.
            period_end: ISO8601 UTC end of the measurement period.

        Returns:
            Actual availability percentage for the period, or None if
            monitoring callback is not configured or SLA not found.
        """
        with self._lock:
            sla = self._slas.get(sla_id)
            if sla is None:
                return None

        if self._monitoring_callback is None:
            return None

        try:
            availability = self._monitoring_callback(sla_id, period_start, period_end)
            return availability
        except Exception:
            return None

    def schedule_recovery_test(
        self,
        target_id: str,
        test_type: RecoveryTestType,
        scheduled_date: Optional[str] = None,
        tester_role: str = "operator",
    ) -> Optional[str]:
        """
        Schedule a recovery test for a registered target.

        Creates a RecoveryTestRecord with result NOT_RUN until executed.

        Args:
            target_id: The RecoveryTarget to test.
            test_type: Type of recovery test to perform.
            scheduled_date: ISO8601 UTC date for the test. Defaults to now.
            tester_role: Role responsible for test execution.

        Returns:
            The test_id of the scheduled test, or None if target not found.
        """
        with self._lock:
            target = self._recovery_targets.get(target_id)
            if target is None:
                return None

            if scheduled_date is None:
                scheduled_date = _utc_now()

            test_id = _generate_id("test")
            next_test_date = self._compute_next_test_date(scheduled_date)

            record = RecoveryTestRecord(
                test_id=test_id,
                target_id=target_id,
                test_type=test_type,
                scheduled_date=scheduled_date,
                executed_date=None,
                result=TestResult.NOT_RUN,
                rto_achieved_hours=None,
                rpo_achieved_hours=None,
                issues_found=(),
                remediation_plan="",
                tester_role=tester_role,
                evidence_location="",
                next_test_date=next_test_date,
            )

            self._test_records[test_id] = record
            if target_id not in self._test_schedule:
                self._test_schedule[target_id] = []
            self._test_schedule[target_id].append(test_id)

            return test_id

    def record_test_result(
        self,
        test_id: str,
        result: TestResult,
        rto_achieved_hours: Optional[float] = None,
        rpo_achieved_hours: Optional[float] = None,
        issues_found: Optional[List[str]] = None,
        remediation_plan: str = "",
        evidence_location: str = "",
        notes: str = "",
        executed_date: Optional[str] = None,
    ) -> bool:
        """
        Record the result of a completed recovery test.

        Updates the RecoveryTestRecord with actual outcomes.

        Args:
            test_id: The test record to update.
            result: The TestResult outcome.
            rto_achieved_hours: Actual RTO achieved in hours.
            rpo_achieved_hours: Actual RPO achieved in hours.
            issues_found: List of issues identified during the test.
            remediation_plan: Plan to address any issues found.
            evidence_location: Reference to test evidence artifacts.
            notes: Optional notes for auditors.
            executed_date: ISO8601 UTC date of test execution. Defaults to now.

        Returns:
            True if the record was updated, False if test_id not found.
        """
        with self._lock:
            if test_id not in self._test_records:
                return False

            existing = self._test_records[test_id]
            if executed_date is None:
                executed_date = _utc_now()
            updated = RecoveryTestRecord(
                test_id=test_id,
                target_id=existing.target_id,
                test_type=existing.test_type,
                scheduled_date=existing.scheduled_date,
                executed_date=executed_date,
                result=result,
                rto_achieved_hours=rto_achieved_hours,
                rpo_achieved_hours=rpo_achieved_hours,
                issues_found=tuple(issues_found or []),
                remediation_plan=remediation_plan,
                tester_role=existing.tester_role,
                evidence_location=evidence_location,
                next_test_date=existing.next_test_date,
                notes=notes,
            )
            self._test_records[test_id] = updated

            # Update recovery target validation date if test passed
            if result in (TestResult.PASSED, TestResult.PASSED_WITH_ISSUES):
                target = self._recovery_targets.get(existing.target_id)
                if target:
                    updated_target = RecoveryTarget(
                        target_id=target.target_id,
                        system_name=target.system_name,
                        rto_hours=target.rto_hours,
                        rpo_hours=target.rpo_hours,
                        recovery_priority=target.recovery_priority,
                        sla_id=target.sla_id,
                        dependencies=target.dependencies,
                        last_validated=_utc_now(),
                        description=target.description,
                    )
                    self._recovery_targets[existing.target_id] = updated_target

            return True

    def get_test_records_for_target(
        self,
        target_id: str,
        result_filter: Optional[TestResult] = None,
    ) -> Tuple[RecoveryTestRecord, ...]:
        """
        Retrieve test records for a recovery target.

        Args:
            target_id: The target to filter by.
            result_filter: Optional filter by TestResult.

        Returns:
            Tuple of RecoveryTestRecord matching the criteria.
        """
        with self._lock:
            test_ids = self._test_schedule.get(target_id, [])
            records = []
            for tid in test_ids:
                record = self._test_records.get(tid)
                if record is None:
                    continue
                if result_filter is None or record.result == result_filter:
                    records.append(record)
            return tuple(records)

    def get_overdue_tests(self, as_of: Optional[str] = None) -> Tuple[RecoveryTestRecord, ...]:
        """
        Retrieve all test records that are overdue.

        A test is overdue if:
          - Result is NOT_RUN and scheduled_date has passed, OR
          - Result is not NOT_RUN and next_test_date has passed

        Args:
            as_of: Reference ISO8601 UTC timestamp. Defaults to now.

        Returns:
            Tuple of overdue RecoveryTestRecord.
        """
        if as_of is None:
            as_of = _utc_now()

        with self._lock:
            return self._overdue_tests_locked(as_of)

    def _overdue_tests_locked(self, as_of: str) -> Tuple[RecoveryTestRecord, ...]:
        """
        Lockless overdue-test scan. Caller MUST already hold self._lock.

        Extracted so generate_sla_report() (which holds the lock) can reuse the
        scan without re-acquiring the non-reentrant lock (which would deadlock).
        """
        overdue = []
        for record in self._test_records.values():
            if record.result == TestResult.NOT_RUN:
                if record.scheduled_date <= as_of:
                    overdue.append(record)
            else:
                if record.next_test_date <= as_of:
                    overdue.append(record)
        return tuple(overdue)

    def generate_sla_report(
        self,
        period_start: str,
        period_end: str,
        report_id: Optional[str] = None,
    ) -> SLAReport:
        """
        Generate an SLA compliance report for the specified period.

        Aggregates all registered SLAs, recovery targets, and test records
        executed within the period. Computes overall availability from
        WQ-UNI-006 monitoring data if callback is configured.

        Args:
            period_start: ISO8601 UTC start of the reporting period.
            period_end: ISO8601 UTC end of the reporting period.
            report_id: Optional explicit report ID. Generated if not provided.

        Returns:
            SLAReport with all compliance data for the period.
        """
        with self._lock:
            if report_id is None:
                report_id = _generate_id("sla-report")

            generated_at = _utc_now()

            # Collect test records executed within the period
            test_records = []
            for record in self._test_records.values():
                if record.executed_date is not None:
                    if period_start <= record.executed_date <= period_end:
                        test_records.append(record)

            # Compute overall availability from monitoring data
            overall_availability = 100.0  # Default if no monitoring callback
            if self._monitoring_callback is not None and self._slas:
                availabilities = []
                for sla in self._slas.values():
                    avail = self._monitoring_callback(
                        sla.sla_id, period_start, period_end
                    )
                    if avail is not None:
                        availabilities.append(avail)
                if availabilities:
                    overall_availability = sum(availabilities) / len(availabilities)

            # Determine compliance status
            compliance_status = self._compute_compliance_status(
                slas=list(self._slas.values()),
                test_records=tuple(test_records),
                overall_availability=overall_availability,
            )

            # WQ-UNI-408: Emit soc2_availability_violation when non-compliant or recovery test overdue
            # Only check overdue tests when we have a writer to avoid unnecessary lock acquisition
            if self._control_writer and _CONTROL_VIOLATION_AVAILABLE:
                if compliance_status == "non_compliant":
                    self._emit_availability_violation(period_start, period_end)

                # Check for overdue tests as a separate compliance trigger (WQ-UNI-408)
                # Use the lockless scan — we already hold self._lock here, and the
                # public get_overdue_tests() re-acquires the non-reentrant lock (deadlock).
                overdue_tests = self._overdue_tests_locked(period_end)
                if overdue_tests:
                    self._emit_availability_violation(period_start, period_end)

            return SLAReport(
                report_id=report_id,
                generated_at=generated_at,
                period_start=period_start,
                period_end=period_end,
                slas=tuple(self._slas.values()),
                recovery_targets=tuple(self._recovery_targets.values()),
                test_records=tuple(test_records),
                overall_availability=round(overall_availability, 4),
                compliance_status=compliance_status,
            )

    def _compute_compliance_status(
        self,
        slas: List[AvailabilitySLA],
        test_records: Tuple[RecoveryTestRecord, ...],
        overall_availability: float,
    ) -> str:
        """
        Compute overall compliance status from SLA and test data.

        Rules:
          - "compliant" if all SLAs met and all required tests passed
          - "non_compliant" if any SLA missed or critical tests failed
          - "partial" if minor gaps exist (e.g., tests pending)

        Args:
            slas: List of registered SLAs.
            test_records: Test records in the period.
            overall_availability: Computed availability percentage.

        Returns:
            Compliance status string.
        """
        if not slas:
            return "non_compliant"

        # Check if availability meets minimum SLA tier
        min_tier = min(sla.uptime_percentage() for sla in slas)
        if overall_availability < min_tier:
            return "non_compliant"

        # Check test results
        if not test_records:
            return "partial"  # No tests executed in period

        failed_tests = [
            t for t in test_records if t.result == TestResult.FAILED
        ]
        if failed_tests:
            return "non_compliant"

        not_run_tests = [
            t for t in test_records if t.result == TestResult.NOT_RUN
        ]
        if not_run_tests:
            return "partial"

        return "compliant"

    def _compute_next_test_date(self, base_date: str) -> str:
        """
        Compute the next test date based on cadence.

        Args:
            base_date: ISO8601 UTC base date.

        Returns:
            ISO8601 UTC date for next scheduled test.
        """
        try:
            base = datetime.fromisoformat(base_date.replace("Z", "+00:00"))
        except ValueError:
            base = datetime.now(timezone.utc)

        next_date = base + timedelta(days=self.cadence_days)
        return next_date.isoformat()

    def _emit_availability_violation(
        self,
        period_start: str,
        period_end: str,
    ) -> None:
        """
        Emit a soc2_availability_violation ControlViolationRecord (WQ-UNI-408).

        Called from generate_sla_report() when compliance_status is "non_compliant"
        or when recovery tests are overdue. Follows the ControlViolationWriter pattern
        from incident_response/engine.py.
        """
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        violation = ControlViolationRecord(
            control_id="UCL-043",
            rule_id="soc2-availability-sla-A1-A2",
            actor_id="availability-engine",
            violation_type="soc2_availability_violation",
            detected_at=_utc_now(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns operational systems; SOC 2 A1.1/A1.3 availability SLA is an operational commitment; TSC criteria A1.1/A1.2/A1.3 mapped via UCL-043",
        )
        self._control_writer.write(
            violation=violation,
            trace_id=f"availability-{_generate_id('sla-report')}",
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            try:
                canonical_incident_emit(violation, engine=self._incident_engine)
            except Exception:
                pass  # Non-blocking — emit failure must not break availability engine

    def list_slas(self) -> Tuple[AvailabilitySLA, ...]:
        """Return all registered SLAs."""
        with self._lock:
            return tuple(self._slas.values())

    def list_recovery_targets(self) -> Tuple[RecoveryTarget, ...]:
        """Return all registered recovery targets."""
        with self._lock:
            return tuple(self._recovery_targets.values())

    def list_test_records(self) -> Tuple[RecoveryTestRecord, ...]:
        """Return all test records."""
        with self._lock:
            return tuple(self._test_records.values())
