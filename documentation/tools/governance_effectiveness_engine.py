"""
Governance Effectiveness Engine — WQ-UNI-049.

Provides effectiveness validation for governance controls.
Evaluates controls against evidence and generates gap reports.

Usage:
    from tools.governance_effectiveness_engine import GovernanceEffectivenessEngine

    engine = GovernanceEffectivenessEngine()
    evaluation = engine.evaluate_control("CTRL-001", ["evidence1", "evidence2"])
    scores = engine.evaluate_inventory(["CTRL-001", "CTRL-002"], {"CTRL-001": [...], "CTRL-002": [...]})
    report = engine.generate_gap_report(evaluations)
"""

from __future__ import annotations

import threading
import uuid
from typing import Final

from context.governance.effectiveness.effectiveness_schema import (
    SCORE_FULLY_EFFECTIVE,
    SCORE_PARTIALLY_EFFECTIVE,
    SCORE_INEFFECTIVE,
    EVIDENCE_THRESHOLD_FULL,
    EVIDENCE_THRESHOLD_PARTIAL,
    VALID_GAP_TYPES,
    ControlEffectivenessScore,
    EffectivenessEvaluation,
    compute_effectiveness_score,
    utc_now_iso,
)

_EVALUATOR_ID: Final[str] = "governance_validation_engine"


class GovernanceEffectivenessEngine:
    """
    Thread-safe governance effectiveness validation engine.

    Supports:
    - evaluate_control: Evaluate a single control's effectiveness
    - evaluate_inventory: Evaluate multiple controls at once
    - generate_gap_report: Produce structured gap analysis report
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()

    # ----------------------------------------------------------------------- #
    # Core evaluation methods
    # ----------------------------------------------------------------------- #

    def evaluate_control(
        self,
        control_id: str,
        evidence: list[str],
        gaps: list[str] | None = None,
    ) -> EffectivenessEvaluation:
        """
        Evaluate a single control's effectiveness.

        Args:
            control_id: The control identifier to evaluate.
            evidence: List of evidence strings supporting the control.
            gaps: Optional list of gap types. Auto-detected from evidence if not provided.

        Returns:
            EffectivenessEvaluation with score, evidence, gaps, and metadata.
        """
        if gaps is None:
            gaps = self._detect_gaps(evidence)

        evidence_count = len(evidence)
        score = compute_effectiveness_score(evidence_count, gaps)

        with self._lock:
            evaluation = EffectivenessEvaluation(
                evaluation_id=str(uuid.uuid4()),
                control_id=control_id,
                score=score,
                evidence=list(evidence),
                gaps=list(gaps),
                evaluated_at=utc_now_iso(),
                evaluated_by=_EVALUATOR_ID,
            )

        return evaluation

    def evaluate_inventory(
        self,
        control_ids: list[str],
        evidence_by_control: dict[str, list[str]],
        gaps_by_control: dict[str, list[str]] | None = None,
    ) -> list[ControlEffectivenessScore]:
        """
        Evaluate multiple controls' effectiveness.

        Args:
            control_ids: List of control identifiers to evaluate.
            evidence_by_control: Mapping from control_id to list of evidence strings.
            gaps_by_control: Optional mapping from control_id to list of gap types.

        Returns:
            List of ControlEffectivenessScore, one per control_id.
        """
        scores: list[ControlEffectivenessScore] = []
        evaluated_at = utc_now_iso()

        with self._lock:
            for control_id in control_ids:
                evidence = evidence_by_control.get(control_id, [])
                gaps = (gaps_by_control or {}).get(control_id, self._detect_gaps(evidence))
                evidence_count = len(evidence)
                score = compute_effectiveness_score(evidence_count, gaps)

                scores.append(
                    ControlEffectivenessScore(
                        control_id=control_id,
                        effectiveness_score=score,
                        evidence_count=evidence_count,
                        last_evaluated=evaluated_at,
                        gaps=list(gaps),
                    )
                )

        return scores

    def generate_gap_report(
        self,
        evaluations: list[EffectivenessEvaluation],
    ) -> dict:
        """
        Generate a structured gap report from effectiveness evaluations.

        Args:
            evaluations: List of EffectivenessEvaluation objects.

        Returns:
            Structured gap report with keys:
                - total_controls: int
                - fully_effective: list of control_id strings
                - partially_effective: list of (control_id, gaps) tuples
                - ineffective: list of control_id strings
                - gap_frequency: dict mapping gap_type to occurrence count
        """
        fully_effective: list[str] = []
        partially_effective: list[tuple[str, list[str]]] = []
        ineffective: list[str] = []
        gap_frequency: dict[str, int] = {}

        for ev in evaluations:
            if ev.score >= SCORE_FULLY_EFFECTIVE:
                fully_effective.append(ev.control_id)
            elif ev.score >= SCORE_PARTIALLY_EFFECTIVE:
                partially_effective.append((ev.control_id, list(ev.gaps)))
            else:
                ineffective.append(ev.control_id)

            for gap in ev.gaps:
                gap_frequency[gap] = gap_frequency.get(gap, 0) + 1

        return {
            "total_controls": len(evaluations),
            "fully_effective": fully_effective,
            "partially_effective": partially_effective,
            "ineffective": ineffective,
            "gap_frequency": gap_frequency,
        }

    # ----------------------------------------------------------------------- #
    # Gap detection helpers
    # ----------------------------------------------------------------------- #

    def _detect_gaps(self, evidence: list[str]) -> list[str]:
        """
        Auto-detect gap types from evidence list.

        Simple heuristic detection:
        - Empty evidence → "no_execution_evidence"
        - Evidence containing "superseded" → "control_superseded"
        - Evidence containing "expired" → "authority_expired"
        - Evidence containing "scope" → "scope_mismatch"
        - Evidence containing "external" or "grounding" → "external_grounding_missing"

        Note: This is a basic heuristic. Production implementations may want
        more sophisticated detection based on actual governance observables.
        """
        gaps: list[str] = []

        if not evidence:
            gaps.append("no_execution_evidence")
            return gaps

        for ev in evidence:
            ev_lower = ev.lower()
            if "superseded" in ev_lower and "control_superseded" not in gaps:
                gaps.append("control_superseded")
            if "expired" in ev_lower and "authority_expired" not in gaps:
                gaps.append("authority_expired")
            if "scope" in ev_lower and "scope_mismatch" not in gaps:
                gaps.append("scope_mismatch")
            if ("external" in ev_lower or "grounding" in ev_lower) and "external_grounding_missing" not in gaps:
                gaps.append("external_grounding_missing")

        return gaps


# --------------------------------------------------------------------------- #
# Module-level convenience functions
# --------------------------------------------------------------------------- #

_DEFAULT_ENGINE: GovernanceEffectivenessEngine | None = None
_DEFAULT_ENGINE_LOCK = threading.Lock()


def get_default_engine() -> GovernanceEffectivenessEngine:
    """Get or create the default engine instance."""
    global _DEFAULT_ENGINE
    with _DEFAULT_ENGINE_LOCK:
        if _DEFAULT_ENGINE is None:
            _DEFAULT_ENGINE = GovernanceEffectivenessEngine()
        return _DEFAULT_ENGINE


def evaluate_control(control_id: str, evidence: list[str]) -> EffectivenessEvaluation:
    """Convenience function: evaluate a control using default engine."""
    return get_default_engine().evaluate_control(control_id, evidence)


def evaluate_inventory(
    control_ids: list[str],
    evidence_by_control: dict[str, list[str]],
) -> list[ControlEffectivenessScore]:
    """Convenience function: evaluate inventory using default engine."""
    return get_default_engine().evaluate_inventory(control_ids, evidence_by_control)


def generate_gap_report(
    evaluations: list[EffectivenessEvaluation],
) -> dict:
    """Convenience function: generate gap report using default engine."""
    return get_default_engine().generate_gap_report(evaluations)
