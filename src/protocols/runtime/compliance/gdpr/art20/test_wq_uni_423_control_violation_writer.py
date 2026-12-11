"""
ControlViolationWriter wiring tests for GDPR Art 20 Engine — WQ-UNI-423.

Tests:
  - test_violation_path_legal_obligation: LEGAL_OBLIGATION gating -> writer.write() called, error raised
  - test_violation_path_official_authority: OFFICIAL_AUTHORITY gating -> writer.write() called, error raised
  - test_compliant_path: valid consent request -> writer.write() not called
  - test_none_writer: writer=None -> no crash on gating error
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.gdpr.art20.engine import (
    Art20Engine,
    ConsentContractGatingError,
)
from src.protocols.runtime.compliance.gdpr.art20.schema import (
    ProcessingBasis,
    VerificationMethod,
    ControllerIdentity,
)


class TestArt20ControlViolationWriter:
    """WQ-UNI-423: Art20Engine control_violation_writer wiring."""

    def _controller_identity(self) -> ControllerIdentity:
        return ControllerIdentity(name="Test Corp", contact="privacy@test.example")

    # ---- Violation path: LEGAL_OBLIGATION exclusion ----

    def test_violation_path_legal_obligation(self):
        """ LEGAL_OBLIGATION gating -> writer.write() called, ConsentContractGatingError raised."""
        mock_writer = MagicMock()
        engine = Art20Engine()
        engine._control_writer = mock_writer

        with pytest.raises(ConsentContractGatingError):
            engine.submit_request(
                subject_id="subject-001",
                processing_basis=ProcessingBasis.LEGAL_OBLIGATION,
                verification_method=VerificationMethod.AUTHENTICATED_SESSION,
                data_categories=["profile"],
                consent_record_ref=None,
                contract_record_ref=None,
                controller_identity=self._controller_identity(),
            )

        # writer.write() should have been called before the error
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args[1]
        violation = call_kwargs["violation"]
        assert violation.control_id == "UCL-033"
        assert violation.violation_type == "gdpr_art20_portability_violation"
        assert violation.actor_id == "subject-001"
        assert violation.rule_id == "art20-legal-obligation-exclusion"
        assert violation.blocked is True

    # ---- Violation path: OFFICIAL_AUTHORITY exclusion ----

    def test_violation_path_official_authority(self):
        """OFFICIAL_AUTHORITY gating -> writer.write() called, ConsentContractGatingError raised."""
        mock_writer = MagicMock()
        engine = Art20Engine()
        engine._control_writer = mock_writer

        with pytest.raises(ConsentContractGatingError):
            engine.submit_request(
                subject_id="subject-002",
                processing_basis=ProcessingBasis.OFFICIAL_AUTHORITY,
                verification_method=VerificationMethod.AUTHENTICATED_SESSION,
                data_categories=["profile"],
                consent_record_ref=None,
                contract_record_ref=None,
                controller_identity=self._controller_identity(),
            )

        # writer.write() should have been called before the error
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args[1]
        violation = call_kwargs["violation"]
        assert violation.control_id == "UCL-033"
        assert violation.violation_type == "gdpr_art20_portability_violation"
        assert violation.actor_id == "subject-002"
        assert violation.rule_id == "art20-official-authority-exclusion"

    # ---- Compliant path ----

    def test_compliant_path(self):
        """Valid CONSENT request -> writer.write() not called."""
        mock_writer = MagicMock()
        engine = Art20Engine()
        engine._control_writer = mock_writer

        result = engine.submit_request(
            subject_id="subject-003",
            processing_basis=ProcessingBasis.CONSENT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["profile"],
            consent_record_ref="consent-abc",
            contract_record_ref=None,
            controller_identity=self._controller_identity(),
        )

        assert result.portability_request is not None
        mock_writer.write.assert_not_called()

    # ---- None writer ----

    def test_none_writer(self):
        """writer=None -> no crash on gating error."""
        engine = Art20Engine()
        engine._control_writer = None

        # Should raise ConsentContractGatingError but not crash
        with pytest.raises(ConsentContractGatingError):
            engine.submit_request(
                subject_id="subject-004",
                processing_basis=ProcessingBasis.LEGAL_OBLIGATION,
                verification_method=VerificationMethod.AUTHENTICATED_SESSION,
                data_categories=["profile"],
                consent_record_ref=None,
                contract_record_ref=None,
                controller_identity=self._controller_identity(),
            )
