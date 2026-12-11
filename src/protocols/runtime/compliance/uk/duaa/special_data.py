"""
WQ-UNI-454 — UK DUAA Section 80 Special Category Data (Art 22B).

Implements restrictions on automated decision-making based on special category
data under Article 22B.

References:
    - Art 22B(1): prohibition on ADM based on special category data
    - Art 22B(2)(a): exception for explicit consent
    - Art 22B(2)(b): exception for substantial public interest
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.uk.duaa.schema import (
    Art22BAssessment,
    SpecialCategoryRestriction,
    SpecialPublicInterestCondition,
)


# DPA 2018 Schedule 1 Part 2 paragraph numbers for each condition.
_SPI_CONDITION_PARA: dict[SpecialPublicInterestCondition, int] = {
    SpecialPublicInterestCondition.statutory_and_government_purposes: 1,
    SpecialPublicInterestCondition.equality_of_opportunity_or_treatment: 2,
    SpecialPublicInterestCondition.racial_and_ethnic_diversity_at_senior_levels: 3,
    SpecialPublicInterestCondition.preventing_or_detecting_unlawful_acts: 4,
    SpecialPublicInterestCondition.protecting_public_against_dishonesty: 5,
    SpecialPublicInterestCondition.regulatory_requirements_unlawful_acts: 6,
    SpecialPublicInterestCondition.journalism_academia_literature_art: 7,
    SpecialPublicInterestCondition.preventing_fraud: 8,
    SpecialPublicInterestCondition.suspicion_terrorist_financing_money_laundering: 9,
    SpecialPublicInterestCondition.support_disability_or_medical_condition: 10,
    SpecialPublicInterestCondition.counselling: 11,
    SpecialPublicInterestCondition.safeguarding_children_at_risk: 12,
    SpecialPublicInterestCondition.safeguarding_economic_wellbeing: 13,
    SpecialPublicInterestCondition.insurance: 14,
    SpecialPublicInterestCondition.occupational_pensions: 15,
    SpecialPublicInterestCondition.political_parties: 16,
    SpecialPublicInterestCondition.elected_representatives_responding: 17,
    SpecialPublicInterestCondition.disclosures_to_elected_representatives: 18,
    SpecialPublicInterestCondition.informing_elected_reps_about_prisoners: 19,
    SpecialPublicInterestCondition.publication_of_legal_judgments: 20,
    SpecialPublicInterestCondition.anti_doping_in_sport: 21,
    SpecialPublicInterestCondition.standards_of_behaviour_in_sport: 22,
    SpecialPublicInterestCondition.historical_convictions: 23,
    SpecialPublicInterestCondition.not_for_profit_bodies: 24,
    SpecialPublicInterestCondition.research: 25,
    SpecialPublicInterestCondition.archiving_in_public_interest: 26,
    SpecialPublicInterestCondition.data_subject_expectations: 27,
    SpecialPublicInterestCondition.other_statutory_functions: 28,
}


def _para_number(condition: SpecialPublicInterestCondition) -> int:
    """Return the DPA 2018 Sch 1 Pt 2 paragraph number for a condition."""
    return _SPI_CONDITION_PARA[condition]


def assess_special_category(
    has_special_data: bool,
    *,
    has_explicit_consent: bool = False,
    has_public_interest_basis: bool = False,
    public_interest_condition: Optional[SpecialPublicInterestCondition] = None,
    lawful_basis: str = "",
) -> Art22BAssessment:
    """
    Assess Art 22B restrictions on special category data processing.

    Args:
        has_special_data: Whether the decision involves special category data.
        has_explicit_consent: Whether explicit consent has been obtained (Art 22B(2)(a)).
        has_public_interest_basis: Whether processing is for substantial public
            interest (Art 22B(2)(b)).
        public_interest_condition: The DPA 2018 Sch 1 Pt 2 condition relied upon.
            Required when has_public_interest_basis is True.
        lawful_basis: Description of the lawful basis relied upon.

    Returns:
        Art22BAssessment with the applicable restriction level.

    Raises:
        ValueError: If has_special_data is True but neither exception is provided,
            or if has_public_interest_basis is True but public_interest_condition
            is None.
    """
    if not has_special_data:
        return Art22BAssessment(
            restriction=SpecialCategoryRestriction.not_applicable,
            has_special_data=False,
            details="No special category data involved in the decision",
        )

    if has_explicit_consent:
        return Art22BAssessment(
            restriction=SpecialCategoryRestriction.permitted_explicit_consent,
            has_special_data=True,
            lawful_basis=lawful_basis or "Explicit consent (Art 22B(2)(a))",
            details="Processing permitted under explicit consent exception",
        )

    if has_public_interest_basis:
        if public_interest_condition is None:
            raise ValueError(
                "public_interest_condition is required when "
                "has_public_interest_basis=True. "
                "Must be a DPA 2018 Schedule 1 Part 2 condition."
            )
        para = _para_number(public_interest_condition)
        return Art22BAssessment(
            restriction=SpecialCategoryRestriction.permitted_public_interest,
            has_special_data=True,
            condition_code=public_interest_condition,
            lawful_basis=lawful_basis or (
                f"Substantial public interest (Art 22B(2)(b), "
                f"DPA 2018 Sch 1 Pt 2 Para {para})"
            ),
            details=f"Processing permitted under substantial public interest "
                    f"exception: {public_interest_condition.value}",
        )

    return Art22BAssessment(
        restriction=SpecialCategoryRestriction.prohibited,
        has_special_data=True,
        details="Special category data ADM without lawful basis — prohibited under Art 22B(1)",
    )
