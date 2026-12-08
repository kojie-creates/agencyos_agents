"""WQ-297: Policy Conflict Detection & Resolution (detection only).

Detects logical conflicts between governance rules:
- Direct contradictions: same field, logically opposite operators/values
- Overlapping conditions: same field, both rules fire on the same value

No auto-resolution is performed. Conflicts are surfaced for operator review.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .evaluation import Rule


@dataclass
class RuleConflict:
    """Describes a detected conflict between two rules."""

    conflict_id: str
    rule_a_id: str
    rule_b_id: str
    conflict_type: str          # "direct_contradiction" | "overlapping_conditions"
    field: str
    description: str
    severity: str               # "high" | "medium"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "rule_a_id": self.rule_a_id,
            "rule_b_id": self.rule_b_id,
            "conflict_type": self.conflict_type,
            "field": self.field,
            "description": self.description,
            "severity": self.severity,
        }


def _normalize_list(value: Any) -> Optional[List]:
    if isinstance(value, (list, tuple, set, frozenset)):
        return list(value)
    return None


def _values_overlap(a: Any, b: Any) -> bool:
    a_list = _normalize_list(a)
    b_list = _normalize_list(b)
    if a_list is not None and b_list is not None:
        return bool(set(a_list) & set(b_list))
    if a_list is not None:
        return b in a_list
    if b_list is not None:
        return a in b_list
    return a == b


def _detect_pair_conflict(
    rule_a: Rule, rule_b: Rule
) -> Optional[Tuple[str, str, str]]:
    ca = rule_a.condition
    cb = rule_b.condition

    if ca.field != cb.field:
        return None

    opa, opb = ca.operator, cb.operator

    # exists vs not_exists
    if {opa, opb} == {"exists", "not_exists"}:
        return (
            "direct_contradiction",
            (
                f"{rule_a.rule_id} requires field '{ca.field}' to exist "
                f"while {rule_b.rule_id} requires it to not exist."
            ),
            "high",
        )

    # equals V vs not_equals V
    if {opa, opb} == {"equals", "not_equals"} and _values_overlap(ca.value, cb.value):
        return (
            "direct_contradiction",
            (
                f"{rule_a.rule_id} requires '{ca.field}' == {ca.value!r} "
                f"while {rule_b.rule_id} requires '{cb.field}' != {cb.value!r}."
            ),
            "high",
        )

    # in [values] vs not_in [overlapping values]
    if {opa, opb} == {"in", "not_in"} and _values_overlap(ca.value, cb.value):
        return (
            "direct_contradiction",
            (
                f"{rule_a.rule_id} triggers when '{ca.field}' is in {ca.value!r} "
                f"while {rule_b.rule_id} triggers when '{cb.field}' is not in "
                f"{cb.value!r} — overlapping values create contradictory outcomes."
            ),
            "high",
        )

    # equals V vs not_in [V, ...]
    if opa == "equals" and opb == "not_in" and _values_overlap(ca.value, cb.value):
        return (
            "direct_contradiction",
            (
                f"{rule_a.rule_id} triggers when '{ca.field}' == {ca.value!r} "
                f"but {rule_b.rule_id} triggers when '{cb.field}' is not in "
                f"{cb.value!r} — same value causes both to fire simultaneously."
            ),
            "high",
        )
    if opb == "equals" and opa == "not_in" and _values_overlap(ca.value, cb.value):
        return (
            "direct_contradiction",
            (
                f"{rule_b.rule_id} triggers when '{cb.field}' == {cb.value!r} "
                f"but {rule_a.rule_id} triggers when '{ca.field}' is not in "
                f"{ca.value!r} — same value causes both to fire simultaneously."
            ),
            "high",
        )

    # equals V vs in [V, ...] — overlapping conditions
    if opa == "equals" and opb == "in" and _values_overlap(ca.value, cb.value):
        if rule_a.rule_name != rule_b.rule_name:
            return (
                "overlapping_conditions",
                (
                    f"{rule_a.rule_id} and {rule_b.rule_id} both trigger on "
                    f"'{ca.field}' = {ca.value!r} with different gap definitions "
                    f"— may produce redundant or conflicting gap flags."
                ),
                "medium",
            )
    if opb == "equals" and opa == "in" and _values_overlap(ca.value, cb.value):
        if rule_a.rule_name != rule_b.rule_name:
            return (
                "overlapping_conditions",
                (
                    f"{rule_a.rule_id} and {rule_b.rule_id} both trigger on "
                    f"'{cb.field}' = {cb.value!r} with different gap definitions "
                    f"— may produce redundant or conflicting gap flags."
                ),
                "medium",
            )

    # in [A] vs in [B] with overlap
    if opa == "in" and opb == "in" and _values_overlap(ca.value, cb.value):
        if rule_a.rule_id != rule_b.rule_id and rule_a.rule_name != rule_b.rule_name:
            return (
                "overlapping_conditions",
                (
                    f"{rule_a.rule_id} and {rule_b.rule_id} both match '{ca.field}' "
                    f"on overlapping values — may fire simultaneously with "
                    f"different gap definitions."
                ),
                "medium",
            )

    return None


def detect_conflicts(rules: Dict[str, Rule]) -> List[RuleConflict]:
    """
    Analyse all rule pairs for logical conflicts.

    Returns a list of RuleConflict objects. Empty when no conflicts detected.
    No rules are modified or auto-resolved.
    """
    rule_list = list(rules.values())
    conflicts: List[RuleConflict] = []
    seen: set = set()

    for i, rule_a in enumerate(rule_list):
        for rule_b in rule_list[i + 1:]:
            pair_key = (rule_a.rule_id, rule_b.rule_id)
            if pair_key in seen:
                continue
            seen.add(pair_key)

            result = _detect_pair_conflict(rule_a, rule_b)
            if result is None:
                continue

            conflict_type, description, severity = result
            conflict_id = f"CONFLICT-{rule_a.rule_id}-{rule_b.rule_id}"
            conflicts.append(
                RuleConflict(
                    conflict_id=conflict_id,
                    rule_a_id=rule_a.rule_id,
                    rule_b_id=rule_b.rule_id,
                    conflict_type=conflict_type,
                    field=rule_a.condition.field,
                    description=description,
                    severity=severity,
                )
            )

    return conflicts
