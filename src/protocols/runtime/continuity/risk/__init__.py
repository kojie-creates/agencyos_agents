"""continuity.risk -- facade re-export of long-arc risk register surfaces.

Namespace strategy mirrors the sibling continuity facades (correction,
drift, expiry, provenance, uncertainty): the risk surface is exposed as
a **submodule** (``discourse_feedback``), not flattened. Pure re-export,
no behavior duplication, no edits to source modules.

Submodule map
-------------
- ``discourse_feedback`` -- runtime.governance.discourse_risk_register
  (LoopKind, Severity, EntryStatus, DiscourseRiskEntry, EntryNotFoundError,
  DiscourseRiskRegister).

Source modules are not modified.
"""
from __future__ import annotations

from src.protocols.runtime.continuity.risk import (  # noqa: F401
    discourse_feedback,
)

__all__ = [
    "discourse_feedback",
]
