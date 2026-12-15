"""
Policy-Rule Equivalence Validation Schema — WQ-310.

Defines schema types for validating that governance rules faithfully
represent the policies they are derived from.

Design constraints:
    - All dataclasses are frozen (immutable after construction).
    - All types have to_dict() returning a plain dict safe for JSON serialisation.
    - No I/O in this module.
    - Validation is declarative — no auto-remediation.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class ValidationStatus(str, Enum):
    """
    Overall result of a policy-rule equivalence validation run.

    pending     — Validation has been requested but not yet run.
    pass_       — All rules are traceable to policies; no gaps or conflicts detected.
    fail        — One or more gaps or missing coverages detected.
    conflict    — One or more direct conflicts detected between rules and policies.
    """

    pending = "pending"
    pass_ = "pass"
    fail = "fail"
    conflict = "conflict"


class EquivalenceIssueType(str, Enum):
    """
    Type of equivalence issue detected.

    missing_coverage  — A policy exists with no rule covering it.
    conflict          — A rule directly conflicts with a policy requirement.
    orphaned_rule     — A rule exists with no traceable policy link.
    orphaned_policy   — A policy exists with no traceable rule link.
    """

    missing_coverage = "missing_coverage"
    conflict = "conflict"
    orphaned_rule = "orphaned_rule"
    orphaned_policy = "orphaned_policy"


@dataclass(frozen=True)
class EquivalenceIssue:
    """
    A single detected gap or conflict in policy-rule equivalence.

    Fields
    ------
    issue_id        : Unique identifier string (UUID4).
    issue_type      : EquivalenceIssueType.
    policy_id       : Policy identifier involved (None for orphaned rule).
    rule_id         : Rule identifier involved (None for orphaned policy).
    description     : Human-readable description of the issue.
    severity        : "low", "medium", or "high".
    detected_at     : ISO8601 UTC timestamp.
    """

    issue_id: str
    issue_type: EquivalenceIssueType
    policy_id: Optional[str]
    rule_id: Optional[str]
    description: str
    severity: str
    detected_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "issue_type": self.issue_type.value,
            "policy_id": self.policy_id,
            "rule_id": self.rule_id,
            "description": self.description,
            "severity": self.severity,
            "detected_at": self.detected_at,
        }


@dataclass(frozen=True)
class EquivalenceValidationRecord:
    """
    Result of a single policy-rule equivalence validation run.

    Fields
    ------
    validation_id   : Unique identifier string (UUID4).
    status          : Overall ValidationStatus.
    policy_ids      : Tuple of policy IDs included in this run.
    rule_ids        : Tuple of rule IDs included in this run.
    issues          : Tuple of EquivalenceIssue records detected.
    run_by          : actor_id of the person who triggered this validation.
    run_at          : ISO8601 UTC timestamp of when the run occurred.
    notes           : Optional free-text notes.
    covered_pairs   : Number of (policy_id, rule_id) pairs with active links.
    total_policies  : Total number of policies evaluated.
    total_rules     : Total number of rules evaluated.
    """

    validation_id: str
    status: ValidationStatus
    policy_ids: tuple
    rule_ids: tuple
    issues: tuple
    run_by: str
    run_at: str
    covered_pairs: int
    total_policies: int
    total_rules: int
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "validation_id": self.validation_id,
            "status": self.status.value,
            "policy_ids": list(self.policy_ids),
            "rule_ids": list(self.rule_ids),
            "issues": [i.to_dict() for i in self.issues],
            "run_by": self.run_by,
            "run_at": self.run_at,
            "covered_pairs": self.covered_pairs,
            "total_policies": self.total_policies,
            "total_rules": self.total_rules,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
