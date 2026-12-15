"""
FRIA questionnaire engine — structured Art 27(1)(a)-(g) question management.

Loads questions from bucket2_fria_questions.json template, manages answers,
evaluates compliance, and produces Bucket2Assessment for report generation.

Questionnaire state is immutable — answer_question() returns a new instance.
"""

from __future__ import annotations

import copy
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

try:
    from src.protocols.runtime.reporting.bucket_registry import (
        AssessmentQuestion,
        AssessmentSection,
        Bucket2Assessment,
    )
    _BUCKET_AVAILABLE = True
except ImportError:
    _BUCKET_AVAILABLE = False
    AssessmentQuestion = None  # type: ignore
    AssessmentSection = None  # type: ignore
    Bucket2Assessment = None  # type: ignore

_log = logging.getLogger("runtime.compliance.eu_ai_act.fria_questionnaire")

_DEFAULT_CONFIG = "bucket2_fria_questions.json"
_DEFAULT_CONFIG_DIR = "runtime/reporting/templates"


@dataclass(frozen=True)
class FriaAnswer:
    """Immutable answer to a single FRIA questionnaire question.

    Fields:
        question_id:   Matches question id in config JSON.
        answer:        Free-text response.
        evidence_ref:  Optional reference to supporting evidence.
        compliant:     Whether this answer satisfies compliance.
    """
    question_id: str
    answer: str
    evidence_ref: Optional[str] = None
    compliant: bool = False


@dataclass(frozen=True)
class FriaQuestionnaireEngine:
    """Core questionnaire engine for FRIA Art 27 assessments.

    Loads question definitions from a JSON config and manages answer state.
    Every mutation returns a new frozen instance.

    Fields:
        assessment_id:   Unique identifier for this questionnaire run.
        framework_id:    Regulatory framework (default "EU_AI_ACT").
        config_path:     Path to JSON question config.
        config_data:     Raw loaded config dict.
        answers:         Tuple of submitted answers.
        generated_at:    ISO8601 UTC timestamp.
    """
    assessment_id: str = ""
    framework_id: str = "EU_AI_ACT"
    config_path: str = _DEFAULT_CONFIG
    config_data: dict[str, Any] = field(default_factory=dict)
    answers: tuple[FriaAnswer, ...] = ()
    generated_at: str = ""

    def __post_init__(self) -> None:
        """Auto-load config if not already loaded."""
        if not self.config_data and self.config_path:
            loaded = self._load_config(self.config_path)
            object.__setattr__(self, "config_data", loaded)
        if not self.assessment_id:
            import uuid
            object.__setattr__(self, "assessment_id", uuid.uuid4().hex[:12])
        if not self.generated_at:
            object.__setattr__(self, "generated_at", datetime.now(timezone.utc).isoformat())

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def answer_question(
        self,
        question_id: str,
        answer: str,
        evidence_ref: Optional[str] = None,
        compliant: bool = False,
    ) -> FriaQuestionnaireEngine:
        """Return new engine instance with answer added/updated.

        If question_id already exists in answers, replaces it.
        """
        new_answer = FriaAnswer(
            question_id=question_id,
            answer=answer,
            evidence_ref=evidence_ref,
            compliant=compliant,
        )
        # Replace existing or append
        existing = {a.question_id: i for i, a in enumerate(self.answers)}
        if question_id in existing:
            new_answers = list(self.answers)
            new_answers[existing[question_id]] = new_answer
        else:
            new_answers = list(self.answers) + [new_answer]

        return FriaQuestionnaireEngine(
            assessment_id=self.assessment_id,
            framework_id=self.framework_id,
            config_path=self.config_path,
            config_data=self.config_data,
            answers=tuple(new_answers),
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def evaluate(self) -> str:
        """Evaluate overall compliance from all answered questions.

        Based purely on answered questions. Unanswered required questions
        are tracked via get_unanswered() for downstream consumers.

        Returns:
            "compliant" if all answered questions pass.
            "non_compliant" if any answered question fails.
            "partial" if no answers recorded.
        """
        if not self.answers:
            return "partial"

        all_compliant = all(a.compliant for a in self.answers)
        any_non_compliant = any(not a.compliant for a in self.answers)

        if all_compliant:
            return "compliant"
        if any_non_compliant:
            return "non_compliant"
        return "partial"

    def get_unanswered(self) -> list[dict[str, Any]]:
        """Return list of required questions with no answer yet."""
        unanswered: list[dict[str, Any]] = []
        answered_ids = {a.question_id for a in self.answers}
        for section in self.config_data.get("sections", []):
            for q in section.get("questions", []):
                if q.get("required", False) and q["id"] not in answered_ids:
                    unanswered.append(q)
        return unanswered

    def get_answer(self, question_id: str) -> Optional[FriaAnswer]:
        """Get answer for a specific question, or None."""
        for a in self.answers:
            if a.question_id == question_id:
                return a
        return None

    def to_assessment(self) -> Any:
        """Convert questionnaire state to a Bucket2Assessment for rendering.

        Returns Bucket2Assessment if bucket_registry available, else dict.
        """
        if not _BUCKET_AVAILABLE:
            return self._to_dict_fallback()

        sections: list[AssessmentSection] = []
        for sec in self.config_data.get("sections", []):
            questions: list[AssessmentQuestion] = []
            for q in sec.get("questions", []):
                answer = self.get_answer(q["id"])
                questions.append(AssessmentQuestion(
                    question_id=q["id"],
                    question_text=q["question"],
                    answer=answer.answer if answer else "",
                    evidence_ref=answer.evidence_ref if answer else None,
                    compliant=answer.compliant if answer else False,
                ))
            sections.append(AssessmentSection(
                section_id=sec["section_id"],
                heading=sec["heading"],
                questions=tuple(questions),
            ))

        return Bucket2Assessment(
            assessment_id=self.assessment_id,
            framework_id=self.framework_id,
            config_path=self.config_path,
            sections=tuple(sections),
            overall_result=self.evaluate(),
            generated_at=self.generated_at,
        )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    @staticmethod
    def _load_config(config_path: str) -> dict[str, Any]:
        """Load question config from JSON file.

        Searches config_path directly, then falls back to default template dir.
        """
        path = Path(config_path)
        if not path.exists():
            alt = Path(_DEFAULT_CONFIG_DIR) / config_path
            if alt.exists():
                path = alt

        if not path.exists():
            _log.warning("FRIA question config not found: %s", config_path)
            return {"sections": [], "template_id": "", "framework": "", "description": ""}

        with open(path, encoding="utf-8") as f:
            data: dict[str, Any] = json.load(f)

        _log.info(
            "loaded FRIA question config: %s (%d sections)",
            data.get("template_id", "unknown"),
            len(data.get("sections", [])),
        )
        return data

    def _to_dict_fallback(self) -> dict[str, Any]:
        """Fallback serialization when bucket_registry unavailable."""
        return {
            "assessment_id": self.assessment_id,
            "framework_id": self.framework_id,
            "config_path": self.config_path,
            "overall_result": self.evaluate(),
            "generated_at": self.generated_at,
            "answers": [
                {
                    "question_id": a.question_id,
                    "answer": a.answer,
                    "evidence_ref": a.evidence_ref,
                    "compliant": a.compliant,
                }
                for a in self.answers
            ],
        }
