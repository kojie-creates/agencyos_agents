"""Sync protocol + backfill state machine tests (WQ-UNI-3274 §5 + §8)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.cross_layer.envelope import Layer
from src.protocols.runtime.cross_layer.sync import (
    BackfillState,
    INVALID_TRANSITION_MSG,
    SyncOperation,
    SyncProtocol,
    allowed_operations,
    validate_transition,
)


# --- §8 backfill state machine ----------------------------------------------

def test_valid_forward_path():
    path = [
        (BackfillState.OFFLINE, BackfillState.RECONNECTING),
        (BackfillState.RECONNECTING, BackfillState.RECONCILING),
        (BackfillState.RECONCILING, BackfillState.ACKING),
        (BackfillState.ACKING, BackfillState.LIVE),
        (BackfillState.LIVE, BackfillState.OFFLINE),
    ]
    for src, dst in path:
        validate_transition(src, dst)  # must not raise


def test_offline_recovery_from_intermediate_states():
    # Any active state may drop back to OFFLINE.
    for src in (BackfillState.RECONNECTING, BackfillState.RECONCILING,
                BackfillState.ACKING, BackfillState.LIVE):
        validate_transition(src, BackfillState.OFFLINE)


def test_invalid_transition_raises():
    with pytest.raises(ValueError) as ei:
        validate_transition(BackfillState.OFFLINE, BackfillState.LIVE)
    assert "invalid backfill transition" in str(ei.value)
    assert "offline" in str(ei.value)
    assert "live" in str(ei.value)


def test_invalid_transition_message_template_used():
    msg = INVALID_TRANSITION_MSG.format(src="x", dst="y")
    assert "x -> y" in msg


def test_self_transition_invalid():
    with pytest.raises(ValueError):
        validate_transition(BackfillState.LIVE, BackfillState.LIVE)


def test_reconciling_cannot_skip_to_live():
    with pytest.raises(ValueError):
        validate_transition(BackfillState.RECONCILING, BackfillState.LIVE)


# --- §5 per-pair operation matrix -------------------------------------------

def test_local_to_lan_allows_push_pull_backfill():
    ops = allowed_operations(Layer.LOCAL, Layer.LAN)
    assert SyncOperation.PUSH in ops
    assert SyncOperation.PULL in ops
    assert SyncOperation.BACKFILL in ops


def test_local_to_enterprise_direct_forbidden():
    assert allowed_operations(Layer.LOCAL, Layer.ENTERPRISE) == frozenset()


def test_enterprise_to_lan_only_ack_or_supersede():
    ops = allowed_operations(Layer.ENTERPRISE, Layer.LAN)
    assert ops == frozenset({SyncOperation.ACK, SyncOperation.SUPERSEDE})


def test_reg_discovery_to_enterprise_promote_allowed():
    ops = allowed_operations(Layer.REGULATORY_DISCOVERY, Layer.ENTERPRISE)
    assert SyncOperation.REG_ATTENTION_PROMOTE in ops
    assert SyncOperation.PUSH not in ops


def test_same_layer_returns_empty():
    for layer in Layer:
        assert allowed_operations(layer, layer) == frozenset()


def test_reg_discovery_to_lower_layers_forbidden():
    assert allowed_operations(Layer.REGULATORY_DISCOVERY, Layer.LAN) == frozenset()
    assert allowed_operations(Layer.REGULATORY_DISCOVERY, Layer.LOCAL) == frozenset()


# --- Protocol interface ------------------------------------------------------

def test_sync_protocol_is_runtime_checkable():
    class _Impl:
        def push(self, envelopes, *, to_layer): pass
        def pull(self, *, from_layer, since_envelope_id=None): return []
        def backfill(self, envelopes, *, to_layer): pass
        def ack(self, envelope_ids, *, to_layer): pass
        def current_state(self): return BackfillState.LIVE
        def transition(self, dst): pass

    assert isinstance(_Impl(), SyncProtocol)


def test_sync_protocol_rejects_incomplete_impl():
    class _Incomplete:
        def push(self, envelopes, *, to_layer): pass

    assert not isinstance(_Incomplete(), SyncProtocol)
