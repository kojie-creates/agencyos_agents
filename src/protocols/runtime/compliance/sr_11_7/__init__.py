"""
SR 11-7 Model Risk Management compliance module.

This package implements SR 11-7 (Supervision and Regulation 11-7) guidance
on model risk management, including:
  - Model risk tiering (WQ-UNI-100)
  - Challenger model validation (WQ-UNI-099)
"""

from .model_risk_tiering import (
    RiskLevel,
    ValidationIntensity,
    MonitoringIntensity,
    TierCriteria,
    ModelRiskTier,
    TierRequirements,
    TierStore,
    ModelRiskTieringEngine,
    create_default_tier_criteria,
    create_default_tier_requirements,
)

from .challenger_validation import (
    ChallengerType,
    ValidationStatus,
    FindingSeverity,
    FindingCategory,
    ChallengerModel,
    IndependentValidator,
    ValidationExecution,
    ValidationFinding,
    RemediationTracking,
    ChallengerValidationStore,
    ChallengerValidationEngine,
)

__all__ = [
    # Model risk tiering exports
    "RiskLevel",
    "ValidationIntensity",
    "MonitoringIntensity",
    "TierCriteria",
    "ModelRiskTier",
    "TierRequirements",
    "TierStore",
    "ModelRiskTieringEngine",
    "create_default_tier_criteria",
    "create_default_tier_requirements",
    # Challenger validation exports
    "ChallengerType",
    "ValidationStatus",
    "FindingSeverity",
    "FindingCategory",
    "ChallengerModel",
    "IndependentValidator",
    "ValidationExecution",
    "ValidationFinding",
    "RemediationTracking",
    "ChallengerValidationStore",
    "ChallengerValidationEngine",
]
