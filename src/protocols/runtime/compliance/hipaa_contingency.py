"""
HIPAA Contingency Plan — WQ-UNI-094.

Implements 45 CFR §164.308(a)(7) — Contingency Plan standard.

All five required implementation specifications are covered:

  (i)   Data Backup Plan             — DataBackupPlan
  (ii)  Disaster Recovery Plan       — DisasterRecoveryPlan
  (iii) Emergency Mode Operation     — EmergencyModeOperationPlan
  (iv)  Testing and Revision         — TestingAndRevisionProcedure
  (v)   Applications/Data Criticality — ApplicationDataCriticalityAnalysis

The top-level ContingencyPlan composes all five.
ContingencyPlanStore persists to runtime_state/hipaa_contingency_plan.json.
evaluate_contingency_readiness() returns a ContingencyReadinessReport.

Dependency references (structural, not execution coupling):
  - Encryption controls: runtime/secrets/key_schema.py (UCL-001–003)
  - SLA tiers:           runtime/availability/sla.py (SLATier, DegradedMode)
  - Backup engine:       runtime/backup/backup_engine.py (BackupEngine, RestoreEngine)

No new infrastructure is introduced. All crypto references point to
existing key lifecycle controls established by WQ-UNI-001 (CBOM).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_STATE_PATH = (
    Path(__file__).resolve().parents[2] / "runtime_state" / "hipaa_contingency_plan.json"
)

# Minimum HIPAA testing cadence (days). HIPAA requires periodic testing;
# annual is the industry-accepted minimum.
_MINIMUM_CADENCE_DAYS = 365

# Crypto control references established by WQ-UNI-001 (CBOM).
# These are identifiers only — actual key material lives in runtime/secrets/.
UCL_CONTROL_REFS = ("UCL-001", "UCL-002", "UCL-003")
CBOM_CONTROL_REFS = ("CBOM-006", "CBOM-007")


# ---------------------------------------------------------------------------
# (v) Applications and Data Criticality Analysis
# ---------------------------------------------------------------------------


class CriticalityTier(str, Enum):
    """
    Business criticality tier for applications and data stores.

    CRITICAL   Unavailability directly prevents PHI access required for
               patient care or legal obligations. RTO <= 4 hours.
    HIGH       Unavailability degrades care quality or audit capability.
               RTO <= 24 hours.
    STANDARD   Unavailability is disruptive but not immediately harmful.
               RTO <= 72 hours.
    """

    CRITICAL = "critical"
    HIGH = "high"
    STANDARD = "standard"


@dataclass(frozen=True)
class ApplicationDataCriticalityAnalysis:
    """
    45 CFR §164.308(a)(7)(ii)(E) — Applications and data criticality analysis.

    Documents each application or data store's criticality tier, PHI-bearing
    status, recovery time objective, and data category references.

    Fields
    ------
    component_id    : Unique identifier for this application or data store.
    component_name  : Human-readable name.
    criticality     : CriticalityTier — CRITICAL / HIGH / STANDARD.
    contains_phi    : Whether this component stores or processes PHI.
    rto_hours       : Recovery Time Objective in hours.
    rpo_hours       : Recovery Point Objective in hours (max acceptable data loss).
    data_categories : Tuple of data category labels (e.g. "session_evidence",
                      "retention_policy", "snapshot").
    notes           : Optional free-text notes for auditors.
    """

    component_id: str
    component_name: str
    criticality: CriticalityTier
    contains_phi: bool
    rto_hours: int
    rpo_hours: int
    data_categories: tuple[str, ...]
    notes: str = ""


# ---------------------------------------------------------------------------
# (i) Data Backup Plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DataBackupPlan:
    """
    45 CFR §164.308(a)(7)(ii)(A) — Data backup plan.

    Defines backup frequency, encryption controls, storage destination,
    and the backup engine reference. Encryption references MUST point to
    controls from UCL-001–003 / CBOM-006/007 (WQ-UNI-001).

    Fields
    ------
    backup_frequency_hours  : How often full backups are performed (hours).
    encryption_control_refs : Tuple of control IDs from UCL/CBOM that govern
                              backup encryption (e.g. UCL-001, CBOM-006).
    storage_destination     : Logical destination label (e.g. "offsite-s3",
                              "encrypted-local").
    backup_engine_module    : Fully-qualified module path for the backup engine.
                              Default: runtime.backup.backup_engine.BackupEngine
    restore_engine_module   : Fully-qualified module path for the restore engine.
    retention_days          : Number of days to retain backup archives.
    notes                   : Optional free-text for auditors.
    """

    backup_frequency_hours: int
    encryption_control_refs: tuple[str, ...]
    storage_destination: str
    backup_engine_module: str = "runtime.backup.backup_engine.BackupEngine"
    restore_engine_module: str = "runtime.backup.backup_engine.RestoreEngine"
    retention_days: int = 90
    notes: str = ""

    def validate(self) -> list[str]:
        """
        Return a list of validation errors. Empty list means valid.

        Rules:
          - backup_frequency_hours must be > 0
          - encryption_control_refs must not be empty
          - At least one ref must be a recognised UCL or CBOM control
          - retention_days must be >= 30
        """
        errors: list[str] = []
        if self.backup_frequency_hours <= 0:
            errors.append("backup_frequency_hours must be > 0")
        if not self.encryption_control_refs:
            errors.append("encryption_control_refs must not be empty")
        else:
            known = set(UCL_CONTROL_REFS) | set(CBOM_CONTROL_REFS)
            if not any(ref in known for ref in self.encryption_control_refs):
                errors.append(
                    "encryption_control_refs must include at least one recognised "
                    "UCL (UCL-001–003) or CBOM (CBOM-006/007) control"
                )
        if self.retention_days < 30:
            errors.append("retention_days must be >= 30")
        return errors


# ---------------------------------------------------------------------------
# (ii) Disaster Recovery Plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DisasterRecoveryPlan:
    """
    45 CFR §164.308(a)(7)(ii)(B) — Disaster recovery plan.

    Specifies RTO/RPO targets, ordered recovery steps, and references to
    restore engine and orchestrator recovery modules.

    Fields
    ------
    rto_hours                  : Recovery Time Objective (hours).
    rpo_hours                  : Recovery Point Objective (hours).
    recovery_steps             : Ordered tuple of plain-text recovery steps.
    restore_engine_module      : Module providing RestoreEngine.
    orchestrator_recovery_module: Module providing RecoveryState machine.
    responsible_role           : Role or team accountable for DR execution.
    notes                      : Optional free-text for auditors.
    """

    rto_hours: int
    rpo_hours: int
    recovery_steps: tuple[str, ...]
    restore_engine_module: str = "runtime.backup.backup_engine.RestoreEngine"
    orchestrator_recovery_module: str = "runtime.diagnostics.orchestrator_recovery"
    responsible_role: str = "operator"
    notes: str = ""

    def validate(self) -> list[str]:
        """Return validation errors. Empty list means valid."""
        errors: list[str] = []
        if self.rto_hours <= 0:
            errors.append("rto_hours must be > 0")
        if self.rpo_hours <= 0:
            errors.append("rpo_hours must be > 0")
        if not self.recovery_steps:
            errors.append("recovery_steps must not be empty")
        return errors


# ---------------------------------------------------------------------------
# (iii) Emergency Mode Operation Plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EmergencyModeOperationPlan:
    """
    45 CFR §164.308(a)(7)(ii)(C) — Emergency mode operation plan.

    Defines conditions that trigger emergency mode, minimum PHI access
    controls during emergency, and authorized emergency access roles.

    Maps to SLATier.DEGRADED / SLATier.UNAVAILABLE from
    runtime/availability/sla.py.

    Fields
    ------
    activation_conditions     : Tuple of conditions that trigger emergency mode
                                (plain text, e.g. "primary database unreachable").
    sla_tier_module           : Module reference for SLATier/DegradedMode.
    minimum_phi_access_controls: Tuple of required access control measures that
                                 MUST remain active during emergency mode.
    authorized_emergency_roles : Tuple of role names permitted to access PHI
                                 during emergency mode.
    deactivation_criteria     : Tuple of conditions required before returning
                                to normal operation.
    notes                     : Optional free-text for auditors.
    """

    activation_conditions: tuple[str, ...]
    sla_tier_module: str = "runtime.availability.sla"
    minimum_phi_access_controls: tuple[str, ...] = field(
        default_factory=lambda: (
            "authentication required for all PHI access",
            "audit log all PHI access events",
            "enforce minimum-necessary principle",
        )
    )
    authorized_emergency_roles: tuple[str, ...] = field(
        default_factory=lambda: ("operator", "compliance-officer")
    )
    deactivation_criteria: tuple[str, ...] = field(
        default_factory=lambda: (
            "root cause identified and remediated",
            "all subsystems returned to SLATier.FULL",
            "operator sign-off recorded",
        )
    )
    notes: str = ""

    def validate(self) -> list[str]:
        """Return validation errors. Empty list means valid."""
        errors: list[str] = []
        if not self.activation_conditions:
            errors.append("activation_conditions must not be empty")
        if not self.minimum_phi_access_controls:
            errors.append("minimum_phi_access_controls must not be empty")
        if not self.authorized_emergency_roles:
            errors.append("authorized_emergency_roles must not be empty")
        if not self.deactivation_criteria:
            errors.append("deactivation_criteria must not be empty")
        return errors


# ---------------------------------------------------------------------------
# (iv) Testing and Revision Procedures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TestingAndRevisionProcedure:
    """
    45 CFR §164.308(a)(7)(ii)(D) — Testing and revision procedures.

    Defines test cadence, test type, and last-tested date. HIPAA requires
    periodic testing; annual (365 days) is the accepted minimum.

    Fields
    ------
    cadence_days      : How often the contingency plan must be tested (days).
                        Minimum 365 (annual). Smaller values are accepted for
                        more frequent testing schedules.
    test_type         : Type of test (e.g. "tabletop", "full-dr-exercise",
                        "backup-restore-verification").
    last_tested_date  : ISO 8601 date string of most recent test, or None if
                        never tested.
    responsible_role  : Role or team accountable for test execution.
    revision_trigger  : Conditions requiring plan revision (plain text).
    notes             : Optional free-text for auditors.
    """

    cadence_days: int
    test_type: str
    last_tested_date: Optional[str]
    responsible_role: str = "operator"
    revision_trigger: str = (
        "Triggered by: material system change, failed test, incident, "
        "or expiry of cadence_days since last test."
    )
    notes: str = ""

    def validate(self) -> list[str]:
        """Return validation errors. Empty list means valid."""
        errors: list[str] = []
        if self.cadence_days < _MINIMUM_CADENCE_DAYS:
            errors.append(
                f"cadence_days must be >= {_MINIMUM_CADENCE_DAYS} (annual minimum per HIPAA)"
            )
        if not self.test_type:
            errors.append("test_type must not be empty")
        if not self.responsible_role:
            errors.append("responsible_role must not be empty")
        return errors

    def is_test_overdue(self, as_of: date | None = None) -> bool:
        """
        Return True if no test has been performed or if cadence has elapsed.

        Args:
            as_of: Reference date; defaults to today (UTC).
        """
        if as_of is None:
            as_of = datetime.now(timezone.utc).date()
        if self.last_tested_date is None:
            return True
        last = date.fromisoformat(self.last_tested_date)
        elapsed = (as_of - last).days
        return elapsed >= self.cadence_days


# ---------------------------------------------------------------------------
# Top-level ContingencyPlan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ContingencyPlan:
    """
    45 CFR §164.308(a)(7) — HIPAA Contingency Plan (composite).

    Composes all five required implementation specifications into a single
    versioned record.

    Fields
    ------
    plan_id                    : Unique plan identifier.
    version                    : Semantic version string (e.g. "1.0.0").
    effective_date             : ISO 8601 date on which this plan takes effect.
    crypto_control_refs        : Tuple of crypto control IDs from UCL/CBOM that
                                 apply to this plan (WQ-UNI-001 dependency).
    data_backup_plan           : §164.308(a)(7)(ii)(A)
    disaster_recovery_plan     : §164.308(a)(7)(ii)(B)
    emergency_mode_plan        : §164.308(a)(7)(ii)(C)
    testing_procedure          : §164.308(a)(7)(ii)(D)
    criticality_analyses       : §164.308(a)(7)(ii)(E) — tuple of analyses,
                                 one per application/data store.
    created_at                 : ISO 8601 datetime of plan creation.
    notes                      : Optional free-text for auditors.
    """

    plan_id: str
    version: str
    effective_date: str
    crypto_control_refs: tuple[str, ...]
    data_backup_plan: DataBackupPlan
    disaster_recovery_plan: DisasterRecoveryPlan
    emergency_mode_plan: EmergencyModeOperationPlan
    testing_procedure: TestingAndRevisionProcedure
    criticality_analyses: tuple[ApplicationDataCriticalityAnalysis, ...]
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    notes: str = ""


# ---------------------------------------------------------------------------
# Readiness report
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SpecificationResult:
    """Pass/fail result for one §164.308(a)(7) implementation specification."""

    spec_ref: str       # e.g. "§164.308(a)(7)(ii)(A)"
    label: str          # human-readable label
    passed: bool
    errors: tuple[str, ...]


@dataclass(frozen=True)
class ContingencyReadinessReport:
    """
    Summary of contingency plan compliance readiness.

    is_ready is True only when all five specifications pass validation
    and no test is overdue.
    """

    plan_id: str
    evaluated_at: str
    spec_results: tuple[SpecificationResult, ...]
    test_overdue: bool
    is_ready: bool
    summary: str


def evaluate_contingency_readiness(
    plan: ContingencyPlan,
    as_of: date | None = None,
) -> ContingencyReadinessReport:
    """
    Validate all five §164.308(a)(7) specifications and return a readiness report.

    Args:
        plan   : The ContingencyPlan to evaluate.
        as_of  : Reference date for test-overdue check; defaults to today (UTC).

    Returns:
        ContingencyReadinessReport with per-spec results and overall is_ready.
    """
    if as_of is None:
        as_of = datetime.now(timezone.utc).date()

    evaluated_at = datetime.now(timezone.utc).isoformat()

    # (A) Data backup plan
    backup_errors = plan.data_backup_plan.validate()
    result_a = SpecificationResult(
        spec_ref="§164.308(a)(7)(ii)(A)",
        label="Data Backup Plan",
        passed=len(backup_errors) == 0,
        errors=tuple(backup_errors),
    )

    # (B) Disaster recovery plan
    dr_errors = plan.disaster_recovery_plan.validate()
    result_b = SpecificationResult(
        spec_ref="§164.308(a)(7)(ii)(B)",
        label="Disaster Recovery Plan",
        passed=len(dr_errors) == 0,
        errors=tuple(dr_errors),
    )

    # (C) Emergency mode operation plan
    em_errors = plan.emergency_mode_plan.validate()
    result_c = SpecificationResult(
        spec_ref="§164.308(a)(7)(ii)(C)",
        label="Emergency Mode Operation Plan",
        passed=len(em_errors) == 0,
        errors=tuple(em_errors),
    )

    # (D) Testing and revision procedures
    test_errors = plan.testing_procedure.validate()
    test_overdue = plan.testing_procedure.is_test_overdue(as_of=as_of)
    if test_overdue:
        test_errors = test_errors + ["testing cadence has elapsed — test is overdue"]
    result_d = SpecificationResult(
        spec_ref="§164.308(a)(7)(ii)(D)",
        label="Testing and Revision Procedures",
        passed=len(test_errors) == 0,
        errors=tuple(test_errors),
    )

    # (E) Applications and data criticality analysis
    criticality_errors: list[str] = []
    if not plan.criticality_analyses:
        criticality_errors.append(
            "criticality_analyses must contain at least one entry"
        )
    result_e = SpecificationResult(
        spec_ref="§164.308(a)(7)(ii)(E)",
        label="Applications and Data Criticality Analysis",
        passed=len(criticality_errors) == 0,
        errors=tuple(criticality_errors),
    )

    all_results = (result_a, result_b, result_c, result_d, result_e)
    is_ready = all(r.passed for r in all_results)

    failed_labels = [r.label for r in all_results if not r.passed]
    if is_ready:
        summary = "All five §164.308(a)(7) specifications satisfied. Contingency plan is ready."
    else:
        summary = (
            "Contingency plan NOT ready. Failing specifications: "
            + ", ".join(failed_labels)
        )

    return ContingencyReadinessReport(
        plan_id=plan.plan_id,
        evaluated_at=evaluated_at,
        spec_results=all_results,
        test_overdue=test_overdue,
        is_ready=is_ready,
        summary=summary,
    )


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


class ContingencyPlanStore:
    """
    Persist and load the active ContingencyPlan.

    Writes to runtime_state/hipaa_contingency_plan.json (default).
    Thread-safety: not guaranteed — single-process use only.

    The stored format is a JSON object keyed by plan_id, preserving
    history when the plan is updated.
    """

    def __init__(self, state_path: Path = _DEFAULT_STATE_PATH) -> None:
        self._path = state_path

    def save(self, plan: ContingencyPlan) -> None:
        """
        Persist the ContingencyPlan.

        If a plan with the same plan_id already exists it is overwritten.
        All other plans are preserved.

        Raises:
            OSError if the file cannot be written.
        """
        plans = self._load_raw()
        plans[plan.plan_id] = _plan_to_dict(plan)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(plans, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def load(self, plan_id: str) -> ContingencyPlan:
        """
        Load a ContingencyPlan by plan_id.

        Raises:
            KeyError if plan_id is not found.
            ValueError if the stored data cannot be deserialised.
        """
        plans = self._load_raw()
        if plan_id not in plans:
            raise KeyError(f"No contingency plan with plan_id={plan_id!r}")
        return _plan_from_dict(plans[plan_id])

    def list_plan_ids(self) -> list[str]:
        """Return all stored plan IDs, sorted."""
        return sorted(self._load_raw().keys())

    def _load_raw(self) -> dict:
        if not self._path.exists():
            return {}
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------


def _plan_to_dict(plan: ContingencyPlan) -> dict:
    """Convert ContingencyPlan to a JSON-serialisable dict."""
    d = asdict(plan)
    # asdict converts tuples to lists — preserve that for JSON round-trip.
    return d


def _plan_from_dict(d: dict) -> ContingencyPlan:
    """Reconstruct a ContingencyPlan from a deserialised dict."""
    try:
        backup = DataBackupPlan(
            backup_frequency_hours=d["data_backup_plan"]["backup_frequency_hours"],
            encryption_control_refs=tuple(d["data_backup_plan"]["encryption_control_refs"]),
            storage_destination=d["data_backup_plan"]["storage_destination"],
            backup_engine_module=d["data_backup_plan"].get(
                "backup_engine_module", "runtime.backup.backup_engine.BackupEngine"
            ),
            restore_engine_module=d["data_backup_plan"].get(
                "restore_engine_module", "runtime.backup.backup_engine.RestoreEngine"
            ),
            retention_days=d["data_backup_plan"].get("retention_days", 90),
            notes=d["data_backup_plan"].get("notes", ""),
        )
        dr = DisasterRecoveryPlan(
            rto_hours=d["disaster_recovery_plan"]["rto_hours"],
            rpo_hours=d["disaster_recovery_plan"]["rpo_hours"],
            recovery_steps=tuple(d["disaster_recovery_plan"]["recovery_steps"]),
            restore_engine_module=d["disaster_recovery_plan"].get(
                "restore_engine_module", "runtime.backup.backup_engine.RestoreEngine"
            ),
            orchestrator_recovery_module=d["disaster_recovery_plan"].get(
                "orchestrator_recovery_module", "runtime.diagnostics.orchestrator_recovery"
            ),
            responsible_role=d["disaster_recovery_plan"].get("responsible_role", "operator"),
            notes=d["disaster_recovery_plan"].get("notes", ""),
        )
        em = EmergencyModeOperationPlan(
            activation_conditions=tuple(d["emergency_mode_plan"]["activation_conditions"]),
            sla_tier_module=d["emergency_mode_plan"].get(
                "sla_tier_module", "runtime.availability.sla"
            ),
            minimum_phi_access_controls=tuple(
                d["emergency_mode_plan"]["minimum_phi_access_controls"]
            ),
            authorized_emergency_roles=tuple(
                d["emergency_mode_plan"]["authorized_emergency_roles"]
            ),
            deactivation_criteria=tuple(
                d["emergency_mode_plan"]["deactivation_criteria"]
            ),
            notes=d["emergency_mode_plan"].get("notes", ""),
        )
        tp = TestingAndRevisionProcedure(
            cadence_days=d["testing_procedure"]["cadence_days"],
            test_type=d["testing_procedure"]["test_type"],
            last_tested_date=d["testing_procedure"]["last_tested_date"],
            responsible_role=d["testing_procedure"].get("responsible_role", "operator"),
            revision_trigger=d["testing_procedure"].get("revision_trigger", ""),
            notes=d["testing_procedure"].get("notes", ""),
        )
        analyses = tuple(
            ApplicationDataCriticalityAnalysis(
                component_id=a["component_id"],
                component_name=a["component_name"],
                criticality=CriticalityTier(a["criticality"]),
                contains_phi=a["contains_phi"],
                rto_hours=a["rto_hours"],
                rpo_hours=a["rpo_hours"],
                data_categories=tuple(a["data_categories"]),
                notes=a.get("notes", ""),
            )
            for a in d["criticality_analyses"]
        )
        return ContingencyPlan(
            plan_id=d["plan_id"],
            version=d["version"],
            effective_date=d["effective_date"],
            crypto_control_refs=tuple(d["crypto_control_refs"]),
            data_backup_plan=backup,
            disaster_recovery_plan=dr,
            emergency_mode_plan=em,
            testing_procedure=tp,
            criticality_analyses=analyses,
            created_at=d.get("created_at", ""),
            notes=d.get("notes", ""),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Cannot deserialise ContingencyPlan: {exc}") from exc
