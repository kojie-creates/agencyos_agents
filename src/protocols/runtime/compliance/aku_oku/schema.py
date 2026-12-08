"""
Aku/Oku Classification Schema — WQ-UNI-3087.

Defines the frozen dataclass types for the Aku/Oku Maori data governance
framework classification system.

A-category:  Things that can be acted upon under consent.
             Examples: clinical symptoms, medications, date of birth, face-as-image.
O-category:  Relationships of belonging that cannot be administered as property
             even with consent. Examples: moko kauae, iwi affiliation, whakapapa
             references, cultural identity markers.
AMBIGUOUS:   Cannot be classified from available metadata. Triggers stop-default
             and escalation for human-in-the-loop resolution.
EXCLUDED:    Data that must never enter AI processing. Hard-stop always.
             Added 2026-05-21 per InDA guardrail framework v0.5 (Lisa Pizzoni /
             Johnnie McDonald).

Design authority: WQ-UNI-3087 architect design
Authority: Lisa Pizzoni (InDA) — Aku/Oku framework, used with written permission
Updated: 2026-05-21 — InDA guardrail framework v0.5 + sovereign data foundation whitepaper
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


# ---------------------------------------------------------------------------
# AkuOkuCategory — structural data governance category enum
# ---------------------------------------------------------------------------

@enum.unique
class AkuOkuCategory(str, enum.Enum):
    """Structural data governance category under the Aku/Oku framework.

    A-category:  Things that can be acted upon under consent.
                 Examples: clinical symptoms, medications, date of birth, face-as-image.
    O-category:  Relationships of belonging that cannot be administered as property
                 even with consent. Examples: moko kauae, iwi affiliation, whakapapa
                 references, cultural identity markers.
    AMBIGUOUS:   Cannot be classified from available metadata. Triggers stop-default
                 and escalation for human-in-the-loop resolution.
    EXCLUDED:    Data that must never enter AI processing. Hard-stop in all contexts.
                 Examples: data explicitly excluded by InDA authority, data whose
                 consent basis has been revoked, data from prohibited sources.
    """
    A = "a"
    O = "o"
    AMBIGUOUS = "ambiguous"
    EXCLUDED = "excluded"


# ---------------------------------------------------------------------------
# ConsentBasis — who holds consent authority (InDA guardrail framework)
# ---------------------------------------------------------------------------

@enum.unique
class ConsentBasis(str, enum.Enum):
    """Who holds consent authority for a data element.

    Replaces the binary individual_consent boolean with a 6-tier model
    from the InDA guardrail framework v0.5.
    """
    INDIVIDUAL = "individual"
    WHANAU = "whanau"
    HAPU = "hapu"
    IWI = "iwi"
    INDA = "inda"
    PUBLIC = "public"


# ---------------------------------------------------------------------------
# Jurisdiction — where data may reside (InDA guardrail framework)
# ---------------------------------------------------------------------------

@enum.unique
class Jurisdiction(str, enum.Enum):
    """Jurisdictional boundary for a data element.

    From the InDA guardrail framework v0.5 and sovereign data foundation
    whitepaper. NZ-resident is the default for Maori data.
    """
    NZ_RESIDENT_ONLY = "nz_resident_only"
    NZ_SOVEREIGN_CLOUD = "nz_sovereign_cloud"
    OFFSHORE_PERMITTED = "offshore_permitted"


# ---------------------------------------------------------------------------
# PermittedAction — what actions are allowed on a data element
# ---------------------------------------------------------------------------

@enum.unique
class PermittedAction(str, enum.Enum):
    """Actions that may be permitted on a classified data element.

    From the InDA guardrail framework action x category matrix.
    Each field-level contract specifies which actions are allowed.
    """
    SUMMARISE = "summarise"
    GENERATE_REFERRAL = "generate_referral"
    EXTRACT_RISK_SIGNAL = "extract_risk_signal"
    SHARE_WITH_PUBLIC_AGENCY = "share_with_public_agency"
    USE_FOR_RESEARCH = "use_for_research"
    TRAIN_MODEL = "train_model"
    VIEW_RECORD = "view_record"


# ---------------------------------------------------------------------------
# Classification confidence threshold
# ---------------------------------------------------------------------------

CLASSIFICATION_CONFIDENCE_THRESHOLD = 0.8
"""Minimum confidence score for a definitive A or O classification.
Below this threshold, the classifier returns AMBIGUOUS.
EXCLUDED and O-category element types with explicit InDA specification
may bypass the threshold at classifier discretion."""


# ---------------------------------------------------------------------------
# FieldLevelContract — per-column authority metadata (InDA guardrail v0.5)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FieldLevelContract:
    """Per-column authority metadata contract from InDA field classification.

    Populated from the InDA-defined field classification schema before
    OBEXGATE enforcement. Maps to the dbt model contract fields described
    in the sovereign data foundation whitepaper §3.3.

    Attributes:
        consent_basis: Who holds consent authority (individual → public).
        permitted_actions: Which actions are allowed on this field.
        jurisdiction: Where this data may reside.
        retention_rule: Retention policy description.
        review_trigger: Event or interval that triggers authority review.
    """
    consent_basis: ConsentBasis = ConsentBasis.INDIVIDUAL
    permitted_actions: tuple[PermittedAction, ...] = ()
    jurisdiction: Jurisdiction = Jurisdiction.NZ_RESIDENT_ONLY
    retention_rule: str = ""
    review_trigger: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "consent_basis": self.consent_basis.value,
            "permitted_actions": [a.value for a in self.permitted_actions],
            "jurisdiction": self.jurisdiction.value,
            "retention_rule": self.retention_rule,
            "review_trigger": self.review_trigger,
        }


# ---------------------------------------------------------------------------
# AkuOkuClassificationResult — frozen dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AkuOkuClassificationResult:
    """Result of classifying a single data element under the Aku/Oku framework.

    When a data element has split content (e.g., a face photo that contains
    moko kauae), the result carries both the primary category and any secondary
    categories that trigger split handling.

    Attributes:
        data_element_id:        Unique identifier for the classified data element.
        primary_category:       The primary A/O/AMBIGUOUS/EXCLUDED classification.
        secondary_categories:   Additional categories detected. Non-empty when
                                split handling applies (e.g., primary=A, secondary=O).
        confidence:             Classification confidence score (0.0–1.0).
        classification_basis:   Human-readable description of why this
                                classification was made.
        requires_split_handling: True when secondary_categories differ from primary,
                                requiring separate handling paths for each category.
        requires_collective_authority: True when O-category content is present,
                                triggering dual-authority validation.
        field_contract:         Optional per-column authority metadata contract
                                from InDA field classification (guardrail v0.5).
        classified_at:          ISO8601 UTC timestamp of classification.
    """
    data_element_id: str
    primary_category: AkuOkuCategory
    secondary_categories: tuple[AkuOkuCategory, ...]
    confidence: float
    classification_basis: str
    requires_split_handling: bool
    requires_collective_authority: bool
    classified_at: str
    field_contract: Optional[FieldLevelContract] = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        result: dict[str, Any] = {
            "data_element_id": self.data_element_id,
            "primary_category": self.primary_category.value,
            "secondary_categories": [c.value for c in self.secondary_categories],
            "confidence": self.confidence,
            "classification_basis": self.classification_basis,
            "requires_split_handling": self.requires_split_handling,
            "requires_collective_authority": self.requires_collective_authority,
            "classified_at": self.classified_at,
        }
        if self.field_contract is not None:
            result["field_contract"] = self.field_contract.to_dict()
        return result


# ---------------------------------------------------------------------------
# SplitHandlingDirective — frozen dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SplitHandlingDirective:
    """Instructions for handling a data element that contains mixed A/O content.

    Produced by the classifier when requires_split_handling is True.
    Describes what parts are A-category, what parts are O-category, and what
    specific restrictions apply to O-category content.

    Attributes:
        data_element_id:    Unique identifier for the data element.
        a_content_description: Description of which parts are A-category.
        o_content_description: Description of which parts are O-category.
        o_restrictions:     Specific restrictions for O-category content.
                            Examples: "not_indexed", "not_enrolled",
                            "not_extracted_as_biometric".
        directive_issued_at: ISO8601 UTC timestamp.
    """
    data_element_id: str
    a_content_description: str
    o_content_description: str
    o_restrictions: tuple[str, ...]
    directive_issued_at: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "data_element_id": self.data_element_id,
            "a_content_description": self.a_content_description,
            "o_content_description": self.o_content_description,
            "o_restrictions": list(self.o_restrictions),
            "directive_issued_at": self.directive_issued_at,
        }


# ---------------------------------------------------------------------------
# AuthorityValidationResult — frozen dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuthorityValidationResult:
    """Result of authority validation for a classified data element.

    A-category: single authority check (individual consent only).
    O-category: dual-authority check (individual consent + collective/iwi authority).
    AMBIGUOUS:  always fails with stop-default.
    EXCLUDED:   always fails — hard-stop, no override.

    Attributes:
        data_element_id:            Unique identifier for the data element.
        category:                   The A/O/AMBIGUOUS/EXCLUDED category validated.
        individual_consent_granted: Whether individual consent was granted.
        collective_authority_granted: Whether collective authority was granted.
                                    None for A-category (not required).
        collective_authority_body:  Which body holds collective authority.
                                    None for A-category or when unresolved.
        consent_basis:              Which consent basis was used for validation
                                    (from InDA guardrail framework v0.5).
        jurisdiction_check:         Whether jurisdiction constraints are satisfied.
                                    None when no jurisdiction contract present.
        action_authorized:          Whether the requested action is permitted
                                    under the field-level contract. None when
                                    no contract or no action specified.
        authority_basis:            Description of authority grounding.
        validated_at:               ISO8601 UTC timestamp.
        passed:                     True iff all required authorities granted.
    """
    data_element_id: str
    category: AkuOkuCategory
    individual_consent_granted: bool
    collective_authority_granted: Optional[bool]
    collective_authority_body: Optional[str]
    authority_basis: str
    validated_at: str
    passed: bool
    consent_basis: Optional[ConsentBasis] = None
    jurisdiction_check: Optional[bool] = None
    action_authorized: Optional[bool] = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        result: dict[str, Any] = {
            "data_element_id": self.data_element_id,
            "category": self.category.value,
            "individual_consent_granted": self.individual_consent_granted,
            "collective_authority_granted": self.collective_authority_granted,
            "collective_authority_body": self.collective_authority_body,
            "authority_basis": self.authority_basis,
            "validated_at": self.validated_at,
            "passed": self.passed,
        }
        if self.consent_basis is not None:
            result["consent_basis"] = self.consent_basis.value
        if self.jurisdiction_check is not None:
            result["jurisdiction_check"] = self.jurisdiction_check
        if self.action_authorized is not None:
            result["action_authorized"] = self.action_authorized
        return result


# ---------------------------------------------------------------------------
# AkuOkuTraceRecord — frozen dataclass for PRISM-compatible trace
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AkuOkuTraceRecord:
    """PRISM-compatible trace record for an Aku/Oku governance decision.

    Produced for O-category and split-handling decisions to satisfy the
    attribution and independent auditability requirements from the Q4
    operational plan.

    Attributes:
        trace_id:               Unique trace identifier.
        data_element_id:        The classified data element.
        framework_name:         Always "aku_oku".
        framework_origin:       Attribution string citing InDA / Lisa Pizzoni.
        classification:         The AkuOkuClassificationResult dict.
        authority_result:       The AuthorityValidationResult dict.
        authority_body:         The collective authority body consulted, if any.
        traced_at:              ISO8601 UTC timestamp.
    """
    trace_id: str
    data_element_id: str
    framework_name: str
    framework_origin: str
    classification: dict[str, Any]
    authority_result: dict[str, Any]
    authority_body: Optional[str]
    traced_at: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "trace_id": self.trace_id,
            "data_element_id": self.data_element_id,
            "framework_name": self.framework_name,
            "framework_origin": self.framework_origin,
            "classification": self.classification,
            "authority_result": self.authority_result,
            "authority_body": self.authority_body,
            "traced_at": self.traced_at,
        }


# ---------------------------------------------------------------------------
# Default classification rules
# ---------------------------------------------------------------------------

#: Default classification mapping for well-known data element types.
#: Maps element_type -> (default_category, requires_split_detection, notes)
#: Updated 2026-05-21 with InDA guardrail framework v0.5 element types.
DEFAULT_CLASSIFICATION_RULES: dict[str, tuple[AkuOkuCategory, bool, str]] = {
    "face_photo": (
        AkuOkuCategory.A,
        True,
        "May contain O-category moko kauae content — requires split detection",
    ),
    "clinical_symptom": (
        AkuOkuCategory.A,
        False,
        "Clinical symptom data under consent",
    ),
    "medication": (
        AkuOkuCategory.A,
        False,
        "Medication data under consent",
    ),
    "date_of_birth": (
        AkuOkuCategory.A,
        False,
        "Date of birth under consent",
    ),
    "moko_kauae_image": (
        AkuOkuCategory.O,
        False,
        "Moko kauae is a taonga (treasure) — relationship of belonging",
    ),
    "iwi_affiliation": (
        AkuOkuCategory.O,
        False,
        "Iwi affiliation is a relationship of belonging",
    ),
    "hapu_affiliation": (
        AkuOkuCategory.O,
        False,
        "Hapu affiliation is a relationship of belonging (InDA guardrail v0.5)",
    ),
    "marae_affiliation": (
        AkuOkuCategory.O,
        False,
        "Marae affiliation carries cultural and relational significance (InDA guardrail v0.5)",
    ),
    "whakapapa_reference": (
        AkuOkuCategory.O,
        False,
        "Whakapapa references are relationships of belonging",
    ),
    "cultural_identity_marker": (
        AkuOkuCategory.O,
        False,
        "Cultural identity markers are relationships of belonging",
    ),
    "rohe_identifier": (
        AkuOkuCategory.O,
        False,
        "Tribal location or rohe identifiers — hold for iwi/hapu context (InDA guardrail v0.5)",
    ),
    "whanau_health_patterns": (
        AkuOkuCategory.O,
        False,
        "Whanau health patterns implicate others beyond individual (InDA guardrail v0.5)",
    ),
    "indigenous_population_health_insights": (
        AkuOkuCategory.O,
        False,
        "Indigenous population-level health insights — collective authority required (InDA guardrail v0.5)",
    ),
    "clinical_note": (
        AkuOkuCategory.AMBIGUOUS,
        True,
        "May contain O-category content — requires content analysis",
    ),
    "intake_form": (
        AkuOkuCategory.AMBIGUOUS,
        True,
        "Mixed content — requires field-level classification",
    ),
    "ai_inference_maori_health": (
        AkuOkuCategory.O,
        False,
        "AI inferences about Maori health outcomes — restricted oku, block or hard-stop (InDA guardrail v0.5)",
    ),
    "ai_generated_summary": (
        AkuOkuCategory.AMBIGUOUS,
        True,
        "AI-generated summaries may contain inferred oku content (InDA guardrail v0.5)",
    ),
    "free_text_clinical_notes": (
        AkuOkuCategory.AMBIGUOUS,
        True,
        "Free-text clinical notes — hold for review before AI use (InDA guardrail v0.5)",
    ),
    "public_census_data": (
        AkuOkuCategory.A,
        False,
        "Published census data — warn; hold if used for Maori-specific AI profiling (InDA guardrail v0.5)",
    ),
    "public_iwi_population_data": (
        AkuOkuCategory.O,
        False,
        "Public iwi population data from authorised sources — hold unless use aligns with source authority (InDA guardrail v0.5)",
    ),
}

#: Framework attribution string — must be recorded in all traces.
AKU_OKU_FRAMEWORK_ORIGIN = (
    "Aku/Oku data governance framework — Lisa Pizzoni (InDA), used with "
    "written permission. Embedded structurally in OBEXGATE enforcement. "
    "Updated 2026-05-21 per InDA guardrail framework v0.5 + sovereign data "
    "foundation whitepaper (Johnnie McDonald, dbt Labs)."
)
