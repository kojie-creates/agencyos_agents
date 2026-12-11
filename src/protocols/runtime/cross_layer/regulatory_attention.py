"""Monotonic-upward propagation per WQ-UNI-3274 design §7.

Rules:
- Within a correlation_id, regulatory_attention may only rise.
- Only a Regulatory Discovery emitter may downgrade, and only via a
  signed decision envelope; the downgrade applies prospectively only —
  historical envelopes retain their level.
- Reaching ESCALATED is sticky for the correlation_id lifetime.
"""
from __future__ import annotations

from src.protocols.runtime.cross_layer.envelope import Layer, RegulatoryAttention


class DowngradeNotAllowed(ValueError):
    """Raised when a non-RD emitter or unsigned envelope attempts to lower
    the regulatory_attention level."""


_ORDER: dict[RegulatoryAttention, int] = {
    RegulatoryAttention.NONE: 0,
    RegulatoryAttention.WATCH: 1,
    RegulatoryAttention.FLAGGED: 2,
    RegulatoryAttention.ESCALATED: 3,
}


def _rank(level: RegulatoryAttention) -> int:
    return _ORDER[level]


class RegulatoryAttentionPropagator:
    """Per-correlation_id state holder enforcing monotonic propagation."""

    def __init__(self) -> None:
        self._state: dict[str, RegulatoryAttention] = {}

    def current(self, correlation_id: str) -> RegulatoryAttention:
        return self._state.get(correlation_id, RegulatoryAttention.NONE)

    def promote(
        self,
        correlation_id: str,
        new_level: RegulatoryAttention,
        *,
        emitter_layer: Layer,
    ) -> RegulatoryAttention:
        """Raise the level if `new_level` exceeds current. Lower-or-equal
        promotions are no-ops. Returns the resulting level."""
        current = self.current(correlation_id)
        if _rank(new_level) > _rank(current):
            self._state[correlation_id] = new_level
            return new_level
        return current

    def downgrade(
        self,
        correlation_id: str,
        new_level: RegulatoryAttention,
        *,
        emitter_layer: Layer,
        signed: bool,
        reason: str,
    ) -> RegulatoryAttention:
        """Lower the level. Allowed only when:
        - emitter_layer == REGULATORY_DISCOVERY
        - the decision envelope is signed
        - current level is not ESCALATED (sticky per §7)
        - reason is non-empty
        Applies prospectively only — historical envelopes are unaffected
        (handled by callers; this helper tracks only the active level)."""
        if emitter_layer != Layer.REGULATORY_DISCOVERY:
            raise DowngradeNotAllowed(
                "only Regulatory Discovery may downgrade regulatory_attention"
            )
        if not signed:
            raise DowngradeNotAllowed(
                "downgrade requires a signed decision envelope"
            )
        if not reason:
            raise DowngradeNotAllowed("downgrade requires an explicit reason")
        current = self.current(correlation_id)
        if current == RegulatoryAttention.ESCALATED:
            raise DowngradeNotAllowed(
                "ESCALATED is sticky for the correlation_id lifetime"
            )
        if _rank(new_level) >= _rank(current):
            raise DowngradeNotAllowed(
                "downgrade must target a strictly lower level"
            )
        self._state[correlation_id] = new_level
        return new_level
