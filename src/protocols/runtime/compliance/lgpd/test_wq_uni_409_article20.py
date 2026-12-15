# coding: utf-8
"""
WQ-UNI-409 — Tests for LGPD Article 20 Right to Explanation Engine.

Tests verify:
  1. Violation emits when explanation is denied (explanation=None)
  2. Compliant path (explanation provided) does NOT emit violation
  3. None writer does not crash
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.lgpd.article_20_workflow import (
    Article20ExplanationEngine,
    Article20ExplanationRequest,
    Article20ExplanationResponse,
    Article20ExplanationError,
)


class MockControlWriter:
    """Minimal mock matching ControlViolationWriter interface."""

    def __init__(self):
        self.written = []

    def write(self, violation, trace_id, turn_number, sequence):
        self.written.append({
            "violation": violation,
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
        })


class TestArticle20ExplanationEngine(unittest.TestCase):
    """Tests for Article20ExplanationEngine."""

    def test_violation_emits_when_explanation_is_none(self):
        """When explanation=None, a control violation must be emitted."""
        writer = MockControlWriter()
        engine = Article20ExplanationEngine(control_writer=writer)

        response = engine.request_explanation(
            request_id="req-001",
            data_subject_id="ds-001",
            system_id="sys-ai-001",
            request_payload={"query": "how was my data processed"},
            trace_id="trace-001",
            explanation=None,
        )

        # Violation path
        self.assertFalse(response.provided)
        self.assertIsNone(response.explanation)
        self.assertIsNotNone(response.denied_reason)

        # Violation was written
        self.assertEqual(len(writer.written), 1)
        record = writer.written[0]["violation"]
        self.assertEqual(record.control_id, "UCL-019")
        self.assertEqual(record.rule_id, "lgpd-art20-explanation-denied")
        self.assertEqual(record.violation_type, "lgpd_art20_explanation_violation")

    def test_compliant_path_does_not_emit_violation(self):
        """When explanation is provided, no control violation is emitted."""
        writer = MockControlWriter()
        engine = Article20ExplanationEngine(control_writer=writer)

        response = engine.request_explanation(
            request_id="req-002",
            data_subject_id="ds-002",
            system_id="sys-ai-002",
            request_payload={"query": "how was my data processed"},
            trace_id="trace-002",
            explanation="Your data was processed for fraud detection purposes.",
        )

        # Compliant path
        self.assertTrue(response.provided)
        self.assertIsNotNone(response.explanation)
        self.assertIsNone(response.denied_reason)

        # No violation written
        self.assertEqual(len(writer.written), 0)

    def test_none_writer_does_not_crash(self):
        """Engine must not raise when control_writer is None."""
        engine = Article20ExplanationEngine(control_writer=None)

        # Denial path — must not crash
        response = engine.request_explanation(
            request_id="req-003",
            data_subject_id="ds-003",
            system_id="sys-ai-003",
            request_payload={"query": "how was my data processed"},
            trace_id="trace-003",
            explanation=None,
        )
        self.assertFalse(response.provided)

        # Compliant path — must not crash
        response2 = engine.request_explanation(
            request_id="req-004",
            data_subject_id="ds-004",
            system_id="sys-ai-004",
            request_payload={"query": "how was my data processed"},
            trace_id="trace-004",
            explanation="Your data was processed for fraud detection purposes.",
        )
        self.assertTrue(response2.provided)

    def test_response_fields(self):
        """Response must carry all required fields correctly."""
        writer = MockControlWriter()
        engine = Article20ExplanationEngine(control_writer=writer)

        response = engine.request_explanation(
            request_id="req-005",
            data_subject_id="ds-005",
            system_id="sys-ai-005",
            request_payload={"query": "how was my data processed"},
            trace_id="trace-005",
            explanation="Your data was processed for fraud detection purposes.",
        )

        self.assertEqual(response.request_id, "req-005")
        self.assertEqual(response.data_subject_id, "ds-005")
        self.assertEqual(response.system_id, "sys-ai-005")
        self.assertEqual(response.trace_id, "trace-005")
        self.assertTrue(response.provided)
        self.assertIsNotNone(response.responded_at)

    def test_request_and_response_to_dict_serialization(self):
        """WQ-ATTEST-15: Request + Response to_dict() serialize their fields."""
        writer = MockControlWriter()
        engine = Article20ExplanationEngine(control_writer=writer)
        response = engine.request_explanation(
            request_id="req-dict", data_subject_id="ds-dict", system_id="sys-ai-dict",
            request_payload={"query": "explain"}, trace_id="trace-dict",
            explanation="Decision was based on policy X.",
        )
        rd = response.to_dict()
        self.assertEqual(rd["request_id"], "req-dict")
        self.assertEqual(rd["data_subject_id"], "ds-dict")
        self.assertTrue(rd["provided"])
        # Request object to_dict
        req = Article20ExplanationRequest(
            request_id="req-dict", data_subject_id="ds-dict", system_id="sys-ai-dict",
            request_payload={"query": "explain"}, trace_id="trace-dict",
            submitted_at="2026-06-15T00:00:00+00:00",
        )
        qd = req.to_dict()
        self.assertEqual(qd["request_id"], "req-dict")
        self.assertEqual(qd["data_subject_id"], "ds-dict")


if __name__ == "__main__":
    unittest.main()
