"""continuity.risk.discourse_feedback -- facade re-export of the
discourse feedback-loop risk register.

Source: ``runtime.governance.discourse_risk_register`` (WQ-UNI-3350).

Pure re-export. No behavior is defined here; no source edits are made.
The symbols below are imported from the source module and are
object-identical to the source bindings.
"""
from __future__ import annotations

from src.protocols.runtime.governance.discourse_risk_register import (
    DiscourseRiskEntry,
    DiscourseRiskRegister,
    EntryNotFoundError,
    EntryStatus,
    LoopKind,
    Severity,
)

__all__ = [
    "DiscourseRiskEntry",
    "DiscourseRiskRegister",
    "EntryNotFoundError",
    "EntryStatus",
    "LoopKind",
    "Severity",
]
