"""
ControlViolationWriter wiring tests for GDPR Art 22 Engine — WQ-UNI-424.

Tests:
  - test_violation_path: gate verdict != PASSED -> writer.write() called
  - test_compliant_path: gate verdict == PASSED -> writer.write() not called
  - test_none_writer: writer=None -> no crash
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.gdpr.art22.engine import Art22Engine
from src.protocols.runtime.compliance.gdpr.art22.schema import GateVerdict


class TestArt22ControlViolationWriter:
    """WQ-UNI-424: Art22Engine control_violation_writer wiring."""

    def test_violation_path(self):
        """Gate verdict != PASSED -> writer.write() is called."""
        mock_writer = MagicMock()
        engine = Art22Engine(persist=False, control_writer=mock_writer)

        # Mock the gate to return a non-PASSED verdict
        from src.protocols.runtime.compliance.gdpr.art22.gate import GateVerdictResult
        mock_gate_result = GateVerdictResult(
            scope_determination={"in_scope": True},
            exception_results={},
            gate_verdict=GateVerdict.BLOCKED,
            human_review_submission=None,
            art5_legitimacy_basis_verified=True,
            reason="Gate blocked",
        )
        mock_gate = MagicMock()
        mock_gate.evaluate.return_value = mock_gate_result
        engine._gate = mock_gate

        result = engine.run_assessment(
            decision_id="dec-001",
            processing_activity_id="pa-001",
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        # writer.write() should have been called
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args[1]
        violation = call_kwargs["violation"]
        assert violation.control_id == "UCL-034"
        assert violation.violation_type == "gdpr_art22_automated_decision_violation"
        assert violation.actor_id == "dec-001"
        assert violation.blocked is True

    def test_compliant_path(self):
        """Gate verdict == PASSED -> writer.write() is not called."""
        mock_writer = MagicMock()
        engine = Art22Engine(persist=False, control_writer=mock_writer)

        # Mock the gate to return PASSED verdict
        from src.protocols.runtime.compliance.gdpr.art22.gate import GateVerdictResult
        mock_gate_result = GateVerdictResult(
            scope_determination={"in_scope": True},
            exception_results={},
            gate_verdict=GateVerdict.APPROVED,
            human_review_submission=None,
            art5_legitimacy_basis_verified=True,
            reason="Gate passed",
        )
        mock_gate = MagicMock()
        mock_gate.evaluate.return_value = mock_gate_result
        engine._gate = mock_gate

        result = engine.run_assessment(
            decision_id="dec-002",
            processing_activity_id="pa-001",
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        # writer.write() should NOT have been called
        mock_writer.write.assert_not_called()

    def test_none_writer(self):
        """writer=None -> no crash."""
        engine = Art22Engine(persist=False, control_writer=None)

        # Mock gate to return non-PASSED
        from src.protocols.runtime.compliance.gdpr.art22.gate import GateVerdictResult
        mock_gate_result = GateVerdictResult(
            scope_determination={"in_scope": True},
            exception_results={},
            gate_verdict=GateVerdict.BLOCKED,
            human_review_submission=None,
            art5_legitimacy_basis_verified=True,
            reason="Gate blocked",
        )
        mock_gate = MagicMock()
        mock_gate.evaluate.return_value = mock_gate_result
        engine._gate = mock_gate

        # Should not raise
        result = engine.run_assessment(
            decision_id="dec-003",
            processing_activity_id="pa-001",
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )
        assert result is not None
