# coding: utf-8
"""
runtime.compliance.uk -- UK Regulatory Compliance Layer (WQ-UNI-225, WQ-UNI-454, WQ-UNI-3041).

Six regulatory instruments covered:
    1. FCA AI/ML Guidance — Financial Conduct Authority guidance on AI/ML deployment
    2. PRA SS1/23 — Prudential Regulation Authority's Supervisory Statement on model risk
    3. UK GDPR — UK General Data Protection Regulation divergence from EU GDPR
    4. UK AI Safety Institute Alignment — Alignment with UK AI Safety Institute
    5. UK DUAA — Data (Use and Access) Act 2025 Section 80 ADM (Articles 22A-22D)
    6. UK SMCR — Senior Managers and Certification Regime (SMF designations)

This module is ADDITIVE — it does NOT modify EU AI Act, LGPD, or Brazil schemas.
All outputs are comparative/compliance overlay only.

Exports:
    UKRegulatoryFramework          -- enum: FCA, PRA, UK_GDPR, UK_AISI, UK_DUAA, UK_SMCR
    UK_REGULATORY_FAILURE_TYPES    -- tuple of 14 failure mode strings
    FCAAIRegistrationRecord         -- FCA AI system registration
    FCAConsumerDutyAssessment       -- FCA Consumer Duty outcome assessment
    PRAModelInventoryEntry          -- PRA SS1/23 model inventory entry
    PRAModelValidationRecord        -- PRA SS1/23 model validation record
    UKGDPRDivergenceRecord          -- UK GDPR divergence from EU GDPR
    ICOComplaintRecord              -- UK GDPR Art. 77 ICO complaint
    UKAISafetyInstituteAlignmentRecord -- AISI alignment record
    UKRegulatorySurfaceQueryResult  -- Unified query result
    SMFDesignationRecord            -- SMCR SMF designation record
    SMFDesignationAmendmentRecord   -- SMCR designation amendment record
    PrescribedResponsibilityMapping -- SMCR prescribed responsibility mapping
    SMCRQueryResult                 -- SMCR query result

    FCAComplianceError              -- FCA compliance exception base
    PRAComplianceError              -- PRA compliance exception base
    UKGDPRComplianceError           -- UK GDPR compliance exception base
    AISIComplianceError             -- AISI alignment exception base
    SMCRComplianceError             -- SMCR compliance exception base
    SMCRDesignationMissing          -- SMF designation missing
    SMCRDesignationInvalid          -- SMF function code invalid
    SMCRDesignationDateError        -- SMF date range error

    register_fca_ai_system          -- Register FCA AI system
    assess_consumer_duty            -- Assess FCA Consumer Duty outcomes
    get_fca_registration            -- Query FCA registration
    get_fca_consumer_duty_assessment -- Query Consumer Duty assessment

    update_model_inventory          -- Add/update PRA model inventory
    record_model_validation         -- Record PRA model validation
    get_model_inventory_entry       -- Query PRA model inventory
    get_model_validations           -- Query PRA model validations
    check_validation_expiry         -- Check PRA validation expiry

    document_divergence             -- Document UK GDPR divergence
    lodge_ico_complaint             -- Lodge ICO complaint
    record_ico_response             -- Record ICO response
    get_divergence_record           -- Query divergence record
    get_divergence_by_system        -- Query divergence by system
    get_ico_complaint               -- Query ICO complaint
    get_ico_complaints_by_system    -- Query ICO complaints by system

    record_aisi_alignment            -- Record AISI alignment
    get_alignment_record            -- Query AISI alignment

    query_uk_regulatory_surface      -- Unified UK regulatory query
    get_applicable_frameworks        -- Determine applicable frameworks

    register_smf_designation         -- Register SMF designation
    amend_smf_designation            -- Amend SMF designation
    cease_smf_designation            -- Cease SMF designation
    get_smf_designation              -- Query SMF designation by ID
    get_active_designations          -- Query active SMF designations
    get_designations_for_system      -- Query all SMF designations
    query_smcr_surface               -- Query SMCR compliance surface
    get_valid_smf_codes              -- Get valid SMF function codes
    add_prescribed_responsibility_mapping -- Add PR mapping
    get_prescribed_responsibilities  -- Query PR mappings
"""

from src.protocols.runtime.compliance.uk.schema import (
    UKRegulatoryFramework,
    UK_REGULATORY_FAILURE_TYPES,
    FCAAIRegistrationRecord,
    FCAConsumerDutyAssessment,
    PRAModelInventoryEntry,
    PRAModelValidationRecord,
    UKGDPRDivergenceRecord,
    ICOComplaintRecord,
    UKAISafetyInstituteAlignmentRecord,
    UKRegulatorySurfaceQueryResult,
    SMFDesignationRecord,
    SMFDesignationAmendmentRecord,
    PrescribedResponsibilityMapping,
    SMCRQueryResult,
)

from src.protocols.runtime.compliance.uk.fca_module import (
    FCAComplianceError,
    FCARegistrationMissing,
    FCAConsumerDutyBreach,
    register_fca_ai_system,
    assess_consumer_duty,
    get_fca_registration,
    get_fca_consumer_duty_assessment,
)

from src.protocols.runtime.compliance.uk.pra_module import (
    PRAComplianceError,
    PRAModelInventoryIncomplete,
    PRAModelValidationExpired,
    update_model_inventory,
    record_model_validation,
    get_model_inventory_entry,
    get_model_validations,
    check_validation_expiry,
)

from src.protocols.runtime.compliance.uk.uk_gdpr_module import (
    UKGDPRComplianceError,
    UKGDPRDivergenceUndocumented,
    ICOComplaintUnaddressed,
    CrossBorderTransferViolation,
    document_divergence,
    lodge_ico_complaint,
    record_ico_response,
    get_divergence_record,
    get_divergence_by_system,
    get_ico_complaint,
    get_ico_complaints_by_system,
)

from src.protocols.runtime.compliance.uk.aisi_module import (
    AISIComplianceError,
    AISIAlignmentMissing,
    record_aisi_alignment,
    get_alignment_record,
)

from src.protocols.runtime.compliance.uk.smcr_module import (
    SMCRComplianceError,
    SMCRDesignationMissing,
    SMCRDesignationInvalid,
    SMCRDesignationDateError,
    register_smf_designation,
    amend_smf_designation,
    cease_smf_designation,
    get_smf_designation,
    get_active_designations,
    get_designations_for_system,
    query_smcr_surface,
    get_valid_smf_codes,
    add_prescribed_responsibility_mapping,
    get_prescribed_responsibilities,
)

from src.protocols.runtime.compliance.uk.uk_regulatory_surface import (
    query_uk_regulatory_surface,
    get_applicable_frameworks,
)

from src.protocols.runtime.compliance.uk.duaa import (  # WQ-UNI-454
    DecisionType,
    SignificantDecisionType,
    SafeguardType,
    SafeguardStatus,
    SpecialCategoryRestriction,
    DUAAAssessmentVerdict,
    SafeguardAssessment,
    Art22BAssessment,
    ScopeDetermination,
    DUAAAssessmentResult,
    DUAAError,
    DUAAIncompleteError,
    DUAAEngine,
    is_duaa_in_scope,
    is_significant_decision,
    assess_special_category,
    assess_safeguards,
    check_safeguards_complete,
)

__all__ = [
    # Schema types
    "UKRegulatoryFramework",
    "UK_REGULATORY_FAILURE_TYPES",
    "FCAAIRegistrationRecord",
    "FCAConsumerDutyAssessment",
    "PRAModelInventoryEntry",
    "PRAModelValidationRecord",
    "UKGDPRDivergenceRecord",
    "ICOComplaintRecord",
    "UKAISafetyInstituteAlignmentRecord",
    "UKRegulatorySurfaceQueryResult",
    # FCA module
    "FCAComplianceError",
    "FCARegistrationMissing",
    "FCAConsumerDutyBreach",
    "register_fca_ai_system",
    "assess_consumer_duty",
    "get_fca_registration",
    "get_fca_consumer_duty_assessment",
    # PRA module
    "PRAComplianceError",
    "PRAModelInventoryIncomplete",
    "PRAModelValidationExpired",
    "update_model_inventory",
    "record_model_validation",
    "get_model_inventory_entry",
    "get_model_validations",
    "check_validation_expiry",
    # UK GDPR module
    "UKGDPRComplianceError",
    "UKGDPRDivergenceUndocumented",
    "ICOComplaintUnaddressed",
    "CrossBorderTransferViolation",
    "document_divergence",
    "lodge_ico_complaint",
    "record_ico_response",
    "get_divergence_record",
    "get_divergence_by_system",
    "get_ico_complaint",
    "get_ico_complaints_by_system",
    # AISI module
    "AISIComplianceError",
    "AISIAlignmentMissing",
    "record_aisi_alignment",
    "get_alignment_record",
    # Surface
    "query_uk_regulatory_surface",
    "get_applicable_frameworks",
    # SMCR schema types (WQ-UNI-3041)
    "SMFDesignationRecord",
    "SMFDesignationAmendmentRecord",
    "PrescribedResponsibilityMapping",
    "SMCRQueryResult",
    # SMCR module (WQ-UNI-3041)
    "SMCRComplianceError",
    "SMCRDesignationMissing",
    "SMCRDesignationInvalid",
    "SMCRDesignationDateError",
    "register_smf_designation",
    "amend_smf_designation",
    "cease_smf_designation",
    "get_smf_designation",
    "get_active_designations",
    "get_designations_for_system",
    "query_smcr_surface",
    "get_valid_smf_codes",
    "add_prescribed_responsibility_mapping",
    "get_prescribed_responsibilities",
    # UK DUAA Section 80 (WQ-UNI-454)
    "DecisionType",
    "SignificantDecisionType",
    "SafeguardType",
    "SafeguardStatus",
    "SpecialCategoryRestriction",
    "DUAAAssessmentVerdict",
    "SafeguardAssessment",
    "Art22BAssessment",
    "ScopeDetermination",
    "DUAAAssessmentResult",
    "DUAAError",
    "DUAAIncompleteError",
    "DUAAEngine",
    "is_duaa_in_scope",
    "is_significant_decision",
    "assess_special_category",
    "assess_safeguards",
    "check_safeguards_complete",
]