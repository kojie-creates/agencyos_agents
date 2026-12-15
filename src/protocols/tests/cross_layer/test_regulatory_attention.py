"""Monotonic-upward regulatory_attention tests (WQ-UNI-3274 §7)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.cross_layer.envelope import Layer, RegulatoryAttention
from src.protocols.runtime.cross_layer.regulatory_attention import (
    DowngradeNotAllowed,
    RegulatoryAttentionPropagator,
)


def test_initial_state_is_none():
    p = RegulatoryAttentionPropagator()
    assert p.current("corr-x") == RegulatoryAttention.NONE


def test_promotion_is_monotonic_upward():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.WATCH, emitter_layer=Layer.LOCAL)
    assert p.current("c") == RegulatoryAttention.WATCH
    p.promote("c", RegulatoryAttention.FLAGGED, emitter_layer=Layer.LAN)
    assert p.current("c") == RegulatoryAttention.FLAGGED
    p.promote("c", RegulatoryAttention.ESCALATED, emitter_layer=Layer.ENTERPRISE)
    assert p.current("c") == RegulatoryAttention.ESCALATED


def test_lower_promotion_is_noop():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.FLAGGED, emitter_layer=Layer.LOCAL)
    result = p.promote("c", RegulatoryAttention.WATCH, emitter_layer=Layer.LOCAL)
    assert result == RegulatoryAttention.FLAGGED
    assert p.current("c") == RegulatoryAttention.FLAGGED


def test_equal_promotion_is_noop():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.WATCH, emitter_layer=Layer.LOCAL)
    result = p.promote("c", RegulatoryAttention.WATCH, emitter_layer=Layer.LAN)
    assert result == RegulatoryAttention.WATCH


def test_non_rd_cannot_downgrade():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.FLAGGED, emitter_layer=Layer.ENTERPRISE)
    for layer in (Layer.LOCAL, Layer.LAN, Layer.ENTERPRISE):
        with pytest.raises(DowngradeNotAllowed, match="only Regulatory Discovery"):
            p.downgrade(
                "c", RegulatoryAttention.WATCH,
                emitter_layer=layer, signed=True, reason="x",
            )


def test_rd_downgrade_requires_signed_envelope():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.FLAGGED, emitter_layer=Layer.ENTERPRISE)
    with pytest.raises(DowngradeNotAllowed, match="signed"):
        p.downgrade(
            "c", RegulatoryAttention.WATCH,
            emitter_layer=Layer.REGULATORY_DISCOVERY,
            signed=False, reason="x",
        )


def test_rd_downgrade_requires_reason():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.FLAGGED, emitter_layer=Layer.ENTERPRISE)
    with pytest.raises(DowngradeNotAllowed, match="reason"):
        p.downgrade(
            "c", RegulatoryAttention.WATCH,
            emitter_layer=Layer.REGULATORY_DISCOVERY,
            signed=True, reason="",
        )


def test_escalated_is_sticky():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.ESCALATED, emitter_layer=Layer.ENTERPRISE)
    with pytest.raises(DowngradeNotAllowed, match="sticky"):
        p.downgrade(
            "c", RegulatoryAttention.FLAGGED,
            emitter_layer=Layer.REGULATORY_DISCOVERY,
            signed=True, reason="reviewed",
        )


def test_downgrade_must_strictly_lower():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.WATCH, emitter_layer=Layer.LOCAL)
    with pytest.raises(DowngradeNotAllowed, match="strictly lower"):
        p.downgrade(
            "c", RegulatoryAttention.WATCH,
            emitter_layer=Layer.REGULATORY_DISCOVERY,
            signed=True, reason="r",
        )
    with pytest.raises(DowngradeNotAllowed, match="strictly lower"):
        p.downgrade(
            "c", RegulatoryAttention.FLAGGED,  # higher
            emitter_layer=Layer.REGULATORY_DISCOVERY,
            signed=True, reason="r",
        )


def test_rd_downgrade_succeeds_with_all_conditions():
    p = RegulatoryAttentionPropagator()
    p.promote("c", RegulatoryAttention.FLAGGED, emitter_layer=Layer.ENTERPRISE)
    new = p.downgrade(
        "c", RegulatoryAttention.WATCH,
        emitter_layer=Layer.REGULATORY_DISCOVERY,
        signed=True, reason="reg reviewed and cleared",
    )
    assert new == RegulatoryAttention.WATCH
    assert p.current("c") == RegulatoryAttention.WATCH


def test_correlation_ids_isolated():
    p = RegulatoryAttentionPropagator()
    p.promote("c1", RegulatoryAttention.FLAGGED, emitter_layer=Layer.LOCAL)
    p.promote("c2", RegulatoryAttention.WATCH, emitter_layer=Layer.LOCAL)
    assert p.current("c1") == RegulatoryAttention.FLAGGED
    assert p.current("c2") == RegulatoryAttention.WATCH
    assert p.current("c3") == RegulatoryAttention.NONE
