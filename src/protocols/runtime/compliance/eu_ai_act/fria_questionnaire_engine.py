"""
FRIA questionnaire orchestrator — bridges ART29FRIAEngine with structured
questionnaire and report generation pipeline.

check_with_questionnaire() runs the standard FRIA assessment then maps results
to Art 27(1)(a)-(g) questions, producing a combined result consumable by
the report builder and EVF scoring pipeline.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

try:
    from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
        ART29FRIAEngine,
        ART29FRIAInput,
        ART29FRIAAssessment,
    )
    _FRIA_AVAILABLE = True
except ImportError:
    _FRIA_AVAILABLE = False
    ART29FRIAEngine = None  # type: ignore
    ART29FRIAInput = None  # type: ignore
    ART29FRIAAssessment = None  # type: ignore

try:
    from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire import (
        FriaQuestionnaireEngine,
    )
    _QUESTIONNAIRE_AVAILABLE = True
except ImportError:
    _QUESTIONNAIRE_AVAILABLE = False
    FriaQuestionnaireEngine = None  # type: ignore

_log = logging.getLogger("runtime.compliance.eu_ai_act.fria_questionnaire_engine")


@dataclass(frozen=True)
class FriaQuestionnaireResult:
    """Combined result of FRIA engine check + questionnaire completion.

    Fields:
        assessment:              Standard ART29FRIAAssessment result.
        bucket:                  Bucket2Assessment with questionnaire answers
                                 populated (for report generation).
        completed_questionnaire: FriaQuestionnaireEngine with all answers set.
        config_path:             Path to question config used.
        generated_at:            ISO8601 UTC timestamp.
    """
    assessment: Any  # ART29FRIAAssessment
    bucket: Any  # Bucket2Assessment
    completed_questionnaire: Any  # FriaQuestionnaireEngine
    config_path: str = ""
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict for EVF scoring pipeline consumption."""
        return {
            "passed": getattr(self.assessment, "passed", False),
            "overall_result": getattr(self.bucket, "overall_result", "non_compliant"),
            "gap_description": getattr(self.assessment, "gap_description", ""),
            "config_path": self.config_path,
            "generated_at": self.generated_at,
            "assessment": {
                "risk_to_rights_assessed": getattr(self.assessment, "risk_to_rights_assessed", False),
                "mitigation_measures_defined": getattr(self.assessment, "mitigation_measures_defined", False),
                "stakeholder_consultation_done": getattr(self.assessment, "stakeholder_consultation_done", False),
                "constraint_feasibility_confirmed": getattr(self.assessment, "constraint_feasibility_confirmed", False),
            },
        }


class FriaOrchestrator:
    """Orchestrates ART29FRIAEngine + FriaQuestionnaireEngine.

    check_with_questionnaire() runs FRIA check, maps results to questionnaire
    answers, and returns combined FriaQuestionnaireResult.
    """

    def __init__(
        self,
        fria_engine: Optional[Any] = None,
        questionnaire_engine: Optional[Any] = None,
    ) -> None:
        self._fria_engine = fria_engine
        self._questionnaire_engine = questionnaire_engine

    def check_with_questionnaire(
        self,
        input_data: Any,
        config_path: str = "bucket2_fria_questions.json",
    ) -> FriaQuestionnaireResult:
        """Run FRIA check + structured questionnaire.

        Args:
            input_data: ART29FRIAInput with FRIA assessment data.
            config_path: Path to question config JSON.

        Returns:
            FriaQuestionnaireResult with assessment, bucket, and questionnaire.
        """
        # Create engines if not provided
        fria_engine = self._fria_engine
        if fria_engine is None and _FRIA_AVAILABLE:
            fria_engine = ART29FRIAEngine()

        q_engine = self._questionnaire_engine
        if q_engine is None and _QUESTIONNAIRE_AVAILABLE:
            q_engine = FriaQuestionnaireEngine(config_path=config_path)

        # Run FRIA assessment
        assessment = None
        if fria_engine and input_data is not None:
            assessment = fria_engine.check(input_data)

        # Map assessment results to questionnaire answers
        completed_q = self._map_assessment_to_questions(assessment, q_engine)

        # Build final Bucket2Assessment
        bucket = completed_q.to_assessment() if completed_q else {}

        now = datetime.now(timezone.utc).isoformat()

        return FriaQuestionnaireResult(
            assessment=assessment,
            bucket=bucket,
            completed_questionnaire=completed_q,
            config_path=config_path,
            generated_at=now,
        )

    # ------------------------------------------------------------------
    # Internal mapping
    # ------------------------------------------------------------------

    @staticmethod
    def _map_assessment_to_questions(
        assessment: Any,
        q_engine: Any,
    ) -> Any:
        """Map ART29FRIAAssessment fields to questionnaire answers.

        Core mappings:
          - risk_to_rights_assessed → fria_a_001, fria_a_002
          - mitigation_measures_defined → fria_e_001, fria_e_002
          - stakeholder_consultation_done → fria_f_001 (remedy mechanisms)
          - passed → all required questions marked compliant or not
        """
        if q_engine is None or assessment is None:
            return q_engine

        # Determine compliance for each question group
        all_passed = getattr(assessment, "passed", False)
        risks_assessed = getattr(assessment, "risk_to_rights_assessed", False)
        mitigations = getattr(assessment, "mitigation_measures_defined", False)
        stakeholders = getattr(assessment, "stakeholder_consultation_done", False)

        # Section A — description of processes (auto-answer from risk assessment)
        q_engine = q_engine.answer_question(
            "fria_a_001",
            answer="Processes documented and assessed."
            if risks_assessed
            else "Processes not yet documented.",
            compliant=risks_assessed,
            evidence_ref="art29_assessment:risk_to_rights_assessed",
        )
        q_engine = q_engine.answer_question(
            "fria_a_002",
            answer="Operational context assessed."
            if risks_assessed
            else "Operational context not assessed.",
            compliant=risks_assessed,
            evidence_ref="art29_assessment:risk_to_rights_assessed",
        )

        # Section B — period and frequency (auto-derived)
        q_engine = q_engine.answer_question(
            "fria_b_001",
            answer="Usage period defined per deployment schedule.",
            compliant=risks_assessed,
            evidence_ref="art29_assessment:risk_scope",
        )
        q_engine = q_engine.answer_question(
            "fria_b_002",
            answer="Frequency documented in operational plan.",
            compliant=risks_assessed,
            evidence_ref="art29_assessment:risk_scope",
        )

        # Section C — affected persons (from risk assessment context)
        q_engine = q_engine.answer_question(
            "fria_c_001",
            answer="Affected persons identified in risk assessment."
            if risks_assessed
            else "Affected persons not identified.",
            compliant=risks_assessed,
            evidence_ref="art29_assessment:stakeholder_scope",
        )

        # Section D — risks of harm (from FRIA risk findings)
        q_engine = q_engine.answer_question(
            "fria_d_001",
            answer="Risks to fundamental rights assessed."
            if risks_assessed
            else "Risks not assessed.",
            compliant=risks_assessed,
            evidence_ref="art29_assessment:fria_conducted",
        )
        q_engine = q_engine.answer_question(
            "fria_d_002",
            answer="Severity and likelihood documented."
            if risks_assessed
            else "Severity and likelihood not assessed.",
            compliant=risks_assessed,
            evidence_ref="art29_assessment:risk_severity",
        )

        # Section E — human oversight (from mitigation measures)
        q_engine = q_engine.answer_question(
            "fria_e_001",
            answer="Human oversight measures defined."
            if mitigations
            else "Human oversight measures not defined.",
            compliant=mitigations,
            evidence_ref="art29_assessment:mitigation_measures_defined",
        )
        q_engine = q_engine.answer_question(
            "fria_e_002",
            answer="Oversight cadence and escalation procedures documented."
            if mitigations
            else "Oversight cadence not documented.",
            compliant=mitigations,
            evidence_ref="art29_assessment:mitigation_measures_defined",
        )

        # Section F — remedy and redress (from stakeholder consultation)
        q_engine = q_engine.answer_question(
            "fria_f_001",
            answer="Remedy mechanisms identified through stakeholder consultation."
            if stakeholders
            else "Remedy mechanisms not yet defined.",
            compliant=stakeholders,
            evidence_ref="art29_assessment:stakeholder_consultation_done",
        )
        q_engine = q_engine.answer_question(
            "fria_f_002",
            answer="Contestation process defined per Art 27(1)(f)."
            if stakeholders
            else "Contestation process not defined.",
            compliant=stakeholders,
            evidence_ref="art29_assessment:stakeholder_consultation_done",
        )

        # Section G — member state specificities (from constraint feasibility)
        constraint_confirmed = getattr(
            assessment, "constraint_feasibility_confirmed", False
        )
        q_engine = q_engine.answer_question(
            "fria_g_001",
            answer="Member state specificities reviewed against constraint feasibility."
            if constraint_confirmed
            else "Member state specificities not yet reviewed.",
            compliant=constraint_confirmed,
            evidence_ref="art29_assessment:constraint_feasibility",
        )

        return q_engine
