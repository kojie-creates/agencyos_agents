# coding: utf-8
# WQ-UNI-3446
"""
Tests for the Article 6(3) profiling pre-flight block in
``Art63FilterEngine`` (WQ-UNI-3446).

The pre-flight short-circuits the four-condition loop when an Annex III
area is detected AND a profiling signal is present. Signal sources:
(A) ``_PROFILING_KEYWORD_RE`` over the original ``intended_use``;
(B) explicit kw-only ``profiling_of_natural_persons`` argument.
"""

from __future__ import annotations

from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter import Art63FilterEngine
from src.protocols.runtime.compliance.eu_ai_act.art6_3_filter_schema import (
    PROFILING_VOIDS_DEROGATION_REASON,
    Art63FilterCondition,
)


def _engine() -> Art63FilterEngine:
    return Art63FilterEngine()


def test_a_annex_iii_plus_profiling_keyword_voids_derogation():
    """Case (a): Annex III ESSENTIAL_SERVICES + 'individual scoring' keyword."""
    result = _engine().assess(
        system_id="sys-3446-a",
        intended_use=(
            "credit scoring with individual scoring of borrowers"
        ),
        profiling_of_natural_persons=False,
    )

    assert result.condition_applied == Art63FilterCondition.NONE
    assert result.exempted is False
    assert result.reasoning.startswith(PROFILING_VOIDS_DEROGATION_REASON)
    assert "source=keyword" in result.reasoning


def test_b_annex_iii_plus_explicit_flag_only():
    """Case (b): Annex III CRITICAL_INFRASTRUCTURE + explicit flag, no keyword."""
    result = _engine().assess(
        system_id="sys-3446-b",
        intended_use="hospital safety component for ICU monitoring",
        profiling_of_natural_persons=True,
    )

    assert result.condition_applied == Art63FilterCondition.NONE
    assert result.exempted is False
    assert result.reasoning.startswith(PROFILING_VOIDS_DEROGATION_REASON)
    assert "source=explicit_flag" in result.reasoning


def test_c_non_annex_iii_with_profiling_keyword_falls_through():
    """Case (c): profiling keyword but no Annex III category → loop runs."""
    result = _engine().assess(
        system_id="sys-3446-c",
        intended_use=(
            "individual scoring for internal sales lead prioritisation"
        ),
    )

    assert not result.reasoning.startswith(PROFILING_VOIDS_DEROGATION_REASON)
    # No condition phrase matches → conservative NONE/not-exempted from loop.
    assert result.condition_applied == Art63FilterCondition.NONE
    assert result.exempted is False


def test_d_annex_iii_without_profiling_signal_falls_through():
    """Case (d): Annex III EMPLOYMENT + Article 6(3)(a) phrase, no profiling."""
    result = _engine().assess(
        system_id="sys-3446-d",
        intended_use=(
            "narrow procedural task for clerical sorting in employment"
        ),
        profiling_of_natural_persons=False,
    )

    assert not result.reasoning.startswith(PROFILING_VOIDS_DEROGATION_REASON)
    assert result.condition_applied == Art63FilterCondition.NARROW_PROCEDURAL_TASK
    assert result.exempted is True


def test_e_explicit_flag_false_does_not_negate_keyword():
    """Case (e): keyword wins even when explicit flag is False."""
    result = _engine().assess(
        system_id="sys-3446-e",
        intended_use=(
            "credit scoring with individual scoring of borrowers"
        ),
        profiling_of_natural_persons=False,
    )

    assert result.condition_applied == Art63FilterCondition.NONE
    assert result.exempted is False
    assert result.reasoning.startswith(PROFILING_VOIDS_DEROGATION_REASON)
    assert "source=keyword" in result.reasoning


def test_f_determinism_same_input_same_engine():
    """Case (f): repeated calls on one engine return equal salient fields."""
    engine = _engine()
    intended_use = "credit scoring with individual scoring of borrowers"

    result1 = engine.assess(system_id="sys-3446-f", intended_use=intended_use)
    result2 = engine.assess(system_id="sys-3446-f", intended_use=intended_use)

    assert result1.condition_applied == result2.condition_applied
    assert result1.reasoning == result2.reasoning
    assert result1.system_id == result2.system_id
