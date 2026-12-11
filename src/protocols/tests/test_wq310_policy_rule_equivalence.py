"""
WQ-310 — Policy Rule Equivalence Validation.

Tests covering:
1. ValidationStatus enum values
2. EquivalenceIssueType enum values
3. EquivalenceIssue construction and to_dict()
4. EquivalenceValidationRecord construction and to_dict()
5. PolicyRuleEquivalenceChecker: all covered returns pass
6. Checker: orphaned policy detected (fail)
7. Checker: orphaned rule detected (fail)
8. Checker: both orphaned returns fail
9. Checker: declared conflict returns conflict status
10. Checker: correct covered_pairs count
11. Checker: empty input returns pass with no issues
12. Checker: link not in scope policy_ids or rule_ids is ignored
13. All to_dict() outputs are JSON-serialisable
14. /api/policy/equivalence endpoint present in server.py
"""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.protocols.runtime.policy_rule_validation.schema import (
    EquivalenceIssue,
    EquivalenceIssueType,
    EquivalenceValidationRecord,
    ValidationStatus,
    new_id,
    now_iso,
)
from src.protocols.runtime.policy_rule_validation.checker import PolicyRuleEquivalenceChecker


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = now_iso()

CHECKER = PolicyRuleEquivalenceChecker()


# ---------------------------------------------------------------------------
# Enum tests
# ---------------------------------------------------------------------------


class TestEnums:
    def test_validation_status_values(self):
        values = {e.value for e in ValidationStatus}
        assert {"pending", "pass", "fail", "conflict"} == values

    def test_equivalence_issue_type_values(self):
        values = {e.value for e in EquivalenceIssueType}
        assert {
            "missing_coverage", "conflict", "orphaned_rule", "orphaned_policy"
        } == values


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestEquivalenceIssue:
    def test_construction(self):
        issue = EquivalenceIssue(
            issue_id=new_id(),
            issue_type=EquivalenceIssueType.orphaned_policy,
            policy_id="POL-001",
            rule_id=None,
            description="Policy has no rule.",
            severity="high",
            detected_at=NOW,
        )
        assert issue.issue_type == EquivalenceIssueType.orphaned_policy
        assert issue.rule_id is None

    def test_to_dict(self):
        issue = EquivalenceIssue(
            issue_id="issue-1",
            issue_type=EquivalenceIssueType.orphaned_rule,
            policy_id=None,
            rule_id="GOV-R001",
            description="Rule has no policy.",
            severity="medium",
            detected_at=NOW,
        )
        d = issue.to_dict()
        assert d["issue_type"] == "orphaned_rule"
        assert d["policy_id"] is None
        json.dumps(d)

    def test_frozen(self):
        issue = EquivalenceIssue(
            issue_id=new_id(),
            issue_type=EquivalenceIssueType.conflict,
            policy_id="POL-001", rule_id="GOV-R001",
            description="Conflict.", severity="high", detected_at=NOW,
        )
        with pytest.raises((AttributeError, TypeError)):
            issue.severity = "low"  # type: ignore[misc]


class TestEquivalenceValidationRecord:
    def test_construction(self):
        record = EquivalenceValidationRecord(
            validation_id=new_id(),
            status=ValidationStatus.pass_,
            policy_ids=("POL-001",),
            rule_ids=("GOV-R001",),
            issues=(),
            run_by="analyst",
            run_at=NOW,
            covered_pairs=1,
            total_policies=1,
            total_rules=1,
        )
        assert record.status == ValidationStatus.pass_

    def test_to_dict(self):
        record = EquivalenceValidationRecord(
            validation_id=new_id(),
            status=ValidationStatus.fail,
            policy_ids=("POL-001",),
            rule_ids=(),
            issues=(),
            run_by="analyst",
            run_at=NOW,
            covered_pairs=0,
            total_policies=1,
            total_rules=0,
        )
        d = record.to_dict()
        assert d["status"] == "fail"
        assert isinstance(d["policy_ids"], list)
        assert isinstance(d["issues"], list)
        json.dumps(d)


# ---------------------------------------------------------------------------
# Checker tests
# ---------------------------------------------------------------------------


class TestPolicyRuleEquivalenceChecker:
    def test_all_covered_returns_pass(self):
        result = CHECKER.validate(
            policy_ids=["POL-001", "POL-002"],
            rule_ids=["GOV-R001", "GOV-R002"],
            links=[("POL-001", "GOV-R001"), ("POL-002", "GOV-R002")],
            run_by="analyst",
        )
        assert result.status == ValidationStatus.pass_
        assert len(result.issues) == 0
        assert result.covered_pairs == 2

    def test_orphaned_policy_returns_fail(self):
        result = CHECKER.validate(
            policy_ids=["POL-001", "POL-002"],
            rule_ids=["GOV-R001"],
            links=[("POL-001", "GOV-R001")],
            run_by="analyst",
        )
        assert result.status == ValidationStatus.fail
        orphans = [i for i in result.issues if i.issue_type == EquivalenceIssueType.orphaned_policy]
        assert len(orphans) == 1
        assert orphans[0].policy_id == "POL-002"

    def test_orphaned_rule_returns_fail(self):
        result = CHECKER.validate(
            policy_ids=["POL-001"],
            rule_ids=["GOV-R001", "GOV-R002"],
            links=[("POL-001", "GOV-R001")],
            run_by="analyst",
        )
        assert result.status == ValidationStatus.fail
        orphans = [i for i in result.issues if i.issue_type == EquivalenceIssueType.orphaned_rule]
        assert len(orphans) == 1
        assert orphans[0].rule_id == "GOV-R002"

    def test_both_orphaned_returns_fail(self):
        result = CHECKER.validate(
            policy_ids=["POL-001", "POL-002"],
            rule_ids=["GOV-R001", "GOV-R002"],
            links=[("POL-001", "GOV-R001")],
            run_by="analyst",
        )
        assert result.status == ValidationStatus.fail
        assert len(result.issues) == 2  # POL-002 orphaned, GOV-R002 orphaned

    def test_declared_conflict_returns_conflict_status(self):
        result = CHECKER.validate(
            policy_ids=["POL-001", "POL-002"],
            rule_ids=["GOV-R001", "GOV-R002"],
            links=[("POL-001", "GOV-R001"), ("POL-002", "GOV-R002")],
            run_by="analyst",
            conflict_pairs=[("POL-001", "GOV-R001", "POL-002", "GOV-R002")],
        )
        assert result.status == ValidationStatus.conflict
        conflicts = [i for i in result.issues if i.issue_type == EquivalenceIssueType.conflict]
        assert len(conflicts) == 1

    def test_empty_inputs_returns_pass(self):
        result = CHECKER.validate(
            policy_ids=[],
            rule_ids=[],
            links=[],
            run_by="analyst",
        )
        assert result.status == ValidationStatus.pass_
        assert result.covered_pairs == 0
        assert len(result.issues) == 0

    def test_link_not_in_scope_is_ignored(self):
        # Link references policy/rule outside the provided scope
        result = CHECKER.validate(
            policy_ids=["POL-001"],
            rule_ids=["GOV-R001"],
            links=[("POL-999", "GOV-R999")],  # out of scope
            run_by="analyst",
        )
        # Both POL-001 and GOV-R001 are orphaned
        assert result.status == ValidationStatus.fail
        assert result.covered_pairs == 0

    def test_covered_pairs_count(self):
        result = CHECKER.validate(
            policy_ids=["POL-001", "POL-002"],
            rule_ids=["GOV-R001", "GOV-R002", "GOV-R003"],
            links=[
                ("POL-001", "GOV-R001"),
                ("POL-001", "GOV-R002"),
                ("POL-002", "GOV-R003"),
            ],
            run_by="analyst",
        )
        assert result.covered_pairs == 3
        assert result.total_policies == 2
        assert result.total_rules == 3

    def test_result_json_serialisable(self):
        result = CHECKER.validate(
            policy_ids=["POL-001"],
            rule_ids=["GOV-R001"],
            links=[("POL-001", "GOV-R001")],
            run_by="analyst",
        )
        json.dumps(result.to_dict())

    def test_result_with_notes(self):
        result = CHECKER.validate(
            policy_ids=["POL-001"],
            rule_ids=["GOV-R001"],
            links=[("POL-001", "GOV-R001")],
            run_by="analyst",
            notes="Quarterly equivalence check",
        )
        assert result.notes == "Quarterly equivalence check"
        assert result.to_dict()["notes"] == "Quarterly equivalence check"


# ---------------------------------------------------------------------------
# API endpoint test
# ---------------------------------------------------------------------------


class TestEquivalenceAPIEndpoint:
    def test_endpoint_registered_in_server(self):
        server_path = os.path.join(
            os.path.dirname(__file__), "..", "dashboard", "server.py"
        )
        assert os.path.exists(server_path)
        with open(server_path, encoding="utf-8") as f:
            content = f.read()
        assert "/api/policy/equivalence" in content, (
            "/api/policy/equivalence endpoint must be registered in server.py"
        )
