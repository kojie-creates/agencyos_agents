"""Custody append-only enforcement (WQ-UNI-3274 §3)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.cross_layer.custody import CustodyChain, CustodyHop, Transport
from src.protocols.runtime.cross_layer.envelope import Layer


def _hop(
    idx: int,
    *,
    prev: str = "h0",
    post: str = "h1",
    forwarded: str | None = "t1",
    layer: Layer = Layer.LOCAL,
    transport: Transport = Transport.PUSH,
    late: bool = False,
    signature: str | None = None,
) -> CustodyHop:
    return CustodyHop(
        hop_index=idx,
        actor_id="a",
        node_id="n",
        layer=layer,
        received_at="t0",
        forwarded_at=forwarded,
        transport=transport,
        prev_envelope_hash=prev,
        post_envelope_hash=post,
        late=late,
        signature=signature,
    )


def test_empty_chain():
    chain = CustodyChain()
    assert len(chain) == 0
    assert chain.hops == ()
    assert list(chain) == []


def test_append_hops_in_order():
    chain = CustodyChain()
    chain.append(_hop(0, prev="h0", post="h1"))
    chain.append(_hop(1, prev="h1", post="h2"))
    assert len(chain) == 2
    assert chain.hops[0].hop_index == 0
    assert chain.hops[1].hop_index == 1


def test_append_rejects_non_hop():
    chain = CustodyChain()
    with pytest.raises(TypeError):
        chain.append("not-a-hop")


def test_append_rejects_wrong_index():
    chain = CustodyChain()
    with pytest.raises(ValueError, match="hop_index must be 0"):
        chain.append(_hop(1))


def test_append_rejects_hash_mismatch():
    chain = CustodyChain()
    chain.append(_hop(0, prev="h0", post="h1"))
    with pytest.raises(ValueError, match="prev_envelope_hash"):
        chain.append(_hop(1, prev="WRONG", post="h2"))


def test_append_rejects_after_terminal_hop():
    chain = CustodyChain()
    chain.append(_hop(0, prev="h0", post="h1", forwarded=None))
    with pytest.raises(ValueError, match="terminal"):
        chain.append(_hop(1, prev="h1", post="h2"))


def test_replace_is_forbidden():
    chain = CustodyChain([_hop(0, prev="h0", post="h1")])
    with pytest.raises(PermissionError, match="append-only"):
        chain.replace(0, _hop(0, prev="h0", post="DIFFERENT"))


def test_hops_view_is_immutable_tuple():
    chain = CustodyChain([_hop(0)])
    view = chain.hops
    assert isinstance(view, tuple)
    # No method to mutate; verify in-place ops on view do not affect chain.
    with pytest.raises(AttributeError):
        view.append(_hop(1))  # type: ignore[attr-defined]


def test_hop_validation_index_negative():
    with pytest.raises(ValueError):
        _hop(-1)


def test_hop_validation_missing_actor():
    with pytest.raises(ValueError):
        CustodyHop(
            hop_index=0, actor_id="", node_id="n",
            layer=Layer.LOCAL, received_at="t",
            transport=Transport.PUSH,
            prev_envelope_hash="a", post_envelope_hash="b",
        )


def test_hop_validation_missing_hashes():
    with pytest.raises(ValueError):
        CustodyHop(
            hop_index=0, actor_id="a", node_id="n",
            layer=Layer.LOCAL, received_at="t",
            transport=Transport.PUSH,
            prev_envelope_hash="", post_envelope_hash="b",
        )


def test_enterprise_hop_requires_signature():
    with pytest.raises(ValueError, match="signature required"):
        _hop(0, layer=Layer.ENTERPRISE, signature=None)
    # Valid when signed
    _hop(0, layer=Layer.ENTERPRISE, signature="sig")


def test_regulatory_hop_requires_signature():
    with pytest.raises(ValueError, match="signature required"):
        _hop(0, layer=Layer.REGULATORY_DISCOVERY, signature=None)


def test_mark_backfill_requires_backfill_transport():
    chain = CustodyChain([_hop(0, prev="h0", post="h1")])
    bad = _hop(1, prev="h1", post="h2", transport=Transport.PUSH, late=True)
    with pytest.raises(ValueError, match="transport=BACKFILL"):
        chain.mark_backfill(bad)


def test_mark_backfill_requires_late_true():
    chain = CustodyChain([_hop(0, prev="h0", post="h1")])
    not_late = _hop(
        1, prev="h1", post="h2", transport=Transport.BACKFILL, late=False
    )
    with pytest.raises(ValueError, match="late=True"):
        chain.mark_backfill(not_late)


def test_mark_backfill_appends():
    chain = CustodyChain([_hop(0, prev="h0", post="h1")])
    bf = _hop(1, prev="h1", post="h2", transport=Transport.BACKFILL, late=True)
    chain.mark_backfill(bf)
    assert len(chain) == 2
    assert chain.hops[1].transport == Transport.BACKFILL


def test_chain_constructor_accepts_initial_hops():
    chain = CustodyChain([
        _hop(0, prev="h0", post="h1"),
        _hop(1, prev="h1", post="h2"),
    ])
    assert len(chain) == 2
