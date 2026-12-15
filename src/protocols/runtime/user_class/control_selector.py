"""
runtime/user_class/control_selector.py -- WQ-UNI-054

Control profile selection based on user class sensitivity tier.

Maps a UserClassification to a ControlProfile — a frozen, deterministic
description of which governance control IDs apply for that tier.

Design decisions:
- ControlProfile is frozen and self-describing (carries the user_class it
  was selected for, to prevent misapplication across tier boundaries).
- ControlSelector requires an exhaustive mapping at construction time: if a
  UserClass tier has no entry in the mapping, select() raises rather than
  silently applying a default. This enforces explicit governance intent for
  every tier.
- control_ids is a frozenset so callers get O(1) membership checks and the
  contract cannot be mutated downstream.
- The selector has no I/O and no side effects. It is a pure lookup.
- Callers obtain a ControlProfile then consult it during governance control
  application. The profile itself does not apply controls.

Usage:
    from src.protocols.runtime.user_class.control_selector import ControlProfile, ControlSelector
    from src.protocols.runtime.user_class.schema import UserClass

    profiles = {
        UserClass.STANDARD:   ControlProfile(UserClass.STANDARD,   frozenset(["CTL-001", "CTL-002"])),
        UserClass.MINOR:      ControlProfile(UserClass.MINOR,       frozenset(["CTL-001", "CTL-002", "CTL-010", "CTL-011"])),
        UserClass.VULNERABLE: ControlProfile(UserClass.VULNERABLE,  frozenset(["CTL-001", "CTL-002", "CTL-010", "CTL-012"])),
        UserClass.ENTERPRISE: ControlProfile(UserClass.ENTERPRISE,  frozenset(["CTL-001", "CTL-003", "CTL-020"])),
    }
    selector = ControlSelector(profiles=profiles)
    profile = selector.select(classification)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet

from src.protocols.runtime.user_class.schema import UserClass, UserClassification, UserClassificationError


# ---------------------------------------------------------------------------
# Control profile
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ControlProfile:
    """
    Immutable governance control profile for a specific user class tier.

    Fields:
      user_class   -- The UserClass tier this profile applies to.
      control_ids  -- Frozenset of canonical governance control identifiers
                      that must be enforced for this tier.
    """

    user_class: UserClass
    control_ids: FrozenSet[str]

    def to_dict(self) -> dict:
        return {
            "user_class": self.user_class.value,
            "control_ids": sorted(self.control_ids),
        }


# ---------------------------------------------------------------------------
# Selector
# ---------------------------------------------------------------------------


class ControlSelector:
    """
    Selects the ControlProfile that applies to a given UserClassification.

    Construction:
      profiles -- dict mapping every UserClass tier to a ControlProfile.
                  Must be exhaustive: all four UserClass values must be present.
                  Raises ValueError on construction if any tier is missing.

    Raises ValueError at construction if profiles is not exhaustive.
    """

    def __init__(self, profiles: dict[UserClass, ControlProfile]) -> None:
        missing = [cls for cls in UserClass if cls not in profiles]
        if missing:
            raise ValueError(
                f"ControlSelector: profiles mapping is not exhaustive. "
                f"Missing tiers: {[c.value for c in missing]}. "
                "Every UserClass must have an explicit ControlProfile."
            )
        # Validate that each profile's user_class matches its key.
        for tier, profile in profiles.items():
            if profile.user_class != tier:
                raise ValueError(
                    f"ControlSelector: profile key {tier.value!r} does not match "
                    f"profile.user_class {profile.user_class.value!r}. "
                    "Keys and profile.user_class must be consistent."
                )
        self._profiles: dict[UserClass, ControlProfile] = dict(profiles)

    def select(self, classification: UserClassification) -> ControlProfile:
        """
        Return the ControlProfile for the given classification's user_class.

        Parameters:
          classification -- A UserClassification produced by the engine.

        Returns:
          ControlProfile for the classification's tier.

        Raises:
          UserClassificationError(REASON_UNVERIFIABLE_INPUT) -- if the
              classification's user_class is not in the profiles mapping
              (should not occur if construction validation passed, but guards
              against runtime mutation of the classification object).
        """
        profile = self._profiles.get(classification.user_class)
        if profile is None:
            raise UserClassificationError(
                subject_id=classification.subject_id,
                reason=UserClassificationError.REASON_UNVERIFIABLE_INPUT,
                detail=(
                    f"No ControlProfile registered for UserClass "
                    f"'{classification.user_class.value}'. "
                    "This is a configuration error in the ControlSelector."
                ),
            )
        return profile
