"""
GDPR Art 5 Principles Enforcement Engine — test suite.
WQ-UNI-365
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.gdpr.art5.schema import (
    PrincipleResult,
    PrincipleStatus,
    RiskSignal,
    Art5Attestation,
    Art5PrinciplesSchema,
)
from src.protocols.runtime.compliance.gdpr.art5.validators import (
    LawfulnessValidator,
    PurposeLimitationValidator,
    DataMinimisationValidator,
    StorageLimitationValidator,
    AccuracyValidator,
    IntegrityValidator,
    AccountabilityValidator,
)
from src.protocols.runtime.compliance.gdpr.art5.aggregator import Art5PrinciplesAggregator
from src.protocols.runtime.compliance.gdpr.art5.conditions import Art5LegitimacyBasisCondition


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_activity(
    lawful_basis: str = "consent",
    purpose: str = "service_delivery",
    retention_days: int | None = None,
    retention_policy: str = "default_2yr",
    data_minimisation_adequate: bool = True,
    inaccurate_data_remediated: bool = True,
    technical_security_measures: bool = True,
    accountability_measure: str = "dpo_appointed",
    processing_categories: list[str] | None = None,
) -> dict:
    return {
        "processing_activity_id": "pa-001",
        "lawful_basis": lawful_basis,
        "purpose": purpose,
        "retention_days": retention_days,
        "retention_policy": retention_policy,
        "data_minimisation_adequate": data_minimisation_adequate,
        "inaccurate_data_remediated": inaccurate_data_remediated,
        "technical_security_measures": technical_security_measures,
        "accountability_measure": accountability_measure,
        "processing_categories": processing_categories or ["operational"],
    }


# ---------------------------------------------------------------------------
# LawfulnessValidator
# ---------------------------------------------------------------------------

class TestLawfulnessValidator:
    def test_pass_consent(self):
        validator = LawfulnessValidator()
        activity = make_activity(lawful_basis="consent")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED
        assert result.risk_signal == RiskSignal.NOT_PRESENT

    def test_pass_contract(self):
        validator = LawfulnessValidator()
        activity = make_activity(lawful_basis="contract")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED

    def test_pass_legal_obligations(self):
        validator = LawfulnessValidator()
        activity = make_activity(lawful_basis="legal_obligation")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED

    def test_pass_legitimate_interest(self):
        validator = LawfulnessValidator()
        activity = make_activity(lawful_basis="legitimate_interest")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED

    def test_fail_missing_basis(self):
        validator = LawfulnessValidator()
        activity = make_activity(lawful_basis="")
        result = validator.validate(activity)
        # Empty string is explicit absence of lawful basis — FAILED, not inconclusive
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT

    def test_inconclusive_no_activity(self):
        validator = LawfulnessValidator()
        result = validator.validate({})
        assert result.status == PrincipleStatus.INCONCLUSIVE

    def test_fail_unknown_basis(self):
        validator = LawfulnessValidator()
        activity = make_activity(lawful_basis="custom_preference")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED

    def test_principle_id(self):
        validator = LawfulnessValidator()
        assert validator.principle_id == "lawfulness"


# ---------------------------------------------------------------------------
# PurposeLimitationValidator
# ---------------------------------------------------------------------------

class TestPurposeLimitationValidator:
    def test_pass_valid_purpose(self):
        validator = PurposeLimitationValidator()
        activity = make_activity(purpose="service_delivery")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED
        assert result.risk_signal == RiskSignal.NOT_PRESENT

    def test_fail_unknown_purpose(self):
        validator = PurposeLimitationValidator()
        activity = make_activity(purpose="marketing_optimization")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT

    def test_fail_empty_purpose(self):
        validator = PurposeLimitationValidator()
        activity = make_activity(purpose="")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED

    def test_inconclusive_no_activity(self):
        validator = PurposeLimitationValidator()
        result = validator.validate({})
        assert result.status == PrincipleStatus.INCONCLUSIVE

    def test_principle_id(self):
        validator = PurposeLimitationValidator()
        assert validator.principle_id == "purpose_limitation"


# ---------------------------------------------------------------------------
# DataMinimisationValidator
# ---------------------------------------------------------------------------

class TestDataMinimisationValidator:
    def test_pass_adequate_minimisation(self):
        validator = DataMinimisationValidator()
        activity = make_activity(data_minimisation_adequate=True)
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED
        assert result.risk_signal == RiskSignal.NOT_PRESENT

    def test_fail_inadequate_minimisation(self):
        validator = DataMinimisationValidator()
        activity = make_activity(data_minimisation_adequate=False)
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT

    def test_inconclusive_no_activity(self):
        validator = DataMinimisationValidator()
        result = validator.validate({})
        assert result.status == PrincipleStatus.INCONCLUSIVE

    def test_principle_id(self):
        validator = DataMinimisationValidator()
        assert validator.principle_id == "data_minimisation"


# ---------------------------------------------------------------------------
# StorageLimitationValidator
# ---------------------------------------------------------------------------

class TestStorageLimitationValidator:
    def test_pass_retention_within_limit(self):
        validator = StorageLimitationValidator()
        activity = make_activity(retention_days=365, retention_policy="default_2yr")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED
        assert result.risk_signal == RiskSignal.NOT_PRESENT

    def test_fail_retention_exceeded(self):
        validator = StorageLimitationValidator()
        activity = make_activity(retention_days=1000, retention_policy="default_2yr")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT
        # Confirm breach was emitted
        assert len(result.breach_events) == 1
        assert result.breach_events[0].event_type == "storage_limitation_breach"

    def test_fail_no_retention_policy(self):
        validator = StorageLimitationValidator()
        activity = make_activity(retention_days=None, retention_policy="")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT

    def test_inconclusive_no_activity(self):
        validator = StorageLimitationValidator()
        result = validator.validate({})
        assert result.status == PrincipleStatus.INCONCLUSIVE

    def test_breach_event_structure(self):
        validator = StorageLimitationValidator()
        activity = make_activity(retention_days=2000, retention_policy="default_2yr")
        result = validator.validate(activity)
        breach = result.breach_events[0]
        assert breach.event_type == "storage_limitation_breach"
        assert breach.processing_activity_id == "pa-001"
        assert breach.retention_days == 2000

    def test_principle_id(self):
        validator = StorageLimitationValidator()
        assert validator.principle_id == "storage_limitation"

    def test_no_breach_when_passed(self):
        validator = StorageLimitationValidator()
        activity = make_activity(retention_days=365)
        result = validator.validate(activity)
        assert len(result.breach_events) == 0

    def test_custom_policy_retention_limit(self):
        validator = StorageLimitationValidator()
        # Custom policy with 30-day limit
        activity = make_activity(retention_days=45, retention_policy="marketing_30d")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT


# ---------------------------------------------------------------------------
# AccuracyValidator
# ---------------------------------------------------------------------------

class TestAccuracyValidator:
    def test_pass_data_remediated(self):
        validator = AccuracyValidator()
        activity = make_activity(inaccurate_data_remediated=True)
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED
        assert result.risk_signal == RiskSignal.NOT_PRESENT

    def test_fail_data_not_remediated(self):
        validator = AccuracyValidator()
        activity = make_activity(inaccurate_data_remediated=False)
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT

    def test_inconclusive_no_activity(self):
        validator = AccuracyValidator()
        result = validator.validate({})
        assert result.status == PrincipleStatus.INCONCLUSIVE

    def test_principle_id(self):
        validator = AccuracyValidator()
        assert validator.principle_id == "accuracy"


# ---------------------------------------------------------------------------
# IntegrityValidator
# ---------------------------------------------------------------------------

class TestIntegrityValidator:
    def test_pass_security_measures(self):
        validator = IntegrityValidator()
        activity = make_activity(technical_security_measures=True)
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED
        assert result.risk_signal == RiskSignal.NOT_PRESENT

    def test_fail_no_security_measures(self):
        validator = IntegrityValidator()
        activity = make_activity(technical_security_measures=False)
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT

    def test_inconclusive_no_activity(self):
        validator = IntegrityValidator()
        result = validator.validate({})
        assert result.status == PrincipleStatus.INCONCLUSIVE

    def test_principle_id(self):
        validator = IntegrityValidator()
        assert validator.principle_id == "integrity"


# ---------------------------------------------------------------------------
# AccountabilityValidator
# ---------------------------------------------------------------------------

class TestAccountabilityValidator:
    def test_pass_dpo_appointed(self):
        validator = AccountabilityValidator()
        activity = make_activity(accountability_measure="dpo_appointed")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED
        assert result.risk_signal == RiskSignal.NOT_PRESENT

    def test_pass_records_of_processing(self):
        validator = AccountabilityValidator()
        activity = make_activity(accountability_measure="records_of_processing")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED

    def test_pass_privacy_impact_assessment(self):
        validator = AccountabilityValidator()
        activity = make_activity(accountability_measure="privacy_impact_assessment")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.PASSED

    def test_fail_no_accountability(self):
        validator = AccountabilityValidator()
        activity = make_activity(accountability_measure="none")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED
        assert result.risk_signal == RiskSignal.INDICATOR_PRESENT

    def test_fail_empty_accountability(self):
        validator = AccountabilityValidator()
        activity = make_activity(accountability_measure="")
        result = validator.validate(activity)
        assert result.status == PrincipleStatus.FAILED

    def test_inconclusive_no_activity(self):
        validator = AccountabilityValidator()
        result = validator.validate({})
        assert result.status == PrincipleStatus.INCONCLUSIVE

    def test_principle_id(self):
        validator = AccountabilityValidator()
        assert validator.principle_id == "accountability"


# ---------------------------------------------------------------------------
# Art5PrinciplesAggregator
# ---------------------------------------------------------------------------

class TestArt5PrinciplesAggregator:
    def _make_result(
        self,
        principle_id: str,
        status: PrincipleStatus,
        risk_signal: RiskSignal = RiskSignal.NOT_PRESENT,
    ) -> PrincipleResult:
        return PrincipleResult(
            principle_id=principle_id,
            status=status,
            risk_signal=risk_signal,
            detail="test",
        )

    def test_composite_pass_all_passed(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.composite_pass is True

    def test_composite_fail_one_failed(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.FAILED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.composite_pass is False

    def test_inconclusive_does_not_fail(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.INCONCLUSIVE),
        }
        attestation = aggregator.aggregate("pa-001", results)
        # INCONCLUSIVE is treated as "not failed" for composite_pass
        assert attestation.composite_pass is True

    def test_legitimacy_basis_both_pass(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.legitimacy_basis is True

    def test_legitimacy_basis_lawfulness_fails(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.FAILED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.legitimacy_basis is False

    def test_legitimacy_basis_purpose_fails(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.FAILED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.legitimacy_basis is False

    def test_attestation_id_unique(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        a1 = aggregator.aggregate("pa-001", results)
        a2 = aggregator.aggregate("pa-001", results)
        assert a1.attestation_id != a2.attestation_id

    def test_window_end_calculated(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.window_end != ""
        # Verify it is a future ISO8601
        window_dt = datetime.fromisoformat(attestation.window_end)
        assert window_dt > datetime.now(timezone.utc)

    def test_accountability_logged(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.accountability_logged is True

    def test_accountability_not_logged_when_failed(self):
        aggregator = Art5PrinciplesAggregator()
        results = {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.FAILED),
        }
        attestation = aggregator.aggregate("pa-001", results)
        assert attestation.accountability_logged is False


# ---------------------------------------------------------------------------
# Art5LegitimacyBasisCondition
# ---------------------------------------------------------------------------

class TestArt5LegitimacyBasisCondition:
    def test_build_condition(self):
        cond = Art5LegitimacyBasisCondition.build(system_id="pa-001")
        assert cond.condition_type.value == "attestation_exists"
        assert cond.parameters["control_id"] == "art5_legitimacy_basis"
        assert cond.parameters["system_id"] == "pa-001"

    def test_condition_id(self):
        cond = Art5LegitimacyBasisCondition.build(system_id="pa-001")
        # condition_id is prefixed with "art5-legitimacy-basis" (kebab-case)
        assert "art5-legitimacy-basis" in cond.condition_id


# ---------------------------------------------------------------------------
# Frozen dataclass immutability
# ---------------------------------------------------------------------------

class TestSchemaFrozen:
    def test_principle_result_frozen(self):
        result = PrincipleResult(
            principle_id="lawfulness",
            status=PrincipleStatus.PASSED,
            risk_signal=RiskSignal.NOT_PRESENT,
            detail="test",
        )
        with pytest.raises(Exception):
            result.status = PrincipleStatus.FAILED

    def test_art5_attestation_frozen(self):
        attestation = Art5Attestation(
            attestation_id="test-001",
            processing_activity_id="pa-001",
            principle_results={},
            composite_pass=True,
            legitimacy_basis=True,
            accountability_logged=True,
            assessed_at="2026-04-20T00:00:00Z",
            window_end="2026-04-21T00:00:00Z",
        )
        with pytest.raises(Exception):
            attestation.composite_pass = False

    def test_art5_attestation_to_dict(self):
        attestation = Art5Attestation(
            attestation_id="test-001",
            processing_activity_id="pa-001",
            principle_results={},
            composite_pass=True,
            legitimacy_basis=True,
            accountability_logged=True,
            assessed_at="2026-04-20T00:00:00Z",
            window_end="2026-04-21T00:00:00Z",
        )
        d = attestation.to_dict()
        assert d["attestation_id"] == "test-001"
        assert d["composite_pass"] is True
        assert d["legitimacy_basis"] is True

    def test_art5_attestation_control_id_and_system_id(self):
        attestation = Art5Attestation(
            attestation_id="test-001",
            processing_activity_id="pa-001",
            principle_results={},
            composite_pass=True,
            legitimacy_basis=True,
            accountability_logged=True,
            assessed_at="2026-04-20T00:00:00Z",
            window_end="2026-04-21T00:00:00Z",
        )
        assert attestation.control_id == "art5_legitimacy_basis"
        assert attestation.system_id == "pa-001"


# ---------------------------------------------------------------------------
# Art5PrinciplesSchema — schema interface properties
# ---------------------------------------------------------------------------

class TestArt5PrinciplesSchemaInterface:
    """Verify Art5PrinciplesSchema satisfies the EVFSchema interface."""

    def test_schema_id_property(self):
        """schema.schema_id must be an instance property for EVFSubmissionEngine."""
        schema = Art5PrinciplesSchema()
        assert schema.schema_id == "gdpr-art5-v1"

    def test_domains_property(self):
        """schema.domains must be an instance property returning EVF domain list."""
        schema = Art5PrinciplesSchema()
        domains = schema.domains
        assert isinstance(domains, list)
        assert "legal_and_liability_exposure" in domains
        assert "execution_boundary_ownership" in domains
        assert "system_complexity" in domains
        assert "drift_and_continuous_validity" in domains
        assert "evidence_quality" in domains
        assert "adversarial_robustness" in domains
        assert "gate_integrity_under_pressure" in domains

    def test_get_evf_domains_classmethod(self):
        """get_evf_domains() returns the same list as the domains property."""
        assert Art5PrinciplesSchema.get_evf_domains() == Art5PrinciplesSchema().domains

    def test_principle_domain_map_complete(self):
        """All 7 principles must be mapped to an EVF domain."""
        assert len(Art5PrinciplesSchema.PRINCIPLE_DOMAIN_MAP) == 7
        expected_principles = {
            "lawfulness", "purpose_limitation", "data_minimisation",
            "storage_limitation", "accuracy", "integrity", "accountability",
        }
        assert set(Art5PrinciplesSchema.PRINCIPLE_DOMAIN_MAP.keys()) == expected_principles

    def test_schema_id_matches_class_constant(self):
        """schema.schema_id must equal the SCHEMA_ID class constant."""
        assert Art5PrinciplesSchema().schema_id == Art5PrinciplesSchema.SCHEMA_ID


# ---------------------------------------------------------------------------
# Art5DomainCompletionEngine — principle-result-based completion
# ---------------------------------------------------------------------------

class TestArt5DomainCompletionEngine:
    """Tests for Art5DomainCompletionEngine using PrincipleResult-based assessment."""

    def _make_result(
        self,
        principle_id: str,
        status: PrincipleStatus,
        risk_signal: RiskSignal = RiskSignal.NOT_PRESENT,
    ) -> PrincipleResult:
        return PrincipleResult(
            principle_id=principle_id,
            status=status,
            risk_signal=risk_signal,
            detail="test",
        )

    def _make_all_passed_results(self) -> dict:
        return {
            "lawfulness": self._make_result("lawfulness", PrincipleStatus.PASSED),
            "purpose_limitation": self._make_result("purpose_limitation", PrincipleStatus.PASSED),
            "data_minimisation": self._make_result("data_minimisation", PrincipleStatus.PASSED),
            "storage_limitation": self._make_result("storage_limitation", PrincipleStatus.PASSED),
            "accuracy": self._make_result("accuracy", PrincipleStatus.PASSED),
            "integrity": self._make_result("integrity", PrincipleStatus.PASSED),
            "accountability": self._make_result("accountability", PrincipleStatus.PASSED),
        }

    def test_assess_all_art5_all_passed(self):
        """When all principles PASS, all domains are complete."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()
        completions = engine.assess_all_art5(results)

        assert len(completions) == 7
        for dc in completions:
            assert dc.complete is True, f"{dc.domain} should be complete"
            assert dc.completion_pct == 100.0

    def test_assess_all_art5_one_failed(self):
        """When one principle FAILS, its domain is not complete."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()
        results["lawfulness"] = self._make_result("lawfulness", PrincipleStatus.FAILED)
        completions = engine.assess_all_art5(results)

        assert len(completions) == 7
        lawfulness_dc = next(dc for dc in completions if dc.domain == EVFDomain.legal_and_liability_exposure)
        assert lawfulness_dc.complete is False
        assert lawfulness_dc.completion_pct == 0.0
        # All others still complete
        for dc in completions:
            if dc.domain != EVFDomain.legal_and_liability_exposure:
                assert dc.complete is True

    def test_assess_all_art5_inconclusive_treated_as_complete(self):
        """INCONCLUSIVE principle is treated as complete (does not fail composite)."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()
        results["accountability"] = self._make_result("accountability", PrincipleStatus.INCONCLUSIVE)
        completions = engine.assess_all_art5(results)

        assert len(completions) == 7
        accountability_dc = next(dc for dc in completions if dc.domain == EVFDomain.gate_integrity_under_pressure)
        assert accountability_dc.complete is True
        assert accountability_dc.completion_pct == 100.0

    def test_assess_domain_for_art5_passed(self):
        """assess_domain_for_art5 returns complete=True when principle passed."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()
        dc = engine.assess_domain_for_art5(EVFDomain.legal_and_liability_exposure, results)
        assert dc.complete is True
        assert dc.required_fields == 1
        assert dc.completed_fields == 1

    def test_assess_domain_for_art5_failed(self):
        """assess_domain_for_art5 returns complete=False when principle failed."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()
        results["lawfulness"] = self._make_result("lawfulness", PrincipleStatus.FAILED)
        dc = engine.assess_domain_for_art5(EVFDomain.legal_and_liability_exposure, results)
        assert dc.complete is False
        assert dc.required_fields == 1
        assert dc.completed_fields == 0
        assert dc.completion_pct == 0.0

    def test_assess_domain_for_art5_missing_result(self):
        """assess_domain_for_art5 returns incomplete when no principle result."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = {}  # no results at all
        dc = engine.assess_domain_for_art5(EVFDomain.legal_and_liability_exposure, results)
        assert dc.complete is False
        assert dc.completed_fields == 0

    def test_assess_domain_for_art5_unmapped_domain(self):
        """Unmapped domain returns trivially complete."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()
        # navigation_architecture is not mapped to any Art 5 principle
        dc = engine.assess_domain_for_art5(EVFDomain.navigation_architecture, results)
        assert dc.complete is True  # unmapped = trivially satisfied

    def test_assess_art5_principle_returns_correct_domain(self):
        """assess_art5_principle returns DomainCompletion for each of the 7 principles."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()

        lawfulness_dc = engine.assess_art5_principle("lawfulness", results)
        assert lawfulness_dc is not None
        assert lawfulness_dc.domain == EVFDomain.legal_and_liability_exposure

        purpose_dc = engine.assess_art5_principle("purpose_limitation", results)
        assert purpose_dc is not None
        assert purpose_dc.domain == EVFDomain.execution_boundary_ownership

    def test_assess_art5_principle_unknown_id_returns_none(self):
        """Unknown principle_id returns None (not an error)."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine

        engine = Art5DomainCompletionEngine()
        results = self._make_all_passed_results()
        assert engine.assess_art5_principle("unknown_principle", results) is None

    def test_principle_to_domains_mapping_complete(self):
        """PRINCIPLE_TO_DOMAINS maps all 7 Art 5 principles."""
        from src.protocols.runtime.compliance.gdpr.art5.domain_completion import Art5DomainCompletionEngine
        from src.protocols.runtime.evf.schema import EVFDomain

        engine = Art5DomainCompletionEngine()
        assert len(engine.PRINCIPLE_TO_DOMAINS) == 7
        # Verify each principle maps to a valid EVFDomain
        for pid, domains in engine.PRINCIPLE_TO_DOMAINS.items():
            assert all(isinstance(d, EVFDomain) for d in domains)
            assert len(domains) == 1  # each maps to exactly one domain


# ---------------------------------------------------------------------------
# Art5SubmissionValidator — integration tests
# ---------------------------------------------------------------------------

class TestArt5SubmissionValidator:
    """Integration tests for Art5SubmissionValidator."""

    def _make_activity(
        self,
        lawful_basis: str = "consent",
        purpose: str = "service_delivery",
        retention_days: int = 365,
        data_minimisation_adequate: bool = True,
        inaccurate_data_remediated: bool = True,
        technical_security_measures: bool = True,
        accountability_measure: str = "dpo_appointed",
    ) -> dict:
        return {
            "processing_activity_id": "pa-validator-001",
            "lawful_basis": lawful_basis,
            "purpose": purpose,
            "retention_days": retention_days,
            "retention_policy": "default_2yr",
            "data_minimisation_adequate": data_minimisation_adequate,
            "inaccurate_data_remediated": inaccurate_data_remediated,
            "technical_security_measures": technical_security_measures,
            "accountability_measure": accountability_measure,
        }

    def test_validate_submission_all_pass(self):
        """validate_submission returns ready_for_review=True when all principles pass."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )

        validator = Art5SubmissionValidator(persist=False)
        submission = EVFSubmission(
            submission_id="sub-001",
            schema_id="gdpr-art5-v1",
            submitted_by="test-user",
            data=self._make_activity(),
            submitted_at="2026-04-20T00:00:00Z",
        )

        result = validator.validate_submission(submission, Art5PrinciplesSchema)

        assert result.valid is True
        assert result.ready_for_review is True
        assert result.submission_id == "sub-001"
        assert result.art5_result is not None
        assert len(result.domain_completions) == 7
        assert all(dc.complete for dc in result.domain_completions)

    def test_validate_submission_lawfulness_fails(self):
        """validate_submission returns valid=False when lawfulness fails."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )

        validator = Art5SubmissionValidator(persist=False)
        submission = EVFSubmission(
            submission_id="sub-002",
            schema_id="gdpr-art5-v1",
            submitted_by="test-user",
            data=self._make_activity(lawful_basis=""),
            submitted_at="2026-04-20T00:00:00Z",
        )

        result = validator.validate_submission(submission, Art5PrinciplesSchema)

        assert result.valid is False
        assert result.ready_for_review is False

    def test_validate_submission_retention_exceeded(self):
        """validate_submission returns valid=False when retention exceeded."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )

        validator = Art5SubmissionValidator(persist=False)
        submission = EVFSubmission(
            submission_id="sub-003",
            schema_id="gdpr-art5-v1",
            submitted_by="test-user",
            data=self._make_activity(retention_days=1000),
            submitted_at="2026-04-20T00:00:00Z",
        )

        result = validator.validate_submission(submission, Art5PrinciplesSchema)

        assert result.valid is False
        assert result.ready_for_review is False
        # Storage limitation domain should be incomplete
        from src.protocols.runtime.evf.schema import EVFDomain
        storage_dc = next(
            dc for dc in result.domain_completions
            if dc.domain == EVFDomain.drift_and_continuous_validity
        )
        assert storage_dc.complete is False

    def test_submit_and_validate_success(self):
        """submit_and_validate creates submission and validates in one call."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )

        validator = Art5SubmissionValidator(persist=False)
        result = validator.submit_and_validate(
            schema=Art5PrinciplesSchema,
            submitted_by="test-user",
            data=self._make_activity(),
        )

        assert result.submission_id != ""
        assert result.ready_for_review is True

    def test_submit_and_validate_raises_on_blank_submitted_by(self):
        """submit_and_validate raises ValueError when submitted_by is blank."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )

        validator = Art5SubmissionValidator(persist=False)
        with pytest.raises(ValueError, match="submitted_by must not be blank"):
            validator.submit_and_validate(
                schema=Art5PrinciplesSchema,
                submitted_by="   ",
                data=self._make_activity(),
            )

    def test_submit_and_validate_raises_on_empty_submitted_by(self):
        """submit_and_validate raises ValueError when submitted_by is empty string."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )

        validator = Art5SubmissionValidator(persist=False)
        with pytest.raises(ValueError):
            validator.submit_and_validate(
                schema=Art5PrinciplesSchema,
                submitted_by="",
                data=self._make_activity(),
            )

    def test_validation_result_attributes(self):
        """Art5ValidationResult contains all expected fields."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
            Art5ValidationResult,
        )

        validator = Art5SubmissionValidator(persist=False)
        submission = EVFSubmission(
            submission_id="sub-004",
            schema_id="gdpr-art5-v1",
            submitted_by="test-user",
            data=self._make_activity(),
            submitted_at="2026-04-20T12:00:00Z",
        )
        result = validator.validate_submission(submission, Art5PrinciplesSchema)

        assert isinstance(result, Art5ValidationResult)
        assert result.submission_id == "sub-004"
        assert result.submitted_at == "2026-04-20T12:00:00Z"
        assert result.art5_result is not None
        assert isinstance(result.domain_completions, list)

    def test_schema_schema_id_used_in_submission(self):
        """schema.schema_id (instance property) is used when building EVFSubmission."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )

        validator = Art5SubmissionValidator(persist=False)
        # The submit_and_validate path creates EVFSubmission(schema_id=schema.schema_id)
        # If schema.schema_id is missing/incorrect, this would fail or produce wrong schema_id
        result = validator.submit_and_validate(
            schema=Art5PrinciplesSchema,
            submitted_by="test-user",
            data=self._make_activity(),
        )
        assert result.art5_result.attestation.processing_activity_id == "pa-validator-001"

    def test_domain_completions_reflect_principle_outcomes(self):
        """Domain completions correctly reflect which principles passed/failed."""
        from src.protocols.runtime.compliance.gdpr.art5.submission_validator import (
            Art5SubmissionValidator,
        )
        from src.protocols.runtime.evf.schema import EVFDomain

        validator = Art5SubmissionValidator(persist=False)

        # Submit with inaccurate_data_remediated=False (accuracy fails)
        submission = EVFSubmission(
            submission_id="sub-005",
            schema_id="gdpr-art5-v1",
            submitted_by="test-user",
            data=self._make_activity(inaccurate_data_remediated=False),
            submitted_at="2026-04-20T00:00:00Z",
        )
        result = validator.validate_submission(submission, Art5PrinciplesSchema)

        accuracy_dc = next(
            dc for dc in result.domain_completions
            if dc.domain == EVFDomain.evidence_quality
        )
        assert accuracy_dc.complete is False
        assert accuracy_dc.completion_pct == 0.0
        # Legality domain should still be complete
        legal_dc = next(
            dc for dc in result.domain_completions
            if dc.domain == EVFDomain.legal_and_liability_exposure
        )
        assert legal_dc.complete is True


# ---------------------------------------------------------------------------
# EVFSubmission import for tests
# ---------------------------------------------------------------------------

from src.protocols.runtime.evf.submission_validator import EVFSubmission


# ---------------------------------------------------------------------------
# WQ-ATTEST-12: Art5PrinciplesEngine coverage 71% -> >=90% — real behavior.
# Properties, get_validators, persist (happy + window fallback + OSError).
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.gdpr.art5.engine import Art5PrinciplesEngine  # noqa: E402
from src.protocols.runtime.compliance.gdpr.art5.schema import Art5Attestation as _Att5  # noqa: E402


def _att5(window_end: str):
    return _Att5(
        attestation_id="a-x", processing_activity_id="pa-x", principle_results={},
        composite_pass=True, legitimacy_basis=True, accountability_logged=True,
        assessed_at="2026-06-15T00:00:00+00:00", window_end=window_end,
    )


class TestArt5EngineAttest:
    def test_instrument_id_version_and_validators(self):
        engine = Art5PrinciplesEngine(persist=False)
        assert engine.instrument_id == "gdpr-art5-v1"
        assert engine.instrument_version == "1.0"
        validators = engine.get_validators()
        assert len(validators) == 7

    def test_persist_happy_writes_file(self, tmp_path):
        engine = Art5PrinciplesEngine(attestation_store_path=str(tmp_path), persist=True)
        future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        engine._persist_attestation(_att5(future))
        files = list(tmp_path.glob("attestation_art5_legitimacy_basis_pa-x_*.json"))
        assert len(files) == 1

    def test_persist_window_parse_fallback(self, tmp_path):
        engine = Art5PrinciplesEngine(attestation_store_path=str(tmp_path), persist=True)
        engine._persist_attestation(_att5("not-a-date"))
        files = list(tmp_path.glob("attestation_art5_legitimacy_basis_pa-x_unknown.json"))
        assert len(files) == 1

    def test_persist_oserror_is_warned_not_raised(self, tmp_path):
        engine = Art5PrinciplesEngine(attestation_store_path=str(tmp_path), persist=True)
        future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        from unittest.mock import patch
        with patch("os.makedirs", side_effect=OSError("disk full")):
            engine._persist_attestation(_att5(future))  # must not raise

    def test_persist_none_path_is_noop(self):
        engine = Art5PrinciplesEngine(attestation_store_path=None, persist=True)
        engine._persist_attestation(_att5("2026-06-15T00:00:00+00:00"))  # no-op, no raise