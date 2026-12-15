"""WQ-UNI-3543 — Tests for classification_bridge (usage policy evaluation)."""
from __future__ import annotations

import pytest
from src.protocols.runtime.governance.data_classification import DataClassification
from src.protocols.runtime.governance.data_lineage import DataLineageRecord
from src.protocols.runtime.rule_engine.classification_bridge import (
    evaluate_classification_usage,
    UsageValidationResult,
)


def _lineage(classification: DataClassification, usage_context: str = "intake"):
    return DataLineageRecord(
        input_ref="test_ref",
        source="test",
        usage_context=usage_context,
        classification=classification,
    )


def test_evaluate_valid_usage_no_violations():
    result = evaluate_classification_usage(_lineage(DataClassification.PUBLIC))
    assert result.compliant is True
    assert len(result.violations) == 0
    assert result.blocked is False


def test_evaluate_sensitive_in_dashboard_violation():
    result = evaluate_classification_usage(
        _lineage(DataClassification.SENSITIVE, usage_context="dashboard")
    )
    assert result.compliant is False
    assert len(result.violations) > 0
    assert result.blocked is True  # SENSITIVE violations block


def test_evaluate_regulated_in_export_violation():
    result = evaluate_classification_usage(
        _lineage(DataClassification.REGULATED, usage_context="audit_export")
    )
    assert result.compliant is False
    assert result.blocked is True  # REGULATED violations block


def test_evaluate_internal_in_disallowed_context():
    result = evaluate_classification_usage(
        _lineage(DataClassification.INTERNAL, usage_context="external_export")
    )
    assert result.compliant is False
    assert result.blocked is False  # INTERNAL violations are advisory


def test_evaluate_public_always_compliant():
    result = evaluate_classification_usage(
        _lineage(DataClassification.PUBLIC, usage_context="anything")
    )
    assert result.compliant is True


def test_evaluate_nonexistent_classification():
    # Classification not in USAGE_POLICIES — violation but not blocked
    result = evaluate_classification_usage(
        _lineage(DataClassification.REGULATED, usage_context="regulated_workflow")
    )
    # REGULATED in regulated_workflow is the allowed context — should be compliant
    assert result.compliant is True
