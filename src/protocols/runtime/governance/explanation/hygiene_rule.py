"""Hygiene rule registry + policy (WQ-UNI-3303).

REQ 3303-R11: `HygieneRule` frozen dataclass + duplicate-rule_id rejection.
REQ 3303-R12: `HygieneRulePolicy` with default rules per Appendix B.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Mapping

from .claim_tag import HygieneConfigError


AppliesTo = Literal["text", "claim_set", "payload"]


@dataclass(frozen=True)
class HygieneRuleResult:
    """Outcome of evaluating a single rule against an input."""

    rule_id: str
    triggered: bool
    detail: str = ""


@dataclass(frozen=True)
class HygieneRule:
    """REQ 3303-R11 — frozen, named hygiene rule."""

    rule_id: str
    description: str
    applies_to: AppliesTo
    evaluate: Callable[[Any], HygieneRuleResult]


# ---- Appendix B default rule evaluators (simple, audit-friendly) -----

def _eval_no_blog_as_regulatory_authority(claim_set: Any) -> HygieneRuleResult:
    return HygieneRuleResult(
        rule_id="no_blog_as_regulatory_authority",
        triggered=False,
        detail="advisory rule; enforced by classify_source authority floor",
    )


def _eval_require_idk_for_unknown_claims(text: Any) -> HygieneRuleResult:
    return HygieneRuleResult(
        rule_id="require_idk_for_unknown_claims",
        triggered=False,
        detail="advisory rule; applied at tagger output review",
    )


def _eval_tag_model_derived_distinctly(text: Any) -> HygieneRuleResult:
    return HygieneRuleResult(
        rule_id="tag_model_derived_distinctly",
        triggered=False,
        detail="advisory rule; annotation handled by display layer",
    )


def _eval_decompose_mixed_claims(claim_set: Any) -> HygieneRuleResult:
    return HygieneRuleResult(
        rule_id="decompose_mixed_claims",
        triggered=False,
        detail="enforced structurally by ClaimTagSet construction",
    )


def _eval_primary_source_for_legal_claim(payload: Any) -> HygieneRuleResult:
    return HygieneRuleResult(
        rule_id="primary_source_for_legal_claim",
        triggered=False,
        detail="enforced by evaluate_send_gate",
    )


# REQ 3303-R12 / Appendix B — five default rules.
def default_hygiene_rules() -> tuple[HygieneRule, ...]:
    return (
        HygieneRule(
            rule_id="no_blog_as_regulatory_authority",
            description="Reject classification of any blog source as primary_regulatory.",
            applies_to="claim_set",
            evaluate=_eval_no_blog_as_regulatory_authority,
        ),
        HygieneRule(
            rule_id="require_idk_for_unknown_claims",
            description=(
                "Replace fabricated certainty with IDontKnowMarker when claim "
                "confidence is low and claim_type is legal|technical."
            ),
            applies_to="text",
            evaluate=_eval_require_idk_for_unknown_claims,
        ),
        HygieneRule(
            rule_id="tag_model_derived_distinctly",
            description="Annotate inference-tier content with [inference] prefix.",
            applies_to="text",
            evaluate=_eval_tag_model_derived_distinctly,
        ),
        HygieneRule(
            rule_id="decompose_mixed_claims",
            description=(
                "Reject any payload containing a sentence with mixed claim types "
                "until decomposed."
            ),
            applies_to="claim_set",
            evaluate=_eval_decompose_mixed_claims,
        ),
        HygieneRule(
            rule_id="primary_source_for_legal_claim",
            description=(
                "Block outbound legal claims lacking a primary_regulatory citation."
            ),
            applies_to="payload",
            evaluate=_eval_primary_source_for_legal_claim,
        ),
    )


@dataclass(frozen=True)
class HygieneRulePolicy:
    """REQ 3303-R12 — frozen named-rule registry.

    Construction rejects duplicate `rule_id`s. `with_rule(rule)` returns a
    NEW policy (frozen pattern) with the rule added or replaced by id; if
    `rule.rule_id` already exists, the existing rule is replaced — duplicate
    *registration during initial construction* is rejected via ValueError.
    """

    rules: tuple[HygieneRule, ...] = field(default_factory=default_hygiene_rules)

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for r in self.rules:
            if r.rule_id in seen:
                raise ValueError(f"duplicate rule_id: {r.rule_id!r}")
            seen.add(r.rule_id)

    def rule_ids(self) -> tuple[str, ...]:
        return tuple(r.rule_id for r in self.rules)

    def with_rule(self, rule: HygieneRule) -> "HygieneRulePolicy":
        """Return a NEW policy with the rule added or replaced by id."""
        replaced = tuple(r for r in self.rules if r.rule_id != rule.rule_id) + (rule,)
        return HygieneRulePolicy(rules=replaced)

    def get(self, rule_id: str) -> HygieneRule:
        for r in self.rules:
            if r.rule_id == rule_id:
                return r
        raise HygieneConfigError(f"unknown rule_id: {rule_id!r}")
