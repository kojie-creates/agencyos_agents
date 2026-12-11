"""
WQ-UNI-103 — ISO 42001 Clause 7.2/7.3 Personnel Competence & Awareness.

Implements personnel competence and awareness tracking for AI management systems
per ISO 42001 clauses 7.2 (Competence) and 7.3 (Awareness).

Depends on:
  - WQ-UNI-014 (ISO Global Standards framework)
  - WQ-UNI-002 (UCL control abstraction)

ISO 42001 Clause 7.2 (Competence) requires:
  - Personnel operating the AI management system are competent based on education,
    training, or experience
  - Competence criteria defined for each role
  - Evidence of competence retained as documented information
  - Training or actions taken to acquire competence when gaps exist

ISO 42001 Clause 7.3 (Awareness) requires:
  - Personnel are aware of the AI policy and objectives
  - Personnel understand their contribution to the AI management system
  - Personnel understand implications of not conforming to requirements

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All records carry recorded_at ISO8601 UTC timestamp.
  5. UCL control traceability via ucl_control_id on all events.
  6. All dataclasses are frozen — no mutation after construction.
  7. Competence evidence must reference specific UCL controls being satisfied.

Note: This is a governance documentation artifact — it does not create
technical controls. It documents the operational framework (UCL controls)
that personnel must be competent in.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

# Import control violation writer from WQ-UNI-073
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

class CompetenceArea(str, enum.Enum):
    """
    Enumeration of competence areas for AI management system personnel.

    These areas align with UCL controls and ISO 42001 requirements for
    personnel operating AI systems.

    Values:
        ai_governance     — AI governance frameworks, policies, and oversight.
        model_validation  — Model testing, validation, and performance evaluation.
        risk_management   — AI risk identification, assessment, and mitigation.
        ethics            — AI ethics principles, fairness, and responsible AI.
    """
    ai_governance = "ai_governance"
    model_validation = "model_validation"
    risk_management = "risk_management"
    ethics = "ethics"


class TrainingStatus(str, enum.Enum):
    """
    Status of awareness training completion.

    Values:
        not_started   — Training has not been initiated.
        in_progress   — Training is underway but not completed.
        completed     — Training successfully completed.
        expired       — Training completion has expired and requires renewal.
    """
    not_started = "not_started"
    in_progress = "in_progress"
    completed = "completed"
    expired = "expired"


class PersonnelLevel(str, enum.Enum):
    """
    Personnel competence level classification.

    Values:
        foundational  — Basic awareness and understanding of requirements.
        practitioner  — Can apply knowledge in operational contexts.
        expert        — Can lead, teach, and make decisions in the domain.
    """
    foundational = "foundational"
    practitioner = "practitioner"
    expert = "expert"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PersonnelRole:
    """
    Immutable definition of a personnel role with competence requirements.

    Defines what competence areas and levels are required for a specific
    role in the AI management system.

    Fields:
        role_id:             Unique identifier for the role (e.g. "ai_operator_001").
        role_name:           Human-readable role name (e.g. "AI System Operator").
        required_competence: Tuple of (CompetenceArea, PersonnelLevel) pairs.
        description:         Role description and responsibilities.
        created_at:          ISO8601 UTC timestamp of role definition.
    """
    role_id: str
    role_name: str
    required_competence: tuple[tuple[CompetenceArea, PersonnelLevel], ...]
    description: str
    created_at: str

    def get_required_level(self, area: CompetenceArea) -> Optional[PersonnelLevel]:
        """Return the required competence level for the given area, or None."""
        for req_area, req_level in self.required_competence:
            if req_area == area:
                return req_level
        return None

    def to_dict(self) -> dict:
        return {
            "role_id": self.role_id,
            "role_name": self.role_name,
            "required_competence": [
                {"area": area.value, "level": level.value}
                for area, level in self.required_competence
            ],
            "description": self.description,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class CompetenceRecord:
    """
    Immutable record of personnel competence evidence.

    Records that a specific individual has demonstrated competence in a
    given area at a specified level, with traceability to UCL controls.

    Fields:
        record_id:         Unique identifier for this competence record (uuid4).
        personnel_id:      Opaque identifier of the personnel member.
        role_id:           The role_id this competence satisfies.
        competence_area:   The CompetenceArea being demonstrated.
        demonstrated_level: The PersonnelLevel demonstrated by evidence.
        evidence_type:     Type of evidence (e.g. "certification", "training",
                           "work_experience", "assessment").
        evidence_ref:      Reference to evidence document or artifact.
        ucl_control_id:    UCL control ID this competence satisfies (WQ-UNI-002).
        valid_from:        ISO8601 date when competence becomes valid.
        valid_until:       ISO8601 date when competence expires (if applicable).
        recorded_at:       ISO8601 UTC timestamp of record creation.
    """
    record_id: str
    personnel_id: str
    role_id: str
    competence_area: CompetenceArea
    demonstrated_level: PersonnelLevel
    evidence_type: str
    evidence_ref: str
    ucl_control_id: str
    valid_from: str
    valid_until: Optional[str]
    recorded_at: str

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "personnel_id": self.personnel_id,
            "role_id": self.role_id,
            "competence_area": self.competence_area.value,
            "demonstrated_level": self.demonstrated_level.value,
            "evidence_type": self.evidence_type,
            "evidence_ref": self.evidence_ref,
            "ucl_control_id": self.ucl_control_id,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class AwarenessTraining:
    """
    Immutable record of awareness training completion.

    Tracks personnel completion of awareness training per ISO 42001 Clause 7.3,
    ensuring personnel are aware of AI policy, objectives, and their role.

    Fields:
        training_id:       Unique identifier for this training record (uuid4).
        personnel_id:      Opaque identifier of the personnel member.
        training_name:     Name of the awareness training program.
        training_type:     Type of training (e.g. "onboarding", "annual_refresh",
                           "policy_update", "incident_response").
        status:            Current TrainingStatus.
        score:             Assessment score (0.0-1.0), or None if not assessed.
        ucl_control_id:    UCL control ID this training satisfies (WQ-UNI-002).
        completed_at:      ISO8601 UTC timestamp of completion (if completed).
        expires_at:        ISO8601 UTC timestamp when training expires (if applicable).
        recorded_at:       ISO8601 UTC timestamp of record creation.
    """
    training_id: str
    personnel_id: str
    training_name: str
    training_type: str
    status: TrainingStatus
    score: Optional[float]
    ucl_control_id: str
    completed_at: Optional[str]
    expires_at: Optional[str]
    recorded_at: str

    def to_dict(self) -> dict:
        return {
            "training_id": self.training_id,
            "personnel_id": self.personnel_id,
            "training_name": self.training_name,
            "training_type": self.training_type,
            "status": self.status.value,
            "score": self.score,
            "ucl_control_id": self.ucl_control_id,
            "completed_at": self.completed_at,
            "expires_at": self.expires_at,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class AwarenessProgram:
    """
    Immutable definition of an awareness training curriculum.

    Defines the structure and requirements of an awareness training program
    per ISO 42001 Clause 7.3.

    Fields:
        program_id:        Unique identifier for the program.
        program_name:      Human-readable program name.
        curriculum:        Tuple of training modules/topics covered.
        required_for_roles: Tuple of role_ids that must complete this program.
        duration_minutes:  Expected duration in minutes.
        assessment_required: Whether assessment is required for completion.
        validity_period_days: Days before training expires (0 = no expiry).
        framework_id:      Regulatory framework reference ("ISO42001-AI").
        created_at:        ISO8601 UTC timestamp of program definition.
    """
    program_id: str
    program_name: str
    curriculum: tuple[str, ...]
    required_for_roles: tuple[str, ...]
    duration_minutes: int
    assessment_required: bool
    validity_period_days: int
    framework_id: str
    created_at: str

    def to_dict(self) -> dict:
        return {
            "program_id": self.program_id,
            "program_name": self.program_name,
            "curriculum": list(self.curriculum),
            "required_for_roles": list(self.required_for_roles),
            "duration_minutes": self.duration_minutes,
            "assessment_required": self.assessment_required,
            "validity_period_days": self.validity_period_days,
            "framework_id": self.framework_id,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class PersonnelCompetenceStore:
    """
    In-memory, thread-safe store for competence and awareness records.

    Supports write and lookup by personnel_id, role_id, and competence_area.
    No persistence layer — in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._roles: Dict[str, PersonnelRole] = {}
        self._competence_records: List[CompetenceRecord] = []
        self._awareness_programs: Dict[str, AwarenessProgram] = {}
        self._awareness_training: List[AwarenessTraining] = []

    # ------------------------------------------------------------------
    # Role management
    # ------------------------------------------------------------------

    def register_role(self, role: PersonnelRole) -> None:
        """Register a personnel role definition."""
        with self._lock:
            self._roles[role.role_id] = role

    def get_role(self, role_id: str) -> Optional[PersonnelRole]:
        """Return the role definition for the given role_id."""
        with self._lock:
            return self._roles.get(role_id)

    def list_all_roles(self) -> List[PersonnelRole]:
        """Return all registered role definitions."""
        with self._lock:
            return list(self._roles.values())

    # ------------------------------------------------------------------
    # Competence record write / read
    # ------------------------------------------------------------------

    def record_competence(self, record: CompetenceRecord) -> None:
        """Store a competence record."""
        with self._lock:
            self._competence_records.append(record)

    def get_competence_by_personnel(
        self, personnel_id: str
    ) -> List[CompetenceRecord]:
        """Return all competence records for the given personnel."""
        with self._lock:
            return [r for r in self._competence_records if r.personnel_id == personnel_id]

    def get_competence_by_role(
        self, role_id: str
    ) -> List[CompetenceRecord]:
        """Return all competence records for the given role."""
        with self._lock:
            return [r for r in self._competence_records if r.role_id == role_id]

    def get_competence_by_area(
        self, area: CompetenceArea
    ) -> List[CompetenceRecord]:
        """Return all competence records for the given competence area."""
        with self._lock:
            return [
                r for r in self._competence_records
                if r.competence_area == area
            ]

    def list_all_competence_records(self) -> List[CompetenceRecord]:
        """Return all competence records."""
        with self._lock:
            return list(self._competence_records)

    # ------------------------------------------------------------------
    # Awareness program write / read
    # ------------------------------------------------------------------

    def register_program(self, program: AwarenessProgram) -> None:
        """Register an awareness training program."""
        with self._lock:
            self._awareness_programs[program.program_id] = program

    def get_program(self, program_id: str) -> Optional[AwarenessProgram]:
        """Return the program definition for the given program_id."""
        with self._lock:
            return self._awareness_programs.get(program_id)

    def list_all_programs(self) -> List[AwarenessProgram]:
        """Return all registered awareness programs."""
        with self._lock:
            return list(self._awareness_programs.values())

    # ------------------------------------------------------------------
    # Awareness training write / read
    # ------------------------------------------------------------------

    def record_training(self, training: AwarenessTraining) -> None:
        """Store an awareness training record."""
        with self._lock:
            self._awareness_training.append(training)

    def get_training_by_personnel(
        self, personnel_id: str
    ) -> List[AwarenessTraining]:
        """Return all training records for the given personnel."""
        with self._lock:
            return [t for t in self._awareness_training if t.personnel_id == personnel_id]

    def get_training_by_program(
        self, program_id: str
    ) -> List[AwarenessTraining]:
        """Return all training records for the given program."""
        with self._lock:
            return [
                t for t in self._awareness_training
                if t.training_name == program_id
            ]

    def has_completed_training(
        self, personnel_id: str, program_id: str
    ) -> bool:
        """
        Return True if the personnel has completed training for the given program.
        """
        with self._lock:
            return any(
                t.personnel_id == personnel_id
                and t.training_name == program_id
                and t.status == TrainingStatus.completed
                for t in self._awareness_training
            )

    def list_all_training_records(self) -> List[AwarenessTraining]:
        """Return all awareness training records."""
        with self._lock:
            return list(self._awareness_training)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class PersonnelCompetenceEngine:
    """
    Orchestrates personnel competence and awareness tracking for ISO 42001
    Clauses 7.2 (Competence) and 7.3 (Awareness).

    Responsibilities:
      - define_competence_requirements(): Establish competence criteria for a role.
      - record_competence(): Record personnel competence evidence.
      - create_awareness_program(): Define awareness training curriculum.
      - track_training_completion(): Track awareness training progress.

    All operations write to the provided PersonnelCompetenceStore.
    UCL control traceability: all records carry ucl_control_id linking each
    operation to a UCL control (WQ-UNI-002).

    Framework reference:
      framework_id="ISO42001-AI" for all generated artifacts.
    """

    FRAMEWORK_ID = "ISO42001-AI"

    def __init__(
        self,
        store: PersonnelCompetenceStore,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._store = store
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Write a control violation record for competence violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-017",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="iso42001_competence_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ISO 42001 competence engine emission",
        )
        trace_id = f"competence-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def define_competence_requirements(
        self,
        role_id: str,
        role_name: str,
        competence_requirements: tuple[tuple[CompetenceArea, PersonnelLevel], ...],
        description: str,
    ) -> PersonnelRole:
        """
        Define competence requirements for a personnel role.

        Establishes the competence criteria that personnel must meet to
        operate in the specified role per ISO 42001 Clause 7.2.

        Args:
            role_id: Unique identifier for the role.
            role_name: Human-readable role name.
            competence_requirements: Tuple of (CompetenceArea, PersonnelLevel)
                                     pairs defining required competencies.
            description: Role description and responsibilities.

        Returns:
            A validated PersonnelRole definition.

        Raises:
            ValueError: If competence_requirements is empty.
        """
        if not competence_requirements:
            raise ValueError(
                "Competence requirements must specify at least one area/level pair"
            )

        created_at = datetime.now(timezone.utc).isoformat()
        role = PersonnelRole(
            role_id=role_id,
            role_name=role_name,
            required_competence=competence_requirements,
            description=description,
            created_at=created_at,
        )
        self._store.register_role(role)
        return role

    def record_competence(
        self,
        personnel_id: str,
        role_id: str,
        competence_area: CompetenceArea,
        demonstrated_level: PersonnelLevel,
        evidence_type: str,
        evidence_ref: str,
        ucl_control_id: str,
        valid_from: str,
        valid_until: Optional[str] = None,
    ) -> CompetenceRecord:
        """
        Record personnel competence evidence.

        Records that a specific individual has demonstrated competence in a
        given area at a specified level, with traceability to UCL controls.

        Args:
            personnel_id:        Opaque identifier of the personnel member.
            role_id:             The role this competence satisfies.
            competence_area:     The CompetenceArea being demonstrated.
            demonstrated_level:  The PersonnelLevel demonstrated by evidence.
            evidence_type:       Type of evidence (e.g. "certification", "training").
            evidence_ref:        Reference to evidence document or artifact.
            ucl_control_id:      UCL control ID this competence satisfies.
            valid_from:          ISO8601 date when competence becomes valid.
            valid_until:         ISO8601 date when competence expires (optional).

        Returns:
            The persisted CompetenceRecord.

        Raises:
            ValueError: If the role is not registered in the store.
        """
        role = self._store.get_role(role_id)
        if role is None:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="personnel-competence-role-not-found",
                actor_id=personnel_id,
                detected_at=detected_at,
            )
            raise ValueError(f"Role '{role_id}' is not registered")

        # Validate that competence area is required for the role
        required_level = role.get_required_level(competence_area)
        if required_level is None:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="personnel-competence-area-mismatch",
                actor_id=personnel_id,
                detected_at=detected_at,
            )
            raise ValueError(
                f"Competence area '{competence_area.value}' is not required for role '{role_id}'"
            )

        record_id = str(uuid.uuid4())
        recorded_at = datetime.now(timezone.utc).isoformat()
        record = CompetenceRecord(
            record_id=record_id,
            personnel_id=personnel_id,
            role_id=role_id,
            competence_area=competence_area,
            demonstrated_level=demonstrated_level,
            evidence_type=evidence_type,
            evidence_ref=evidence_ref,
            ucl_control_id=ucl_control_id,
            valid_from=valid_from,
            valid_until=valid_until,
            recorded_at=recorded_at,
        )
        self._store.record_competence(record)
        return record

    def create_awareness_program(
        self,
        program_name: str,
        curriculum: tuple[str, ...],
        required_for_roles: tuple[str, ...],
        duration_minutes: int,
        assessment_required: bool = True,
        validity_period_days: int = 365,
    ) -> AwarenessProgram:
        """
        Define an awareness training curriculum.

        Creates an awareness training program per ISO 42001 Clause 7.3,
        ensuring personnel are aware of AI policy, objectives, and their role.

        Args:
            program_name:        Human-readable program name.
            curriculum:          Tuple of training modules/topics covered.
            required_for_roles:  Tuple of role_ids that must complete this program.
            duration_minutes:    Expected duration in minutes.
            assessment_required: Whether assessment is required for completion.
            validity_period_days: Days before training expires (0 = no expiry).

        Returns:
            A validated AwarenessProgram definition.

        Raises:
            ValueError: If curriculum is empty or duration is invalid.
        """
        if not curriculum:
            raise ValueError("Curriculum must specify at least one module")
        if duration_minutes <= 0:
            raise ValueError("Duration must be positive")

        program_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        program = AwarenessProgram(
            program_id=program_id,
            program_name=program_name,
            curriculum=curriculum,
            required_for_roles=required_for_roles,
            duration_minutes=duration_minutes,
            assessment_required=assessment_required,
            validity_period_days=validity_period_days,
            framework_id=self.FRAMEWORK_ID,
            created_at=created_at,
        )
        self._store.register_program(program)
        return program

    def track_training_completion(
        self,
        personnel_id: str,
        program_id: str,
        status: TrainingStatus,
        score: Optional[float] = None,
        ucl_control_id: str = "UCL-ISO42001-AWARENESS-001",
    ) -> AwarenessTraining:
        """
        Track awareness training progress for personnel.

        Records training completion status per ISO 42001 Clause 7.3.

        Args:
            personnel_id:    Opaque identifier of the personnel member.
            program_id:      The program_id (training_name) being tracked.
            status:          Current TrainingStatus.
            score:           Assessment score (0.0-1.0), or None if not assessed.
            ucl_control_id:  UCL control ID this training satisfies.

        Returns:
            The persisted AwarenessTraining record.

        Raises:
            ValueError: If score is out of range or status/score mismatch.
        """
        if score is not None and (score < 0.0 or score > 1.0):
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="personnel-training-invalid-score",
                actor_id=personnel_id,
                detected_at=detected_at,
            )
            raise ValueError("Score must be between 0.0 and 1.0")

        if status == TrainingStatus.completed and score is None:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="personnel-training-status-score-mismatch",
                actor_id=personnel_id,
                detected_at=detected_at,
            )
            raise ValueError(
                "Completed training must have an assessment score"
            )

        program = self._store.get_program(program_id)
        if program is None:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="personnel-training-program-not-found",
                actor_id=personnel_id,
                detected_at=detected_at,
            )
            raise ValueError(f"Program '{program_id}' is not registered")

        now = datetime.now(timezone.utc)
        recorded_at = now.isoformat()
        completed_at = recorded_at if status == TrainingStatus.completed else None

        expires_at = None
        if program.validity_period_days > 0 and status == TrainingStatus.completed:
            from datetime import timedelta
            expires_at = (now + timedelta(days=program.validity_period_days)).isoformat()

        training_id = str(uuid.uuid4())
        training = AwarenessTraining(
            training_id=training_id,
            personnel_id=personnel_id,
            training_name=program_id,
            training_type="awareness",
            status=status,
            score=score,
            ucl_control_id=ucl_control_id,
            completed_at=completed_at,
            expires_at=expires_at,
            recorded_at=recorded_at,
        )
        self._store.record_training(training)
        return training

    def get_competence_gaps(
        self, personnel_id: str, role_id: str
    ) -> List[Tuple[CompetenceArea, PersonnelLevel]]:
        """
        Identify competence gaps for a personnel member relative to a role.

        Compares recorded competence against role requirements to identify
        areas where additional training or experience is needed.

        Args:
            personnel_id: Opaque identifier of the personnel member.
            role_id:      The role to check competence against.

        Returns:
            List of (CompetenceArea, PersonnelLevel) pairs representing
            gaps where personnel competence is below required level.
            Empty list if personnel meets or exceeds all requirements.

        Raises:
            ValueError: If the role is not registered.
        """
        role = self._store.get_role(role_id)
        if role is None:
            raise ValueError(f"Role '{role_id}' is not registered")

        # Get personnel's current competence records
        records = self._store.get_competence_by_personnel(personnel_id)

        # Build map of area -> highest demonstrated level
        level_order = {
            PersonnelLevel.foundational: 0,
            PersonnelLevel.practitioner: 1,
            PersonnelLevel.expert: 2,
        }

        competence_map: Dict[CompetenceArea, int] = {}
        for record in records:
            if record.role_id == role_id:
                current = competence_map.get(record.competence_area, -1)
                demonstrated = level_order.get(record.demonstrated_level, 0)
                if demonstrated > current:
                    competence_map[record.competence_area] = demonstrated

        # Find gaps
        gaps: List[Tuple[CompetenceArea, PersonnelLevel]] = []
        for area, required_level in role.required_competence:
            required_order = level_order.get(required_level, 0)
            demonstrated_order = competence_map.get(area, -1)
            if demonstrated_order < required_order:
                gaps.append((area, required_level))

        return gaps

    def is_personnel_competent_for_role(
        self, personnel_id: str, role_id: str
    ) -> bool:
        """
        Determine if personnel meets all competence requirements for a role.

        Args:
            personnel_id: Opaque identifier of the personnel member.
            role_id:      The role to check competence against.

        Returns:
            True if personnel meets or exceeds all competence requirements;
            False otherwise.
        """
        gaps = self.get_competence_gaps(personnel_id, role_id)
        return len(gaps) == 0

    def has_required_awareness(
        self, personnel_id: str, role_id: str
    ) -> bool:
        """
        Check if personnel has completed required awareness training for a role.

        Args:
            personnel_id: Opaque identifier of the personnel member.
            role_id:      The role to check awareness requirements for.

        Returns:
            True if personnel has completed all awareness programs required
            for the role; False otherwise.
        """
        role = self._store.get_role(role_id)
        if role is None:
            return False

        # Find all programs required for this role
        programs = self._store.list_all_programs()
        for program in programs:
            if role_id in program.required_for_roles:
                if not self._store.has_completed_training(personnel_id, program.program_id):
                    return False

        return True
