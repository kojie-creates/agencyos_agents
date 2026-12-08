# WQ-UNI-009
"""
WQ-UNI-009 — Third-Party Risk & Vendor Dependency Mapping.

Provides vendor risk registry, dependency tracking, and risk assessment
for all third-party vendors and service dependencies.
"""

from .schema import (
    VendorTier,
    VendorRecord,
    VendorDependency,
    VendorRiskAssessment,
)
from .registry import VendorRegistry
from .assessor import VendorRiskAssessor

__all__ = [
    "VendorTier",
    "VendorRecord",
    "VendorDependency",
    "VendorRiskAssessment",
    "VendorRegistry",
    "VendorRiskAssessor",
]
