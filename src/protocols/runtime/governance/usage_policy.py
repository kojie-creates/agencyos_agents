"""WQ-298: Data Usage Policies and Enforcement.

Defines per-classification usage policies (declarative) and
the validate_usage() function that flags disallowed usage.

Policies are advisory for MVP: violations are flagged and returned
but do not block execution unless the caller decides to enforce.
"""
from __future__ import annotations

from typing import Dict, List

from src.protocols.runtime.governance.data_classification import DataClassification
from src.protocols.runtime.governance.data_lineage import DataLineageRecord


# ---------------------------------------------------------------------------
# Usage policy definitions
# ---------------------------------------------------------------------------

UsagePolicyMap = Dict[str, object]

# Per-classification usage policies.
# "allowed_contexts" uses "*" as wildcard (any context allowed).
# "disallowed_contexts" is checked explicitly against lineage.usage_context.
USAGE_POLICIES: Dict[DataClassification, UsagePolicyMap] = {
    DataClassification.PUBLIC: {
        "allowed_contexts": ["*"],
        "disallowed_contexts": [],
    },
    DataClassification.INTERNAL: {
        "allowed_contexts": ["internal_workflow"],
        "disallowed_contexts": ["external_export"],
    },
    DataClassification.SENSITIVE: {
        "allowed_contexts": ["restricted_workflow"],
        "disallowed_contexts": ["external_export", "logging", "dashboard"],
    },
    DataClassification.REGULATED: {
        "allowed_contexts": ["regulated_workflow"],
        "disallowed_contexts": [
            "external_export",
            "logging",
            "dashboard",
            "audit_export",
        ],
    },
}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_usage(
    lineage: DataLineageRecord,
    policies: Dict[DataClassification, UsagePolicyMap] | None = None,
) -> List[str]:
    """Check whether a DataLineageRecord's usage_context violates its classification policy.

    Returns a list of violation strings. Empty list = compliant.

    Never raises — all error conditions return violations as strings.
    Validation is advisory: callers decide whether to block or surface.
    """
    if policies is None:
        policies = USAGE_POLICIES

    violations: List[str] = []

    policy = policies.get(lineage.classification)
    if policy is None:
        violations.append(
            f"VIOLATION: No usage policy defined for classification "
            f"'{lineage.classification.value}' (lineage_id={lineage.lineage_id})"
        )
        return violations

    disallowed: List[str] = policy.get("disallowed_contexts", [])
    if lineage.usage_context in disallowed:
        violations.append(
            f"VIOLATION: usage_context '{lineage.usage_context}' is disallowed "
            f"for '{lineage.classification.value}' data "
            f"(input_ref={lineage.input_ref}, lineage_id={lineage.lineage_id})"
        )

    allowed: List[str] = policy.get("allowed_contexts", [])
    # If allowed_contexts is not wildcard and usage_context not in allowed
    # and not already flagged as disallowed — flag as unauthorized context
    if "*" not in allowed and lineage.usage_context not in allowed:
        if lineage.usage_context not in disallowed:
            violations.append(
                f"VIOLATION: usage_context '{lineage.usage_context}' is not in "
                f"allowed contexts {allowed!r} for '{lineage.classification.value}' data "
                f"(input_ref={lineage.input_ref}, lineage_id={lineage.lineage_id})"
            )

    return violations
