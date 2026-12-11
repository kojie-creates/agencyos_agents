"""
Tests for runtime/compliance/uk/duaa/special_data.py -- WQ-UNI-454 + WQ-UNI-3470.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.uk.duaa.special_data import assess_special_category
from src.protocols.runtime.compliance.uk.duaa.schema import (
    SpecialCategoryRestriction,
    SpecialPublicInterestCondition,
)


class TestAssessSpecialCategory:
    """Tests for assess_special_category()."""

    def test_no_special_data(self):
        """No special category data = not applicable."""
        result = assess_special_category(has_special_data=False)
        assert result.restriction == SpecialCategoryRestriction.not_applicable
        assert result.has_special_data is False

    def test_prohibited_no_exception(self):
        """Special data without exception = prohibited."""
        result = assess_special_category(has_special_data=True)
        assert result.restriction == SpecialCategoryRestriction.prohibited
        assert result.has_special_data is True

    def test_explicit_consent_permitted(self):
        """Explicit consent = permitted under Art 22B(2)(a)."""
        result = assess_special_category(
            has_special_data=True,
            has_explicit_consent=True,
        )
        assert result.restriction == SpecialCategoryRestriction.permitted_explicit_consent
        assert "Explicit consent" in result.lawful_basis

    def test_public_interest_permitted(self):
        """Substantial public interest = permitted under Art 22B(2)(b)."""
        result = assess_special_category(
            has_special_data=True,
            has_public_interest_basis=True,
            public_interest_condition=SpecialPublicInterestCondition.research,
        )
        assert result.restriction == SpecialCategoryRestriction.permitted_public_interest
        assert "public interest" in result.lawful_basis
        assert result.condition_code == SpecialPublicInterestCondition.research

    def test_custom_lawful_basis(self):
        """Custom lawful basis string is preserved."""
        result = assess_special_category(
            has_special_data=True,
            has_explicit_consent=True,
            lawful_basis="Art 22B(2)(a) explicit consent obtained 2026-01-15",
        )
        assert "Art 22B(2)(a)" in result.lawful_basis

    def test_both_exceptions_consent_takes_precedence(self):
        """Explicit consent takes precedence when both exceptions provided."""
        result = assess_special_category(
            has_special_data=True,
            has_explicit_consent=True,
            has_public_interest_basis=True,
        )
        assert result.restriction == SpecialCategoryRestriction.permitted_explicit_consent

    def test_details_not_applicable(self):
        """Not applicable provides explanation in details."""
        result = assess_special_category(has_special_data=False)
        assert "No special category data" in result.details

    def test_details_prohibited(self):
        """Prohibited provides explanation in details."""
        result = assess_special_category(has_special_data=True)
        assert "prohibited" in result.details

    # -- WQ-UNI-3470 tests -------------------------------------------------

    def test_public_interest_with_specific_condition(self):
        """Valid condition returns permitted_public_interest with condition_code."""
        result = assess_special_category(
            has_special_data=True,
            has_public_interest_basis=True,
            public_interest_condition=SpecialPublicInterestCondition.preventing_fraud,
        )
        assert result.restriction == SpecialCategoryRestriction.permitted_public_interest
        assert result.condition_code == SpecialPublicInterestCondition.preventing_fraud
        assert "Para 8" in result.lawful_basis

    def test_public_interest_missing_condition_raises(self):
        """Missing condition when has_public_interest_basis=True raises ValueError."""
        with pytest.raises(ValueError, match="public_interest_condition is required"):
            assess_special_category(
                has_special_data=True,
                has_public_interest_basis=True,
            )

    def test_condition_none_when_not_applicable(self):
        """No special data -- condition_code defaults to None."""
        result = assess_special_category(has_special_data=False)
        assert result.restriction == SpecialCategoryRestriction.not_applicable
        assert result.condition_code is None

    def test_condition_none_when_prohibited(self):
        """Prohibited -- condition_code defaults to None."""
        result = assess_special_category(has_special_data=True)
        assert result.restriction == SpecialCategoryRestriction.prohibited
        assert result.condition_code is None

    def test_all_28_conditions_exist(self):
        """Verify all 28 DPA 2018 Sch 1 Pt 2 conditions are enumerated."""
        members = list(SpecialPublicInterestCondition)
        assert len(members) == 28, (
            f"Expected 28 conditions, got {len(members)}"
        )

    def test_every_condition_returns_permitted(self):
        """Every condition passed to assess_special_category returns permitted."""
        for condition in SpecialPublicInterestCondition:
            result = assess_special_category(
                has_special_data=True,
                has_public_interest_basis=True,
                public_interest_condition=condition,
            )
            assert result.restriction == SpecialCategoryRestriction.permitted_public_interest
            assert result.condition_code == condition

    def test_condition_in_lawful_basis(self):
        """Lawful basis includes DPA paragraph number."""
        result = assess_special_category(
            has_special_data=True,
            has_public_interest_basis=True,
            public_interest_condition=SpecialPublicInterestCondition.insurance,
        )
        assert "Sch 1 Pt 2 Para 14" in result.lawful_basis

    def test_custom_lawful_basis_with_condition(self):
        """Custom lawful_basis overrides default paragraph string."""
        result = assess_special_category(
            has_special_data=True,
            has_public_interest_basis=True,
            public_interest_condition=SpecialPublicInterestCondition.counselling,
            lawful_basis="DPA 2018 Sch 1 Pt 2 Para 11 -- counselling services",
        )
        assert result.lawful_basis == "DPA 2018 Sch 1 Pt 2 Para 11 -- counselling services"
        assert result.condition_code == SpecialPublicInterestCondition.counselling

    def test_condition_explicit_consent_takes_precedence(self):
        """When both exceptions provided, consent path wins, condition ignored."""
        result = assess_special_category(
            has_special_data=True,
            has_explicit_consent=True,
            has_public_interest_basis=True,
            public_interest_condition=SpecialPublicInterestCondition.research,
        )
        assert result.restriction == SpecialCategoryRestriction.permitted_explicit_consent
        assert result.condition_code is None  # consent path, not public interest

    def test_condition_details_includes_condition_value(self):
        """Details string includes the condition's value."""
        result = assess_special_category(
            has_special_data=True,
            has_public_interest_basis=True,
            public_interest_condition=SpecialPublicInterestCondition.anti_doping_in_sport,
        )
        assert "anti_doping_in_sport" in result.details
