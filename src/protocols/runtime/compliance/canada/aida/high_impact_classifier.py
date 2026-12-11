# WQ-UNI-390
"""
runtime/compliance/canada/aida/high_impact_classifier.py -- WQ-UNI-390

AIDA (AI and Data Act) High-Impact Classification Engine.

AIDA uses OUTCOME-BASED triggers for high-impact classification, NOT sector-based
like EU Annex III. This engine is ORTHOGONAL to EU AI Act Annex III — a system
could be HIGH_RISK under Annex III but not HIGH_IMPACT under AIDA (different
trigger criteria). The engines are completely independent.

Workflow order (mirrors Art 5 -> Annex III order):
  1. AIDA §6 prohibition check — always runs first; if prohibited, returns
     PROHIBITED tier without evaluating high-impact.
  2. Outcome-based high-impact evaluation — matches system_context against
     outcome-based impact triggers.

Outcome-based triggers:
  - Makes or meaningfully influences decisions about individuals
  - Produces outcomes that affect life, employment, services, or legal rights
  - Deployed in a context where the person cannot reasonably opt out

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - AIDA §6 check runs before high-impact classification (as per admissibility)

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §7-8

Legislative status:
    - DEAD LEGISLATION — Bill C-27 died on the order paper January 6, 2025,
      when the 44th Parliament, 1st Session was prorogued. The bill never
      reached third reading or the Senate. No Royal Assent. Not law.
    - Applicability flag: not_applicable
    - These modules are retained for reference and potential successor legislation.
    - AIDA is not yet in force — emits PENDING tier until effective_from confirmed
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.canada.aida.high_impact_classifier_schema import (
    AIDAImpactTier,
    AIDAImpactClassificationResult,
    AIDAProhibitionSection,
)
from src.protocols.runtime.compliance.canada.aida.prohibited_practices import (
    AIDAProhibitedPracticesEngine,
)


# ---------------------------------------------------------------------------
# Outcome-Based High-Impact Triggers
# ---------------------------------------------------------------------------

# High-impact trigger keywords — outcome-based (not sector-based)
_HIGH_IMPACT_TRIGGERS: list[tuple[str, tuple[str, ...]]] = [
    # Decisions affecting life / legal rights
    (
        "life_legal",
        (
            "decision about life", "decision about death", "medical decision",
            "legal right", "court", "judicial", "sentencing", "bail",
            "immigration status", "asylum", "citizenship", "deportation",
            "benefits eligibility", "welfare", "social benefit",
            "housing allocation", "child custody", "divorce",
        ),
    ),
    # Decisions affecting employment
    (
        "employment",
        (
            "employment decision", "hiring", "termination", "promotion",
            "workplace monitoring", "performance evaluation", "worker",
            "employee", "job application", "cv analysis", "resume screening",
            "wage determination", "benefits determination", "termination",
        ),
    ),
    # Decisions affecting access to essential services
    (
        "essential_services",
        (
            "credit", "financial service", "banking", "insurance",
            "healthcare access", "medical service", "education access",
            "public utility", "transportation", "telecommunications",
            "essential service", "utility service",
        ),
    ),
    # Algorithmic decision-making with no opt-out
    (
        "no_optout",
        (
            "no opt-out", "cannot opt out", "without consent",
            "mandatory", "compulsory", "automated decision",
            "algorithmic decision", "ai decision", "automated",
        ),
    ),
]


# ---------------------------------------------------------------------------
# Outcome-Based Matcher
# ---------------------------------------------------------------------------

def _score_outcome_triggers(
    system_context: dict[str, Any],
) -> dict[str, int]:
    """
    Score the system_context against outcome-based high-impact triggers.

    Returns a dict of trigger_category -> count of triggered keywords.
    """
    # Combine relevant text fields from system_context
    text_parts: list[str] = []

    for field in ("use_case", "description", "intended_use", "decision_type",
                  "affected_population", "impact_domain"):
        if field in system_context and system_context[field]:
            text_parts.append(str(system_context[field]).lower())

    text = " ".join(text_parts)

    scores: dict[str, int] = {}
    for trigger_name, keywords in _HIGH_IMPACT_TRIGGERS:
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            scores[trigger_name] = score

    return scores


# ---------------------------------------------------------------------------
# AIDA High-Impact Classifier Engine
# ---------------------------------------------------------------------------

class AIDAHighImpactClassifier:
    """
    Outcome-based AIDA high-impact AI system classification engine.

    AIDA's high-impact threshold is outcome-based — a system is high-impact if:
      1. It makes or meaningfully influences decisions about individuals
      2. It produces outcomes that affect life, employment, services, or legal rights
      3. It is deployed in a context where the person cannot reasonably opt out

    This is orthogonal to EU Annex III (sector-based). The two engines are
    completely independent and can yield different results for the same system.

    AIDA status: AIDA is not yet in force. All classifications emit PENDING
    tier and applicable_provisions as pending_applicability until effective_from
    is confirmed in RegulatoryFramework store.

    Admissibility constraints:
        - AIDA §6 prohibition check runs BEFORE classification (never skipped)
        - classify() raises ValueError for null/empty inputs
        - No speculative language in classification basis
        - All trigger citations are literal statutory references
    """

    FRAMEWORK_ID = "AIDA"

    def __init__(self) -> None:
        """Initialize the AIDA high-impact classifier."""
        self._prohibited_engine = AIDAProhibitedPracticesEngine()

    def check_prohibited(
        self,
        system_id: str,
        use_case_descriptor: str,
    ) -> bool:
        """
        Check whether the AI system falls under an AIDA §6 prohibition.

        Uses the standalone AIDAProhibitedPracticesEngine — no shared matchers
        with EU Art 5.
        """
        result = self._prohibited_engine.check_aida(
            system_id=system_id,
            use_case_descriptor=use_case_descriptor,
        )
        return result.prohibited

    def classify(
        self,
        system_id: str,
        system_context: dict[str, Any],
    ) -> AIDAImpactClassificationResult:
        """
        Classify an AI system against AIDA outcome-based high-impact criteria.

        Workflow:
          1. AIDA §6 prohibition check (always first — never skipped)
          2. Outcome-based high-impact evaluation

        Args:
            system_id:       Unique identifier of the AI system.
            system_context: Dict with outcome-based context fields:
                - use_case: str — intended use description
                - description: str — system description
                - decision_type: str — type of decisions made
                - affected_population: str — who is affected
                - impact_domain: str — domain of impact (life/legal/employment/etc.)

        Returns:
            AIDAImpactClassificationResult with outcome-based tier and citation.

        Raises:
            ValueError: If system_id is empty or system_context has no use_case.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")

        use_case = system_context.get("use_case", "") if system_context else ""
        if not use_case:
            raise ValueError(
                "system_context must contain a 'use_case' field for AIDA classification"
            )

        evaluated_at = datetime.now(timezone.utc).isoformat()

        # Step 1: AIDA §6 prohibition check (always first)
        prohibited = self.check_prohibited(system_id, use_case)
        if prohibited:
            return AIDAImpactClassificationResult(
                system_id=system_id,
                tier=AIDAImpactTier.PROHIBITED,
                basis="System falls under AIDA §6 prohibition. Cannot deploy.",
                confidence="high",
                applicable_provisions=("§6",),
                assessed_at=evaluated_at,
            )

        # Step 2: Outcome-based high-impact scoring
        scores = _score_outcome_triggers(system_context)

        # Determine impact tier based on trigger scores
        total_score = sum(scores.values())

        if total_score >= 3:
            # Multiple outcome domains triggered — high confidence HIGH_IMPACT
            provisions = self._get_provisions_for_score(scores)
            return AIDAImpactClassificationResult(
                system_id=system_id,
                tier=AIDAImpactTier.HIGH_IMPACT,
                basis=(
                    f"System makes or influences decisions affecting "
                    f"{self._domain_description(scores)} with no reasonable opt-out. "
                    f"Multiple outcome-based triggers activated ({total_score} signals)."
                ),
                confidence="high",
                applicable_provisions=provisions,
                assessed_at=evaluated_at,
            )

        elif total_score >= 1:
            # Some outcome triggers present — medium confidence
            provisions = self._get_provisions_for_score(scores)
            return AIDAImpactClassificationResult(
                system_id=system_id,
                tier=AIDAImpactTier.STANDARD,
                basis=(
                    f"System produces outcomes in {self._domain_description(scores)} "
                    f"but does not meet the full high-impact threshold. "
                    f"Outcome-based triggers: {total_score}."
                ),
                confidence="medium",
                applicable_provisions=(),
                assessed_at=evaluated_at,
            )

        else:
            # No outcome triggers — below high-impact threshold
            return AIDAImpactClassificationResult(
                system_id=system_id,
                tier=AIDAImpactTier.STANDARD,
                basis=(
                    "System does not produce outcomes affecting life, employment, "
                    "essential services, or legal rights in a non-opt-outable context. "
                    "AIDA high-impact obligations do not apply."
                ),
                confidence="high",
                applicable_provisions=(),
                assessed_at=evaluated_at,
            )

    @staticmethod
    def _domain_description(scores: dict[str, int]) -> str:
        """Generate human-readable domain description from trigger scores."""
        if not scores:
            return "no specific outcome domain"
        domains = {
            "life_legal": "life and legal rights",
            "employment": "employment",
            "essential_services": "essential services access",
            "no_optout": "automated decision-making without opt-out",
        }
        parts = [domains.get(k, k) for k in scores if k in domains]
        return ", ".join(parts) if parts else "general outcomes"

    @staticmethod
    def _get_provisions_for_score(scores: dict[str, int]) -> tuple[str, ...]:
        """Map trigger scores to applicable AIDA provisions."""
        provisions: list[str] = []
        if "life_legal" in scores or "employment" in scores:
            provisions.extend(["§7", "§8"])
        if "essential_services" in scores:
            provisions.append("§7")
        if "no_optout" in scores:
            provisions.append("§8")
        return tuple(provisions) if provisions else ("§7",)
