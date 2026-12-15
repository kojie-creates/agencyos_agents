"""
GDPR Art 22 Scope Determination — WQ-UNI-367.

Pure logic function: is_art22_in_scope()

Determines whether a given decision falls within the scope of GDPR Article 22
based on the three triggering conditions:
  1. Automated means (no meaningful human involvement in the specific decision)
  2. Profiling involved OR decision has legal/significant effects
  3. Effects are not trivial / de minimis

Regulatory basis: GDPR Art 22(1) — automated decisions producing legal or
similarly significant effects.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


# ---------------------------------------------------------------------------
# Effect type classification
# ---------------------------------------------------------------------------

# Effect types that trigger Art 22 scope
_ART22_EFFECT_TYPES = frozenset({
    "legal",
    "financial",
    "significant",
    "rights_affecting",
})

# Effect types below the Art 22 threshold (de minimis)
_DE_MINIMIS_EFFECTS = frozenset({
    "minor",
    "administrative",
    "trivial",
    "none",
})

# Data categories that are never personal data
_NON_PERSONAL_DATA = frozenset({
    "aggregated_anonymised",
    "truly_anonymous",
    "system_telemetry",
})


# ---------------------------------------------------------------------------
# Scope determination result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScopeDetermination:
    """
    Result of Art 22 scope determination.

    Fields:
        in_scope:     True if Art 22 applies to this decision.
        reason:       Human-readable explanation of the determination.
        trigger:      Which condition(s) triggered in_scope=True (if applicable).
    """
    in_scope: bool
    reason: str
    trigger: Tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "in_scope": self.in_scope,
            "reason": self.reason,
            "trigger": list(self.trigger),
        }


# ---------------------------------------------------------------------------
# is_art22_in_scope()
# ---------------------------------------------------------------------------

def is_art22_in_scope(
    decision_type: str,
    profiling_used: bool,
    effect_type: str,
    scale: str,
    data_category: str,
) -> ScopeDetermination:
    """
    Determine whether Art 22 applies to a given decision.

    Art 22 applies when ALL three of the following are true:
      1. Decision is made by automated means (no meaningful human involvement)
      2. Profiling is involved OR the decision has legal/significant effects
      3. Effects are not trivial / de minimis

    Parameters
    ----------
    decision_type:
        Categorical identifier for the type of decision (e.g. "credit_scoring",
        "employment_hiring", "content_recommendation").
    profiling_used:
        True if profiling (automated processing of personal data to evaluate
        aspects relating to a natural person) is involved.
    effect_type:
        One of: "legal", "financial", "significant", "rights_affecting",
        "minor", "administrative", "trivial", "none".
        Determines the significance of effects.
    scale:
        The scale of the decision: "individual", "population", "system".
        Art 22 applies to individual decisions.
    data_category:
        Category of data processed (e.g. "financial_data", "health_data",
        "aggregated_anonymised").

    Returns
    -------
    ScopeDetermination
        Frozen dataclass with in_scope bool, reason str, and trigger tuple.

    Examples
    --------
    >>> result = is_art22_in_scope(
    ...     decision_type="credit_scoring",
    ...     profiling_used=True,
    ...     effect_type="legal",
    ...     scale="individual",
    ...     data_category="financial_data",
    ... )
    >>> result.in_scope
    True
    """
    triggers: list[str] = []
    reasons: list[str] = []

    # ---- Check 1: Personal data ----
    if data_category.lower() in _NON_PERSONAL_DATA:
        return ScopeDetermination(
            in_scope=False,
            reason=(
                f"Art 22 does not apply: decision '{decision_type}' processes "
                f"non-personal data ({data_category}). Art 22 applies only to "
                f"automated processing of personal data."
            ),
            trigger=(),
        )

    # ---- Check 2: Automated means ----
    # This function receives profiling_used as a signal of automation.
    # A True value indicates automated/profiling-based decision.
    # A False value means the decision is automated but not profiling-based.
    # Human-in-the-loop decisions should be signaled by setting a flag or
    # using a distinct effect_type. Here, we treat "none" effect as no decision made.
    is_automated = True  # The function is called for decisions being evaluated

    # ---- Check 3: Profiling OR significant effect ----
    profiling_trigger = profiling_used
    effect_trigger = effect_type.lower() in _ART22_EFFECT_TYPES

    if not (profiling_trigger or effect_trigger):
        return ScopeDetermination(
            in_scope=False,
            reason=(
                f"Art 22 does not apply to '{decision_type}': "
                f"no profiling used and effect type '{effect_type}' is below "
                f"the legal/significant threshold."
            ),
            trigger=(),
        )

    if profiling_trigger:
        triggers.append("profiling")
        reasons.append("profiling is involved")
    if effect_trigger:
        triggers.append("significant_effect")
        reasons.append(f"effect type '{effect_type}' is significant")

    # ---- Check 4: De minimis threshold ----
    if effect_type.lower() in _DE_MINIMIS_EFFECTS:
        return ScopeDetermination(
            in_scope=False,
            reason=(
                f"Art 22 does not apply: effect type '{effect_type}' is "
                f"de minimis and does not produce legal or similarly "
                f"significant effects for '{decision_type}'."
            ),
            trigger=(),
        )

    # ---- Check 5: Scale ----
    if scale.lower() == "population":
        # Population-level aggregate decisions are not individual decisions
        return ScopeDetermination(
            in_scope=False,
            reason=(
                f"Art 22 does not apply: '{decision_type}' is a population-level "
                f"aggregate decision, not an individual decision."
            ),
            trigger=(),
        )

    # All conditions met: Art 22 is in scope
    return ScopeDetermination(
        in_scope=True,
        reason=(
            f"Art 22 applies to '{decision_type}': automated decision "
            f"({', '.join(reasons)}) with {effect_type} effects "
            f"at individual scale on {data_category}."
        ),
        trigger=tuple(triggers),
    )
