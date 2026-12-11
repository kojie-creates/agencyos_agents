"""continuity.provenance -- facade re-export of the provenance family (REQ-3422-001..006).

Namespace strategy: this package exposes the two provenance surfaces as
**submodules**, not as a flattened symbol namespace. Source modules
collide on ingestion-state vocabulary (``IngestionVerificationState``
lives in ``runtime.evidence.shared_envelope`` and is referenced by both
``runtime.decision_artifact.claim_provenance`` and
``runtime.evidence.ingestion_gate``), so flattening would force
shadow-resolution or renames and break "re-export, no rename"
discipline (WQ-UNI-3429).

Submodule map
-------------
- ``ai_generation``   -- runtime.decision_artifact.claim_provenance (WQ-UNI-3359)
- ``ingestion_gate``  -- runtime.evidence.ingestion_gate + runtime.evidence.shared_envelope.IngestionVerificationState (WQ-UNI-3374)

Source packages are not modified. This package adds no provenance,
generation, or ingestion-gate behavior; it only re-exports symbols.
"""
from __future__ import annotations

from src.protocols.runtime.continuity.provenance import (  # noqa: F401
    ai_generation,
    ingestion_gate,
)

__all__ = [
    "ai_generation",
    "ingestion_gate",
]
