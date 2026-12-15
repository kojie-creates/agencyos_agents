# coding: utf-8
"""
runtime.compliance.new_zealand -- New Zealand Regulatory Compliance Layer.

Two regulatory instruments covered:
    1. PRIVACY_ACT — Privacy Act 2020:
         - 13 Information Privacy Principles (IPPs) [WQ-UNI-3079]
         - Notifiable Privacy Breach (NPB) scheme, Part 7 Subpart 3 [WQ-UNI-3080]
    2. HRA — Health Information Privacy Code (future)

This module is ADDITIVE — it does NOT modify EU AI Act, UK, Australia, or
other schemas. All outputs are comparative/compliance overlay only.

Exports (IPP — WQ-UNI-3079):
    NZPrivacyFramework          -- enum: NZ_PRIVACY_ACT
    NZ_FAILURE_TYPES            -- tuple of 5 failure mode strings
    IPPComplianceRecord          -- 13 IPPs compliance record
    IPPAssessmentResult          -- Overall IPP assessment result
    IPP_PRINCIPLE_LABELS         -- Descriptive labels for each IPP

    IPPComplianceError           -- IPP compliance exception base
    NZCrossBorderDataViolation   -- IPP 11 cross-border disclosure violation
    NZUniqueIdentifierViolation   -- IPP 12 unique identifier violation
    NZPurposeRestrictionViolation -- IPP 13 purpose restriction violation

    IPPAssessmentEngine          -- IPP assessment engine class
    register_ipp_compliance      -- Register IPP compliance record
    assess_ipp_principle         -- Assess single IPP principle
    get_ipp_compliance_record    -- Query IPP compliance record
    assess_all_ipps              -- Full 13-IPP assessment
    check_ipp_11_cross_border    -- Check IPP 11 cross-border compliance
    configure_ipps_control_writer-- Configure ControlViolationWriter for IPP

Exports (NPB — WQ-UNI-3080):
    NPBAssessmentEngine          -- Notifiable Privacy Breach assessment engine
    NPBBreachRecord              -- NPB breach notification record
    NPBComplianceError           -- NPB compliance exception base
    NPBNotificationLate          -- NPB notification past 72-hour window
    NEW_ZEALAND_FAILURE_TYPES    -- tuple of NPB failure mode strings
    NewZealandRegulatoryFramework-- enum: PRIVACY_ACT, HRA

    register_npb_breach          -- Register NPB notification
    query_npb_status             -- Query NPB notification status
    get_open_npb_breaches        -- Get open NPB notifications
    check_npb_notification_window-- Check 72-hour notification window
    check_npb_compliance         -- Evaluate NPB compliance posture
    configure_npb_control_writer -- Configure ControlViolationWriter for NPB

    is_within_npb_notification_window -- 72-hour window check

Exports (Surface):
    query_new_zealand_regulatory_surface -- Unified NZ regulatory query
    get_applicable_nz_frameworks -- Determine applicable NZ frameworks
"""

# IPP module (WQ-UNI-3079)
from src.protocols.runtime.compliance.new_zealand.schema import (
    NZPrivacyFramework,
    NZ_FAILURE_TYPES,
    IPPComplianceRecord,
    IPPAssessmentResult,
    IPP_PRINCIPLE_LABELS,
)

from src.protocols.runtime.compliance.new_zealand.ipps_module import (
    IPPComplianceError,
    NZCrossBorderDataViolation,
    NZUniqueIdentifierViolation,
    NZPurposeRestrictionViolation,
    IPPAssessmentEngine,
    register_ipp_compliance,
    assess_ipp_principle,
    get_ipp_compliance_record,
    assess_all_ipps,
    check_ipp_11_cross_border,
    configure_ipps_control_writer,
)

# NPB module (WQ-UNI-3080)
from src.protocols.runtime.compliance.new_zealand.npb_module import (
    NewZealandRegulatoryFramework,
    NEW_ZEALAND_FAILURE_TYPES,
    NPBAssessmentEngine,
    NPBBreachRecord,
    NPBComplianceError,
    NPBNotificationLate,
    is_within_npb_notification_window,
    register_npb_breach,
    query_npb_status,
    get_open_npb_breaches,
    check_npb_notification_window,
    check_npb_compliance,
    configure_npb_control_writer,
)

# Surface
from src.protocols.runtime.compliance.new_zealand.regulatory_surface import (
    query_new_zealand_regulatory_surface,
    get_applicable_nz_frameworks,
)

__all__ = [
    # IPP schema types
    "NZPrivacyFramework",
    "NZ_FAILURE_TYPES",
    "IPPComplianceRecord",
    "IPPAssessmentResult",
    "IPP_PRINCIPLE_LABELS",
    # IPP module
    "IPPComplianceError",
    "NZCrossBorderDataViolation",
    "NZUniqueIdentifierViolation",
    "NZPurposeRestrictionViolation",
    "IPPAssessmentEngine",
    "register_ipp_compliance",
    "assess_ipp_principle",
    "get_ipp_compliance_record",
    "assess_all_ipps",
    "check_ipp_11_cross_border",
    "configure_ipps_control_writer",
    # NPB types
    "NewZealandRegulatoryFramework",
    "NEW_ZEALAND_FAILURE_TYPES",
    "NPBAssessmentEngine",
    "NPBBreachRecord",
    "NPBComplianceError",
    "NPBNotificationLate",
    "is_within_npb_notification_window",
    # NPB module
    "register_npb_breach",
    "query_npb_status",
    "get_open_npb_breaches",
    "check_npb_notification_window",
    "check_npb_compliance",
    "configure_npb_control_writer",
    # Surface
    "query_new_zealand_regulatory_surface",
    "get_applicable_nz_frameworks",
]
