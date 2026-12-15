#!/usr/bin/env python3
"""
Policy Decision Point (PDP) - Missing Pillar 1 (from Gemma-4-E4B review)

Externalizes authorization rules from service code. The Token Engine /
IntakeGateway ask the PDP: "Can Actor X with Scope Y perform Action Z on
Resource R?" instead of hardcoding rules.

Policy Administration Point (PAP) updates the policy_rules table;
Policy Enforcement Point (PEP = IntakeGateway/TokenEngine) queries the PDP.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any


@dataclass(frozen=True)
class PolicyRule:
    """An externalized authorization policy rule."""
    rule_id: str
    rule_code: str  # matches csmm_rules convention: ^[A-Z]{3}-[0-9]{4}$
    action_type: str
    permission_level: str
    resource_pattern: Optional[str]
    decision: str  # "allow" / "deny" / "require_approval"
    is_active: bool = True
    created_at: datetime = None


@dataclass(frozen=True)
class PolicyQuery:
    """A PDP query: who, what, where."""
    actor_id: str
    action_type: str
    permission_level: str
    resource_pattern: Optional[str]


@dataclass(frozen=True)
class PolicyDecision:
    """PDP answer to a query."""
    decision: str  # allow / deny / require_approval
    matched_rule_id: Optional[str]
    reasoning: str


class PolicyDecisionPoint:
    """
    Dedicated PDP layer. Separates policy definition (PAP) from enforcement (PEP).

    Compliance officers / product managers can adjust rules in the policy_rules
    table WITHOUT requiring code deployment.
    """

    def __init__(self, db_gateway: Any = None, rules: Optional[List[PolicyRule]] = None):
        self.db_gateway = db_gateway
        self._rules: Dict[str, PolicyRule] = {}
        if rules:
            for r in rules:
                self._rules[r.rule_id] = r

    def evaluate(self, query: PolicyQuery) -> PolicyDecision:
        """
        Evaluate a policy query against active rules.

        Returns allow / deny / require_approval based on matched rule.
        """
        matched = None
        for rule in self._rules.values():
            if (not rule.is_active):
                continue
            if (rule.action_type == query.action_type
                and rule.permission_level == query.permission_level
                and (rule.resource_pattern is None
                     or rule.resource_pattern == query.resource_pattern)):
                matched = rule
                break

        if matched:
            return PolicyDecision(decision=matched.decision,
                                  matched_rule_id=matched.rule_id,
                                  reasoning=f"Rule {matched.rule_code} applied to {query.action_type}")
        # Default: deny (fail-closed)
        return PolicyDecision(decision="deny",
                              matched_rule_id=None,
                              reasoning="No matching active policy rule - fail-closed denial")

    def add_rule(self, rule: PolicyRule) -> str:
        """PAP operation: add/adjust a policy rule (no code deployment needed)."""
        self._rules[rule.rule_id] = rule
        if self.db_gateway:
            try:
                self.db_gateway.execute(
                    "INSERT INTO policy_rules "
                    "(rule_code, action_type, permission_level, resource_pattern, "
                    "decision, is_active, created_at) VALUES ($1,$2,$3,$4,$5,$6,$7)",
                    rule.rule_code, rule.action_type, rule.permission_level,
                    rule.resource_pattern or "", rule.decision, rule.is_active,
                    (rule.created_at or datetime.now(timezone.utc)).isoformat()
                )
            except Exception as e:
                print(f"Failed to store policy rule in DB: {e}")
        return rule.rule_id

    def deactivate_rule(self, rule_id: str) -> bool:
        """PAP operation: deactivate a rule without code deployment."""
        if rule_id in self._rules:
            r = self._rules[rule_id]
            self._rules[rule_id] = PolicyRule(
                rule_id=r.rule_id, rule_code=r.rule_code,
                action_type=r.action_type, permission_level=r.permission_level,
                resource_pattern=r.resource_pattern, decision=r.decision,
                is_active=False, created_at=r.created_at)
            return True
        return False


if __name__ == "__main__":
    pdp = PolicyDecisionPoint()
    # Seed two rules (PAP-style, externalized)
    pdp.add_rule(PolicyRule(rule_id="PR-001", rule_code="AUTH-R0001",
                            action_type="tool.invoke", permission_level="read",
                            resource_pattern=None, decision="allow"))
    pdp.add_rule(PolicyRule(rule_id="PR-002", rule_code="AUTH-R0002",
                            action_type="tool.invoke", permission_level="write",
                            resource_pattern="*.customer.*", decision="require_approval"))

    q1 = PolicyQuery(actor_id="pi.gemma@example.com", action_type="tool.invoke",
                     permission_level="read", resource_pattern=None)
    d1 = pdp.evaluate(q1)
    print(f"Read query -> {d1.decision} (rule {d1.matched_rule_id})")

    q2 = PolicyQuery(actor_id="pi.gemma@example.com", action_type="tool.invoke",
                     permission_level="write", resource_pattern="*.customer.*")
    d2 = pdp.evaluate(q2)
    print(f"Write query -> {d2.decision} (rule {d2.matched_rule_id})")

    # Unmatched query -> fail-closed deny
    q3 = PolicyQuery(actor_id="bio.qwen-byte", action_type="data.export",
                     permission_level="admin", resource_pattern="*.secret.*")
    d3 = pdp.evaluate(q3)
    print(f"Unmatched query -> {d3.decision} ({d3.reasoning})")
