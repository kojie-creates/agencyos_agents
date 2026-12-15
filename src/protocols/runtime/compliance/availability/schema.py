# WQ-UNI-106
"""
WQ-UNI-106 — SOC 2 A1.1/A1.3 Availability SLAs & Recovery Testing Schema.

Defines frozen dataclasses and enumerations for tracking system availability
SLA commitments and recovery testing procedures.

SOC 2 Trust Services Criteria:
  A1.1 — The entity maintains, monitors, and evaluates current processing
         capacity and use of system components to facilitate system
         availability for meeting availability commitments.
  A1.3 — The entity tests recovery plan procedures supporting system
         recovery to meet availability commitments.

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All timestamps are ISO8601 UTC strings.
  4. SLA targets are explicit strings/numbers — no inference.
  5. Integrates with WQ-UNI-006 monitoring infrastructure via monitoring_source field.

Dependencies:
  - runtime/availability/sla.py (SLATier, DegradedMode, SystemStatus)
  - WQ-UNI-006 continuous monitoring infrastructure (referenced via monitoring_source)
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class AvailabilityTier(str, enum.Enum):
    """
    Availability SLA tier commitments.

    Values represent uptime percentage targets. These are explicit
    commitments, not inferred from system behavior.

    Values:
        TIER_99       — 99% uptime (≈ 87.6 hours downtime/year)
        TIER_99_9     — 99.9% uptime (≈ 8.76 hours downtime/year)
        TIER_99_95    — 99.95% uptime (≈ 4.38 hours downtime/year)
        TIER_99_99    — 99.99% uptime (≈ 52.6 minutes downtime/year)
        TIER_99_999   — 99.999% uptime (≈ 5.26 minutes downtime/year)
    """
    TIER_99 = "99.0"
    TIER_99_9 = "99.9"
    TIER_99_95 = "99.95"
    TIER_99_99 = "99.99"
    TIER_99_999 = "99.999"


class RecoveryTestType(str, enum.Enum):
    """
    Type of recovery test procedure.

    Values:
        TABLETOP          — Discussion-based exercise, team walks through scenarios
        SIMULATED_FAILOVER — Controlled failover test in non-production
        FULL_DR_EXERCISE  — Full disaster recovery exercise with actual failover
        BACKUP_RESTORE    — Verification of backup restoration procedure
        COMPONENT_RECOVERY — Recovery test for individual system component
    """
    TABLETOP = "tabletop"
    SIMULATED_FAILOVER = "simulated_failover"
    FULL_DR_EXERCISE = "full_dr_exercise"
    BACKUP_RESTORE = "backup_restore"
    COMPONENT_RECOVERY = "component_recovery"


class TestResult(str, enum.Enum):
    """
    Outcome of a recovery test.

    Values:
        PASSED          — All test objectives met successfully
        PASSED_WITH_ISSUES — Objectives met but issues identified
        FAILED          — One or more test objectives not met
        BLOCKED         — Test could not be completed due to external factors
        NOT_RUN         — Test scheduled but not yet executed
    """
    PASSED = "passed"
    PASSED_WITH_ISSUES = "passed_with_issues"
    FAILED = "failed"
    BLOCKED = "blocked"
    NOT_RUN = "not_run"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AvailabilitySLA:
    """
    Immutable availability SLA commitment record.

    Defines the availability target for a system or service component,
    with explicit uptime percentage and measurement parameters.

    Fields:
        sla_id:             Unique identifier for this SLA (e.g. "sla-core-platform").
        system_name:        Name of the system or service this SLA applies to.
        tier:               AvailabilityTier representing the uptime commitment.
        measurement_window: Window over which availability is measured (e.g. "monthly",
                            "quarterly", "annual").
        exclusions:         Tuple of excluded scenarios (e.g. "scheduled_maintenance",
                            "force_majeure") that don't count against availability.
        monitoring_source:  Reference to WQ-UNI-006 monitoring infrastructure
                            that measures this SLA (e.g. "wq-uni-006-monitor").
        created_at:         ISO8601 UTC timestamp of SLA creation.
        description:        Human-readable description of the SLA scope.
    """
    sla_id: str
    system_name: str
    tier: AvailabilityTier
    measurement_window: str
    exclusions: Tuple[str, ...]
    monitoring_source: str
    created_at: str
    description: str = ""

    def uptime_percentage(self) -> float:
        """Return the uptime percentage as a float."""
        return float(self.tier.value)

    def max_downtime_minutes(self, period_days: int = 365) -> float:
        """
        Calculate maximum allowable downtime in minutes for a given period.

        Args:
            period_days: Number of days in the measurement period (default: annual).

        Returns:
            Maximum downtime in minutes that still meets the SLA.
        """
        total_minutes = period_days * 24 * 60
        downtime_percentage = 100.0 - self.uptime_percentage()
        return total_minutes * (downtime_percentage / 100.0)

    def to_dict(self) -> dict:
        return {
            "sla_id": self.sla_id,
            "system_name": self.system_name,
            "tier": self.tier.value,
            "measurement_window": self.measurement_window,
            "exclusions": list(self.exclusions),
            "monitoring_source": self.monitoring_source,
            "created_at": self.created_at,
            "description": self.description,
        }


@dataclass(frozen=True)
class RecoveryTarget:
    """
    Immutable recovery target specification.

    Defines RTO (Recovery Time Objective) and RPO (Recovery Point Objective)
    for a system or component, aligned with availability commitments.

    Fields:
        target_id:          Unique identifier (e.g. "rt-core-db").
        system_name:        Name of the system or component.
        rto_hours:          Recovery Time Objective in hours — maximum acceptable
                            time to restore service after disruption.
        rpo_hours:          Recovery Point Objective in hours — maximum acceptable
                            data loss measured in time.
        recovery_priority:  Integer priority (1 = highest) for recovery ordering
                            when multiple systems need recovery.
        sla_id:             Reference to the AvailabilitySLA this target supports.
        dependencies:       Tuple of target_ids that must be recovered first
                            (recovery order dependencies).
        last_validated:     ISO8601 UTC date of last RTO/RPO validation, or None.
        description:        Human-readable description of the recovery scope.
    """
    target_id: str
    system_name: str
    rto_hours: float
    rpo_hours: float
    recovery_priority: int
    sla_id: str
    dependencies: Tuple[str, ...]
    last_validated: Optional[str]
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "target_id": self.target_id,
            "system_name": self.system_name,
            "rto_hours": self.rto_hours,
            "rpo_hours": self.rpo_hours,
            "recovery_priority": self.recovery_priority,
            "sla_id": self.sla_id,
            "dependencies": list(self.dependencies),
            "last_validated": self.last_validated,
            "description": self.description,
        }


@dataclass(frozen=True)
class RecoveryTestRecord:
    """
    Immutable record of a recovery test execution.

    Documents the execution and outcome of a recovery test procedure
    as required by SOC 2 A1.3.

    Fields:
        test_id:            Unique identifier for the test record.
        target_id:          Reference to the RecoveryTarget being tested.
        test_type:          Type of recovery test performed (RecoveryTestType).
        scheduled_date:     ISO8601 UTC date the test was scheduled for.
        executed_date:      ISO8601 UTC date the test was actually executed,
                            or None if not yet run.
        result:             TestResult outcome of the test.
        rto_achieved_hours: Actual RTO achieved in hours, or None if not measured.
        rpo_achieved_hours: Actual RPO achieved in hours, or None if not measured.
        issues_found:       Tuple of issue descriptions identified during test.
        remediation_plan:   Description of remediation for any issues, or empty.
        tester_role:        Role responsible for test execution.
        evidence_location:  Reference to evidence artifacts (logs, screenshots).
        next_test_date:     ISO8601 UTC date of next scheduled test.
        notes:              Optional free-text notes for auditors.
    """
    test_id: str
    target_id: str
    test_type: RecoveryTestType
    scheduled_date: str
    executed_date: Optional[str]
    result: TestResult
    rto_achieved_hours: Optional[float]
    rpo_achieved_hours: Optional[float]
    issues_found: Tuple[str, ...]
    remediation_plan: str
    tester_role: str
    evidence_location: str
    next_test_date: str
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "test_id": self.test_id,
            "target_id": self.target_id,
            "test_type": self.test_type.value,
            "scheduled_date": self.scheduled_date,
            "executed_date": self.executed_date,
            "result": self.result.value,
            "rto_achieved_hours": self.rto_achieved_hours,
            "rpo_achieved_hours": self.rpo_achieved_hours,
            "issues_found": list(self.issues_found),
            "remediation_plan": self.remediation_plan,
            "tester_role": self.tester_role,
            "evidence_location": self.evidence_location,
            "next_test_date": self.next_test_date,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class SLAReport:
    """
    Immutable report aggregating availability SLA status and recovery test records.

    Generated periodically to report on availability compliance posture.

    Fields:
        report_id:          Unique identifier for the report.
        generated_at:       ISO8601 UTC timestamp of report generation.
        period_start:       ISO8601 UTC start of the reporting period.
        period_end:         ISO8601 UTC end of the reporting period.
        slas:               Tuple of AvailabilitySLA records covered by this report.
        recovery_targets:   Tuple of RecoveryTarget records covered by this report.
        test_records:       Tuple of RecoveryTestRecord records executed in period.
        overall_availability: Computed availability percentage for the period
                              (derived from WQ-UNI-006 monitoring data).
        compliance_status:  Overall compliance status string ("compliant",
                            "non_compliant", or "partial").
    """
    report_id: str
    generated_at: str
    period_start: str
    period_end: str
    slas: Tuple[AvailabilitySLA, ...]
    recovery_targets: Tuple[RecoveryTarget, ...]
    test_records: Tuple[RecoveryTestRecord, ...]
    overall_availability: float
    compliance_status: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "slas": [s.to_dict() for s in self.slas],
            "recovery_targets": [t.to_dict() for t in self.recovery_targets],
            "test_records": [t.to_dict() for t in self.test_records],
            "overall_availability": self.overall_availability,
            "compliance_status": self.compliance_status,
        }
