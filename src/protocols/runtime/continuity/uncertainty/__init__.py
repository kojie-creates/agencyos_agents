"""continuity.uncertainty -- facade re-export of the uncertainty UX standard.

Namespace strategy mirrors the sibling continuity facades (correction,
drift, expiry, provenance): the uncertainty UX surface is exposed as a
**submodule** (``ux_standard``), not flattened. Pure re-export, no
behavior duplication, no edits to source modules.

Submodule map
-------------
- ``ux_standard`` -- runtime.evidence.shared_envelope (UncertaintyState +
  SharedEvidenceEnvelope + is_shared_field + create_envelope) and
  runtime.governance.intelligence.uncertainty_engine (FACET_* constants,
  PolicyVersion, EvidenceSource, UncertaintyFinding, UncertaintyAssessment,
  assess_uncertainty).

Source modules are not modified.
"""
from __future__ import annotations

from src.protocols.runtime.continuity.uncertainty import (  # noqa: F401
    ux_standard,
)

__all__ = [
    "ux_standard",
]
