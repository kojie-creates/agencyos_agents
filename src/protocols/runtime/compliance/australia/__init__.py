# coding: utf-8
"""
runtime.compliance.australia -- Australia Regulatory Compliance Layer (WQ-UNI-3066).

Three regulatory instruments covered:
    1. PRIVACY_ACT — Privacy Act 1988 (Cth):
         - 13 Australian Privacy Principles (APPs)
         - Notifiable Data Breaches (NDB) scheme (Part IIIC)
         - s13G Civil Penalties (WQ-UNI-3078)
    2. AI_ETHICS — Australia's AI Ethics Principles (WQ-UNI-3071)

This module is ADDITIVE — it does NOT modify EU AI Act, UK, LGPD, or Brazil schemas.
All outputs are comparative/compliance overlay only.

Exports:
    AustraliaRegulatoryFramework     -- enum: PRIVACY_ACT, AI_ETHICS
    AUSTRALIA_FAILURE_TYPES          -- tuple of 5 failure mode strings
    APPComplianceRecord              -- 13 APP principles compliance record
    NDBNotificationRecord            -- NDB scheme notification record
    is_within_ndb_notification_window -- 30-day OAIC notification window check

    APPComplianceError               -- APP compliance exception base
    CrossBorderDataViolation         -- APP 8 cross-border disclosure violation

    NDBComplianceError               -- NDB compliance exception base
    NDBNotificationLate              -- NDB notification past 30-day window

    register_app_compliance          -- Register APP compliance record
    assess_app_principle             -- Assess single APP principle
    get_app_compliance_record        -- Query APP compliance record
    check_cross_border_app8          -- Check APP 8 cross-border compliance
    configure_app_control_writer     -- Configure ControlViolationWriter for APP

    register_notifiable_breach       -- Register NDB notification
    query_breach_status              -- Query NDB notification status
    get_open_breaches                -- Get open breach notifications
    check_ndb_notification_window    -- Check 30-day OAIC notification window
    check_ndb_compliance             -- Evaluate NDB compliance posture
    configure_ndb_control_writer     -- Configure ControlViolationWriter for NDB

    AIEthicsRecord                   -- AI Ethics principle assessment record
    AIEthicsPrinciples               -- Enum of 8 AI Ethics Principles
    AIEthicsAssessmentEngine         -- AI Ethics assessment engine class
    assess_ai_ethics_principle       -- Convenience: assess single principle
    get_ai_ethics_assessments        -- Convenience: query assessments
    generate_ai_ethics_report        -- Convenience: generate assessment report
    configure_ethics_control_writer  -- Configure ControlViolationWriter for AI Ethics

    SafetyStandardRecord             -- Safety Standard guardrail assessment record
    SafetyStandardGuardrails         -- Enum of 10 Safety Standard guardrails
    SafetyStandardAssessmentEngine   -- Safety Standard assessment engine class
    assess_safety_standard_guardrail -- Convenience: assess single guardrail
    get_safety_standard_assessments  -- Convenience: query assessments
    generate_safety_standard_report  -- Convenience: generate assessment report
    configure_safety_control_writer  -- Configure ControlViolationWriter for Safety Standard

    S13GViolationRecord              -- s13G civil penalty violation record
    S13GAssessmentRecord             -- s13G civil penalty assessment record
    S13GAssessmentEngine             -- s13G civil penalty assessment engine
    S13G_MAX_PENALTY_AUD             -- Maximum civil penalty (AUD 50M)
    detect_s13g_violation            -- Convenience: detect s13G violation
    assess_s13g_entity               -- Convenience: assess s13G exposure
    get_s13g_violations              -- Convenience: query s13G violations
    get_s13g_assessment              -- Convenience: query s13G assessment
    configure_s13g_control_writer    -- Configure ControlViolationWriter for s13G

    query_australia_regulatory_surface  -- Unified Australia regulatory query
    get_applicable_australian_frameworks -- Determine applicable frameworks
"""

from src.protocols.runtime.compliance.australia.schema import (
    AustraliaRegulatoryFramework,
    AUSTRALIA_FAILURE_TYPES,
    APPComplianceRecord,
    NDBNotificationRecord,
    is_within_ndb_notification_window,
)

from src.protocols.runtime.compliance.australia.app_module import (
    APPComplianceError,
    CrossBorderDataViolation,
    register_app_compliance,
    assess_app_principle,
    get_app_compliance_record,
    check_cross_border_app8,
    configure_app_control_writer,
)

from src.protocols.runtime.compliance.australia.ndb_module import (
    NDBComplianceError,
    NDBNotificationLate,
    register_notifiable_breach,
    query_breach_status,
    get_open_breaches,
    check_ndb_notification_window,
    check_ndb_compliance,
    configure_ndb_control_writer,
)

from src.protocols.runtime.compliance.australia.ai_ethics_module import (
    AIEthicsRecord,
    AIEthicsPrinciples,
    AIEthicsAssessmentEngine,
    assess_ai_ethics_principle,
    get_ai_ethics_assessments,
    generate_ai_ethics_report,
    configure_ethics_control_writer,
)

from src.protocols.runtime.compliance.australia.safety_standard_module import (
    SafetyStandardRecord,
    SafetyStandardGuardrails,
    SafetyStandardAssessmentEngine,
    assess_safety_standard_guardrail,
    get_safety_standard_assessments,
    generate_safety_standard_report,
    configure_safety_control_writer,
)

from src.protocols.runtime.compliance.australia.s13g_module import (
    S13GViolationRecord,
    S13GAssessmentRecord,
    S13GAssessmentEngine,
    S13G_MAX_PENALTY_AUD,
    detect_s13g_violation,
    assess_s13g_entity,
    get_s13g_violations,
    get_s13g_assessment,
    configure_s13g_control_writer,
)

from src.protocols.runtime.compliance.australia.regulatory_surface import (
    query_australia_regulatory_surface,
    get_applicable_australian_frameworks,
)

__all__ = [
    # Schema types
    "AustraliaRegulatoryFramework",
    "AUSTRALIA_FAILURE_TYPES",
    "APPComplianceRecord",
    "NDBNotificationRecord",
    "is_within_ndb_notification_window",
    # APP module
    "APPComplianceError",
    "CrossBorderDataViolation",
    "register_app_compliance",
    "assess_app_principle",
    "get_app_compliance_record",
    "check_cross_border_app8",
    "configure_app_control_writer",
    # NDB module
    "NDBComplianceError",
    "NDBNotificationLate",
    "register_notifiable_breach",
    "query_breach_status",
    "get_open_breaches",
    "check_ndb_notification_window",
    "check_ndb_compliance",
    "configure_ndb_control_writer",
    # AI Ethics module
    "AIEthicsRecord",
    "AIEthicsPrinciples",
    "AIEthicsAssessmentEngine",
    "assess_ai_ethics_principle",
    "get_ai_ethics_assessments",
    "generate_ai_ethics_report",
    "configure_ethics_control_writer",
    # Safety Standard module
    "SafetyStandardRecord",
    "SafetyStandardGuardrails",
    "SafetyStandardAssessmentEngine",
    "assess_safety_standard_guardrail",
    "get_safety_standard_assessments",
    "generate_safety_standard_report",
    "configure_safety_control_writer",
    # s13G Civil Penalties module
    "S13GViolationRecord",
    "S13GAssessmentRecord",
    "S13GAssessmentEngine",
    "S13G_MAX_PENALTY_AUD",
    "detect_s13g_violation",
    "assess_s13g_entity",
    "get_s13g_violations",
    "get_s13g_assessment",
    "configure_s13g_control_writer",
    # Surface
    "query_australia_regulatory_surface",
    "get_applicable_australian_frameworks",
]
