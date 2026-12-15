"""
WQ-UNI-454 — UK DUAA Section 80 Scope Determination (Art 22A).

Determines whether an automated decision falls within the scope of the DUAA
safeguards-based framework under Article 22A.

Key concepts:
    - Art 22A(1): applies to decisions based solely on automated processing
    - Art 22A(6): significant decision definition (categories with legal or
      similarly significant effects)
    - Meaningful human involvement: a human reviews the decision with sufficient
      authority and information to override or modify it
"""

from __future__ import annotations

from typing import Any, Optional

from src.protocols.runtime.compliance.uk.duaa.schema import (
    DecisionType,
    ScopeDetermination,
    SignificantDecisionType,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Non-removable statutory baseline categories (Art 22A(6) enacted text).
_STATUTORY_BASELINE_CATEGORIES: frozenset[str] = frozenset({
    "financial_capacity",
    "educational_records",
    "health_outcomes",
    "employment_opportunity",
    "access_to_services",
    "criminal_justice",
    "immigration_status",
})


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def is_duaa_in_scope(system_context: dict[str, Any]) -> ScopeDetermination:
    """
    Determine whether a system/decision falls within DUAA Section 80 scope.

    Evaluates three criteria:
    1. Is the decision solely automated (or profiling with significant effects)?
    2. Is it a "significant decision" under Art 22A(6)?
    3. Is there meaningful human involvement?

    Args:
        system_context: Dict with fields:
            - decision_type: DecisionType or str
            - is_significant_decision: bool (or None if unknown)
            - meaningful_human_involvement: bool
            - decision_categories: list[str] of SignificantDecisionType values

    Returns:
        ScopeDetermination with in_scope=True if DUAA applies.

    Raises:
        ValueError: If required fields are missing from system_context.
    """
    decision_type_raw = system_context.get("decision_type")
    if decision_type_raw is None:
        raise ValueError(
            "system_context must contain 'decision_type' — cannot determine scope"
        )

    if isinstance(decision_type_raw, str):
        decision_type = DecisionType(decision_type_raw)
    else:
        decision_type = decision_type_raw  # pragma: no cover — DecisionType inherits str

    # Check meaningful human involvement
    meaningful_human_involvement = bool(
        system_context.get("meaningful_human_involvement", False)
    )

    # Determine if decision is significant
    is_significant = _is_significant_decision(
        decision_type=decision_type,
        categories=system_context.get("decision_categories", []),
        explicit_significant=system_context.get("is_significant_decision"),
    )

    # Scope logic:
    # - Solely automated + significant decision = in scope (Art 22A(1))
    # - Profiling + significant effects = in scope (Art 22A(2))
    # - Meaningful human involvement = out of scope (Art 22A(4))
    if meaningful_human_involvement:
        in_scope = False
        detail = "Decision involves meaningful human involvement — out of scope per Art 22A(4)"
    elif decision_type == DecisionType.solely_automated and is_significant:
        in_scope = True
        detail = "Solely automated significant decision — in scope per Art 22A(1)"
    elif decision_type == DecisionType.profiling_significant:
        in_scope = True
        detail = "Profiling with significant effects — in scope per Art 22A(2)"
    else:
        in_scope = False
        detail = "Decision does not meet DUAA scope criteria"

    return ScopeDetermination(
        in_scope=in_scope,
        decision_type=decision_type,
        is_significant_decision=is_significant,
        meaningful_human_involvement=meaningful_human_involvement,
        details=detail,
    )


def is_significant_decision(
    decision_type: DecisionType,
    categories: list[str],
) -> bool:
    """
    Determine if a decision qualifies as significant under Art 22A(6).

    Args:
        decision_type: The type of automated decision.
        categories: List of category strings that apply.

    Returns:
        True if the decision is significant.
    """
    return _is_significant_decision(
        decision_type=decision_type,
        categories=categories,
        explicit_significant=None,
    )


def meaningful_human_involvement(
    reviewer_has_authority: bool,
    reviewer_has_information: bool,
    reviewer_can_override: bool,
) -> bool:
    """
    Determine if there is meaningful human involvement per Art 22A(4).

    All three criteria must be met for involvement to be meaningful.

    Args:
        reviewer_has_authority: Human reviewer has authority to change the decision.
        reviewer_has_information: Human reviewer has access to all relevant information.
        reviewer_can_override: Human reviewer can override or modify the outcome.

    Returns:
        True if meaningful human involvement exists.
    """
    return all([reviewer_has_authority, reviewer_has_information, reviewer_can_override])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_significant_categories(as_of_date: str | None = None) -> frozenset[str]:
    """
    Return the effective set of significant-decision categories.

    Merges the statutory baseline (Art 22A(6) enacted text) with any
    category_additions from Art 22D SIs in force as of as_of_date.

    This is the single source of truth for _is_significant_decision.
    """
    from src.protocols.runtime.compliance.uk.duaa.secretary_powers import load_active_regulations

    categories: set[str] = set(_STATUTORY_BASELINE_CATEGORIES)

    for si in load_active_regulations(as_of=as_of_date):
        categories.update(si.category_additions)

    return frozenset(categories)


def _is_significant_decision(
    decision_type: DecisionType,
    categories: list[str],
    explicit_significant: Optional[bool],
) -> bool:
    """Internal logic for significant decision determination."""
    if explicit_significant is not None:
        return explicit_significant

    # Profiling with significant effects is always significant (Art 22A(2))
    if decision_type == DecisionType.profiling_significant:
        return True

    # Check against effective categories (statutory baseline + SI additions)
    return any(cat in _get_significant_categories() for cat in categories)
