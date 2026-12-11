"""Mode eligibility + authority + transition rules (WQ-UNI-3304)."""

from __future__ import annotations

from typing import Iterable

from src.protocols.runtime.agencyos_local.onboarding.modes import (
    MODE_BINDINGS,
    AuthorityLayer,
    Mode,
)

# Canonical pack-kind tags. Engineering tickets owning rule pack distribution
# (WQ-UNI-3307) emit these tags on each pack.
PACK_KIND_DEFAULT = "default"
PACK_KIND_MONITORING = "monitoring"
PACK_KIND_REGULATED_OVERLAY = "regulated_overlay"
PACK_KIND_AGENT_EXECUTION = "agent_execution"
PACK_KIND_ENTERPRISE = "enterprise"


_MODE_PACK_ELIGIBILITY: dict[Mode, frozenset[str]] = {
    Mode.M1: frozenset({PACK_KIND_DEFAULT}),
    Mode.M2: frozenset({PACK_KIND_DEFAULT, PACK_KIND_MONITORING}),
    Mode.M3: frozenset(
        {PACK_KIND_DEFAULT, PACK_KIND_MONITORING, PACK_KIND_REGULATED_OVERLAY}
    ),
    Mode.M4: frozenset({PACK_KIND_DEFAULT, PACK_KIND_AGENT_EXECUTION}),
    Mode.M5: frozenset({PACK_KIND_DEFAULT, PACK_KIND_ENTERPRISE}),
}


def eligible_rule_packs(
    mode: Mode, available_packs: Iterable[tuple[str, str]]
) -> list[tuple[str, str]]:
    """Return ``available_packs`` filtered to those eligible under ``mode``.

    ``available_packs`` items are ``(pack_id, pack_kind)`` tuples.
    """
    allowed = _MODE_PACK_ELIGIBILITY[mode]
    return [(pid, kind) for pid, kind in available_packs if kind in allowed]


def default_authority_layer(mode: Mode) -> AuthorityLayer:
    """Return the primary Level 1 authority layer bound to ``mode``."""
    return MODE_BINDINGS[mode].primary_authority_layer


def is_mode_change_allowed(
    current: Mode, target: Mode, enterprise_enrolled: bool
) -> bool:
    """Return True iff a mode change ``current -> target`` is permitted.

    Rules:
      * Enterprise enrolment forces and locks Mode.M5.
        - Any change away from M5 while enrolled is denied.
        - Any change into a non-M5 mode while enrolled is denied.
      * A user-initiated downgrade away from a non-user-downgradable mode
        is denied (only M5 is non-user-downgradable; covered by the
        enrolment rule above, so this guard is a defence-in-depth check
        in case the binding table evolves).
      * Same-mode "change" is a no-op and allowed.
    """
    if current == target:
        return True
    if enterprise_enrolled:
        return current == Mode.M5 and target == Mode.M5
    if not MODE_BINDINGS[current].user_downgradable and target != current:
        return False
    return True
