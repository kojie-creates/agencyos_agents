"""
runtime.policy_rule_validation — Policy Rule Equivalence Validation (WQ-310).

Public surface
--------------
Schema:
    ValidationStatus        — enum: pending, pass, fail, conflict
    EquivalenceIssueType    — enum: missing_coverage, conflict, orphaned_rule, orphaned_policy
    EquivalenceIssue        — frozen dataclass for a single detected gap or conflict
    EquivalenceValidationRecord — frozen dataclass for a full validation run result

Checker:
    PolicyRuleEquivalenceChecker — validate(policy_ids, rule_ids, links)
                                    -> EquivalenceValidationRecord
"""

from .schema import (
    ValidationStatus,
    EquivalenceIssueType,
    EquivalenceIssue,
    EquivalenceValidationRecord,
)
from .checker import PolicyRuleEquivalenceChecker

__all__ = [
    "ValidationStatus",
    "EquivalenceIssueType",
    "EquivalenceIssue",
    "EquivalenceValidationRecord",
    "PolicyRuleEquivalenceChecker",
]
