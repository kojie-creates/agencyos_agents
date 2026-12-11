"""
WQ-UNI-3181 — EU AI Act Article 29 Fundamental Rights Impact Assessment (FRIA) engine.

Implements EU AI Act Article 29 FRIA obligation. Deployers of high-risk AI systems
must conduct a fundamental rights impact assessment prior to deployment. The
assessment must evaluate risks to fundamental rights, define mitigation measures,
and consult relevant stakeholders.

Article 29 requires that deployers assess the impact of high-risk AI system use
on fundamental rights, document the assessment, and implement mitigation measures.
Violations are emitted as eu_ai_act_art29_fria_violation.

This engine integrates with InfrastructureEvidenceRecord to verify that FRIA
constraints are enforceable at the infrastructure level.

WQ-UNI-3181 design reference: team/handoffs/WQ-UNI-3181_architect_design.md
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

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

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

# Lazy import for InfrastructureEvidenceRecord — avoids circular imports and
# allows the engine to function without the EVF dependency installed.
try:
    from src.protocols.runtime.evf.infra_evidence_record import ConstraintFeasibility
    _INFRA_AVAILABLE = True
except ImportError:
    ConstraintFeasibility = None  # type: ignore
    _INFRA_AVAILABLE = False


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FRIAConstraintRecord:
    """
    Immutable record mapping a single constraint feasibility entry from an
    InfrastructureEvidenceRecord to the FRIA assessment context.

    Fields:
        constraint_id:         Identifier of the constraint from the evidence record.
        required_control:      The control type required (e.g. "block_execution",
                               "require_human_review").
        enforceability:        Enforceability status ("enforceable",
                               "partially_enforceable", "not_enforceable", "unknown").
        severity_if_unmet:     Severity level if the constraint is not met
                               ("low", "medium", "high", "critical").
        gap_description:       Optional description of the gap in enforceability.
        required_remediation:  Optional remediation required to close the gap.
    """
    constraint_id: str
    required_control: str
    enforceability: str
    severity_if_unmet: str
    gap_description: str | None
    required_remediation: str | None


@dataclass(frozen=True)
class ART29FRIAInput:
    """
    Immutable input record for a Fundamental Rights Impact Assessment
    under EU AI Act Art. 29.

    Fields:
        system_id:                    Identifier of the AI system being assessed.
        risk_to_rights_assessed:      Whether a FRIA has been conducted assessing
                                      risks to fundamental rights.
        mitigation_measures_defined:  Whether mitigation measures have been defined.
        stakeholder_consultation_done: Whether relevant stakeholders were consulted.
        evidence_record:              Optional InfrastructureEvidenceRecord used to
                                      verify constraint enforceability. May be None.
    """
    system_id: str
    risk_to_rights_assessed: bool
    mitigation_measures_defined: bool
    stakeholder_consultation_done: bool
    evidence_record: Any | None


@dataclass(frozen=True)
class ART29FRIAAssessment:
    """
    Immutable record of a Fundamental Rights Impact Assessment under EU AI Act Art. 29.

    Fields:
        passed:                          True if all FRIA obligations are met and
                                         constraint feasibility is confirmed.
        risk_to_rights_assessed:         Whether FRIA was conducted.
        mitigation_measures_defined:    Whether mitigation measures exist.
        stakeholder_consultation_done:   Whether stakeholders were consulted.
        constraint_feasibility_confirmed: True if evidence record confirms all
                                          constraints are enforceable (or no
                                          evidence record was provided).
        constraint_records:              Tuple of FRIAConstraintRecord entries
                                         derived from the evidence record.
        gap_description:                 Human-readable description of any gaps.
        detected_at:                     ISO8601 UTC timestamp of detection.
    """
    passed: bool
    risk_to_rights_assessed: bool
    mitigation_measures_defined: bool
    stakeholder_consultation_done: bool
    constraint_feasibility_confirmed: bool
    constraint_records: tuple[FRIAConstraintRecord, ...]
    gap_description: str
    detected_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class ART29FRIAEngine:
    """
    Assesses Fundamental Rights Impact Assessment compliance under EU AI Act Art. 29.

    Responsibilities:
      - check(): Evaluate whether FRIA obligations are met for a given system.
        Returns an ART29FRIAAssessment. Emits a ControlViolationRecord if any
        obligation is not met.

    Thread-safe. All state is held in the instance; no external persistence.

    WQ-UNI-3181 design reference: team/handoffs/WQ-UNI-3181_architect_design.md
    """

    FRAMEWORK_ID = "EU-AI-ACT"
    CONTROL_ID = "UCL-027"  # Art. 29 FRIA control

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        system_id: str,
        gap_description: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 29 FRIA gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="eu_ai_act_art29",
            actor_id=system_id,
            violation_type="eu_ai_act_art29_fria_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-29 engine emission",
        )
        trace_id = f"art29-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def _extract_constraint_records(
        self,
        evidence_record: Any,
    ) -> tuple[list[FRIAConstraintRecord], bool]:
        """
        Extract FRIAConstraintRecord entries from an InfrastructureEvidenceRecord.

        Maps each ConstraintFeasibility entry to a FRIAConstraintRecord. Returns
        the list of records and whether all constraints are confirmed enforceable
        (enforceability is not "not_enforceable").

        Args:
            evidence_record: An InfrastructureEvidenceRecord instance or None.

        Returns:
            A tuple of (constraint_records, all_enforceable).
        """
        constraint_records: list[FRIAConstraintRecord] = []
        all_enforceable = True

        if evidence_record is None:
            return constraint_records, False

        # Check if evidence_record has constraint_feasibility attribute
        constraint_feasibility_list = getattr(
            evidence_record, "constraint_feasibility", None
        )
        if constraint_feasibility_list is None:
            return constraint_records, False

        for cf in constraint_feasibility_list:
            record = FRIAConstraintRecord(
                constraint_id=cf.constraint_id,
                required_control=str(cf.required_control),
                enforceability=str(cf.enforceability),
                severity_if_unmet=str(cf.severity_if_unmet),
                gap_description=cf.gap_description,
                required_remediation=cf.required_remediation,
            )
            constraint_records.append(record)

            # Any constraint that is "not_enforceable" means feasibility is not confirmed
            if str(cf.enforceability) == "not_enforceable":
                all_enforceable = False

        return constraint_records, all_enforceable

    def check_with_questionnaire(
        self,
        input_data: "ART29FRIAInput",
        config_path: str = "bucket2_fria_questions.json",
    ) -> tuple[Any, Any]:
        """Run FRIA check + produce structured Bucket2Assessment.

        Thin delegator to FriaOrchestrator. Returns (assessment, bucket_assessment).

        Args:
            input_data: ART29FRIAInput for the FRIA assessment.
            config_path: Path to Art 27 question config JSON.

        Returns:
            Tuple of (ART29FRIAAssessment, Bucket2Assessment).
        """
        try:
            from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire_engine import (
                FriaOrchestrator,
            )
            from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire import (
                FriaQuestionnaireEngine,
            )

            q_engine = FriaQuestionnaireEngine(config_path=config_path)
            orchestrator = FriaOrchestrator(
                fria_engine=self,
                questionnaire_engine=q_engine,
            )
            result = orchestrator.check_with_questionnaire(input_data, config_path=config_path)
            return result.assessment, result.bucket
        except ImportError:
            _log.warning("FriaQuestionnaireEngine not available — running check() without questionnaire")
            return self.check(input_data), {}

    def check(self, input_data: ART29FRIAInput) -> ART29FRIAAssessment:
        """
        Evaluate FRIA compliance for the given input data.

        Returns an ART29FRIAAssessment. If any FRIA obligation is not met, emits a
        ControlViolationRecord and returns an assessment with passed=False.

        Assessment logic:
          1. Check risk_to_rights_assessed — FRIA must be conducted.
          2. Check mitigation_measures_defined — mitigation measures must exist.
          3. Check stakeholder_consultation_done — stakeholders must be consulted.
          4. If evidence_record is provided, extract constraint_feasibility and
             map each ConstraintFeasibility to a FRIAConstraintRecord.
             constraint_feasibility_confirmed = all enforceability != "not_enforceable".
             If no evidence_record is provided, constraint_feasibility_confirmed = False.

        Args:
            input_data: An ART29FRIAInput containing system ID, FRIA status,
                        mitigation status, stakeholder consultation status, and
                        optional evidence record.

        Returns:
            An ART29FRIAAssessment with passed=True if all obligations are met;
            passed=False otherwise.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        # Extract constraint records from evidence record if provided
        constraint_records, all_enforceable = self._extract_constraint_records(
            input_data.evidence_record
        )

        # When no evidence record is provided, constraint_feasibility_confirmed is False
        constraint_feasibility_confirmed = (
            all_enforceable if input_data.evidence_record is not None else False
        )

        # Assess each FRIA obligation
        risk_assessed = input_data.risk_to_rights_assessed
        mitigations_defined = input_data.mitigation_measures_defined
        stakeholders_consulted = input_data.stakeholder_consultation_done

        passed = (
            risk_assessed
            and mitigations_defined
            and stakeholders_consulted
            and constraint_feasibility_confirmed
        )

        # Build gap description
        gap_parts: list[str] = []
        if not risk_assessed:
            gap_parts.append("risk_to_rights_not_assessed")
        if not mitigations_defined:
            gap_parts.append("mitigation_measures_not_defined")
        if not stakeholders_consulted:
            gap_parts.append("stakeholder_consultation_not_done")
        if not constraint_feasibility_confirmed:
            if input_data.evidence_record is not None:
                gap_parts.append("constraint_feasibility_not_confirmed")
            else:
                gap_parts.append("no_evidence_record_provided")

        # Add specific constraint gaps
        for cr in constraint_records:
            if cr.enforceability == "not_enforceable" and cr.gap_description:
                gap_parts.append(f"constraint_{cr.constraint_id}: {cr.gap_description}")

        gap_description = "; ".join(gap_parts) if gap_parts else ""

        if not passed and self._control_writer:
            self._emit_violation(
                system_id=input_data.system_id,
                gap_description=gap_description,
                detected_at=detected_at,
            )

        return ART29FRIAAssessment(
            passed=passed,
            risk_to_rights_assessed=risk_assessed,
            mitigation_measures_defined=mitigations_defined,
            stakeholder_consultation_done=stakeholders_consulted,
            constraint_feasibility_confirmed=constraint_feasibility_confirmed,
            constraint_records=tuple(constraint_records),
            gap_description=gap_description,
            detected_at=detected_at,
        )
