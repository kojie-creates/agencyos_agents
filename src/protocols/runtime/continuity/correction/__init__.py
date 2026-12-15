"""continuity.correction — facade re-export of the correction family (REQ-3420-001..006).

Namespace strategy: this package exposes the two correction surfaces as
**submodules**, not as a flattened symbol namespace. Source modules
collide on common names (``ValidationError`` originates in the
decision_artifact correction-receipt module; EVF disputed-evidence
exposes its own validation/transition errors), so flattening would
force ad-hoc renames and break "re-export, no rename" discipline
(WQ-UNI-3429).

Submodule map
-------------
- ``claim_retraction``  — runtime.decision_artifact.correction_receipt (WQ-UNI-3355 + 3370)
- ``dispute_state``     — runtime.evf.disputed_evidence (WQ-UNI-3356)

Source packages are not modified. This package adds no correction or
dispute behavior; it only re-exports symbols.
"""
from __future__ import annotations

from src.protocols.runtime.continuity.correction import (  # noqa: F401
    claim_retraction,
    dispute_state,
)

__all__ = [
    "claim_retraction",
    "dispute_state",
]
