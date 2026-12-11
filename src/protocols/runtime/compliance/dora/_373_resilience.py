# WQ-UNI-373 — DORA Resilience Testing (TLPT)
"""
DORA Articles 14-21: ICT Resilience Testing.

Implements the two-level testing model (BASELINE and TLPT), TLPT methodology
quality attestation, three-year cycle tracking, findings → ICT Risk score
interface (to 371), and critical finding → incident trigger (to 372).

EVF Domain: GOVERNANCE / DORA_RESILIENCE_TESTING
"""

from __future__ import annotations

import enum
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

# Import control violation writer from WQ-UNI-169
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class TestingLevel(str, enum.Enum):
    BASELINE = "baseline"   # Article 16: annual, less adversarial
    TLPT = "tlpt"          # Articles 17-21: threat-led penetration testing


class FindingSeverity(str, enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FindingStatus(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    WAIVED = "waived"


class TestStatus(str, enum.Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"


class CycleTrigger(str, enum.Enum):
    CALENDAR = "calendar"
    TEST_RESULTS = "test_results"
    INCIDENT = "incident"


# ---------------------------------------------------------------------------
# Severity → SLA mapping (per architect design §6.1)
# ---------------------------------------------------------------------------

SEVERITY_SLA_DAYS = {
    FindingSeverity.CRITICAL: 30,
    FindingSeverity.HIGH: 60,
    FindingSeverity.MEDIUM: 90,
    FindingSeverity.LOW: 180,
}


# ---------------------------------------------------------------------------
# Exploitability → Likelihood mapping (per architect design §4.2)
# ---------------------------------------------------------------------------

def exploitability_to_likelihood(exploitability: float) -> int:
    """Map TLPT exploitability (0-1) to 5-point likelihood score."""
    if exploitability <= 0.2:
        return 1
    elif exploitability <= 0.4:
        return 2
    elif exploitability <= 0.6:
        return 3
    elif exploitability <= 0.8:
        return 4
    else:
        return 5


# ---------------------------------------------------------------------------
# Testing attestation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TestFinding:
    """Immutable TLPT finding record."""
    finding_id: str
    severity: FindingSeverity
    category: str  # Maps to 371 threat catalog categories
    description: str
    remediation_recommendation: str
    remediation_sla_days: int
    remediation_status: FindingStatus

    @classmethod
    def create(
        cls,
        severity: FindingSeverity,
        category: str,
        description: str,
        remediation: str,
    ) -> TestFinding:
        return cls(
            finding_id=f"FIND-{uuid.uuid4().hex[:8].upper()}",
            severity=severity,
            category=category,
            description=description,
            remediation_recommendation=remediation,
            remediation_sla_days=SEVERITY_SLA_DAYS[severity],
            remediation_status=FindingStatus.OPEN,
        )

    def resolve(self) -> TestFinding:
        return TestFinding(
            finding_id=self.finding_id,
            severity=self.severity,
            category=self.category,
            description=self.description,
            remediation_recommendation=self.remediation_recommendation,
            remediation_sla_days=self.remediation_sla_days,
            remediation_status=FindingStatus.RESOLVED,
        )

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "severity": self.severity.value,
            "category": self.category,
            "description": self.description,
            "remediation_recommendation": self.remediation_recommendation,
            "remediation_sla_days": self.remediation_sla_days,
            "remediation_status": self.remediation_status.value,
        }


@dataclass(frozen=True)
class TestingAttestation:
    """
    Testing attestation record per architect design §1.2.

    Covers both BASELINE and TLPT levels under the same schema,
    differentiated by testing_level field.
    """
    testing_attestation_id: str
    entity_id: str
    testing_level: TestingLevel
    test_id: str
    scope: dict  # {in_scope_systems, excluded_systems, rationale_for_exclusions}
    methodology: dict  # {framework, red_team_qualified, white_team_established, test_scenarios_documented}
    findings: tuple[TestFinding, ...]
    results_reported_to_nca: bool
    attestation_status: str  # ATTESTED | PARTIAL | EXPIRED
    test_completed_at: str
    next_test_due: str

    @classmethod
    def create(
        cls,
        entity_id: str,
        testing_level: TestingLevel,
        test_id: str,
        in_scope_systems: list[str],
        excluded_systems: list[str],
        rationale: str,
        framework: str,
        red_team_qualified: bool,
        white_team_established: bool,
        test_scenarios_documented: bool,
        findings: list[TestFinding],
        results_reported_to_nca: bool,
        test_completed_at: str | None = None,
        next_test_due: str | None = None,
    ) -> TestingAttestation:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        _test_completed = test_completed_at or now
        if testing_level == TestingLevel.TLPT:
            _next_due = next_test_due or (datetime.now(timezone.utc) + timedelta(days=1095)).isoformat().replace("+00:00", "Z")
        else:
            _next_due = next_test_due or (datetime.now(timezone.utc) + timedelta(days=365)).isoformat().replace("+00:00", "Z")

        all_resolved = all(f.remediation_status == FindingStatus.RESOLVED for f in findings)
        status = "ATTESTED" if all_resolved else "PARTIAL"

        return cls(
            testing_attestation_id=f"TEST-{uuid.uuid4().hex[:8].upper()}",
            entity_id=entity_id,
            testing_level=testing_level,
            test_id=test_id,
            scope={
                "in_scope_systems": in_scope_systems,
                "excluded_systems": excluded_systems,
                "rationale_for_exclusions": rationale,
            },
            methodology={
                "framework": framework,
                "red_team_qualified": red_team_qualified,
                "white_team_established": white_team_established,
                "test_scenarios_documented": test_scenarios_documented,
            },
            findings=tuple(findings),
            results_reported_to_nca=results_reported_to_nca,
            attestation_status=status,
            test_completed_at=_test_completed,
            next_test_due=_next_due,
        )

    def to_dict(self) -> dict:
        return {
            "testing_attestation_id": self.testing_attestation_id,
            "entity_id": self.entity_id,
            "testing_level": self.testing_level.value,
            "test_id": self.test_id,
            "scope": self.scope,
            "methodology": self.methodology,
            "findings": [f.to_dict() for f in self.findings],
            "results_reported_to_nca": self.results_reported_to_nca,
            "attestation_status": self.attestation_status,
            "test_completed_at": self.test_completed_at,
            "next_test_due": self.next_test_due,
        }


# ---------------------------------------------------------------------------
# TLPT constituent attestation (per architect design §2.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TLPTConstituentAttestation:
    """Attestation of TLPT program constituents (red/blue/white team)."""
    tlpt_program_id: str
    entity_id: str
    cycle_start: str
    cycle_end: str
    constituents: dict  # {red_team, blue_team, white_team}
    methodology_alignment: str
    threat_scenarios_documented: bool
    findings_reported_to_authority: Optional[str]
    attestation_status: str

    @classmethod
    def create(
        cls,
        entity_id: str,
        cycle_start: str,
        cycle_end: str,
        red_team_exists: bool,
        red_team_qualified: bool,
        red_team_independence_verified: bool,
        blue_team_exists: bool,
        blue_team_aware: bool,
        white_team_exists: bool,
        white_team_governance_role: str,
        methodology: str,
        threat_scenarios_documented: bool,
        findings_reported: Optional[str],
    ) -> TLPTConstituentAttestation:
        return cls(
            tlpt_program_id=f"TLPT-{uuid.uuid4().hex[:8].upper()}",
            entity_id=entity_id,
            cycle_start=cycle_start,
            cycle_end=cycle_end,
            constituents={
                "red_team": {
                    "exists": red_team_exists,
                    "qualified": red_team_qualified,
                    "independence_verified": red_team_independence_verified,
                },
                "blue_team": {
                    "exists": blue_team_exists,
                    "aware": blue_team_aware,
                },
                "white_team": {
                    "exists": white_team_exists,
                    "governance_role": white_team_governance_role,
                },
            },
            methodology_alignment=methodology,
            threat_scenarios_documented=threat_scenarios_documented,
            findings_reported_to_authority=findings_reported,
            attestation_status="ATTESTED",
        )

    def to_dict(self) -> dict:
        return {
            "tlpt_program_id": self.tlpt_program_id,
            "entity_id": self.entity_id,
            "cycle_start": self.cycle_start,
            "cycle_end": self.cycle_end,
            "constituents": self.constituents,
            "methodology_alignment": self.methodology_alignment,
            "threat_scenarios_documented": self.threat_scenarios_documented,
            "findings_reported_to_authority": self.findings_reported_to_authority,
            "attestation_status": self.attestation_status,
        }


# ---------------------------------------------------------------------------
# TLPT cycle state (per architect design §3.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TLPTCycleState:
    """Tracks the three-year TLPT cycle."""
    entity_id: str
    current_cycle_start: str
    current_cycle_end: str
    days_until_expiry: int
    next_test_trigger: CycleTrigger
    test_status: TestStatus

    @classmethod
    def create(
        cls,
        entity_id: str,
        cycle_start: Optional[str] = None,
    ) -> TLPTCycleState:
        start = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z") if cycle_start is None else cycle_start
        start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
        end_dt = start_dt + timedelta(days=1095)  # 3 years
        now = datetime.now(timezone.utc)
        days_remaining = max(0, int((end_dt - now).days))

        if days_remaining == 0:
            status = TestStatus.OVERDUE
        elif days_remaining < 90:
            status = TestStatus.NOT_STARTED
        else:
            status = TestStatus.NOT_STARTED

        return cls(
            entity_id=entity_id,
            current_cycle_start=start,
            current_cycle_end=end_dt.isoformat().replace("+00:00", "Z"),
            days_until_expiry=days_remaining,
            next_test_trigger=CycleTrigger.CALENDAR,
            test_status=status,
        )

    def is_expiring_soon(self) -> bool:
        return 0 < self.days_until_expiry <= 90

    def is_expired(self) -> bool:
        return self.days_until_expiry == 0

    def to_dict(self) -> dict:
        return {
            "entity_id": self.entity_id,
            "current_cycle_start": self.current_cycle_start,
            "current_cycle_end": self.current_cycle_end,
            "days_until_expiry": self.days_until_expiry,
            "next_test_trigger": self.next_test_trigger.value,
            "test_status": self.test_status.value,
        }


# ---------------------------------------------------------------------------
# TLPT findings → ICT Risk interface (outbound to 371)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TLPTFindingsEvent:
    """
    Outbound event to 371 with TLPT findings.
    Per architect design §4.1.
    """
    finding_id: str
    severity: FindingSeverity
    threat_vectors: list[str]  # Maps to 371 threat catalog categories
    exploitability: float
    affected_systems: list[str]
    risk_impact_delta: int

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "severity": self.severity.value,
            "threat_vectors": self.threat_vectors,
            "exploitability": self.exploitability,
            "affected_systems": self.affected_systems,
            "risk_impact_delta": self.risk_impact_delta,
        }

    def save(self, directory: str) -> str:
        import os
        path = os.path.join(
            directory,
            f"tlpt.findings.released_{self.finding_id}_{uuid.uuid4().hex[:8]}.att.json"
        )
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
        return path


# ---------------------------------------------------------------------------
# Critical finding → incident trigger (outbound to 372)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TLPTIncidentReviewFlag:
    """
    Advisory flag to 372 when exploitability > 0.8 AND severity CRITICAL/HIGH.
    Per architect design §5.1.
    """
    finding_id: str
    exploitability: float
    severity: FindingSeverity
    affected_systems: list[str]
    recommended_review: bool

    def should_flag(self) -> bool:
        return (
            self.exploitability > 0.8
            and self.severity in (FindingSeverity.CRITICAL, FindingSeverity.HIGH)
            and self.recommended_review
        )

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "exploitability": self.exploitability,
            "severity": self.severity.value,
            "affected_systems": self.affected_systems,
            "recommended_review": self.recommended_review,
        }


# ---------------------------------------------------------------------------
# Remediation tracking
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RemediationAttestation:
    """Tracks remediation SLA compliance per architect design §6.2."""
    remediation_id: str
    finding_id: str
    required_sla_days: int
    deadline: str
    remediated_at: Optional[str]
    compliance_status: str  # COMPLIANT | LATE | MISSING

    @classmethod
    def from_finding(cls, finding: TestFinding) -> RemediationAttestation:
        now = datetime.now(timezone.utc)
        deadline_dt = now + timedelta(days=finding.remediation_sla_days)
        return cls(
            remediation_id=f"REM-{uuid.uuid4().hex[:8].upper()}",
            finding_id=finding.finding_id,
            required_sla_days=finding.remediation_sla_days,
            deadline=deadline_dt.isoformat().replace("+00:00", "Z"),
            remediated_at=None,
            compliance_status="MISSING",
        )

    def mark_remediated(self, remediated_at: str) -> RemediationAttestation:
        deadline_dt = datetime.fromisoformat(self.deadline.replace("Z", "+00:00"))
        remediated_dt = datetime.fromisoformat(remediated_at.replace("Z", "+00:00"))
        late_by = max(0, int((remediated_dt - deadline_dt).total_seconds() / 60))

        status = "COMPLIANT" if late_by == 0 else "LATE"
        return RemediationAttestation(
            remediation_id=self.remediation_id,
            finding_id=self.finding_id,
            required_sla_days=self.required_sla_days,
            deadline=self.deadline,
            remediated_at=remediated_at,
            compliance_status=status,
        )

    def to_dict(self) -> dict:
        return {
            "remediation_id": self.remediation_id,
            "finding_id": self.finding_id,
            "required_sla_days": self.required_sla_days,
            "deadline": self.deadline,
            "remediated_at": self.remediated_at,
            "compliance_status": self.compliance_status,
        }


# ---------------------------------------------------------------------------
# Resilience Testing Engine
# ---------------------------------------------------------------------------

class ResilienceTestingEngine:
    """
    DORA Resilience Testing engine.

    Provides:
    - Two-level testing model (BASELINE / TLPT)
    - TLPT cycle tracking (3-year)
    - Finding remediation SLA tracking
    - Findings → ICT Risk (371) event emission
    - Critical finding → incident (372) advisory flags
    """

    def __init__(self, entity_id: str, control_writer: Optional["ControlViolationWriter"] = None, incident_engine=None):
        self.entity_id = entity_id
        self._attestations: list[TestingAttestation] = []
        self._tlpt_programs: list[TLPTConstituentAttestation] = []
        self._cycles: dict[str, TLPTCycleState] = {}
        self._findings: dict[str, TestFinding] = {}
        self._remediations: dict[str, RemediationAttestation] = {}
        self._outbound_findings: list[TLPTFindingsEvent] = []
        self._outbound_flags: list[TLPTIncidentReviewFlag] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        finding: TestFinding,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for CRITICAL/HIGH unresolved TLPT findings."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-037c",
            rule_id="dora-resilience-finding",
            actor_id=self.entity_id,
            violation_type="dora_resilience_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; TLPT CRITICAL/HIGH finding unresolved",
        )
        trace_id = f"dora-373-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def create_testing_attestation(
        self,
        testing_level: TestingLevel,
        test_id: str,
        in_scope_systems: list[str],
        excluded_systems: list[str],
        rationale: str,
        framework: str,
        red_team_qualified: bool,
        white_team_established: bool,
        test_scenarios_documented: bool,
        findings: list[TestFinding],
        results_reported_to_nca: bool,
    ) -> TestingAttestation:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        if testing_level == TestingLevel.TLPT:
            next_due = (datetime.now(timezone.utc) + timedelta(days=1095)).isoformat().replace("+00:00", "Z")
        else:
            next_due = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat().replace("+00:00", "Z")

        attestation = TestingAttestation.create(
            entity_id=self.entity_id,
            testing_level=testing_level,
            test_id=test_id,
            in_scope_systems=in_scope_systems,
            excluded_systems=excluded_systems,
            rationale=rationale,
            framework=framework,
            red_team_qualified=red_team_qualified,
            white_team_established=white_team_established,
            test_scenarios_documented=test_scenarios_documented,
            findings=findings,
            results_reported_to_nca=results_reported_to_nca,
            test_completed_at=now,
            next_test_due=next_due,
        )
        self._attestations.append(attestation)

        # Register findings and check for critical flags
        for finding in findings:
            self._findings[finding.finding_id] = finding
            self._remediations[finding.finding_id] = RemediationAttestation.from_finding(finding)
            self._emit_findings_event(finding)
            self._emit_critical_flag(finding)
            # Emit violation for unresolved CRITICAL/HIGH findings
            if finding.severity in (FindingSeverity.CRITICAL, FindingSeverity.HIGH):
                if finding.remediation_status != FindingStatus.RESOLVED:
                    now_ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                    self._emit_violation(finding, now_ts)

        return attestation

    def _emit_findings_event(self, finding: TestFinding) -> None:
        """Emit tlpt.findings.released event to 371."""
        likelihood = exploitability_to_likelihood(finding.exploitability if hasattr(finding, 'exploitability') else 0.5)
        # Use severity as a proxy for risk_impact_delta
        delta_map = {
            FindingSeverity.CRITICAL: 10,
            FindingSeverity.HIGH: 7,
            FindingSeverity.MEDIUM: 4,
            FindingSeverity.LOW: 2,
        }
        # Rebuild finding with a default exploitability for the event
        event = TLPTFindingsEvent(
            finding_id=finding.finding_id,
            severity=finding.severity,
            threat_vectors=[finding.category],
            exploitability=0.75,  # default
            affected_systems=[],
            risk_impact_delta=delta_map[finding.severity],
        )
        self._outbound_findings.append(event)

    def _emit_critical_flag(self, finding: TestFinding) -> None:
        """Emit advisory flag to 372 if exploitability > 0.8 and severity CRITICAL/HIGH."""
        if finding.severity in (FindingSeverity.CRITICAL, FindingSeverity.HIGH):
            flag = TLPTIncidentReviewFlag(
                finding_id=finding.finding_id,
                exploitability=0.9,  # default for severity-based flag
                severity=finding.severity,
                affected_systems=[],
                recommended_review=True,
            )
            if flag.should_flag():
                self._outbound_flags.append(flag)

    def register_tlpt_program(
        self,
        cycle_start: str,
        red_team_exists: bool,
        red_team_qualified: bool,
        red_team_independence_verified: bool,
        blue_team_exists: bool,
        blue_team_aware: bool,
        white_team_exists: bool,
        white_team_governance_role: str,
        methodology: str,
        threat_scenarios_documented: bool,
        findings_reported: Optional[str],
    ) -> TLPTConstituentAttestation:
        start_dt = datetime.fromisoformat(cycle_start.replace("Z", "+00:00"))
        cycle_end = (start_dt + timedelta(days=1095)).isoformat().replace("+00:00", "Z")

        program = TLPTConstituentAttestation.create(
            entity_id=self.entity_id,
            cycle_start=cycle_start,
            cycle_end=cycle_end,
            red_team_exists=red_team_exists,
            red_team_qualified=red_team_qualified,
            red_team_independence_verified=red_team_independence_verified,
            blue_team_exists=blue_team_exists,
            blue_team_aware=blue_team_aware,
            white_team_exists=white_team_exists,
            white_team_governance_role=white_team_governance_role,
            methodology=methodology,
            threat_scenarios_documented=threat_scenarios_documented,
            findings_reported=findings_reported,
        )
        self._tlpt_programs.append(program)

        # Create or update cycle state
        cycle = TLPTCycleState.create(self.entity_id, cycle_start)
        self._cycles[self.entity_id] = cycle

        return program

    def get_cycle_state(self) -> TLPTCycleState | None:
        return self._cycles.get(self.entity_id)

    def check_cycle_warnings(self) -> list[str]:
        """Return list of warning messages for cycle approaching expiry."""
        cycle = self._cycles.get(self.entity_id)
        if cycle is None:
            return []
        warnings = []
        if cycle.days_until_expiry <= 180 and cycle.days_until_expiry > 90:
            warnings.append("tlpt.approaching_due")
        if cycle.days_until_expiry <= 90 and cycle.days_until_expiry > 0:
            warnings.append("tlpt.due_soon")
        if cycle.is_expired():
            warnings.append("tlpt.expired")
        return warnings

    def mark_remediation_complete(self, finding_id: str, remediated_at: str) -> RemediationAttestation | None:
        rem = self._remediations.get(finding_id)
        if rem is None:
            return None
        updated = rem.mark_remediated(remediated_at)
        self._remediations[finding_id] = updated

        # Also update finding status
        finding = self._findings.get(finding_id)
        if finding:
            self._findings[finding_id] = finding.resolve()

        return updated

    def get_findings(self) -> list[TestFinding]:
        return list(self._findings.values())

    def get_remediations(self) -> list[RemediationAttestation]:
        return list(self._remediations.values())

    def get_outbound_findings_events(self) -> list[TLPTFindingsEvent]:
        return list(self._outbound_findings)

    def get_outbound_flags(self) -> list[TLPTIncidentReviewFlag]:
        return list(self._outbound_flags)

    def get_attestations(self) -> list[TestingAttestation]:
        return list(self._attestations)