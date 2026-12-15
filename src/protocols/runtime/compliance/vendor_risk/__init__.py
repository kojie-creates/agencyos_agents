# WQ-UNI-105
"""
WQ-UNI-105 — SOC 2 CC9.2 Vendor & Third-Party Risk Management Module.

Provides vendor risk management procedures satisfying SOC 2 Trust Services
Criteria CC9.2, including risk assessment, review scheduling, and escalation.

Exports:
  - VendorRiskLevel: Risk classification enum
  - ReviewCadence: Review frequency enum
  - EscalationStatus: Escalation lifecycle enum
  - VendorRiskAssessment: Immutable assessment record
  - VendorReviewRecord: Immutable review record
  - EscalationRecord: Immutable escalation record
  - VendorRiskEngine: Main engine for vendor risk operations
"""

from .schema import (
    VendorRiskLevel,
    ReviewCadence,
    EscalationStatus,
    VendorRiskAssessment,
    VendorReviewRecord,
    EscalationRecord,
)
from .engine import VendorRiskEngine

__all__ = [
    "VendorRiskLevel",
    "ReviewCadence",
    "EscalationStatus",
    "VendorRiskAssessment",
    "VendorReviewRecord",
    "EscalationRecord",
    "VendorRiskEngine",
]
