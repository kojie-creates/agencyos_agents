"""
Tests for Governance Effectiveness Engine — WQ-UNI-049.

Tests:
    - test_evaluate_control_full_effectiveness
    - test_evaluate_control_partial
    - test_evaluate_control_ineffective
    - test_evaluate_inventory_multiple_controls
    - test_generate_gap_report_structure
    - test_gap_frequency_counting
"""

from __future__ import annotations

from context.governance.effectiveness.effectiveness_schema import (
    SCORE_FULLY_EFFECTIVE,
    SCORE_PARTIALLY_EFFECTIVE,
    SCORE_INEFFECTIVE,
    ControlEffectivenessScore,
    EffectivenessEvaluation,
    compute_effectiveness_score,
)
from tools.governance_effectiveness_engine import (
    GovernanceEffectivenessEngine,
    evaluate_control,
    evaluate_inventory,
    generate_gap_report,
)


class TestComputeEffectivenessScore:
    """Tests for the score computation helper."""

    def test_full_effectiveness(self) -> None:
        """evidence_count >= 3 AND no gaps → score = 1.0"""
        assert compute_effectiveness_score(3, []) == 1.0
        assert compute_effectiveness_score(5, []) == 1.0

    def test_partial_effectiveness_with_gaps(self) -> None:
        """evidence_count >= 1 AND gaps present → score = 0.5"""
        assert compute_effectiveness_score(1, ["scope_mismatch"]) == 0.5
        assert compute_effectiveness_score(2, ["no_execution_evidence"]) == 0.5
        assert compute_effectiveness_score(5, ["authority_expired", "scope_mismatch"]) == 0.5

    def test_ineffective_zero_evidence(self) -> None:
        """evidence_count == 0 → score = 0.0"""
        assert compute_effectiveness_score(0, []) == 0.0
        assert compute_effectiveness_score(0, ["some_gap"]) == 0.0


class TestEvaluateControl:
    """Tests for evaluate_control method."""

    def test_evaluate_control_full_effectiveness(self) -> None:
        """evidence_count >= 3, no gaps → score = 1.0"""
        engine = GovernanceEffectivenessEngine()
        evidence = ["evidence_one", "evidence_two", "evidence_three"]
        result = engine.evaluate_control("CTRL-001", evidence)

        assert isinstance(result, EffectivenessEvaluation)
        assert result.control_id == "CTRL-001"
        assert result.score == SCORE_FULLY_EFFECTIVE
        assert result.evidence == evidence
        assert result.gaps == []
        assert result.evaluated_by == "governance_validation_engine"
        assert result.evaluated_at is not None

    def test_evaluate_control_partial(self) -> None:
        """evidence_count >= 1, gaps present → score = 0.5"""
        engine = GovernanceEffectivenessEngine()
        evidence = ["some_evidence"]
        gaps = ["scope_mismatch"]
        result = engine.evaluate_control("CTRL-002", evidence, gaps=gaps)

        assert isinstance(result, EffectivenessEvaluation)
        assert result.control_id == "CTRL-002"
        assert result.score == SCORE_PARTIALLY_EFFECTIVE
        assert result.gaps == gaps

    def test_evaluate_control_ineffective(self) -> None:
        """evidence_count == 0 → score = 0.0"""
        engine = GovernanceEffectivenessEngine()
        result = engine.evaluate_control("CTRL-003", [])

        assert isinstance(result, EffectivenessEvaluation)
        assert result.control_id == "CTRL-003"
        assert result.score == SCORE_INEFFECTIVE
        assert result.gaps == ["no_execution_evidence"]

    def test_evaluate_control_auto_detects_gaps(self) -> None:
        """When no gaps provided, engine auto-detects from evidence."""
        engine = GovernanceEffectivenessEngine()
        evidence = ["authority_expired notice received"]
        result = engine.evaluate_control("CTRL-004", evidence)

        assert "authority_expired" in result.gaps
        assert result.score == SCORE_PARTIALLY_EFFECTIVE


class TestEvaluateInventory:
    """Tests for evaluate_inventory method."""

    def test_evaluate_inventory_multiple_controls(self) -> None:
        """Evaluates multiple controls and returns ControlEffectivenessScore list."""
        engine = GovernanceEffectivenessEngine()
        control_ids = ["CTRL-A", "CTRL-B", "CTRL-C"]
        evidence_by_control = {
            "CTRL-A": ["ev1", "ev2", "ev3"],
            "CTRL-B": ["ev1"],
            "CTRL-C": [],
        }
        gaps_by_control = {
            "CTRL-B": ["scope_mismatch"],
        }

        results = engine.evaluate_inventory(control_ids, evidence_by_control, gaps_by_control)

        assert len(results) == 3

        # CTRL-A: 3 evidence, no gaps → fully effective
        ctrl_a = next(r for r in results if r.control_id == "CTRL-A")
        assert ctrl_a.effectiveness_score == SCORE_FULLY_EFFECTIVE
        assert ctrl_a.evidence_count == 3
        assert ctrl_a.gaps == []

        # CTRL-B: 1 evidence, gap → partially effective
        ctrl_b = next(r for r in results if r.control_id == "CTRL-B")
        assert ctrl_b.effectiveness_score == SCORE_PARTIALLY_EFFECTIVE
        assert ctrl_b.evidence_count == 1
        assert ctrl_b.gaps == ["scope_mismatch"]

        # CTRL-C: 0 evidence → ineffective
        ctrl_c = next(r for r in results if r.control_id == "CTRL-C")
        assert ctrl_c.effectiveness_score == SCORE_INEFFECTIVE
        assert ctrl_c.evidence_count == 0
        assert "no_execution_evidence" in ctrl_c.gaps


class TestGenerateGapReport:
    """Tests for generate_gap_report method."""

    def test_generate_gap_report_structure(self) -> None:
        """Gap report has correct structure with all required keys."""
        engine = GovernanceEffectivenessEngine()
        evaluations = [
            engine.evaluate_control("CTRL-1", ["e1", "e2", "e3"]),
            engine.evaluate_control("CTRL-2", ["e1"], gaps=["scope_mismatch"]),
            engine.evaluate_control("CTRL-3", []),
        ]

        report = generate_gap_report(evaluations)

        assert "total_controls" in report
        assert "fully_effective" in report
        assert "partially_effective" in report
        assert "ineffective" in report
        assert "gap_frequency" in report

        assert report["total_controls"] == 3
        assert "CTRL-1" in report["fully_effective"]
        assert report["ineffective"] == ["CTRL-3"]

    def test_gap_frequency_counting(self) -> None:
        """gap_frequency correctly counts occurrences."""
        engine = GovernanceEffectivenessEngine()
        evaluations = [
            engine.evaluate_control("CTRL-1", ["e1"], gaps=["scope_mismatch"]),
            engine.evaluate_control("CTRL-2", ["e1"], gaps=["scope_mismatch"]),
            engine.evaluate_control("CTRL-3", ["e1"], gaps=["authority_expired"]),
            engine.evaluate_control("CTRL-4", ["e1", "e2", "e3"]),
        ]

        report = generate_gap_report(evaluations)

        assert report["gap_frequency"]["scope_mismatch"] == 2
        assert report["gap_frequency"]["authority_expired"] == 1
        # Fully effective control has no gaps
        assert "no_execution_evidence" not in report["gap_frequency"]

    def test_partially_effective_contains_gaps(self) -> None:
        """partially_effective list contains (control_id, gaps) tuples."""
        engine = GovernanceEffectivenessEngine()
        evaluations = [
            engine.evaluate_control("CTRL-X", ["e1"], gaps=["external_grounding_missing"]),
        ]

        report = generate_gap_report(evaluations)

        assert len(report["partially_effective"]) == 1
        control_id, gaps = report["partially_effective"][0]
        assert control_id == "CTRL-X"
        assert "external_grounding_missing" in gaps
