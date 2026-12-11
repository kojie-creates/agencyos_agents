"""continuity.expiry -- facade re-export of the expiry family (REQ-3421-001..006).

Namespace strategy: this package exposes the claim expiry-window surface
as a **submodule**, not as a flattened symbol namespace. Mirrors the
correction / drift family shape (WQ-UNI-3419 / WQ-UNI-3420): pure
re-export, no behavior duplication, no symbol flattening.

Submodule map
-------------
- ``claim_window`` -- runtime.claims.expiry_policy + runtime.claims.expiry_sweeper (WQ-UNI-3358)

Source packages are not modified. This package adds no expiry policy,
sweeper, storage, UI, or runtime policy behavior; it only re-exports
symbols.
"""
from __future__ import annotations

from src.protocols.runtime.continuity.expiry import (  # noqa: F401
    claim_window,
)

__all__ = [
    "claim_window",
]
