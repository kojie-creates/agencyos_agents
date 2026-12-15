"""
GDPR Art 22 Automated Decision-Making Enforcement — WQ-UNI-367.

GDPR Article 22 restricts decisions based solely on automated processing
(including profiling) that have legal or similarly significant effects.

Module structure:
  schema.py        — GateVerdict, ExceptionType, ExceptionResult, Art22Attestation,
                     Art22Schema (EVF v2 10-domain wrapper)
  scope.py         — is_art22_in_scope() pure function
  exceptions.py    — 4 independent exception evaluators
  gate.py          — Art22Gate.evaluate() main gate logic
  human_review.py  — HumanReviewRequired event, HumanReviewSubmission record
  engine.py        — Art22Engine orchestrator
  conditions.py    — Art22ScopeUnblockedCondition + get_art22_attestation()

EVF instrument: gdpr-art22-v1
Regulatory basis: GDPR Regulation (EU) 2016/679, Art 22
"""

from src.protocols.runtime.compliance.gdpr.art22.schema import (
    GateVerdict,
    ExceptionType,
    ExceptionResult,
    Art22Attestation,
    Art22Schema,
)
from src.protocols.runtime.compliance.gdpr.art22.scope import is_art22_in_scope, ScopeDetermination
from src.protocols.runtime.compliance.gdpr.art22.exceptions import (
    ConsentExceptionEvaluator,
    ContractPerformanceExceptionEvaluator,
    LegalAuthorityExceptionEvaluator,
    VitalInterestsExceptionEvaluator,
    ALL_EXCEPTION_EVALUATORS,
)
from src.protocols.runtime.compliance.gdpr.art22.gate import Art22Gate, GateVerdictResult
from src.protocols.runtime.compliance.gdpr.art22.human_review import (
    HumanReviewRequired,
    HumanReviewSubmission,
    human_review_required_event,
)
from src.protocols.runtime.compliance.gdpr.art22.conditions import (
    Art22ScopeUnblockedCondition,
    get_art22_attestation,
)
from src.protocols.runtime.compliance.gdpr.art22.engine import Art22Engine, Art22AssessmentResult

__all__ = [
    # Schema
    "GateVerdict",
    "ExceptionType",
    "ExceptionResult",
    "Art22Attestation",
    "Art22Schema",
    # Scope
    "is_art22_in_scope",
    "ScopeDetermination",
    # Exceptions
    "ConsentExceptionEvaluator",
    "ContractPerformanceExceptionEvaluator",
    "LegalAuthorityExceptionEvaluator",
    "VitalInterestsExceptionEvaluator",
    "ALL_EXCEPTION_EVALUATORS",
    # Gate
    "Art22Gate",
    "GateVerdictResult",
    # Human Review
    "HumanReviewRequired",
    "HumanReviewSubmission",
    "human_review_required_event",
    # Conditions
    "Art22ScopeUnblockedCondition",
    "get_art22_attestation",
    # Engine
    "Art22Engine",
    "Art22AssessmentResult",
]
