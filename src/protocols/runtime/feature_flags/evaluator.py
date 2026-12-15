"""
Feature flag evaluator — WQ-356.

Pure evaluation function with no side effects.

evaluate(store, org_id, flag_key) -> bool

Rules:
    ENABLED   -> True  (org_id is ignored)
    DISABLED  -> False (org_id is ignored; instant-disable guarantee)
    ROLLOUT   -> True iff org_id is in flag.rollout_rule.org_allowlist
    missing   -> False (unknown flags are inactive by default)

Design constraints:
    - Pure function; no I/O, no mutation, no global state.
    - Callers pass the store explicitly so this can be tested in isolation.
"""

from __future__ import annotations

from .schema import FlagState
from .store import FeatureFlagStore


def evaluate(store: FeatureFlagStore, org_id: str, flag_key: str) -> bool:
    """
    Return True when flag_key is active for org_id.

    Args:
        store:    The FeatureFlagStore holding registered flags.
        org_id:   The organisation identifier for the current request.
        flag_key: The flag to evaluate.

    Returns:
        bool — True if the feature is active, False otherwise.
    """
    flag = store.get(flag_key)

    if flag is None:
        # Unknown flags are inactive by default (fail-safe).
        return False

    if flag.state == FlagState.ENABLED:
        return True

    if flag.state == FlagState.DISABLED:
        return False

    # ROLLOUT: defer to per-org allowlist.
    if flag.state == FlagState.ROLLOUT:
        if flag.rollout_rule is None:
            # Misconfigured rollout with no rule — fail-safe to False.
            return False
        return flag.rollout_rule.is_allowed(org_id)

    # Defensive: unrecognised state — fail-safe.
    return False
