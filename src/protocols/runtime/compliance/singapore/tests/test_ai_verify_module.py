# coding: utf-8
"""
Tests for runtime/compliance/singapore/ai_verify_module.py -- WQ-UNI-3068.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.singapore.ai_verify_module import (
    submit_ai_verify_test,
    get_ai_verify_results,
    get_test_history,
    AIVerifyTestFailure,
    configure_ai_verify_control_writer,
    _emit_ai_verify_violation,
)
from src.protocols.runtime.compliance.singapore.schema import AIVerifyTestResult


class TestAIVerifySubmission:
    """Tests for AI Verify test submission."""

    def test_submit_all_passed_voluntary(self):
        """All categories pass in voluntary mode — no exception."""
        test = AIVerifyTestResult(
            test_id="entity-001-test-001",
            test_categories={
                "fairness": True,
                "explainability": True,
                "robustness": True,
                "transparency": True,
                "accountability": True,
            },
            test_date="2026-04-27T00:00:00Z",
            version="2.0",
        )
        submit_ai_verify_test(test, voluntary_mode=True)

        result = get_ai_verify_results("entity-001-test-001")
        assert result is not None
        assert result.test_id == "entity-001-test-001"
        assert all(result.test_categories.values())

    def test_submit_some_failed_voluntary(self):
        """Some categories fail in voluntary mode — advisory, no exception."""
        test = AIVerifyTestResult(
            test_id="entity-002-test-001",
            test_categories={
                "fairness": True,
                "explainability": False,
                "robustness": True,
                "transparency": False,
                "accountability": True,
            },
            test_date="2026-04-27T00:00:00Z",
            version="2.0",
        )
        submit_ai_verify_test(test, voluntary_mode=True)

    def test_submit_failed_voluntary_stored(self):
        """Failed tests in voluntary mode are still stored."""
        test = AIVerifyTestResult(
            test_id="entity-003-test-001",
            test_categories={
                "fairness": False,
                "explainability": False,
                "robustness": True,
                "transparency": True,
                "accountability": True,
            },
            test_date="2026-04-27T00:00:00Z",
            version="2.0",
        )
        submit_ai_verify_test(test, voluntary_mode=True)

        result = get_ai_verify_results("entity-003-test-001")
        assert result is not None
        assert result.test_categories["fairness"] is False

    def test_submit_failed_blocking_raises(self):
        """Any category fail in blocking mode raises AIVerifyTestFailure."""
        test = AIVerifyTestResult(
            test_id="entity-004-test-001",
            test_categories={
                "fairness": True,
                "explainability": True,
                "robustness": False,
                "transparency": True,
                "accountability": True,
            },
            test_date="2026-04-27T00:00:00Z",
            version="2.0",
        )
        with pytest.raises(AIVerifyTestFailure):
            submit_ai_verify_test(test, voluntary_mode=False)

    def test_submit_all_passed_blocking(self):
        """All categories pass in blocking mode — no exception."""
        test = AIVerifyTestResult(
            test_id="entity-005-test-001",
            test_categories={
                "fairness": True,
                "explainability": True,
                "robustness": True,
                "transparency": True,
                "accountability": True,
            },
            test_date="2026-04-27T00:00:00Z",
            version="2.0",
        )
        submit_ai_verify_test(test, voluntary_mode=False)


class TestAIVerifyQuery:
    """Tests for AI Verify query operations."""

    def test_get_ai_verify_results_not_found(self):
        """Returns None for unknown test ID."""
        result = get_ai_verify_results("nonexistent")
        assert result is None

    def test_get_test_history_empty(self):
        """Returns empty list for entity with no tests."""
        results = get_test_history("unknown-entity")
        assert results == []

    def test_get_test_history(self):
        """Returns test history sorted by date descending."""
        test1 = AIVerifyTestResult(
            test_id="entity-history-test-001",
            test_categories={"fairness": True, "explainability": True},
            test_date="2026-04-27T00:00:00Z",
            version="2.0",
        )
        test2 = AIVerifyTestResult(
            test_id="entity-history-test-002",
            test_categories={"fairness": False, "robustness": True},
            test_date="2026-04-26T00:00:00Z",
            version="2.0",
        )
        submit_ai_verify_test(test1)
        submit_ai_verify_test(test2)

        results = get_test_history("entity-history")
        assert len(results) >= 2
        # Newest first
        assert results[0].test_date >= results[-1].test_date


class TestAIVerifySchemaValidation:
    """Tests for AIVerifyTestResult schema validation."""

    def test_invalid_category_key_raises(self):
        """Invalid category key in test_categories raises ValueError."""
        with pytest.raises(ValueError, match="test_categories key"):
            AIVerifyTestResult(
                test_id="entity-valid-test",
                test_categories={"invalid_category": True},
                test_date="2026-04-27T00:00:00Z",
                version="2.0",
            )

    def test_empty_categories_raises(self):
        """Empty test_categories raises ValueError."""
        with pytest.raises(ValueError, match="test_categories must contain"):
            AIVerifyTestResult(
                test_id="entity-empty-test",
                test_categories={},
                test_date="2026-04-27T00:00:00Z",
                version="2.0",
            )


class TestAIVerifyControlViolationWriter:
    """Tests for ControlViolationWriter wiring."""

    def test_emit_violation_no_writer(self):
        """_emit_ai_verify_violation is no-op when no writer configured."""
        _emit_ai_verify_violation(
            test_id="test-001",
            entity_id="test-entity",
            violation_type="sg_ai_verify_test",
            detected_at="2026-04-27T00:00:00Z",
            blocked=False,
        )

    def test_emit_violation_with_writer(self):
        """_emit_ai_verify_violation writes violation when writer configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ai-001"

        import runtime.compliance.singapore.ai_verify_module as mod
        with patch.object(mod, "_ai_verify_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_ai_verify_violation(
                    test_id="test-cv-001",
                    entity_id="test-entity-ai-cv",
                    violation_type="sg_ai_verify_test",
                    detected_at="2026-04-27T12:00:00Z",
                    blocked=True,
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040e"
        assert record.violation_type == "sg_ai_verify_test"
        assert record.actor_id == "test-entity-ai-cv"
        assert record.blocked is True

    def test_emit_violation_not_blocked(self):
        """_emit_ai_verify_violation with blocked=False."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ai-002"

        import runtime.compliance.singapore.ai_verify_module as mod
        with patch.object(mod, "_ai_verify_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_ai_verify_violation(
                    test_id="test-cv-002",
                    entity_id="test-entity-ai-cv-2",
                    violation_type="sg_ai_verify_test",
                    detected_at="2026-04-27T12:00:00Z",
                    blocked=False,
                )

        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.blocked is False

    def test_configure_control_writer(self):
        """configure_ai_verify_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_ai_verify_control_writer(mock_writer)
        import runtime.compliance.singapore.ai_verify_module as mod
        assert mod._ai_verify_control_writer is mock_writer
