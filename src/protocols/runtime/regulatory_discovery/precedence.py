"""Multi-jurisdiction precedence (design §7).

Delegates control-strictness conflict resolution to the existing
`runtime.compliance.jurisdiction_conflict_engine.JurisdictionConflictEngine`.

We do NOT reimplement most-restrictive-wins precedence here. This module
is a thin adapter that maps Regulatory-Discovery pack matches into the
JurisdictionComplianceState list shape the existing engine expects.
"""

from __future__ import annotations

from typing import List, Optional, Sequence

from src.protocols.runtime.compliance.jurisdiction_compliance import JurisdictionComplianceState
from src.protocols.runtime.compliance.jurisdiction_conflict_engine import (
    JurisdictionConflict,
    JurisdictionConflictEngine,
)

from .pack import RegulatoryPack


class PrecedenceResolver:
    """Adapter around JurisdictionConflictEngine for matched-pack sets."""

    def __init__(self, engine: Optional[JurisdictionConflictEngine] = None) -> None:
        self._engine = engine or JurisdictionConflictEngine()

    def order_matched_packs(self, packs: Sequence[RegulatoryPack]) -> List[RegulatoryPack]:
        """Union semantics (design §7.1): every matched pack applies.

        Returns packs in a stable deterministic order:
            (jurisdiction, regime_family, pack_id) ascending.
        """
        return sorted(
            packs,
            key=lambda p: (p.jurisdiction, p.regime_family, p.pack_id),
        )

    def resolve_conflict(
        self,
        states: Sequence[JurisdictionComplianceState],
    ) -> Optional[JurisdictionConflict]:
        """Delegate to the existing JurisdictionConflictEngine."""
        return self._engine.evaluate(list(states))
