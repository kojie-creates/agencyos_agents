"""
Tests for runtime/compliance/framework_applicability_rules.py — WQ-UNI-036.

Covers all eight admissibility criteria:
  1. Outputs derived from validated inputs (explicit rules only)
  2. Determinism — identical inputs produce identical outputs
  3. No implicit assumptions — all applicability from explicit rule match
  4. All context fields explicitly validated before acceptance
  5. Missing field raises ApplicabilityEvaluationError (never silently skipped)
  6. Temporal validity context on every ApplicabilityResult
  7. Schema contract — matched_framework_ids() output is list[str]
  8. No downstream dependency on inferred data
"""

import pytest

from src.protocols.runtime.compliance.framework_applicability_rules import (
    ApplicabilityCondition,
    ApplicabilityEvaluationError,
    ApplicabilityResult,
    ApplicabilityRule,
    ApplicabilityRuleSet,
    evaluate_applicability,
    matched_framework_ids,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _condition(field: str, operator: str, value) -> ApplicabilityCondition:
    return ApplicabilityCondition(field=field, operator=operator, value=value)


def _rule(rule_id: str, framework_id: str, conditions, effective_from="2026-01-01", expires_at=None):
    return ApplicabilityRule(
        rule_id=rule_id,
        framework_id=framework_id,
        conditions=tuple(conditions),
        effective_from=effective_from,
        expires_at=expires_at,
    )


GDPR_RULE = _rule(
    rule_id="rule-gdpr-eu",
    framework_id="GDPR",
    conditions=[
        _condition("jurisdiction", "in", ["EU", "EEA"]),
        _condition("processes_personal_data", "eq", True),
    ],
)

ISO_RULE = _rule(
    rule_id="rule-iso27001",
    framework_id="ISO27001",
    conditions=[
        _condition("has_isms", "eq", True),
    ],
)

RULESET = ApplicabilityRuleSet(
    ruleset_version="1.0",
    rules=(GDPR_RULE, ISO_RULE),
)

EVALUATION_AT = "2026-04-14T12:00:00+00:00"


# ---------------------------------------------------------------------------
# Criterion 1 — Outputs derived from validated inputs only
# ---------------------------------------------------------------------------

class TestOutputsDerivedFromInputs:
    def test_matched_gdpr_rule_derives_from_explicit_condition(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        gdpr = next(r for r in results if r.rule_id == "rule-gdpr-eu")
        assert gdpr.matched is True

    def test_unmatched_rule_derives_from_condition_failure(self):
        ctx = {"jurisdiction": "US", "processes_personal_data": True, "has_isms": False}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        gdpr = next(r for r in results if r.rule_id == "rule-gdpr-eu")
        assert gdpr.matched is False

    def test_all_results_carry_correct_framework_id(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        assert results[0].framework_id == "GDPR"
        assert results[1].framework_id == "ISO27001"

    def test_all_results_carry_correct_rule_id(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        rule_ids = [r.rule_id for r in results]
        assert "rule-gdpr-eu" in rule_ids
        assert "rule-iso27001" in rule_ids


# ---------------------------------------------------------------------------
# Criterion 2 — Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_identical_inputs_produce_identical_results(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        r1 = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        r2 = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        assert r1 == r2

    def test_different_contexts_produce_different_results(self):
        ctx_a = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        ctx_b = {"jurisdiction": "US", "processes_personal_data": False, "has_isms": False}
        r_a = evaluate_applicability(ctx_a, RULESET, EVALUATION_AT)
        r_b = evaluate_applicability(ctx_b, RULESET, EVALUATION_AT)
        assert r_a != r_b

    def test_matched_framework_ids_deterministic(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": False}
        r1 = matched_framework_ids(evaluate_applicability(ctx, RULESET, EVALUATION_AT))
        r2 = matched_framework_ids(evaluate_applicability(ctx, RULESET, EVALUATION_AT))
        assert r1 == r2


# ---------------------------------------------------------------------------
# Criterion 3 — No implicit assumptions
# ---------------------------------------------------------------------------

class TestNoImplicitAssumptions:
    def test_framework_not_in_output_when_no_rule_matches(self):
        ctx = {"jurisdiction": "US", "processes_personal_data": False, "has_isms": False}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        applicable = matched_framework_ids(results)
        assert "GDPR" not in applicable
        assert "ISO27001" not in applicable

    def test_empty_ruleset_produces_empty_results(self):
        empty = ApplicabilityRuleSet(ruleset_version="1.0", rules=())
        results = evaluate_applicability({"jurisdiction": "EU"}, empty, EVALUATION_AT)
        assert results == []
        assert matched_framework_ids(results) == []

    def test_partial_condition_match_does_not_imply_framework(self):
        # jurisdiction matches but processes_personal_data=False — no implicit inference
        ctx = {"jurisdiction": "EU", "processes_personal_data": False, "has_isms": False}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        gdpr = next(r for r in results if r.rule_id == "rule-gdpr-eu")
        assert gdpr.matched is False


# ---------------------------------------------------------------------------
# Criterion 4 — All context fields explicitly validated
# ---------------------------------------------------------------------------

class TestExplicitValidation:
    def test_eq_operator_validates_exact_value(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        iso = next(r for r in results if r.rule_id == "rule-iso27001")
        assert iso.matched is True

    def test_eq_operator_rejects_wrong_value(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": False}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        iso = next(r for r in results if r.rule_id == "rule-iso27001")
        assert iso.matched is False

    def test_in_operator_validates_membership(self):
        ctx = {"jurisdiction": "EEA", "processes_personal_data": True, "has_isms": False}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        gdpr = next(r for r in results if r.rule_id == "rule-gdpr-eu")
        assert gdpr.matched is True

    def test_not_eq_operator_validates_inequality(self):
        cond = _condition("status", "not_eq", "exempt")
        rule = _rule("rule-ne-test", "FRAMEWORK_X", [cond])
        ruleset = ApplicabilityRuleSet(ruleset_version="1.0", rules=(rule,))

        ctx_match = {"status": "active"}
        ctx_no_match = {"status": "exempt"}

        r_match = evaluate_applicability(ctx_match, ruleset, EVALUATION_AT)
        r_no_match = evaluate_applicability(ctx_no_match, ruleset, EVALUATION_AT)

        assert r_match[0].matched is True
        assert r_no_match[0].matched is False

    def test_contains_operator_validates_membership_in_field(self):
        cond = _condition("regions", "contains", "EU")
        rule = _rule("rule-contains-test", "FRAMEWORK_Y", [cond])
        ruleset = ApplicabilityRuleSet(ruleset_version="1.0", rules=(rule,))

        ctx_match = {"regions": ["EU", "US"]}
        ctx_no_match = {"regions": ["US", "APAC"]}

        r_match = evaluate_applicability(ctx_match, ruleset, EVALUATION_AT)
        r_no_match = evaluate_applicability(ctx_no_match, ruleset, EVALUATION_AT)

        assert r_match[0].matched is True
        assert r_no_match[0].matched is False


# ---------------------------------------------------------------------------
# Criterion 5 — Missing data is a failure state
# ---------------------------------------------------------------------------

class TestMissingFieldFailureState:
    def test_missing_context_field_raises(self):
        ctx = {"jurisdiction": "EU"}   # missing processes_personal_data and has_isms
        with pytest.raises(ApplicabilityEvaluationError, match="processes_personal_data"):
            evaluate_applicability(ctx, RULESET, EVALUATION_AT)

    def test_empty_context_raises(self):
        with pytest.raises(ApplicabilityEvaluationError):
            evaluate_applicability({}, RULESET, EVALUATION_AT)

    def test_error_message_names_missing_field(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True}  # missing has_isms
        with pytest.raises(ApplicabilityEvaluationError) as exc_info:
            evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        # has_isms is checked in iso_rule after gdpr_rule passes
        assert "has_isms" in str(exc_info.value)

    def test_unrecognised_operator_raises(self):
        cond = _condition("field", "unknown_op", "val")
        rule = _rule("rule-bad-op", "FW", [cond])
        ruleset = ApplicabilityRuleSet(ruleset_version="1.0", rules=(rule,))
        with pytest.raises(ApplicabilityEvaluationError, match="unknown_op"):
            evaluate_applicability({"field": "val"}, ruleset, EVALUATION_AT)

    def test_never_returns_result_when_field_missing(self):
        ctx = {"jurisdiction": "EU"}
        try:
            evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        except ApplicabilityEvaluationError:
            pass  # expected
        else:
            pytest.fail("Expected ApplicabilityEvaluationError was not raised")


# ---------------------------------------------------------------------------
# Criterion 6 — Temporal validity context on every result
# ---------------------------------------------------------------------------

class TestTemporalValidity:
    def test_every_result_carries_evaluated_at(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        for r in results:
            assert r.evaluated_at == EVALUATION_AT

    def test_evaluated_at_differs_between_calls_with_different_timestamps(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        ts1 = "2026-04-14T10:00:00+00:00"
        ts2 = "2026-04-14T11:00:00+00:00"
        r1 = evaluate_applicability(ctx, RULESET, ts1)
        r2 = evaluate_applicability(ctx, RULESET, ts2)
        for res in r1:
            assert res.evaluated_at == ts1
        for res in r2:
            assert res.evaluated_at == ts2

    def test_unmatched_result_still_carries_evaluated_at(self):
        ctx = {"jurisdiction": "US", "processes_personal_data": False, "has_isms": False}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        for r in results:
            assert r.evaluated_at == EVALUATION_AT


# ---------------------------------------------------------------------------
# Criterion 7 — Schema contract (matched_framework_ids output)
# ---------------------------------------------------------------------------

class TestSchemaContract:
    def test_matched_framework_ids_returns_list_of_str(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        ids = matched_framework_ids(results)
        assert isinstance(ids, list)
        assert all(isinstance(i, str) for i in ids)

    def test_matched_framework_ids_deduplicates(self):
        # Two rules for same framework — should appear only once
        rule_a = _rule("rule-gdpr-a", "GDPR", [_condition("jurisdiction", "eq", "EU")])
        rule_b = _rule("rule-gdpr-b", "GDPR", [_condition("processes_personal_data", "eq", True)])
        ruleset = ApplicabilityRuleSet(ruleset_version="1.0", rules=(rule_a, rule_b))
        ctx = {"jurisdiction": "EU", "processes_personal_data": True}
        results = evaluate_applicability(ctx, ruleset, EVALUATION_AT)
        ids = matched_framework_ids(results)
        assert ids.count("GDPR") == 1

    def test_matched_framework_ids_preserves_first_seen_order(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        ids = matched_framework_ids(results)
        assert ids == ["GDPR", "ISO27001"]

    def test_matched_framework_ids_empty_when_no_matches(self):
        ctx = {"jurisdiction": "US", "processes_personal_data": False, "has_isms": False}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        assert matched_framework_ids(results) == []

    def test_results_count_equals_ruleset_rule_count(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        assert len(results) == len(RULESET.rules)


# ---------------------------------------------------------------------------
# Criterion 8 — No downstream dependency on inferred data
# ---------------------------------------------------------------------------

class TestNoInferredData:
    def test_or_composition_across_rules_is_explicit(self):
        # Framework applies only when at least one rule explicitly matches
        rule_a = _rule("rule-or-a", "FW_OR", [_condition("flag_a", "eq", True)])
        rule_b = _rule("rule-or-b", "FW_OR", [_condition("flag_b", "eq", True)])
        ruleset = ApplicabilityRuleSet(ruleset_version="1.0", rules=(rule_a, rule_b))

        ctx_only_a = {"flag_a": True, "flag_b": False}
        ctx_only_b = {"flag_a": False, "flag_b": True}
        ctx_neither = {"flag_a": False, "flag_b": False}

        assert "FW_OR" in matched_framework_ids(evaluate_applicability(ctx_only_a, ruleset, EVALUATION_AT))
        assert "FW_OR" in matched_framework_ids(evaluate_applicability(ctx_only_b, ruleset, EVALUATION_AT))
        assert "FW_OR" not in matched_framework_ids(evaluate_applicability(ctx_neither, ruleset, EVALUATION_AT))

    def test_and_composition_requires_all_conditions(self):
        rule = _rule("rule-and", "FW_AND", [
            _condition("cond_a", "eq", True),
            _condition("cond_b", "eq", True),
        ])
        ruleset = ApplicabilityRuleSet(ruleset_version="1.0", rules=(rule,))

        ctx_both = {"cond_a": True, "cond_b": True}
        ctx_only_a = {"cond_a": True, "cond_b": False}
        ctx_only_b = {"cond_a": False, "cond_b": True}

        assert matched_framework_ids(evaluate_applicability(ctx_both, ruleset, EVALUATION_AT)) == ["FW_AND"]
        assert matched_framework_ids(evaluate_applicability(ctx_only_a, ruleset, EVALUATION_AT)) == []
        assert matched_framework_ids(evaluate_applicability(ctx_only_b, ruleset, EVALUATION_AT)) == []

    def test_ruleset_version_is_locked_on_instance(self):
        assert RULESET.ruleset_version == "1.0"

    def test_results_are_frozen_dataclasses(self):
        ctx = {"jurisdiction": "EU", "processes_personal_data": True, "has_isms": True}
        results = evaluate_applicability(ctx, RULESET, EVALUATION_AT)
        for r in results:
            with pytest.raises((AttributeError, TypeError)):
                r.matched = False  # type: ignore[misc]
