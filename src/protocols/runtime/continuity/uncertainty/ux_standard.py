"""continuity.uncertainty.ux_standard -- re-export of uncertainty UX surface.

REQ-3412-XXX (WQ-UNI-3424). Surfaces the already-shipped uncertainty UX
standard primitives so Memory-node consumers can import via
``from src.protocols.runtime.continuity.uncertainty import ux_standard``.

Sources:
- ``runtime/evidence/shared_envelope.py`` (WQ-UNI-3369 UncertaintyState +
  shared envelope helpers)
- ``runtime/governance/intelligence/uncertainty_engine.py`` (WQ-UNI-3288
  governance uncertainty engine: facets + assessment).

Surface re-exported verbatim; no behavior duplication. No edits to source
modules.
"""
from __future__ import annotations

from src.protocols.runtime.evidence.shared_envelope import (  # noqa: F401
    SharedEvidenceEnvelope,
    UncertaintyState,
    create_envelope,
    is_shared_field,
)
from src.protocols.runtime.governance.intelligence.uncertainty_engine import (  # noqa: F401
    FACET_MISSING_EVIDENCE,
    FACET_MODEL_DERIVED_ONLY_PROOF,
    FACET_STALE_POLICY,
    FACET_UNCLEAR_JURISDICTION,
    FACET_WEAK_AUTHORITY_CHAIN,
    FACETS,
    EvidenceSource,
    PolicyVersion,
    UncertaintyAssessment,
    UncertaintyFinding,
    assess_uncertainty,
)

__all__ = [
    "FACETS",
    "FACET_MISSING_EVIDENCE",
    "FACET_MODEL_DERIVED_ONLY_PROOF",
    "FACET_STALE_POLICY",
    "FACET_UNCLEAR_JURISDICTION",
    "FACET_WEAK_AUTHORITY_CHAIN",
    "EvidenceSource",
    "PolicyVersion",
    "SharedEvidenceEnvelope",
    "UncertaintyAssessment",
    "UncertaintyFinding",
    "UncertaintyState",
    "assess_uncertainty",
    "create_envelope",
    "is_shared_field",
]
