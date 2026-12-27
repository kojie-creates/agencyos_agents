# src/policy_engine/pdp.py
"""Policy Decision Point (PDP) - Authorization Policy Engine."""

from typing import Dict, Any, List, Tuple, Literal
import re


Decision = Literal["Allow", "Deny"]


class PolicyEngine:
    """Centralized Policy Decision Point (PDP) service."""

    def __init__(self, policies: List[Dict[str, Any]] = None):
        self._policies = policies or []

    def load_policies(self, policies: List[Dict[str, Any]]):
        """Updates the internal policy set. Policies ordered by priority (most specific first)."""
        self._policies = policies

    def evaluate(self, request: Dict[str, Any]) -> Tuple[Decision, str]:
        """Evaluates the given request against all loaded policies."""
        if not self._policies:
            return ("Deny", "No policies loaded to evaluate request.")

        for policy in self._policies:
            match_result = self._matches_request(request, policy)
            if match_result:
                # Rule matched - check conditions
                result = self._check_rule_conditions(policy, policy.get("rules", []), request)
                if result is not None:  # Conditions evaluated successfully
                    return (result[0], result[1])

        # Default deny if no rules matched
        return ("Deny", "No explicit policy allowed this operation (Default Deny).")

    def _matches_request(self, request: Dict[str, Any], policy: Dict[str, Any]) -> bool:
        """Determines if the policy scope applies to the incoming request."""
        policy_resource = policy.get("resource", "")
        policy_action = policy.get("action", "")
        request_resource = request.get("resource", "")
        request_action = request.get("action", "")

        resource_match = False
        action_match = False

        # Wildcard matches any resource
        if policy_resource == ".*":
            resource_match = True
        elif policy_resource and request_resource:
            resource_match = (policy_resource in request_resource or 
                             policy_resource.split(",")[0] == request_resource[:len(policy_resource)])
        
        action_match = False
        if policy_action == "" or policy_action == ".*":
            action_match = True
        elif policy_action and request_action:
            action_match = (policy_action in request_action or 
                           policy_action.split(",")[0] == request_action[:len(policy_action)])

        return resource_match and action_match

    def _check_rule_conditions(self, policy: Dict[str, Any], rules: List[Dict[str, Any]], request: Dict[str, Any]) -> Tuple[Decision | None, str]:
        """Check all conditions in the first matching rule.

        A rule is considered matched if:
        1. All required attributes are present (either directly or nested in context)
        2. All condition checks pass
        
        Returns:
            (decision, reason) tuple if conditions pass, else None
        """
        for rule in rules:
            # Step 1: Check required attributes exist
            required = rule.get("requires", [])
            
            for attr_spec in required:
                actual_value = self._get_attribute_value(request, attr_spec)
                if actual_value is None:
                    return None  # Required attribute missing

            # Step 2: Check all conditions pass
            conditions = rule.get("conditions", {})
            
            # Extract condition components - they are dict keys, not nested items
            condition_type = conditions.get("type", "equals")
            cond_target = conditions.get("target")
            expected_value = conditions.get("value")
            
            # Validate that condition has all required parts
            if cond_target is None or expected_value is None:
                return None
                
            actual_value = self._get_attribute_value(request, cond_target)
            
            if actual_value is None or not self._compare_values(condition_type, actual_value, expected_value):
                return None  # Condition not met

            # All conditions passed - continue to next condition (AND logic)

            # All conditions passed - return rule's effect
            return (rule.get("effect", "Deny"), rule.get("reason", f"Matched policy: {policy.get('id', 'Unknown')}"))
        
        return None  # No matching rules

    def _get_attribute_value(self, request: Dict[str, Any], attr_spec: str) -> Any:
        """Get value for an attribute spec (supports nested paths like 'context.owner')."""
        parts = attr_spec.split(".")
        
        if not parts:
            return None
            
        target = parts[0]
        
        # Handle nested access (e.g., "context.owner")
        if len(parts) > 1:
            base_obj = request.get(target, {})
            value = base_obj.get(".".join(parts[1:]), None)
        else:
            value = request.get(target)
            
        return value

    def _compare_values(self, condition_type: str, actual_value: Any, expected_value: Any) -> bool:
        """Compare two values based on condition type."""
        if condition_type == "equals":
            return actual_value == expected_value
        elif condition_type == "regex":
            if actual_value is None:
                return False
            try:
                return re.match(expected_value, str(actual_value)) is not None
            except re.error:
                return False
        
        return True


def get_default_policies() -> List[Dict[str, Any]]:
    """Returns a set of sample policies for testing."""
    return [
        {
            "id": "P_ADMIN_OVERRIDE",
            "description": "Admin users can always read/write resources.",
            "resource": ".*",
            "action": "read,write",
            "rules": [
                {
                    "effect": "Allow",
                    "reason": "Admin Administrator",
                    "requires": ["subject"],
                    "conditions": {"type": "equals", "target": "subject", "value": "Admin"}
                }
            ]
        },
        {
            "id": "P_READ_OWN",
            "description": "Users can read resources owned by them.",
            "resource": "document",
            "action": "read",
            "rules": [
                {
                    "effect": "Allow",
                    "reason": "Resource owner match",
                    "requires": ["subject", "context"],
                    "conditions": {"type": "equals", "target": "context.owner", "value": "User"}
                }
            ]
        },
        {
            "id": "P_DENY_AFTER_HOURS",
            "description": "Deny all write operations outside working hours.",
            "resource": ".*",
            "action": "write",
            "rules": [
                {
                    "effect": "Deny",
                    "reason": "Operation outside standard working hours (9am-5pm)",
                    "requires": ["context"],
                    "conditions": {"type": "equals", "target": "context.time_of_day", "value": "night"}
                }
            ]
        },
    ]


if __name__ == "__main__":
    policies = get_default_policies()
    engine = PolicyEngine(policies)

    request_admin = {"subject": "Admin", "action": "read", "resource": "secret_data", "context": {}}
    decision, reason = engine.evaluate(request_admin)
    print(f"Request (Admin, Read): Decision={decision}, Reason={reason}")

    request_normal = {"subject": "User", "action": "write", "resource": "secret_data", "context": {"time_of_day": "day"}}
    decision, reason = engine.evaluate(request_normal)
    print(f"Request (User, Write): Decision={decision}, Reason={reason}")

    request_after_hours = {"subject": "User", "action": "write", "resource": "document", "context": {"time_of_day": "night"}}
    decision, reason = engine.evaluate(request_after_hours)
    print(f"Request (User, Write, Night): Decision={decision}, Reason={reason}")
