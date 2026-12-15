"""Sync protocol interfaces + backfill state machine per WQ-UNI-3274 §5 + §8.

Interface-only. No transport, no storage. State-machine constants and
transition validation live here so downstream transport implementations
inherit the rules.
"""
from __future__ import annotations

from enum import Enum
from typing import Iterable, Protocol, runtime_checkable

from src.protocols.runtime.cross_layer.envelope import Envelope, Layer


class BackfillState(str, Enum):
    """§8 state machine for an offline layer rejoining."""
    OFFLINE = "offline"
    RECONNECTING = "reconnecting"
    RECONCILING = "reconciling"
    ACKING = "acking"
    LIVE = "live"


class SyncOperation(str, Enum):
    """§5 transport operations available between layer pairs."""
    PUSH = "push"
    PULL = "pull"
    ACK = "ack"
    SUPERSEDE = "supersede"
    BACKFILL = "backfill"
    REG_ATTENTION_PROMOTE = "reg_attention_promote"


# §5 per-pair operation matrix. Key: (from_layer, to_layer) -> allowed ops.
_PAIR_OPS: dict[tuple[Layer, Layer], frozenset[SyncOperation]] = {
    (Layer.LOCAL, Layer.LAN): frozenset({
        SyncOperation.PUSH, SyncOperation.PULL, SyncOperation.BACKFILL,
    }),
    (Layer.LAN, Layer.LOCAL): frozenset({
        SyncOperation.ACK, SyncOperation.PULL,
    }),
    (Layer.LAN, Layer.ENTERPRISE): frozenset({
        SyncOperation.PUSH, SyncOperation.PULL, SyncOperation.BACKFILL,
    }),
    (Layer.ENTERPRISE, Layer.LAN): frozenset({
        SyncOperation.ACK, SyncOperation.SUPERSEDE,
    }),
    (Layer.ENTERPRISE, Layer.LOCAL): frozenset({
        SyncOperation.ACK,
    }),
    (Layer.ENTERPRISE, Layer.REGULATORY_DISCOVERY): frozenset({
        SyncOperation.PUSH, SyncOperation.PULL,
    }),
    (Layer.REGULATORY_DISCOVERY, Layer.ENTERPRISE): frozenset({
        SyncOperation.ACK, SyncOperation.REG_ATTENTION_PROMOTE,
    }),
}


# §8 backfill state machine. Linear forward path; OFFLINE may also be
# re-entered from LIVE if the link drops.
_BACKFILL_TRANSITIONS: dict[BackfillState, frozenset[BackfillState]] = {
    BackfillState.OFFLINE: frozenset({BackfillState.RECONNECTING}),
    BackfillState.RECONNECTING: frozenset({
        BackfillState.RECONCILING, BackfillState.OFFLINE,
    }),
    BackfillState.RECONCILING: frozenset({
        BackfillState.ACKING, BackfillState.OFFLINE,
    }),
    BackfillState.ACKING: frozenset({
        BackfillState.LIVE, BackfillState.OFFLINE,
    }),
    BackfillState.LIVE: frozenset({BackfillState.OFFLINE}),
}


INVALID_TRANSITION_MSG = "invalid backfill transition: {src} -> {dst}"


def validate_transition(src: BackfillState, dst: BackfillState) -> None:
    """Raise ValueError if (src -> dst) is not in the §8 state machine."""
    allowed = _BACKFILL_TRANSITIONS.get(src, frozenset())
    if dst not in allowed:
        raise ValueError(INVALID_TRANSITION_MSG.format(src=src.value, dst=dst.value))


def allowed_operations(from_layer: Layer, to_layer: Layer) -> frozenset[SyncOperation]:
    """Return the set of sync operations §5 permits for a layer pair.

    Cross-layer skips return empty (forbidden in steady state). Backfill
    mode permits skips with explicit transport=backfill custody hops, but
    that policy is enforced at the custody layer, not here.
    """
    if from_layer == to_layer:
        return frozenset()
    return _PAIR_OPS.get((from_layer, to_layer), frozenset())


@runtime_checkable
class SyncProtocol(Protocol):
    """Protocol interface every transport implementation must satisfy.

    No default body — concrete transports (out of design scope) supply
    push/pull/backfill behaviour. State-machine and pair-matrix checks
    are exposed as module-level helpers so implementations cannot skip
    them.
    """

    def push(self, envelopes: Iterable[Envelope], *, to_layer: Layer) -> None: ...

    def pull(self, *, from_layer: Layer, since_envelope_id: str | None = None) -> Iterable[Envelope]: ...

    def backfill(self, envelopes: Iterable[Envelope], *, to_layer: Layer) -> None: ...

    def ack(self, envelope_ids: Iterable[str], *, to_layer: Layer) -> None: ...

    def current_state(self) -> BackfillState: ...

    def transition(self, dst: BackfillState) -> None: ...
