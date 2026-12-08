"""
Policy-Rule Equivalence Checker — WQ-310.

Compares a set of policy IDs against a set of rule IDs using declared
policy-to-rule links, detecting:
  - orphaned policies (no rule link)
  - orphaned rules (no policy link)
  - missing coverage (policy with partial or no coverage)
  - conflicts (placeholder; conflicts are flagged when the same rule_id
    appears under two mutually exclusive policies — caller must mark
    them as conflicting when adding links)

Design constraints:
    - Declarative only — no auto-remediation.
    - No I/O in this module.
    - Caller provides policy_ids, rule_ids, and a list of (policy_id, rule_id) pairs
      representing the declared links.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Sequence, Set, Tuple

from .schema import (
    EquivalenceIssue,
    EquivalenceIssueType,
    EquivalenceValidationRecord,
    ValidationStatus,
    new_id,
    now_iso,
)


class PolicyRuleEquivalenceChecker:
    """
    Validates that governance rules faithfully cover the policies they derive from.

    Usage
    -----
    checker = PolicyRuleEquivalenceChecker()
    result = checker.validate(
        policy_ids=["POL-001", "POL-002"],
        rule_ids=["GOV-R001", "GOV-R002"],
        links=[("POL-001", "GOV-R001")],  # (policy_id, rule_id) pairs
        run_by="compliance-analyst",
    )

    The result is an EquivalenceValidationRecord describing the coverage
    and any detected issues.
    """

    def validate(
        self,
        policy_ids: Sequence[str],
        rule_ids: Sequence[str],
        links: Sequence[Tuple[str, str]],
        run_by: str,
        conflict_pairs: Optional[Sequence[Tuple[str, str, str, str]]] = None,
        notes: Optional[str] = None,
    ) -> EquivalenceValidationRecord:
        """
        Run a policy-rule equivalence check.

        Args:
            policy_ids      : All policy IDs in scope for this validation.
            rule_ids        : All rule IDs in scope for this validation.
            links           : Sequence of (policy_id, rule_id) pairs declaring
                              that the rule covers the policy.
            run_by          : actor_id of the person triggering validation.
            conflict_pairs  : Optional sequence of (policy_id_a, rule_id_a,
                              policy_id_b, rule_id_b) tuples declaring known
                              conflicts between rule/policy combinations.
            notes           : Optional free-text notes for the validation record.

        Returns:
            EquivalenceValidationRecord with detected issues and overall status.
        """
        now = now_iso()
        policy_set: Set[str] = set(policy_ids)
        rule_set: Set[str] = set(rule_ids)

        # Build coverage maps
        policies_covered: Set[str] = set()
        rules_covered: Set[str] = set()
        covered_pairs: Set[Tuple[str, str]] = set()

        for policy_id, rule_id in links:
            if policy_id in policy_set and rule_id in rule_set:
                policies_covered.add(policy_id)
                rules_covered.add(rule_id)
                covered_pairs.add((policy_id, rule_id))

        issues: List[EquivalenceIssue] = []

        # Detect orphaned policies
        for policy_id in policy_set:
            if policy_id not in policies_covered:
                issues.append(EquivalenceIssue(
                    issue_id=new_id(),
                    issue_type=EquivalenceIssueType.orphaned_policy,
                    policy_id=policy_id,
                    rule_id=None,
                    description=f"Policy '{policy_id}' has no linked governance rule.",
                    severity="high",
                    detected_at=now,
                ))

        # Detect orphaned rules
        for rule_id in rule_set:
            if rule_id not in rules_covered:
                issues.append(EquivalenceIssue(
                    issue_id=new_id(),
                    issue_type=EquivalenceIssueType.orphaned_rule,
                    policy_id=None,
                    rule_id=rule_id,
                    description=f"Rule '{rule_id}' is not linked to any policy.",
                    severity="medium",
                    detected_at=now,
                ))

        # Detect missing coverage (policies covered by fewer rules than expected
        # is computed as policies in policy_set that link to zero rule_ids)
        # Already captured by orphaned_policy above.

        # Detect declared conflicts
        conflict_issues: List[EquivalenceIssue] = []
        if conflict_pairs:
            for policy_a, rule_a, policy_b, rule_b in conflict_pairs:
                if (policy_a, rule_a) in covered_pairs and (policy_b, rule_b) in covered_pairs:
                    conflict_issues.append(EquivalenceIssue(
                        issue_id=new_id(),
                        issue_type=EquivalenceIssueType.conflict,
                        policy_id=f"{policy_a}/{policy_b}",
                        rule_id=f"{rule_a}/{rule_b}",
                        description=(
                            f"Conflict: policy '{policy_a}' (rule '{rule_a}') "
                            f"conflicts with policy '{policy_b}' (rule '{rule_b}')."
                        ),
                        severity="high",
                        detected_at=now,
                    ))

        all_issues = issues + conflict_issues

        # Determine overall status
        if conflict_issues:
            status = ValidationStatus.conflict
        elif any(i.issue_type in (
            EquivalenceIssueType.orphaned_policy,
            EquivalenceIssueType.orphaned_rule,
            EquivalenceIssueType.missing_coverage,
        ) for i in all_issues):
            status = ValidationStatus.fail
        else:
            status = ValidationStatus.pass_

        return EquivalenceValidationRecord(
            validation_id=new_id(),
            status=status,
            policy_ids=tuple(policy_ids),
            rule_ids=tuple(rule_ids),
            issues=tuple(all_issues),
            run_by=run_by,
            run_at=now,
            covered_pairs=len(covered_pairs),
            total_policies=len(policy_set),
            total_rules=len(rule_set),
            notes=notes,
        )
