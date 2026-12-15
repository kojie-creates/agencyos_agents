"""
WQ-325 — Read-only output façade.

Exposes a curated, immutable view of governance outputs to governed-system
consumers. No setters, no mutable references to internal stores escape.
Each getter returns frozen dataclass copies (or a tuple of them).

Field selection is deliberately minimal — identity + version + active flag +
timestamps — enough for governed-system enforcement, no more.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------------
# Frozen view shapes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FrozenPolicy:
    """Read-only view of a policy binding for governed-system consumers."""

    binding_id: str
    rule_id: str
    rule_version: str
    policy_id: str
    policy_version: str
    bound_at: str


@dataclass(frozen=True)
class FrozenOverride:
    """Read-only view of an override in effect."""

    override_id: str
    target_workflow_id: Optional[str]
    target_trace_id: Optional[str]
    status: str
    requested_at: str
    expires_at: Optional[str]


@dataclass(frozen=True)
class FrozenKillSwitchState:
    """Read-only view of a kill switch state for a scope."""

    switch_id: str
    scope: str
    activated: bool
    activated_at: Optional[str]
    deactivated_at: Optional[str]


# ---------------------------------------------------------------------------
# Getters
# ---------------------------------------------------------------------------


def active_policies(binding_store) -> tuple[FrozenPolicy, ...]:
    """Return a tuple of FrozenPolicy copies for every binding in the store."""
    bindings = binding_store.list_all_bindings()
    return tuple(
        FrozenPolicy(
            binding_id=b.binding_id,
            rule_id=b.rule_id,
            rule_version=b.rule_version,
            policy_id=b.policy_id,
            policy_version=b.policy_version,
            bound_at=b.bound_at,
        )
        for b in bindings
    )


def overrides_in_effect(override_store) -> tuple[FrozenOverride, ...]:
    """Return a tuple of FrozenOverride copies for every override in the store."""
    overrides = override_store.list_all()
    return tuple(
        FrozenOverride(
            override_id=o.override_id,
            target_workflow_id=o.target_workflow_id,
            target_trace_id=o.target_trace_id,
            status=o.status.value if hasattr(o.status, "value") else str(o.status),
            requested_at=o.requested_at,
            expires_at=o.expires_at,
        )
        for o in overrides
    )


def kill_switch_state(switch, scope: str = "global") -> FrozenKillSwitchState:
    """Return a FrozenKillSwitchState for the given scope (default: global)."""
    state = switch.get_state(scope)
    if state is None:
        return FrozenKillSwitchState(
            switch_id=scope,
            scope=scope,
            activated=False,
            activated_at=None,
            deactivated_at=None,
        )
    return FrozenKillSwitchState(
        switch_id=state.switch_id,
        scope=state.scope,
        activated=state.activated,
        activated_at=state.activated_at,
        deactivated_at=state.deactivated_at,
    )


def current_rule_version(version_store, rule_id: str) -> Optional[str]:
    """Return the current ACTIVE version string for rule_id, or None."""
    entry = version_store.get_current_version(rule_id)
    return entry.version if entry is not None else None
