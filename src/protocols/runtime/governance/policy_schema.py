"""
WQ-302 — Policy Binding Schema.

Frozen dataclasses for organizational policy objects, versioned policy
records, rule-to-policy bindings, and policy references in decision artifacts.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - policy_id and binding_id are UUID4 strings; generation is caller responsibility.
    - All types have to_dict() returning a plain dict safe for JSON serialisation.
    - No I/O in this module.
    - Policy lifecycle states mirror RuleLifecycleState from WQ-287:
      DRAFT -> APPROVED -> ACTIVE -> DEPRECATED.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Policy Lifecycle State
# ---------------------------------------------------------------------------


class PolicyLifecycleState(str, Enum):
    """
    Lifecycle state for a policy version.

    Mirrors RuleLifecycleState (WQ-287) to ensure consistent audit semantics
    across rule and policy versioning.

    Legal transitions:
      DRAFT -> APPROVED
      APPROVED -> ACTIVE
      ACTIVE -> DEPRECATED
    """

    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    ACTIVE = "ACTIVE"
    DEPRECATED = "DEPRECATED"


_LEGAL_TRANSITIONS: dict[PolicyLifecycleState, set[PolicyLifecycleState]] = {
    PolicyLifecycleState.DRAFT: {PolicyLifecycleState.APPROVED},
    PolicyLifecycleState.APPROVED: {PolicyLifecycleState.ACTIVE},
    PolicyLifecycleState.ACTIVE: {PolicyLifecycleState.DEPRECATED},
    PolicyLifecycleState.DEPRECATED: set(),
}


class PolicyLifecycleTransitionError(Exception):
    """Raised when a policy lifecycle transition is not permitted."""


def validate_policy_transition(
    from_state: PolicyLifecycleState, to_state: PolicyLifecycleState
) -> None:
    """Raise PolicyLifecycleTransitionError if the transition is illegal."""
    allowed = _LEGAL_TRANSITIONS.get(from_state, set())
    if to_state not in allowed:
        raise PolicyLifecycleTransitionError(
            f"Illegal policy lifecycle transition: {from_state.value} -> {to_state.value}. "
            f"Allowed from {from_state.value}: "
            f"{[s.value for s in allowed] if allowed else 'none'}"
        )


# ---------------------------------------------------------------------------
# PolicyObject
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PolicyObject:
    """
    WQ-302 — Core policy identity record.

    Represents an organizational policy that can be bound to governance rules.

    Fields:
        policy_id:    Unique identifier string, e.g. "POL-001".
        name:         Human-readable policy name.
        version:      Semver string, e.g. "1.0.0".
        jurisdiction: Regulatory jurisdiction, e.g. "EU", "US-CA", "GLOBAL".
        created_at:   ISO8601 UTC timestamp of policy creation.
        updated_at:   ISO8601 UTC timestamp of last update.
        owner:        Optional actor_id of the policy owner.
    """

    policy_id: str
    name: str
    version: str
    jurisdiction: str
    created_at: str
    updated_at: str
    owner: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "policy_id": self.policy_id,
            "name": self.name,
            "version": self.version,
            "jurisdiction": self.jurisdiction,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "owner": self.owner,
        }


# ---------------------------------------------------------------------------
# PolicyVersionEntry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PolicyVersionEntry:
    """
    WQ-302 — Versioned policy lifecycle entry.

    Appended to PolicyVersionStore on each lifecycle state transition.
    Mirrors RuleVersionEntry from WQ-287 for consistent audit semantics.

    Fields:
        policy_id:        Policy identifier.
        version:          Semver string of this version.
        lifecycle_state:   Current PolicyLifecycleState.
        timestamp:        ISO8601 UTC of this transition.
        author:           Optional actor_id who authored this version.
        approver:         Optional actor_id who approved this version (None until APPROVED).
    """

    policy_id: str
    version: str
    lifecycle_state: PolicyLifecycleState
    timestamp: str
    author: Optional[str] = None
    approver: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "policy_id": self.policy_id,
            "version": self.version,
            "lifecycle_state": self.lifecycle_state.value,
            "timestamp": self.timestamp,
            "author": self.author,
            "approver": self.approver,
        }


# ---------------------------------------------------------------------------
# PolicyBinding
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PolicyBinding:
    """
    WQ-302 — Declarative mapping from a governance rule to a policy.

    Records which policy (at which version) a given rule (at which version)
    implements. Bindings are immutable after creation — new entries are
    added when mappings change.

    Fields:
        binding_id:   UUID4 string, unique per binding. Caller-generated.
        rule_id:      Governance rule identifier, e.g. "GOV-R001".
        rule_version: Semver string of the rule at binding time.
        policy_id:    Policy identifier, e.g. "POL-001".
        policy_version: Semver string of the policy at binding time.
        bound_at:     ISO8601 UTC when this binding was created.
        bound_by:     actor_id of the actor who created the binding.
        org_id:       Organization scope (WQ-UNI-2993). Required, no default.
                      Stamped by the authenticated caller's org context; never
                      from a request body/query param.
    """

    binding_id: str
    rule_id: str
    rule_version: str
    policy_id: str
    policy_version: str
    bound_at: str
    bound_by: str
    org_id: str
    # Supersession: when a policy version is revised, a new PolicyBinding is
    # created with supersedes_binding_id pointing at the prior binding. The
    # prior binding itself is never modified — the "is it still current?"
    # answer is derived at query time by checking whether any later binding
    # references it. Retirement without replacement is recorded as a binding
    # with is_retirement=True; its policy_version is the same as the
    # predecessor's but no new enforcement is implied.
    supersedes_binding_id: Optional[str] = None
    is_retirement: bool = False

    def to_dict(self) -> dict:
        return {
            "binding_id": self.binding_id,
            "rule_id": self.rule_id,
            "rule_version": self.rule_version,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "bound_at": self.bound_at,
            "bound_by": self.bound_by,
            "org_id": self.org_id,
            "supersedes_binding_id": self.supersedes_binding_id,
            "is_retirement": self.is_retirement,
        }


# ---------------------------------------------------------------------------
# PolicyReference (for decision artifact extension)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PolicyReference:
    """
    WQ-302 — Policy reference embedded in decision artifacts.

    Added to ResolutionResult.policy_references after evaluation.
    Enables auditor to trace a decision back to the exact policy
    and rule versions that were active.

    Fields:
        policy_id:      Policy identifier.
        policy_version: Semver string of the policy version.
        binding_id:     Binding identifier linking this policy to its rule.
        rule_id:        Governance rule identifier.
        rule_version:   Semver string of the rule version.
    """

    policy_id: str
    policy_version: str
    binding_id: str
    rule_id: str
    rule_version: str

    def to_dict(self) -> dict:
        return {
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "binding_id": self.binding_id,
            "rule_id": self.rule_id,
            "rule_version": self.rule_version,
        }