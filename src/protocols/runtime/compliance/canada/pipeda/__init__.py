# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/__init__.py -- WQ-UNI-390

PIPEDA (Personal Information Protection and Electronic Documents Act) module.

Exports:
    - PIPEDAFairPrinciplesEngine
    - PIPEDAConsentFramework
    - PIPEDADataSubjectRightsEngine
    - PIPEDARetentionLimitsEngine
    - All schema types
"""

from __future__ import annotations

from runtime.compliance.canada.pipeda.fair_principles_engine import (
    PIPEDAFairPrinciplesEngine,
)
from runtime.compliance.canada.pipeda.fair_principles_schema import (
    PIPEDAPrinciple,
    PIPEDAComplianceStatus,
    PIPEDAFairnessAssessment,
    PIPEDAIndividualAccessRecord,
)
from runtime.compliance.canada.pipeda.consent_framework import (
    PIPEDAConsentFramework,
)
from runtime.compliance.canada.pipeda.consent_framework_schema import (
    PIPEDAConsentForm,
    PIPEDAConsentRecord,
    PIPEDAConsentConfirmation,
    PIPEDAConsentWithdrawal,
)
from runtime.compliance.canada.pipeda.data_subject_rights import (
    PIPEDADataSubjectRightsEngine,
)
from runtime.compliance.canada.pipeda.data_subject_rights_schema import (
    PIPEDADSARStatus,
    PIPEDADataSubjectAccessRequest,
    PIPEDAFulfillmentResult,
    PIPEDADenialRecord,
)
from runtime.compliance.canada.pipeda.retention_limits import (
    PIPEDARetentionLimitsEngine,
)
from runtime.compliance.canada.pipeda.retention_limits_schema import (
    PIPEDARetentionStatus,
    PIPEDARetentionComplianceResult,
    PIPEDARetentionPolicyRecord,
)

__all__ = [
    # Fair principles
    "PIPEDAFairPrinciplesEngine",
    "PIPEDAPrinciple",
    "PIPEDAComplianceStatus",
    "PIPEDAFairnessAssessment",
    "PIPEDAIndividualAccessRecord",
    # Consent
    "PIPEDAConsentFramework",
    "PIPEDAConsentForm",
    "PIPEDAConsentRecord",
    "PIPEDAConsentConfirmation",
    "PIPEDAConsentWithdrawal",
    # Data subject rights
    "PIPEDADataSubjectRightsEngine",
    "PIPEDADSARStatus",
    "PIPEDADataSubjectAccessRequest",
    "PIPEDAFulfillmentResult",
    "PIPEDADenialRecord",
    # Retention
    "PIPEDARetentionLimitsEngine",
    "PIPEDARetentionStatus",
    "PIPEDARetentionComplianceResult",
    "PIPEDARetentionPolicyRecord",
]
