"""
WQ-UNI-454 — UK DUAA Section 80 ADM Engine.

Implements DUAA compliance assessment: scope (Art 22A), special category data
restrictions (Art 22B), mandatory safeguards (Art 22C), and Secretary of State
regulation-making powers (Art 22D).
"""

from src.protocols.runtime.compliance.uk.duaa.schema import (
    DecisionType,
    SignificantDecisionType,
    SafeguardType,
    SafeguardStatus,
    SpecialCategoryRestriction,
    CompetentAuthority,
    IntelligenceService,
    DUAAAssessmentVerdict,
    SafeguardAssessment,
    Art22BAssessment,
    ScopeDetermination,
    DPA2018Part3ScopeResult,
    DPA2018Part3SpecialData,
    DPA2018Part4ScopeResult,
    DPA2018Part4SpecialData,
    DUAAAssessmentResult,
    DUAAError,
    DUAAIncompleteError,
)
from src.protocols.runtime.compliance.uk.duaa.scope import is_duaa_in_scope, is_significant_decision
from src.protocols.runtime.compliance.uk.duaa.special_data import assess_special_category
from src.protocols.runtime.compliance.uk.duaa.safeguards import (
    assess_safeguards,
    check_safeguards_complete,
)
from src.protocols.runtime.compliance.uk.duaa.engine import DUAAEngine
from src.protocols.runtime.compliance.uk.duaa.dpa2018_part3 import DPA2018Part3Engine
from src.protocols.runtime.compliance.uk.duaa.dpa2018_part4 import DPA2018Part4Engine

__all__ = [
    # Schema types
    "DecisionType",
    "SignificantDecisionType",
    "SafeguardType",
    "SafeguardStatus",
    "SpecialCategoryRestriction",
    "CompetentAuthority",
    "IntelligenceService",
    "DUAAAssessmentVerdict",
    "SafeguardAssessment",
    "Art22BAssessment",
    "ScopeDetermination",
    "DPA2018Part3ScopeResult",
    "DPA2018Part3SpecialData",
    "DPA2018Part4ScopeResult",
    "DPA2018Part4SpecialData",
    "DUAAAssessmentResult",
    # Errors
    "DUAAError",
    "DUAAIncompleteError",
    # Engines
    "DUAAEngine",
    "DPA2018Part3Engine",
    "DPA2018Part4Engine",
    # Functions
    "is_duaa_in_scope",
    "is_significant_decision",
    "assess_special_category",
    "assess_safeguards",
    "check_safeguards_complete",
]
