"""continuity.drift.vocabulary — re-export of runtime.claims.vocab_drift (WQ-UNI-3351).

Surface re-exported verbatim; no behavior duplication.
Source: ``runtime/claims/vocab_drift.py``.
"""
from __future__ import annotations

from src.protocols.runtime.claims.vocab_drift import (  # noqa: F401
    MissingAcceptanceError,
    ScanHit,
    ValidationError,
    VocabAcceptance,
    VocabAcceptanceStore,
    VocabDriftEvent,
    VocabTerm,
    derive_drift_events,
    load_vocabulary,
    scan_markdown,
    scan_marketing,
    scan_python,
)

__all__ = [
    "ValidationError",
    "MissingAcceptanceError",
    "VocabTerm",
    "ScanHit",
    "VocabDriftEvent",
    "VocabAcceptance",
    "load_vocabulary",
    "scan_markdown",
    "scan_python",
    "scan_marketing",
    "derive_drift_events",
    "VocabAcceptanceStore",
]
