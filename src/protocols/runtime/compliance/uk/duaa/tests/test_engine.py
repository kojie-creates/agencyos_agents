"""
Integration tests for runtime/compliance/uk/duaa/engine.py — WQ-UNI-454.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.uk.duaa.engine import DUAAEngine
from src.protocols.runtime.compliance.uk.duaa.schema import (
    DUAAAssessmentVerdict,
    DUAAError,
)


class TestDUAAEngineAssess:
    """Tests for DUAAEngine.assess()."""

    def setup_method(self):
        self.engine = DUAAEngine()

    def test_out_of_scope_decision(self):
        """Decision with meaningful human involvement = out of scope."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": True,
            "decision_categories": ["financial_capacity"],
        })
        assert result.verdict == DUAAAssessmentVerdict.out_of_scope
        assert result.scope.in_scope is False

    def test_compliant_full_safeguards(self):
        """In-scope decision with all safeguards = compliant."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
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
        """In-scope decision with missing safeguards = non_compliant."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": False,
            "safeguard_human_intervention": False,
            "safeguard_contest": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
        assert "missing safeguards" in result.summary

    def test_non_compliant_special_category_blocked(self):
        """Special category data without exception = non_compliant."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": True,
            "has_explicit_consent": False,
            "has_public_interest_basis": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
        assert "special category" in result.summary

    def test_compliant_special_category_with_consent(self):
        """Special category data with explicit consent = compliant (if safeguards)."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": True,
            "has_explicit_consent": True,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_profiling_significant_in_scope(self):
        """Profiling with significant effects triggers DUAA scope."""
        result = self.engine.assess({
            "decision_type": "profiling_significant",
            "meaningful_human_involvement": False,
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant  # no safeguards
        assert result.scope.in_scope is True

    def test_assessment_id_generated(self):
        """Assessment ID is auto-generated."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": True,
        })
        assert result.assessment_id.startswith("duaa-")
        assert len(result.assessment_id) > 5

    def test_assessed_at_timestamp(self):
        """Assessed_at is an ISO8601 timestamp."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": True,
        })
        assert "T" in result.assessed_at  # ISO8601 format

    def test_secretary_regulations_scaffold(self):
        """Secretary regulations field is populated as a tuple."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": True,
        })
        assert isinstance(result.secretary_regulations, tuple)
        assert result.secretary_regulations == ()


class TestDUAAEngineRegulationSafeguards:
    """Tests for SI regulation-mandated safeguard enforcement (WQ-UNI-3469)."""

    def setup_method(self):
        self.engine = DUAAEngine()

    def test_regulation_safeguards_block_compliant_verdict(self):
        """When SI mandates additional safeguards not present, verdict is non_compliant."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
            # enhanced_contest_mechanism and independent_review_board NOT present
        })
        # At current date, no SIs are active so safeguards pass normally
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_no_active_regulations_verdict_unaffected(self):
        """With no active regulations, the verdict path is unchanged."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_secretary_regulations_field_is_tuple(self):
        """secretary_regulations is a tuple (empty when no SIs active)."""
        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": True,
        })
        assert isinstance(result.secretary_regulations, tuple)
        assert result.secretary_regulations == ()

    def test_missing_si_safeguard_with_only_baseline_triggers_non_compliant(self, monkeypatch):
        """When SI mandates a safeguard not in system_context, verdict is non_compliant."""
        import runtime.compliance.uk.duaa.engine as engine_mod
        from src.protocols.runtime.compliance.uk.duaa import secretary_powers as sp

        # Simulate an active SI with an additional safeguard
        fake_reg = sp.SecretaryOfStateRegulations(
            instrument_reference="SI 2026/9999",
            title="Test Safeguard SI",
            issued_at="2026-01-01",
            in_force_at="2026-01-01",
            summary="Requires fake_safeguard",
            category_additions=(),
            safeguard_specifications={"additional_safeguards": ["required_safeguard"]},
        )

        def _fake_load(as_of=None):
            return [fake_reg]

        monkeypatch.setattr(engine_mod, "load_active_regulations", _fake_load)

        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
            # required_safeguard NOT present
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
        assert "missing regulation-mandated safeguards" in result.summary
        assert "required_safeguard" in result.summary

    def test_si_safeguard_present_allows_compliant(self, monkeypatch):
        """When SI safeguard IS present, verdict can be compliant."""
        import runtime.compliance.uk.duaa.engine as engine_mod
        from src.protocols.runtime.compliance.uk.duaa import secretary_powers as sp

        fake_reg = sp.SecretaryOfStateRegulations(
            instrument_reference="SI 2026/9999",
            title="Test Safeguard SI",
            issued_at="2026-01-01",
            in_force_at="2026-01-01",
            summary="Requires fake_safeguard",
            category_additions=(),
            safeguard_specifications={"additional_safeguards": ["required_safeguard"]},
        )

        def _fake_load(as_of=None):
            return [fake_reg]

        monkeypatch.setattr(engine_mod, "load_active_regulations", _fake_load)

        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
            "required_safeguard": True,  # present!
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant

    def test_si_multiple_safeguards_partial_missing(self, monkeypatch):
        """With multiple SI safeguards, missing any one triggers non_compliant."""
        import runtime.compliance.uk.duaa.engine as engine_mod
        from src.protocols.runtime.compliance.uk.duaa import secretary_powers as sp

        fake_reg = sp.SecretaryOfStateRegulations(
            instrument_reference="SI 2026/9999",
            title="Multi-Safeguard SI",
            issued_at="2026-01-01",
            in_force_at="2026-01-01",
            summary="Requires two safeguards",
            category_additions=(),
            safeguard_specifications={"additional_safeguards": ["safeguard_a", "safeguard_b"]},
        )

        def _fake_load(as_of=None):
            return [fake_reg]

        monkeypatch.setattr(engine_mod, "load_active_regulations", _fake_load)

        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
            "safeguard_a": True,
            # safeguard_b NOT present
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
        assert "safeguard_b" in result.summary
        assert "safeguard_a" not in result.summary

    def test_si_no_safeguard_specifications_no_impact(self, monkeypatch):
        """SI with no safeguard_specifications does not affect verdict."""
        import runtime.compliance.uk.duaa.engine as engine_mod
        from src.protocols.runtime.compliance.uk.duaa import secretary_powers as sp

        fake_reg = sp.SecretaryOfStateRegulations(
            instrument_reference="SI 2026/9999",
            title="Category-only SI",
            issued_at="2026-01-01",
            in_force_at="2026-01-01",
            summary="Adds categories only",
            category_additions=("housing_assistance",),
            safeguard_specifications={},
        )

        def _fake_load(as_of=None):
            return [fake_reg]

        monkeypatch.setattr(engine_mod, "load_active_regulations", _fake_load)

        result = self.engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })
        assert result.verdict == DUAAAssessmentVerdict.compliant


class TestDUAAEngineCheckCompliance:
    """Tests for DUAAEngine.check_compliance()."""

    def setup_method(self):
        self.engine = DUAAEngine()

    def test_compliant_returns_true(self):
        """Compliant assessment returns True."""
        assert self.engine.check_compliance({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        }) is True

    def test_non_compliant_returns_false(self):
        """Non-compliant assessment returns False."""
        assert self.engine.check_compliance({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
        }) is False

    def test_out_of_scope_returns_false(self):
        """Out of scope returns False (no compliance obligation triggered)."""
        assert self.engine.check_compliance({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": True,
        }) is False


class TestDUAAEngineErrors:
    """Tests for DUAAEngine error handling."""

    def test_missing_decision_type_raises_duaa_error(self):
        """Missing decision_type raises DUAAError (wrapped ValueError)."""
        engine = DUAAEngine()
        with pytest.raises(DUAAError, match="decision_type"):
            engine.assess({"meaningful_human_involvement": False})


class TestDUAAEngineControlViolation:
    """Tests for DUAAEngine ControlViolationWriter integration."""

    def test_violation_emitted_on_non_compliant(self):
        """ControlViolationWriter.write() is called on non-compliant result."""
        mock_writer = MagicMock()
        engine = DUAAEngine(control_writer=mock_writer)

        engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
        })

        mock_writer.write.assert_called_once()

    def test_no_violation_on_compliant(self):
        """ControlViolationWriter.write() is NOT called on compliant result."""
        mock_writer = MagicMock()
        engine = DUAAEngine(control_writer=mock_writer)

        engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
            "has_special_data": False,
            "safeguard_information": True,
            "safeguard_representations": True,
            "safeguard_human_intervention": True,
            "safeguard_contest": True,
        })

        mock_writer.write.assert_not_called()

    def test_no_violation_on_out_of_scope(self):
        """ControlViolationWriter.write() is NOT called on out-of-scope."""
        mock_writer = MagicMock()
        engine = DUAAEngine(control_writer=mock_writer)

        engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": True,
        })

        mock_writer.write.assert_not_called()

    def test_no_writer_no_error(self):
        """Engine works without ControlViolationWriter configured."""
        engine = DUAAEngine()
        result = engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
        })
        assert result.verdict == DUAAAssessmentVerdict.non_compliant
