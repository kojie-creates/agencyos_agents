"""
WQ-UNI-104 — ISO 42001 Annex A Control A.8.4 AI System Lifecycle Documentation.

Produces a governance documentation artifact mapping all AI system lifecycle
phases to controlling UCL controls, satisfying ISO 42001 A.8.4 requirements.

Depends on:
  - WQ-UNI-014 (Global Standards Mapping)
  - WQ-UNI-002 (Unified Control Layer)
  - WQ-UNI-004 (Model Inventory — in-scope model references)
  - WQ-UNI-046 (Lifecycle Coverage Engine — LifecycleStage closed taxonomy)

ISO 42001 A.8.4 Coverage:
  All five lifecycle phases documented with controlling UCL control IDs:
    1. Design          — requirements, risk identification, architecture
    2. Development     — training, testing, validation
    3. Deployment      — release, configuration, integration
    4. Operation       — inference, monitoring, incident response
    5. Decommission    — secure disposal, audit retention

Gap Resolution:
  GAP-014-003 (ISO 42001 A.8.4 partial) — RESOLVED.
  Prior state: UCL controls covered only the operational phase.
  Resolved state: All five phases documented with explicit UCL control mappings,
  including design and development phase coverage assessed and recorded.

Phase-to-LifecycleStage alignment (WQ-UNI-046):
  Design          → LifecycleStage.DESIGN
  Development     → LifecycleStage.TRAINING + LifecycleStage.TESTING
  Deployment      → LifecycleStage.DEPLOYMENT
  Operation       → LifecycleStage.OPERATION + LifecycleStage.MONITORING
  Decommission    → LifecycleStage.DECOMMISSION

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All records carry generated_at ISO8601 UTC timestamp.
  5. UCL control traceability via ucl_control_ids on all phase mappings.
  6. Phase taxonomy is closed — five phases only; no extension without WQ item.
  7. All dataclasses frozen — no mutation after construction.
  8. Each phase must carry at least one UCL control ID — empty mapping is invalid.
  9. GAP-014-003 status is derived from phase coverage, not asserted independently.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

# Import ControlViolationWriter from WQ-UNI-007 (WQ-UNI-176 integration)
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
# LifecyclePhase — Closed taxonomy of ISO 42001 A.8.4 phases
# ---------------------------------------------------------------------------


class LifecyclePhase(str, enum.Enum):
    """
    Closed taxonomy of AI system lifecycle phases per ISO 42001 Annex A, A.8.4.

    Cannot be extended without a new WQ item.

    Values:
        design        — Requirements elicitation, risk identification, architecture.
        development   — Model training, evaluation, testing, validation.
        deployment    — Release, configuration, integration into production.
        operation     — Inference, monitoring, incident response, performance review.
        decommission  — Secure disposal, audit log retention, model retirement.
    """
    design = "design"
    development = "development"
    deployment = "deployment"
    operation = "operation"
    decommission = "decommission"


ALL_PHASES: Tuple[LifecyclePhase, ...] = (
    LifecyclePhase.design,
    LifecyclePhase.development,
    LifecyclePhase.deployment,
    LifecyclePhase.operation,
    LifecyclePhase.decommission,
)


# ---------------------------------------------------------------------------
# UCL Control Registry — Phase-to-UCL mappings
#
# Each entry carries:
#   - ucl_control_ids: controlling UCL IDs (WQ-UNI-002)
#   - description: human-readable coverage rationale
#   - lifecycle_stage_refs: alignment to WQ-UNI-046 LifecycleStage enum values
#
# Operational phase UCL coverage confirmed from existing codebase:
#   UCL-001 — Input Validation Controls (EU AI Act Art.15, WQ-UNI-089)
#   UCL-002 — Authentication and Access Controls (WQ-UNI-089)
#   UCL-014 — Immutable Audit Event Log (log_retention, incident_response)
#   UCL-018 — Adversarial Input Detection (WQ-UNI-089)
#   UCL-ISO42001-AWARENESS-001 — Personnel Awareness (WQ-UNI-103)
#
# Design and development phase UCL coverage assessed and documented here
# as part of GAP-014-003 resolution.
# ---------------------------------------------------------------------------

LIFECYCLE_UCL_REGISTRY: Dict[LifecyclePhase, Dict] = {
    LifecyclePhase.design: {
        "ucl_control_ids": (
            "UCL-ISO42001-RISK-001",       # AI risk identification and assessment (WQ-UNI-102)
            "UCL-ISO42001-AWARENESS-001",  # Personnel competence for AI governance (WQ-UNI-103)
            "UCL-ISO42001-POLICY-001",     # AI system objectives and policy alignment
            "UCL-ISO42001-SCOPE-001",      # System scope and model inventory reference (WQ-UNI-004)
        ),
        "description": (
            "Design phase controls govern requirements elicitation, initial risk "
            "identification (ISO 42001 Clause 6.1), architectural decisions, and "
            "scope definition. AI systems must reference the Model Inventory "
            "(WQ-UNI-004) to enumerate in-scope models. Personnel competence "
            "requirements (WQ-UNI-103) apply from design inception. "
            "Gap GAP-014-003 assessment: design phase UCL coverage was absent; "
            "now resolved via explicit mapping to UCL-ISO42001-RISK-001 and "
            "UCL-ISO42001-SCOPE-001."
        ),
        "lifecycle_stage_refs": ("design",),
        "gap_assessment": "RESOLVED — design phase UCL coverage established (GAP-014-003)",
        "coverage_status": "documented",
    },
    LifecyclePhase.development: {
        "ucl_control_ids": (
            "UCL-ISO42001-RISK-001",       # Risk assessment during model training (WQ-UNI-102)
            "UCL-001",                     # Input validation on training data
            "UCL-ISO42001-BIAS-001",       # Bias evaluation and fairness testing
            "UCL-ISO42001-TESTING-001",    # Model evaluation and validation testing
            "UCL-ISO42001-AWARENESS-001",  # Competence requirements for developers (WQ-UNI-103)
        ),
        "description": (
            "Development phase controls cover model training, bias evaluation, "
            "adversarial testing, and validation. Aligns to LifecycleStage.TRAINING "
            "and LifecycleStage.TESTING (WQ-UNI-046). Input validation controls "
            "(UCL-001) apply to training data pipelines. Risk assessment (WQ-UNI-102) "
            "must be conducted for each model training run. Personnel competence "
            "(WQ-UNI-103) governs who may train and validate AI models. "
            "Gap GAP-014-003 assessment: development phase UCL coverage was absent; "
            "now resolved via explicit mapping."
        ),
        "lifecycle_stage_refs": ("training", "testing"),
        "gap_assessment": "RESOLVED — development phase UCL coverage established (GAP-014-003)",
        "coverage_status": "documented",
    },
    LifecyclePhase.deployment: {
        "ucl_control_ids": (
            "UCL-001",   # Input validation at deployment boundary
            "UCL-002",   # Authentication and access controls for model endpoints
            "UCL-014",   # Immutable audit log — deployment events recorded
            "UCL-ISO42001-CHANGE-001",  # Change management and release controls
        ),
        "description": (
            "Deployment phase controls govern release, configuration, and integration "
            "of AI systems into production environments. Aligns to "
            "LifecycleStage.DEPLOYMENT (WQ-UNI-046). Authentication controls (UCL-002) "
            "restrict model endpoint access. All deployment events are written to the "
            "immutable audit log (UCL-014). Input validation (UCL-001) enforced at "
            "all inference boundaries from first deployment."
        ),
        "lifecycle_stage_refs": ("deployment",),
        "gap_assessment": "CONFIRMED COVERED — operational UCL controls extend to deployment",
        "coverage_status": "documented",
    },
    LifecyclePhase.operation: {
        "ucl_control_ids": (
            "UCL-001",   # Input validation on live inference requests
            "UCL-002",   # Authentication and access controls
            "UCL-014",   # Immutable audit event log (log_retention WQ-UNI-109, incident_response WQ-UNI-110)
            "UCL-018",   # Adversarial input detection (WQ-UNI-089)
            "UCL-ISO42001-AWARENESS-001",   # Ongoing personnel competence (WQ-UNI-103)
            "UCL-ISO42001-RISK-001",        # Continuous risk monitoring (WQ-UNI-102)
            "UCL-ISO42001-MONITORING-001",  # Performance and drift monitoring
        ),
        "description": (
            "Operation phase controls cover live inference, continuous monitoring, "
            "incident response, and performance review. Aligns to "
            "LifecycleStage.OPERATION and LifecycleStage.MONITORING (WQ-UNI-046). "
            "This phase has the broadest existing UCL coverage: input validation "
            "(UCL-001), access controls (UCL-002), adversarial detection (UCL-018), "
            "and immutable audit logging (UCL-014) are all active. Log retention "
            "(WQ-UNI-109) and incident response (WQ-UNI-110) bind to UCL-014. "
            "Gap GAP-014-003 assessment: operational coverage CONFIRMED — no gap."
        ),
        "lifecycle_stage_refs": ("operation", "monitoring"),
        "gap_assessment": "CONFIRMED COVERED — broadest UCL coverage; no gap",
        "coverage_status": "documented",
    },
    LifecyclePhase.decommission: {
        "ucl_control_ids": (
            "UCL-014",                       # Audit log retention through decommission
            "UCL-ISO42001-DISPOSAL-001",     # Secure model and data disposal (WQ-UNI-107 pattern)
            "UCL-ISO42001-RETENTION-001",    # Compliance record retention post-decommission
        ),
        "description": (
            "Decommission phase controls govern secure disposal of AI models and "
            "associated data, retention of compliance records, and retirement of "
            "model entries from the Model Inventory (WQ-UNI-004). Aligns to "
            "LifecycleStage.DECOMMISSION (WQ-UNI-046). The immutable audit log "
            "(UCL-014) must remain accessible post-decommission per log retention "
            "policy (WQ-UNI-109). Secure disposal pattern follows WQ-UNI-107."
        ),
        "lifecycle_stage_refs": ("decommission",),
        "gap_assessment": "CONFIRMED COVERED — decommission UCL controls documented",
        "coverage_status": "documented",
    },
}


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class PhaseDocumentationError(ValueError):
    """Raised when a lifecycle phase mapping is invalid or incomplete."""


class MissingPhaseError(PhaseDocumentationError):
    """Raised when a required lifecycle phase has no UCL mapping."""


class EmptyUCLControlsError(PhaseDocumentationError):
    """Raised when a phase mapping carries no UCL control IDs."""


# ---------------------------------------------------------------------------
# Core Types — Frozen Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PhaseControlMapping:
    """
    UCL control mapping for a single AI lifecycle phase per ISO 42001 A.8.4.

    Fields:
        phase:               LifecyclePhase this mapping applies to.
        ucl_control_ids:     Tuple of UCL control IDs (WQ-UNI-002) governing this phase.
        description:         Human-readable rationale for the control coverage.
        lifecycle_stage_refs: Tuple of LifecycleStage values (WQ-UNI-046) this phase aligns to.
        coverage_status:     Coverage status ('documented', 'partial', 'gap').
        gap_assessment:      Assessment of gap GAP-014-003 for this phase.
    """
    phase: LifecyclePhase
    ucl_control_ids: Tuple[str, ...]
    description: str
    lifecycle_stage_refs: Tuple[str, ...]
    coverage_status: str
    gap_assessment: str

    def __post_init__(self) -> None:
        """Validate that the phase mapping is complete."""
        if not self.ucl_control_ids:
            raise EmptyUCLControlsError(
                f"Phase {self.phase.value!r} has no UCL control IDs — "
                "empty mapping is inadmissible."
            )
        if self.coverage_status not in ("documented", "partial", "gap"):
            raise PhaseDocumentationError(
                f"Invalid coverage_status {self.coverage_status!r} for phase "
                f"{self.phase.value!r}. Must be 'documented', 'partial', or 'gap'."
            )

    def to_dict(self) -> dict:
        return {
            "phase": self.phase.value,
            "ucl_control_ids": list(self.ucl_control_ids),
            "description": self.description,
            "lifecycle_stage_refs": list(self.lifecycle_stage_refs),
            "coverage_status": self.coverage_status,
            "gap_assessment": self.gap_assessment,
        }


@dataclass(frozen=True)
class LifecycleDocumentationRecord:
    """
    ISO 42001 A.8.4 AI system lifecycle documentation record.

    Documents all lifecycle phases with controlling UCL control IDs.
    Produced by LifecycleDocumentationEngine.

    Fields:
        doc_id:              Unique identifier (format: LCD-XXX).
        in_scope_model_ids:  Tuple of model IDs from Model Inventory (WQ-UNI-004).
        phase_mappings:      Tuple of PhaseControlMapping for all five phases.
        all_phases_covered:  True only if all five phases are documented with UCL controls.
        gap_014_003_status:  Resolution status for gap GAP-014-003.
        iso_42001_clause:    ISO 42001 clause reference (always 'A.8.4').
        generated_at:        ISO8601 UTC timestamp of record generation.
    """
    doc_id: str
    in_scope_model_ids: Tuple[str, ...]
    phase_mappings: Tuple[PhaseControlMapping, ...]
    all_phases_covered: bool
    gap_014_003_status: str
    iso_42001_clause: str
    generated_at: str

    def __post_init__(self) -> None:
        """Validate record completeness."""
        if self.iso_42001_clause != "A.8.4":
            raise PhaseDocumentationError(
                f"iso_42001_clause must be 'A.8.4', got {self.iso_42001_clause!r}"
            )
        covered_phases = {m.phase for m in self.phase_mappings}
        all_five = set(ALL_PHASES)
        if covered_phases != all_five:
            missing = all_five - covered_phases
            raise MissingPhaseError(
                f"Record is missing phase mappings for: "
                f"{[p.value for p in missing]}. All five phases are required."
            )

    def get_phase_mapping(self, phase: LifecyclePhase) -> Optional[PhaseControlMapping]:
        """Return the mapping for the given phase, or None."""
        for m in self.phase_mappings:
            if m.phase == phase:
                return m
        return None

    def to_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "in_scope_model_ids": list(self.in_scope_model_ids),
            "phase_mappings": [m.to_dict() for m in self.phase_mappings],
            "all_phases_covered": self.all_phases_covered,
            "gap_014_003_status": self.gap_014_003_status,
            "iso_42001_clause": self.iso_42001_clause,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class LifecycleDocumentationEngine:
    """
    Produces and validates ISO 42001 A.8.4 AI system lifecycle documentation.

    Responsibilities:
      - build_documentation(): Produces a LifecycleDocumentationRecord from
        the LIFECYCLE_UCL_REGISTRY and the provided in-scope model IDs.
      - validate_coverage(): Validates that all five phases are covered with
        UCL control IDs and reports any gaps.
      - get_gap_status(): Returns the resolved/open status of GAP-014-003.

    All operations are deterministic and reproducible with identical inputs.
    All outputs are derived strictly from LIFECYCLE_UCL_REGISTRY and inputs.
    No module-level singletons — constructor injection only.
    """

    def __init__(
        self,
        registry: Optional[Dict[LifecyclePhase, Dict]] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        """
        Initialise the engine.

        Args:
            registry: UCL registry dict mapping LifecyclePhase to control metadata.
                      Defaults to LIFECYCLE_UCL_REGISTRY if not provided.
            control_writer: ControlViolationWriter for violation reporting (WQ-UNI-176).
        """
        self._registry = registry if registry is not None else LIFECYCLE_UCL_REGISTRY
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def build_documentation(
        self,
        doc_id: str,
        in_scope_model_ids: Tuple[str, ...],
        recorded_at: Optional[str] = None,
    ) -> LifecycleDocumentationRecord:
        """
        Build a LifecycleDocumentationRecord for all five lifecycle phases.

        Produces PhaseControlMapping records from the UCL registry for each
        phase and assembles them into a LifecycleDocumentationRecord.

        Args:
            doc_id:              Unique identifier (format: LCD-XXX).
            in_scope_model_ids:  Model IDs from Model Inventory (WQ-UNI-004).
                                 Must be non-empty — the artifact must reference
                                 at least one in-scope model.
            recorded_at:         Optional ISO8601 UTC timestamp (defaults to now).

        Returns:
            LifecycleDocumentationRecord with all five phases documented.

        Raises:
            PhaseDocumentationError: If any phase has no UCL control IDs in registry.
            MissingPhaseError: If the registry is missing any required phase.
            ValueError: If in_scope_model_ids is empty.
        """
        if not in_scope_model_ids:
            self._write_control_violation(
                rule_id="iso42001-lifecycle-empty-model-ids",
                actor_id=doc_id,
                violation_reason="in_scope_model_ids is empty",
            )
            raise ValueError(
                "in_scope_model_ids must be non-empty — the lifecycle documentation "
                "artifact must reference at least one in-scope model from the "
                "Model Inventory (WQ-UNI-004)."
            )
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc).isoformat()

        with self._lock:
            phase_mappings = []
            for phase in ALL_PHASES:
                if phase not in self._registry:
                    self._write_control_violation(
                        rule_id="iso42001-lifecycle-missing-phase",
                        actor_id=doc_id,
                        violation_reason=f"Phase {phase.value!r} not present in UCL registry",
                    )
                    raise MissingPhaseError(
                        f"Phase {phase.value!r} is not present in the UCL registry. "
                        "All five phases are required by ISO 42001 A.8.4."
                    )
                entry = self._registry[phase]
                mapping = PhaseControlMapping(
                    phase=phase,
                    ucl_control_ids=tuple(entry["ucl_control_ids"]),
                    description=entry["description"],
                    lifecycle_stage_refs=tuple(entry["lifecycle_stage_refs"]),
                    coverage_status=entry["coverage_status"],
                    gap_assessment=entry["gap_assessment"],
                )
                phase_mappings.append(mapping)

            all_phases_covered = all(
                m.coverage_status == "documented" for m in phase_mappings
            )
            gap_014_003_status = self._derive_gap_status(phase_mappings)

            return LifecycleDocumentationRecord(
                doc_id=doc_id,
                in_scope_model_ids=in_scope_model_ids,
                phase_mappings=tuple(phase_mappings),
                all_phases_covered=all_phases_covered,
                gap_014_003_status=gap_014_003_status,
                iso_42001_clause="A.8.4",
                generated_at=recorded_at,
            )

    def validate_coverage(
        self, record: LifecycleDocumentationRecord
    ) -> Dict:
        """
        Validate that a LifecycleDocumentationRecord has complete UCL coverage.

        Checks:
          1. All five phases present.
          2. Each phase has at least one UCL control ID.
          3. No phase has coverage_status='gap'.
          4. GAP-014-003 is resolved.

        Args:
            record: The LifecycleDocumentationRecord to validate.

        Returns:
            Validation result dict with keys:
              - valid (bool)
              - phases_covered (list of phase values)
              - phases_with_gaps (list of phase values with coverage_status='gap')
              - ucl_control_count (total UCL control IDs across all phases)
              - gap_014_003_status (str)
              - validated_at (ISO8601 UTC)
        """
        phases_covered = []
        phases_with_gaps = []
        ucl_count = 0
        for mapping in record.phase_mappings:
            phases_covered.append(mapping.phase.value)
            ucl_count += len(mapping.ucl_control_ids)
            if mapping.coverage_status == "gap":
                phases_with_gaps.append(mapping.phase.value)

        valid = (
            len(phases_covered) == 5
            and len(phases_with_gaps) == 0
            and record.all_phases_covered
            and record.gap_014_003_status == "resolved"
        )
        return {
            "valid": valid,
            "phases_covered": phases_covered,
            "phases_with_gaps": phases_with_gaps,
            "ucl_control_count": ucl_count,
            "gap_014_003_status": record.gap_014_003_status,
            "validated_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_gap_status(self, record: LifecycleDocumentationRecord) -> str:
        """
        Return the GAP-014-003 resolution status from the record.

        Args:
            record: The LifecycleDocumentationRecord to inspect.

        Returns:
            'resolved' if design and development phases are documented with
            UCL controls; 'open' otherwise.
        """
        return record.gap_014_003_status

    def _write_control_violation(
        self,
        rule_id: str,
        actor_id: str,
        violation_reason: str,
    ) -> None:
        """
        Write a ControlViolationRecord for ISO 42001 lifecycle documentation violations (WQ-UNI-176).

        Args:
            rule_id: Identifier for the rule that was violated.
            actor_id: Identity of the actor who triggered the violation.
            violation_reason: Human-readable description of the violation.
        """
        if not _CONTROL_VIOLATION_AVAILABLE or self._control_writer is None:
            return

        record = ControlViolationRecord(
            control_id="UCL-011",
            rule_id=rule_id,
            actor_id=actor_id,
            violation_type="iso42001_lifecycle_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ISO 42001 lifecycle engine emission",
        )

        trace_id = f"iso42001-lifecycle-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    @staticmethod
    def _derive_gap_status(
        phase_mappings: List[PhaseControlMapping],
    ) -> str:
        """
        Derive GAP-014-003 status from phase mapping coverage.

        GAP-014-003 is resolved when design and development phases are
        both documented with at least one UCL control ID.

        Returns 'resolved' or 'open' — never inferred.
        """
        design_ok = False
        development_ok = False
        for m in phase_mappings:
            if m.phase == LifecyclePhase.design and m.ucl_control_ids:
                design_ok = True
            if m.phase == LifecyclePhase.development and m.ucl_control_ids:
                development_ok = True
        return "resolved" if (design_ok and development_ok) else "open"
