# coding: utf-8
# WQ-UNI-3435
"""
EU AI Act Article 6(3) filter engine.

The engine evaluates provider-supplied intended-use text against the four
Article 6(3) exemption conditions. It is intentionally conservative: it only
returns an exemption when the descriptor explicitly contains condition-specific
signals.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable

from src.protocols.runtime.compliance.eu_ai_act.annex_iii import _detect_category
from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter_schema import (
    PROFILING_VOIDS_DEROGATION_REASON,
    Art63FilterCondition,
    FilterAssessment,
)

# WQ-UNI-3446: profiling keyword detector applied to the original
# (non-normalised) intended_use so multi-space `\s+` windows operate on
# original spacing. Pattern is case-insensitive.
_PROFILING_KEYWORD_RE = re.compile(
    r"\b(profil(ing|e)|predictive\s+profile|individual\s+scoring|"
    r"behavioural\s+prediction|personality\s+profile|"
    r"natural\s+person.{0,30}profil)\b",
    re.IGNORECASE,
)


class Art63FilterEngine:
    """
    Deterministic Article 6(3) filter.

    This engine does not amend Annex III classification itself. It emits a
    filter assessment that downstream classification surfaces can use as a
    pre-propagation exemption signal.
    """

    FRAMEWORK_ID = "EU-AI-ACT"

    _CONDITION_RULES: tuple[tuple[Art63FilterCondition, str, tuple[str, ...]], ...] = (
        (
            Art63FilterCondition.NARROW_PROCEDURAL_TASK,
            "Article 6(3)(a)",
            (
                "narrow procedural task",
                "procedural task",
                "clerical sorting",
                "clerical routing",
                "administrative routing",
                "document formatting",
                "document sorting",
                "scheduling only",
            ),
        ),
        (
            Art63FilterCondition.IMPROVES_COMPLETED_HUMAN_ACTIVITY,
            "Article 6(3)(b)",
            (
                "previously completed human activity",
                "completed human activity",
                "already completed by a human",
                "completed by a human reviewer",
                "human-completed",
                "improves a previously completed",
                "improve a previously completed",
                "checking a report already completed",
            ),
        ),
        (
            Art63FilterCondition.DETECTS_DECISION_PATTERNS,
            "Article 6(3)(c)",
            (
                "decision-making patterns",
                "decision making patterns",
                "decision patterns",
                "decision deviations",
                "patterns and deviations",
                "detects deviations",
                "detect deviations",
                "anomaly detection across decisions",
                "audit review of decisions",
            ),
        ),
        (
            Art63FilterCondition.PREPARATORY_TASK,
            "Article 6(3)(d)",
            (
                "preparatory task to an assessment",
                "preparatory task",
                "prepares an assessment",
                "prepare an assessment",
                "organizing evidence for a later human assessment",
                "organise evidence for a later human assessment",
                "evidence for a later human assessment",
                "pre-screening for human assessment",
            ),
        ),
    )

    def assess(
        self,
        system_id: str,
        intended_use: str,
        *,
        profiling_of_natural_persons: bool = False,
    ) -> FilterAssessment:
        """
        Assess whether intended_use supports an Article 6(3) exemption.

        Args:
            system_id: Unique identifier of the AI system.
            intended_use: Provider-supplied use-case descriptor.
            profiling_of_natural_persons: Explicit structured profiling
                signal (WQ-UNI-3446). Defaults to False; additive-only —
                False never negates a keyword match.

        Returns:
            FilterAssessment with condition_applied, exempted, and reasoning.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and must be non-empty")
        if not intended_use or not intended_use.strip():
            raise ValueError("intended_use is required and must be non-empty")

        normalized = self._normalize(intended_use)
        system_id = system_id.strip()

        # WQ-UNI-3446: pre-flight profiling block. Runs upstream of the
        # condition loop. Voids the Article 6(3) derogation only when an
        # Annex III area is detected AND a profiling signal is present.
        keyword_match = bool(_PROFILING_KEYWORD_RE.search(intended_use))
        profiling_signal = keyword_match or profiling_of_natural_persons
        if profiling_signal:
            annex_iii_category = _detect_category(intended_use)
            if annex_iii_category is not None:
                if keyword_match and profiling_of_natural_persons:
                    signal_source = "both"
                elif keyword_match:
                    signal_source = "keyword"
                else:
                    signal_source = "explicit_flag"
                return FilterAssessment(
                    system_id=system_id,
                    condition_applied=Art63FilterCondition.NONE,
                    exempted=False,
                    reasoning=(
                        f"{PROFILING_VOIDS_DEROGATION_REASON}: Annex III "
                        f"category {annex_iii_category.value} with profiling "
                        f"signal (source={signal_source}); Article 6(3) "
                        f"derogation is void."
                    ),
                    assessed_at=datetime.now(timezone.utc),
                )

        for condition, article_ref, phrases in self._CONDITION_RULES:
            matched_phrase = self._first_match(normalized, phrases)
            if matched_phrase is None:
                continue
            return FilterAssessment(
                system_id=system_id,
                condition_applied=condition,
                exempted=True,
                reasoning=(
                    f"{article_ref}: descriptor matched Article 6(3) condition "
                    f"{condition.value} via signal '{matched_phrase}'."
                ),
                assessed_at=datetime.now(timezone.utc),
            )

        return FilterAssessment(
            system_id=system_id,
            condition_applied=Art63FilterCondition.NONE,
            exempted=False,
            reasoning=(
                "Article 6(3): no Article 6(3) exemption condition matched "
                "the supplied intended-use descriptor."
            ),
            assessed_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.lower().split())

    @staticmethod
    def _first_match(normalized: str, phrases: Iterable[str]) -> str | None:
        for phrase in phrases:
            normalized_phrase = " ".join(phrase.lower().split())
            if normalized_phrase in normalized:
                return phrase
        return None


def assess_art6_3_filter(
    system_id: str,
    intended_use: str,
    *,
    profiling_of_natural_persons: bool = False,
) -> FilterAssessment:
    """Convenience wrapper for Art63FilterEngine.assess()."""

    return Art63FilterEngine().assess(
        system_id=system_id,
        intended_use=intended_use,
        profiling_of_natural_persons=profiling_of_natural_persons,
    )
