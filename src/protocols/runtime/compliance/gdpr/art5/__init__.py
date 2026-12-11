"""
GDPR Art 5 Principles Enforcement Engine — WQ-UNI-365.

GDPR Article 5 defines seven core principles governing all personal data processing:
  (a) Lawfulness, fairness, transparency
  (b) Purpose limitation
  (c) Data minimisation
  (d) Accuracy
  (e) Storage limitation
  (f) Integrity and confidentiality
  (2) Accountability

Module structure:
  schema.py          — Core data structures: PrincipleStatus, RiskSignal,
                       PrincipleResult, Art5Attestation, Art5PrinciplesSchema
  events.py          — Breach event types: StorageLimitationBreach
  validators.py      — 7 independent principle validators
  aggregator.py      — Art5PrinciplesAggregator: composites 7 results into attestation
  engine.py          — Art5PrinciplesEngine: top-level orchestration
  conditions.py      — Art5LegitimacyBasisCondition for downstream Article gates
  domain_completion.py — Art5DomainCompletionEngine subclass
  submission_validator.py — EVFSubmissionEngine-compatible validator

EVF instrument: gdpr-art5-v1
Regulatory basis: GDPR Regulation (EU) 2016/679, Art 5
"""

from src.protocols.runtime.compliance.gdpr.art5.schema import (
    PrincipleStatus,
    RiskSignal,
    PrincipleResult,
    Art5Attestation,
    Art5PrinciplesSchema,
)
from src.protocols.runtime.compliance.gdpr.art5.events import StorageLimitationBreach
from src.protocols.runtime.compliance.gdpr.art5.validators import (
    LawfulnessValidator,
    PurposeLimitationValidator,
    DataMinimisationValidator,
    StorageLimitationValidator,
    AccuracyValidator,
    IntegrityValidator,
    AccountabilityValidator,
)
from src.protocols.runtime.compliance.gdpr.art5.aggregator import Art5PrinciplesAggregator
from src.protocols.runtime.compliance.gdpr.art5.engine import Art5PrinciplesEngine, Art5AssessmentResult
from src.protocols.runtime.compliance.gdpr.art5.conditions import Art5LegitimacyBasisCondition

__all__ = [
    # Schema
    "PrincipleStatus",
    "RiskSignal",
    "PrincipleResult",
    "Art5Attestation",
    "Art5PrinciplesSchema",
    # Events
    "StorageLimitationBreach",
    # Validators
    "LawfulnessValidator",
    "PurposeLimitationValidator",
    "DataMinimisationValidator",
    "StorageLimitationValidator",
    "AccuracyValidator",
    "IntegrityValidator",
    "AccountabilityValidator",
    # Aggregator
    "Art5PrinciplesAggregator",
    # Engine
    "Art5PrinciplesEngine",
    "Art5AssessmentResult",
    # Conditions
    "Art5LegitimacyBasisCondition",
]