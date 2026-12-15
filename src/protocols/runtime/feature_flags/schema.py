"""
FeatureFlag schema — WQ-356.

Immutable data types for the feature flag system.

Design constraints:
    - All types are frozen dataclasses or enums; no mutation after construction.
    - No I/O, no network, no cloud SDKs.
    - org_allowlist uses frozenset so it is hashable and immutable.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional


class FlagState(str, enum.Enum):
    """
    Lifecycle state of a feature flag.

    ENABLED   — Active for all orgs unconditionally.
    DISABLED  — Inactive for all orgs unconditionally. Instant-disable
                sets a flag to this state; evaluation always returns False.
    ROLLOUT   — Partially active. Evaluation defers to RolloutRule.
    """

    ENABLED = "enabled"
    DISABLED = "disabled"
    ROLLOUT = "rollout"


@dataclass(frozen=True)
class RolloutRule:
    """
    Controls which organisations receive a feature during ROLLOUT state.

    Fields:
        org_allowlist:  Explicit set of org_id values for which the feature
                        is active. An empty frozenset means no org is active
                        even if state is ROLLOUT.
        description:    Human-readable description of why this rollout exists.
    """

    org_allowlist: frozenset = field(default_factory=frozenset)
    description: str = ""

    def is_allowed(self, org_id: str) -> bool:
        """Return True when org_id is in the explicit allowlist."""
        return org_id in self.org_allowlist

    def to_dict(self) -> dict:
        return {
            "org_allowlist": sorted(self.org_allowlist),
            "description": self.description,
        }


@dataclass(frozen=True)
class FeatureFlag:
    """
    Declaration of a single feature flag.

    Fields:
        key:          Unique identifier for this flag (e.g. 'new_dashboard').
        state:        Current lifecycle state (ENABLED, DISABLED, ROLLOUT).
        rollout_rule: Populated when state is ROLLOUT; ignored otherwise.
        description:  Human-readable description of what this flag gates.
    """

    key: str
    state: FlagState
    rollout_rule: Optional[RolloutRule] = None
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "state": self.state.value,
            "rollout_rule": self.rollout_rule.to_dict() if self.rollout_rule else None,
            "description": self.description,
        }
