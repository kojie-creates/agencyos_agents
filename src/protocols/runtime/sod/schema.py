"""
SoD schema types — WQ-271.

Defines the three core types used throughout the segregation-of-duties layer:
  SoDRole             — canonical role identifiers for all constrained actions
  SoDConstraint       — one constraint rule: an action is prohibited when the
                        actor already holds a specific conflicting role
  SoDViolationRecord  — immutable record of a detected or attempted violation

Design decisions:
- SoDRole is a str Enum so values serialize cleanly to event payloads.
- SoDConstraint is frozen; constraint sets are built at startup and never
  mutated at runtime. No hardcoded constraint lists live here — they are
  injected at construction time into SoDEnforcer.
- SoDViolationRecord is frozen and carries a `blocked` flag so the log can
  distinguish enforcement outcomes from audit-only observations.
- `attempted_at` is an ISO 8601 UTC string, consistent with the rest of the
  runtime (see override_request.py, version_store.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class SoDRole(str, Enum):
    """SoD-enforced roles matching streamlined 3-tier model.

    A single actor may hold more than one role, but certain role combinations
    are prohibited on the same governance object within the same operation.

    With 3 tiers and no overlapping author/approver pairs for the same action,
    SoD is simpler. ADMIN is intentionally broad. SoD violations can only
    occur if someone holds conflicting secondary tags (future use).
    """

    USER = "user"
    MANAGER = "manager"
    ADMIN = "admin"
    RULE_AUTHOR = "rule_author"
    RULE_APPROVER = "rule_approver"


@dataclass(frozen=True)
class SoDConstraint:
    """
    A single segregation-of-duties constraint.

    Semantics: an actor attempting `action` is prohibited from proceeding if
    they already hold `prohibited_if_role` on the same governance object.

    Fields:
      action            — the action being attempted (e.g. "approve_rule")
      prohibited_if_role — the role whose presence causes the conflict
                           (e.g. SoDRole.RULE_AUTHOR)

    Example — rule author cannot approve their own rule:
      SoDConstraint(action="approve_rule", prohibited_if_role=SoDRole.RULE_AUTHOR)
    """

    action: str
    prohibited_if_role: SoDRole


@dataclass(frozen=True)
class SoDViolationRecord:
    """
    Immutable record of a detected SoD violation (attempted or blocked).

    Fields:
      actor_id         — unique identifier of the actor who attempted the action
      action           — the action that was attempted
      conflicting_role — the role the actor held that triggered the constraint
      attempted_at     — ISO 8601 UTC timestamp of the attempt
      blocked          — True if the action was denied; False if the violation
                         was recorded for audit only (observation mode)
    """

    actor_id: str
    action: str
    conflicting_role: SoDRole
    attempted_at: str
    blocked: bool
