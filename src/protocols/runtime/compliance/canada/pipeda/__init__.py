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

from src.protocols.runtime.compliance.canada.pipeda.fair_principles_engine import (
    PIPEDAFairPrinciplesEngine,
)
from src.protocols.runtime.compliance.canada.pipeda.fair_principles_schema import (
    PIPEDAPrinciple,
    PIPEDAComplianceStatus,
    PIPEDAFairnessAssessment,
    PIPEDAIndividualAccessRecord,
)
from src.protocols.runtime.compliance.canada.pipeda.consent_framework import (
    PIPEDAConsentFramework,
)
from src.protocols.runtime.compliance.canada.pipeda.consent_framework_schema import (
    PIPEDAConsentForm,
    PIPEDAConsentRecord,
    PIPEDAConsentConfirmation,
    PIPEDAConsentWithdrawal,
)
from src.protocols.runtime.compliance.canada.pipeda.data_subject_rights import (
    PIPEDADataSubjectRightsEngine,
)
from src.protocols.runtime.compliance.canada.pipeda.data_subject_rights_schema import (
    PIPEDADSARStatus,
    PIPEDADataSubjectAccessRequest,
    PIPEDAFulfillmentResult,
    PIPEDADenialRecord,
)
from src.protocols.runtime.compliance.canada.pipeda.retention_limits import (
    PIPEDARetentionLimitsEngine,
)
from src.protocols.runtime.compliance.canada.pipeda.retention_limits_schema import (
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
