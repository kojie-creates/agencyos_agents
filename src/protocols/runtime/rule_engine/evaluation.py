from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


OPERATORS = frozenset([
    "exists", "not_exists", "equals", "not_equals",
    "in", "not_in", "not_empty", "greater_than", "less_than", "matches",
])


@dataclass
class RuleCondition:
    field:    str
    operator: str
    value:    Any
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.operator not in OPERATORS:
            raise ValueError(f"Unknown operator: {self.operator}")


@dataclass
class Rule:
    rule_id:          str
    rule_version:     str
    rule_name:        str
    definition:       str
    condition:        RuleCondition
    source_governance: str
    created_date:     str
    updated_date:     str
    data_classification: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "rule_id": self.rule_id,
            "rule_version": self.rule_version,
            "rule_name": self.rule_name,
            "definition": self.definition,
            "condition": {
                "field": self.condition.field,
                "operator": self.condition.operator,
                "value": self.condition.value,
                "metadata": self.condition.metadata,
            },
            "source_governance": self.source_governance,
            "created_date": self.created_date,
            "updated_date": self.updated_date,
        }
        if self.data_classification is not None:
            result["data_classification"] = self.data_classification
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Rule":
        cond_data = data["condition"]
        condition = RuleCondition(
            field=cond_data["field"],
            operator=cond_data["operator"],
            value=cond_data["value"],
            metadata=cond_data.get("metadata", {}),
        )
        return cls(
            rule_id=data["rule_id"],
            rule_version=data["rule_version"],
            rule_name=data["rule_name"],
            definition=data["definition"],
            condition=condition,
            source_governance=data["source_governance"],
            created_date=data["created_date"],
            updated_date=data["updated_date"],
            data_classification=data.get("data_classification"),
        )


def _get_field_value(obj: Any, field_path: str) -> Any:
    """Resolve a dotted field path on an object, e.g. 'input_source' on a WorkflowStep."""
    return getattr(obj, field_path, None)


def _evaluate_condition(condition: RuleCondition, step: Any) -> bool:
    """Evaluate a single condition against a workflow step. Returns True if condition passes (no gap)."""
    field_value = _get_field_value(step, condition.field)

    op = condition.operator
    expected = condition.value

    if op == "exists":
        return field_value is not None
    if op == "not_exists":
        return field_value is None
    if op == "equals":
        return field_value == expected
    if op == "not_equals":
        return field_value != expected
    if op == "in":
        return field_value in expected
    if op == "not_in":
        return field_value not in expected
    if op == "not_empty":
        if field_value is None:
            return False
        if isinstance(field_value, (list, dict, str)):
            return bool(field_value)
        return True
    if op == "greater_than":
        return (field_value is not None) and (field_value > expected)
    if op == "less_than":
        return (field_value is not None) and (field_value < expected)
    if op == "matches":
        import re
        return (field_value is not None) and bool(re.match(expected, str(field_value)))

    return False


def evaluate_rule(rule: Rule, step: Any) -> bool:
    """Evaluate a rule against a workflow step. Returns True if the rule passes (no gap detected)."""
    return _evaluate_condition(rule.condition, step)


def evaluate_rule_by_id(rule_id: str, step: Any, rules_registry: Dict[str, Rule]) -> bool:
    """Evaluate a rule by rule_id against a workflow step.

    Args:
        rule_id: the unique rule identifier (e.g. "GOV-R001")
        step: the workflow step object to evaluate
        rules_registry: dict mapping rule_id to Rule

    Returns:
        True if the rule passes (no gap detected), False otherwise.

    Raises:
        KeyError: if rule_id is not found in the registry.
    """
    rule = rules_registry[rule_id]
    return evaluate_rule(rule, step)
