# WQ-UNI-111
"""
WQ-UNI-111 — HITRUST CSF 07.b Security Awareness & Training Program Schema.

Defines frozen dataclasses and enumerations for security awareness and training
program management, satisfying HITRUST CSF 07.b requirements.

Aligns with ISO 42001 Clause 7.2 (Competence) and Clause 7.3 (Awareness):
  - Clause 7.2: Personnel must be competent based on appropriate education,
    training, or experience. Training effectiveness must be evaluated.
  - Clause 7.3: Personnel must be aware of the AI policy, objectives,
    their contribution to the AI management system, and implications of
    non-conformance.

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. Governance artifact — references existing controls, does not create
     new technical controls.
  4. ISO 42001 Clause 7.2/7.3 alignment explicit in TrainingRequirement.

HITRUST CSF 07.b Requirement:
  "Security Awareness and Training Program — A formal security awareness
  and training program shall be established and maintained for all personnel
  with access to information systems. Training shall be provided at the time
  of initial assignment and periodically thereafter."
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class CompletionStatus(str, enum.Enum):
    """
    Enumeration of training completion statuses.

    Values:
        not_assigned     — Training not yet assigned to the individual.
        assigned         — Training assigned but not yet started.
        in_progress      — Training started but not completed.
        completed        — Training successfully completed.
        expired          — Training completed but certification has expired.
        overdue          — Training assigned and past the due date.
        failed           — Training attempted but not passed.
    """
    not_assigned = "not_assigned"
    assigned = "assigned"
    in_progress = "in_progress"
    completed = "completed"
    expired = "expired"
    overdue = "overdue"
    failed = "failed"


class TrainingType(str, enum.Enum):
    """
    Enumeration of training types under HITRUST CSF 07.b.

    Values:
        SECURITY_AWARENESS     — General security awareness training.
        ROLE_BASED             — Training specific to job role/responsibilities.
        COMPLIANCE             — Regulatory/compliance-specific training.
        AI_SYSTEMS             — AI-specific training (ISO 42001 alignment).
        INCIDENT_RESPONSE      — Incident response and escalation training.
        DATA_PROTECTION        — Data handling and privacy training.
    """
    SECURITY_AWARENESS = "security_awareness"
    ROLE_BASED = "role_based"
    COMPLIANCE = "compliance"
    AI_SYSTEMS = "ai_systems"
    INCIDENT_RESPONSE = "incident_response"
    DATA_PROTECTION = "data_protection"


class PersonnelCategory(str, enum.Enum):
    """
    Enumeration of personnel categories requiring training.

    Values:
        EMPLOYEE          — Full-time or part-time employees.
        CONTRACTOR        — Contractors and consultants.
        THIRD_PARTY       — Third-party vendors with system access.
        INTERN            — Interns and temporary personnel.
        EXECUTIVE         — Executive leadership and board members.
        TECHNICAL         — Technical staff with elevated privileges.
    """
    EMPLOYEE = "employee"
    CONTRACTOR = "contractor"
    THIRD_PARTY = "third_party"
    INTERN = "intern"
    EXECUTIVE = "executive"
    TECHNICAL = "technical"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrainingRequirement:
    """
    Defines a training requirement aligned with HITRUST CSF 07.b and
    ISO 42001 Clause 7.2/7.3.

    Fields:
        requirement_id:     Unique identifier for the training requirement.
        title:              Human-readable title of the training.
        training_type:      The TrainingType category.
        description:        Detailed description of training content.
        iso_42001_clause:   ISO 42001 clause reference (7.2 or 7.3).
        iso_42001_alignment: Description of how this training satisfies
                             the referenced ISO 42001 clause.
        cadence_days:       Required retraining interval in days.
        target_categories:  PersonnelCategory values this applies to.
        hitrust_ref:        HITRUST CSF 07.b reference.
    """
    requirement_id: str
    title: str
    training_type: TrainingType
    description: str
    iso_42001_clause: str
    iso_42001_alignment: str
    cadence_days: int
    target_categories: tuple[PersonnelCategory, ...]
    hitrust_ref: str = "07.b"

    def to_dict(self) -> dict:
        return {
            "requirement_id": self.requirement_id,
            "title": self.title,
            "training_type": self.training_type.value,
            "description": self.description,
            "iso_42001_clause": self.iso_42001_clause,
            "iso_42001_alignment": self.iso_42001_alignment,
            "cadence_days": self.cadence_days,
            "target_categories": [c.value for c in self.target_categories],
            "hitrust_ref": self.hitrust_ref,
        }


@dataclass(frozen=True)
class TrainingRecord:
    """
    Immutable record of an individual's training completion.

    Fields:
        record_id:          Unique identifier for this training record.
        personnel_id:       Identifier of the person (employee, contractor, etc.).
        personnel_category: The PersonnelCategory of the individual.
        requirement_id:     Reference to the TrainingRequirement.
        status:             Current CompletionStatus.
        assigned_date:      ISO8601 date when training was assigned.
        due_date:           ISO8601 date by which training must be completed.
        completed_date:     ISO8601 date of completion (None if not completed).
        expiry_date:        ISO8601 date when certification expires (None if N/A).
        score:              Optional numeric score/grade (None if not graded).
        attempts:           Number of attempts taken to complete.
    """
    record_id: str
    personnel_id: str
    personnel_category: PersonnelCategory
    requirement_id: str
    status: CompletionStatus
    assigned_date: str
    due_date: str
    completed_date: Optional[str]
    expiry_date: Optional[str]
    score: Optional[float]
    attempts: int

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "personnel_id": self.personnel_id,
            "personnel_category": self.personnel_category.value,
            "requirement_id": self.requirement_id,
            "status": self.status.value,
            "assigned_date": self.assigned_date,
            "due_date": self.due_date,
            "completed_date": self.completed_date,
            "expiry_date": self.expiry_date,
            "score": self.score,
            "attempts": self.attempts,
        }


@dataclass(frozen=True)
class TrainingProgram:
    """
    Immutable representation of the security awareness and training program.

    Aggregates all TrainingRequirement definitions and provides the structure
    for HITRUST CSF 07.b compliance.

    Fields:
        program_id:         Unique identifier for the training program.
        name:               Program name.
        description:        Program description.
        requirements:       Tuple of TrainingRequirement included in program.
        version:            Program version for tracking.
        effective_date:     ISO8601 date when this version became effective.
        scope_statement:    Statement defining personnel scope.
    """
    program_id: str
    name: str
    description: str
    requirements: tuple[TrainingRequirement, ...]
    version: str
    effective_date: str
    scope_statement: str

    def to_dict(self) -> dict:
        return {
            "program_id": self.program_id,
            "name": self.name,
            "description": self.description,
            "requirements": [r.to_dict() for r in self.requirements],
            "version": self.version,
            "effective_date": self.effective_date,
            "scope_statement": self.scope_statement,
        }


@dataclass(frozen=True)
class TrainingComplianceReport:
    """
    Immutable report aggregating training compliance metrics.

    Fields:
        program:            The TrainingProgram this report covers.
        records:            Tuple of TrainingRecord included in report.
        generated_at:       ISO8601 UTC timestamp of report generation.
        overall_compliance: Overall compliance percentage (0-100).
        by_requirement:     Dict mapping requirement_id to compliance %.
        by_category:        Dict mapping personnel_category to compliance %.
    """
    program: TrainingProgram
    records: tuple[TrainingRecord, ...]
    generated_at: str
    overall_compliance: float
    by_requirement: dict[str, float]
    by_category: dict[str, float]

    def to_dict(self) -> dict:
        return {
            "program": self.program.to_dict(),
            "records": [r.to_dict() for r in self.records],
            "generated_at": self.generated_at,
            "overall_compliance": self.overall_compliance,
            "by_requirement": self.by_requirement,
            "by_category": self.by_category,
        }
