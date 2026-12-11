"""
Applicability Rule Schema Enforcement & Normalization — WQ-UNI-037.

Validates the structure of ApplicabilityRule objects within an
ApplicabilityRuleSet before any evaluation is attempted.

Depends on: WQ-UNI-036 (Framework Applicability Rule Set Definition — closed)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All rule fields must be explicitly validated before being accepted.
  5. Any missing, empty, or structurally invalid field results in a
     RuleSchemaViolation — never silently skipped.
  6. All outputs include temporal validity context where applicable
     (violations carry the offending rule_id and field name).
  7. Outputs conform to upstream schema contract (ApplicabilityRuleSet).
  8. No downstream system may rely on a ruleset that has not been validated.

Integration:
  - Upstream: ApplicabilityRuleSet from framework_applicability_rules.py
  - Downstream: evaluate_applicability() in framework_applicability_rules.py
    — callers must call validate_ruleset() or normalize_ruleset() before
    passing a ruleset to evaluate_applicability().
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.protocols.runtime.compliance.framework_applicability_rules import (
    ApplicabilityRule,
    ApplicabilityRuleSet,
)

# ---------------------------------------------------------------------------
# ISO 8601 date pattern (YYYY-MM-DD)
# ---------------------------------------------------------------------------

_ISO8601_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Supported operators — must stay in sync with framework_applicability_rules.py
_SUPPORTED_OPERATORS = frozenset({"eq", "not_eq", "in", "contains"})


# ---------------------------------------------------------------------------
# Violation type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RuleSchemaViolation:
    """
    A single structural violation found in an ApplicabilityRule.

    Attributes:
        rule_id:  The rule_id of the offending rule (may be empty string if
                  the rule_id field itself is the problem).
        field:    The rule field that triggered the violation.
        reason:   Human-readable description of why the field is invalid.
    """

    rule_id: str
    field: str
    reason: str


# ---------------------------------------------------------------------------
# Error type
# ---------------------------------------------------------------------------

class RuleSchemaEnforcementError(ValueError):
    """
    Raised when one or more rules in a ruleset fail schema validation.

    Attributes:
        violations: Non-empty list of RuleSchemaViolation, one per detected
                    problem. Multiple violations per rule are all reported —
                    never short-circuited.
    """

    def __init__(self, violations: list[RuleSchemaViolation]) -> None:
        if not violations:
            raise AssertionError(
                "RuleSchemaEnforcementError must be raised with at least one violation"
            )
        self.violations = violations
        summary = "; ".join(
            f"[{v.rule_id or '<empty rule_id>'}] {v.field}: {v.reason}"
            for v in violations
        )
        super().__init__(f"ApplicabilityRuleSet schema violations: {summary}")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_valid_iso8601_date(value: str) -> bool:
    """Return True iff value matches YYYY-MM-DD and represents a calendar date."""
    if not _ISO8601_DATE_RE.match(value):
        return False
    # Verify calendar validity using only stdlib.
    try:
        import datetime
        datetime.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _validate_rule(rule: ApplicabilityRule) -> list[RuleSchemaViolation]:
    """
    Validate a single rule and return all violations found.

    Returns an empty list if the rule is structurally valid.
    Never raises — callers collect violations and raise once.
    """
    violations: list[RuleSchemaViolation] = []
    rule_id_label = rule.rule_id  # may be empty; used in violation messages

    # 1. rule_id must be a non-empty string
    if not rule.rule_id or not rule.rule_id.strip():
        violations.append(RuleSchemaViolation(
            rule_id=rule_id_label,
            field="rule_id",
            reason="rule_id must be a non-empty string",
        ))

    # 2. framework_id must be a non-empty string
    if not rule.framework_id or not rule.framework_id.strip():
        violations.append(RuleSchemaViolation(
            rule_id=rule_id_label,
            field="framework_id",
            reason="framework_id must be a non-empty string",
        ))

    # 3. conditions must be non-empty
    if not rule.conditions:
        violations.append(RuleSchemaViolation(
            rule_id=rule_id_label,
            field="conditions",
            reason="conditions tuple must contain at least one condition; "
                   "a rule with no conditions is structurally ambiguous",
        ))
    else:
        # 4. Each condition operator must be recognised
        for idx, cond in enumerate(rule.conditions):
            if cond.operator not in _SUPPORTED_OPERATORS:
                violations.append(RuleSchemaViolation(
                    rule_id=rule_id_label,
                    field=f"conditions[{idx}].operator",
                    reason=(
                        f"unrecognised operator '{cond.operator}'; "
                        f"supported operators are: {sorted(_SUPPORTED_OPERATORS)}"
                    ),
                ))

    # 5. effective_from must be a valid ISO8601 date (YYYY-MM-DD)
    if not _is_valid_iso8601_date(rule.effective_from):
        violations.append(RuleSchemaViolation(
            rule_id=rule_id_label,
            field="effective_from",
            reason=(
                f"effective_from '{rule.effective_from}' is not a valid "
                f"ISO8601 date (expected YYYY-MM-DD)"
            ),
        ))

    # 6. expires_at, if present, must be a valid ISO8601 date and after effective_from
    if rule.expires_at is not None:
        if not _is_valid_iso8601_date(rule.expires_at):
            violations.append(RuleSchemaViolation(
                rule_id=rule_id_label,
                field="expires_at",
                reason=(
                    f"expires_at '{rule.expires_at}' is not a valid "
                    f"ISO8601 date (expected YYYY-MM-DD)"
                ),
            ))
        elif _is_valid_iso8601_date(rule.effective_from):
            # Only compare dates when both are valid
            if rule.expires_at <= rule.effective_from:
                violations.append(RuleSchemaViolation(
                    rule_id=rule_id_label,
                    field="expires_at",
                    reason=(
                        f"expires_at '{rule.expires_at}' must be after "
                        f"effective_from '{rule.effective_from}'"
                    ),
                ))

    return violations


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_ruleset(ruleset: ApplicabilityRuleSet) -> None:
    """
    Validate every rule in the ruleset against the schema contract.

    Raises:
        RuleSchemaEnforcementError: If any rule contains a structural
            violation. All violations across all rules are collected and
            reported together — never short-circuited.

    Returns:
        None on success (all rules are structurally valid).
    """
    all_violations: list[RuleSchemaViolation] = []
    for rule in ruleset.rules:
        all_violations.extend(_validate_rule(rule))

    if all_violations:
        raise RuleSchemaEnforcementError(all_violations)


def normalize_ruleset(ruleset: ApplicabilityRuleSet) -> ApplicabilityRuleSet:
    """
    Validate and return the ruleset if all rules are structurally valid.

    Normalization precondition: every rule must pass schema validation.
    This function does not transform or mutate rules — it is the identity
    function on a valid ruleset, enforcing the invariant that only
    schema-valid rulesets reach the evaluation layer.

    Raises:
        RuleSchemaEnforcementError: If any rule contains a structural
            violation (same behaviour as validate_ruleset).

    Returns:
        The original ruleset, unchanged, when all rules are valid.
    """
    validate_ruleset(ruleset)
    return ruleset
