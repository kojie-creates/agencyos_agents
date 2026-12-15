# coding: utf-8
"""
runtime/compliance/uk/schema.py -- WQ-UNI-225

UK Regulatory Layer Schema Definitions.

Four regulatory instruments covered:
  1. FCA AI/ML Guidance — Financial Conduct Authority guidance on AI/ML deployment
  2. PRA SS1/23 — Prudential Regulation Authority's Supervisory Statement on model risk
  3. UK GDPR — UK General Data Protection Regulation divergence from EU GDPR
  4. UK AI Safety Institute Alignment — Alignment with UK AI Safety Institute

This module is ADDITIVE — it does NOT modify EU AI Act, LGPD, or Brazil schemas.
All outputs are comparative/compliance overlay only.

Design constraints:
    - All schema types are frozen dataclasses
    - ImmutableEventLog event emission required for all state-changing operations
    - Typed failure modes follow *_FAILURE suffix pattern
    - UK GDPR is a separate legal regime, NOT a superset of EU GDPR
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# UK Regulatory Framework Enum
# ---------------------------------------------------------------------------


class UKRegulatoryFramework(str, enum.Enum):
    """
    Enumeration of UK regulatory frameworks covered by this layer.

    Values:
        FCA      — Financial Conduct Authority AI/ML guidance
        PRA      — Prudential Regulation Authority SS1/23 model risk
        UK_GDPR  — UK General Data Protection Regulation
        UK_AISI  — UK AI Safety Institute alignment
        UK_DUAA  — UK Data (Use and Access) Act 2025 Section 80 ADM
    """
    FCA = "FCA"
    PRA = "PRA"
    UK_GDPR = "UK_GDPR"
    UK_AISI = "UK_AISI"
    UK_DUAA = "UK_DUAA"
    UK_SMCR = "UK_SMCR"


# ---------------------------------------------------------------------------
# UK Regulatory Failure Types
# ---------------------------------------------------------------------------

#: Tuple of all UK-specific failure modes following *_FAILURE suffix pattern
UK_REGULATORY_FAILURE_TYPES: tuple[str, ...] = (
    "UK_REGULATORY_COMPLIANCE_FAILURE",      # General UK regulatory requirement not met
    "UK_FCA_REGISTRATION_MISSING",            # FCA-regulated entity deploying AI without registration
    "UK_FCA_CONSUMER_DUTY_BREACH",            # FCA Consumer Duty outcome not met
    "UK_PRA_MODEL_INVENTORY_INCOMPLETE",      # Model not in PRA inventory where required
    "UK_PRA_MODEL_VALIDATION_EXPIRED",        # PRA model validation past due date
    "UK_GDPR_DIVERGENCE_UNDOCUMENTED",        # UK GDPR divergence identified but not documented
    "UK_ICO_COMPLAINT_UNADDRESSED",          # ICO complaint response deadline breached
    "UK_AISI_ALIGNMENT_MISSING",              # System in scope for AISI alignment but no record
    "UK_CROSS_BORDER_TRANSFER_VIOLATION",    # UK GDPR cross-border transfer to non-adequate jurisdiction
    "UK_DUAA_COMPLIANCE_VIOLATION",          # UK DUAA Section 80 ADM non-compliance
    # WQ-UNI-3041: UK SMCR designation failure types
    "UK_SMCR_DESIGNATION_MISSING",            # Governed system has no SMF designation
    "UK_SMCR_DESIGNATION_INVALID",            # SMF function code is not recognised
    "UK_SMCR_DESIGNATION_DATE_ERROR",         # effective_from/effective_to date range invalid
    "UK_SMCR_HANDOVER_GAP",                   # Gap between effective_to and next designation
    "UK_SMCR_PRESCRIBED_RESPONSIBILITY_GAP",  # Required PR not allocated to any SMF
)


# ---------------------------------------------------------------------------
# FCA AI/ML Schema Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FCAAIRegistrationRecord:
    """
    FCA AI/ML deployment registration record.

    Required for FCA-regulated entities deploying AI/ML systems.
    Maps to FG21/1 Section 3 risk taxonomy.

    Fields:
        registration_id:     Unique FCA registration identifier
        system_id:          AI system being registered
        fca_firm_reference: FCA firm reference number (FRN)
        deployment_context:  "credit_scoring" | "claims_handling" | "fraud_detection" | "other"
        risk_classification: FCA risk tier: "low" | "medium" | "high"
        bias_assessment_ref: Reference to bias assessment record
        explainability_level: "high" | "medium" | "low"
        oversight_mechanism: "human_in_loop" | "human_in_command" | "automated"
        registered_at:      ISO8601 UTC
        registered_by:      FCA-regulated entity role
    """
    registration_id: str
    system_id: str
    fca_firm_reference: str
    deployment_context: str
    risk_classification: str
    bias_assessment_ref: str
    explainability_level: str
    oversight_mechanism: str
    registered_at: str
    registered_by: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_contexts = frozenset({"credit_scoring", "claims_handling", "fraud_detection", "other"})
        if self.deployment_context not in valid_contexts:
            raise ValueError(
                f"deployment_context must be one of {valid_contexts}, got '{self.deployment_context}'"
            )

        valid_risks = frozenset({"low", "medium", "high"})
        if self.risk_classification not in valid_risks:
            raise ValueError(
                f"risk_classification must be one of {valid_risks}, got '{self.risk_classification}'"
            )

        valid_explainability = frozenset({"high", "medium", "low"})
        if self.explainability_level not in valid_explainability:
            raise ValueError(
                f"explainability_level must be one of {valid_explainability}, got '{self.explainability_level}'"
            )

        valid_oversight = frozenset({"human_in_loop", "human_in_command", "automated"})
        if self.oversight_mechanism not in valid_oversight:
            raise ValueError(
                f"oversight_mechanism must be one of {valid_oversight}, got '{self.oversight_mechanism}'"
            )


@dataclass(frozen=True)
class FCAConsumerDutyAssessment:
    """
    FCA Consumer Duty outcome assessment.

    Maps to FCA PS21/21 Consumer Duty outcomes:
        - Outcome 1: Products and services
        - Outcome 2: Price and value
        - Outcome 3: Consumer understanding
        - Outcome 4: Consumer support

    Fields:
        assessment_id:   Unique assessment identifier
        system_id:       AI system assessed
        outcome_1_met:   Products/services meet consumer needs
        outcome_2_met:   Price/value is fair
        outcome_3_met:   Consumer understanding supported
        outcome_4_met:   Consumer support adequate
        evidence_refs:   Evidence items supporting each outcome
        assessed_at:     ISO8601 UTC
    """
    assessment_id: str
    system_id: str
    outcome_1_met: bool
    outcome_2_met: bool
    outcome_3_met: bool
    outcome_4_met: bool
    evidence_refs: Tuple[str, ...]
    assessed_at: str


# ---------------------------------------------------------------------------
# PRA SS1/23 Schema Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PRAModelInventoryEntry:
    """
    PRA SS1/23 model inventory entry.

    Per SS1/23 para 3: firms must maintain a model inventory covering
    model purpose, risk tier, validation status, and monitoring schedule.

    Fields:
        model_id:            Internal model identifier
        model_name:          Human-readable model name
        model_version:       Version identifier
        model_purpose:       "credit_risk" | "market_risk" | "operational_risk" | "other"
        pra_risk_tier:       "low" | "medium" | "high" | "critical"
        validation_status:   "pending" | "validated" | "expired" | "challenged"
        validation_ref:      Reference to validation record
        monitoring_schedule: "quarterly" | "monthly" | "ad_hoc"
        last_monitored_at:   ISO8601 UTC
        owner_role:          Role accountable for model
        cross_border_scope:  Jurisdiction codes where model is deployed
    """
    model_id: str
    model_name: str
    model_version: str
    model_purpose: str
    pra_risk_tier: str
    validation_status: str
    validation_ref: str
    monitoring_schedule: str
    last_monitored_at: str
    owner_role: str
    cross_border_scope: Tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_purposes = frozenset({"credit_risk", "market_risk", "operational_risk", "other"})
        if self.model_purpose not in valid_purposes:
            raise ValueError(
                f"model_purpose must be one of {valid_purposes}, got '{self.model_purpose}'"
            )

        valid_tiers = frozenset({"low", "medium", "high", "critical"})
        if self.pra_risk_tier not in valid_tiers:
            raise ValueError(
                f"pra_risk_tier must be one of {valid_tiers}, got '{self.pra_risk_tier}'"
            )

        valid_statuses = frozenset({"pending", "validated", "expired", "challenged"})
        if self.validation_status not in valid_statuses:
            raise ValueError(
                f"validation_status must be one of {valid_statuses}, got '{self.validation_status}'"
            )

        valid_schedules = frozenset({"quarterly", "monthly", "ad_hoc"})
        if self.monitoring_schedule not in valid_schedules:
            raise ValueError(
                f"monitoring_schedule must be one of {valid_schedules}, got '{self.monitoring_schedule}'"
            )


@dataclass(frozen=True)
class PRAModelValidationRecord:
    """
    PRA SS1/23 model validation record.

    Per SS1/23 para 4: model validation must assess methodology,
    data quality, output accuracy, and ongoing suitability.

    Fields:
        validation_id:       Unique validation identifier
        model_id:           Internal model identifier
        validation_type:    "initial" | "periodic" | "triggered" | "challenged"
        methodology_review: Model methodology sound
        data_quality_assessment: Input data quality adequate
        output_accuracy_score: 0.0-1.0 accuracy measure
        ongoing_suitability: Model remains suitable
        material_concerns:   Identified concerns (empty = none)
        validated_by:       Validator role
        validated_at:       ISO8601 UTC
        next_validation_due: ISO8601 UTC
    """
    validation_id: str
    model_id: str
    validation_type: str
    methodology_review: bool
    data_quality_assessment: bool
    output_accuracy_score: float
    ongoing_suitability: bool
    material_concerns: Tuple[str, ...]
    validated_by: str
    validated_at: str
    next_validation_due: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_types = frozenset({"initial", "periodic", "triggered", "challenged"})
        if self.validation_type not in valid_types:
            raise ValueError(
                f"validation_type must be one of {valid_types}, got '{self.validation_type}'"
            )

        if not 0.0 <= self.output_accuracy_score <= 1.0:
            raise ValueError(
                f"output_accuracy_score must be between 0.0 and 1.0, got '{self.output_accuracy_score}'"
            )


# ---------------------------------------------------------------------------
# UK GDPR Divergence Schema Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UKGDPRDivergenceRecord:
    """
    UK GDPR divergence from EU GDPR — specific divergence points.

    Documents which divergence applies to a given system/transaction
    and the legal basis for the divergence treatment.

    Fields:
        divergence_id:        Unique divergence identifier
        system_id:           AI system identifier
        eu_gdpr_reference:   e.g. "Art. 77" or "Chapter V"
        uk_gdpr_reference:   Corresponding UK GDPR provision
        divergence_description: Nature of the divergence
        legal_basis:         "adequacy" | "SCCs" | "BCRs" | "consent" | "legitimate_interest"
        applicable_scope:    "cross_border" | "domestic" | "both"
        documented_at:       ISO8601 UTC
        reviewed_by:         DPO or LegalComplianceLead role
    """
    divergence_id: str
    system_id: str
    eu_gdpr_reference: str
    uk_gdpr_reference: str
    divergence_description: str
    legal_basis: str
    applicable_scope: str
    documented_at: str
    reviewed_by: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_bases = frozenset({"adequacy", "SCCs", "BCRs", "consent", "legitimate_interest"})
        if self.legal_basis not in valid_bases:
            raise ValueError(
                f"legal_basis must be one of {valid_bases}, got '{self.legal_basis}'"
            )

        valid_scopes = frozenset({"cross_border", "domestic", "both"})
        if self.applicable_scope not in valid_scopes:
            raise ValueError(
                f"applicable_scope must be one of {valid_scopes}, got '{self.applicable_scope}'"
            )


@dataclass(frozen=True)
class ICOComplaintRecord:
    """
    UK GDPR Art. 77 — complaint lodged with ICO (Information Commissioner's Office).

    UK GDPR mirrors EU GDPR Art. 77 for the right to lodge complaints with the lead
    supervisory authority. ICO is the lead supervisory authority for UK GDPR.

    Fields:
        complaint_ref:           ICO-issued complaint reference
        data_subject_id:         Complaining data subject
        system_id:              AI system complained about
        complaint_basis:       "right_of_access" | "right_to_erasure" | "profiling" | "other"
        lodged_at:             ISO8601 UTC
        ico_response_expected_by: ISO8601 UTC (ICO target: 3 months)
        status:                "lodged" | "under_review" | "response_received" | "closed"
    """
    complaint_ref: str
    data_subject_id: str
    system_id: str
    complaint_basis: str
    lodged_at: str
    ico_response_expected_by: str
    status: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_bases = frozenset({"right_of_access", "right_to_erasure", "profiling", "other"})
        if self.complaint_basis not in valid_bases:
            raise ValueError(
                f"complaint_basis must be one of {valid_bases}, got '{self.complaint_basis}'"
            )

        valid_statuses = frozenset({"lodged", "under_review", "response_received", "closed"})
        if self.status not in valid_statuses:
            raise ValueError(
                f"status must be one of {valid_statuses}, got '{self.status}'"
            )


# ---------------------------------------------------------------------------
# UK AI Safety Institute Alignment Schema Type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UKAISafetyInstituteAlignmentRecord:
    """
    UK AI Safety Institute alignment record.

    Documents alignment with AISI evaluations, safety case requirements,
    and incident reporting expectations.

    Fields:
        alignment_id:           Unique alignment identifier
        system_id:             AI system identifier
        aisi_evaluation_ref:   Reference to AISI evaluation (if conducted)
        safety_case_version:   Safety case document version
        safety_case_status:    "draft" | "submitted" | "approved" | "superseded"
        incident_reporting_enabled: Whether incident reports feed AISI channels
        alignment_level:       "aligned" | "partially_aligned" | "not_aligned"
        alignment_evidence_refs: Evidence references
        alignment_reviewed_by: TechnicalSafetyLead role
        aligned_at:            ISO8601 UTC
    """
    alignment_id: str
    system_id: str
    aisi_evaluation_ref: str
    safety_case_version: str
    safety_case_status: str
    incident_reporting_enabled: bool
    alignment_level: str
    alignment_evidence_refs: Tuple[str, ...]
    alignment_reviewed_by: str
    aligned_at: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_statuses = frozenset({"draft", "submitted", "approved", "superseded"})
        if self.safety_case_status not in valid_statuses:
            raise ValueError(
                f"safety_case_status must be one of {valid_statuses}, got '{self.safety_case_status}'"
            )

        valid_levels = frozenset({"aligned", "partially_aligned", "not_aligned"})
        if self.alignment_level not in valid_levels:
            raise ValueError(
                f"alignment_level must be one of {valid_levels}, got '{self.alignment_level}'"
            )


# ---------------------------------------------------------------------------
# WQ-UNI-3041: UK SMCR — Senior Manager Designation Schema Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SMFDesignationRecord:
    """
    SMCR Senior Management Function (SMF) designation for a governed system.

    Maps to FCA SMF codes (SMF1-SMF24+), SYSC 4.7 prescribed responsibilities.

    Fields:
        designation_id:           Unique identifier for this designation record
        system_id:               The governed AI system this designation applies to
        smf_holder_name:         Full name of the individual in the SMF role
        fca_frn:                 FCA Firm Reference Number (FRN) of the regulated entity
        smf_function_code:       SMF function code (e.g. "SMF24", "SMF7")
        prescribed_responsibility: Description of the Prescribed Responsibility allocated
        effective_from:          ISO8601 UTC date — when the designation took effect
        effective_to:            ISO8601 UTC date — when the designation ended (None = active)
        sor_reference:           Optional reference to Statement of Responsibilities document
        designation_status:      "active" or "ceased"
        designated_by_org_id:    Org that recorded the designation
        designated_at:           ISO8601 UTC — when the designation was recorded
        last_amended_at:         ISO8601 UTC — when the record was last changed
    """
    designation_id: str
    system_id: str
    smf_holder_name: str
    fca_frn: str
    smf_function_code: str
    prescribed_responsibility: str
    effective_from: str
    effective_to: str | None
    sor_reference: str | None
    designation_status: str
    designated_by_org_id: str
    designated_at: str
    last_amended_at: str | None

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_statuses = frozenset({"active", "ceased"})
        if self.designation_status not in valid_statuses:
            raise ValueError(
                f"designation_status must be one of {valid_statuses}, got '{self.designation_status}'"
            )

        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError(
                f"effective_to ({self.effective_to}) must be >= effective_from ({self.effective_from})"
            )


@dataclass(frozen=True)
class SMFDesignationAmendmentRecord:
    """
    Audit trail for changes to an SMF designation.

    Fields:
        amendment_id:      Unique identifier
        designation_id:    Reference to the SMFDesignationRecord
        previous_value:    The field value before amendment
        new_value:         The field value after amendment
        amended_by_org_id: Org that made the change
        amended_at:        ISO8601 UTC
        witness_event_id:  Witness event linking to the change
    """
    amendment_id: str
    designation_id: str
    previous_value: str
    new_value: str
    amended_by_org_id: str
    amended_at: str
    witness_event_id: str | None


@dataclass(frozen=True)
class PrescribedResponsibilityMapping:
    """
    Canonical mapping of prescribed responsibility codes.

    Fields:
        pr_code:              Prescribed Responsibility code (e.g. "PR1", "PR2")
        description:          Human-readable description
        governed_system_ref:  Reference to the system this PR is allocated to
        smf_function_code:    SMF function code that owns this responsibility
    """
    pr_code: str
    description: str
    governed_system_ref: str
    smf_function_code: str


@dataclass(frozen=True)
class SMCRQueryResult:
    """
    Per-system SMCR compliance posture.

    Fields:
        system_id:                 System identifier
        designations:              Active and historical SMF designations
        active_designations:       Currently active designations
        mapped_responsibilities:   Prescribed responsibilities mapped to this system
        queried_at:                ISO8601 UTC
    """
    system_id: str
    designations: tuple[SMFDesignationRecord, ...]
    active_designations: tuple[SMFDesignationRecord, ...]
    mapped_responsibilities: tuple[PrescribedResponsibilityMapping, ...]
    queried_at: str


# ---------------------------------------------------------------------------
# UK Regulatory Surface Query Result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UKRegulatorySurfaceQueryResult:
    """
    Unified query result across all UK regulatory instruments.

    Fields:
        system_id:                 AI system identifier
        fca_registration:          FCA registration record if exists
        fca_consumer_duty:          FCA Consumer Duty assessment if exists
        pra_model_inventory:        PRA model inventory entry if exists
        pra_model_validation:       PRA model validation record if exists
        uk_gdpr_divergence:         UK GDPR divergence record if exists
        ico_complaint:             ICO complaint record if exists
        aisi_alignment:            AISI alignment record if exists
        applicable_frameworks:      Which frameworks apply to this system
        queried_at:                ISO8601 UTC
    """
    system_id: str
    fca_registration: Optional[FCAAIRegistrationRecord]
    fca_consumer_duty: Optional[FCAConsumerDutyAssessment]
    pra_model_inventory: Optional[PRAModelInventoryEntry]
    pra_model_validation: Optional[PRAModelValidationRecord]
    uk_gdpr_divergence: Optional[UKGDPRDivergenceRecord]
    ico_complaint: Optional[ICOComplaintRecord]
    aisi_alignment: Optional[UKAISafetyInstituteAlignmentRecord]
    applicable_frameworks: Tuple[UKRegulatoryFramework, ...]
    queried_at: str
    smcr_designations: Tuple[SMFDesignationRecord, ...] = ()