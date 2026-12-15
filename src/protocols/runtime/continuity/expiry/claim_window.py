"""continuity.expiry.claim_window -- re-export of runtime.claims.expiry_policy + expiry_sweeper (WQ-UNI-3358).

Claim expiry-window surface: policy loader + lookup store + sweeper +
expired/escalated event records. Surface re-exported verbatim; no
behavior duplication.

Sources:
- ``runtime/claims/expiry_policy.py``
- ``runtime/claims/expiry_sweeper.py``
"""
from __future__ import annotations

from src.protocols.runtime.claims.expiry_policy import (  # noqa: F401
    SEVERITY_ORDER,
    ValidationError,
    UnknownClaimKindError,
    ExpiryRule,
    ExpiryPolicy,
    load_policy,
    ExpiryPolicyStore,
)
from src.protocols.runtime.claims.expiry_sweeper import (  # noqa: F401
    Claim,
    ClaimStore,
    ClaimExpiredEvent,
    ClaimEscalatedEvent,
    ExpirySweeper,
)

__all__ = [
    "SEVERITY_ORDER",
    "ValidationError",
    "UnknownClaimKindError",
    "ExpiryRule",
    "ExpiryPolicy",
    "load_policy",
    "ExpiryPolicyStore",
    "Claim",
    "ClaimStore",
    "ClaimExpiredEvent",
    "ClaimEscalatedEvent",
    "ExpirySweeper",
]
