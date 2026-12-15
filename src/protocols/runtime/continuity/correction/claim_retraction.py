"""continuity.correction.claim_retraction — re-export of runtime.decision_artifact.correction_receipt (WQ-UNI-3355 + 3370).

Claim retraction / correction receipt surface (3355) plus the runtime
decision correction extension (3370). Surface re-exported verbatim;
no behavior duplication.
Source: ``runtime/decision_artifact/correction_receipt.py``.
"""
from __future__ import annotations

from src.protocols.runtime.decision_artifact.correction_receipt import (  # noqa: F401
    CorrectionKind,
    PropagationState,
    ValidationError,
    CorrectionReceipt,
    DecisionKind,
    DecisionPropagationState,
    SelfSupersessionError,
    ImmutableReceiptError,
    DecisionStoreProtocol,
    RuntimeCorrectionReceipt,
)

__all__ = [
    "CorrectionKind",
    "PropagationState",
    "ValidationError",
    "CorrectionReceipt",
    "DecisionKind",
    "DecisionPropagationState",
    "SelfSupersessionError",
    "ImmutableReceiptError",
    "DecisionStoreProtocol",
    "RuntimeCorrectionReceipt",
]
