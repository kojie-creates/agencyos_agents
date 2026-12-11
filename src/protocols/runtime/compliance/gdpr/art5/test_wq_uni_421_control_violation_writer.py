"""
ControlViolationWriter wiring tests for GDPR Art 5 Engine — WQ-UNI-421.

Tests:
  - test_violation_path: breach events -> writer.write() called
  - test_compliant_path: no breach events -> writer.write() not called
  - test_none_writer: writer=None -> no crash
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, call
from datetime import datetime, timezone

from src.protocols.runtime.compliance.gdpr.art5.engine import Art5PrinciplesEngine


class TestArt5ControlViolationWriter:
    """WQ-UNI-421: Art5PrinciplesEngine control_violation_writer wiring."""

    def _make_activity_all_pass(self) -> dict:
        return {
            "processing_activity_id": "pa-violation-test",
            "lawful_basis": "consent",
            "purpose": "service_delivery",
            "retention_days": 365,
            "retention_policy": "default_2yr",
            "data_minimisation_adequate": True,
            "inaccurate_data_remediated": True,
            "technical_security_measures": True,
            "accountability_measure": "dpo_appointed",
        }

    def _make_activity_with_breach(self) -> dict:
        # StorageLimitationValidator fails when retention_days > retention_policy allows
        # default_2yr policy limit is 730 days, so 1000 triggers breach
        return {
            "processing_activity_id": "pa-violation-test",
            "lawful_basis": "consent",
            "purpose": "service_delivery",
            "retention_days": 1000,
            "retention_policy": "default_2yr",
            "data_minimisation_adequate": False,  # also triggers data_minimisation breach
            "inaccurate_data_remediated": True,
            "technical_security_measures": True,
            "accountability_measure": "dpo_appointed",
        }

    # ---- Violation path ----

    def test_violation_path(self):
        """Breach events -> writer.write() is called for each breach."""
        mock_writer = MagicMock()
        engine = Art5PrinciplesEngine(persist=False, control_writer=mock_writer)

        result = engine.run_assessment(self._make_activity_with_breach())

        # Should have breach events from data_minimisation and storage_limitation
        assert len(result.breach_events) > 0, "Expected breach events for violation path test"

        # writer.write() should have been called for each breach event
        assert mock_writer.write.call_count == len(result.breach_events)

        # Verify call arguments on first write
        first_call = mock_writer.write.call_args_list[0]
        violation = first_call[1]["violation"]
        assert violation.control_id == "UCL-031"
        assert violation.violation_type == "gdpr_art5_principles_violation"
        assert violation.actor_id == "pa-violation-test"
        assert violation.blocked is False
        assert "Engineering" in violation.consequence_owner
        assert "Architect" in violation.accountable_role

    # ---- Compliant path ----

    def test_compliant_path(self):
        """No breach events -> writer.write() is not called."""
        mock_writer = MagicMock()
        engine = Art5PrinciplesEngine(persist=False, control_writer=mock_writer)

        result = engine.run_assessment(self._make_activity_all_pass())

        # All validators should pass -> no breach events
        assert len(result.breach_events) == 0, "Expected no breach events for compliant path"

        # writer.write() should not have been called
        mock_writer.write.assert_not_called()

    # ---- None writer ----

    def test_none_writer(self):
        """writer=None -> no crash, returns result normally."""
        engine = Art5PrinciplesEngine(persist=False, control_writer=None)

        # Should not raise
        result = engine.run_assessment(self._make_activity_with_breach())
        assert result is not None
        assert result.attestation is not None

        # Also test compliant path
        result2 = engine.run_assessment(self._make_activity_all_pass())
        assert result2 is not None
