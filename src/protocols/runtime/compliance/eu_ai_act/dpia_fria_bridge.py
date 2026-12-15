"""
DPIA-FRIA Bridge — maps FRIA questionnaire results to DPIA stage inputs.

Auto-populates DPIA stages from existing FRIA answers so users don't fill
both separately. Pure mapping class, no engine logic.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

try:
    from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire import (
        FriaQuestionnaireEngine,
    )
    from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire_engine import (
        FriaQuestionnaireResult,
    )
    _FRIA_AVAILABLE = True
except ImportError:
    _FRIA_AVAILABLE = False
    FriaQuestionnaireResult = None  # type: ignore[assignment, used-before-def]

try:
    from src.protocols.runtime.compliance.gdpr.art35.schema import (
        DPIAStage,
        MitigationMeasure,
        MitigationVerificationStatus,
        ProcessingDescription,
        Risk,
        RiskAssessment,
        Likelihood,
        Severity,
        RiskLevel,
    )
    _DPIA_AVAILABLE = True
except ImportError:
    _DPIA_AVAILABLE = False
    DPIAStage = None  # type: ignore[assignment, used-before-def]
    MitigationMeasure = None  # type: ignore
    MitigationVerificationStatus = None  # type: ignore
    ProcessingDescription = None  # type: ignore
    Risk = None  # type: ignore
    RiskAssessment = None  # type: ignore
    Likelihood = None  # type: ignore
    Severity = None  # type: ignore
    RiskLevel = None  # type: ignore

_log = logging.getLogger("runtime.compliance.eu_ai_act.dpia_fria_bridge")


class DpiaFriaBridge:
    """Maps FriaQuestionnaireResult to DPIA stage input structures.

    Usage:
        bridge = DpiaFriaBridge()
        dpia_inputs = bridge.map_to_dpia_inputs(fria_result)
        # dpia_inputs[DPIAStage.DESCRIBE_PROCESSING.value] -> ProcessingDescription
        # dpia_inputs[DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY.value] -> dict
        # dpia_inputs[DPIAStage.IDENTIFY_RISKS.value] -> list[Risk]
        # dpia_inputs[DPIAStage.EVALUATE_RISKS.value] -> list[RiskAssessment]
        # dpia_inputs[DPIAStage.DEFINE_MITIGATION.value] -> list[MitigationMeasure]
        # dpia_inputs[DPIAStage.DPO_CONSULTATION.value] -> dict | None
    """

    def __init__(self) -> None:
        """Initialize bridge. Both FRIA and DPIA must be available."""
        if not _FRIA_AVAILABLE:
            _log.warning("FRIA modules not available — bridge will raise on use")
        if not _DPIA_AVAILABLE:
            _log.warning("DPIA modules not available — bridge will raise on use")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def map_to_dpia_inputs(
        self,
        fria_result: Any,
        processing_activity_id: str = "fria_derived",
    ) -> dict[str, Any]:
        """Map FRIA result to DPIA stage input structures.

        Parameters
        ----------
        fria_result:
            FriaQuestionnaireResult instance.
        processing_activity_id:
            Processing activity identifier for DPIA workflow.

        Returns
        -------
        dict[str, Any]
            Dict keyed by DPIAStage value (e.g. ``"describe_processing"``).
            Caller uses values to construct Stage*Input dataclasses for
            DPIAWorkflowEngine.advance().

        Raises
        ------
        TypeError
            If *fria_result* is not a FriaQuestionnaireResult.
        RuntimeError
            If FRIA or DPIA modules are not importable.
        """
        self._check_imports()
        self._validate_result(fria_result)

        answers = self._get_answers(fria_result)
        assessment = getattr(fria_result, "assessment", None)

        stage_inputs: dict[str, Any] = {}

        # Stage 1 — describe_processing
        stage_inputs[DPIAStage.DESCRIBE_PROCESSING.value] = (
            self._build_processing_description(
                answers, processing_activity_id
            )
        )

        # Stage 2 — assess_necessity_proportionality
        stage_inputs[DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY.value] = (
            self._build_necessity_proportionality(assessment, answers)
        )

        # Stage 3 — identify_risks
        stage_inputs[DPIAStage.IDENTIFY_RISKS.value] = (
            self._build_risks(assessment, answers, processing_activity_id)
        )

        # Stage 4 — evaluate_risks
        stage_inputs[DPIAStage.EVALUATE_RISKS.value] = (
            self._build_risk_assessments(assessment, processing_activity_id)
        )

        # Stage 5 — define_mitigation
        stage_inputs[DPIAStage.DEFINE_MITIGATION.value] = (
            self._build_mitigation_measures(assessment, answers, processing_activity_id)
        )

        # Stage 7 — dpo_consultation
        stage_inputs[DPIAStage.DPO_CONSULTATION.value] = (
            self._build_dpo_consultation(assessment, answers)
        )

        return stage_inputs

    @staticmethod
    def register_bucket() -> None:
        """Register DPIA_FRIA matrix bucket if both engines are available."""
        if not _FRIA_AVAILABLE or not _DPIA_AVAILABLE:
            _log.debug("Cannot register DPIA_FRIA bucket — one or both engines unavailable")
            return
        try:
            from src.protocols.runtime.reporting.bucket_registry import default_registry

            registry = default_registry()
            registry.register("DPIA_FRIA", "matrix")
            _log.info("Registered DPIA_FRIA matrix bucket")
        except ImportError:
            _log.debug("Bucket registry not available — skipping DPIA_FRIA registration")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _check_imports() -> None:
        """Raise if FRIA or DPIA modules are not available."""
        if not _FRIA_AVAILABLE:
            raise RuntimeError(
                "FRIA modules not available — cannot map to DPIA inputs"
            )
        if not _DPIA_AVAILABLE:
            raise RuntimeError(
                "DPIA modules not available — cannot map to DPIA inputs"
            )

    @staticmethod
    def _validate_result(fria_result: Any) -> None:
        """Validate that fria_result is a FriaQuestionnaireResult."""
        if not isinstance(fria_result, FriaQuestionnaireResult):
            raise TypeError(
                f"Expected FriaQuestionnaireResult, got {type(fria_result).__name__}"
            )

    @staticmethod
    def _get_answers(
        fria_result: FriaQuestionnaireResult,
    ) -> dict[str, str]:
        """Extract answers as {question_id: answer_text} dict."""
        result: dict[str, str] = {}
        questionnaire: Any = getattr(fria_result, "completed_questionnaire", None)
        if questionnaire is None:
            return result
        answers: tuple[Any, ...] = getattr(questionnaire, "answers", ())
        for ans in answers:
            qid = getattr(ans, "question_id", "")
            answer_text = getattr(ans, "answer", "")
            if qid:
                result[qid] = answer_text
        return result

    @staticmethod
    def _get_answers_by_section(
        answers: dict[str, str],
        section_prefix: str,
    ) -> list[str]:
        """Collect answers matching a question_id section prefix.

        E.g. section_prefix ``"fria_a"`` matches ``"fria_a_001"``.
        """
        return [
            text
            for qid, text in sorted(answers.items())
            if qid.startswith(section_prefix)
        ]

    # ------------------------------------------------------------------
    # Stage mappers
    # ------------------------------------------------------------------

    def _build_processing_description(
        self,
        answers: dict[str, str],
        processing_activity_id: str,
    ) -> ProcessingDescription:
        """Build ProcessingDescription from FRIA answers.

        Mapping:
            fria_a_*  → purpose (Art 27(1)(a) — deployer's processes)
            fria_b_*  → retention_period (period/frequency of use)
            fria_c_*  → data_categories, recipients (categories of persons affected)
        """
        purpose = self._join_answers(self._get_answers_by_section(answers, "fria_a"))
        retention_period = self._join_answers(
            self._get_answers_by_section(answers, "fria_b")
        )
        affected_persons = self._get_answers_by_section(answers, "fria_c")

        data_categories: tuple[str, ...] = (
            tuple(affected_persons) if affected_persons else ("data_subjects",)
        )
        recipients: Optional[tuple[str, ...]] = (
            ("affected_persons_per_fria",) if affected_persons else None
        )

        return ProcessingDescription(
            processing_activity_id=processing_activity_id,
            data_categories=data_categories,
            processing_operations=("automated_decision_making",),
            purpose=purpose or "High-risk AI system deployment (per FRIA)",
            retention_period=retention_period or "Not specified in FRIA",
            recipients=recipients,
            cross_border_transfer=False,
        )

    def _build_necessity_proportionality(
        self,
        assessment: Any,
        answers: dict[str, str],
    ) -> dict[str, str]:
        """Build necessity/proportionality input dict.

        Returns dict with ``justification`` and ``necessity_basis`` keys.
        Caller combines with ProcessingDescription to construct Stage2Input.
        """
        if assessment is None:
            return {
                "justification": "No FRIA assessment available",
                "necessity_basis": "legal_obligation",
            }

        constraint_feasible = getattr(
            assessment, "constraint_feasibility_confirmed", False
        )
        justification_parts = self._get_answers_by_section(answers, "fria_c")
        justification_parts += self._get_answers_by_section(answers, "fria_g")
        justification = (
            self._join_answers(justification_parts)
            if justification_parts
            else getattr(assessment, "gap_description", "")
            or "Constraint feasibility confirmed per FRIA"
        )

        if not constraint_feasible:
            justification = (
                f"CONSTRAINT NOT FEASIBLE — {justification}"
                if justification
                else "CONSTRAINT NOT FEASIBLE — necessity not confirmed"
            )

        return {
            "justification": justification or "Per FRIA Art 27 assessment",
            "necessity_basis": "legal_obligation",
        }

    def _build_risks(
        self,
        assessment: Any,
        answers: dict[str, str],
        processing_activity_id: str,
    ) -> list[Any]:
        """Build list of Risk for Stage 3 (identify_risks).

        If risk_to_rights_assessed is False, returns empty list
        (formal no-risk determination based on FRIA).
        Otherwise returns one Risk from FRIA Art 27(1)(d) answers.
        """
        risk_assessed = False
        if assessment is not None:
            risk_assessed = getattr(assessment, "risk_to_rights_assessed", False)

        if not risk_assessed:
            return []

        risk_desc_parts = self._get_answers_by_section(answers, "fria_d")
        description = (
            self._join_answers(risk_desc_parts)
            if risk_desc_parts
            else "Risks to fundamental rights identified per FRIA Art 27"
        )

        return [
            Risk(
                risk_id=f"{processing_activity_id}_fria_risk_001",
                description=description,
                affected_data_subjects=("data_subjects",),
            )
        ]

    def _build_risk_assessments(
        self,
        assessment: Any,
        processing_activity_id: str,
    ) -> list[Any]:
        """Build list of RiskAssessment for Stage 4 (evaluate_risks).

        Uses default POSSIBLE/CONSIDERABLE when risk is assessed.
        Returns empty list when risk not assessed.
        """
        risk_assessed = False
        if assessment is not None:
            risk_assessed = getattr(assessment, "risk_to_rights_assessed", False)

        if not risk_assessed:
            return []

        return [
            RiskAssessment(
                risk_id=f"{processing_activity_id}_fria_risk_001",
                description="Risk to fundamental rights from high-risk AI system",
                affected_data_subjects=("data_subjects",),
                likelihood=Likelihood.POSSIBLE,
                severity=Severity.CONSIDERABLE,
                initial_risk_level=RiskLevel.MEDIUM,
            )
        ]

    def _build_mitigation_measures(
        self,
        assessment: Any,
        answers: dict[str, str],
        processing_activity_id: str,
    ) -> list[Any]:
        """Build list of MitigationMeasure for Stage 5 (define_mitigation).

        Uses FRIA Art 27(1)(e) answers (human oversight) as mitigation.
        """
        mitigation_defined = False
        if assessment is not None:
            mitigation_defined = getattr(
                assessment, "mitigation_measures_defined", False
            )

        if not mitigation_defined:
            return []

        measure_parts = self._get_answers_by_section(answers, "fria_e")
        description = (
            self._join_answers(measure_parts)
            if measure_parts
            else "Human oversight measures per FRIA Art 27(1)(e)"
        )

        return [
            MitigationMeasure(
                measure_id=f"{processing_activity_id}_fria_mitigation_001",
                risk_ids=(f"{processing_activity_id}_fria_risk_001",),
                description=description,
                owner="fria_assessment",
                evidence_ref="fria_questionnaire",
                verification_method="human_oversight_review",
            )
        ]

    def _build_dpo_consultation(
        self,
        assessment: Any,
        answers: dict[str, str],
    ) -> Optional[dict[str, Any]]:
        """Build DPO consultation record from FRIA stakeholder consultation.

        Returns dict with consultation details, or None if not done.
        """
        consultation_done = False
        if assessment is not None:
            consultation_done = getattr(
                assessment, "stakeholder_consultation_done", False
            )

        if not consultation_done:
            return None

        remedy_parts = self._get_answers_by_section(answers, "fria_f")
        remedy_description = (
            self._join_answers(remedy_parts)
            if remedy_parts
            else "Stakeholder consultation conducted per FRIA"
        )

        return {
            "consultation_done": True,
            "source": "fria",
            "remedy_description": remedy_description,
            "stakeholder_consultation": True,
        }

    @staticmethod
    def _join_answers(texts: list[str]) -> str:
        """Join multiple answer texts with separator."""
        return " | ".join(texts) if texts else ""
