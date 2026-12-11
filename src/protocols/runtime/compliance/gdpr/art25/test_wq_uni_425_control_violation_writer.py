"""
ControlViolationWriter wiring tests for GDPR Art 25 Engine — WQ-UNI-425.

Tests:
  - test_violation_path: checkpoint outcome == "failed" -> writer.write() called
  - test_compliant_path: checkpoint outcome == "passed" -> writer.write() not called
  - test_none_writer: writer=None -> no crash
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock
from datetime import datetime, timezone

from src.protocols.runtime.compliance.gdpr.art25.engine import Art25DesignEngine
from src.protocols.runtime.compliance.gdpr.art25.schema import (
    CheckpointOutcome,
    CheckpointSubmission,
    PrivacyByDesignCheckpoints,
)


class TestArt25ControlViolationWriter:
    """WQ-UNI-425: Art25DesignEngine control_violation_writer wiring."""

    def _make_submission(self, checkpoint: str, data_categories=None) -> CheckpointSubmission:
        """Make a minimal valid CheckpointSubmission."""
        return CheckpointSubmission(
            processing_activity_id="pa-001",
            checkpoint=checkpoint,
            data_flow_diagram_ref="diagram-001",
            initial_purpose="service_delivery",
            data_categories=data_categories or ["operational"],
            retention_period="2_years",
            privacy_risk_pre_assessment=["low"],
            art5_legitimacy_basis_verified=True,
            art5_attestation_ref="art5-att-001",
            technical_measures=[],
            organisational_measures=[],
            default_settings_guarantees=[],
            art35_dpia_attestation_ref=None,
            cp2_attestation_ref=None,
            deployment_environment="cloud",
            final_verification={},
            submitted_at=datetime.now(timezone.utc).isoformat(),
        )

    # ---- Violation path: checkpoint fails ----

    def test_violation_path(self):
        """Checkpoint outcome == 'failed' -> writer.write() is called."""
        mock_writer = MagicMock()
        engine = Art25DesignEngine(persist=False, control_writer=mock_writer)

        # Cp1 validator is Cp1Validator - make it return "failed"
        # We mock the validator to return a failed result
        from src.protocols.runtime.compliance.gdpr.art25.checkpoints import CheckpointValidationResult

        failed_result = CheckpointValidationResult(
            processing_activity_id="pa-001",
            checkpoint="Cp1",
            outcome="failed",
            reason="Validation failed",
            art5_principles_integrated=False,
            art35_dpia_precondition_met=False,
            default_settings_verified=False,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            conditions_or_remediations=["remediation item"],
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )

        mock_validator = MagicMock()
        mock_validator.validate.return_value = failed_result
        engine._validators["Cp1"] = mock_validator

        submission = self._make_submission("Cp1")
        result = engine.run_checkpoint("pa-001", submission)

        # Checkpoint should be FAILED
        assert result.attestation.outcome == CheckpointOutcome.FAILED

        # writer.write() should have been called
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args[1]
        violation = call_kwargs["violation"]
        assert violation.control_id == "UCL-035"
        assert violation.violation_type == "gdpr_art25_privacy_by_design_violation"
        assert violation.actor_id == "pa-001"
        assert violation.rule_id == "art25-cp1-checkpoint"

    # ---- Compliant path: checkpoint passes ----

    def test_compliant_path(self):
        """Checkpoint outcome == 'passed' -> writer.write() is not called."""
        mock_writer = MagicMock()
        engine = Art25DesignEngine(persist=False, control_writer=mock_writer)

        from src.protocols.runtime.compliance.gdpr.art25.checkpoints import CheckpointValidationResult

        passed_result = CheckpointValidationResult(
            processing_activity_id="pa-001",
            checkpoint="Cp1",
            outcome="passed",
            reason="Validation passed",
            art5_principles_integrated=True,
            art35_dpia_precondition_met=True,
            default_settings_verified=True,
            technical_measures_verified=True,
            organisational_measures_verified=True,
            conditions_or_remediations=[],
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )

        mock_validator = MagicMock()
        mock_validator.validate.return_value = passed_result
        engine._validators["Cp1"] = mock_validator

        submission = self._make_submission("Cp1")
        result = engine.run_checkpoint("pa-001", submission)

        # Checkpoint should be PASSED
        assert result.attestation.outcome == CheckpointOutcome.PASSED

        # writer.write() should NOT have been called
        mock_writer.write.assert_not_called()

    # ---- None writer ----

    def test_none_writer(self):
        """writer=None -> no crash."""
        engine = Art25DesignEngine(persist=False, control_writer=None)

        from src.protocols.runtime.compliance.gdpr.art25.checkpoints import CheckpointValidationResult

        failed_result = CheckpointValidationResult(
            processing_activity_id="pa-001",
            checkpoint="Cp1",
            outcome="failed",
            reason="Validation failed",
            art5_principles_integrated=False,
            art35_dpia_precondition_met=False,
            default_settings_verified=False,
            technical_measures_verified=False,
            organisational_measures_verified=False,
            conditions_or_remediations=["item"],
            assessed_at=datetime.now(timezone.utc).isoformat(),
        )

        mock_validator = MagicMock()
        mock_validator.validate.return_value = failed_result
        engine._validators["Cp1"] = mock_validator

        submission = self._make_submission("Cp1")

        # Should not raise
        result = engine.run_checkpoint("pa-001", submission)
        assert result is not None
