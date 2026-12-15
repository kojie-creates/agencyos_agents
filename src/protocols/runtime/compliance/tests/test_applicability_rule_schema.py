"""
Tests for runtime/compliance/applicability_rule_schema.py — WQ-UNI-037.

Covers all eight admissibility criteria:
  1. Outputs derived from validated inputs only (violations from rule fields)
  2. Determinism — identical rulesets produce identical violation sets
  3. No implicit assumptions — every acceptance is from explicit validation
  4. All rule fields explicitly validated before acceptance
  5. Missing/empty/invalid fields raise RuleSchemaEnforcementError (never silent)
  6. Violations carry rule_id and field name (temporal/structural context)
  7. Schema contract — upstream ApplicabilityRuleSet is the sole input
  8. No downstream dependency on invalid rulesets
"""

import pytest

from src.protocols.runtime.compliance.applicability_rule_schema import (
    RuleSchemaEnforcementError,
    RuleSchemaViolation,
    normalize_ruleset,
    validate_ruleset,
)
from src.protocols.runtime.compliance.framework_applicability_rules import (
    ApplicabilityCondition,
    ApplicabilityRule,
    ApplicabilityRuleSet,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

def _condition(field="sector", operator="eq", value="finance"):
    return ApplicabilityCondition(field=field, operator=operator, value=value)


def _rule(
    rule_id="rule-001",
    framework_id="GDPR",
    conditions=None,
    effective_from="2026-01-01",
    expires_at=None,
):
    return ApplicabilityRule(
        rule_id=rule_id,
        framework_id=framework_id,
        conditions=tuple(conditions if conditions is not None else [_condition()]),
        effective_from=effective_from,
        expires_at=expires_at,
    )


def _ruleset(*rules, version="1.0"):
    return ApplicabilityRuleSet(ruleset_version=version, rules=tuple(rules))


# ---------------------------------------------------------------------------
# Criterion 1 — Outputs derived from validated inputs
# ---------------------------------------------------------------------------

class TestOutputsDerivedFromValidatedInputs:
    def test_valid_ruleset_produces_no_violations(self):
        rs = _ruleset(_rule())
        validate_ruleset(rs)  # must not raise

    def test_violation_fields_match_offending_rule_fields(self):
        bad = _rule(rule_id="", framework_id="GDPR")
        rs = _ruleset(bad)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        violation_fields = {v.field for v in exc_info.value.violations}
        assert "rule_id" in violation_fields

    def test_violation_reason_derived_from_field_value(self):
        bad = _rule(conditions=[_condition(operator="unknown_op")])
        rs = _ruleset(bad)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        reasons = " ".join(v.reason for v in exc_info.value.violations)
        assert "unknown_op" in reasons

    def test_empty_framework_id_produces_framework_id_violation(self):
        bad = _rule(framework_id="")
        rs = _ruleset(bad)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        fields = {v.field for v in exc_info.value.violations}
        assert "framework_id" in fields


# ---------------------------------------------------------------------------
# Criterion 2 — Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_same_valid_ruleset_always_passes(self):
        rs = _ruleset(_rule())
        for _ in range(3):
            validate_ruleset(rs)  # no raise each time

    def test_same_invalid_ruleset_always_raises_same_violations(self):
        bad = _rule(rule_id="", framework_id="")
        rs = _ruleset(bad)
        results = []
        for _ in range(3):
            with pytest.raises(RuleSchemaEnforcementError) as exc_info:
                validate_ruleset(rs)
            results.append(frozenset(
                (v.rule_id, v.field, v.reason) for v in exc_info.value.violations
            ))
        assert results[0] == results[1] == results[2]

    def test_normalize_returns_same_object_on_valid_input(self):
        rs = _ruleset(_rule())
        result = normalize_ruleset(rs)
        assert result is rs


# ---------------------------------------------------------------------------
# Criterion 3 — No implicit assumptions
# ---------------------------------------------------------------------------

class TestNoImplicitAssumptions:
    def test_empty_conditions_flagged_not_silently_accepted(self):
        bad = _rule(conditions=[])
        rs = _ruleset(bad)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        fields = {v.field for v in exc_info.value.violations}
        assert "conditions" in fields

    def test_whitespace_only_rule_id_flagged(self):
        bad = _rule(rule_id="   ")
        rs = _ruleset(bad)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        fields = {v.field for v in exc_info.value.violations}
        assert "rule_id" in fields

    def test_whitespace_only_framework_id_flagged(self):
        bad = _rule(framework_id="   ")
        rs = _ruleset(bad)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        fields = {v.field for v in exc_info.value.violations}
        assert "framework_id" in fields


# ---------------------------------------------------------------------------
# Criterion 4 — All rule fields explicitly validated
# ---------------------------------------------------------------------------

class TestExplicitValidation:
    def test_valid_rule_with_expires_at_passes(self):
        r = _rule(effective_from="2026-01-01", expires_at="2027-01-01")
        validate_ruleset(_ruleset(r))  # no raise

    def test_all_supported_operators_accepted(self):
        for op in ("eq", "not_eq", "in", "contains"):
            r = _rule(conditions=[_condition(operator=op)])
            validate_ruleset(_ruleset(r))  # no raise

    def test_invalid_effective_from_flagged(self):
        bad = _rule(effective_from="not-a-date")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        fields = {v.field for v in exc_info.value.violations}
        assert "effective_from" in fields

    def test_invalid_expires_at_flagged(self):
        bad = _rule(effective_from="2026-01-01", expires_at="not-a-date")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        fields = {v.field for v in exc_info.value.violations}
        assert "expires_at" in fields

    def test_expires_at_not_after_effective_from_flagged(self):
        bad = _rule(effective_from="2026-06-01", expires_at="2026-06-01")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        fields = {v.field for v in exc_info.value.violations}
        assert "expires_at" in fields

    def test_expires_at_before_effective_from_flagged(self):
        bad = _rule(effective_from="2026-06-01", expires_at="2025-01-01")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        fields = {v.field for v in exc_info.value.violations}
        assert "expires_at" in fields


# ---------------------------------------------------------------------------
# Criterion 5 — Missing / invalid fields are failure states, never silent
# ---------------------------------------------------------------------------

class TestMissingFieldFailureState:
    def test_empty_rule_id_raises(self):
        with pytest.raises(RuleSchemaEnforcementError):
            validate_ruleset(_ruleset(_rule(rule_id="")))

    def test_empty_framework_id_raises(self):
        with pytest.raises(RuleSchemaEnforcementError):
            validate_ruleset(_ruleset(_rule(framework_id="")))

    def test_empty_conditions_raises(self):
        with pytest.raises(RuleSchemaEnforcementError):
            validate_ruleset(_ruleset(_rule(conditions=[])))

    def test_bad_operator_raises(self):
        with pytest.raises(RuleSchemaEnforcementError):
            validate_ruleset(_ruleset(_rule(conditions=[_condition(operator="LIKE")])))

    def test_bad_effective_from_raises(self):
        with pytest.raises(RuleSchemaEnforcementError):
            validate_ruleset(_ruleset(_rule(effective_from="")))

    def test_multiple_invalid_rules_all_reported(self):
        bad1 = _rule(rule_id="r1", framework_id="")
        bad2 = _rule(rule_id="", framework_id="FW")
        rs = _ruleset(bad1, bad2)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        rule_ids_in_violations = {v.rule_id for v in exc_info.value.violations}
        # r1 has a framework_id violation, empty string has a rule_id violation
        assert "r1" in rule_ids_in_violations
        assert "" in rule_ids_in_violations

    def test_multiple_violations_within_one_rule_all_reported(self):
        bad = _rule(rule_id="", framework_id="", conditions=[])
        rs = _ruleset(bad)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(rs)
        fields = {v.field for v in exc_info.value.violations}
        assert "rule_id" in fields
        assert "framework_id" in fields
        assert "conditions" in fields


# ---------------------------------------------------------------------------
# Criterion 6 — Violations carry structural context (rule_id, field, reason)
# ---------------------------------------------------------------------------

class TestStructuralContext:
    def test_violation_is_frozen_dataclass(self):
        v = RuleSchemaViolation(rule_id="r1", field="rule_id", reason="empty")
        with pytest.raises((TypeError, AttributeError)):
            v.rule_id = "other"  # type: ignore[misc]

    def test_violation_carries_rule_id(self):
        bad = _rule(rule_id="my-rule", framework_id="")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        assert all(v.rule_id == "my-rule" for v in exc_info.value.violations)

    def test_violation_carries_offending_field(self):
        bad = _rule(framework_id="")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        assert any(v.field == "framework_id" for v in exc_info.value.violations)

    def test_violation_carries_non_empty_reason(self):
        bad = _rule(rule_id="")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        assert all(v.reason for v in exc_info.value.violations)

    def test_error_message_includes_violation_summary(self):
        bad = _rule(rule_id="r-bad", framework_id="")
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        assert "r-bad" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Criterion 7 — Schema contract: ApplicabilityRuleSet is the sole input
# ---------------------------------------------------------------------------

class TestSchemaContract:
    def test_validate_ruleset_accepts_applicability_ruleset(self):
        rs = _ruleset(_rule())
        validate_ruleset(rs)  # no raise — correct input type

    def test_normalize_ruleset_accepts_applicability_ruleset(self):
        rs = _ruleset(_rule())
        result = normalize_ruleset(rs)
        assert isinstance(result, ApplicabilityRuleSet)

    def test_empty_rules_tuple_passes_validate(self):
        rs = ApplicabilityRuleSet(ruleset_version="1.0", rules=())
        validate_ruleset(rs)  # no rules = no violations

    def test_empty_rules_tuple_passes_normalize(self):
        rs = ApplicabilityRuleSet(ruleset_version="1.0", rules=())
        result = normalize_ruleset(rs)
        assert result is rs

    def test_multiple_valid_rules_all_pass(self):
        rules = [_rule(rule_id=f"r-{i}", framework_id=f"FW-{i}") for i in range(5)]
        validate_ruleset(_ruleset(*rules))  # no raise


# ---------------------------------------------------------------------------
# Criterion 8 — No downstream dependency on invalid rulesets
# ---------------------------------------------------------------------------

class TestNoInvalidRulesetDownstream:
    def test_normalize_blocks_invalid_ruleset_from_downstream(self):
        bad = _rule(rule_id="")
        with pytest.raises(RuleSchemaEnforcementError):
            normalize_ruleset(_ruleset(bad))

    def test_normalize_passes_valid_ruleset_through(self):
        rs = _ruleset(_rule(rule_id="r1"), _rule(rule_id="r2", framework_id="SOX"))
        result = normalize_ruleset(rs)
        assert result is rs

    def test_operator_condition_index_reported_for_multi_condition_rule(self):
        conds = [
            _condition(operator="eq"),
            _condition(operator="BAD_OP"),
        ]
        bad = _rule(conditions=conds)
        with pytest.raises(RuleSchemaEnforcementError) as exc_info:
            validate_ruleset(_ruleset(bad))
        fields = {v.field for v in exc_info.value.violations}
        assert any("conditions[1].operator" in f for f in fields)

    def test_valid_complex_ruleset_passes(self):
        rules = [
            _rule(
                rule_id="rule-gdpr",
                framework_id="GDPR",
                conditions=[
                    _condition("jurisdiction", "in", ["EU", "EEA"]),
                    _condition("data_type", "eq", "personal"),
                ],
                effective_from="2026-01-01",
                expires_at="2027-12-31",
            ),
            _rule(
                rule_id="rule-sox",
                framework_id="SOX",
                conditions=[_condition("sector", "eq", "finance")],
                effective_from="2025-07-01",
            ),
        ]
        validate_ruleset(_ruleset(*rules))  # no raise
