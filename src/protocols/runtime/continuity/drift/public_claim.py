"""continuity.drift.public_claim — re-export of public-claim drift surface (WQ-UNI-3352).

Composes two source modules whose symbols are co-emitted by the
public-claim drift workflow:
- ``runtime.claims.drift_monitor`` — evaluator + drift event + queue
- ``runtime.claims.store``         — claim envelope + registry

Surface re-exported verbatim; no behavior duplication.
"""
from __future__ import annotations

from src.protocols.runtime.claims.drift_monitor import (  # noqa: F401
    ClaimEvaluator,
    CorrectionDraftQueue,
    EvaluationResult,
    PublicClaimDriftEvent,
    UnknownClaimKindError,
    default_draft_queue,
    register_resolver,
    resolver_for,
)
from src.protocols.runtime.claims.store import (  # noqa: F401
    Claim,
    ClaimStore,
    claim_store,
)

__all__ = [
    "UnknownClaimKindError",
    "EvaluationResult",
    "PublicClaimDriftEvent",
    "register_resolver",
    "resolver_for",
    "CorrectionDraftQueue",
    "default_draft_queue",
    "ClaimEvaluator",
    "Claim",
    "ClaimStore",
    "claim_store",
]
