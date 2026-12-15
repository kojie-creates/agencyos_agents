# WQ-UNI-111
"""
WQ-UNI-111 — HITRUST CSF 07.b Security Training Engine.

Implements SecurityTrainingEngine for managing security awareness and
training programs, satisfying HITRUST CSF 07.b requirements.

Aligns with ISO 42001 Clause 7.2 (Competence) and Clause 7.3 (Awareness):
  - Clause 7.2: assign_training() ensures personnel receive appropriate
    training based on role and responsibilities; track_completion()
    evaluates training effectiveness.
  - Clause 7.3: Training requirements include awareness of AI policy,
    objectives, and implications of non-conformance.

Admissibility rules enforced:
  1. All dataclasses frozen — no mutation after construction.
  2. Governance artifact — references existing controls, does not create
     new technical controls.
  3. ISO 42001 Clause 7.2/7.3 alignment explicit in all training assignments.
  4. All timestamps are ISO8601 UTC.

HITRUST CSF 07.b Requirement:
  "Security Awareness and Training Program — A formal security awareness
  and training program shall be established and maintained for all personnel
  with access to information systems. Training shall be provided at the time
  of initial assignment and periodically thereafter."
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

from .schema import (
    CompletionStatus,
    PersonnelCategory,
    TrainingComplianceReport,
    TrainingProgram,
    TrainingRecord,
    TrainingRequirement,
    TrainingType,
)

# Import control violation writer from WQ-UNI-007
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


# ---------------------------------------------------------------------------
# Built-in training requirements catalogue
# ---------------------------------------------------------------------------

_DEFAULT_REQUIREMENTS: Dict[str, TrainingRequirement] = {
    "SEC-AWR-001": TrainingRequirement(
        requirement_id="SEC-AWR-001",
        title="Security Awareness Fundamentals",
        training_type=TrainingType.SECURITY_AWARENESS,
        description=(
            "Foundational security awareness training covering password security, "
            "phishing recognition, social engineering defense, and secure handling "
            "of sensitive information."
        ),
        iso_42001_clause="7.3",
        iso_42001_alignment=(
            "Ensures personnel are aware of security policies, their contribution "
            "to the AI management system, and implications of non-conformance."
        ),
        cadence_days=365,
        target_categories=(
            PersonnelCategory.EMPLOYEE,
            PersonnelCategory.CONTRACTOR,
            PersonnelCategory.INTERN,
            PersonnelCategory.THIRD_PARTY,
        ),
        hitrust_ref="07.b",
    ),
    "ROLE-SEC-001": TrainingRequirement(
        requirement_id="ROLE-SEC-001",
        title="Role-Based Security Training",
        training_type=TrainingType.ROLE_BASED,
        description=(
            "Role-specific security training tailored to job responsibilities, "
            "including access control procedures, data classification handling, "
            "and secure operational practices."
        ),
        iso_42001_clause="7.2",
        iso_42001_alignment=(
            "Ensures personnel are competent based on appropriate training "
            "aligned with their specific role and responsibilities."
        ),
        cadence_days=365,
        target_categories=(
            PersonnelCategory.EMPLOYEE,
            PersonnelCategory.CONTRACTOR,
            PersonnelCategory.TECHNICAL,
        ),
        hitrust_ref="07.b",
    ),
    "AI-SYS-001": TrainingRequirement(
        requirement_id="AI-SYS-001",
        title="AI Systems Governance and Ethics",
        training_type=TrainingType.AI_SYSTEMS,
        description=(
            "AI-specific training covering responsible AI development, bias "
            "detection, fairness considerations, transparency requirements, "
            "and AI governance framework alignment."
        ),
        iso_42001_clause="7.3",
        iso_42001_alignment=(
            "Ensures personnel working with AI systems are aware of the AI "
            "policy, objectives, and their contribution to the AI management "
            "system effectiveness."
        ),
        cadence_days=365,
        target_categories=(
            PersonnelCategory.EMPLOYEE,
            PersonnelCategory.CONTRACTOR,
            PersonnelCategory.TECHNICAL,
            PersonnelCategory.EXECUTIVE,
        ),
        hitrust_ref="07.b",
    ),
    "IR-RESP-001": TrainingRequirement(
        requirement_id="IR-RESP-001",
        title="Incident Response and Escalation",
        training_type=TrainingType.INCIDENT_RESPONSE,
        description=(
            "Training on incident response procedures, including security "
            "event identification, escalation paths, containment procedures, "
            "and post-incident review processes."
        ),
        iso_42001_clause="7.2",
        iso_42001_alignment=(
            "Ensures personnel responsible for incident response are competent "
            "through appropriate training in response procedures."
        ),
        cadence_days=180,
        target_categories=(
            PersonnelCategory.TECHNICAL,
            PersonnelCategory.EMPLOYEE,
            PersonnelCategory.CONTRACTOR,
        ),
        hitrust_ref="07.b",
    ),
    "DATA-PROT-001": TrainingRequirement(
        requirement_id="DATA-PROT-001",
        title="Data Protection and Privacy",
        training_type=TrainingType.DATA_PROTECTION,
        description=(
            "Training on data protection principles, privacy regulations "
            "(GDPR, CCPA, HIPAA), data classification, retention policies, "
            "and secure data handling practices."
        ),
        iso_42001_clause="7.3",
        iso_42001_alignment=(
            "Ensures personnel handling personal data have awareness of privacy "
            "requirements and implications of non-conformance."
        ),
        cadence_days=365,
        target_categories=(
            PersonnelCategory.EMPLOYEE,
            PersonnelCategory.CONTRACTOR,
            PersonnelCategory.TECHNICAL,
            PersonnelCategory.THIRD_PARTY,
        ),
        hitrust_ref="07.b",
    ),
    "EXEC-GOV-001": TrainingRequirement(
        requirement_id="EXEC-GOV-001",
        title="Executive Governance and Oversight",
        training_type=TrainingType.COMPLIANCE,
        description=(
            "Executive-level training on governance responsibilities, "
            "oversight obligations, regulatory landscape, and accountability "
            "for AI management system effectiveness."
        ),
        iso_42001_clause="7.3",
        iso_42001_alignment=(
            "Ensures executive leadership is aware of AI governance "
            "requirements and their role in system oversight."
        ),
        cadence_days=365,
        target_categories=(
            PersonnelCategory.EXECUTIVE,
        ),
        hitrust_ref="07.b",
    ),
}


# ---------------------------------------------------------------------------
# Default training program
# ---------------------------------------------------------------------------

def _create_default_program() -> TrainingProgram:
    """Create the default HITRUST CSF 07.b training program."""
    requirements = tuple(_DEFAULT_REQUIREMENTS.values())
    return TrainingProgram(
        program_id="HITRUST-07b-DEFAULT",
        name="HITRUST CSF 07.b Security Awareness & Training Program",
        description=(
            "Comprehensive security awareness and training program satisfying "
            "HITRUST CSF 07.b requirements, aligned with ISO 42001 Clause 7.2/7.3."
        ),
        requirements=requirements,
        version="1.0.0",
        effective_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        scope_statement=(
            "This program applies to all personnel with access to information "
            "systems, including employees, contractors, third parties, interns, "
            "and executive leadership. Training is required at initial assignment "
            "and refreshed annually (or more frequently for specific requirements)."
        ),
    )


# ---------------------------------------------------------------------------
# Security Training Engine
# ---------------------------------------------------------------------------

class SecurityTrainingEngine:
    """
    Engine for managing security awareness and training programs.

    Provides:
      - assign_training(): Assign training to personnel based on category.
      - track_completion(): Record training completion and evaluate effectiveness.
      - generate_compliance_report(): Generate HITRUST CSF 07.b compliance report.

    The engine maintains state for training assignments and completions.
    All records are immutable once created.
    """

    def __init__(
        self,
        program: Optional[TrainingProgram] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the SecurityTrainingEngine.

        Args:
            program: Optional TrainingProgram to use. If not provided,
                     uses the default HITRUST CSF 07.b program.
            control_writer: Optional ControlViolationWriter for emitting
                            control violation records (WQ-UNI-173).
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
        """
        self._program = program or _create_default_program()
        self._records: Dict[str, TrainingRecord] = {}
        self._requirements_by_id: Dict[str, TrainingRequirement] = {
            r.requirement_id: r for r in self._program.requirements
        }
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )

    @property
    def program(self) -> TrainingProgram:
        """Return the current TrainingProgram."""
        return self._program

    @property
    def records(self) -> tuple[TrainingRecord, ...]:
        """Return all training records as a tuple."""
        return tuple(self._records.values())

    def assign_training(
        self,
        personnel_id: str,
        personnel_category: PersonnelCategory,
        requirement_ids: Optional[List[str]] = None,
        due_date_days: int = 30,
    ) -> tuple[TrainingRecord, ...]:
        """
        Assign training to personnel based on their category.

        ISO 42001 Clause 7.2 alignment: Ensures personnel receive appropriate
        training based on their role and responsibilities.

        ISO 42001 Clause 7.3 alignment: Assignments include awareness training
        to ensure personnel understand AI policy and objectives.

        Args:
            personnel_id: Unique identifier for the person.
            personnel_category: The PersonnelCategory of the individual.
            requirement_ids: Optional list of specific requirement IDs to assign.
                             If None, auto-selects based on personnel_category.
            due_date_days: Days from assignment date until due date.

        Returns:
            Tuple of TrainingRecord for all assigned training.

        Raises:
            ValueError: If requirement_id not found in program.
        """
        assigned_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        due_date = (datetime.now(timezone.utc) + timedelta(days=due_date_days)).strftime("%Y-%m-%d")

        if requirement_ids is None:
            requirement_ids = self._get_requirements_for_category(personnel_category)

        records = []
        for req_id in requirement_ids:
            if req_id not in self._requirements_by_id:
                raise ValueError(
                    f"Requirement '{req_id}' not found in training program. "
                    f"Available: {list(self._requirements_by_id.keys())}"
                )

            record_id = self._generate_record_id(personnel_id, req_id)
            record = TrainingRecord(
                record_id=record_id,
                personnel_id=personnel_id,
                personnel_category=personnel_category,
                requirement_id=req_id,
                status=CompletionStatus.assigned,
                assigned_date=assigned_date,
                due_date=due_date,
                completed_date=None,
                expiry_date=None,
                score=None,
                attempts=0,
            )
            self._records[record_id] = record
            records.append(record)

        return tuple(records)

    def track_completion(
        self,
        record_id: str,
        status: CompletionStatus,
        score: Optional[float] = None,
        attempts: int = 1,
    ) -> TrainingRecord:
        """
        Track training completion and evaluate effectiveness.

        ISO 42001 Clause 7.2 alignment: Evaluates training effectiveness
        through scoring and attempt tracking.

        Args:
            record_id: The TrainingRecord identifier to update.
            status: New CompletionStatus (completed, failed, in_progress, etc.).
            score: Optional numeric score (0-100) if graded.
            attempts: Number of attempts taken.

        Returns:
            Updated TrainingRecord.

        Raises:
            KeyError: If record_id not found.
            ValueError: If status transition is invalid.
        """
        if record_id not in self._records:
            raise KeyError(f"Training record '{record_id}' not found")

        old_record = self._records[record_id]

        if not self._is_valid_transition(old_record.status, status):
            raise ValueError(
                f"Invalid status transition from {old_record.status.value} "
                f"to {status.value}"
            )

        completed_date = old_record.completed_date
        expiry_date = old_record.expiry_date

        if status == CompletionStatus.completed:
            completed_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            expiry_date = self._calculate_expiry_date(
                old_record.requirement_id, completed_date
            )
        elif status in (CompletionStatus.expired, CompletionStatus.overdue):
            expiry_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        new_record = TrainingRecord(
            record_id=record_id,
            personnel_id=old_record.personnel_id,
            personnel_category=old_record.personnel_category,
            requirement_id=old_record.requirement_id,
            status=status,
            assigned_date=old_record.assigned_date,
            due_date=old_record.due_date,
            completed_date=completed_date,
            expiry_date=expiry_date,
            score=score,
            attempts=attempts,
        )
        self._records[record_id] = new_record

        # Emit ControlViolationRecord for failed or overdue training (WQ-UNI-173)
        if status in (CompletionStatus.failed, CompletionStatus.overdue) \
                and self._control_writer is not None:
            detected_at = datetime.now(timezone.utc).isoformat()
            violation = ControlViolationRecord(
                control_id="UCL-017",
                rule_id="security-training-overdue-or-failed",
                actor_id=old_record.personnel_id,
                violation_type="security_training_violation",
                detected_at=detected_at,
                blocked=False,
                consequence_owner="Engineering",
                accountable_role="Architect",
                ownership_basis="role_descriptions.md: Engineering §Owns — implementation; security training engine emission",
            )
            trace_id = f"security-training-{uuid.uuid4().hex[:8]}"
            self._control_writer.write(
                violation=violation,
                trace_id=trace_id,
                turn_number=1,
                sequence=1,
            )
            if self._incident_engine is not None:
                try:
                    canonical_incident_emit(violation, engine=self._incident_engine)
                except Exception:
                    pass  # Non-blocking

        return new_record

    def generate_compliance_report(
        self,
        as_of_date: Optional[str] = None,
    ) -> TrainingComplianceReport:
        """
        Generate HITRUST CSF 07.b compliance report.

        Args:
            as_of_date: Optional ISO8601 date for report cutoff.
                       If None, uses current date.

        Returns:
            TrainingComplianceReport with compliance metrics.
        """
        records = self.records

        if not records:
            return TrainingComplianceReport(
                program=self._program,
                records=records,
                generated_at=datetime.now(timezone.utc).isoformat(),
                overall_compliance=100.0,
                by_requirement={},
                by_category={},
            )

        by_requirement: Dict[str, Tuple[int, int]] = {}
        by_category: Dict[str, Tuple[int, int]] = {}
        total_compliant = 0
        total_count = 0

        for record in records:
            is_compliant = record.status in (
                CompletionStatus.completed,
                CompletionStatus.in_progress,
            )

            req_key = record.requirement_id
            if req_key not in by_requirement:
                by_requirement[req_key] = (0, 0)
            compliant_count, total = by_requirement[req_key]
            by_requirement[req_key] = (
                compliant_count + (1 if is_compliant else 0),
                total + 1
            )

            cat_key = record.personnel_category.value
            if cat_key not in by_category:
                by_category[cat_key] = (0, 0)
            compliant_count, total = by_category[cat_key]
            by_category[cat_key] = (
                compliant_count + (1 if is_compliant else 0),
                total + 1
            )

            if is_compliant:
                total_compliant += 1
            total_count += 1

        overall_compliance = (total_compliant / total_count * 100) if total_count > 0 else 100.0

        by_req_pct = {
            k: (v[0] / v[1] * 100) if v[1] > 0 else 100.0
            for k, v in by_requirement.items()
        }
        by_cat_pct = {
            k: (v[0] / v[1] * 100) if v[1] > 0 else 100.0
            for k, v in by_category.items()
        }

        return TrainingComplianceReport(
            program=self._program,
            records=records,
            generated_at=datetime.now(timezone.utc).isoformat(),
            overall_compliance=overall_compliance,
            by_requirement=by_req_pct,
            by_category=by_cat_pct,
        )

    def get_overdue_records(self) -> tuple[TrainingRecord, ...]:
        """Return all training records that are overdue."""
        today = datetime.now(timezone.utc).date()
        overdue = []
        for record in self.records:
            if record.status in (CompletionStatus.assigned, CompletionStatus.in_progress):
                due = datetime.strptime(record.due_date, "%Y-%m-%d").date()
                if due < today:
                    overdue.append(record)
        return tuple(overdue)

    def get_expiring_soon(self, days: int = 30) -> tuple[TrainingRecord, ...]:
        """Return all training records expiring within the specified days."""
        today = datetime.now(timezone.utc).date()
        cutoff = today + timedelta(days=days)
        expiring = []
        for record in self.records:
            if record.status == CompletionStatus.completed and record.expiry_date:
                expiry = datetime.strptime(record.expiry_date, "%Y-%m-%d").date()
                if expiry <= cutoff:
                    expiring.append(record)
        return tuple(expiring)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_requirements_for_category(
        self, category: PersonnelCategory
    ) -> List[str]:
        """Get requirement IDs applicable to a personnel category."""
        return [
            req.requirement_id
            for req in self._program.requirements
            if category in req.target_categories
        ]

    def _generate_record_id(self, personnel_id: str, requirement_id: str) -> str:
        """Generate a unique record ID."""
        return f"TR-{personnel_id}-{requirement_id}-{uuid.uuid4().hex[:8]}"

    def _is_valid_transition(
        self, from_status: CompletionStatus, to_status: CompletionStatus
    ) -> bool:
        """Validate status transition."""
        valid_transitions = {
            CompletionStatus.not_assigned: {CompletionStatus.assigned},
            CompletionStatus.assigned: {
                CompletionStatus.in_progress,
                CompletionStatus.overdue,
            },
            CompletionStatus.in_progress: {
                CompletionStatus.completed,
                CompletionStatus.failed,
                CompletionStatus.overdue,
            },
            CompletionStatus.completed: {CompletionStatus.expired},
            CompletionStatus.expired: {CompletionStatus.assigned},
            CompletionStatus.overdue: {
                CompletionStatus.completed,
                CompletionStatus.failed,
            },
            CompletionStatus.failed: {CompletionStatus.assigned},
        }
        return to_status in valid_transitions.get(from_status, set())

    def _calculate_expiry_date(
        self, requirement_id: str, completed_date: str
    ) -> str:
        """Calculate expiry date based on requirement cadence."""
        req = self._requirements_by_id.get(requirement_id)
        if not req:
            return completed_date

        completed = datetime.strptime(completed_date, "%Y-%m-%d")
        expiry = completed + timedelta(days=req.cadence_days)
        return expiry.strftime("%Y-%m-%d")
