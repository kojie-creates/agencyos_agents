"""
WQ-UNI-093 / WQ-UNI-452 — ONC HTI-1 AI/ML DSI Transparency Labeling.

Implements AI/ML Decision Support Intervention (DSI) transparency labeling
as required by ONC HTI-1 (45 CFR Part 170, §170.315(b)(11)). HTI-1 requires
that certified health IT using AI/ML DSIs disclose all 31 source attributes
across 9 defined categories so clinicians can make informed decisions.

WQ-UNI-452 extends coverage from 6 to all 31 required source attributes,
adds the FAVES evaluation framework (Fair/Appropriate/Valid/Effective/Safe),
external validation registry, risk management practice disclosure, and DSI
update history tracking.

Depends on: WQ-UNI-012 (US Health Compliance Layer), WQ-UNI-005 (Decision
Explanation Engine — underlying explainability source).

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All HTI-1 required disclosure fields must be explicitly present and
     non-empty before a DSITransparencyLabel is accepted — missing fields
     are reported via HTI1ComplianceStatus; labels with missing required
     fields are flagged as non-compliant.
  5. All labels carry a label_generated_at ISO8601 UTC timestamp.
  6. UCL control abstraction: callers align DSI labels with UCL controls
     (WQ-UNI-002).
  7. No downstream system may treat a non-compliant DSI label as satisfying
     HTI-1 disclosure requirements.

§170.315(b)(11) Required 31 Source Attributes across 9 Categories:

  Category 1 — Intervention/Developer Information (5 attributes):
    developer, developer_contact, version, release_date, update_frequency

  Category 2 — Funding & Conflict of Interest (3 attributes):
    funding_source, conflicts_of_interest, commercial_interests

  Category 3 — Training Data (4 attributes):
    training_data_description, training_data_dates, training_data_source,
    training_data_demographic_breakdown

  Category 4 — Performance Metrics (4 attributes):
    performance_metrics, performance_metric_dates, disaggregated_performance,
    external_validation_results

  Category 5 — Limitations & Warnings (3 attributes):
    known_limitations, out_of_scope_uses, safety_considerations

  Category 6 — Intended Use & Scope (3 attributes):
    intended_use, target_population, clinical_setting

  Category 7 — FAVES Evaluation (5 attributes):
    faves_fair, faves_appropriate, faves_valid, faves_effective, faves_safe

  Category 8 — Risk Management (2 attributes):
    risk_management_practices, post_deployment_monitoring

  Category 9 — Update History (2 attributes):
    update_history, significant_changes_log

Integration:
  - UCL control abstraction: align DSI label registration with UCL controls
    (WQ-UNI-002).
  - Decision Explanation Engine: dsi_type values correspond to decision types
    defined in WQ-UNI-005.
  - Downstream: ONCHTI1TransparencyEngine registry is available for audit and
    compliance posture evaluation.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, TYPE_CHECKING

# Import control violation writer from WQ-UNI-073
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine


@dataclass
class ComplianceResult:
    """Result of a compliance evaluation."""
    compliant: bool
    reason: str = ""


# ---------------------------------------------------------------------------
# DSI Type Registry
# ---------------------------------------------------------------------------

class DSIType(str, enum.Enum):
    """
    Enumeration of AI/ML Decision Support Intervention types under HTI-1
    §170.315(b)(11).

    EVIDENCE_BASED  — Interventions grounded in clinical evidence/guidelines.
    PREDICTIVE      — Interventions using predictive models (risk scores, etc.).
    WORKFLOW        — Interventions that optimize or direct clinical workflows.
    """
    EVIDENCE_BASED = "evidence_based"
    PREDICTIVE = "predictive"
    WORKFLOW = "workflow"


# ---------------------------------------------------------------------------
# HTI-1 Required 31 Fields across 9 categories
# ---------------------------------------------------------------------------

_HTI1_REQUIRED_FIELDS: tuple[str, ...] = (
    # Category 1 — Intervention/Developer Information
    "developer",
    "developer_contact",
    "version",
    "release_date",
    "update_frequency",
    # Category 2 — Funding & Conflict of Interest
    "funding_source",
    "conflicts_of_interest",
    "commercial_interests",
    # Category 3 — Training Data
    "training_data_description",
    "training_data_dates",
    "training_data_source",
    "training_data_demographic_breakdown",
    # Category 4 — Performance Metrics
    "performance_metrics",
    "performance_metric_dates",
    "disaggregated_performance",
    "external_validation_results",
    # Category 5 — Limitations & Warnings
    "known_limitations",
    "out_of_scope_uses",
    "safety_considerations",
    # Category 6 — Intended Use & Scope
    "intended_use",
    "target_population",
    "clinical_setting",
    # Category 7 — FAVES Evaluation
    "faves_fair",
    "faves_appropriate",
    "faves_valid",
    "faves_effective",
    "faves_safe",
    # Category 8 — Risk Management
    "risk_management_practices",
    "post_deployment_monitoring",
    # Category 9 — Update History
    "update_history",
    "significant_changes_log",
)

assert len(_HTI1_REQUIRED_FIELDS) == 31, "Must have exactly 31 required fields"


# ---------------------------------------------------------------------------
# FAVES Evaluation Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FAVESEvaluation:
    """
    FAVES (Fair, Appropriate, Valid, Effective, Safe) evaluation result for
    a predictive DSI as defined under ONC HTI-1 guidance.

    All five criteria must be non-empty strings to be considered evaluated.

    Fields:
        dsi_id:        The DSI identifier this evaluation applies to.
        fair:          Assessment of fairness and absence of bias.
        appropriate:   Assessment of appropriateness for intended use context.
        valid:         Assessment of technical and clinical validity.
        effective:     Assessment of demonstrated effectiveness.
        safe:          Assessment of patient safety considerations.
        evaluated_at:  ISO8601 UTC timestamp of evaluation.
    """
    dsi_id: str
    fair: str
    appropriate: str
    valid: str
    effective: str
    safe: str
    evaluated_at: str

    def is_complete(self) -> bool:
        """Return True if all five FAVES criteria are non-empty."""
        return all([
            self.fair,
            self.appropriate,
            self.valid,
            self.effective,
            self.safe,
        ])

    def to_dict(self) -> dict:
        return {
            "dsi_id": self.dsi_id,
            "fair": self.fair,
            "appropriate": self.appropriate,
            "valid": self.valid,
            "effective": self.effective,
            "safe": self.safe,
            "evaluated_at": self.evaluated_at,
        }


# ---------------------------------------------------------------------------
# External Validation Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExternalValidationRecord:
    """
    A third-party validation record for a DSI tool.

    Fields:
        record_id:       Unique identifier for this validation record.
        dsi_id:          The DSI this validation covers.
        validator_name:  Name of the validating organization or body.
        validation_date: ISO8601 date of validation.
        validation_type: Type of validation (e.g., "prospective", "retrospective").
        outcome:         Summary of validation outcome.
        report_url:      Optional URL to the validation report.
    """
    record_id: str
    dsi_id: str
    validator_name: str
    validation_date: str
    validation_type: str
    outcome: str
    report_url: str = ""

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "dsi_id": self.dsi_id,
            "validator_name": self.validator_name,
            "validation_date": self.validation_date,
            "validation_type": self.validation_type,
            "outcome": self.outcome,
            "report_url": self.report_url,
        }


# ---------------------------------------------------------------------------
# DSI Update History Entry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DSIUpdateEntry:
    """
    A single version history entry for a deployed predictive DSI.

    Fields:
        entry_id:        Unique identifier for this update entry.
        dsi_id:          The DSI this entry belongs to.
        version:         Version string of this update.
        updated_at:      ISO8601 UTC timestamp of this update.
        change_summary:  Human-readable summary of changes in this version.
        significant:     True if this update constitutes a significant change
                         requiring disclosure under HTI-1.
    """
    entry_id: str
    dsi_id: str
    version: str
    updated_at: str
    change_summary: str
    significant: bool

    def to_dict(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "dsi_id": self.dsi_id,
            "version": self.version,
            "updated_at": self.updated_at,
            "change_summary": self.change_summary,
            "significant": self.significant,
        }


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class DSINotFoundError(KeyError):
    """
    Raised when a requested DSI ID is not found in the registry.

    Attributes:
        dsi_id: The DSI identifier that was not found.
    """

    def __init__(self, dsi_id: str) -> None:
        self.dsi_id = dsi_id
        super().__init__(f"DSI not found in registry: {dsi_id!r}")


class ValidationRecordNotFoundError(KeyError):
    """Raised when a requested external validation record is not found."""

    def __init__(self, record_id: str) -> None:
        self.record_id = record_id
        super().__init__(f"Validation record not found: {record_id!r}")


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DSITransparencyLabel:
    """
    A fully-specified ONC HTI-1 transparency label for an AI/ML DSI.

    Covers all 31 required §170.315(b)(11) source attributes across 9
    categories. Compliance is checked separately via check_compliance().

    Category 1 — Intervention/Developer Information:
        dsi_id, dsi_name, dsi_type, developer, developer_contact,
        version, release_date, update_frequency

    Category 2 — Funding & Conflict of Interest:
        funding_source, conflicts_of_interest, commercial_interests

    Category 3 — Training Data:
        training_data_description, training_data_dates,
        training_data_source, training_data_demographic_breakdown

    Category 4 — Performance Metrics:
        performance_metrics, performance_metric_dates,
        disaggregated_performance, external_validation_results

    Category 5 — Limitations & Warnings:
        known_limitations, out_of_scope_uses, safety_considerations

    Category 6 — Intended Use & Scope:
        intended_use, target_population, clinical_setting

    Category 7 — FAVES Evaluation:
        faves_fair, faves_appropriate, faves_valid,
        faves_effective, faves_safe

    Category 8 — Risk Management:
        risk_management_practices, post_deployment_monitoring

    Category 9 — Update History:
        update_history, significant_changes_log

    Additional metadata:
        label_generated_at — ISO8601 UTC timestamp of label generation
    """
    # Identifiers (not part of the 31 counted attributes)
    dsi_id: str
    dsi_name: str
    dsi_type: DSIType

    # Category 1 — Intervention/Developer Information (5)
    developer: str
    developer_contact: str
    release_date: str
    update_frequency: str

    # Category 2 — Funding & Conflict of Interest (3)
    funding_source: str
    conflicts_of_interest: str
    commercial_interests: str

    # Category 3 — Training Data (4)
    training_data_description: str
    training_data_dates: str
    training_data_source: str
    training_data_demographic_breakdown: str

    # Category 4 — Performance Metrics (4)
    performance_metrics: dict
    performance_metric_dates: str
    disaggregated_performance: dict
    external_validation_results: str

    # Category 5 — Limitations & Warnings (3)
    known_limitations: list
    out_of_scope_uses: list
    safety_considerations: str

    # Category 6 — Intended Use & Scope (3)
    intended_use: str
    target_population: str
    clinical_setting: str

    # Category 7 — FAVES Evaluation (5)
    faves_fair: str
    faves_appropriate: str
    faves_valid: str
    faves_effective: str
    faves_safe: str

    # Category 8 — Risk Management (2)
    risk_management_practices: str
    post_deployment_monitoring: str

    # Category 9 — Update History (2)
    update_history: list
    significant_changes_log: str

    # Metadata
    version: str
    label_generated_at: str

    def to_dict(self) -> dict:
        return {
            "dsi_id": self.dsi_id,
            "dsi_name": self.dsi_name,
            "dsi_type": self.dsi_type.value,
            # Cat 1
            "developer": self.developer,
            "developer_contact": self.developer_contact,
            "version": self.version,
            "release_date": self.release_date,
            "update_frequency": self.update_frequency,
            # Cat 2
            "funding_source": self.funding_source,
            "conflicts_of_interest": self.conflicts_of_interest,
            "commercial_interests": self.commercial_interests,
            # Cat 3
            "training_data_description": self.training_data_description,
            "training_data_dates": self.training_data_dates,
            "training_data_source": self.training_data_source,
            "training_data_demographic_breakdown": self.training_data_demographic_breakdown,
            # Cat 4
            "performance_metrics": self.performance_metrics,
            "performance_metric_dates": self.performance_metric_dates,
            "disaggregated_performance": self.disaggregated_performance,
            "external_validation_results": self.external_validation_results,
            # Cat 5
            "known_limitations": list(self.known_limitations),
            "out_of_scope_uses": list(self.out_of_scope_uses),
            "safety_considerations": self.safety_considerations,
            # Cat 6
            "intended_use": self.intended_use,
            "target_population": self.target_population,
            "clinical_setting": self.clinical_setting,
            # Cat 7
            "faves_fair": self.faves_fair,
            "faves_appropriate": self.faves_appropriate,
            "faves_valid": self.faves_valid,
            "faves_effective": self.faves_effective,
            "faves_safe": self.faves_safe,
            # Cat 8
            "risk_management_practices": self.risk_management_practices,
            "post_deployment_monitoring": self.post_deployment_monitoring,
            # Cat 9
            "update_history": list(self.update_history),
            "significant_changes_log": self.significant_changes_log,
            # Meta
            "label_generated_at": self.label_generated_at,
        }


@dataclass(frozen=True)
class HTI1ComplianceStatus:
    """
    Immutable compliance status for a DSI against HTI-1 §170.315(b)(11).

    Fields:
        dsi_id:         The DSI identifier this status applies to.
        label_complete: True if all 31 required HTI-1 fields are present and
                        non-empty (including non-empty collections).
        missing_fields: List of field names that are absent or empty/falsy.
                        Empty list when label_complete is True.
        compliant:      True if label_complete is True and no missing fields.
                        Alias for label_complete; provided for clarity.
    """
    dsi_id: str
    label_complete: bool
    missing_fields: list
    compliant: bool

    def to_dict(self) -> dict:
        return {
            "dsi_id": self.dsi_id,
            "label_complete": self.label_complete,
            "missing_fields": list(self.missing_fields),
            "compliant": self.compliant,
        }


# ---------------------------------------------------------------------------
# Compliance checking
# ---------------------------------------------------------------------------

def _check_label_compliance(label: DSITransparencyLabel) -> HTI1ComplianceStatus:
    """
    Evaluate a DSITransparencyLabel against all 31 HTI-1 required fields.

    A field is considered missing if it is falsy (empty string, empty dict,
    empty list, None). All violations are collected — never short-circuited.

    Returns:
        HTI1ComplianceStatus with label_complete/compliant True iff all
        required fields are present and non-empty.
    """
    missing: list[str] = []

    field_values: Dict[str, object] = {
        # Category 1
        "developer": label.developer,
        "developer_contact": label.developer_contact,
        "version": label.version,
        "release_date": label.release_date,
        "update_frequency": label.update_frequency,
        # Category 2
        "funding_source": label.funding_source,
        "conflicts_of_interest": label.conflicts_of_interest,
        "commercial_interests": label.commercial_interests,
        # Category 3
        "training_data_description": label.training_data_description,
        "training_data_dates": label.training_data_dates,
        "training_data_source": label.training_data_source,
        "training_data_demographic_breakdown": label.training_data_demographic_breakdown,
        # Category 4
        "performance_metrics": label.performance_metrics,
        "performance_metric_dates": label.performance_metric_dates,
        "disaggregated_performance": label.disaggregated_performance,
        "external_validation_results": label.external_validation_results,
        # Category 5
        "known_limitations": label.known_limitations,
        "out_of_scope_uses": label.out_of_scope_uses,
        "safety_considerations": label.safety_considerations,
        # Category 6
        "intended_use": label.intended_use,
        "target_population": label.target_population,
        "clinical_setting": label.clinical_setting,
        # Category 7 — FAVES
        "faves_fair": label.faves_fair,
        "faves_appropriate": label.faves_appropriate,
        "faves_valid": label.faves_valid,
        "faves_effective": label.faves_effective,
        "faves_safe": label.faves_safe,
        # Category 8
        "risk_management_practices": label.risk_management_practices,
        "post_deployment_monitoring": label.post_deployment_monitoring,
        # Category 9
        "update_history": label.update_history,
        "significant_changes_log": label.significant_changes_log,
    }

    assert len(field_values) == 31

    for field_name in _HTI1_REQUIRED_FIELDS:
        value = field_values[field_name]
        if not value:
            missing.append(field_name)

    complete = len(missing) == 0
    return HTI1ComplianceStatus(
        dsi_id=label.dsi_id,
        label_complete=complete,
        missing_fields=missing,
        compliant=complete,
    )


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ONCHTI1TransparencyEngine:
    """
    Orchestrates DSI transparency label registration and HTI-1 compliance
    checking per ONC HTI-1 §170.315(b)(11).

    Covers all 31 required source attributes across 9 ONC-defined categories
    plus FAVES evaluation, external validation registry, risk management
    practice disclosure, and DSI update history tracking.

    Responsibilities:
      - register_dsi():              Register a DSITransparencyLabel.
      - get_label():                 Retrieve a label by dsi_id.
      - check_compliance():          Evaluate all 31 HTI-1 fields.
      - list_non_compliant():        Return non-compliant dsi_ids.
      - register_faves():            Register a FAVES evaluation for a DSI.
      - get_faves():                 Retrieve FAVES evaluation by dsi_id.
      - add_validation_record():     Add an external validation record.
      - get_validation_records():    List all validation records for a DSI.
      - add_update_entry():          Add a DSI version history entry.
      - get_update_history():        List all update history for a DSI.
      - evaluate():                  Single-call ComplianceResult facade.

    All operations are thread-safe. All registries are in-memory only.

    UCL control traceability:
      Callers should align DSI label registration with UCL controls (WQ-UNI-002).
      Decision types in DSIType correspond to WQ-UNI-005 decision explanation
      types.
    """

    FRAMEWORK_ID = "ONC-HTI1-DSI"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._registry: Dict[str, DSITransparencyLabel] = {}
        self._faves_registry: Dict[str, FAVESEvaluation] = {}
        self._validation_records: Dict[str, List[ExternalValidationRecord]] = {}
        self._update_history: Dict[str, List[DSIUpdateEntry]] = {}
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Write a control violation record for HTI-1 transparency violations."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return
        record = ControlViolationRecord(
            control_id="ONC-HTI1-DSI",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="hti1_transparency_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "HTI-1 DSI transparency engine emission"
            ),
        )
        trace_id = f"hti1-dsi-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)

    # ------------------------------------------------------------------
    # DSI Label Registry
    # ------------------------------------------------------------------

    def register_dsi(self, label: DSITransparencyLabel) -> str:
        """
        Register a DSI transparency label in the engine registry.

        If a label with the same dsi_id already exists it is overwritten
        (re-registration is permitted for version updates).

        Args:
            label: A fully-constructed DSITransparencyLabel.

        Returns:
            The dsi_id of the registered label.
        """
        with self._lock:
            self._registry[label.dsi_id] = label
        return label.dsi_id

    def get_label(self, dsi_id: str) -> DSITransparencyLabel:
        """
        Retrieve a registered DSI transparency label by dsi_id.

        Raises:
            DSINotFoundError: If no label is registered under dsi_id.
        """
        with self._lock:
            label = self._registry.get(dsi_id)
        if label is None:
            raise DSINotFoundError(dsi_id)
        return label

    def check_compliance(self, dsi_id: str) -> HTI1ComplianceStatus:
        """
        Evaluate a registered DSI against all 31 HTI-1 §170.315(b)(11) fields.

        Raises:
            DSINotFoundError: If no label is registered under dsi_id.
        """
        try:
            label = self.get_label(dsi_id)
            return _check_label_compliance(label)
        except DSINotFoundError:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._write_control_violation(
                rule_id="hti1-dsi-not-found",
                actor_id=dsi_id,
                detected_at=detected_at,
            )
            raise

    def list_non_compliant(self) -> List[str]:
        """
        Return the list of dsi_ids whose labels are not HTI-1 compliant.

        Returns:
            List of dsi_id strings for non-compliant DSIs. Empty list if all
            registered DSIs are compliant (or registry is empty).
        """
        with self._lock:
            labels = list(self._registry.values())

        non_compliant: List[str] = []
        for label in labels:
            status = _check_label_compliance(label)
            if not status.compliant:
                non_compliant.append(label.dsi_id)
        return non_compliant

    # ------------------------------------------------------------------
    # FAVES Evaluation
    # ------------------------------------------------------------------

    def register_faves(self, evaluation: FAVESEvaluation) -> str:
        """
        Register a FAVES evaluation for a DSI.

        Args:
            evaluation: A FAVESEvaluation with all five criteria populated.

        Returns:
            The dsi_id the evaluation was registered against.
        """
        with self._lock:
            self._faves_registry[evaluation.dsi_id] = evaluation
        return evaluation.dsi_id

    def get_faves(self, dsi_id: str) -> Optional[FAVESEvaluation]:
        """
        Retrieve the FAVES evaluation for a DSI, or None if not registered.
        """
        with self._lock:
            return self._faves_registry.get(dsi_id)

    # ------------------------------------------------------------------
    # External Validation Registry
    # ------------------------------------------------------------------

    def add_validation_record(self, record: ExternalValidationRecord) -> str:
        """
        Add an external validation record to the registry.

        Args:
            record: An ExternalValidationRecord for a specific DSI.

        Returns:
            The record_id of the added record.
        """
        with self._lock:
            if record.dsi_id not in self._validation_records:
                self._validation_records[record.dsi_id] = []
            self._validation_records[record.dsi_id].append(record)
        return record.record_id

    def get_validation_records(self, dsi_id: str) -> List[ExternalValidationRecord]:
        """
        Retrieve all external validation records for a DSI.

        Returns:
            List of ExternalValidationRecord. Empty list if none registered.
        """
        with self._lock:
            return list(self._validation_records.get(dsi_id, []))

    # ------------------------------------------------------------------
    # DSI Update History
    # ------------------------------------------------------------------

    def add_update_entry(self, entry: DSIUpdateEntry) -> str:
        """
        Add a version history entry for a DSI.

        Args:
            entry: A DSIUpdateEntry tracking one version change.

        Returns:
            The entry_id of the added entry.
        """
        with self._lock:
            if entry.dsi_id not in self._update_history:
                self._update_history[entry.dsi_id] = []
            self._update_history[entry.dsi_id].append(entry)
        return entry.entry_id

    def get_update_history(self, dsi_id: str) -> List[DSIUpdateEntry]:
        """
        Retrieve all update history entries for a DSI.

        Returns:
            List of DSIUpdateEntry ordered by insertion. Empty list if none.
        """
        with self._lock:
            return list(self._update_history.get(dsi_id, []))

    # ------------------------------------------------------------------
    # ComplianceResult facade (for regulatory_surface_factory wiring)
    # ------------------------------------------------------------------

    def evaluate(self, dsi_id: str) -> ComplianceResult:
        """
        Single-call compliance facade returning a ComplianceResult.

        Args:
            dsi_id: The DSI identifier to evaluate.

        Returns:
            ComplianceResult(compliant=True, reason="") if all 31 fields
            are present and non-empty for the registered label.
            ComplianceResult(compliant=False, reason=<missing fields>) if
            any required field is absent or empty.
            ComplianceResult(compliant=False, reason="dsi_id not found") if
            the dsi_id is not registered.
        """
        try:
            status = self.check_compliance(dsi_id)
        except DSINotFoundError:
            return ComplianceResult(
                compliant=False,
                reason=f"dsi_id not found: {dsi_id!r}",
            )
        if status.compliant:
            return ComplianceResult(compliant=True, reason="")
        return ComplianceResult(
            compliant=False,
            reason=f"missing fields: {', '.join(status.missing_fields)}",
        )
