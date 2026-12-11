"""continuity.correction.dispute_state — re-export of runtime.evf.disputed_evidence (WQ-UNI-3356).

Disputed-evidence workflow state surface (record schema, store, state
machine, API). Surface re-exported verbatim; no behavior duplication.
Source: ``runtime/evf/disputed_evidence/``.
"""
from __future__ import annotations

from src.protocols.runtime.evf.disputed_evidence import (  # noqa: F401
    DisputeRecord,
    DisputeReasonCategory,
    DisputeState,
    ResolutionRequired,
    ResolutionOutcome,
    DisputeStore,
    DisputeNotFoundError,
    IllegalDisputeTransitionError,
    LEGAL_TRANSITIONS,
    assert_legal_transition,
    DisputeAPI,
    DisputeAPIAuthorizationError,
)

__all__ = [
    "DisputeRecord",
    "DisputeReasonCategory",
    "DisputeState",
    "ResolutionRequired",
    "ResolutionOutcome",
    "DisputeStore",
    "DisputeNotFoundError",
    "IllegalDisputeTransitionError",
    "LEGAL_TRANSITIONS",
    "assert_legal_transition",
    "DisputeAPI",
    "DisputeAPIAuthorizationError",
]
