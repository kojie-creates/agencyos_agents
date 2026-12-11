"""WQ-298: Data Governance — Classification, Lineage & Usage Enforcement tests.

Validates:
- DataClassification enum has exactly four values
- ClassifiedInput does not store raw data (only input_ref)
- ClassifiedInput serialization round-trip
- DataLineageRecord carries classification forward
- DataLineageRecord serialization round-trip
- USAGE_POLICIES has entries for all four classifications
- validate_usage returns empty list for compliant usage
- validate_usage flags disallowed contexts per classification
- validate_usage flags unauthorized (not in allowed_contexts) contexts
- validate_usage never raises
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.governance.data_classification import (
    ClassifiedInput,
    DataClassification,
    make_classified_input,
)
from src.protocols.runtime.governance.data_lineage import DataLineageRecord
from src.protocols.runtime.governance.usage_policy import USAGE_POLICIES, validate_usage


# ---------------------------------------------------------------------------
# DataClassification enum
# ---------------------------------------------------------------------------

class TestDataClassificationEnum:
    def test_has_exactly_four_values(self):
        assert len(DataClassification) == 4

    def test_expected_values(self):
        values = {c.value for c in DataClassification}
        assert values == {"public", "internal", "sensitive", "regulated"}

    def test_is_str_enum(self):
        for c in DataClassification:
            assert isinstance(c, str)


# ---------------------------------------------------------------------------
# ClassifiedInput
# ---------------------------------------------------------------------------

class TestClassifiedInput:
    def test_stores_input_ref_not_raw_value(self):
        ci = make_classified_input(
            input_ref="input-001",
            classification=DataClassification.SENSITIVE,
            source="user_submission",
            classified_by="classifier-system",
        )
        # input_ref is an identifier
        assert ci.input_ref == "input-001"
        # ClassifiedInput has no field called 'value' or 'raw'
        assert not hasattr(ci, "value")
        assert not hasattr(ci, "raw")
        assert not hasattr(ci, "raw_value")

    def test_classification_stored(self):
        ci = make_classified_input(
            input_ref="ref-002",
            classification=DataClassification.REGULATED,
            source="external_feed",
            classified_by="system",
        )
        assert ci.classification == DataClassification.REGULATED

    def test_to_dict_has_required_keys(self):
        ci = make_classified_input(
            input_ref="ref-003",
            classification=DataClassification.PUBLIC,
            source="internal_api",
            classified_by="admin",
        )
        d = ci.to_dict()
        for key in ["input_ref", "classification", "source", "classified_by", "classified_at"]:
            assert key in d

    def test_from_dict_round_trip(self):
        ci = make_classified_input(
            input_ref="ref-004",
            classification=DataClassification.INTERNAL,
            source="internal_api",
            classified_by="admin",
            classified_at="2026-04-12T00:00:00+00:00",
        )
        d = ci.to_dict()
        ci2 = ClassifiedInput.from_dict(d)
        assert ci2.input_ref == ci.input_ref
        assert ci2.classification == ci.classification
        assert ci2.source == ci.source

    def test_is_frozen(self):
        ci = make_classified_input(
            input_ref="ref-005",
            classification=DataClassification.PUBLIC,
            source="api",
            classified_by="system",
        )
        with pytest.raises((AttributeError, TypeError)):
            ci.input_ref = "modified"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# DataLineageRecord
# ---------------------------------------------------------------------------

class TestDataLineageRecord:
    def _make_lineage(self, classification=DataClassification.INTERNAL, usage_context="internal_workflow"):
        return DataLineageRecord(
            input_ref="ref-001",
            source="user_submission",
            usage_context=usage_context,
            classification=classification,
            transformations=["normalize", "redact_pii"],
        )

    def test_carries_classification_forward(self):
        r = self._make_lineage(classification=DataClassification.REGULATED)
        assert r.classification == DataClassification.REGULATED

    def test_has_lineage_id(self):
        r = self._make_lineage()
        assert r.lineage_id.startswith("lin_")

    def test_to_dict_has_required_keys(self):
        r = self._make_lineage()
        d = r.to_dict()
        for key in ["lineage_id", "input_ref", "source", "transformations",
                    "usage_context", "consumed_at", "classification"]:
            assert key in d

    def test_from_dict_round_trip(self):
        r = self._make_lineage()
        d = r.to_dict()
        r2 = DataLineageRecord.from_dict(d)
        assert r2.lineage_id == r.lineage_id
        assert r2.classification == r.classification
        assert r2.transformations == r.transformations

    def test_transformations_preserved(self):
        r = self._make_lineage()
        assert "normalize" in r.transformations
        assert "redact_pii" in r.transformations


# ---------------------------------------------------------------------------
# USAGE_POLICIES
# ---------------------------------------------------------------------------

class TestUsagePolicies:
    def test_all_four_classifications_have_policies(self):
        for cls in DataClassification:
            assert cls in USAGE_POLICIES, f"Missing policy for {cls.value}"

    def test_public_allows_wildcard(self):
        policy = USAGE_POLICIES[DataClassification.PUBLIC]
        assert "*" in policy["allowed_contexts"]

    def test_regulated_disallows_external_export(self):
        policy = USAGE_POLICIES[DataClassification.REGULATED]
        assert "external_export" in policy["disallowed_contexts"]

    def test_sensitive_disallows_dashboard(self):
        policy = USAGE_POLICIES[DataClassification.SENSITIVE]
        assert "dashboard" in policy["disallowed_contexts"]


# ---------------------------------------------------------------------------
# validate_usage
# ---------------------------------------------------------------------------

class TestValidateUsage:
    def _lineage(self, classification, usage_context, transformations=None):
        return DataLineageRecord(
            input_ref="test-ref",
            source="test",
            usage_context=usage_context,
            classification=classification,
            transformations=transformations or [],
        )

    def test_public_any_context_is_compliant(self):
        r = self._lineage(DataClassification.PUBLIC, "any_context")
        assert validate_usage(r) == []

    def test_internal_internal_workflow_is_compliant(self):
        r = self._lineage(DataClassification.INTERNAL, "internal_workflow")
        assert validate_usage(r) == []

    def test_internal_external_export_is_violation(self):
        r = self._lineage(DataClassification.INTERNAL, "external_export")
        violations = validate_usage(r)
        assert len(violations) >= 1
        assert any("external_export" in v for v in violations)

    def test_sensitive_dashboard_is_violation(self):
        r = self._lineage(DataClassification.SENSITIVE, "dashboard")
        violations = validate_usage(r)
        assert any("dashboard" in v for v in violations)

    def test_sensitive_logging_is_violation(self):
        r = self._lineage(DataClassification.SENSITIVE, "logging")
        violations = validate_usage(r)
        assert any("logging" in v for v in violations)

    def test_sensitive_restricted_workflow_is_compliant(self):
        r = self._lineage(DataClassification.SENSITIVE, "restricted_workflow")
        assert validate_usage(r) == []

    def test_regulated_audit_export_is_violation(self):
        r = self._lineage(DataClassification.REGULATED, "audit_export")
        violations = validate_usage(r)
        assert any("audit_export" in v for v in violations)

    def test_regulated_regulated_workflow_is_compliant(self):
        r = self._lineage(DataClassification.REGULATED, "regulated_workflow")
        assert validate_usage(r) == []

    def test_validate_usage_never_raises(self):
        """validate_usage must never raise regardless of input state."""
        r = self._lineage(DataClassification.INTERNAL, "unknown_context")
        try:
            validate_usage(r)
        except Exception as e:
            pytest.fail(f"validate_usage raised unexpectedly: {e}")

    def test_violations_are_strings(self):
        r = self._lineage(DataClassification.REGULATED, "logging")
        violations = validate_usage(r)
        assert all(isinstance(v, str) for v in violations)

    def test_custom_policy_map_respected(self):
        """validate_usage must use the provided policy map, not the global one."""
        custom_policies = {
            DataClassification.PUBLIC: {
                "allowed_contexts": ["only_this"],
                "disallowed_contexts": ["forbidden"],
            }
        }
        r = self._lineage(DataClassification.PUBLIC, "forbidden")
        violations = validate_usage(r, policies=custom_policies)
        assert any("forbidden" in v for v in violations)
