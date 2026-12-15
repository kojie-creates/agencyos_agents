"""
Integration tests for runtime/compliance/uk/duaa/dpa2018_part3.py — WQ-UNI-3473.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.uk.duaa.dpa2018_part3 import DPA2018Part3Engine
from src.protocols.runtime.compliance.uk.duaa.schema import (
    CompetentAuthority,
    DUAAAssessmentVerdict,
    DUAAError,
)


class TestDPA2018Part3EngineAssess:
    """Tests for DPA2018Part3Engine.assess()."""

    def setup_method(self):
        self.engine = DPA2018Part3Engine()

    def test_out_of_scope_not_competent_authority(self):
        """No competent authority = out of scope."""
        result = self.engine.assess({
            "competent_authority": "",
            "law_enforcement_purpose": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope
        assert "competent authority" in result.summary

    def test_out_of_scope_not_le_purpose(self):
        """Competent authority but no law enforcement purpose = out of scope."""
        result = self.engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope
        assert "law enforcement purpose" in result.summary

    def test_out_of_scope_human_involvement(self):
        """Meaningful human involvement = out of scope."""
        result = self.engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope
        assert "human involvement" in result.summary

    def test_out_of_scope_invalid_authority(self):
        """Unrecognised authority string = out of scope."""
        result = self.engine.assess({
            "competent_authority": "not_a_real_authority",
            "law_enforcement_purpose": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope

    def test_compliant_full_safeguards(self):
        """NCA + LE purpose + all safeguards = compliant."""
        result = self.engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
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
        """NCA + LE purpose + missing safeguards = non_compliant."""
        result = self.engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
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
        """Special data with no Schedule 8 condition = non_compliant."""
        result = self.engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "schedule8_condition": "",
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
        assert "special category" in result.summary

    def test_compliant_special_data_with_schedule8(self):
        """Special data with Schedule 8 condition + safeguards = compliant."""
        result = self.engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "schedule8_condition": "para_2_law_enforcement",
            "has_explicit_consent": True,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_special_data_with_consent(self):
        """Special data with explicit consent (no Schedule 8) + safeguards = compliant."""
        result = self.engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_explicit_consent": True,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_hmrc_as_competent_authority(self):
        """HMRC as competent authority works."""
        result = self.engine.assess({
            "competent_authority": "hmrc",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_competent_authority_enum_input(self):
        """CompetentAuthority enum value accepted as input."""
        result = self.engine.assess({
            "competent_authority": CompetentAuthority.sfo,
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant


class TestDPA2018Part3EngineCheckCompliance:
    """Tests for DPA2018Part3Engine.check_compliance()."""

    def setup_method(self):
        self.engine = DPA2018Part3Engine()

    def test_check_compliance_true(self):
        """Compliant inputs return True."""
        result = self.engine.check_compliance({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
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
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
        assert result is False

    def test_check_compliance_out_of_scope(self):
        """Out-of-scope inputs return False."""
        result = self.engine.check_compliance({
            "competent_authority": "",
            "law_enforcement_purpose": True,
        })
        assert result is False


class TestDPA2018Part3EngineViolationEmission:
    """Tests for control violation emission."""

    def test_violation_emitted_on_non_compliance(self):
        """ControlViolationWriter.write() called on non-compliant result."""
        mock_writer = MagicMock()
        engine = DPA2018Part3Engine(control_writer=mock_writer)

        engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
        assert mock_writer.write.called

    def test_no_violation_on_compliance(self):
        """No violation emitted when compliant."""
        mock_writer = MagicMock()
        engine = DPA2018Part3Engine(control_writer=mock_writer)

        engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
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
        engine = DPA2018Part3Engine(control_writer=mock_writer)

        engine.assess({
            "competent_authority": "",
            "law_enforcement_purpose": True,
        })
        assert not mock_writer.write.called


class TestDPA2018Part3EngineInit:
    """Tests for engine initialisation."""

    def test_init_no_args(self):
        """Engine initialises without arguments."""
        engine = DPA2018Part3Engine()
        assert engine.FRAMEWORK_ID == "DPA2018_PART3"
        assert engine.FRAMEWORK_VERSION == "2018"
        assert engine._control_writer is None
        assert engine._incident_engine is None

    def test_init_with_writer(self):
        """Engine initialises with control writer."""
        mock_writer = MagicMock()
        engine = DPA2018Part3Engine(control_writer=mock_writer)
        assert engine._control_writer is mock_writer

    def test_violation_noop_without_writer(self):
        """_emit_violation is no-op when no control writer configured."""
        engine = DPA2018Part3Engine()
        # Should not raise
        engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
            "has_special_data": True,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
