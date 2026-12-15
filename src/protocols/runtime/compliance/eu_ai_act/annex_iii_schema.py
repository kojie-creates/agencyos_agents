# coding: utf-8
# WQ-UNI-205
"""
runtime/compliance/eu_ai_act/annex_iii_schema.py -- WQ-UNI-205

EU AI Act Annex III High-Risk Classification Schema Definitions.

Defines the closed taxonomy for AI system risk classification under EU AI Act
Annex III (Regulation (EU) 2024/1689). Annex III enumerates the high-risk
AI system categories that trigger the obligations in Articles 9 through 15.

This schema is the admission criterion: an AI system that falls under any
Annex III category is subject to the full high-risk compliance regime.

Design constraints:
    - Closed taxonomy: Annex III categories + two terminal states only
    - All outputs derived from validated inputs only
    - Deterministic and reproducible outputs
    - All timestamps ISO8601 UTC

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Annex III
    - Article 6 (classification rules) and Article 5 (prohibited practices)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Annex III Category -- Closed taxonomy enum
# ---------------------------------------------------------------------------

class AnnexIIICategory(str, Enum):
    """
    Closed taxonomy of high-risk AI system categories under EU AI Act Annex III.

    Values:
        BIOMETRIC              -- Annex III(1): Biometrics
        CRITICAL_INFRASTRUCTURE -- Annex III(2): Critical infrastructure
        EDUCATION              -- Annex III(3): Education and vocational training
        EMPLOYMENT             -- Annex III(4): Employment and workers management
        ESSENTIAL_SERVICES    -- Annex III(5): Essential services and public utilities
        LAW_ENFORCEMENT       -- Annex III(6): Law enforcement
        MIGRATION_ASYLUM       -- Annex III(7): Migration, asylum, and border management
        JUSTICE_DEMOCRATIC    -- Annex III(8): Administration of justice and democratic processes

    Terminal states (not high-risk):
        NOT_HIGH_RISK          -- Explicitly evaluated; does not fall under any Annex III category
        UNCLASSIFIABLE         -- Cannot determine classification from provided information; human review required

    Note: This taxonomy is specific to EU AI Act Annex III. It is independent
          of Brazil PL-2338/2023 risk levels.
    """
    BIOMETRIC = "biometric"
    CRITICAL_INFRASTRUCTURE = "critical_infrastructure"
    EDUCATION = "education"
    EMPLOYMENT = "employment"
    ESSENTIAL_SERVICES = "essential_services"
    LAW_ENFORCEMENT = "law_enforcement"
    MIGRATION_ASYLUM = "migration_asylum"
    JUSTICE_DEMOCRATIC = "justice_democratic"
    NOT_HIGH_RISK = "not_high_risk"
    UNCLASSIFIABLE = "unclassifiable"


# Frozen set of all Annex III high-risk categories (excludes terminal states)
ANNEX_III_CATEGORIES: frozenset[AnnexIIICategory] = frozenset({
    AnnexIIICategory.BIOMETRIC,
    AnnexIIICategory.CRITICAL_INFRASTRUCTURE,
    AnnexIIICategory.EDUCATION,
    AnnexIIICategory.EMPLOYMENT,
    AnnexIIICategory.ESSENTIAL_SERVICES,
    AnnexIIICategory.LAW_ENFORCEMENT,
    AnnexIIICategory.MIGRATION_ASYLUM,
    AnnexIIICategory.JUSTICE_DEMOCRATIC,
})

# Frozen set of terminal (non-high-risk) states
_TERMINAL_STATES: frozenset[AnnexIIICategory] = frozenset({
    AnnexIIICategory.NOT_HIGH_RISK,
    AnnexIIICategory.UNCLASSIFIABLE,
})


# ---------------------------------------------------------------------------
# Annex III Bullet Registry
# ---------------------------------------------------------------------------

# Literal Annex III bullet text with exact regulatory citations.
# Each entry: (bullet_ref, category, bullet_text)
# bullet_ref format: "Annex III(n)(a)" -- matches regulatory numbering
_ANEX_III_BULLETS: list[tuple[str, AnnexIIICategory, str]] = [
    # Annex III(1) -- Biometrics
    (
        "Annex III(1)(a)",
        AnnexIIICategory.BIOMETRIC,
        "AI systems intended to be used for real-time remote biometric identification of natural persons "
        "in publicly accessible spaces, where the identification is used for the purpose of - "
        "(i) prevention, investigation, detection or prosecution of criminal offences; "
        "(ii) safeguarding of public security; "
        "(iii) immigration control; "
        "(iv) border management.",
    ),
    (
        "Annex III(1)(b)",
        AnnexIIICategory.BIOMETRIC,
        "AI systems intended to be used for biometric categorisation of natural persons "
        "in the following areas: "
        "(i) education and vocational training; "
        "(ii) employment and workers management; "
        "(iii) essential services and public utilities; "
        "(iv) law enforcement; "
        "(v) migration, asylum and border management; "
        "(vi) administration of justice and democratic processes.",
    ),
    (
        "Annex III(1)(c)",
        AnnexIIICategory.BIOMETRIC,
        "AI systems intended to be used for emotion recognition of natural persons.",
    ),
    # Annex III(2) -- Critical infrastructure
    (
        "Annex III(2)",
        AnnexIIICategory.CRITICAL_INFRASTRUCTURE,
        "AI systems intended to be used as safety components in the management and operation of "
        "critical infrastructure, including in particular: "
        "(i) digital infrastructure; "
        "(ii) utilities; "
        "(iii) transportation; "
        "(iv) healthcare; "
        "(v) water, gas, heating, electricity; "
        "(vi) chemicals; "
        "(vii) nuclear; "
        "(viii) finance and insurance; "
        "(ix) food supply chain; "
        "(x) postal services and courier services.",
    ),
    # Annex III(3) -- Education and vocational training
    (
        "Annex III(3)(a)",
        AnnexIIICategory.EDUCATION,
        "AI systems intended to be used for the determination of access, admission, assignment, "
        "assessment, or classification of natural persons to education and vocational training "
        "institutions, including in particular: "
        "(i) primary and secondary education; "
        "(ii) higher education; "
        "(iii) vocational training; "
        "(iv) professional development and continuing education.",
    ),
    (
        "Annex III(3)(b)",
        AnnexIIICategory.EDUCATION,
        "AI systems intended to be used for the assessment of learning outcomes, including in particular: "
        "(i) assessment of knowledge, skills, competencies, or capabilities; "
        "(ii) assessment of pedagogical outcomes; "
        "(iii) detection of cheating or plagiarism in educational contexts.",
    ),
    (
        "Annex III(3)(c)",
        AnnexIIICategory.EDUCATION,
        "AI systems intended to be used for assessing the appropriate level of education that "
        "a natural person will receive or will be able to access, including in particular: "
        "(i) determination of educational track or stream placement; "
        "(ii) assessment of academic progression eligibility; "
        "(iii) classification of natural persons by educational attainment level.",
    ),
    (
        "Annex III(3)(d)",
        AnnexIIICategory.EDUCATION,
        "AI systems intended to be used for the monitoring and detection of prohibited behaviour "
        "of natural persons in educational and vocational training contexts, including in particular: "
        "(i) detection of cheating or academic dishonesty during examinations; "
        "(ii) monitoring of student conduct and disciplinary infractions.",
    ),
    # Annex III(4) -- Employment and workers management
    (
        "Annex III(4)(a)",
        AnnexIIICategory.EMPLOYMENT,
        "AI systems intended to be used for recruitment, selection, or promotion decisions, including: "
        "(i) drafting job descriptions and vacancy notices; "
        "(ii) screening and ranking of candidates; "
        "(iii) interview scheduling and evaluation; "
        "(iv) decision on hiring, promotion, or termination.",
    ),
    (
        "Annex III(4)(b)",
        AnnexIIICategory.EMPLOYMENT,
        "AI systems intended to be used for making decisions affecting work-related relationships "
        "of natural persons, including in particular: "
        "(i) task allocation and workforce scheduling; "
        "(ii) monitoring and evaluation of performance; "
        "(iii) productivity measurement; "
        "(iv) discipline and termination decisions.",
    ),
    # Annex III(5) -- Essential services and public utilities
    (
        "Annex III(5)(a)",
        AnnexIIICategory.ESSENTIAL_SERVICES,
        "AI systems intended to be used by or on behalf of public authorities for the assessment "
        "of eligibility of natural persons for essential public assistance benefits and services, "
        "including in particular: "
        "(i) determination of eligibility for social security benefits; "
        "(ii) assessment of entitlement to public welfare programmes; "
        "(iii) classification of natural persons for public housing or healthcare access.",
    ),
    (
        "Annex III(5)(b)",
        AnnexIIICategory.ESSENTIAL_SERVICES,
        "AI systems intended to be used for the assessment of creditworthiness or the establishment "
        "of a credit score of natural persons, including in particular: "
        "(i) credit scoring and creditworthiness evaluation; "
        "(ii) financial risk assessment for lending decisions; "
        "(iii) credit history analysis and rating.",
    ),
    (
        "Annex III(5)(c)",
        AnnexIIICategory.ESSENTIAL_SERVICES,
        "AI systems intended to be used for risk assessment and pricing in relation to natural "
        "persons in the case of life and health insurance, including in particular: "
        "(i) risk assessment for life insurance underwriting; "
        "(ii) pricing of health insurance products; "
        "(iii) assessment of insurance claims.",
    ),
    (
        "Annex III(5)(d)",
        AnnexIIICategory.ESSENTIAL_SERVICES,
        "AI systems intended to be used for the evaluation and classification of emergency calls "
        "of natural persons, including in particular: "
        "(i) dispatch and routing of emergency first response services; "
        "(ii) prioritisation of emergency calls; "
        "(iii) triage of emergency medical or police services.",
    ),
    # Annex III(6) -- Law enforcement
    (
        "Annex III(6)(a)",
        AnnexIIICategory.LAW_ENFORCEMENT,
        "AI systems intended to be used by law enforcement authorities for the assessment of "
        "the risk of a natural person becoming a victim of criminal offences.",
    ),
    (
        "Annex III(6)(b)",
        AnnexIIICategory.LAW_ENFORCEMENT,
        "AI systems intended to be used by law enforcement authorities as polygraphs and similar tools "
        "for the purpose of detecting deception or truthfulness of natural persons in the course of "
        "criminal investigations or proceedings.",
    ),
    (
        "Annex III(6)(c)",
        AnnexIIICategory.LAW_ENFORCEMENT,
        "AI systems intended to be used by law enforcement authorities for the evaluation of "
        "evidence and the reliability of evidence in the course of investigation or prosecution "
        "of criminal offences.",
    ),
    (
        "Annex III(6)(d)",
        AnnexIIICategory.LAW_ENFORCEMENT,
        "AI systems intended to be used by law enforcement authorities for the assessment of "
        "the risk of a natural person reoffending or the risk of recidivism, for the purpose "
        "of sentencing, pre-trial detention, or conditional release decisions.",
    ),
    (
        "Annex III(6)(e)",
        AnnexIIICategory.LAW_ENFORCEMENT,
        "AI systems intended to be used by law enforcement authorities for profiling of natural "
        "persons in the course of detection, investigation, or prosecution of criminal offences.",
    ),
    # Annex III(7) -- Migration, asylum, and border management
    (
        "Annex III(7)(a)",
        AnnexIIICategory.MIGRATION_ASYLUM,
        "AI systems intended to be used by competent public authorities or on behalf of "
        "competent public authorities as polygraphs and similar tools for the purpose of "
        "detecting deception or truthfulness of natural persons in the context of migration, "
        "asylum, or border management.",
    ),
    (
        "Annex III(7)(b)",
        AnnexIIICategory.MIGRATION_ASYLUM,
        "AI systems intended to be used by competent public authorities or on behalf of "
        "competent public authorities for the assessment of a risk, including a security risk, "
        "a risk of irregular migration, or a health risk, posed by a natural person who "
        "intends to enter or has entered into the territory of a Member State.",
    ),
    (
        "Annex III(7)(c)",
        AnnexIIICategory.MIGRATION_ASYLUM,
        "AI systems intended to be used by competent public authorities or on behalf of "
        "competent public authorities for the examination of applications for asylum, visa, "
        "or residence permits and for associated complaints, including in particular: "
        "(i) assessment of the credibility and eligibility of applicants; "
        "(ii) processing of asylum or visa applications and related documentation.",
    ),
    (
        "Annex III(7)(d)",
        AnnexIIICategory.MIGRATION_ASYLUM,
        "AI systems intended to be used by competent public authorities or on behalf of "
        "competent public authorities for the detection, recognition, or identification of "
        "natural persons in the context of migration, asylum, or border management, "
        "including in particular: "
        "(i) detection of fraudulent documents; "
        "(ii) identification of persons of interest; "
        "(iii) monitoring of borders and entry/exit points.",
    ),
    # Annex III(8) -- Administration of justice and democratic processes
    (
        "Annex III(8)(a)",
        AnnexIIICategory.JUSTICE_DEMOCRATIC,
        "AI systems intended to be used for the purpose of assisting public authorities in "
        "judicial and administrative proceedings, including in particular: "
        "(i) legal research and case analysis; "
        "(ii) decision support for judicial officers; "
        "(iii) administrative decision-making in legal contexts.",
    ),
    (
        "Annex III(8)(b)",
        AnnexIIICategory.JUSTICE_DEMOCRATIC,
        "AI systems intended to be used for the purpose of influencing the outcome of elections "
        "or referenda or the behaviour of natural persons in the exercise of their political "
        "rights, including in particular: "
        "(i) targeting or tailoring political advertising; "
        "(ii) influencing voter opinion; "
        "(iii) manipulation of democratic processes.",
    ),
]


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class AnnexIIIClassificationError(ValueError):
    """
    Raised when Annex III classification fails.

    Triggers:
        - Invalid or missing use-case descriptor
        - Classification engine receives null/empty input
        - Classification determination cannot be made from provided data
        - Attempt to use Annex III category outside closed taxonomy
    """


class AnnexIIITaxonomyExtensionError(AnnexIIIClassificationError):
    """
    Raised when attempting to extend the closed Annex III taxonomy.

    The EU AI Act Annex III taxonomy is CLOSED. Any attempt to add custom
    categories or modify the category enum must be rejected.
    """


# ---------------------------------------------------------------------------
# Prohibited System Result (Art 5 gate)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProhibitedSystemResult:
    """
    Immutable record of Article 5 prohibited system determination.

    Art 5 prohibited AI systems are banned outright and are not subject to
    Annex III classification. This check MUST run before Annex III evaluation.

    Fields:
        system_id:        Unique identifier of the AI system being assessed.
        prohibited:       True if the system falls under an Art 5 prohibition.
        art5_bullet_ref:  The specific Art 5 provision that applies, if prohibited.
                          None if the system is not prohibited.
        evaluated_at:     ISO8601 UTC timestamp of the evaluation.

    Admissibility rules:
        - prohibited=True is a terminal state; do not proceed to Annex III
        - art5_bullet_ref is required when prohibited=True
        - evaluated_at must be ISO8601 UTC
    """
    system_id: str
    prohibited: bool
    art5_bullet_ref: Optional[str]
    evaluated_at: str

    def __post_init__(self) -> None:
        if self.prohibited and self.art5_bullet_ref is None:
            raise AnnexIIIClassificationError(
                "art5_bullet_ref is required when prohibited=True"
            )

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "prohibited": self.prohibited,
            "art5_bullet_ref": self.art5_bullet_ref,
            "evaluated_at": self.evaluated_at,
        }


# ---------------------------------------------------------------------------
# Annex III Classification Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AnnexIIIClassificationResult:
    """
    Immutable record of EU AI Act Annex III high-risk classification.

    This is the primary classification result for admission to the high-risk
    regime. It MUST be produced before any Article 9-15 engine activates.

    Fields:
        system_id:            Unique identifier of the AI system being classified.
        category:             AnnexIIICategory classification (8 Annex III categories
                              or one of two terminal states).
        bullet_ref:           The specific Annex III bullet provision that applies,
                              e.g. "Annex III(1)(a)". None for terminal states.
        classification_basis: Human-readable explanation of the classification rationale.
        evaluated_at:         ISO8601 UTC timestamp of classification.

    Admissibility rules:
        - category MUST be from the closed AnnexIIICategory taxonomy
        - if category is a high-risk Annex III category, bullet_ref must not be None
        - if category is NOT_HIGH_RISK or UNCLASSIFIABLE, bullet_ref may be None
        - evaluated_at must be ISO8601 UTC
        - All fields derived from validated inputs only
    """
    system_id: str
    category: AnnexIIICategory
    bullet_ref: Optional[str]
    classification_basis: str
    evaluated_at: str

    def __post_init__(self) -> None:
        # Enforce closed taxonomy
        if self.category not in AnnexIIICategory:
            raise AnnexIIITaxonomyExtensionError(
                f"category '{self.category}' is not in Annex III closed taxonomy"
            )

        # Enforce bullet_ref for high-risk categories when a bullet was matched
        # If bullet_ref is None, the classification_basis must indicate human review is required
        if self.category in ANNEX_III_CATEGORIES and self.bullet_ref is None:
            if "human review is required" not in self.classification_basis.lower():
                raise AnnexIIIClassificationError(
                    f"bullet_ref is required for high-risk category '{self.category}' "
                    "unless classification_basis explicitly states that human review is required"
                )

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "category": self.category.value,
            "bullet_ref": self.bullet_ref,
            "classification_basis": self.classification_basis,
            "evaluated_at": self.evaluated_at,
        }