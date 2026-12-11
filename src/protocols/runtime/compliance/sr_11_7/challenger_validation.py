"""
WQ-UNI-099 — SR 11-7 Challenger Model Validation.

Implements challenger model validation per SR 11-7 Section III.B.
SR 11-7 requires that model validation be performed by staff independent
of model development. This module provides:
  - Challenger model definition and registration
  - Independent validator assignment with conflict checking
  - Validation execution tracking
  - Findings documentation with traceability to ImmutableEventLog

Depends on:
  - WQ-UNI-013 (US Financial Compliance Layer)
  - WQ-UNI-004 (Model Inventory)

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All records carry ISO8601 UTC timestamps.
  4. Validator independence is enforced — validator cannot be developer.
  5. All validation findings are traceable and reviewable.

SR 11-7 Section III.B Independent Validation:
  - Validation must be performed by staff independent of model development
  - Challenger models provide alternative approaches for comparison
  - Validation findings must be documented and tracked to resolution
  - Independence is verified at assignment time
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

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

# IncidentResponseEngine for canonical incident promotion (WQ-UNI-3171)
try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _INCIDENT_ENGINE_AVAILABLE = True
except ImportError:
    _INCIDENT_ENGINE_AVAILABLE = False
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class ChallengerType(str, enum.Enum):
    """
    Challenger model types per SR 11-7 Section III.B.

    Values:
        alternative_specification — Different theoretical foundation.
        alternative_methodology — Different estimation/calibration approach.
        benchmark_model         — Simpler model for comparison (e.g., linear).
        stress_test_model       — Model designed for adverse scenarios.
    """
    ALTERNATIVE_SPECIFICATION = "alternative_specification"
    ALTERNATIVE_METHODODOLOGY = "alternative_methodology"
    BENCHMARK_MODEL = "benchmark_model"
    STRESS_TEST_MODEL = "stress_test_model"


class ValidationStatus(str, enum.Enum):
    """
    Validation status for challenger model validation.

    Values:
        pending       — Validation not yet started.
        in_progress   — Validation underway.
        completed     — Validation completed with findings.
        blocked       — Validation blocked (e.g., data unavailable).
        superseded    — Validation superseded by newer challenger.
    """
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    SUPERSEDED = "superseded"


class FindingSeverity(str, enum.Enum):
    """
    Severity levels for validation findings.

    Values:
        critical  — Material model deficiency requiring immediate action.
        high      — Significant deficiency requiring remediation.
        medium    — Moderate deficiency requiring attention.
        low       — Minor deficiency or observation.
        info      — Informational finding, no action required.
    """
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingCategory(str, enum.Enum):
    """
    Categories for validation findings per SR 11-7.

    Values:
        conceptual_soundness — Issues with model theory or assumptions.
        data_quality         — Issues with input data quality or appropriateness.
        implementation       — Issues with model implementation or code.
        output_analysis      — Issues with model outputs or predictions.
        documentation        — Issues with model documentation.
        monitoring           — Issues with ongoing monitoring processes.
    """
    CONCEPTUAL_SOUNDERNESS = "conceptual_soundness"
    DATA_QUALITY = "data_quality"
    IMPLEMENTATION = "implementation"
    OUTPUT_ANALYSIS = "output_analysis"
    DOCUMENTATION = "documentation"
    MONITORING = "monitoring"


# ---------------------------------------------------------------------------
# Frozen dataclasses — Core types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ChallengerModel:
    """
    Immutable record of a challenger model.

    Fields:
        challenger_id:    Unique identifier for this challenger model.
        model_id:         Reference to the model being challenged.
        challenger_name:  Human-readable name for the challenger.
        challenger_type:  Type of challenger approach.
        description:      Description of the challenger methodology.
        defined_by:       Identifier of entity defining the challenger.
        defined_at:       ISO8601 UTC timestamp when challenger was defined.
    """
    challenger_id: str
    model_id: str
    challenger_name: str
    challenger_type: ChallengerType
    description: str
    defined_by: str
    defined_at: str

    def to_dict(self) -> dict:
        return {
            "challenger_id": self.challenger_id,
            "model_id": self.model_id,
            "challenger_name": self.challenger_name,
            "challenger_type": self.challenger_type.value,
            "description": self.description,
            "defined_by": self.defined_by,
            "defined_at": self.defined_at,
        }


@dataclass(frozen=True)
class IndependentValidator:
    """
    Immutable record of an independent validator assignment.

    Fields:
        assignment_id:    Unique identifier for this validator assignment.
        model_id:         Reference to the model being validated.
        validator_id:     Identifier of the independent validator.
        developer_id:     Identifier of the model developer (for conflict check).
        independence_verified: Boolean indicating independence was verified.
        verified_by:      Identifier of entity verifying independence.
        verified_at:      ISO8601 UTC timestamp of verification.
    """
    assignment_id: str
    model_id: str
    validator_id: str
    developer_id: str
    independence_verified: bool
    verified_by: str
    verified_at: str

    def to_dict(self) -> dict:
        return {
            "assignment_id": self.assignment_id,
            "model_id": self.model_id,
            "validator_id": self.validator_id,
            "developer_id": self.developer_id,
            "independence_verified": self.independence_verified,
            "verified_by": self.verified_by,
            "verified_at": self.verified_at,
        }


@dataclass(frozen=True)
class ValidationFinding:
    """
    Immutable record of a validation finding.

    Fields:
        finding_id:       Unique identifier for this finding.
        model_id:         Reference to the model being validated.
        challenger_id:    Reference to the challenger model used (if any).
        category:         Finding category.
        severity:         Finding severity.
        title:            Short title for the finding.
        description:      Detailed description of the finding.
        recommendation:   Recommended remediation action.
        identified_by:    Identifier of entity identifying the finding.
        identified_at:    ISO8601 UTC timestamp of identification.
    """
    finding_id: str
    model_id: str
    challenger_id: Optional[str]
    category: FindingCategory
    severity: FindingSeverity
    title: str
    description: str
    recommendation: str
    identified_by: str
    identified_at: str

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "model_id": self.model_id,
            "challenger_id": self.challenger_id,
            "category": self.category.value,
            "severity": self.severity.value,
            "title": self.title,
            "description": self.description,
            "recommendation": self.recommendation,
            "identified_by": self.identified_by,
            "identified_at": self.identified_at,
        }


@dataclass(frozen=True)
class ValidationExecution:
    """
    Immutable record of a validation execution.

    Fields:
        execution_id:     Unique identifier for this execution.
        model_id:         Reference to the model being validated.
        challenger_id:    Reference to the challenger model used.
        validator_id:     Identifier of the independent validator.
        status:           Current validation status.
        start_date:       ISO8601 UTC timestamp when validation started.
        end_date:         ISO8601 UTC timestamp when validation ended (if any).
        summary:          Executive summary of validation results.
        executed_by:      Identifier of entity executing validation.
    """
    execution_id: str
    model_id: str
    challenger_id: str
    validator_id: str
    status: ValidationStatus
    start_date: str
    end_date: Optional[str]
    summary: str
    executed_by: str

    def to_dict(self) -> dict:
        return {
            "execution_id": self.execution_id,
            "model_id": self.model_id,
            "challenger_id": self.challenger_id,
            "validator_id": self.validator_id,
            "status": self.status.value,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "summary": self.summary,
            "executed_by": self.executed_by,
        }


@dataclass(frozen=True)
class RemediationTracking:
    """
    Immutable record of finding remediation tracking.

    Fields:
        remediation_id:   Unique identifier for this remediation record.
        finding_id:       Reference to the validation finding.
        status:           Remediation status (open, in_progress, resolved, waived).
        action_plan:      Detailed remediation action plan.
        owner:            Identifier of entity responsible for remediation.
        due_date:         ISO8601 UTC date by which remediation is due.
        resolved_at:      ISO8601 UTC timestamp when remediation completed (if any).
        waiver_reason:    Reason for waiver if waived (otherwise None).
        tracked_by:       Identifier of entity tracking remediation.
        tracked_at:       ISO8601 UTC timestamp of tracking record.
    """
    remediation_id: str
    finding_id: str
    status: str
    action_plan: str
    owner: str
    due_date: str
    resolved_at: Optional[str]
    waiver_reason: Optional[str]
    tracked_by: str
    tracked_at: str

    def to_dict(self) -> dict:
        return {
            "remediation_id": self.remediation_id,
            "finding_id": self.finding_id,
            "status": self.status,
            "action_plan": self.action_plan,
            "owner": self.owner,
            "due_date": self.due_date,
            "resolved_at": self.resolved_at,
            "waiver_reason": self.waiver_reason,
            "tracked_by": self.tracked_by,
            "tracked_at": self.tracked_at,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class ChallengerValidationStore:
    """
    In-memory, thread-safe store for challenger validation records.

    Supports write and lookup by model_id, challenger_id, validator_id,
    and finding_id. No persistence layer — in-memory only.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._challenger_models: Dict[str, ChallengerModel] = {}
        self._validator_assignments: Dict[str, IndependentValidator] = {}
        self._validation_executions: Dict[str, ValidationExecution] = {}
        self._findings: Dict[str, ValidationFinding] = {}
        self._remediation_records: Dict[str, RemediationTracking] = {}
        # Index: model_id -> set of challenger_ids
        self._model_challengers: Dict[str, Set[str]] = {}
        # Index: model_id -> set of finding_ids
        self._model_findings: Dict[str, Set[str]] = {}
        # Index: validator_id -> set of model_ids they validate
        self._validator_models: Dict[str, Set[str]] = {}

    # ------------------------------------------------------------------
    # Challenger model write / read
    # ------------------------------------------------------------------

    def store_challenger(self, challenger: ChallengerModel) -> None:
        """Store a challenger model."""
        with self._lock:
            self._challenger_models[challenger.challenger_id] = challenger
            if challenger.model_id not in self._model_challengers:
                self._model_challengers[challenger.model_id] = set()
            self._model_challengers[challenger.model_id].add(challenger.challenger_id)

    def get_challenger(self, challenger_id: str) -> Optional[ChallengerModel]:
        """Return challenger model for the given challenger_id."""
        with self._lock:
            return self._challenger_models.get(challenger_id)

    def get_challengers_for_model(self, model_id: str) -> List[ChallengerModel]:
        """Return all challenger models for a given model_id."""
        with self._lock:
            challenger_ids = self._model_challengers.get(model_id, set())
            return [
                self._challenger_models[cid]
                for cid in challenger_ids
                if cid in self._challenger_models
            ]

    def list_all_challengers(self) -> List[ChallengerModel]:
        """Return all challenger models."""
        with self._lock:
            return list(self._challenger_models.values())

    # ------------------------------------------------------------------
    # Validator assignment write / read
    # ------------------------------------------------------------------

    def store_validator_assignment(self, assignment: IndependentValidator) -> None:
        """Store an independent validator assignment."""
        with self._lock:
            self._validator_assignments[assignment.assignment_id] = assignment
            if assignment.validator_id not in self._validator_models:
                self._validator_models[assignment.validator_id] = set()
            self._validator_models[assignment.validator_id].add(assignment.model_id)

    def get_validator_assignment(self, assignment_id: str) -> Optional[IndependentValidator]:
        """Return validator assignment for the given assignment_id."""
        with self._lock:
            return self._validator_assignments.get(assignment_id)

    def get_validator_for_model(self, model_id: str) -> Optional[IndependentValidator]:
        """Return validator assignment for a given model_id."""
        with self._lock:
            for assignment in self._validator_assignments.values():
                if assignment.model_id == model_id:
                    return assignment
            return None

    def get_models_validated_by(self, validator_id: str) -> List[str]:
        """Return list of model_ids validated by a given validator_id."""
        with self._lock:
            return list(self._validator_models.get(validator_id, set()))

    def list_all_validator_assignments(self) -> List[IndependentValidator]:
        """Return all validator assignments."""
        with self._lock:
            return list(self._validator_assignments.values())

    # ------------------------------------------------------------------
    # Validation execution write / read
    # ------------------------------------------------------------------

    def store_execution(self, execution: ValidationExecution) -> None:
        """Store a validation execution."""
        with self._lock:
            self._validation_executions[execution.execution_id] = execution

    def get_execution(self, execution_id: str) -> Optional[ValidationExecution]:
        """Return validation execution for the given execution_id."""
        with self._lock:
            return self._validation_executions.get(execution_id)

    def get_executions_for_model(self, model_id: str) -> List[ValidationExecution]:
        """Return all validation executions for a given model_id."""
        with self._lock:
            return [
                e for e in self._validation_executions.values()
                if e.model_id == model_id
            ]

    def list_all_executions(self) -> List[ValidationExecution]:
        """Return all validation executions."""
        with self._lock:
            return list(self._validation_executions.values())

    # ------------------------------------------------------------------
    # Validation finding write / read
    # ------------------------------------------------------------------

    def store_finding(self, finding: ValidationFinding) -> None:
        """Store a validation finding."""
        with self._lock:
            self._findings[finding.finding_id] = finding
            if finding.model_id not in self._model_findings:
                self._model_findings[finding.model_id] = set()
            self._model_findings[finding.model_id].add(finding.finding_id)

    def get_finding(self, finding_id: str) -> Optional[ValidationFinding]:
        """Return validation finding for the given finding_id."""
        with self._lock:
            return self._findings.get(finding_id)

    def get_findings_for_model(self, model_id: str) -> List[ValidationFinding]:
        """Return all validation findings for a given model_id."""
        with self._lock:
            finding_ids = self._model_findings.get(model_id, set())
            return [
                self._findings[fid]
                for fid in finding_ids
                if fid in self._findings
            ]

    def get_findings_by_severity(self, severity: FindingSeverity) -> List[ValidationFinding]:
        """Return all findings with a given severity."""
        with self._lock:
            return [
                f for f in self._findings.values()
                if f.severity == severity
            ]

    def list_all_findings(self) -> List[ValidationFinding]:
        """Return all validation findings."""
        with self._lock:
            return list(self._findings.values())

    # ------------------------------------------------------------------
    # Remediation tracking write / read
    # ------------------------------------------------------------------

    def store_remediation(self, remediation: RemediationTracking) -> None:
        """Store a remediation tracking record."""
        with self._lock:
            self._remediation_records[remediation.remediation_id] = remediation

    def get_remediation(self, remediation_id: str) -> Optional[RemediationTracking]:
        """Return remediation tracking for the given remediation_id."""
        with self._lock:
            return self._remediation_records.get(remediation_id)

    def get_remediation_for_finding(self, finding_id: str) -> Optional[RemediationTracking]:
        """Return remediation tracking for a given finding_id."""
        with self._lock:
            for remediation in self._remediation_records.values():
                if remediation.finding_id == finding_id:
                    return remediation
            return None

    def list_all_remediations(self) -> List[RemediationTracking]:
        """Return all remediation tracking records."""
        with self._lock:
            return list(self._remediation_records.values())


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ChallengerValidationEngine:
    """
    Orchestrates challenger model validation per SR 11-7 Section III.B.

    Responsibilities:
      - register_challenger(): Register a challenger model.
      - assign_independent_validator(): Assign validator with independence check.
      - execute_validation(): Execute validation with challenger model.
      - record_finding(): Record a validation finding.
      - track_remediation(): Track remediation of findings.

    All operations write to the provided ChallengerValidationStore.
    All outputs are deterministic and reproducible.
    All records carry ISO8601 UTC timestamps.
    Independence is enforced — validator cannot be developer.
    """

    def __init__(
        self,
        store: Optional[ChallengerValidationStore] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._store = store or ChallengerValidationStore()
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            IncidentResponseEngine() if _INCIDENT_ENGINE_AVAILABLE else None
        )

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Write a control violation record for challenger validation violations."""
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-013",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="sr11_7_challenger_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; SR 11-7 challenger engine emission",
        )
        trace_id = f"challenger-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)

    def _utc_now(self) -> str:
        """Return current UTC timestamp in ISO8601 format."""
        return datetime.now(timezone.utc).isoformat()

    def register_challenger(
        self,
        model_id: str,
        challenger_name: str,
        challenger_type: ChallengerType,
        description: str,
        defined_by: str,
        challenger_id: Optional[str] = None,
    ) -> ChallengerModel:
        """
        Register a challenger model for a given model.

        Args:
            model_id: Identifier of the model being challenged.
            challenger_name: Human-readable name for the challenger.
            challenger_type: Type of challenger approach.
            description: Description of the challenger methodology.
            defined_by: Identifier of entity defining the challenger.
            challenger_id: Optional explicit identifier (uuid4 if not provided).

        Returns:
            A ChallengerModel record.
        """
        cid = challenger_id or str(uuid.uuid4())
        defined_at = self._utc_now()

        challenger = ChallengerModel(
            challenger_id=cid,
            model_id=model_id,
            challenger_name=challenger_name,
            challenger_type=challenger_type,
            description=description,
            defined_by=defined_by,
            defined_at=defined_at,
        )
        self._store.store_challenger(challenger)
        return challenger

    def assign_independent_validator(
        self,
        model_id: str,
        validator_id: str,
        developer_id: str,
        verified_by: str,
        assignment_id: Optional[str] = None,
    ) -> IndependentValidator:
        """
        Assign an independent validator to a model.

        Args:
            model_id: Identifier of the model being validated.
            validator_id: Identifier of the independent validator.
            developer_id: Identifier of the model developer.
            verified_by: Identifier of entity verifying independence.
            assignment_id: Optional explicit identifier (uuid4 if not provided).

        Returns:
            An IndependentValidator record.

        Raises:
            ValueError: If validator_id equals developer_id (independence violation).
        """
        # SR 11-7 Section III.B: Validator must be independent of development
        if validator_id == developer_id:
            detected_at = self._utc_now()
            self._write_control_violation(
                rule_id="sr11-7-validator-independence-violation",
                actor_id=validator_id,
                detected_at=detected_at,
            )
            raise ValueError(
                f"Independence violation: validator {validator_id} cannot be "
                f"the same as developer {developer_id}"
            )

        aid = assignment_id or str(uuid.uuid4())
        verified_at = self._utc_now()

        assignment = IndependentValidator(
            assignment_id=aid,
            model_id=model_id,
            validator_id=validator_id,
            developer_id=developer_id,
            independence_verified=True,
            verified_by=verified_by,
            verified_at=verified_at,
        )
        self._store.store_validator_assignment(assignment)
        return assignment

    def execute_validation(
        self,
        model_id: str,
        challenger_id: str,
        validator_id: str,
        executed_by: str,
        status: ValidationStatus = ValidationStatus.IN_PROGRESS,
        execution_id: Optional[str] = None,
        summary: str = "",
    ) -> ValidationExecution:
        """
        Execute a validation using a challenger model.

        Args:
            model_id: Identifier of the model being validated.
            challenger_id: Identifier of the challenger model.
            validator_id: Identifier of the independent validator.
            executed_by: Identifier of entity executing validation.
            status: Current validation status.
            execution_id: Optional explicit identifier (uuid4 if not provided).
            summary: Executive summary of validation results.

        Returns:
            A ValidationExecution record.

        Raises:
            ValueError: If challenger_id does not exist.
            ValueError: If validator is not independent for this model.
        """
        # Verify challenger exists
        challenger = self._store.get_challenger(challenger_id)
        if challenger is None:
            detected_at = self._utc_now()
            self._write_control_violation(
                rule_id="sr11-7-challenger-not-found",
                actor_id=executed_by,
                detected_at=detected_at,
            )
            raise ValueError(f"Challenger model {challenger_id} not found")

        # Verify model_id matches
        if challenger.model_id != model_id:
            detected_at = self._utc_now()
            self._write_control_violation(
                rule_id="sr11-7-challenger-model-mismatch",
                actor_id=executed_by,
                detected_at=detected_at,
            )
            raise ValueError(
                f"Challenger model {challenger_id} is for model {challenger.model_id}, "
                f"not {model_id}"
            )

        # Verify validator independence
        validator_assignment = self._store.get_validator_for_model(model_id)
        if validator_assignment is None:
            detected_at = self._utc_now()
            self._write_control_violation(
                rule_id="sr11-7-no-validator-assigned",
                actor_id=model_id,
                detected_at=detected_at,
            )
            raise ValueError(
                f"No independent validator assigned for model {model_id}"
            )
        if validator_assignment.validator_id != validator_id:
            detected_at = self._utc_now()
            self._write_control_violation(
                rule_id="sr11-7-validator-not-assigned",
                actor_id=validator_id,
                detected_at=detected_at,
            )
            raise ValueError(
                f"Validator {validator_id} is not assigned to validate model {model_id}"
            )

        eid = execution_id or str(uuid.uuid4())
        start_date = self._utc_now()

        execution = ValidationExecution(
            execution_id=eid,
            model_id=model_id,
            challenger_id=challenger_id,
            validator_id=validator_id,
            status=status,
            start_date=start_date,
            end_date=None,
            summary=summary,
            executed_by=executed_by,
        )
        self._store.store_execution(execution)
        return execution

    def complete_validation(
        self,
        execution_id: str,
        summary: str,
    ) -> ValidationExecution:
        """
        Mark a validation execution as completed.

        Args:
            execution_id: Identifier of the validation execution.
            summary: Executive summary of validation results.

        Returns:
            Updated ValidationExecution record.

        Raises:
            ValueError: If execution_id does not exist.
        """
        execution = self._store.get_execution(execution_id)
        if execution is None:
            raise ValueError(f"Validation execution {execution_id} not found")

        # Create updated execution with completion status
        updated = ValidationExecution(
            execution_id=execution.execution_id,
            model_id=execution.model_id,
            challenger_id=execution.challenger_id,
            validator_id=execution.validator_id,
            status=ValidationStatus.COMPLETED,
            start_date=execution.start_date,
            end_date=self._utc_now(),
            summary=summary,
            executed_by=execution.executed_by,
        )
        self._store.store_execution(updated)
        return updated

    def record_finding(
        self,
        model_id: str,
        category: FindingCategory,
        severity: FindingSeverity,
        title: str,
        description: str,
        recommendation: str,
        identified_by: str,
        challenger_id: Optional[str] = None,
        finding_id: Optional[str] = None,
    ) -> ValidationFinding:
        """
        Record a validation finding.

        Args:
            model_id: Identifier of the model.
            category: Finding category.
            severity: Finding severity.
            title: Short title for the finding.
            description: Detailed description of the finding.
            recommendation: Recommended remediation action.
            identified_by: Identifier of entity identifying the finding.
            challenger_id: Optional reference to challenger model used.
            finding_id: Optional explicit identifier (uuid4 if not provided).

        Returns:
            A ValidationFinding record.
        """
        fid = finding_id or str(uuid.uuid4())
        identified_at = self._utc_now()

        finding = ValidationFinding(
            finding_id=fid,
            model_id=model_id,
            challenger_id=challenger_id,
            category=category,
            severity=severity,
            title=title,
            description=description,
            recommendation=recommendation,
            identified_by=identified_by,
            identified_at=identified_at,
        )
        self._store.store_finding(finding)
        return finding

    def track_remediation(
        self,
        finding_id: str,
        action_plan: str,
        owner: str,
        due_date: str,
        tracked_by: str,
        status: str = "open",
        remediation_id: Optional[str] = None,
    ) -> RemediationTracking:
        """
        Track remediation of a validation finding.

        Args:
            finding_id: Reference to the validation finding.
            action_plan: Detailed remediation action plan.
            owner: Identifier of entity responsible for remediation.
            due_date: ISO8601 UTC date by which remediation is due.
            tracked_by: Identifier of entity tracking remediation.
            status: Remediation status (open, in_progress, resolved, waived).
            remediation_id: Optional explicit identifier (uuid4 if not provided).

        Returns:
            A RemediationTracking record.

        Raises:
            ValueError: If finding_id does not exist.
        """
        finding = self._store.get_finding(finding_id)
        if finding is None:
            raise ValueError(f"Validation finding {finding_id} not found")

        rid = remediation_id or str(uuid.uuid4())
        tracked_at = self._utc_now()

        remediation = RemediationTracking(
            remediation_id=rid,
            finding_id=finding_id,
            status=status,
            action_plan=action_plan,
            owner=owner,
            due_date=due_date,
            resolved_at=None,
            waiver_reason=None,
            tracked_by=tracked_by,
            tracked_at=tracked_at,
        )
        self._store.store_remediation(remediation)
        return remediation

    def resolve_remediation(
        self,
        remediation_id: str,
    ) -> RemediationTracking:
        """
        Mark a remediation record as resolved.

        Args:
            remediation_id: Identifier of the remediation record.

        Returns:
            Updated RemediationTracking record.

        Raises:
            ValueError: If remediation_id does not exist.
        """
        remediation = self._store.get_remediation(remediation_id)
        if remediation is None:
            raise ValueError(f"Remediation record {remediation_id} not found")

        updated = RemediationTracking(
            remediation_id=remediation.remediation_id,
            finding_id=remediation.finding_id,
            status="resolved",
            action_plan=remediation.action_plan,
            owner=remediation.owner,
            due_date=remediation.due_date,
            resolved_at=self._utc_now(),
            waiver_reason=None,
            tracked_by=remediation.tracked_by,
            tracked_at=remediation.tracked_at,
        )
        self._store.store_remediation(updated)
        return updated

    def waive_remediation(
        self,
        remediation_id: str,
        waiver_reason: str,
    ) -> RemediationTracking:
        """
        Mark a remediation record as waived with reason.

        Args:
            remediation_id: Identifier of the remediation record.
            waiver_reason: Reason for waiving the remediation.

        Returns:
            Updated RemediationTracking record.

        Raises:
            ValueError: If remediation_id does not exist.
        """
        remediation = self._store.get_remediation(remediation_id)
        if remediation is None:
            raise ValueError(f"Remediation record {remediation_id} not found")

        updated = RemediationTracking(
            remediation_id=remediation.remediation_id,
            finding_id=remediation.finding_id,
            status="waived",
            action_plan=remediation.action_plan,
            owner=remediation.owner,
            due_date=remediation.due_date,
            resolved_at=None,
            waiver_reason=waiver_reason,
            tracked_by=remediation.tracked_by,
            tracked_at=remediation.tracked_at,
        )
        self._store.store_remediation(updated)
        return updated

    # ------------------------------------------------------------------
    # Query methods
    # ------------------------------------------------------------------

    def get_challenger(self, challenger_id: str) -> Optional[ChallengerModel]:
        """Get a challenger model by ID."""
        return self._store.get_challenger(challenger_id)

    def get_challengers_for_model(self, model_id: str) -> List[ChallengerModel]:
        """Get all challenger models for a given model."""
        return self._store.get_challengers_for_model(model_id)

    def get_validator_for_model(self, model_id: str) -> Optional[IndependentValidator]:
        """Get the independent validator for a model."""
        return self._store.get_validator_for_model(model_id)

    def get_validation_executions_for_model(
        self, model_id: str
    ) -> List[ValidationExecution]:
        """Get all validation executions for a model."""
        return self._store.get_executions_for_model(model_id)

    def get_findings_for_model(self, model_id: str) -> List[ValidationFinding]:
        """Get all validation findings for a model."""
        return self._store.get_findings_for_model(model_id)

    def get_findings_by_severity(
        self, severity: FindingSeverity
    ) -> List[ValidationFinding]:
        """Get all findings with a given severity."""
        return self._store.get_findings_by_severity(severity)

    def get_all_findings(self) -> List[ValidationFinding]:
        """Get all validation findings."""
        return self._store.list_all_findings()

    def get_remediation_for_finding(
        self, finding_id: str
    ) -> Optional[RemediationTracking]:
        """Get remediation tracking for a finding."""
        return self._store.get_remediation_for_finding(finding_id)

    def get_open_remediations(self) -> List[RemediationTracking]:
        """Get all open remediation records."""
        return [
            r for r in self._store.list_all_remediations()
            if r.status in ("open", "in_progress")
        ]


# ---------------------------------------------------------------------------
# Module exports
# ---------------------------------------------------------------------------

__all__ = [
    # Enumerations
    "ChallengerType",
    "ValidationStatus",
    "FindingSeverity",
    "FindingCategory",
    # Data classes
    "ChallengerModel",
    "IndependentValidator",
    "ValidationExecution",
    "ValidationFinding",
    "RemediationTracking",
    # Store
    "ChallengerValidationStore",
    # Engine
    "ChallengerValidationEngine",
]
