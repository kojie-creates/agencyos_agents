# coding: utf-8
"""
runtime.compliance.singapore -- Singapore Regulatory Compliance Layer (WQ-UNI-3068).

Three regulatory instruments covered:
    1. PDPA — Personal Data Protection Act 2012 (deemed consent, 72-hour
       breach notification, data portability, transfer restrictions)
    2. MAS AI Governance — MAS FEAT principles (Fairness, Explainability,
       Accountability, Transparency) + Veritas framework for financial sector
    3. AI Verify — Singapore AI testing framework (fairness, explainability,
       robustness, transparency, accountability dimensions)

Key Singapore-specific design constraints:
    - PDPA consent includes "deemed consent" (wider scope than GDPR's explicit consent)
    - PDPA breach notification deadline: 72 hours (same as GDPR, NOT 30-day AU NDB)
    - MAS guidelines ONLY apply to financial services sector entities
    - AI Verify is VOLUNTARY by default (advisory); blocking when sector-mandated

This module is ADDITIVE — it does NOT modify EU AI Act, UK, Brazil, or other schemas.
All outputs are comparative/compliance overlay only.

Exports:
    SingaporeRegulatoryFramework        -- enum: PDPA, MAS_AI, AI_VERIFY
    SINGAPORE_FAILURE_TYPES             -- tuple of 10 failure mode strings
    PDPAComplianceRecord                 -- PDPA compliance record
    PDPABreachRecord                     -- PDPA data breach notification record
    MASGovernanceRecord                  -- MAS FEAT governance record
    AIVerifyTestResult                   -- AI Verify test result
    SingaporeRegulatorySurfaceQueryResult -- Unified query result

    PDPAComplianceError                  -- PDPA compliance exception base
    PDPAConsentViolation                 -- PDPA consent obligation violation
    PDPAPurposeLimitViolation            -- PDPA purpose limitation violation
    PDPANotificationViolation            -- PDPA notification obligation violation
    PDPAAccessCorrectionViolation        -- PDPA access/correction rights violation
    PDPABreachLate                       -- PDPA 72-hour breach deadline exceeded
    MASComplianceError                   -- MAS compliance exception base
    MASGovernanceGap                     -- MAS governance framework gap
    MASExplainabilityGap                 -- MAS explainability gap
    MASFairnessGap                       -- MAS fairness gap
    MASAccountabilityGap                 -- MAS accountability gap
    AIVerifyComplianceError              -- AI Verify compliance exception base
    AIVerifyTestFailure                  -- AI Verify test failure

    register_pdpa_compliance             -- Register PDPA compliance record
    assess_pdpa_obligation               -- Assess PDPA obligation
    record_data_breach                   -- Record PDPA data breach (72-hour deadline)
    get_pdpa_compliance_record           -- Query PDPA compliance record
    get_pdpa_breach_record               -- Query PDPA breach record

    record_mas_governance                -- Record MAS governance assessment
    assess_fairness                      -- Assess AI fairness
    assess_explainability                -- Assess AI explainability
    assess_accountability                -- Assess AI accountability
    get_mas_governance_record            -- Query MAS governance record

    submit_ai_verify_test                -- Submit AI Verify test result
    get_ai_verify_results                -- Query AI Verify test results
    get_test_history                     -- Query AI Verify test history

    query_singapore_regulatory_surface   -- Unified Singapore regulatory query
    get_applicable_singapore_frameworks  -- Determine applicable frameworks
"""

from src.protocols.runtime.compliance.singapore.schema import (
    SingaporeRegulatoryFramework,
    SINGAPORE_FAILURE_TYPES,
    PDPAComplianceRecord,
    PDPABreachRecord,
    MASGovernanceRecord,
    AIVerifyTestResult,
)

from src.protocols.runtime.compliance.singapore.pdpa_module import (
    PDPAComplianceError,
    PDPAConsentViolation,
    PDPAPurposeLimitViolation,
    PDPANotificationViolation,
    PDPAAccessCorrectionViolation,
    PDPABreachLate,
    register_pdpa_compliance,
    assess_pdpa_obligation,
    record_data_breach,
    get_pdpa_compliance_record,
    get_pdpa_breach_record,
    configure_pdpa_control_writer,
)

from src.protocols.runtime.compliance.singapore.mas_module import (
    MASComplianceError,
    MASGovernanceGap,
    MASExplainabilityGap,
    MASFairnessGap,
    MASAccountabilityGap,
    record_mas_governance,
    assess_fairness,
    assess_explainability,
    assess_accountability,
    get_mas_governance_record,
    configure_mas_control_writer,
)

from src.protocols.runtime.compliance.singapore.ai_verify_module import (
    AIVerifyComplianceError,
    AIVerifyTestFailure,
    submit_ai_verify_test,
    get_ai_verify_results,
    get_test_history,
    configure_ai_verify_control_writer,
)

from src.protocols.runtime.compliance.singapore.regulatory_surface import (
    SingaporeRegulatorySurfaceQueryResult,
    query_singapore_regulatory_surface,
    get_applicable_singapore_frameworks,
)

__all__ = [
    # Schema types
    "SingaporeRegulatoryFramework",
    "SINGAPORE_FAILURE_TYPES",
    "PDPAComplianceRecord",
    "PDPABreachRecord",
    "MASGovernanceRecord",
    "AIVerifyTestResult",
    "SingaporeRegulatorySurfaceQueryResult",
    # PDPA module
    "PDPAComplianceError",
    "PDPAConsentViolation",
    "PDPAPurposeLimitViolation",
    "PDPANotificationViolation",
    "PDPAAccessCorrectionViolation",
    "PDPABreachLate",
    "register_pdpa_compliance",
    "assess_pdpa_obligation",
    "record_data_breach",
    "get_pdpa_compliance_record",
    "get_pdpa_breach_record",
    "configure_pdpa_control_writer",
    # MAS module
    "MASComplianceError",
    "MASGovernanceGap",
    "MASExplainabilityGap",
    "MASFairnessGap",
    "MASAccountabilityGap",
    "record_mas_governance",
    "assess_fairness",
    "assess_explainability",
    "assess_accountability",
    "get_mas_governance_record",
    "configure_mas_control_writer",
    # AI Verify module
    "AIVerifyComplianceError",
    "AIVerifyTestFailure",
    "submit_ai_verify_test",
    "get_ai_verify_results",
    "get_test_history",
    "configure_ai_verify_control_writer",
    # Surface
    "query_singapore_regulatory_surface",
    "get_applicable_singapore_frameworks",
]
