"""
WQ-UNI-084 — Critical Infrastructure & NIS2 Alignment Engine.

Ensures system alignment with NIS2 (Network and Information Security Directive 2)
and the Critical Entities Resilience (CER) Directive.

Design:
    - CriticalInfrastructureClass: NIS2 Art. 3 entity tier classification
      (ESSENTIAL / IMPORTANT / OUT_OF_SCOPE).
    - ResilienceRequirement: a named, mandatory-or-optional resilience obligation
      with explicit validation status. Unvalidated mandatory requirements are a
      failure state — execution does not proceed.
    - CriticalInfrastructureClassification: frozen record binding a system_id to
      its classification tier, basis, and timestamp. Absent classification is a
      failure state.
    - NIS2AlignmentReport: full evidence record emitted on successful evaluation —
      classification, resilience validation results, applicable framework IDs,
      operational continuity status, jurisdiction conflicts (if any), and
      generated_at timestamp.
    - NIS2AlignmentEngine: stateless engine with a single evaluate() method that
      enforces the five-step evaluation sequence below.

Evaluation sequence (all steps mandatory, no skipping):
    1. Classification — system must carry an explicit CriticalInfrastructureClass.
       OUT_OF_SCOPE systems raise NIS2ClassificationError.
    2. Resilience validation — every mandatory ResilienceRequirement must be
       validated. Any unvalidated mandatory requirement raises
       NIS2ResilienceValidationError. Execution does not proceed past this gate.
    3. Jurisdiction conflict resolution — uses JurisdictionConflictEngine for
       the NIS2 framework scope. Conflicts are recorded; most-restrictive-wins.
    4. Operational continuity — SLATier.UNAVAILABLE blocks NIS2 compliance
       assertion; system must be at FULL or DEGRADED to proceed.
    5. Report emission — NIS2AlignmentReport with full evidence record.

Admissibility rules (from ticket spec):
    - All outputs strictly derived from validated inputs.
    - All critical system classifications must be explicit — never inferred.
    - No implicit resilience assumptions allowed.
    - Missing resilience validation results in failure state.
    - All outputs deterministic and reproducible.
    - Operational continuity must be validated.
    - Schema compliance enforced.
    - No downstream dependency on unvalidated resilience state.

Dependencies:
    - WQ-UNI-031: runtime/availability/sla.py (SLATier, SystemStatus)
    - WQ-UNI-057: runtime/compliance/jurisdiction_conflict_engine.py
      (JurisdictionConflictEngine, JurisdictionConflict)
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

from src.protocols.runtime.compliance.compliance_schema import ComplianceLevel
from src.protocols.runtime.compliance.jurisdiction_compliance import JurisdictionComplianceState
from src.protocols.runtime.compliance.jurisdiction_conflict_engine import (
    JurisdictionConflict,
    JurisdictionConflictEngine,
)
from src.protocols.runtime.availability.sla import SLATier, SystemStatus
from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine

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
# Error types
# ---------------------------------------------------------------------------


class NIS2ClassificationError(ValueError):
    """
    Raised when a system cannot be evaluated under NIS2.

    Triggers:
        - system_id is absent or empty.
        - classification is None (system has not been explicitly classified).
        - classification is OUT_OF_SCOPE (NIS2 does not apply).

    Missing classification is always a failure state — never inferred or
    defaulted.
    """


class NIS2ResilienceValidationError(ValueError):
    """
    Raised when one or more mandatory resilience requirements are unvalidated.

    Carries:
        unvalidated_requirements: list of ResilienceRequirement names that
            were not validated. Execution does not proceed when this is raised.

    This is a hard gate — no NIS2AlignmentReport is emitted while unvalidated
    mandatory requirements exist.
    """

    def __init__(
        self,
        message: str,
        unvalidated_requirements: List[str],
    ) -> None:
        super().__init__(message)
        self.unvalidated_requirements = unvalidated_requirements


class NIS2OperationalContinuityError(ValueError):
    """
    Raised when the system's operational continuity state blocks NIS2 compliance
    assertion.

    Triggers:
        - system_status.tier == SLATier.UNAVAILABLE

    A system in UNAVAILABLE tier cannot assert NIS2 compliance — the operational
    continuity requirement of the CER Directive cannot be met.
    """


# ---------------------------------------------------------------------------
# NIS2 entity classification (Art. 3)
# ---------------------------------------------------------------------------


class CriticalInfrastructureClass(str, enum.Enum):
    """
    NIS2 Directive Article 3 entity tier classification.

    ESSENTIAL   — Entities in sectors listed in Annex I (energy, transport,
                  banking, financial market infrastructure, health, drinking
                  water, wastewater, digital infrastructure, ICT service
                  management, public administration, space).
    IMPORTANT   — Entities in sectors listed in Annex II (postal and courier
                  services, waste management, manufacture of certain critical
                  products, food, digital providers, research).
    OUT_OF_SCOPE — Entity does not fall within any NIS2-covered sector. NIS2
                   obligations do not apply; evaluation is halted.
    """

    ESSENTIAL = "essential"
    IMPORTANT = "important"
    OUT_OF_SCOPE = "out_of_scope"


# ---------------------------------------------------------------------------
# Resilience requirement types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ResilienceRequirement:
    """
    A named NIS2 / CER resilience obligation with explicit validation status.

    Fields:
        requirement_id:  Stable identifier (e.g. "nis2_risk_management").
        name:            Human-readable obligation name.
        mandatory:       True = must be validated before evaluation proceeds.
                         False = optional; recorded but does not block.
        validated:       True = the caller has confirmed this requirement is
                         satisfied with evidence. False = not yet confirmed.
        evidence_ref:    Optional reference to validation evidence (e.g. a
                         trace ID, document ID, or audit log reference).
        validated_at:    ISO8601 UTC timestamp of validation, or None if not
                         yet validated.
    """

    requirement_id: str
    name: str
    mandatory: bool
    validated: bool
    evidence_ref: Optional[str] = None
    validated_at: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "requirement_id": self.requirement_id,
            "name": self.name,
            "mandatory": self.mandatory,
            "validated": self.validated,
            "evidence_ref": self.evidence_ref,
            "validated_at": self.validated_at,
        }


# ---------------------------------------------------------------------------
# Classification record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CriticalInfrastructureClassification:
    """
    Explicit classification of a system under NIS2 / CER.

    All fields required — absent classification is a failure state.

    Fields:
        system_id:            Unique identifier for the system under evaluation.
        infrastructure_class: CriticalInfrastructureClass (ESSENTIAL / IMPORTANT
                              / OUT_OF_SCOPE).
        classification_basis: Human-readable justification referencing the
                              specific Annex I / II sector or exclusion basis.
        classified_at:        ISO8601 UTC timestamp when classification was made.
        classifier_ref:       Optional reference to the classifier agent or
                              process that produced this classification.
    """

    system_id: str
    infrastructure_class: CriticalInfrastructureClass
    classification_basis: str
    classified_at: str
    classifier_ref: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "infrastructure_class": self.infrastructure_class.value,
            "classification_basis": self.classification_basis,
            "classified_at": self.classified_at,
            "classifier_ref": self.classifier_ref,
        }


# ---------------------------------------------------------------------------
# Alignment report
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NIS2AlignmentReport:
    """
    Full NIS2 / CER alignment evidence record for a single system evaluation.

    Emitted only when all mandatory gates pass. Carries the full evidence
    set required by the ticket spec.

    Fields:
        system_id:                   System under evaluation.
        classification:              Explicit CriticalInfrastructureClassification.
        resilience_requirements:     All resilience requirements, validated and
                                     optional, with evidence refs.
        applicable_framework_ids:    Framework IDs applicable to this system
                                     (for downstream posture_engine integration).
        jurisdiction_conflicts:      List of detected/resolved jurisdiction
                                     conflicts (may be empty).
        operational_continuity_tier: SLATier at time of evaluation.
        nis2_compliance_assertable:  True only when all gates pass and the system
                                     is ESSENTIAL or IMPORTANT with all mandatory
                                     requirements validated and tier != UNAVAILABLE.
        generated_at:                ISO8601 UTC timestamp of report generation.
        evaluation_notes:            List of human-readable notes appended during
                                     evaluation (degraded mode warnings, etc.).
    """

    system_id: str
    classification: CriticalInfrastructureClassification
    resilience_requirements: tuple  # tuple[ResilienceRequirement, ...]
    applicable_framework_ids: tuple  # tuple[str, ...]
    jurisdiction_conflicts: tuple   # tuple[JurisdictionConflict, ...]
    operational_continuity_tier: SLATier
    nis2_compliance_assertable: bool
    generated_at: str
    evaluation_notes: tuple = field(default_factory=tuple)  # tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "classification": self.classification.to_dict(),
            "resilience_requirements": [r.to_dict() for r in self.resilience_requirements],
            "applicable_framework_ids": list(self.applicable_framework_ids),
            "jurisdiction_conflicts": [c.to_dict() for c in self.jurisdiction_conflicts],
            "operational_continuity_tier": self.operational_continuity_tier.value,
            "nis2_compliance_assertable": self.nis2_compliance_assertable,
            "generated_at": self.generated_at,
            "evaluation_notes": list(self.evaluation_notes),
        }


# ---------------------------------------------------------------------------
# NIS2 Alignment Engine
# ---------------------------------------------------------------------------


class NIS2AlignmentEngine:
    """
    Stateless engine for NIS2 / CER compliance alignment evaluation.

    Enforces five mandatory gates in sequence. No gate may be skipped.
    Raises a specific error type at each gate on failure — never silently
    passes or infers a compliant state from incomplete inputs.

    Usage:
        engine = NIS2AlignmentEngine()
        report = engine.evaluate(
            classification=classification,
            resilience_requirements=requirements,
            jurisdiction_states=states,
            system_status=system_status,
            applicable_framework_ids=["NIS2", "CER"],
        )
        # report.nis2_compliance_assertable is True if all gates passed.

    Thread safety:
        Stateless — safe for concurrent use without locking.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._conflict_engine = JurisdictionConflictEngine()
        self._control_writer = control_writer
        self._incident_engine = IncidentResponseEngine()

    def _emit_violation(
        self,
        report: NIS2AlignmentReport,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for NIS2 alignment gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-014",
            rule_id="nis2-alignment-gap",
            actor_id=report.system_id,
            violation_type="nis2_alignment_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; NIS2 alignment engine emission",
        )
        trace_id = f"nis2-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate(
        self,
        classification: Optional[CriticalInfrastructureClassification],
        resilience_requirements: List[ResilienceRequirement],
        jurisdiction_states: List[JurisdictionComplianceState],
        system_status: SystemStatus,
        applicable_framework_ids: List[str],
    ) -> NIS2AlignmentReport:
        """
        Evaluate a system against NIS2 / CER alignment requirements.

        Args:
            classification:
                Explicit CriticalInfrastructureClassification for the system.
                Must not be None. Must not be OUT_OF_SCOPE.
                Raises NIS2ClassificationError if absent or out-of-scope.

            resilience_requirements:
                List of ResilienceRequirement records covering all mandatory and
                optional NIS2 / CER resilience obligations for this system.
                Every mandatory requirement must have validated=True.
                Raises NIS2ResilienceValidationError if any mandatory requirement
                is unvalidated.

            jurisdiction_states:
                List of JurisdictionComplianceState records for the NIS2 framework
                scope. Used to detect and resolve cross-jurisdiction conflicts.
                May be empty (no jurisdictions = no conflicts, not an error).

            system_status:
                Current SystemStatus from runtime/availability/sla.py.
                SLATier.UNAVAILABLE blocks NIS2 compliance assertion.
                Raises NIS2OperationalContinuityError if tier is UNAVAILABLE.

            applicable_framework_ids:
                List of framework IDs applicable to this system. Passed through
                to the report for downstream posture_engine integration. Must
                include at minimum the NIS2 framework identifier to be meaningful,
                but the engine does not enforce this — callers are responsible.

        Returns:
            NIS2AlignmentReport with full evidence record, nis2_compliance_assertable
            set to True, and generated_at timestamp.

        Raises:
            NIS2ClassificationError:
                - classification is None.
                - classification.infrastructure_class is OUT_OF_SCOPE.
            NIS2ResilienceValidationError:
                - One or more mandatory requirements have validated=False.
                - Carries unvalidated_requirements list.
            NIS2OperationalContinuityError:
                - system_status.tier is SLATier.UNAVAILABLE.
        """
        evaluation_notes: List[str] = []
        generated_at = datetime.now(timezone.utc).isoformat()

        # ------------------------------------------------------------------
        # Gate 1: Classification — explicit, non-null, non-out-of-scope
        # ------------------------------------------------------------------
        if classification is None:
            raise NIS2ClassificationError(
                "System has no explicit CriticalInfrastructureClassification — "
                "classification is required before NIS2 evaluation can proceed. "
                "Missing classification is a failure state, not inferred as absent."
            )

        if not classification.system_id:
            raise NIS2ClassificationError(
                "CriticalInfrastructureClassification.system_id is empty — "
                "system_id is required for NIS2 evaluation."
            )

        if classification.infrastructure_class is CriticalInfrastructureClass.OUT_OF_SCOPE:
            raise NIS2ClassificationError(
                f"System '{classification.system_id}' is classified as OUT_OF_SCOPE — "
                f"NIS2 and CER obligations do not apply. "
                f"Classification basis: {classification.classification_basis!r}. "
                f"NIS2 evaluation halted."
            )

        # ------------------------------------------------------------------
        # Gate 2: Resilience validation — all mandatory requirements validated
        # ------------------------------------------------------------------
        unvalidated_mandatory = [
            r.name
            for r in resilience_requirements
            if r.mandatory and not r.validated
        ]

        if unvalidated_mandatory:
            raise NIS2ResilienceValidationError(
                f"System '{classification.system_id}' has {len(unvalidated_mandatory)} "
                f"unvalidated mandatory resilience requirement(s): "
                f"{unvalidated_mandatory}. "
                f"Execution does not proceed with unvalidated mandatory requirements — "
                f"this is a failure state, not a warning.",
                unvalidated_requirements=unvalidated_mandatory,
            )

        # Record optional unvalidated requirements as evaluation notes (non-blocking).
        unvalidated_optional = [
            r.name
            for r in resilience_requirements
            if not r.mandatory and not r.validated
        ]
        if unvalidated_optional:
            evaluation_notes.append(
                f"Optional resilience requirements not yet validated: "
                f"{unvalidated_optional}. These are advisory and do not block evaluation."
            )

        # ------------------------------------------------------------------
        # Gate 3: Jurisdiction conflict resolution
        # ------------------------------------------------------------------
        resolved_conflicts: List[JurisdictionConflict] = []

        if jurisdiction_states:
            # Group states by (framework_id, rule_id) pair for per-pair evaluation.
            pair_map: dict = {}
            for state in jurisdiction_states:
                key = (state.framework_id, state.rule_id)
                pair_map.setdefault(key, []).append(state)

            for (framework_id, rule_id), states in pair_map.items():
                conflict = self._conflict_engine.evaluate(states)
                if conflict is not None:
                    resolved_conflicts.append(conflict)
                    evaluation_notes.append(
                        f"Jurisdiction conflict detected for "
                        f"(framework_id={framework_id!r}, rule_id={rule_id!r}): "
                        f"resolved to {conflict.resolved_level.value!r} "
                        f"(most-restrictive-wins)."
                    )

        # Record if any conflict resolved to NON_COMPLIANT.
        non_compliant_conflicts = [
            c for c in resolved_conflicts
            if c.resolved_level == ComplianceLevel.NON_COMPLIANT
        ]
        if non_compliant_conflicts:
            evaluation_notes.append(
                f"{len(non_compliant_conflicts)} jurisdiction conflict(s) resolved to "
                f"NON_COMPLIANT — these must be remediated for full NIS2 compliance."
            )

        # ------------------------------------------------------------------
        # Gate 4: Operational continuity — UNAVAILABLE tier blocks assertion
        # ------------------------------------------------------------------
        if system_status.tier is SLATier.UNAVAILABLE:
            raise NIS2OperationalContinuityError(
                f"System '{classification.system_id}' is in SLATier.UNAVAILABLE — "
                f"operational continuity cannot be asserted under NIS2 / CER. "
                f"Active degraded modes: {system_status.active_degraded_modes}. "
                f"NIS2 compliance assertion is blocked until the system returns to "
                f"FULL or DEGRADED tier."
            )

        if system_status.tier is SLATier.DEGRADED:
            evaluation_notes.append(
                f"System is operating in DEGRADED tier. "
                f"Active degraded modes: "
                f"{[m.value for m in sorted(system_status.active_degraded_modes, key=lambda m: m.value)]}. "
                f"NIS2 compliance assertion proceeds with degraded continuity noted."
            )

        # ------------------------------------------------------------------
        # Gate 5: Report emission — all gates passed
        # ------------------------------------------------------------------
        # nis2_compliance_assertable: True when all mandatory requirements are
        # validated, system is not UNAVAILABLE, and there are no NON_COMPLIANT
        # jurisdiction conflicts.
        nis2_compliance_assertable = len(non_compliant_conflicts) == 0

        report = NIS2AlignmentReport(
            system_id=classification.system_id,
            classification=classification,
            resilience_requirements=tuple(resilience_requirements),
            applicable_framework_ids=tuple(applicable_framework_ids),
            jurisdiction_conflicts=tuple(resolved_conflicts),
            operational_continuity_tier=system_status.tier,
            nis2_compliance_assertable=nis2_compliance_assertable,
            generated_at=generated_at,
            evaluation_notes=tuple(evaluation_notes),
        )

        # Emit control violation when NIS2 compliance is not assertable
        if not nis2_compliance_assertable and self._control_writer:
            self._emit_violation(report, generated_at)

        return report
