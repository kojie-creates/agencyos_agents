"""
Integration tests for runtime/compliance/uk/duaa/dpa2018_part4.py -- WQ-UNI-3472.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.uk.duaa.dpa2018_part4 import DPA2018Part4Engine
from src.protocols.runtime.compliance.uk.duaa.schema import (
    DUAAAssessmentVerdict,
    IntelligenceService,
)


class TestDPA2018Part4EngineAssess:
    """Tests for DPA2018Part4Engine.assess()."""

    def setup_method(self):
        self.engine = DPA2018Part4Engine()

    def test_out_of_scope_not_intelligence_service(self):
        """No intelligence service = out of scope."""
        result = self.engine.assess({
            "intelligence_service": "",
            "national_security_purpose": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope
        assert "intelligence service" in result.summary

    def test_out_of_scope_not_national_security(self):
        """Valid service but no national security purpose = out of scope."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope
        assert "national security purpose" in result.summary

    def test_out_of_scope_human_involvement(self):
        """Meaningful human involvement = out of scope."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope
        assert "human involvement" in result.summary

    def test_out_of_scope_invalid_service(self):
        """Unrecognised service string = out of scope."""
        result = self.engine.assess({
            "intelligence_service": "not_a_real_service",
            "national_security_purpose": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope

    def test_compliant_full_safeguards(self):
        """MI5 + national security + all safeguards = compliant."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant
        assert result.scope.in_scope is True
        assert len(result.safeguards) == 4

    def test_non_compliant_missing_safeguards(self):
        """MI5 + national security + missing safeguards = non_compliant."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": False,
            "safeguard_human_intervention": False,
            "safeguard_contest": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
        assert "missing safeguards" in result.summary

    def test_non_compliant_special_data_prohibited(self):
        """Special data with no s.110 exemption = non_compliant."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "national_security_exemption": "",
            "section_110_safeguards": False,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
        assert "special category" in result.summary

    def test_compliant_special_data_national_security_exemption(self):
        """Special data with s.110 national security exemption + safeguards = compliant."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "national_security_exemption": "s.110(1) national security",
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_compliant_special_data_section_110_safeguards(self):
        """Special data with s.110(2) safeguards + consent + all safeguards = compliant."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "section_110_safeguards": True,
            "has_explicit_consent": True,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_gchq_as_intelligence_service(self):
        """GCHQ as intelligence service works."""
        result = self.engine.assess({
            "intelligence_service": "gchq",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_enum_input(self):
        """IntelligenceService enum value accepted as input."""
        result = self.engine.assess({
            "intelligence_service": IntelligenceService.mi6,
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_public_interest_special_data(self):
        """Special data with public interest basis + safeguards = compliant."""
        result = self.engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_public_interest_basis": True,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant


class TestDPA2018Part4EngineCheckCompliance:
    """Tests for DPA2018Part4Engine.check_compliance()."""

    def setup_method(self):
        self.engine = DPA2018Part4Engine()

    def test_check_compliance_true(self):
        """Compliant inputs return True."""
        result = self.engine.check_compliance({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result is True

    def test_check_compliance_false(self):
        """Non-compliant inputs return False."""
        result = self.engine.check_compliance({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
        assert result is False

    def test_check_compliance_out_of_scope(self):
        """Out-of-scope inputs return False."""
        result = self.engine.check_compliance({
            "intelligence_service": "",
            "national_security_purpose": True,
        })
        assert result is False


class TestDPA2018Part4EngineViolationEmission:
    """Tests for control violation emission."""

    def test_violation_emitted_on_non_compliance(self):
        """ControlViolationWriter.write() called on non-compliant result."""
        mock_writer = MagicMock()
        engine = DPA2018Part4Engine(control_writer=mock_writer)

        engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
        assert mock_writer.write.called

    def test_no_violation_on_compliance(self):
        """No violation emitted when compliant."""
        mock_writer = MagicMock()
        engine = DPA2018Part4Engine(control_writer=mock_writer)

        engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert not mock_writer.write.called

    def test_no_violation_on_out_of_scope(self):
        """No violation emitted when out of scope."""
        mock_writer = MagicMock()
        engine = DPA2018Part4Engine(control_writer=mock_writer)

        engine.assess({
            "intelligence_service": "",
            "national_security_purpose": True,
        })
        assert not mock_writer.write.called


class TestDPA2018Part4EngineInit:
    """Tests for engine initialisation."""

    def test_init_no_args(self):
        """Engine initialises without arguments."""
        engine = DPA2018Part4Engine()
        assert engine.FRAMEWORK_ID == "DPA2018_PART4"
        assert engine.FRAMEWORK_VERSION == "2018"
        assert engine._control_writer is None
        assert engine._incident_engine is None

    def test_init_with_writer(self):
        """Engine initialises with control writer."""
        mock_writer = MagicMock()
        engine = DPA2018Part4Engine(control_writer=mock_writer)
        assert engine._control_writer is mock_writer

    def test_violation_noop_without_writer(self):
        """_emit_violation is no-op when no control writer configured."""
        engine = DPA2018Part4Engine()
        # Should not raise
        engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
