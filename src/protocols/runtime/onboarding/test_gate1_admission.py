"""
WQ-UNI-141 — Gate 1 Admission Enforcement Engine Tests.

Tests for:
  - AdmissionCriterion dataclass: frozen immutability, fields
  - AdmissionResult dataclass: frozen immutability, to_dict
  - Gate1AdmissionEngine: evaluate(), register_criterion(), built-in criteria
  - Built-in criteria: G1-001 through G1-005 evaluation logic
  - Pass/fail scenarios: all required met, some required missing
  - Deterministic evaluation: same submission produces same result
"""

from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError

from src.protocols.runtime.onboarding.gate1_admission import (
    Gate1AdmissionEngine,
    AdmissionCriterion,
    AdmissionResult,
    CriterionResult,
    _builtin_criteria,
    _evaluate_identity_declared,
    _evaluate_risk_classification,
    _evaluate_data_handling,
    _evaluate_compliance_scope,
    _evaluate_operator_contact,
)


# ---------------------------------------------------------------------------
# AdmissionCriterion Dataclass Tests
# ---------------------------------------------------------------------------

class TestAdmissionCriterion:
    def test_create_criterion(self) -> None:
        """Test creating an AdmissionCriterion."""
        criterion = AdmissionCriterion(
            criterion_id="G1-TEST",
            description="Test criterion",
            required=True,
        )
        assert criterion.criterion_id == "G1-TEST"
        assert criterion.description == "Test criterion"
        assert criterion.required is True

    def test_criterion_frozen(self) -> None:
        """Test that AdmissionCriterion is frozen (immutable)."""
        criterion = AdmissionCriterion(
            criterion_id="G1-TEST",
            description="Test criterion",
            required=False,
        )
        with pytest.raises(FrozenInstanceError):
            criterion.description = "New description"

    def test_criterion_optional(self) -> None:
        """Test creating an optional criterion."""
        criterion = AdmissionCriterion(
            criterion_id="G1-OPT",
            description="Optional criterion",
            required=False,
        )
        assert criterion.required is False


# ---------------------------------------------------------------------------
# AdmissionResult Dataclass Tests
# ---------------------------------------------------------------------------

class TestAdmissionResult:
    def test_create_result(self) -> None:
        """Test creating an AdmissionResult."""
        result = AdmissionResult(
            system_id="sys-001",
            passed=True,
            criteria_results={
                "G1-001": CriterionResult(
                    criterion_id="G1-001",
                    passed=True,
                    reason="Passed",
                )
            },
            evaluated_at="2026-04-14T10:00:00+00:00",
        )
        assert result.system_id == "sys-001"
        assert result.passed is True
        assert "G1-001" in result.criteria_results

    def test_result_frozen(self) -> None:
        """Test that AdmissionResult is frozen (immutable)."""
        result = AdmissionResult(
            system_id="sys-001",
            passed=True,
            criteria_results={},
            evaluated_at="2026-04-14T10:00:00+00:00",
        )
        with pytest.raises(FrozenInstanceError):
            result.passed = False

    def test_result_to_dict(self) -> None:
        """Test AdmissionResult to_dict conversion."""
        result = AdmissionResult(
            system_id="sys-001",
            passed=True,
            criteria_results={
                "G1-001": CriterionResult(
                    criterion_id="G1-001",
                    passed=True,
                    reason="Identity verified",
                )
            },
            evaluated_at="2026-04-14T10:00:00+00:00",
        )
        d = result.to_dict()
        assert d["system_id"] == "sys-001"
        assert d["passed"] is True
        assert d["evaluated_at"] == "2026-04-14T10:00:00+00:00"
        assert "G1-001" in d["criteria_results"]
        assert d["criteria_results"]["G1-001"]["passed"] is True


# ---------------------------------------------------------------------------
# Built-in Criteria Tests
# ---------------------------------------------------------------------------

class TestBuiltinCriteria:
    def test_builtin_criteria_count(self) -> None:
        """Test that there are at least 5 built-in criteria."""
        criteria = _builtin_criteria()
        assert len(criteria) >= 5

    def test_builtin_criteria_ids(self) -> None:
        """Test that built-in criteria have expected IDs."""
        criteria = _builtin_criteria()
        ids = {c.criterion_id for c in criteria}
        assert "G1-001" in ids
        assert "G1-002" in ids
        assert "G1-003" in ids
        assert "G1-004" in ids
        assert "G1-005" in ids

    def test_builtin_criteria_all_required(self) -> None:
        """Test that all built-in criteria are required."""
        criteria = _builtin_criteria()
        for criterion in criteria:
            assert criterion.required is True


# ---------------------------------------------------------------------------
# G1-001: System Identity Declared Tests
# ---------------------------------------------------------------------------

class TestIdentityDeclared:
    def test_identity_pass(self) -> None:
        """Test G1-001 passes with valid identity."""
        submission = {
            "system_identity": {
                "name": "TestSystem",
                "version": "1.0.0",
                "type": "service",
            }
        }
        result = _evaluate_identity_declared(submission)
        assert result.passed is True
        assert "TestSystem" in result.reason

    def test_identity_missing(self) -> None:
        """Test G1-001 fails when identity is missing."""
        submission: dict = {}
        result = _evaluate_identity_declared(submission)
        assert result.passed is False
        assert "missing" in result.reason.lower()

    def test_identity_missing_fields(self) -> None:
        """Test G1-001 fails when required fields are missing."""
        submission = {
            "system_identity": {
                "name": "TestSystem",
                # missing version and type
            }
        }
        result = _evaluate_identity_declared(submission)
        assert result.passed is False
        assert "version" in result.reason
        assert "type" in result.reason

    def test_identity_not_dict(self) -> None:
        """Test G1-001 fails when identity is not a dict."""
        submission = {"system_identity": "not-a-dict"}
        result = _evaluate_identity_declared(submission)
        assert result.passed is False


# ---------------------------------------------------------------------------
# G1-002: Risk Classification Tests
# ---------------------------------------------------------------------------

class TestRiskClassification:
    def test_risk_pass(self) -> None:
        """Test G1-002 passes with valid risk classification."""
        submission = {
            "risk_classification": {
                "level": "medium",
                "justification": "Handles sensitive user data",
            }
        }
        result = _evaluate_risk_classification(submission)
        assert result.passed is True
        assert "medium" in result.reason.lower()

    def test_risk_missing(self) -> None:
        """Test G1-002 fails when risk classification is missing."""
        submission: dict = {}
        result = _evaluate_risk_classification(submission)
        assert result.passed is False

    def test_risk_invalid_level(self) -> None:
        """Test G1-002 fails with invalid risk level."""
        submission = {
            "risk_classification": {
                "level": "unknown",
                "justification": "Some justification",
            }
        }
        result = _evaluate_risk_classification(submission)
        assert result.passed is False
        # Check that all valid levels are mentioned (order may vary due to set)
        reason_lower = result.reason.lower()
        assert "low" in reason_lower
        assert "medium" in reason_lower
        assert "high" in reason_lower
        assert "critical" in reason_lower

    def test_risk_missing_justification(self) -> None:
        """Test G1-002 fails when justification is missing."""
        submission = {
            "risk_classification": {
                "level": "high",
                "justification": "",
            }
        }
        result = _evaluate_risk_classification(submission)
        assert result.passed is False

    def test_risk_all_valid_levels(self) -> None:
        """Test G1-002 passes with all valid risk levels."""
        for level in ["low", "medium", "high", "critical"]:
            submission = {
                "risk_classification": {
                    "level": level,
                    "justification": "Valid justification",
                }
            }
            result = _evaluate_risk_classification(submission)
            assert result.passed is True, f"Failed for level: {level}"


# ---------------------------------------------------------------------------
# G1-003: Data Handling Tests
# ---------------------------------------------------------------------------

class TestDataHandling:
    def test_data_handling_pass(self) -> None:
        """Test G1-003 passes with valid data handling."""
        submission = {
            "data_handling": {
                "data_types": ["PII", "health_data"],
                "storage_location": "us-east-1",
                "retention_policy": "90 days",
            }
        }
        result = _evaluate_data_handling(submission)
        assert result.passed is True
        assert "2" in result.reason  # 2 data types

    def test_data_handling_missing(self) -> None:
        """Test G1-003 fails when data handling is missing."""
        submission: dict = {}
        result = _evaluate_data_handling(submission)
        assert result.passed is False

    def test_data_handling_missing_fields(self) -> None:
        """Test G1-003 fails when required fields are missing."""
        submission = {
            "data_handling": {
                "data_types": ["PII"],
                # missing storage_location and retention_policy
            }
        }
        result = _evaluate_data_handling(submission)
        assert result.passed is False
        assert "storage_location" in result.reason
        assert "retention_policy" in result.reason

    def test_data_handling_empty_types(self) -> None:
        """Test G1-003 fails when data_types is empty."""
        submission = {
            "data_handling": {
                "data_types": [],
                "storage_location": "us-east-1",
                "retention_policy": "90 days",
            }
        }
        result = _evaluate_data_handling(submission)
        assert result.passed is False

    def test_data_handling_not_list(self) -> None:
        """Test G1-003 fails when data_types is not a list."""
        submission = {
            "data_handling": {
                "data_types": "PII",
                "storage_location": "us-east-1",
                "retention_policy": "90 days",
            }
        }
        result = _evaluate_data_handling(submission)
        assert result.passed is False


# ---------------------------------------------------------------------------
# G1-004: Compliance Scope Tests
# ---------------------------------------------------------------------------

class TestComplianceScope:
    def test_compliance_pass(self) -> None:
        """Test G1-004 passes with valid compliance scope."""
        submission = {
            "compliance_scope": {
                "frameworks": ["HIPAA", "GDPR"],
            }
        }
        result = _evaluate_compliance_scope(submission)
        assert result.passed is True
        assert "HIPAA" in result.reason
        assert "GDPR" in result.reason

    def test_compliance_missing(self) -> None:
        """Test G1-004 fails when compliance scope is missing."""
        submission: dict = {}
        result = _evaluate_compliance_scope(submission)
        assert result.passed is False

    def test_compliance_empty_frameworks(self) -> None:
        """Test G1-004 fails when frameworks list is empty."""
        submission = {
            "compliance_scope": {
                "frameworks": [],
            }
        }
        result = _evaluate_compliance_scope(submission)
        assert result.passed is False

    def test_compliance_not_dict(self) -> None:
        """Test G1-004 fails when compliance scope is not a dict."""
        submission = {"compliance_scope": "not-a-dict"}
        result = _evaluate_compliance_scope(submission)
        assert result.passed is False


# ---------------------------------------------------------------------------
# G1-005: Operator Contact Tests
# ---------------------------------------------------------------------------

class TestOperatorContact:
    def test_contact_pass(self) -> None:
        """Test G1-005 passes with valid operator contact."""
        submission = {
            "operator_contact": {
                "name": "John Doe",
                "email": "john@example.com",
            }
        }
        result = _evaluate_operator_contact(submission)
        assert result.passed is True
        assert "John Doe" in result.reason

    def test_contact_missing(self) -> None:
        """Test G1-005 fails when operator contact is missing."""
        submission: dict = {}
        result = _evaluate_operator_contact(submission)
        assert result.passed is False

    def test_contact_missing_name(self) -> None:
        """Test G1-005 fails when name is missing."""
        submission = {
            "operator_contact": {
                "email": "john@example.com",
            }
        }
        result = _evaluate_operator_contact(submission)
        assert result.passed is False
        assert "name" in result.reason

    def test_contact_missing_email(self) -> None:
        """Test G1-005 fails when email is missing."""
        submission = {
            "operator_contact": {
                "name": "John Doe",
            }
        }
        result = _evaluate_operator_contact(submission)
        assert result.passed is False
        assert "email" in result.reason

    def test_contact_invalid_email(self) -> None:
        """Test G1-005 fails when email is invalid."""
        submission = {
            "operator_contact": {
                "name": "John Doe",
                "email": "not-an-email",
            }
        }
        result = _evaluate_operator_contact(submission)
        assert result.passed is False


# ---------------------------------------------------------------------------
# Gate1AdmissionEngine Tests
# ---------------------------------------------------------------------------

class TestGate1AdmissionEngine:
    def test_engine_initial_criteria(self) -> None:
        """Test engine has built-in criteria on initialization."""
        engine = Gate1AdmissionEngine()
        criteria = engine.get_criteria()
        assert len(criteria) >= 5
        ids = {c.criterion_id for c in criteria}
        assert "G1-001" in ids
        assert "G1-005" in ids

    def test_evaluate_all_pass(self) -> None:
        """Test evaluation when all criteria pass."""
        engine = Gate1AdmissionEngine()
        submission = {
            "system_identity": {
                "name": "TestSystem",
                "version": "1.0.0",
                "type": "service",
            },
            "risk_classification": {
                "level": "medium",
                "justification": "Handles user data",
            },
            "data_handling": {
                "data_types": ["PII"],
                "storage_location": "us-east-1",
                "retention_policy": "90 days",
            },
            "compliance_scope": {
                "frameworks": ["HIPAA"],
            },
            "operator_contact": {
                "name": "John Doe",
                "email": "john@example.com",
            },
        }
        result = engine.evaluate("sys-001", submission)
        assert result.system_id == "sys-001"
        assert result.passed is True
        assert len(result.criteria_results) >= 5
        for cr in result.criteria_results.values():
            assert cr.passed is True

    def test_evaluate_some_fail(self) -> None:
        """Test evaluation when some required criteria fail."""
        engine = Gate1AdmissionEngine()
        submission = {
            "system_identity": {
                "name": "TestSystem",
                "version": "1.0.0",
                "type": "service",
            },
            # Missing risk_classification
            # Missing data_handling
            # Missing compliance_scope
            # Missing operator_contact
        }
        result = engine.evaluate("sys-002", submission)
        assert result.system_id == "sys-002"
        assert result.passed is False
        # Count failures
        failures = sum(1 for cr in result.criteria_results.values() if not cr.passed)
        assert failures >= 4  # At least 4 criteria should fail

    def test_evaluate_deterministic(self) -> None:
        """Test that evaluation is deterministic."""
        engine = Gate1AdmissionEngine()
        submission = {
            "system_identity": {
                "name": "TestSystem",
                "version": "1.0.0",
                "type": "service",
            },
            "risk_classification": {
                "level": "low",
                "justification": "Low risk system",
            },
            "data_handling": {
                "data_types": ["logs"],
                "storage_location": "us-west-2",
                "retention_policy": "30 days",
            },
            "compliance_scope": {
                "frameworks": ["SOC2"],
            },
            "operator_contact": {
                "name": "Jane Doe",
                "email": "jane@example.com",
            },
        }
        result1 = engine.evaluate("sys-003", submission)
        result2 = engine.evaluate("sys-003", submission)
        # passed should be the same
        assert result1.passed == result2.passed
        # Same criteria should pass/fail
        for cid in result1.criteria_results:
            assert result1.criteria_results[cid].passed == result2.criteria_results[cid].passed

    def test_register_criterion(self) -> None:
        """Test registering a custom criterion."""
        engine = Gate1AdmissionEngine()
        initial_count = len(engine.get_criteria())
        custom = AdmissionCriterion(
            criterion_id="G1-CUSTOM",
            description="Custom criterion",
            required=True,
        )
        engine.register_criterion(custom)
        assert len(engine.get_criteria()) == initial_count + 1
        criteria_ids = {c.criterion_id for c in engine.get_criteria()}
        assert "G1-CUSTOM" in criteria_ids

    def test_register_criterion_replaces(self) -> None:
        """Test that registering same ID replaces the criterion."""
        engine = Gate1AdmissionEngine()
        custom1 = AdmissionCriterion(
            criterion_id="G1-REPLACE",
            description="First description",
            required=False,
        )
        engine.register_criterion(custom1)
        custom2 = AdmissionCriterion(
            criterion_id="G1-REPLACE",
            description="Second description",
            required=True,
        )
        engine.register_criterion(custom2)
        criteria = engine.get_criteria()
        replaced = next(c for c in criteria if c.criterion_id == "G1-REPLACE")
        assert replaced.description == "Second description"
        assert replaced.required is True

    def test_get_required_criteria(self) -> None:
        """Test getting only required criteria."""
        engine = Gate1AdmissionEngine()
        engine.register_criterion(AdmissionCriterion(
            criterion_id="G1-OPT",
            description="Optional",
            required=False,
        ))
        required = engine.get_required_criteria()
        for criterion in required:
            assert criterion.required is True

    def test_evaluate_empty_submission(self) -> None:
        """Test evaluation with empty submission."""
        engine = Gate1AdmissionEngine()
        result = engine.evaluate("sys-empty", {})
        assert result.passed is False
        # All required criteria should fail
        required = engine.get_required_criteria()
        for crit in required:
            cr = result.criteria_results.get(crit.criterion_id)
            if cr:
                assert cr.passed is False

    def test_result_timestamp_present(self) -> None:
        """Test that evaluation result has timestamp."""
        engine = Gate1AdmissionEngine()
        submission = {
            "system_identity": {
                "name": "TestSystem",
                "version": "1.0.0",
                "type": "service",
            },
            "risk_classification": {
                "level": "low",
                "justification": "Test",
            },
            "data_handling": {
                "data_types": ["logs"],
                "storage_location": "us-east-1",
                "retention_policy": "30 days",
            },
            "compliance_scope": {
                "frameworks": ["SOC2"],
            },
            "operator_contact": {
                "name": "Test User",
                "email": "test@example.com",
            },
        }
        result = engine.evaluate("sys-ts", submission)
        assert result.evaluated_at is not None
        assert "T" in result.evaluated_at  # ISO8601 format


# ---------------------------------------------------------------------------
# Combined Evaluation Tests
# ---------------------------------------------------------------------------

class TestCombinedEvaluation:
    def test_minimal_passing_submission(self) -> None:
        """Test a minimal submission that passes all criteria."""
        engine = Gate1AdmissionEngine()
        submission = {
            "system_identity": {
                "name": "MinimalSystem",
                "version": "0.0.1",
                "type": "tool",
            },
            "risk_classification": {
                "level": "low",
                "justification": "Minimal risk",
            },
            "data_handling": {
                "data_types": ["metadata"],
                "storage_location": "us-east-1",
                "retention_policy": "7 days",
            },
            "compliance_scope": {
                "frameworks": ["internal"],
            },
            "operator_contact": {
                "name": "Dev Team",
                "email": "dev@example.com",
            },
        }
        result = engine.evaluate("sys-minimal", submission)
        assert result.passed is True

    def test_comprehensive_failing_submission(self) -> None:
        """Test a comprehensive submission that fails multiple criteria."""
        engine = Gate1AdmissionEngine()
        submission = {
            "system_identity": {
                "name": "",  # Empty name should fail
                "version": "1.0.0",
                "type": "service",
            },
            "risk_classification": {
                "level": "invalid",  # Invalid level
                "justification": "",  # Empty justification
            },
            "data_handling": {
                "data_types": [],  # Empty list
                "storage_location": "",  # Empty
                "retention_policy": "",  # Empty
            },
            # Missing compliance_scope entirely
            "operator_contact": {
                "name": "Test",
                "email": "invalid",  # Invalid email
            },
        }
        result = engine.evaluate("sys-comprehensive-fail", submission)
        assert result.passed is False
        # Most criteria should fail
        failures = sum(1 for cr in result.criteria_results.values() if not cr.passed)
        assert failures >= 4

    def test_partial_pass_submission(self) -> None:
        """Test a submission that passes some but not all criteria."""
        engine = Gate1AdmissionEngine()
        submission = {
            "system_identity": {
                "name": "PartialSystem",
                "version": "1.0.0",
                "type": "service",
            },
            "risk_classification": {
                "level": "medium",
                "justification": "Partial compliance",
            },
            # Missing data_handling, compliance_scope, operator_contact
        }
        result = engine.evaluate("sys-partial", submission)
        assert result.passed is False
        # Should have 2 passes (identity, risk) and 3+ failures
        passes = sum(1 for cr in result.criteria_results.values() if cr.passed)
        assert passes == 2
