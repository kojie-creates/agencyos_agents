"""
GDPR Art 17 Right to Erasure Enforcement — WQ-UNI-366.

GDPR Article 17 enforcement workflow:
  - Reactive path: data subject erasure requests
  - Proactive path: Art 5 StorageLimitationBreach event subscription
  - Four-phase lifecycle: RECEIVED -> EVALUATION -> ERASURE/REFUSAL
  - Five Art 17(3) refusal grounds independently evaluated
  - Non-atomic cascading erasure with per-store status tracking
  - 72h SLA enforcement with LateErasureAlert

Instrument: gdpr-art17-v1
Regulatory basis: GDPR Regulation (EU) 2016/679, Art 17
"""

from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasurePhase,
    ErasureRequestTrigger,
    StoreErasureStatus,
    ErasureRequest,
    ErasureAttestation,
    ErasureRefusalAttestation,
    RefusalGround,
    GroundEvaluationResult,
    LateErasureAlert,
    Art17Schema,
)
from src.protocols.runtime.compliance.gdpr.art17.request import (
    IdentityVerificationError,
    ActorNotFoundError,
    ActorDeactivatedError,
    MissingAuthorizationError,
    create_erasure_request,
    verify_data_subject_identity,
)
from src.protocols.runtime.compliance.gdpr.art17.grounds import (
    RefusalGroundEvaluator,
    FreedomOfExpressionEvaluator,
    LegalObligationEvaluator,
    PublicInterestEvaluator,
    PublicHealthEvaluator,
    ArchivingResearchEvaluator,
    ALL_GROUND_EVALUATORS,
    evaluate_all_grounds,
)
from src.protocols.runtime.compliance.gdpr.art17.erasure_engine import (
    CascadingErasureEngine,
    CascadingErasureResult,
    StoreErasureCommand,
)
from src.protocols.runtime.compliance.gdpr.art17.lifecycle import (
    Art17LifecycleStateMachine,
    LifecycleTransitionError,
)
from src.protocols.runtime.compliance.gdpr.art17.event_handlers import (
    StorageLimitationBreachHandler,
)
from src.protocols.runtime.compliance.gdpr.art17.engine import (
    Art17Engine,
    Art17EngineResult,
)

__all__ = [
    # Schema
    "ErasurePhase",
    "ErasureRequestTrigger",
    "StoreErasureStatus",
    "ErasureRequest",
    "ErasureAttestation",
    "ErasureRefusalAttestation",
    "RefusalGround",
    "GroundEvaluationResult",
    "LateErasureAlert",
    "Art17Schema",
    # Request
    "IdentityVerificationError",
    "ActorNotFoundError",
    "ActorDeactivatedError",
    "MissingAuthorizationError",
    "create_erasure_request",
    "verify_data_subject_identity",
    # Grounds
    "RefusalGroundEvaluator",
    "FreedomOfExpressionEvaluator",
    "LegalObligationEvaluator",
    "PublicInterestEvaluator",
    "PublicHealthEvaluator",
    "ArchivingResearchEvaluator",
    "ALL_GROUND_EVALUATORS",
    "evaluate_all_grounds",
    # Erasure engine
    "CascadingErasureEngine",
    "CascadingErasureResult",
    "StoreErasureCommand",
    # Lifecycle
    "Art17LifecycleStateMachine",
    "LifecycleTransitionError",
    # Event handlers
    "StorageLimitationBreachHandler",
    # Engine
    "Art17Engine",
    "Art17EngineResult",
]
