"""
Policy Linker — WQ-306.

PolicyRuleLinker:   records which rule_ids are bound to which policy_ids.
PolicyDecisionLinker: records which decision_ids reference which policy_ids.

Design constraints:
    - All link records are immutable tuples stored in-memory.
    - No I/O in this module.
    - Thread-safe.
    - Policies and rules are referenced by string IDs only — no object references stored.
    - A single rule may be linked to multiple policies; a single policy may cover many rules.
    - A single decision may reference multiple policies.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Dict, List, NamedTuple, Optional


class RulePolicyLink(NamedTuple):
    """
    A single policy-to-rule link record.

    Fields
    ------
    policy_id       : Policy identifier.
    rule_id         : Governance rule identifier.
    policy_version  : Semver version of the policy at link time.
    rule_version    : Semver version of the rule at link time.
    linked_at       : ISO8601 UTC timestamp.
    linked_by       : Optional actor_id who created the link.
    """

    policy_id: str
    rule_id: str
    policy_version: str
    rule_version: str
    linked_at: str
    linked_by: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "policy_id": self.policy_id,
            "rule_id": self.rule_id,
            "policy_version": self.policy_version,
            "rule_version": self.rule_version,
            "linked_at": self.linked_at,
            "linked_by": self.linked_by,
        }


class DecisionPolicyLink(NamedTuple):
    """
    A single decision-to-policy reference record.

    Fields
    ------
    decision_id     : Decision artifact identifier.
    policy_id       : Policy identifier referenced by the decision.
    policy_version  : Semver version of the policy at reference time.
    referenced_at   : ISO8601 UTC timestamp.
    actor           : Optional actor_id who made the decision.
    """

    decision_id: str
    policy_id: str
    policy_version: str
    referenced_at: str
    actor: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "decision_id": self.decision_id,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "referenced_at": self.referenced_at,
            "actor": self.actor,
        }


class PolicyRuleLinker:
    """
    Records and queries policy-to-rule links.

    Thread-safe. Append-only.

    Methods
    -------
    link_rule(policy_id, rule_id, policy_version, rule_version, linked_by)
        Create and store a RulePolicyLink.

    get_rules_for_policy(policy_id) -> List[RulePolicyLink]
        Return all links for a given policy.

    get_policies_for_rule(rule_id) -> List[RulePolicyLink]
        Return all links for a given rule.

    list_all() -> List[RulePolicyLink]
        Return all stored links.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._links: List[RulePolicyLink] = []

    def link_rule(
        self,
        policy_id: str,
        rule_id: str,
        policy_version: str,
        rule_version: str,
        linked_by: Optional[str] = None,
    ) -> RulePolicyLink:
        now = datetime.now(timezone.utc).isoformat()
        link = RulePolicyLink(
            policy_id=policy_id,
            rule_id=rule_id,
            policy_version=policy_version,
            rule_version=rule_version,
            linked_at=now,
            linked_by=linked_by,
        )
        with self._lock:
            self._links.append(link)
        return link

    def get_rules_for_policy(self, policy_id: str) -> List[RulePolicyLink]:
        with self._lock:
            return [lnk for lnk in self._links if lnk.policy_id == policy_id]

    def get_policies_for_rule(self, rule_id: str) -> List[RulePolicyLink]:
        with self._lock:
            return [lnk for lnk in self._links if lnk.rule_id == rule_id]

    def list_all(self) -> List[RulePolicyLink]:
        with self._lock:
            return list(self._links)


class PolicyDecisionLinker:
    """
    Records and queries policy references in decision artifacts.

    Thread-safe. Append-only.

    Methods
    -------
    link_decision(decision_id, policy_id, policy_version, actor)
        Create and store a DecisionPolicyLink.

    get_decisions_for_policy(policy_id) -> List[DecisionPolicyLink]
        Return all decisions referencing a given policy.

    get_policies_for_decision(decision_id) -> List[DecisionPolicyLink]
        Return all policies referenced by a given decision.

    list_all() -> List[DecisionPolicyLink]
        Return all stored links.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._links: List[DecisionPolicyLink] = []

    def link_decision(
        self,
        decision_id: str,
        policy_id: str,
        policy_version: str,
        actor: Optional[str] = None,
    ) -> DecisionPolicyLink:
        now = datetime.now(timezone.utc).isoformat()
        link = DecisionPolicyLink(
            decision_id=decision_id,
            policy_id=policy_id,
            policy_version=policy_version,
            referenced_at=now,
            actor=actor,
        )
        with self._lock:
            self._links.append(link)
        return link

    def get_decisions_for_policy(self, policy_id: str) -> List[DecisionPolicyLink]:
        with self._lock:
            return [lnk for lnk in self._links if lnk.policy_id == policy_id]

    def get_policies_for_decision(self, decision_id: str) -> List[DecisionPolicyLink]:
        with self._lock:
            return [lnk for lnk in self._links if lnk.decision_id == decision_id]

    def list_all(self) -> List[DecisionPolicyLink]:
        with self._lock:
            return list(self._links)
