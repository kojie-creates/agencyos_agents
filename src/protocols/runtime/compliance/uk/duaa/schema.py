"""
WQ-UNI-454 — UK DUAA Section 80 Schema.

Data types, enums, and result records for the UK Data (Use and Access) Act 2025
automated decision-making framework, covering Articles 22A-22D.

References:
    - UK DUAA 2025 Section 80 (https://www.legislation.gov.uk/ukpga/2025/18/section/80/enacted)
    - UK GDPR Articles 22A-22D as amended by DUAA Section 80
    - DPA 2018 Parts 3 & 4 parallel amendments (Sections 50A-50D, 96-97)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class DecisionType(str, Enum):
    """
    Types of automated decision under UK DUAA Section 80.

    References:
        - Art 22A(1): decisions based solely on automated processing
        - Art 22A(2): profiling that produces legal or similarly significant effects
    """
    solely_automated = "solely_automated"
    profiling_significant = "profiling_significant"
    mixed_human_involvement = "mixed_human_involvement"


class SignificantDecisionType(str, Enum):
    """
    Categories of significant decision under Art 22A(6).

    References:
        - Art 22A(6): Secretary of State may define categories of significant decision
    """
    financial_capacity = "financial_capacity"
    educational_records = "educational_records"
    health_outcomes = "health_outcomes"
    employment_opportunity = "employment_opportunity"
    access_to_services = "access_to_services"
    criminal_justice = "criminal_justice"
    immigration_status = "immigration_status"
    other_statutory = "other_statutory"


class SafeguardType(str, Enum):
    """
    Mandatory safeguards under Art 22C(1).

    References:
        - Art 22C(1)(a): right to information about the decision
        - Art 22C(1)(b): right to make representations
        - Art 22C(1)(c): right to human intervention
        - Art 22C(1)(d): right to contest the decision
    """
    information = "information"
    representations = "representations"
    human_intervention = "human_intervention"
    contest = "contest"


class SafeguardStatus(str, Enum):
    """Implementation status of a single safeguard."""
    implemented = "implemented"
    partial = "partial"
    missing = "missing"


class SpecialCategoryRestriction(str, Enum):
    """
    Restriction levels for special category data processing (Art 22B).

    References:
        - Art 22B(1): prohibition on ADM based on special category data
        - Art 22B(2): exceptions for explicit consent or substantial public interest
    """
    prohibited = "prohibited"
    permitted_explicit_consent = "permitted_explicit_consent"
    permitted_public_interest = "permitted_public_interest"
    not_applicable = "not_applicable"


class SpecialPublicInterestCondition(str, Enum):
    """
    DPA 2018 Schedule 1 Part 2 -- substantial public interest conditions
    for processing special category data under UK GDPR Art 22B(2)(b).

    References:
        - UK GDPR Art 22B(2)(b) as amended by DUAA Section 80
        - DPA 2018 Schedule 1 Part 2, paragraphs 1-28
    """
    # Para 1
    statutory_and_government_purposes = "statutory_and_government_purposes"
    # Para 2
    equality_of_opportunity_or_treatment = "equality_of_opportunity_or_treatment"
    # Para 3
    racial_and_ethnic_diversity_at_senior_levels = "racial_and_ethnic_diversity_at_senior_levels"
    # Para 4
    preventing_or_detecting_unlawful_acts = "preventing_or_detecting_unlawful_acts"
    # Para 5
    protecting_public_against_dishonesty = "protecting_public_against_dishonesty"
    # Para 6
    regulatory_requirements_unlawful_acts = "regulatory_requirements_unlawful_acts"
    # Para 7
    journalism_academia_literature_art = "journalism_academia_literature_art"
    # Para 8
    preventing_fraud = "preventing_fraud"
    # Para 9
    suspicion_terrorist_financing_money_laundering = "suspicion_terrorist_financing_money_laundering"
    # Para 10
    support_disability_or_medical_condition = "support_disability_or_medical_condition"
    # Para 11
    counselling = "counselling"
    # Para 12
    safeguarding_children_at_risk = "safeguarding_children_at_risk"
    # Para 13
    safeguarding_economic_wellbeing = "safeguarding_economic_wellbeing"
    # Para 14
    insurance = "insurance"
    # Para 15
    occupational_pensions = "occupational_pensions"
    # Para 16
    political_parties = "political_parties"
    # Para 17
    elected_representatives_responding = "elected_representatives_responding"
    # Para 18
    disclosures_to_elected_representatives = "disclosures_to_elected_representatives"
    # Para 19
    informing_elected_reps_about_prisoners = "informing_elected_reps_about_prisoners"
    # Para 20
    publication_of_legal_judgments = "publication_of_legal_judgments"
    # Para 21
    anti_doping_in_sport = "anti_doping_in_sport"
    # Para 22
    standards_of_behaviour_in_sport = "standards_of_behaviour_in_sport"
    # Para 23
    historical_convictions = "historical_convictions"
    # Para 24
    not_for_profit_bodies = "not_for_profit_bodies"
    # Para 25
    research = "research"
    # Para 26
    archiving_in_public_interest = "archiving_in_public_interest"
    # Para 27
    data_subject_expectations = "data_subject_expectations"
    # Para 28
    other_statutory_functions = "other_statutory_functions"


class DUAAAssessmentVerdict(str, Enum):
    """Overall assessment verdict for a DUAA evaluation."""
    compliant = "compliant"
    non_compliant = "non_compliant"
    out_of_scope = "out_of_scope"
    incomplete = "incomplete"


class CompetentAuthority(str, Enum):
    """
    DPA 2018 Schedule 7 — competent authorities for law enforcement processing.

    References:
        - DPA 2018 Part 3 §50A(2): decision by a competent authority
        - DPA 2018 Schedule 7: list of competent authorities
    """
    police_force = "police_force"
    nca = "nca"
    hmrc = "hmrc"
    sfo = "sfo"
    fca = "fca"
    immigration_enforcement = "immigration_enforcement"
    border_force = "border_force"
    crowns_prosecution = "crowns_prosecution"
    other_competent = "other_competent"


class IntelligenceService(str, Enum):
    """
    DPA 2018 Part 4 s.82(1) — intelligence services.

    References:
        - DPA 2018 Part 4 s.82(1): definition of "intelligence service"
        - DUAA Section 80 amendments to Part 4 ss.96-97
    """
    mi5 = "mi5"
    mi6 = "mi6"
    gchq = "gchq"
    other_intelligence = "other_intelligence"


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SafeguardAssessment:
    """
    Assessment of a single Art 22C safeguard.

    Fields:
        safeguard_type: The type of safeguard assessed.
        status:         Implementation status.
        details:        Human-readable description of the safeguard provision.
        evidence_ref:   Optional reference to supporting evidence.
    """
    safeguard_type: SafeguardType
    status: SafeguardStatus
    details: str = ""
    evidence_ref: str = ""


@dataclass(frozen=True)
class Art22BAssessment:
    """
    Assessment of Art 22B special category data restrictions.

    Fields:
        restriction:     The applicable restriction level.
        has_special_data: Whether the decision involves special category data.
        condition_code:  DPA 2018 Schedule 1 Part 2 condition, if public interest.
        lawful_basis:    The lawful basis if processing is permitted.
        details:         Human-readable explanation.
    """
    restriction: SpecialCategoryRestriction
    has_special_data: bool
    condition_code: Optional[SpecialPublicInterestCondition] = None
    lawful_basis: str = ""
    details: str = ""


@dataclass(frozen=True)
class ScopeDetermination:
    """
    Result of scope assessment under Art 22A.

    Fields:
        in_scope:                  Whether the decision falls within DUAA scope.
        decision_type:             The type of automated decision.
        is_significant_decision:   Whether it is a significant decision.
        meaningful_human_involvement: Whether meaningful human involvement exists.
        details:                   Human-readable explanation.
    """
    in_scope: bool
    decision_type: Optional[DecisionType] = None
    is_significant_decision: Optional[bool] = None
    meaningful_human_involvement: Optional[bool] = None
    details: str = ""


@dataclass(frozen=True)
class DUAAAssessmentResult:
    """
    Complete assessment result for UK DUAA Section 80 compliance.

    Fields:
        assessment_id:      Unique identifier.
        assessed_at:        ISO8601 UTC timestamp.
        scope:              Scope determination under Art 22A.
        special_data:       Art 22B special category data assessment.
        safeguards:         List of Art 22C safeguard assessments.
        secretary_regulations: Tuple of SecretaryOfStateRegulations records from Art 22D SI registry. Empty tuple if no regulations in force.
        verdict:            Overall compliance verdict.
        summary:            Human-readable summary.
    """
    assessment_id: str = field(default_factory=lambda: f"duaa-{uuid.uuid4().hex[:12]}")
    assessed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    scope: ScopeDetermination = ScopeDetermination(in_scope=False, details="Not assessed")
    special_data: Art22BAssessment = field(
        default_factory=lambda: Art22BAssessment(
            restriction=SpecialCategoryRestriction.not_applicable,
            has_special_data=False,
        )
    )
    safeguards: tuple[SafeguardAssessment, ...] = field(default_factory=tuple)
    secretary_regulations: tuple = field(default_factory=tuple)
    verdict: DUAAAssessmentVerdict = DUAAAssessmentVerdict.incomplete
    summary: str = ""


@dataclass(frozen=True)
class DPA2018Part3ScopeResult:
    """
    Scope determination under DPA 2018 Part 3 §50A.

    Fields:
        in_scope: Whether the decision falls within Part 3 scope.
        competent_authority: The competent authority performing processing, if any.
        law_enforcement_purpose: Whether processing has a law enforcement purpose.
        decision_type: The type of automated decision.
        is_significant_decision: Whether it is a significant decision.
        meaningful_human_involvement: Whether meaningful human involvement exists.
        details: Human-readable explanation.
    """
    in_scope: bool
    competent_authority: Optional[CompetentAuthority] = None
    law_enforcement_purpose: Optional[bool] = None
    decision_type: Optional[DecisionType] = None
    is_significant_decision: Optional[bool] = None
    meaningful_human_involvement: Optional[bool] = None
    details: str = ""


@dataclass(frozen=True)
class DPA2018Part3SpecialData:
    """
    Assessment of §50B special category data restrictions for law enforcement.

    Fields:
        restriction: The applicable restriction level.
        has_special_data: Whether the decision involves special category data.
        schedule8_condition: DPA 2018 Schedule 8 condition for law enforcement.
        details: Human-readable explanation.
    """
    restriction: SpecialCategoryRestriction
    has_special_data: bool
    schedule8_condition: str = ""
    details: str = ""


@dataclass(frozen=True)
class DPA2018Part4ScopeResult:
    """
    Scope determination under DPA 2018 Part 4 s.96.

    Fields:
        in_scope: Whether the decision falls within Part 4 scope.
        intelligence_service: The intelligence service performing processing, if any.
        national_security_purpose: Whether processing has a national security purpose.
        decision_type: The type of automated decision.
        is_significant_decision: Whether it is a significant decision.
        meaningful_human_involvement: Whether meaningful human involvement exists.
        details: Human-readable explanation.
    """
    in_scope: bool
    intelligence_service: Optional[IntelligenceService] = None
    national_security_purpose: Optional[bool] = None
    decision_type: Optional[DecisionType] = None
    is_significant_decision: Optional[bool] = None
    meaningful_human_involvement: Optional[bool] = None
    details: str = ""


@dataclass(frozen=True)
class DPA2018Part4SpecialData:
    """
    Assessment of special category data restrictions for intelligence services
    under DPA 2018 Part 4 ss.96-97 / s.110.

    Fields:
        restriction: The applicable restriction level.
        has_special_data: Whether the decision involves special category data.
        national_security_exemption: The s.110(1) national security exemption, if invoked.
        section_110_safeguards: Whether s.110(2) safeguards are present.
        details: Human-readable explanation.
    """
    restriction: SpecialCategoryRestriction
    has_special_data: bool
    national_security_exemption: str = ""
    section_110_safeguards: bool = False
    details: str = ""


# ---------------------------------------------------------------------------
# Error classes
# ---------------------------------------------------------------------------

class DUAAError(Exception):
    """Base error for UK DUAA compliance assessment failures."""
    failure_mode: str = "DUAA_ASSESSMENT_FAILURE"


class DUAAIncompleteError(DUAAError):
    """Raised when required assessment inputs are missing."""
    failure_mode: str = "DUAA_ASSESSMENT_INCOMPLETE"
