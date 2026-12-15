"""
Framework Applicability Rule Set Definition — WQ-UNI-036.

Defines a composable, deterministic rule set that governs which regulatory
frameworks apply to a given system under evaluation.

Depends on: WQ-UNI-003 (Framework Registry & Applicability Engine — closed)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (explicit rules only).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. All system_context fields referenced by a rule must be present and
     explicitly validated before being accepted.
  5. Any missing context field results in ApplicabilityEvaluationError —
     never silently skipped.
  6. All outputs include temporal validity context (evaluated_at).
  7. Outputs conform to downstream schema contract (posture_engine
     framework_ids argument).
  8. No downstream system may rely on inferred or missing applicability data.

Integration:
  - Upstream: caller-supplied system_context dict + ApplicabilityRuleSet
  - Downstream: matched_framework_ids() -> posture_engine.generate_posture_report()
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class ApplicabilityEvaluationError(ValueError):
    """
    Raised when a condition field referenced by a rule is absent from
    system_context, or when operator is unrecognised.

    Missing data is always a failure state — never inferred.
    """


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ApplicabilityCondition:
    """
    A single predicate on a system_context field.

    Supported operators:
      - "eq"       : context[field] == value
      - "not_eq"   : context[field] != value
      - "in"       : context[field] in value  (value must be a collection)
      - "contains" : value in context[field]  (field must be a collection)
    """

    field: str
    operator: str   # "eq" | "not_eq" | "in" | "contains"
    value: Any


@dataclass(frozen=True)
class ApplicabilityRule:
    """
    A single applicability rule binding a framework to a set of conditions.

    All conditions compose with AND — the rule matches only when every
    condition is satisfied.

    Multiple rules referencing the same framework_id compose with OR —
    the framework applies when any of its rules matches.
    """

    rule_id: str                                    # unique, stable identifier
    framework_id: str                               # maps to RegulatoryFrameworkStore key
    conditions: tuple[ApplicabilityCondition, ...]  # ALL must be satisfied
    effective_from: str                             # ISO8601 date string
    expires_at: str | None = None                   # None = no expiry


@dataclass(frozen=True)
class ApplicabilityRuleSet:
    """
    An immutable, versioned collection of applicability rules.

    ruleset_version locks the producer/consumer contract and must be
    incremented on any change to rule structure or semantics.
    """

    ruleset_version: str                        # semver string
    rules: tuple[ApplicabilityRule, ...]        # immutable, ordered


@dataclass(frozen=True)
class ApplicabilityResult:
    """
    Evaluation outcome for a single rule.

    Every result carries evaluated_at for temporal validity context,
    satisfying admissibility criterion 6.
    """

    framework_id: str
    rule_id: str
    matched: bool
    evaluated_at: str   # ISO8601 datetime string


# ---------------------------------------------------------------------------
# Supported operators
# ---------------------------------------------------------------------------

_SUPPORTED_OPERATORS = frozenset({"eq", "not_eq", "in", "contains"})


# ---------------------------------------------------------------------------
# Core evaluation logic
# ---------------------------------------------------------------------------

def _evaluate_condition(
    condition: ApplicabilityCondition,
    system_context: dict[str, Any],
) -> bool:
    """
    Evaluate a single condition against system_context.

    Raises:
        ApplicabilityEvaluationError: If the referenced field is absent from
            system_context, or if the operator is not recognised.
    """
    if condition.field not in system_context:
        raise ApplicabilityEvaluationError(
            f"system_context is missing required field '{condition.field}' "
            f"referenced by applicability condition — missing data is a "
            f"failure state, not inferred as absent"
        )

    if condition.operator not in _SUPPORTED_OPERATORS:
        raise ApplicabilityEvaluationError(
            f"Unrecognised operator '{condition.operator}' in applicability "
            f"condition for field '{condition.field}' — cannot evaluate"
        )

    ctx_value = system_context[condition.field]

    if condition.operator == "eq":
        return ctx_value == condition.value
    if condition.operator == "not_eq":
        return ctx_value != condition.value
    if condition.operator == "in":
        return ctx_value in condition.value
    # operator == "contains"
    return condition.value in ctx_value


def _evaluate_rule(
    rule: ApplicabilityRule,
    system_context: dict[str, Any],
) -> bool:
    """
    Evaluate all conditions for a rule (AND composition).

    Raises ApplicabilityEvaluationError on any missing field — never
    short-circuits to False on missing data.
    """
    return all(
        _evaluate_condition(cond, system_context)
        for cond in rule.conditions
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def evaluate_applicability(
    system_context: dict[str, Any],
    ruleset: ApplicabilityRuleSet,
    evaluation_at: str,
) -> list[ApplicabilityResult]:
    """
    Evaluate all rules in the ruleset against the provided system_context.

    Returns one ApplicabilityResult per rule in ruleset.rules, in order.
    Every result carries evaluation_at as temporal validity context.

    Composition:
      - Within a rule: all conditions AND (all must hold).
      - Across rules for the same framework_id: OR (any match = applies).
      - Use matched_framework_ids() to extract the applicable framework set.

    Args:
        system_context: Mapping of system attribute names to values.
            Every field referenced by any rule condition must be present.
        ruleset: The ApplicabilityRuleSet defining which rules to evaluate.
        evaluation_at: ISO8601 datetime string — the evaluation timestamp,
            attached to every result for temporal validity (criterion 6).

    Returns:
        List of ApplicabilityResult, one per rule, in ruleset order.

    Raises:
        ApplicabilityEvaluationError: If any condition field is absent from
            system_context, or if an unrecognised operator is encountered.
            Missing data is always a failure state — never inferred.
    """
    results: list[ApplicabilityResult] = []
    for rule in ruleset.rules:
        matched = _evaluate_rule(rule, system_context)
        results.append(
            ApplicabilityResult(
                framework_id=rule.framework_id,
                rule_id=rule.rule_id,
                matched=matched,
                evaluated_at=evaluation_at,
            )
        )
    return results


def matched_framework_ids(results: list[ApplicabilityResult]) -> list[str]:
    """
    Extract the list of applicable framework IDs from evaluation results.

    A framework applies when at least one of its rules matched (OR
    composition across rules for the same framework_id).

    Preserves first-seen order across matched rules. Deduplicates
    framework_ids — each ID appears at most once.

    Returns:
        Ordered, deduplicated list of framework_ids with matched=True.
        Suitable for passing directly to posture_engine.generate_posture_report().
    """
    seen: set[str] = set()
    applicable: list[str] = []
    for result in results:
        if result.matched and result.framework_id not in seen:
            seen.add(result.framework_id)
            applicable.append(result.framework_id)
    return applicable
