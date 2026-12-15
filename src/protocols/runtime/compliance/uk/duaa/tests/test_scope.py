"""
Tests for runtime/compliance/uk/duaa/scope.py — WQ-UNI-454.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.uk.duaa.scope import (
    is_duaa_in_scope,
    is_significant_decision,
    meaningful_human_involvement,
)
from src.protocols.runtime.compliance.uk.duaa.schema import (
    DecisionType,
    ScopeDetermination,
)


class TestScopeDetermination:
    """Tests for is_duaa_in_scope()."""

    def test_solely_automated_significant_in_scope(self):
        """Solely automated + significant decision = in scope (Art 22A(1))."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
        })
        assert result.in_scope is True
        assert result.decision_type == DecisionType.solely_automated
        assert result.is_significant_decision is True

    def test_profiling_significant_in_scope(self):
        """Profiling with significant effects = in scope (Art 22A(2))."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.profiling_significant,
            "meaningful_human_involvement": False,
        })
        assert result.in_scope is True
        assert result.decision_type == DecisionType.profiling_significant

    def test_meaningful_human_involvement_out_of_scope(self):
        """Meaningful human involvement = out of scope (Art 22A(4))."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "meaningful_human_involvement": True,
            "decision_categories": ["financial_capacity"],
        })
        assert result.in_scope is False
        assert result.meaningful_human_involvement is True

    def test_non_significant_automated_out_of_scope(self):
        """Solely automated but non-significant = out of scope."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "meaningful_human_involvement": False,
            "decision_categories": [],
            "is_significant_decision": False,
        })
        assert result.in_scope is False
        assert result.is_significant_decision is False

    def test_mixed_human_involvement_out_of_scope(self):
        """Mixed human involvement = out of scope."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.mixed_human_involvement,
            "meaningful_human_involvement": True,
        })
        assert result.in_scope is False

    def test_missing_decision_type_raises(self):
        """Missing decision_type raises ValueError."""
        with pytest.raises(ValueError, match="decision_type"):
            is_duaa_in_scope({"meaningful_human_involvement": False})

    def test_explicit_significant_flag(self):
        """Explicit is_significant_decision flag is respected."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "meaningful_human_involvement": False,
            "is_significant_decision": True,
            "decision_categories": [],
        })
        assert result.in_scope is True
        assert result.is_significant_decision is True

    def test_string_decision_type(self):
        """String decision_type is accepted and converted."""
        result = is_duaa_in_scope({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
        })
        assert result.in_scope is True

    def test_default_meaningful_human_involvement(self):
        """Default meaningful_human_involvement is False."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "decision_categories": ["health_outcomes"],
        })
        # Without meaningful human involvement and with significant category = in scope
        assert result.in_scope is True

    def test_education_category_significant(self):
        """Educational records category is significant."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "meaningful_human_involvement": False,
            "decision_categories": ["educational_records"],
        })
        assert result.in_scope is True

    def test_enum_decision_type_accepted(self):
        """DecisionType enum (not string) is accepted."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
        })
        assert result.in_scope is True

    def test_criminal_justice_category_significant(self):
        """Criminal justice category is significant."""
        result = is_duaa_in_scope({
            "decision_type": DecisionType.solely_automated,
            "meaningful_human_involvement": False,
            "decision_categories": ["criminal_justice"],
        })
        assert result.in_scope is True


class TestIsSignificantDecision:
    """Tests for is_significant_decision()."""

    def test_profiling_always_significant(self):
        """Profiling with significant effects is always significant."""
        assert is_significant_decision(DecisionType.profiling_significant, []) is True

    def test_significant_category(self):
        """Recognised category makes decision significant."""
        assert is_significant_decision(
            DecisionType.solely_automated, ["financial_capacity"]
        ) is True

    def test_no_significant_category(self):
        """No recognised category = not significant."""
        assert is_significant_decision(
            DecisionType.solely_automated, ["unrecognised_category"]
        ) is False

    def test_empty_categories_not_significant(self):
        """Empty categories = not significant (for non-profiling)."""
        assert is_significant_decision(
            DecisionType.solely_automated, []
        ) is False


class TestMeaningfulHumanInvolvement:
    """Tests for meaningful_human_involvement()."""

    def test_all_criteria_met(self):
        """All three criteria must be met."""
        assert meaningful_human_involvement(
            reviewer_has_authority=True,
            reviewer_has_information=True,
            reviewer_can_override=True,
        ) is True

    def test_no_authority(self):
        """Missing authority = not meaningful."""
        assert meaningful_human_involvement(
            reviewer_has_authority=False,
            reviewer_has_information=True,
            reviewer_can_override=True,
        ) is False

    def test_no_information(self):
        """Missing information = not meaningful."""
        assert meaningful_human_involvement(
            reviewer_has_authority=True,
            reviewer_has_information=False,
            reviewer_can_override=True,
        ) is False

    def test_no_override(self):
        """Missing override capability = not meaningful."""
        assert meaningful_human_involvement(
            reviewer_has_authority=True,
            reviewer_has_information=True,
            reviewer_can_override=False,
        ) is False

    def test_all_false(self):
        """All false = not meaningful."""
        assert meaningful_human_involvement(
            reviewer_has_authority=False,
            reviewer_has_information=False,
            reviewer_can_override=False,
        ) is False
