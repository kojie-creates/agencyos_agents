# coding: utf-8
"""
runtime/compliance/brazil/classification.py -- WQ-BRA-001

Brazil PL-2338/2023 Risk Classification Types.

Re-exports schema types for backward compatibility and cleaner imports.
This module provides the core type definitions used by the classification engine.
"""

from src.protocols.runtime.compliance.brazil.schema import (
    BrazilRiskLevel,
    BrazilClassificationResult,
    BrazilPublicAssessment,
    BrazilClassificationError,
    BrazilTaxonomyExtensionError,
    AIAWorkflowTrigger,
    BRAZIL_RISK_LEVELS,
    _BRAZIL_TEMPORAL_CONTEXT,
    _BRAZIL_VALIDITY_NOTICE,
)

__all__ = [
    "BrazilRiskLevel",
    "BrazilClassificationResult",
    "BrazilPublicAssessment",
    "BrazilClassificationError",
    "BrazilTaxonomyExtensionError",
    "AIAWorkflowTrigger",
    "BRAZIL_RISK_LEVELS",
    "_BRAZIL_TEMPORAL_CONTEXT",
    "_BRAZIL_VALIDITY_NOTICE",
]
