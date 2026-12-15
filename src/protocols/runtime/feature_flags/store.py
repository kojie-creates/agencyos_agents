"""
FeatureFlagStore — WQ-356.

In-memory store for feature flags. Supports:
    - Registration of new flags.
    - Per-org rollout assignment.
    - Instant synchronous disable.
    - Read access for the evaluator.

Design constraints:
    - No persistence; flags are re-seeded at application startup.
    - No cloud SDKs, no network I/O.
    - Instant disable is synchronous: after disable() returns, every
      subsequent evaluate() call for that key returns False.
    - All public mutating methods return None so callers cannot chain
      mutations silently.
"""

from __future__ import annotations

from typing import Optional

from .schema import FeatureFlag, FlagState, RolloutRule


class FeatureFlagStore:
    """
    Mutable registry of FeatureFlag entries.

    Intended as a deployment-scoped singleton, but safe to instantiate
    per-test because it carries no global state.
    """

    def __init__(self) -> None:
        self._flags: dict[str, FeatureFlag] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, flag: FeatureFlag) -> None:
        """
        Register a feature flag.

        Raises ValueError if a flag with the same key is already registered.
        Callers must explicitly call disable() or update() to change state.
        """
        if flag.key in self._flags:
            raise ValueError(
                f"Flag '{flag.key}' is already registered. "
                "Use update() to change an existing flag."
            )
        self._flags[flag.key] = flag

    def update(self, flag: FeatureFlag) -> None:
        """
        Replace an existing flag with a new definition.

        Raises KeyError if the flag has not been registered yet.
        """
        if flag.key not in self._flags:
            raise KeyError(
                f"Flag '{flag.key}' is not registered. Use register() first."
            )
        self._flags[flag.key] = flag

    # ------------------------------------------------------------------
    # Per-org rollout
    # ------------------------------------------------------------------

    def set_rollout(
        self,
        flag_key: str,
        org_allowlist: frozenset,
        description: str = "",
    ) -> None:
        """
        Transition flag_key to ROLLOUT state with the given org_allowlist.

        Raises KeyError if the flag is not registered.
        No-op if the flag is already DISABLED (disabled flags cannot be
        re-activated via set_rollout; use update() with explicit state).
        """
        if flag_key not in self._flags:
            raise KeyError(f"Flag '{flag_key}' is not registered.")
        current = self._flags[flag_key]
        if current.state == FlagState.DISABLED:
            return
        rule = RolloutRule(org_allowlist=frozenset(org_allowlist), description=description)
        self._flags[flag_key] = FeatureFlag(
            key=flag_key,
            state=FlagState.ROLLOUT,
            rollout_rule=rule,
            description=current.description,
        )

    # ------------------------------------------------------------------
    # Instant disable
    # ------------------------------------------------------------------

    def disable(self, flag_key: str) -> None:
        """
        Immediately disable flag_key for all orgs.

        After this call returns, evaluate() always returns False for flag_key.
        Clears any existing rollout_rule.

        Raises KeyError if the flag is not registered.
        """
        if flag_key not in self._flags:
            raise KeyError(f"Flag '{flag_key}' is not registered.")
        current = self._flags[flag_key]
        self._flags[flag_key] = FeatureFlag(
            key=flag_key,
            state=FlagState.DISABLED,
            rollout_rule=None,
            description=current.description,
        )

    # ------------------------------------------------------------------
    # Read access
    # ------------------------------------------------------------------

    def get(self, flag_key: str) -> Optional[FeatureFlag]:
        """Return the FeatureFlag for flag_key, or None if not registered."""
        return self._flags.get(flag_key)

    def all_flags(self) -> list[FeatureFlag]:
        """Return a snapshot of all registered flags."""
        return list(self._flags.values())

    def to_dict(self) -> dict:
        return {key: flag.to_dict() for key, flag in self._flags.items()}
