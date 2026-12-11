"""
runtime/user_class/tests/test_user_class.py -- WQ-UNI-054

Unit tests for the User Class Sensitivity Engine.

Coverage:
  - Schema: UserClass enum values, UserClassification serialisation,
    UserClassificationError attributes.
  - Classifier: all four tier classifications, priority resolution,
    ambiguous tie detection, missing subject_id, missing classified_at,
    missing input field (None), unknown input field, no-match failure,
    determinism (identical inputs produce identical outputs).
  - ControlSelector: exhaustive profile requirement, key/value mismatch,
    successful profile selection for all tiers, unrecognised class guard.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.user_class.schema import (
    UserClass,
    UserClassification,
    UserClassificationError,
)
from src.protocols.runtime.user_class.classifier import (
    ClassificationInput,
    ClassificationRule,
    UserClassSensitivityEngine,
)
from src.protocols.runtime.user_class.control_selector import ControlProfile, ControlSelector


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

CLASSIFIED_AT = "2026-04-14T00:00:00Z"


def _default_rules() -> list[ClassificationRule]:
    """Standard four-tier rule set used by most tests."""
    return [
        ClassificationRule(
            rule_id="UCR-001",
            field="is_minor",
            expected_value=True,
            assigns_class=UserClass.MINOR,
            priority=100,
        ),
        ClassificationRule(
            rule_id="UCR-002",
            field="is_vulnerable",
            expected_value=True,
            assigns_class=UserClass.VULNERABLE,
            priority=90,
        ),
        ClassificationRule(
            rule_id="UCR-003",
            field="account_type",
            expected_value="enterprise",
            assigns_class=UserClass.ENTERPRISE,
            priority=80,
        ),
        ClassificationRule(
            rule_id="UCR-004",
            field="account_type",
            expected_value="standard",
            assigns_class=UserClass.STANDARD,
            priority=10,
        ),
    ]


def _default_profiles() -> dict[UserClass, ControlProfile]:
    return {
        UserClass.STANDARD: ControlProfile(
            UserClass.STANDARD, frozenset(["CTL-001"])
        ),
        UserClass.MINOR: ControlProfile(
            UserClass.MINOR, frozenset(["CTL-001", "CTL-010"])
        ),
        UserClass.VULNERABLE: ControlProfile(
            UserClass.VULNERABLE, frozenset(["CTL-001", "CTL-011"])
        ),
        UserClass.ENTERPRISE: ControlProfile(
            UserClass.ENTERPRISE, frozenset(["CTL-001", "CTL-020"])
        ),
    }


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestUserClassEnum:
    def test_all_tiers_exist(self):
        assert set(UserClass) == {
            UserClass.STANDARD,
            UserClass.MINOR,
            UserClass.VULNERABLE,
            UserClass.ENTERPRISE,
        }

    def test_values_are_strings(self):
        for tier in UserClass:
            assert isinstance(tier.value, str)

    def test_str_enum_identity(self):
        assert UserClass("minor") is UserClass.MINOR
        assert UserClass("standard") is UserClass.STANDARD


class TestUserClassification:
    def test_to_dict_roundtrip(self):
        uc = UserClassification(
            subject_id="user-001",
            user_class=UserClass.MINOR,
            classified_at=CLASSIFIED_AT,
            basis="rule:UCR-001 field:is_minor=True",
            confidence=1.0,
        )
        d = uc.to_dict()
        assert d["subject_id"] == "user-001"
        assert d["user_class"] == "minor"
        assert d["classified_at"] == CLASSIFIED_AT
        assert d["confidence"] == 1.0

    def test_is_frozen(self):
        uc = UserClassification(
            subject_id="user-001",
            user_class=UserClass.STANDARD,
            classified_at=CLASSIFIED_AT,
            basis="test",
            confidence=1.0,
        )
        with pytest.raises((AttributeError, TypeError)):
            uc.user_class = UserClass.MINOR  # type: ignore[misc]


class TestUserClassificationError:
    def test_attributes(self):
        err = UserClassificationError(
            subject_id="user-001",
            reason=UserClassificationError.REASON_MISSING_INPUT,
            detail="test detail",
        )
        assert err.subject_id == "user-001"
        assert err.reason == UserClassificationError.REASON_MISSING_INPUT
        assert "user-001" in str(err)
        assert "test detail" in str(err)

    def test_reason_constants_defined(self):
        assert UserClassificationError.REASON_MISSING_SUBJECT
        assert UserClassificationError.REASON_MISSING_INPUT
        assert UserClassificationError.REASON_AMBIGUOUS_CLASS
        assert UserClassificationError.REASON_UNVERIFIABLE_INPUT
        assert UserClassificationError.REASON_CONFLICTING_SIGNALS


# ---------------------------------------------------------------------------
# Classifier tests
# ---------------------------------------------------------------------------


class TestUserClassSensitivityEngine:

    def _engine(self) -> UserClassSensitivityEngine:
        return UserClassSensitivityEngine(rules=_default_rules())

    # -- Tier classification --

    def test_classifies_minor(self):
        result = self._engine().classify(
            subject_id="u1",
            inputs=ClassificationInput(is_minor=True, is_vulnerable=False, account_type="standard"),
            classified_at=CLASSIFIED_AT,
        )
        assert result.user_class is UserClass.MINOR
        assert result.confidence == 1.0
        assert result.subject_id == "u1"

    def test_classifies_vulnerable(self):
        result = self._engine().classify(
            subject_id="u2",
            inputs=ClassificationInput(is_minor=False, is_vulnerable=True, account_type="standard"),
            classified_at=CLASSIFIED_AT,
        )
        assert result.user_class is UserClass.VULNERABLE

    def test_classifies_enterprise(self):
        result = self._engine().classify(
            subject_id="u3",
            inputs=ClassificationInput(is_minor=False, is_vulnerable=False, account_type="enterprise"),
            classified_at=CLASSIFIED_AT,
        )
        assert result.user_class is UserClass.ENTERPRISE

    def test_classifies_standard(self):
        result = self._engine().classify(
            subject_id="u4",
            inputs=ClassificationInput(is_minor=False, is_vulnerable=False, account_type="standard"),
            classified_at=CLASSIFIED_AT,
        )
        assert result.user_class is UserClass.STANDARD

    # -- Priority: minor beats vulnerable when both true --

    def test_priority_minor_over_vulnerable(self):
        """When both is_minor and is_vulnerable are True, MINOR wins (priority 100 > 90)."""
        result = self._engine().classify(
            subject_id="u5",
            inputs=ClassificationInput(is_minor=True, is_vulnerable=True, account_type="standard"),
            classified_at=CLASSIFIED_AT,
        )
        assert result.user_class is UserClass.MINOR

    # -- Ambiguity detection --

    def test_ambiguous_tie_raises(self):
        """Two rules with equal priority and both matching must raise."""
        tie_rules = [
            ClassificationRule("R-A", "account_type", "special", UserClass.MINOR, priority=50),
            ClassificationRule("R-B", "account_type", "special", UserClass.VULNERABLE, priority=50),
        ]
        engine = UserClassSensitivityEngine(rules=tie_rules)
        with pytest.raises(UserClassificationError) as exc_info:
            engine.classify(
                subject_id="u6",
                inputs=ClassificationInput(account_type="special"),
                classified_at=CLASSIFIED_AT,
            )
        assert exc_info.value.reason == UserClassificationError.REASON_AMBIGUOUS_CLASS

    # -- Missing subject_id --

    def test_empty_subject_id_raises(self):
        with pytest.raises(UserClassificationError) as exc_info:
            self._engine().classify(
                subject_id="",
                inputs=ClassificationInput(is_minor=False, is_vulnerable=False, account_type="standard"),
                classified_at=CLASSIFIED_AT,
            )
        assert exc_info.value.reason == UserClassificationError.REASON_MISSING_SUBJECT

    def test_whitespace_subject_id_raises(self):
        with pytest.raises(UserClassificationError) as exc_info:
            self._engine().classify(
                subject_id="   ",
                inputs=ClassificationInput(is_minor=False, is_vulnerable=False, account_type="standard"),
                classified_at=CLASSIFIED_AT,
            )
        assert exc_info.value.reason == UserClassificationError.REASON_MISSING_SUBJECT

    # -- Missing classified_at --

    def test_empty_classified_at_raises(self):
        with pytest.raises(UserClassificationError) as exc_info:
            self._engine().classify(
                subject_id="u7",
                inputs=ClassificationInput(is_minor=False, is_vulnerable=False, account_type="standard"),
                classified_at="",
            )
        assert exc_info.value.reason == UserClassificationError.REASON_MISSING_INPUT

    # -- Missing input field (None) --

    def test_none_field_raises(self):
        """A rule that references is_minor must fail if is_minor is None."""
        with pytest.raises(UserClassificationError) as exc_info:
            self._engine().classify(
                subject_id="u8",
                inputs=ClassificationInput(is_minor=None, is_vulnerable=False, account_type="standard"),
                classified_at=CLASSIFIED_AT,
            )
        assert exc_info.value.reason == UserClassificationError.REASON_MISSING_INPUT

    # -- Unknown input field in rule --

    def test_unknown_field_in_rule_raises(self):
        bad_rules = [
            ClassificationRule("R-BAD", "nonexistent_field", True, UserClass.MINOR, priority=50),
        ]
        engine = UserClassSensitivityEngine(rules=bad_rules)
        with pytest.raises(UserClassificationError) as exc_info:
            engine.classify(
                subject_id="u9",
                inputs=ClassificationInput(is_minor=False, is_vulnerable=False, account_type="standard"),
                classified_at=CLASSIFIED_AT,
            )
        assert exc_info.value.reason == UserClassificationError.REASON_UNVERIFIABLE_INPUT

    # -- No match --

    def test_no_match_raises(self):
        """Inputs that match no rule must raise, not silently return STANDARD."""
        no_match_rules = [
            ClassificationRule("R-M", "account_type", "special_only", UserClass.MINOR, priority=50),
        ]
        engine = UserClassSensitivityEngine(rules=no_match_rules)
        with pytest.raises(UserClassificationError) as exc_info:
            engine.classify(
                subject_id="u10",
                inputs=ClassificationInput(account_type="standard"),
                classified_at=CLASSIFIED_AT,
            )
        assert exc_info.value.reason == UserClassificationError.REASON_MISSING_INPUT

    # -- Determinism --

    def test_determinism(self):
        """Identical inputs always produce identical outputs."""
        engine = self._engine()
        inputs = ClassificationInput(is_minor=False, is_vulnerable=False, account_type="enterprise")
        r1 = engine.classify("u11", inputs, CLASSIFIED_AT)
        r2 = engine.classify("u11", inputs, CLASSIFIED_AT)
        assert r1 == r2

    # -- Construction guard --

    def test_empty_rules_raises(self):
        with pytest.raises(ValueError):
            UserClassSensitivityEngine(rules=[])

    # -- Basis traceability --

    def test_basis_contains_rule_id_and_field(self):
        result = self._engine().classify(
            subject_id="u12",
            inputs=ClassificationInput(is_minor=True, is_vulnerable=False, account_type="standard"),
            classified_at=CLASSIFIED_AT,
        )
        assert "UCR-001" in result.basis
        assert "is_minor" in result.basis


# ---------------------------------------------------------------------------
# ControlSelector tests
# ---------------------------------------------------------------------------


class TestControlSelector:

    def _selector(self) -> ControlSelector:
        return ControlSelector(profiles=_default_profiles())

    def _classification(self, user_class: UserClass) -> UserClassification:
        return UserClassification(
            subject_id="u99",
            user_class=user_class,
            classified_at=CLASSIFIED_AT,
            basis="test",
            confidence=1.0,
        )

    # -- Construction validation --

    def test_missing_tier_raises(self):
        incomplete = {
            UserClass.STANDARD: ControlProfile(UserClass.STANDARD, frozenset()),
            UserClass.MINOR: ControlProfile(UserClass.MINOR, frozenset()),
            # VULNERABLE and ENTERPRISE missing
        }
        with pytest.raises(ValueError) as exc_info:
            ControlSelector(profiles=incomplete)
        assert "VULNERABLE" in str(exc_info.value) or "vulnerable" in str(exc_info.value).lower()

    def test_key_value_mismatch_raises(self):
        bad = dict(_default_profiles())
        # Put MINOR profile under STANDARD key
        bad[UserClass.STANDARD] = ControlProfile(UserClass.MINOR, frozenset(["CTL-001"]))
        with pytest.raises(ValueError):
            ControlSelector(profiles=bad)

    # -- Selection for all tiers --

    def test_select_standard(self):
        profile = self._selector().select(self._classification(UserClass.STANDARD))
        assert profile.user_class is UserClass.STANDARD
        assert "CTL-001" in profile.control_ids

    def test_select_minor(self):
        profile = self._selector().select(self._classification(UserClass.MINOR))
        assert profile.user_class is UserClass.MINOR
        assert "CTL-010" in profile.control_ids

    def test_select_vulnerable(self):
        profile = self._selector().select(self._classification(UserClass.VULNERABLE))
        assert profile.user_class is UserClass.VULNERABLE
        assert "CTL-011" in profile.control_ids

    def test_select_enterprise(self):
        profile = self._selector().select(self._classification(UserClass.ENTERPRISE))
        assert profile.user_class is UserClass.ENTERPRISE
        assert "CTL-020" in profile.control_ids

    # -- Profile is frozen --

    def test_profile_is_frozen(self):
        profile = self._selector().select(self._classification(UserClass.STANDARD))
        with pytest.raises((AttributeError, TypeError)):
            profile.user_class = UserClass.MINOR  # type: ignore[misc]

    # -- control_ids is a frozenset --

    def test_control_ids_frozenset(self):
        profile = self._selector().select(self._classification(UserClass.MINOR))
        assert isinstance(profile.control_ids, frozenset)

    # -- to_dict --

    def test_profile_to_dict(self):
        profile = self._selector().select(self._classification(UserClass.ENTERPRISE))
        d = profile.to_dict()
        assert d["user_class"] == "enterprise"
        assert isinstance(d["control_ids"], list)
        assert "CTL-020" in d["control_ids"]
