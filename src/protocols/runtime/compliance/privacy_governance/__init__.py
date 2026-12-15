# WQ-UNI-108
"""
WQ-UNI-108 — SOC 2 Privacy Governance Module.

Exports schema types and PrivacyGovernanceEngine for privacy
governance assessments covering SOC 2 TSC P1.x Privacy Criteria.
"""

from .schema import (
    ControlStatus,
    PrivacyAssessment,
    PrivacyControlMapping,
    PrivacyCriterion,
    PrivacyCriterionId,
    PrivacyScope,
    PrivacyScopeAssessment,
)
from .engine import PrivacyGovernanceEngine

__all__ = [
    "ControlStatus",
    "PrivacyAssessment",
    "PrivacyControlMapping",
    "PrivacyCriterion",
    "PrivacyCriterionId",
    "PrivacyScope",
    "PrivacyScopeAssessment",
    "PrivacyGovernanceEngine",
]
