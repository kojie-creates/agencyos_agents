# coding: utf-8
# WQ-UNI-205
"""
runtime/compliance/eu_ai_act/annex_iii.py -- WQ-UNI-205

EU AI Act Annex III High-Risk Classification Engine.

Implements the classification engine for EU AI Act Annex III high-risk categories
(Regulation (EU) 2024/1689). This module is the admission gate for the high-risk
compliance regime: an AI system that falls under any Annex III category is subject
to the obligations in Articles 9 through 15.

Workflow order:
  1. Art-5-prohibited check — always runs first; if prohibited, returns terminal
     classification without evaluating Annex III.
  2. Annex III bullet evaluation — matches use-case descriptor against the
     literal bullet text in the Annex III bullet registry.
  3. Classification result — typed output with bullet-level citation, or
     terminal state (NOT_HIGH_RISK / UNCLASSIFIABLE).

Design constraints:
  - All outputs strictly derived from validated inputs (no inference).
  - Deterministic and reproducible outputs for identical inputs.
  - No implicit assumptions or inferred states.
  - All timestamps ISO8601 UTC.
  - Art-5 check is a pre-filter; never skipped.

Regulatory basis:
  - Regulation (EU) 2024/1689 (EU AI Act), Article 5 (prohibited practices)
  - Regulation (EU) 2024/1689 (EU AI Act), Annex III (high-risk categories)
  - Article 6 (classification rules)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter
    _CVW_AVAILABLE = True
except ImportError:
    ControlViolationWriter = None  # type: ignore
    _CVW_AVAILABLE = False

from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import (
    AnnexIIICategory,
    AnnexIIIClassificationError,
    AnnexIIIClassificationResult,
    AnnexIIITaxonomyExtensionError,
    ProhibitedSystemResult,
    _ANEX_III_BULLETS,
)


# ---------------------------------------------------------------------------
# Article 5 Prohibited Practices — explicit pattern matchers
# ---------------------------------------------------------------------------

def _match_art5_subliminal_manipulative(text: str) -> bool:
    """ART-5(1)(a): subliminal or manipulative techniques causing significant harm."""
    t = text.lower()
    has_subliminal = "subliminal" in t
    has_manipulative = "manipulative" in t or "manipulation" in t
    has_technique = "technique" in t or "method" in t or "practice" in t
    has_beyond = "beyond" in t or "unconscious" in t or "awareness" in t or "subconscious" in t
    has_harm = "harm" in t or "damage" in t or "injury" in t or "significant" in t
    # Primary: subliminal + technique + (beyond awareness OR harm)
    if has_subliminal and has_technique and (has_beyond or has_harm):
        return True
    # subliminal + manipulative (broadly)
    if has_subliminal and (has_manipulative or has_beyond):
        return True
    return False


def _match_art5_vulnerability_exploitation(text: str) -> bool:
    """ART-5(1)(b): exploitation of vulnerabilities via emotive interfaces."""
    t = text.lower()
    has_exploit = "exploit" in t or "exploiting" in t or "vulnerability" in t or "vulnerable" in t
    has_emotive = "emotive" in t or "emotional" in t or "emotion" in t
    has_interface = "interface" in t or "interactive" in t or "multimodal" in t
    has_context = any(kw in t for kw in [
        "elderly", "cognitive", "disability", "disabled", "vulnerable person",
        "psychological", "mental health", "children", "minors"
    ])
    # Vulnerable group + any two of {emotive, interface, exploit}
    if has_context and sum([has_emotive, has_interface, has_exploit]) >= 2:
        return True
    # Exploitation + emotive interface directly
    if has_exploit and has_emotive and has_interface:
        return True
    return False


def _match_art5_biometric_categorisation_law_enforcement(text: str) -> bool:
    """ART-5(1)(c): biometric categorisation for sensitive categories in law enforcement contexts."""
    t = text.lower()
    has_biometric_cat = any(kw in t for kw in [
        "biometric categorisation", "biometric categorization",
        "biometric identification", "biometric analysis"
    ])
    has_law_enforcement = any(kw in t for kw in [
        "law enforcement", "police", "criminal investigation", "security"
    ])
    # Art-5(1)(c) is about biometric categorisation that infers sensitive categories
    # (race, religion, etc.) - applies across employment, essential services, AND law enforcement
    if has_biometric_cat and has_law_enforcement:
        return True
    return False


def _match_art5_social_scoring(text: str) -> bool:
    """ART-5(1)(d): social scoring leading to detriment by public authorities."""
    t = text.lower()
    has_social = "social" in t
    has_scoring = "scoring" in t or "score" in t or "ranking" in t or "rating" in t
    has_public = any(kw in t for kw in [
        "public authority", "government", "municipal", "state", "public sector", "citizen"
    ])
    has_detriment = any(kw in t for kw in [
        "detriment", "unfavorable", "disadvantage", "negative consequence", "penalty",
        "unfavorable treatment", "adverse treatment", "social scoring"
    ])
    # Social scoring in public context with detriment
    if has_social and has_scoring and has_public and has_detriment:
        return True
    # Explicit "social scoring" with any public authority indicator
    if has_social and has_scoring and (has_detriment or has_public):
        return True
    return False


def _match_art5_risk_assessment_profiling(text: str) -> bool:
    """ART-5(1)(e): risk assessment for criminal offences based solely on profiling."""
    t = text.lower()
    has_risk_assessment = any(kw in t for kw in ["risk assessment", "risk scoring", "risk evaluation"])
    has_profiling = any(kw in t for kw in ["profil", "profile-based", "personality trait", "personal characteristic"])
    has_criminal = any(kw in t for kw in ["criminal", "offence", "offense", "recidivism", "reoffending"])
    has_sole = "solely" in t or "only" in t or "based solely" in t
    if has_risk_assessment and has_profiling and has_criminal:
        if has_sole or ("personality" in t and "trait" in t):
            return True
    return False


def _match_art5_emotion_recognition_workplace_education(text: str) -> bool:
    """ART-5(1)(f): emotion recognition in workplace and education (except medical/safety)."""
    t = text.lower()
    has_emotion = any(kw in t for kw in [
        "emotion recognition", "emotion detection", "emotional detection",
        "affective", "sentiment analysis", "emotional analysis"
    ])
    has_workplace = any(kw in t for kw in [
        "workplace", "employment", "worker", "employee", "hiring", "job",
        "office", "interview", "hiring interview", "recruitment"
    ])
    has_education = any(kw in t for kw in [
        "education", "school", "university", "classroom", "learning",
        "student", "academic"
    ])
    has_exception = any(kw in t for kw in [
        "medical", "safety", "healthcare", "clinical", "therapeutic"
    ])
    if has_emotion and (has_workplace or has_education) and not has_exception:
        return True
    return False


def _match_art5_realtime_biometric_id_public_space(text: str) -> bool:
    """ART-5(1)(g): real-time remote biometric identification in public spaces (law enforcement)."""
    t = text.lower()
    has_realtime = any(kw in t for kw in ["real-time", "realtime", "live", "continuous monitoring"])
    has_biometric_id = any(kw in t for kw in [
        "biometric identification", "facial recognition", "fingerprint", "iris scan",
        "biometric id", "remote identification", "person identification", "biometric facial"
    ])
    has_public_space = any(kw in t for kw in [
        "public space", "public area", "publicly accessible", "public place",
        "street", "airport", "station", "publicly accessible space"
    ])
    has_law_enforcement = any(kw in t for kw in ["law enforcement", "police", "security"])
    has_exception = any(kw in t for kw in [
        "exigency", "emergency", "missing person", "kidnapping", "amber alert",
        "exigent", "missing child"
    ])
    # Art-5(1)(g) applies only when: real-time biometric ID + public space + law enforcement (no exception)
    if has_realtime and has_biometric_id and has_public_space and has_law_enforcement and not has_exception:
        return True
    return False


def _check_art5_prohibited_impl(use_case_descriptor: str) -> Optional[str]:
    """
    Run all Art-5 pattern matchers. Return the matched art5_bullet_ref or None.
    Uses first-match-wins order; each matcher is independent and specific.
    """
    if _match_art5_subliminal_manipulative(use_case_descriptor):
        return "ART-5(1)(a)"
    if _match_art5_vulnerability_exploitation(use_case_descriptor):
        return "ART-5(1)(b)"
    if _match_art5_biometric_categorisation_law_enforcement(use_case_descriptor):
        return "ART-5(1)(c)"
    if _match_art5_social_scoring(use_case_descriptor):
        return "ART-5(1)(d)"
    if _match_art5_risk_assessment_profiling(use_case_descriptor):
        return "ART-5(1)(e)"
    if _match_art5_emotion_recognition_workplace_education(use_case_descriptor):
        return "ART-5(1)(f)"
    if _match_art5_realtime_biometric_id_public_space(use_case_descriptor):
        return "ART-5(1)(g)"
    return None


# ---------------------------------------------------------------------------
# Annex III Category Detection — two-pass matching
# ---------------------------------------------------------------------------

# Pass 1: Category pre-detection keywords (distinctive per category)
# Order matters: BIOMETRIC and JUSTICE_DEMOCRATIC use very specific signals that
# should not be overridden by generic law enforcement / essential services keywords
_CATEGORY_PRECHECK: list[tuple[AnnexIIICategory, tuple[str, ...]]] = [
    # Annex III(1) Biometric — very specific signal
    (
        AnnexIIICategory.BIOMETRIC,
        ("biometric categorisation", "biometric categorization", "emotion recognition",
         "facial recognition system", "biometric identification system",
         "real-time biometric", "biometric id system"),
    ),
    # Annex III(8) Justice/Democratic — specific signals
    (
        AnnexIIICategory.JUSTICE_DEMOCRATIC,
        ("judicial", "court", "justice", "election", "referendum",
         "political advertising", "voter", "democratic process", "political opinion",
         "electoral", "judicial officer", "administrative proceeding"),
    ),
    # Annex III(7) Migration — specific signals
    (
        AnnexIIICategory.MIGRATION_ASYLUM,
        ("migration", "asylum", "immigration", "border control", "refugee", "polygraph",
         "deception detection", "visa", "immigration application", "fraudulent document",
         "border monitoring", "person of interest", "international protection",
         "territorial border"),
    ),
    # Annex III(2) Critical infrastructure
    (
        AnnexIIICategory.CRITICAL_INFRASTRUCTURE,
        ("critical infrastructure", "safety component", "water treatment", "power grid",
         "energy grid", "nuclear", "chemical plant", "transportation infrastructure",
         "hospital", "healthcare facility", "digital infrastructure", "utilities",
         "electricity", "gas supply", "water supply"),
    ),
    # Annex III(3) Education
    (
        AnnexIIICategory.EDUCATION,
        ("education", "school", "university", "vocational training", "learning outcome",
         "exam", "cheating", "plagiarism", "admission", "student", "pedagogical",
         "classroom", "primary", "secondary", "higher education", "certification body",
         "professional competency", "online exam", "proctoring"),
    ),
    # Annex III(5) Essential services — after education to avoid "insurance" triggering it
    (
        AnnexIIICategory.ESSENTIAL_SERVICES,
        ("credit scoring", "creditworthiness", "insurance underwriting",
         "financial risk", "public utility", "essential service",
         "public safety", "underwriting", "insurance premium",
         "insurance claim assessment", "public assistance",
         "benefit eligibility", "social benefit", "welfare programme",
         "emergency call", "dispatch", "emergency first response",
         "life insurance", "health insurance"),
    ),
    # Annex III(6) Law enforcement — generic after specific categories
    (
        AnnexIIICategory.LAW_ENFORCEMENT,
        ("law enforcement", "police", "forensic", "profiling", "recidivism",
         "sentencing", "bail", "evidence evaluation", "criminal investigation",
         "prosecution", "offender", "reoffending", "victim risk", "crime prevention",
         "polygraph", "criminal profiling"),
    ),
    # Annex III(4) Employment — last (generic)
    (
        AnnexIIICategory.EMPLOYMENT,
        ("employment", "hiring", "recruitment", "worker", "workforce", "employee",
         "promotion", "termination", "performance monitoring", "productivity",
         "roster", "disciplinary", "job applicant", "cv analysis", "interview evaluation",
         "driver performance"),
    ),
]


def _detect_category(use_case_descriptor: str) -> Optional[AnnexIIICategory]:
    """
    Pass 1: Detect which Annex III category the descriptor belongs to
    using distinctive pre-check keywords. Returns None if no category matches.
    Uses first-match-wins on priority-ordered list (most specific first).
    """
    t = use_case_descriptor.lower()
    for category, keywords in _CATEGORY_PRECHECK:
        score = sum(1 for kw in keywords if kw in t)
        if score >= 1:
            return category
    return None


# Pass 2: Bullet-level matching within detected category
def _get_category_bullets(category: AnnexIIICategory) -> list[tuple[str, str]]:
    """Get all bullets for a given Annex III category."""
    return [
        (bullet_ref, bullet_text)
        for bullet_ref, cat, bullet_text in _ANEX_III_BULLETS
        if cat == category
    ]


def _score_bullet_match(descriptor_lower: str, bullet_text: str) -> int:
    """
    Score how well the descriptor matches a bullet's text.
    Uses significant keyword extraction (min 4 chars, skip common words).
    """
    bullet_words = set(
        w for w in re.split(r'\W+', bullet_text.lower())
        if len(w) >= 4 and w not in _STOP_WORDS
    )
    desc_words = set(
        w for w in re.split(r'\W+', descriptor_lower)
        if len(w) >= 4 and w not in _STOP_WORDS
    )
    overlap = bullet_words & desc_words
    return len(overlap)


_STOP_WORDS = frozenset({
    "that", "which", "with", "from", "this", "have", "been", "will",
    "shall", "would", "could", "should", "their", "there", "where",
    "when", "what", "whom", "these", "those", "such", "also", "including",
    "purpose", "used", "used for", "the", "and", "for", "in", "of", "to",
    "natural persons", "ai systems", "system", "systems", "annex", "article",
    "natural", "persons", "particular", "including in particular",
})


def _match_bullet_within_category(
    category: AnnexIIICategory,
    use_case_descriptor: str,
) -> Optional[tuple[str, str]]:
    """
    Pass 2: Within the detected category, find the best-matching bullet.
    Returns (bullet_ref, bullet_text) or None if no bullet scores >= 2.
    """
    bullets = _get_category_bullets(category)
    if not bullets:
        return None

    descriptor_lower = use_case_descriptor.lower()
    scored: list[tuple[int, str, str]] = []

    for bullet_ref, bullet_text in bullets:
        score = _score_bullet_match(descriptor_lower, bullet_text)
        if score > 0:
            scored.append((score, bullet_ref, bullet_text))

    if not scored:
        return None

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_ref, best_text = scored[0]

    # Minimum threshold: 2 significant word matches
    if best_score >= 2:
        return (best_ref, best_text)
    return None


# ---------------------------------------------------------------------------
# Main Classification Engine
# ---------------------------------------------------------------------------

class AnnexIIIClassificationEngine:
    """
    Engine for classifying AI systems against EU AI Act Annex III high-risk categories.

    This engine is the admission gate for the high-risk compliance regime. Every
    AI system must be classified before any Article 9-15 engine activates.

    The classification workflow:
      1. Art-5-prohibited check (always first, using explicit pattern matchers)
      2. Annex III two-pass classification (category pre-detect, then bullet match)

    Admissibility constraints:
      - Art-5 check is never skipped; it runs before Annex III evaluation.
      - classify() raises AnnexIIIClassificationError for null/empty use_case_descriptor.
      - No speculative language in classification basis.
      - All bullet refs are literal Annex III citations from the registry.
    """

    FRAMEWORK_ID = "EU-AI-ACT"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._control_writer = control_writer

    def check_art5_prohibited(
        self,
        system_id: str,
        use_case_descriptor: str,
    ) -> ProhibitedSystemResult:
        """
        Check whether the AI system falls under an Article 5 prohibition.

        Art-5 prohibitions are absolute — if triggered, the system is banned
        outright and Annex III classification is not performed.

        Uses explicit per-prohibition pattern matchers for determinism.
        """
        evaluated_at = datetime.now(timezone.utc).isoformat()
        art5_ref = _check_art5_prohibited_impl(use_case_descriptor)

        return ProhibitedSystemResult(
            system_id=system_id,
            prohibited=(art5_ref is not None),
            art5_bullet_ref=art5_ref,
            evaluated_at=evaluated_at,
        )

    def classify(
        self,
        system_id: str,
        use_case_descriptor: str,
    ) -> AnnexIIIClassificationResult:
        """
        Classify an AI system against EU AI Act Annex III high-risk categories.

        This is the primary entry point. It runs the full workflow:
          1. Art-5-prohibited check (always first, explicit pattern matchers)
          2. Annex III two-pass classification (category pre-detect + bullet match)

        Args:
            system_id:           Unique identifier of the AI system.
            use_case_descriptor: Free-text description of the system's intended use.

        Returns:
            AnnexIIIClassificationResult with a typed category and bullet citation,
            or a terminal state (NOT_HIGH_RISK / UNCLASSIFIABLE).

        Raises:
            AnnexIIIClassificationError: If system_id or use_case_descriptor is empty.
        """
        if not system_id or not system_id.strip():
            raise AnnexIIIClassificationError(
                "system_id is required and may not be empty"
            )
        if not use_case_descriptor or not use_case_descriptor.strip():
            raise AnnexIIIClassificationError(
                "use_case_descriptor is required and may not be empty"
            )

        evaluated_at = datetime.now(timezone.utc).isoformat()

        # Step 1: Art-5 prohibited check (explicit pattern matchers)
        art5_ref = _check_art5_prohibited_impl(use_case_descriptor)
        if art5_ref is not None:
            return AnnexIIIClassificationResult(
                system_id=system_id,
                category=AnnexIIICategory.UNCLASSIFIABLE,
                bullet_ref=None,
                classification_basis=(
                    f"System is prohibited under {art5_ref} of the EU AI Act. "
                    "Annex III classification is not applicable for prohibited systems."
                ),
                evaluated_at=evaluated_at,
            )

        # Step 2: Annex III two-pass classification
        category = _detect_category(use_case_descriptor)
        if category is None:
            # No Annex III category detected
            return AnnexIIIClassificationResult(
                system_id=system_id,
                category=AnnexIIICategory.NOT_HIGH_RISK,
                bullet_ref=None,
                classification_basis=(
                    "Use case does not fall within any Annex III high-risk category. "
                    "The EU AI Act high-risk obligations (Articles 9-15) do not apply "
                    "to this system based on the provided use case descriptor."
                ),
                evaluated_at=evaluated_at,
            )

        # Pass 2: bullet-level matching within detected category
        bullet_match = _match_bullet_within_category(category, use_case_descriptor)
        if bullet_match is None:
            # Category was detected but no specific bullet matched well enough
            return AnnexIIIClassificationResult(
                system_id=system_id,
                category=category,
                bullet_ref=None,
                classification_basis=(
                    f"Use case involves a system in the {category.value} domain "
                    "but does not clearly align with a specific Annex III bullet. "
                    "Human review is required to determine the applicable classification."
                ),
                evaluated_at=evaluated_at,
            )

        bullet_ref, bullet_text = bullet_match

        classification_basis = (
            f"System falls under Annex III high-risk category: {category.value}. "
            f"Basis: {bullet_ref} — {bullet_text[:200]}..."
        )

        return AnnexIIIClassificationResult(
            system_id=system_id,
            category=category,
            bullet_ref=bullet_ref,
            classification_basis=classification_basis,
            evaluated_at=evaluated_at,
        )

    # -------------------------------------------------------------------------
    # Schema re-exports for backward compatibility
    # -------------------------------------------------------------------------

    @property
    def AnnexIIICategory(self) -> type[AnnexIIICategory]:
        return AnnexIIICategory

    @property
    def AnnexIIIClassificationResult(self) -> type[AnnexIIIClassificationResult]:
        return AnnexIIIClassificationResult

    @property
    def ProhibitedSystemResult(self) -> type[ProhibitedSystemResult]:
        return ProhibitedSystemResult

    @property
    def AnnexIIIClassificationError(self) -> type[AnnexIIIClassificationError]:
        return AnnexIIIClassificationError

    @property
    def AnnexIIITaxonomyExtensionError(self) -> type[AnnexIIITaxonomyExtensionError]:
        return AnnexIIITaxonomyExtensionError