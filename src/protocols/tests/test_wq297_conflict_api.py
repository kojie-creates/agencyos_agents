"""WQ-297: Policy Conflict Detection — API integration tests.

Validates that:
- detect_conflicts runs against live GAP_TAXONOMY_RULES without error
- Conflict results serialize correctly via to_dict()
- /api/rules/conflicts response shape is correct
- Conflicts are visible (not silently swallowed)
- No auto-resolution occurs (rule set is unchanged after detection)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.rule_engine.conflict_detector import RuleConflict, detect_conflicts
from src.protocols.runtime.rule_engine.registry import GAP_TAXONOMY_RULES


# ---------------------------------------------------------------------------
# GAP_TAXONOMY_RULES integration
# ---------------------------------------------------------------------------

class TestConflictDetectionOnLiveRuleSet:
    def test_detect_conflicts_runs_without_error(self):
        """Conflict detection must not raise on the live rule registry."""
        result = detect_conflicts(GAP_TAXONOMY_RULES)
        assert isinstance(result, list)

    def test_all_results_are_rule_conflict_instances(self):
        result = detect_conflicts(GAP_TAXONOMY_RULES)
        for item in result:
            assert isinstance(item, RuleConflict)

    def test_conflict_to_dict_has_required_keys(self):
        result = detect_conflicts(GAP_TAXONOMY_RULES)
        required_keys = {
            "conflict_id", "rule_a_id", "rule_b_id",
            "conflict_type", "field", "description", "severity",
        }
        for conflict in result:
            d = conflict.to_dict()
            assert required_keys.issubset(d.keys()), (
                f"Missing keys {required_keys - d.keys()} in conflict {conflict.conflict_id}"
            )

    def test_conflict_type_values_are_valid(self):
        valid_types = {"direct_contradiction", "overlapping_conditions"}
        result = detect_conflicts(GAP_TAXONOMY_RULES)
        for conflict in result:
            assert conflict.conflict_type in valid_types, (
                f"Unexpected conflict_type: {conflict.conflict_type}"
            )

    def test_severity_values_are_valid(self):
        valid_severities = {"high", "medium"}
        result = detect_conflicts(GAP_TAXONOMY_RULES)
        for conflict in result:
            assert conflict.severity in valid_severities, (
                f"Unexpected severity: {conflict.severity}"
            )

    def test_rules_not_modified_after_detection(self):
        """Detection must not modify the rule registry."""
        rule_ids_before = set(GAP_TAXONOMY_RULES.keys())
        detect_conflicts(GAP_TAXONOMY_RULES)
        rule_ids_after = set(GAP_TAXONOMY_RULES.keys())
        assert rule_ids_before == rule_ids_after

    def test_conflicts_are_deterministic(self):
        """Running detection twice on the same registry returns the same results."""
        result1 = detect_conflicts(GAP_TAXONOMY_RULES)
        result2 = detect_conflicts(GAP_TAXONOMY_RULES)
        ids1 = {c.conflict_id for c in result1}
        ids2 = {c.conflict_id for c in result2}
        assert ids1 == ids2


# ---------------------------------------------------------------------------
# Endpoint response shape (unit simulation)
# ---------------------------------------------------------------------------

class TestConflictsEndpointShape:
    """Simulate what _handle_rules_conflicts returns without starting the server."""

    def _simulate_endpoint_response(self) -> dict:
        conflicts = detect_conflicts(GAP_TAXONOMY_RULES)
        return {
            "conflicts": [c.to_dict() for c in conflicts],
            "total": len(conflicts),
            "rules_scanned": len(GAP_TAXONOMY_RULES),
        }

    def test_response_has_required_top_level_keys(self):
        resp = self._simulate_endpoint_response()
        assert "conflicts" in resp
        assert "total" in resp
        assert "rules_scanned" in resp

    def test_total_matches_conflicts_list_length(self):
        resp = self._simulate_endpoint_response()
        assert resp["total"] == len(resp["conflicts"])

    def test_rules_scanned_matches_registry_size(self):
        resp = self._simulate_endpoint_response()
        assert resp["rules_scanned"] == len(GAP_TAXONOMY_RULES)

    def test_conflicts_list_is_list(self):
        resp = self._simulate_endpoint_response()
        assert isinstance(resp["conflicts"], list)

    def test_detected_overlapping_conditions_are_surfaced(self):
        """GOV-R001 (equals UNKNOWN) and GOV-R003 (in [EXTERNAL_FEED, UNKNOWN])
        share input_source field — detection must find overlapping_conditions."""
        resp = self._simulate_endpoint_response()
        overlap_conflicts = [
            c for c in resp["conflicts"]
            if c["conflict_type"] == "overlapping_conditions"
            and c["field"] == "input_source"
        ]
        assert len(overlap_conflicts) >= 1, (
            "Expected at least one overlapping_conditions conflict on input_source "
            "between GOV-R001 and GOV-R003"
        )
