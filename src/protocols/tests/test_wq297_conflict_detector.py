"""Tests for WQ-297: Policy Conflict Detection."""
import pytest
from src.protocols.runtime.rule_engine.evaluation import Rule, RuleCondition
from src.protocols.runtime.rule_engine.conflict_detector import detect_conflicts, RuleConflict


def _make_rule(rule_id, field, operator, value, rule_name=None):
    return Rule(
        rule_id=rule_id,
        rule_version="1.0.0",
        rule_name=rule_name or rule_id,
        definition=f"Test rule {rule_id}",
        condition=RuleCondition(field=field, operator=operator, value=value),
        source_governance="test",
        created_date="2026-04-12T00:00:00Z",
        updated_date="2026-04-12T00:00:00Z",
    )


class TestDetectConflicts:
    def test_no_conflicts_different_fields(self):
        rules = {
            "R1": _make_rule("R1", "field_a", "equals", "X"),
            "R2": _make_rule("R2", "field_b", "not_equals", "X"),
        }
        assert detect_conflicts(rules) == []

    def test_exists_vs_not_exists(self):
        rules = {
            "R1": _make_rule("R1", "authority_binding", "exists", None),
            "R2": _make_rule("R2", "authority_binding", "not_exists", None),
        }
        conflicts = detect_conflicts(rules)
        assert len(conflicts) == 1
        assert conflicts[0].conflict_type == "direct_contradiction"
        assert conflicts[0].severity == "high"
        assert conflicts[0].field == "authority_binding"

    def test_equals_vs_not_equals_same_value(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "equals", "UNKNOWN"),
            "R2": _make_rule("R2", "input_source", "not_equals", "UNKNOWN"),
        }
        conflicts = detect_conflicts(rules)
        assert len(conflicts) == 1
        assert conflicts[0].conflict_type == "direct_contradiction"

    def test_equals_vs_not_equals_different_value(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "equals", "UNKNOWN"),
            "R2": _make_rule("R2", "input_source", "not_equals", "OTHER"),
        }
        assert detect_conflicts(rules) == []

    def test_in_vs_not_in_overlapping(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "in", ["EXTERNAL_FEED", "UNKNOWN"]),
            "R2": _make_rule("R2", "input_source", "not_in", ["UNKNOWN", "INTERNAL"]),
        }
        conflicts = detect_conflicts(rules)
        assert len(conflicts) == 1
        assert conflicts[0].conflict_type == "direct_contradiction"

    def test_in_vs_not_in_no_overlap(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "in", ["EXTERNAL_FEED"]),
            "R2": _make_rule("R2", "input_source", "not_in", ["UNKNOWN", "INTERNAL"]),
        }
        assert detect_conflicts(rules) == []

    def test_equals_vs_not_in_conflict(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "equals", "UNKNOWN"),
            "R2": _make_rule("R2", "input_source", "not_in", ["UNKNOWN", "OTHER"]),
        }
        conflicts = detect_conflicts(rules)
        assert len(conflicts) == 1
        assert conflicts[0].conflict_type == "direct_contradiction"

    def test_overlapping_in_conditions(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "in", ["EXTERNAL_FEED", "UNKNOWN"], rule_name="Rule A"),
            "R2": _make_rule("R2", "input_source", "in", ["UNKNOWN", "INTERNAL"], rule_name="Rule B"),
        }
        conflicts = detect_conflicts(rules)
        assert len(conflicts) == 1
        assert conflicts[0].conflict_type == "overlapping_conditions"
        assert conflicts[0].severity == "medium"

    def test_equals_vs_in_overlap(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "equals", "UNKNOWN", rule_name="Rule A"),
            "R2": _make_rule("R2", "input_source", "in", ["EXTERNAL_FEED", "UNKNOWN"], rule_name="Rule B"),
        }
        conflicts = detect_conflicts(rules)
        assert len(conflicts) == 1
        assert conflicts[0].conflict_type == "overlapping_conditions"

    def test_no_conflict_empty_rules(self):
        assert detect_conflicts({}) == []

    def test_no_self_conflict(self):
        rules = {
            "R1": _make_rule("R1", "input_source", "equals", "UNKNOWN"),
        }
        assert detect_conflicts(rules) == []

    def test_conflict_id_format(self):
        rules = {
            "R1": _make_rule("R1", "authority_binding", "exists", None),
            "R2": _make_rule("R2", "authority_binding", "not_exists", None),
        }
        conflict = detect_conflicts(rules)[0]
        assert conflict.conflict_id == "CONFLICT-R1-R2"

    def test_to_dict_keys(self):
        rules = {
            "R1": _make_rule("R1", "authority_binding", "exists", None),
            "R2": _make_rule("R2", "authority_binding", "not_exists", None),
        }
        d = detect_conflicts(rules)[0].to_dict()
        for key in ("conflict_id", "rule_a_id", "rule_b_id", "conflict_type", "field", "description", "severity"):
            assert key in d

    def test_gap_taxonomy_rules_conflict_detection(self):
        """GOV-R001 (equals UNKNOWN) and GOV-R003 (in [EXTERNAL_FEED, UNKNOWN])
        share the same field and overlapping value -- should be detected."""
        from src.protocols.runtime.rule_engine.registry import GAP_TAXONOMY_RULES
        conflicts = detect_conflicts(GAP_TAXONOMY_RULES)
        conflict_pairs = {(c.rule_a_id, c.rule_b_id) for c in conflicts}
        assert ("GOV-R001", "GOV-R003") in conflict_pairs

    def test_conflicts_not_auto_resolved(self):
        """Confirm detect_conflicts does not modify the input rules dict."""
        from src.protocols.runtime.rule_engine.registry import GAP_TAXONOMY_RULES
        original_count = len(GAP_TAXONOMY_RULES)
        detect_conflicts(GAP_TAXONOMY_RULES)
        assert len(GAP_TAXONOMY_RULES) == original_count


class TestRuleConflictDataclass:
    def test_to_dict_round_trip(self):
        c = RuleConflict(
            conflict_id="CONFLICT-R1-R2",
            rule_a_id="R1",
            rule_b_id="R2",
            conflict_type="direct_contradiction",
            field="input_source",
            description="test description",
            severity="high",
        )
        d = c.to_dict()
        assert d["conflict_id"] == "CONFLICT-R1-R2"
        assert d["rule_a_id"] == "R1"
        assert d["conflict_type"] == "direct_contradiction"
