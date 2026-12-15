"""
Cross-Decision Consistency Validation — WQ-320.

Detects contradictions, temporal ordering violations, and rule-set
divergence across stored CanonicalDecisionArtifact records.

Design authority: WQ-320 architect structural design.

Invariants:
  - Operates over DecisionArtifactStore.list_all() only — no new store interface.
  - Pure pair-comparison function; state queries via store only.
  - No external dependencies beyond stdlib + existing package imports.
  - Does not modify existing modules (except __init__.py exports).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Sequence

from .schema import CanonicalDecisionArtifact
from .store import DecisionArtifactStore


# ---------------------------------------------------------------------------
# Contradiction types
# ---------------------------------------------------------------------------

# A decision artifact with decision="pass" and another with decision="block"
# sharing the same input_hash is a direct contradiction: identical inputs
# yielded different governance outcomes.
CONTRADICTION_INPUT_HASH_CONFLICT = "input_hash_conflict"

# Two artifacts linked by the same trace_hash where the later one contradicts
# the earlier one represent a temporal ordering violation within the same
# causal chain.
CONTRADICTION_TEMPORAL_ORDERING = "temporal_ordering"

# Two artifacts that share overlapping rule_ids but with different versions,
# and produce different decisions for the same input context.
CONTRADICTION_RULE_SET_DIVERGENCE = "rule_set_divergence"

SEVERITY_CRITICAL = "critical"
SEVERITY_WARNING = "warning"

VALID_DECISIONS = {"pass", "block", "error", "degrade"}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConsistencyContradiction:
    """
    A single detected contradiction between two decision artifacts.

    Fields:
        contradiction_type: Category of the contradiction.
            One of: input_hash_conflict, temporal_ordering, rule_set_divergence.
        artifact_ids: Pair of decision_ids for the conflicting artifacts.
            Ordered (earlier_id, later_id) for temporal conflicts; unordered
            for input_hash conflicts.
        detail: Human-readable explanation of the contradiction.
        severity: "critical" for direct decision conflicts; "warning" for
            informational divergences that may warrant review.
    """

    contradiction_type: str
    artifact_ids: tuple[str, str]
    detail: str
    severity: str


@dataclass(frozen=True)
class ConsistencyResult:
    """
    Aggregated result of a cross-decision consistency check.

    Fields:
        consistent: True when no contradictions were found.
        contradictions: Tuple of all detected ConsistencyContradiction records.
        checked_count: Number of artifacts examined during the check.
        check_timestamp: ISO8601 UTC timestamp of when the check was performed.
    """

    consistent: bool
    contradictions: tuple[ConsistencyContradiction, ...]
    checked_count: int
    check_timestamp: str


# ---------------------------------------------------------------------------
# Pure pair-comparison function
# ---------------------------------------------------------------------------


def check_pair(
    a: CanonicalDecisionArtifact,
    b: CanonicalDecisionArtifact,
) -> list[ConsistencyContradiction]:
    """
    Compare two CanonicalDecisionArtifact instances for contradictions.

    Pure function — no side effects, no store queries.

    Detection rules:
      1. input_hash_conflict (critical): Same input_hash, different decisions.
         Two artifacts that hashed identical inputs but reached different
         governance outcomes contradict each other.

      2. temporal_ordering (critical): Same trace_hash, different decisions,
         and a later timestamp contradicts an earlier one. This indicates
         inconsistency within the same causal chain over time.

      3. rule_set_divergence (warning): Overlapping rule_ids with different
         versions across two artifacts. Not necessarily a contradiction but
         indicates that rule versions diverged, which may cause different
         decisions for similar inputs.

    Args:
        a: First artifact.
        b: Second artifact.

    Returns:
        List of ConsistencyContradiction records. Empty when no contradictions.
    """
    contradictions: list[ConsistencyContradiction] = []

    # Rule 1: input_hash_conflict — same inputs, different decisions
    if a.input_hash and b.input_hash and a.input_hash == b.input_hash:
        if a.decision != b.decision:
            contradictions.append(
                ConsistencyContradiction(
                    contradiction_type=CONTRADICTION_INPUT_HASH_CONFLICT,
                    artifact_ids=(a.decision_id, b.decision_id),
                    detail=(
                        f"Artifacts {a.decision_id} and {b.decision_id} share "
                        f"input_hash {a.input_hash} but have conflicting "
                        f"decisions: '{a.decision}' vs '{b.decision}'"
                    ),
                    severity=SEVERITY_CRITICAL,
                )
            )

    # Rule 2: temporal_ordering — same trace context, different decisions
    # over time
    if a.trace_hash and b.trace_hash and a.trace_hash == b.trace_hash:
        if a.decision != b.decision:
            # Determine temporal ordering by timestamp
            try:
                ts_a = _parse_iso8601(a.timestamp)
                ts_b = _parse_iso8601(b.timestamp)
                earlier_id = a.decision_id if ts_a <= ts_b else b.decision_id
                later_id = b.decision_id if ts_a <= ts_b else a.decision_id
                earlier_decision = a.decision if ts_a <= ts_b else b.decision
                later_decision = b.decision if ts_a <= ts_b else a.decision
            except (ValueError, TypeError):
                # Fall back to lexicographic ordering of decision_id
                earlier_id = min(a.decision_id, b.decision_id)
                later_id = max(a.decision_id, b.decision_id)
                earlier_decision = a.decision if a.decision_id <= b.decision_id else b.decision
                later_decision = b.decision if a.decision_id <= b.decision_id else a.decision

            contradictions.append(
                ConsistencyContradiction(
                    contradiction_type=CONTRADICTION_TEMPORAL_ORDERING,
                    artifact_ids=(earlier_id, later_id),
                    detail=(
                        f"Artifacts {earlier_id} (decision='{earlier_decision}') "
                        f"and {later_id} (decision='{later_decision}') share "
                        f"trace_hash {a.trace_hash} — later decision contradicts "
                        f"earlier within the same causal chain"
                    ),
                    severity=SEVERITY_CRITICAL,
                )
            )

    # Rule 3: rule_set_divergence — overlapping rule_ids with different versions
    a_rules = {entry["rule_id"]: entry["version"] for entry in a.rule_set}
    b_rules = {entry["rule_id"]: entry["version"] for entry in b.rule_set}
    overlapping_rule_ids = set(a_rules.keys()) & set(b_rules.keys())
    diverged_rules = [
        rid for rid in overlapping_rule_ids if a_rules[rid] != b_rules[rid]
    ]
    if diverged_rules:
        contradictions.append(
            ConsistencyContradiction(
                contradiction_type=CONTRADICTION_RULE_SET_DIVERGENCE,
                artifact_ids=(a.decision_id, b.decision_id),
                detail=(
                    f"Artifacts {a.decision_id} and {b.decision_id} share "
                    f"rule_ids with divergent versions: "
                    f"{', '.join(f'{rid} ({a_rules[rid]} vs {b_rules[rid]})' for rid in diverged_rules)}"
                ),
                severity=SEVERITY_WARNING,
            )
        )

    return contradictions


# ---------------------------------------------------------------------------
# ConsistencyChecker
# ---------------------------------------------------------------------------


class ConsistencyChecker:
    """
    Cross-decision consistency validator that operates on stored artifacts.

    Iterates all artifacts in the store, performs pairwise comparison,
    and returns a ConsistencyResult with all detected contradictions.

    Usage::

        store = InMemoryDecisionArtifactStore()
        # ... populate store ...
        checker = ConsistencyChecker(store)
        result = checker.check_consistency()
        if not result.consistent:
            for c in result.contradictions:
                print(c.detail)
    """

    def __init__(self, store: DecisionArtifactStore) -> None:
        self._store = store

    def check_consistency(self) -> ConsistencyResult:
        """
        Check all stored artifacts for cross-decision consistency.

        Performs pairwise comparison across all stored artifacts.

        Returns:
            ConsistencyResult with consistent=True if no contradictions
            were found, or consistent=False with a list of contradictions.
        """
        artifacts = self._store.list_all()
        all_contradictions: list[ConsistencyContradiction] = []

        n = len(artifacts)
        for i in range(n):
            for j in range(i + 1, n):
                pair_contradictions = check_pair(artifacts[i], artifacts[j])
                all_contradictions.extend(pair_contradictions)

        check_timestamp = datetime.now(timezone.utc).isoformat()

        return ConsistencyResult(
            consistent=len(all_contradictions) == 0,
            contradictions=tuple(all_contradictions),
            checked_count=n,
            check_timestamp=check_timestamp,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_iso8601(timestamp: str) -> datetime:
    """
    Parse an ISO8601 UTC timestamp string to a datetime object.

    Args:
        timestamp: ISO8601 string (e.g. "2026-04-13T12:00:00+00:00").

    Returns:
        UTC-aware datetime.

    Raises:
        ValueError: If the timestamp cannot be parsed.
    """
    # Normalize: strip trailing Z and ensure +00:00
    ts = timestamp.rstrip("Z")
    if "+" not in ts and ts.endswith("00:00"):
        pass  # already has timezone
    elif "+" not in ts:
        ts += "+00:00"
    return datetime.fromisoformat(ts).astimezone(timezone.utc)