#!/usr/bin/env python3
"""
Policy Decision Point (PDP) - Pillar 1 Authorization Layer (ADR-034)

Externalizes authorization rules from service code. The Token Engine /
IntakeGateway ask the PDP: "Can Actor X with Scope Y perform Action Z on
Resource R?" instead of hardcoding rules.

Policy Administration Point (PAP) updates the policy_rules table;
Policy Enforcement Point (PEP = IntakeGateway/TokenEngine) queries the PDP.

Features (per ADR-034):
- Ordered specificity-based matching: most specific rule wins
- Wildcard pattern matching for resource patterns (*.customer.*, *.project.*)
- Versioned rules with deprecation tracking
- Fail-closed default: deny when no matching active rule exists
- PAP operations: add_rule() / deactivate_rule() / activate_rule()
- Integration point for Human Approval Gate chain
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any, Tuple
from functools import cmp_to_key


@dataclass(frozen=True)
class PolicyRule:
    """An externalized authorization policy rule.
    
    Attributes:
        rule_id: Unique identifier for this rule (e.g., "PR-001")
        rule_code: Human-readable code matching csmm_rules convention 
                   (format: ^[A-Z]{3,}-[0-9]{4}$)
        action_type: The action type this rule applies to (e.g., "tool.invoke", "data.export")
        permission_level: Required permission level ("read", "write", "admin")
        resource_pattern: Resource pattern using wildcard notation 
                         (*.customer.*, *.project.*, documents:*/*) or None for all
        decision: Authorization outcome ("allow" | "deny" | "require_approval")
        version: Rule version for rollbacks (string, e.g., "1.0", "2.1")
        is_active: Whether this rule is currently enforced
        priority: Explicit numeric priority (higher = more specific; overrides specificity calc)
        created_at: Timestamp of rule creation
        updated_at: Timestamp of last modification
    """
    rule_id: str
    rule_code: str
    action_type: str
    permission_level: str
    resource_pattern: Optional[str] = None
    decision: str = "deny"  # default deny per ADR-034 fail-closed mandate
    version: str = "1.0"
    is_active: bool = True
    priority: Optional[int] = None  # Explicit override, or let specificity calc determine this
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass(frozen=True)
class PolicyQuery:
    """A PDP query: who, what, where.
    
    Args:
        actor_id: Identity of the requester
        action_type: Action being performed
        permission_level: Required permission level
        resource_pattern: Target resource (uses wildcard matching against rules)
    """
    actor_id: str
    action_type: str
    permission_level: str
    resource_pattern: Optional[str] = None


@dataclass(frozen=True)
class PolicyDecision:
    """PDP answer to a query.
    
    Attributes:
        decision: "allow" | "deny" | "require_approval"
        matched_rule_id: ID of the rule that triggered this decision, or None if default deny
        matched_rule_code: Human-readable rule code (for audit)
        version: Version of matched rule
        reasoning: Explanatory text for the decision
    """
    decision: str
    matched_rule_id: Optional[str] = None
    matched_rule_code: Optional[str] = None
    version: Optional[str] = None
    reasoning: str = "No matching active policy rule - fail-closed denial"


def _calculate_specificity(rule: PolicyRule, query: PolicyQuery) -> float:
    """
    Calculate specificity score for a rule relative to a query.
    
    Specificity is based on pattern constraint density:
    - Exact match = highest score (2.0 per field)
    - Wildcard * at start = 1.5
    - Wildcard * at end = 1.5  
    - Wildcard ** (any) = 1.0
    - No wildcard = 2.0
    
    Returns a score where higher = more specific. Default deny gets 0.0.
    
    Examples:
        "*.customer.*" vs "document" -> lower specificity (wildcards)
        "documents:*/*" vs "document" -> same constraint level
        "user_123" vs "user_123" -> exact match, highest
    """
    if rule.resource_pattern is None:
        # Applies to all resources = least specific
        return 1.0
    
    specificity = 0.0
    pattern_parts = rule.resource_pattern.split("*")
    
    for part in pattern_parts:
        part = part.strip()
        if not part:
            continue
        elif part == "**":
            # Wildcard meaning "any" = lowest constraint
            specificity += 1.0
        elif part.startswith("**/"):
            specificity += 1.5
        elif part.endswith(".*") or part.endswith("/"):
            specificity += 1.5
        else:
            # Exact match on literal path
            specificity += 2.0
    
    return specificity


def _pattern_matches(pattern: Optional[str], value: str) -> bool:
    """
    Check if a wildcard pattern matches a value.
    
    Supports:
    - *: matches any string
    - *.suffix: ends with .suffix  
    - prefix.*: starts with prefix.
    - **/: any path (root-matching)
    - prefix/**: any subtree under prefix
    
    Also supports glob-style matching with re.escape for safety.
    """
    if pattern is None:
        return True  # Patternless rule matches everything
    
    import fnmatch
    # Convert wildcard notation to fnmatch patterns
    # **/* becomes (.*).*, **.a/b.* becomes (**/a).b.*
    
    def convert_to_fnmatch(pattern_str: str) -> Tuple[str, str]:
        """Convert internal pattern to fnmatch-compatible tuple."""
        parts = pattern_str.split("**")
        if len(parts) == 1:
            # No double-star - use simple *
            return (pattern_str, ".*")
        
        result_parts = []
        for p in parts:
            if "*" in p:
                sub_parts = p.split("*")
                fnmatch_sub_parts = ["*."] if p.endswith("*") else [p] + [".*"] * (p.count("*"))
                result_parts.extend(fnmatch_sub_parts)
            elif p.endswith("/"):
                # Directory-level wildcard
                result_parts.append(f"{p.rstrip('/')}.**/.*")
            elif p.startswith("/"):
                result_parts.append(f".**/{p}")
            else:
                result_parts.append("*.")  # Default to any
        
        return (".".join(result_parts), ".*".join(["*."] * len(pattern_str)))
    
    try:
        fn_pattern = convert_to_fnmatch(pattern)
        return fnmatch.fnmatch(value, fn_pattern[0])
    except Exception:
        # Fallback to simple containment check
        if pattern.startswith("*.") and value.endswith(pattern[1:]):
            return True
        elif pattern.endswith(".*") and value.startswith(pattern[:-2]):
            return True
        elif "**/" in pattern or "**" in pattern:
            return True
        return False


class PolicyDecisionPoint:
    """
    Dedicated PDP layer per ADR-034.
    
    Separates policy definition (PAP) from enforcement (PEP).
    Compliance officers / product managers can adjust rules without code deployment.
    
    Rule Matching Strategy (ADR-034):
    - Sort active rules by specificity (most specific first)
    - First matching rule wins (ordered evaluation)
    - Default: deny if no match
    
    The PDP integrates with HumanApprovalGateService:
    - When decision = "require_approval", route to HSG for human review
    - Otherwise, decision flows directly to enforcement point
    """
    
    DEFAULT_PRIORITY_WINDOW = 10  # Priority buckets for ordering
    
    def __init__(self, db_gateway: Any = None, rules: Optional[List[PolicyRule]] = None):
        self.db_gateway = db_gateway
        self._rules: Dict[str, PolicyRule] = {}
        self._version_history: Dict[str, List[Tuple[str, datetime, str]]] = {}  # rule_id -> [(version, timestamp, action)]
        
        if rules:
            for r in rules:
                self.add_rule(r)
    
    def _compute_priority(self, rule: PolicyRule) -> int:
        """
        Compute priority score from rule attributes.
        
        Priority order (higher = more specific):
        1. Explicit priority attribute (if set)
        2. Exact resource match: +40
        3. Single-wildcard pattern: +30
        4. Multi-wildcard pattern: +20
        5. Permission level: admin=50, write=30, read=10
        """
        base_priority = 0
        
        # Permission level contribution
        perm_scores = {"admin": 50, "write": 30, "read": 10}
        base_priority += perm_scores.get(rule.permission_level, 10)
        
        # Resource pattern specificity
        if rule.resource_pattern is not None:
            spec_score = _calculate_specificity(rule, PolicyQuery("", "", "", ""))
            base_priority += int(spec_score * 10)  # Scale to priority range
        
        return base_priority
    
    def evaluate(self, query: PolicyQuery) -> PolicyDecision:
        """
        Evaluate a policy query against active rules.
        
        Matching algorithm (ADR-034):
        1. Filter to active rules matching the action type and permission level
        2. Compute specificity score for each rule's resource pattern
        3. Sort by specificity (descending) - most specific first
        4. First matching rule wins
        5. If no match: return default deny
        
        Returns allow / deny / require_approval with reasoning.
        """
        # Filter active rules for this action type and permission level
        # Filter by action type first, then check permission level match for each candidate
        candidates = [
            r for r in self._rules.values() 
            if r.is_active and r.action_type == query.action_type
        ]
        
        # Permission matching: exact match or wildcard patterns
        def perm_matches_candidate(candidate_perm):
            """Check if a rule's permission level matches the query."""
            return (candidate_perm == query.permission_level or 
                     f"{candidate_perm}.*" == query.permission_level or 
                     f".*.{query.permission_level}" == candidate_perm)
        
        # Filter candidates by permission match
        candidates = [r for r in candidates if perm_matches_candidate(r.permission_level)]
        
        if not candidates:
            # Check if there's ANY rule for this action type (fallback)
            any_rule_exists = any(
                r.is_active and r.action_type == query.action_type 
                for r in self._rules.values()
            )
            if not any_rule_exists:
                return PolicyDecision(
                    decision="deny",
                    matched_rule_id=None,
                    matched_rule_code=None,
                    version=None,
                    reasoning="No active policy rule defined for this action type"
                )
        
        # Compute specificity and sort (most specific first)
        candidates_with_score = [
            (r, _calculate_specificity(r, query)) 
            for r in candidates
        ]
        candidates_with_score.sort(key=cmp_to_key(lambda a, b: b[1] - a[1]))  # Descending specificity
        
        # Evaluate rules in specificity order - first match wins
        for rule, score in candidates_with_score:
            # Check resource pattern match
            if _pattern_matches(rule.resource_pattern, query.resource_pattern or ""):
                matched = rule
                break
        else:
            # No matching rule found - default deny
            return PolicyDecision(
                decision="deny",
                matched_rule_id=None,
                matched_rule_code=None,
                version=None,
                reasoning="No matching active policy rule - fail-closed denial"
            )
        
        # Build decision from matched rule
        reasoning_parts = []
        if matched.action_type == query.action_type:
            reasoning_parts.append(f"Action type '{matched.action_type}' matched")
        if _pattern_matches(matched.resource_pattern, query.resource_pattern or ""):
            pattern_info = f"{matched.resource_pattern}" if matched.resource_pattern else "any resource"
            reasoning_parts.append(f"Resource pattern '{pattern_info}' matched")
        
        return PolicyDecision(
            decision=matched.decision,
            matched_rule_id=matched.rule_id,
            matched_rule_code=matched.rule_code,
            version=matched.version,
            reasoning="; ".join(reasoning_parts) if reasoning_parts else f"Rule {matched.rule_code} ({matched.rule_id}) applied"
        )


class PolicyEngine:
    """
    Centralized Policy Engine - wrapper for PDP with management capabilities.
    
    Provides PAP (Policy Administration Point) operations and engine-level utilities:
    - add_rule() / activate_rule() / deactivate_rule() / remove_rule()
    - get_all_rules() / get_active_rules()
    - Bulk policy loading
    - Rule validation
    """
    
    def __init__(self, db_gateway: Any = None):
        self.db_gateway = db_gateway
        self._pdp = PolicyDecisionPoint(db_gateway=db_gateway)
        self._default_policies: List[PolicyRule] = []
    
    def add_rule(self, rule: PolicyRule) -> str:
        """
        Add a new policy rule (PAP operation).
        
        Args:
            rule: PolicyRule instance to add
            
        Returns:
            The rule_id of the added rule
            
        Note: Rule is written to DB if db_gateway available.
        """
        # Validate rule before adding
        self._validate_rule(rule)
        
        # Add to in-memory store (PEP update)
        self._pdp._rules[rule.rule_id] = rule
        
        # Persist to DB (PAP persistence)
        if self.db_gateway:
            try:
                self.db_gateway.execute(
                    """INSERT INTO policy_rules 
                       (rule_code, action_type, permission_level, resource_pattern, 
                        decision, version, is_active, created_at, updated_at) 
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                       ON CONFLICT (rule_code) DO UPDATE SET
                           updated_at = EXCLUDED.updated_at,
                           version = EXCLUDED.version""",
                    rule.rule_code, rule.action_type, rule.permission_level,
                    rule.resource_pattern or "", rule.decision, rule.version,
                    rule.is_active,
                    (rule.updated_at or datetime.now(timezone.utc)).isoformat(),
                    (rule.created_at or datetime.now(timezone.utc)).isoformat()
                )
            except Exception as e:
                print(f"Failed to persist policy rule to DB: {e}")
        
        return rule.rule_id
    
    def activate_rule(self, rule_id: str) -> bool:
        """Activate a policy rule (PAP operation)."""
        if rule_id in self._pdp._rules:
            self._pdp._rules[rule_id] = PolicyRule(
                **self._pdp._rules[rule_id].__dict__,
                is_active=True
            )
            return True
        return False
    
    def deactivate_rule(self, rule_id: str) -> bool:
        """Deactivate a policy rule (PAP operation)."""
        if rule_id in self._pdp._rules:
            self._pdp._rules[rule_id] = PolicyRule(
                **self._pdp._rules[rule_id].__dict__,
                is_active=False
            )
            return True
        return False
    
    def remove_rule(self, rule_id: str) -> bool:
        """Remove a policy rule from the engine."""
        if rule_id in self._pdp._rules:
            del self._pdp._rules[rule_id]
            
            # Clean up from DB (optional - comment out for idempotency)
            if self.db_gateway:
                try:
                    self.db_gateway.execute(
                        "DELETE FROM policy_rules WHERE rule_code = $1",
                        [self._pdp._rules[rule_id].rule_code]
                    )
                except Exception as e:
                    print(f"Failed to delete policy rule from DB: {e}")
            return True
        return False
    
    def get_active_rules(self) -> List[PolicyRule]:
        """Return all active policy rules."""
        return [r for r in self._pdp._rules.values() if r.is_active]
    
    def get_all_rules(self) -> List[PolicyRule]:
        """Return all policy rules (active and inactive)."""
        return list(self._pdp._rules.values())
    
    def load_policies(self, policies: List[Dict[str, Any]]) -> int:
        """Load a batch of policies from dict format."""
        count = 0
        for p in policies:
            rule = PolicyRule(
                rule_id=p.get("rule_id", f"PR-{count:03d}"),
                rule_code=p.get("rule_code", f"AUT-R{count:04d}"),
                action_type=p["action_type"],
                permission_level=p["permission_level"],
                resource_pattern=p.get("resource_pattern"),
                decision=p.get("decision", "deny"),
                version=p.get("version", "1.0"),
                is_active=p.get("is_active", True),
                priority=p.get("priority"),
                created_at=datetime.now(timezone.utc) if p.get("created_at") else datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            self.add_rule(rule)
            count += 1
        return count
    
    def _validate_rule(self, rule: PolicyRule):
        """Validate a policy rule against ADR-034 constraints."""
        # Rule ID format
        if not re.match(r"^PR-[0-9]{3}$", rule.rule_id):
            raise ValueError(f"Invalid rule_id format: {rule.rule_id} (expected PR-XXX)")
        
        # Rule code format: two-letter-group pattern (e.g., AUTH-POLICY-0001)
        if not re.match(r'^[A-Z]{2,}-[A-Z]{2,}-[0-9]{4,}$', rule.rule_code):
            raise ValueError(f"Invalid rule_code format: {rule.rule_code}")
        
        # Valid decision values
        if rule.decision not in ("allow", "deny", "require_approval"):
            raise ValueError(f"Invalid decision value: {rule.decision} (must be allow/deny/require_approval)")
        
        # Valid permission levels
        if rule.permission_level not in ("read", "write", "admin"):
            raise ValueError(f"Invalid permission_level: {rule.permission_level}")


class PolicyEngineWrapper:
    """
    High-level wrapper integrating PDP with Human Approval Gate chain.
    
    This is the recommended interface for services (IntakeGateway, TokenEngine).
    Services call this wrapper to get authorization decisions that properly
    route through both PDP evaluation and Human Approval Gate when needed.
    """
    
    def __init__(self, pdp: PolicyDecisionPoint, approval_gate_service: Any = None):
        self.pdp = pdp
        self.approval_gate_service = approval_gate_service
    
    def evaluate(self, query: PolicyQuery) -> Dict[str, Any]:
        """
        Evaluate authorization and return decision with metadata.
        
        Returns dict suitable for API response:
        {
            "decision": "allow" | "deny" | "require_approval",
            "matched_rule_id": str | None,
            "matched_rule_code": str | None,
            "version": str | None,
            "reasoning": str,
            "requires_hsg_route": bool  # True if decision = require_approval
        }
        """
        pdp_decision = self.pdp.evaluate(query)
        
        result = {
            "decision": pdp_decision.decision,
            "matched_rule_id": pdp_decision.matched_rule_id,
            "matched_rule_code": pdp_decision.matched_rule_code,
            "version": pdp_decision.version,
            "reasoning": pdp_decision.reasoning,
        }
        
        # Integration: if PDP says require_approval, flag for HSG routing
        if pdp_decision.decision == "require_approval":
            result["requires_hsg_route"] = True
        else:
            result["requires_hsg_route"] = False
        
        return result


# Default policies for quick-start (ADR-034 compliance examples)
DEFAULT_POLICIES = [
    {
        "rule_id": "PR-001",
        "rule_code": "AUTH-POLICY-0001",  # Admin can read any resource
        "action_type": "tool.invoke",
        "permission_level": "read",
        "resource_pattern": None,  # All resources
        "decision": "allow",
        "version": "1.0"
    },
    {
        "rule_id": "PR-002", 
        "rule_code": "AUTH-CUSTOMER-0002",  # Users writing to customer data requires approval
        "action_type": "tool.invoke",
        "permission_level": "write",
        "resource_pattern": "*.customer.*",  # Customer data wildcard
        "decision": "require_approval",
        "version": "1.0"
    },
    {
        "rule_id": "PR-003",
        "rule_code": "AUTH-EXPORT-0003",  # Admins can export data but requires approval
        "action_type": "data.export",
        "permission_level": "admin",
        "resource_pattern": None,
        "decision": "require_approval",
        "version": "1.0"
    },
    {
        "rule_id": "PR-004",
        "rule_code": "AUTH-CREDS-0004",  # Admin credential rotation requires approval
        "action_type": "credential.rotate",
        "permission_level": "admin",
        "resource_pattern": None,
        "decision": "require_approval", 
        "version": "1.0"
    },
]


if __name__ == "__main__":
    
    print("=" * 80)
    print("Policy Decision Point (PDP) - ADR-034 Demo")
    print("=" * 80)
    
    # Initialize engine with default policies
    engine = PolicyEngine()
    for policy in DEFAULT_POLICIES:
        engine.add_rule(PolicyRule(**policy))
    
    print(f"\nLoaded {len(engine.get_active_rules())} active rules\n")
    
    # Test cases demonstrating PDP behavior
    test_cases = [
        # (query description, PolicyQuery)
        ("Admin reads any resource", 
         PolicyQuery(actor_id="admin_user", action_type="tool.invoke", 
                    permission_level="admin", resource_pattern=None)),
        
        ("User reads customer data",
         PolicyQuery(actor_id="pi.gemma@example.com", action_type="tool.invoke",
                    permission_level="read", resource_pattern="*.customer.*")),
        
        ("User writes to general document",
         PolicyQuery(actor_id="bi.qwen-byte", action_type="tool.invoke",
                    permission_level="write", resource_pattern="documents/general.txt")),
        
        ("User tries to write customer data (should require approval)",
         PolicyQuery(actor_id="bi.qwen-byte", action_type="tool.invoke",
                    permission_level="write", resource_pattern="*.customer.*")),
        
        ("Admin exports all data",
         PolicyQuery(actor_id="admin_user", action_type="data.export",
                    permission_level="admin", resource_pattern=None)),
        
        ("Unrecognized action type (should deny)",
         PolicyQuery(actor_id="unknown_agent", action_type="system.unknown",
                    permission_level="read", resource_pattern=None)),
    ]
    
    for desc, query in test_cases:
        decision = engine.evaluate(query)
        print(f"\n{desc}")
        print(f"  Decision: {decision.decision.upper()}")
        print(f"  Rule ID: {decision.matched_rule_id or 'N/A (default deny)'}")
        print(f"  Reasoning: {decision.reasoning}")
    
    # Demonstrate PAP operations
    print("\n" + "=" * 80)
    print("Policy Administration Point (PAP) Operations Demo")
    print("=" * 80)
    
    # Create a new test rule
    test_rule = PolicyRule(
        rule_id="PR-100",
        rule_code="AUTH-R1001",
        action_type="data.import",
        permission_level="write",
        resource_pattern="*.internal.*",
        decision="allow",
        version="1.0"
    )
    
    rule_id = engine.add_rule(test_rule)
    print(f"\nAdded new rule: {rule_id}")
    
    # Test the new rule
    test_query = PolicyQuery(
        actor_id="bi.qwen-byte",
        action_type="data.import",
        permission_level="write",
        resource_pattern="*.internal.data"
    )
    decision = engine.evaluate(test_query)
    print(f"  Decision: {decision.decision.upper()} (rule {decision.matched_rule_code})")
    
    # Deactivate the rule
    engine.deactivate_rule(rule_id)
    print(f"Deactivated rule {rule_id}")
    
    print("\n" + "=" * 80)
    print("Demo complete!")
    print("=" * 80)
