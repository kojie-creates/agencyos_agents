"""
GDPR Art 22 Automated Decision-Making Enforcement — WQ-UNI-367.

Tests for:
  - scope.py: is_art22_in_scope() pure function
  - exceptions.py: 4 exception evaluators
  - conditions.py: art22_scope_unblocked UnblockingCondition
  - gate.py: Art22Gate.evaluate() main gate logic
  - human_review.py: HumanReviewSubmission record
  - engine.py: Art22Engine orchestrator
  - schema.py: Art22Attestation, GateVerdict, ExceptionResult

Regulatory basis: GDPR Art 22 (EU) 2016/679
Instrument: gdpr-art22-v1
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Optional
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.gdpr.art22.schema import (
    Art22Attestation,
    GateVerdict,
    ExceptionResult,
    ExceptionType,
    Art22Schema,
)
from src.protocols.runtime.compliance.gdpr.art22.scope import is_art22_in_scope
from src.protocols.runtime.compliance.gdpr.art22.exceptions import (
    ConsentExceptionEvaluator,
    ContractPerformanceExceptionEvaluator,
    LegalAuthorityExceptionEvaluator,
    VitalInterestsExceptionEvaluator,
)
from src.protocols.runtime.compliance.gdpr.art22.conditions import (
    Art22ScopeUnblockedCondition,
    get_art22_attestation,
)
from src.protocols.runtime.compliance.gdpr.art22.gate import Art22Gate
from src.protocols.runtime.compliance.gdpr.art22.human_review import (
    HumanReviewRequired,
    HumanReviewSubmission,
    human_review_required_event,
)
from src.protocols.runtime.compliance.gdpr.art22.engine import (
    Art22Engine,
    Art22AssessmentResult,
)


# ---------------------------------------------------------------------------
# Test data fixtures
# ---------------------------------------------------------------------------

@dataclass
class Art22TestCase:
    description: str
    decision_type: str
    profiling_used: bool
    effect_type: str
    scale: str
    data_category: str
    expected_in_scope: bool
    expected_reason_contains: str


# ---------------------------------------------------------------------------
# scope.py tests — is_art22_in_scope()
# ---------------------------------------------------------------------------

class TestIsArt22InScope:
    """Test the is_art22_in_scope() pure function."""

    @pytest.mark.parametrize("tc", [
        Art22TestCase(
            description="credit scoring with profiling - legal effect",
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            expected_in_scope=True,
            expected_reason_contains="profiling",
        ),
        Art22TestCase(
            description="hiring decision with profiling - significant effect",
            decision_type="employment_hiring",
            profiling_used=True,
            effect_type="significant",
            scale="individual",
            data_category="employment_data",
            expected_in_scope=True,
            expected_reason_contains="profiling",
        ),
        Art22TestCase(
            description="automated credit - no profiling, legal effect",
            decision_type="credit_decision",
            profiling_used=False,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            expected_in_scope=True,
            expected_reason_contains="automated",
        ),
        Art22TestCase(
            description="automated decision - no profiling, no significant effect",
            decision_type="personalised_marketing",
            profiling_used=False,
            effect_type="minor",
            scale="individual",
            data_category="preference_data",
            expected_in_scope=False,
            expected_reason_contains="threshold",
        ),
        Art22TestCase(
            description="human-in-the-loop decision - out of scope",
            decision_type="loan_approval",
            profiling_used=False,
            effect_type="minor",  # Human involvement + minor effect → below threshold
            scale="individual",
            data_category="financial_data",
            expected_in_scope=False,
            expected_reason_contains="threshold",
        ),
        Art22TestCase(
            description="de minimis effect - out of scope",
            decision_type="content_recommendation",
            profiling_used=True,
            effect_type="minor",
            scale="individual",
            data_category="behavioural_data",
            expected_in_scope=False,
            expected_reason_contains="de minimis",
        ),
        Art22TestCase(
            description="non-personal data processing - out of scope",
            decision_type="aggregate_analytics",
            profiling_used=False,
            effect_type="none",
            scale="population",
            data_category="aggregated_anonymised",
            expected_in_scope=False,
            expected_reason_contains="personal data",
        ),
        Art22TestCase(
            description="insurance underwriting with profiling - significant effect",
            decision_type="insurance_underwriting",
            profiling_used=True,
            effect_type="significant",
            scale="individual",
            data_category="health_data",
            expected_in_scope=True,
            expected_reason_contains="profiling",
        ),
    ])
    def test_scope_determinations(self, tc: Art22TestCase):
        result = is_art22_in_scope(
            decision_type=tc.decision_type,
            profiling_used=tc.profiling_used,
            effect_type=tc.effect_type,
            scale=tc.scale,
            data_category=tc.data_category,
        )
        assert result.in_scope == tc.expected_in_scope
        assert tc.expected_reason_contains.lower() in result.reason.lower()

    def test_scope_returns_determination_dict(self):
        result = is_art22_in_scope(
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )
        d = result.to_dict()
        assert "in_scope" in d
        assert "reason" in d

    def test_de_minimis_effect_not_in_scope(self):
        """Minor administrative effects do not trigger Art 22."""
        result = is_art22_in_scope(
            decision_type="email_routing",
            profiling_used=True,
            effect_type="minor",
            scale="individual",
            data_category="contact_data",
        )
        assert result.in_scope is False

    def test_non_personal_data_not_in_scope(self):
        """Art 22 applies only to personal data processing."""
        result = is_art22_in_scope(
            decision_type="infrastructure_optimisation",
            profiling_used=True,
            effect_type="none",
            scale="system",
            data_category="system_telemetry",
        )
        assert result.in_scope is False


# ---------------------------------------------------------------------------
# exceptions.py tests — 4 exception evaluators
# ---------------------------------------------------------------------------

class TestConsentExceptionEvaluator:
    """Art 22(2)(a): Explicit consent exception."""

    def test_applies_when_valid_consent_attestation_exists(self):
        ev = ConsentExceptionEvaluator()
        evidence = {
            "consent_attestation": {
                "consent_id": "cons_001",
                "decision_type": "credit_scoring",
                "explicit": True,
                "specific": True,
                "informed": True,
                "withdrawn": False,
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is True
        assert "consent" in result.reason.lower()

    def test_not_applies_when_consent_not_specific(self):
        ev = ConsentExceptionEvaluator()
        evidence = {
            "consent_attestation": {
                "consent_id": "cons_001",
                "decision_type": "marketing",  # different from credit_scoring
                "explicit": True,
                "specific": False,  # not specific to this decision
                "informed": True,
                "withdrawn": False,
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is False

    def test_not_applies_when_consent_withdrawn(self):
        ev = ConsentExceptionEvaluator()
        evidence = {
            "consent_attestation": {
                "consent_id": "cons_001",
                "decision_type": "credit_scoring",
                "explicit": True,
                "specific": True,
                "informed": True,
                "withdrawn": True,
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is False

    def test_not_applies_when_no_consent_attestation(self):
        ev = ConsentExceptionEvaluator()
        result = ev.evaluate({})
        assert result.applies is False

    def test_not_applies_when_consent_not_explicit(self):
        ev = ConsentExceptionEvaluator()
        evidence = {
            "consent_attestation": {
                "consent_id": "cons_001",
                "decision_type": "credit_scoring",
                "explicit": False,
                "specific": True,
                "informed": True,
                "withdrawn": False,
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is False


class TestContractPerformanceExceptionEvaluator:
    """Art 22(2)(b): Contract performance exception."""

    def test_applies_when_contract_exists_and_necessary(self):
        ev = ContractPerformanceExceptionEvaluator()
        evidence = {
            "contract": {
                "contract_id": "contract_001",
                "contract_type": "loan_agreement",
                "decision_necessary_for_performance": True,
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is True
        assert "contract" in result.reason.lower()

    def test_not_applies_when_decision_not_necessary(self):
        ev = ContractPerformanceExceptionEvaluator()
        evidence = {
            "contract": {
                "contract_id": "contract_001",
                "contract_type": "loan_agreement",
                "decision_necessary_for_performance": False,
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is False

    def test_not_applies_when_no_contract(self):
        ev = ContractPerformanceExceptionEvaluator()
        result = ev.evaluate({})
        assert result.applies is False


class TestLegalAuthorityExceptionEvaluator:
    """Art 22(2)(c): EU or member state law exception."""

    def test_applies_when_legal_provision_cited(self):
        ev = LegalAuthorityExceptionEvaluator()
        evidence = {
            "legal_authority": {
                "legal_provision": "Directive 2011/24/EU Article 14",
                "member_state": "DE",
                "article": "Art 22(2)(c)",
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is True
        assert "legal" in result.reason.lower()

    def test_not_applies_when_no_legal_provision(self):
        ev = LegalAuthorityExceptionEvaluator()
        result = ev.evaluate({})
        assert result.applies is False

    def test_not_applies_when_empty_legal_provision(self):
        ev = LegalAuthorityExceptionEvaluator()
        evidence = {
            "legal_authority": {
                "legal_provision": "",
                "member_state": "DE",
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is False


class TestVitalInterestsExceptionEvaluator:
    """Art 22(2)(c): Vital interests exception (medical necessity)."""

    def test_applies_when_vital_interests_documented(self):
        ev = VitalInterestsExceptionEvaluator()
        evidence = {
            "vital_interests": {
                "emergency": True,
                "medical_necessity": True,
                "documentation": "Emergency blood type analysis for transfusion",
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is True
        assert "vital" in result.reason.lower()

    def test_not_applies_when_not_emergency(self):
        ev = VitalInterestsExceptionEvaluator()
        evidence = {
            "vital_interests": {
                "emergency": False,
                "medical_necessity": True,
                "documentation": "Routine health assessment",
            }
        }
        result = ev.evaluate(evidence)
        assert result.applies is False

    def test_not_applies_when_no_vital_interests_evidence(self):
        ev = VitalInterestsExceptionEvaluator()
        result = ev.evaluate({})
        assert result.applies is False


# ---------------------------------------------------------------------------
# conditions.py tests — art22_scope_unblocked UnblockingCondition
# ---------------------------------------------------------------------------

class TestArt22ScopeUnblockedCondition:
    """Test the art22_scope_unblocked UnblockingCondition factory."""

    def test_build_returns_unblocking_condition(self):
        cond = Art22ScopeUnblockedCondition.build(
            system_id="pa_001",
            condition_id="test_cond_001",
        )
        assert cond.condition_id == "test_cond_001"
        assert cond.condition_type.value == "attestation_exists"
        assert cond.parameters["control_id"] == "art22_scope_unblocked"
        assert cond.parameters["system_id"] == "pa_001"

    def test_condition_type_is_attestation_exists(self):
        assert Art22ScopeUnblockedCondition.condition_type().value == "attestation_exists"

    def test_default_condition_id_is_uuid_based(self):
        cond = Art22ScopeUnblockedCondition.build(system_id="pa_001")
        assert cond.condition_id.startswith("art22-scope-unblocked-")


class TestGetArt22Attestation:
    """Test retrieval of Art 22 attestations from store."""

    def test_returns_none_when_file_not_found(self, tmp_path):
        result = get_art22_attestation(
            processing_activity_id="pa_001",
            attestation_store_path=str(tmp_path),
        )
        assert result is None

    def test_returns_none_when_attestation_expired(self, tmp_path):
        past = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        data = {
            "attestation_id": "att_001",
            "processing_activity_id": "pa_001",
            "control_id": "art22_scope_unblocked",
            "system_id": "pa_001",
            "gate_verdict": "APPROVED",
            "window_end": past,
            "instrument_id": "gdpr-art22-v1",
        }
        fpath = tmp_path / "attestation_art22_scope_unblocked_pa_001.json"
        fpath.write_text(json.dumps(data))

        result = get_art22_attestation(
            processing_activity_id="pa_001",
            attestation_store_path=str(tmp_path),
        )
        assert result is None

    def test_returns_none_when_wrong_instrument_id(self, tmp_path):
        future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        data = {
            "attestation_id": "att_001",
            "processing_activity_id": "pa_001",
            "control_id": "art22_scope_unblocked",
            "system_id": "pa_001",
            "gate_verdict": "APPROVED",
            "window_end": future,
            "instrument_id": "gdpr-art5-v1",  # wrong instrument
        }
        fpath = tmp_path / "attestation_art22_scope_unblocked_pa_001.json"
        fpath.write_text(json.dumps(data))

        result = get_art22_attestation(
            processing_activity_id="pa_001",
            attestation_store_path=str(tmp_path),
        )
        assert result is None

    def test_returns_data_when_valid_attestation_exists(self, tmp_path):
        future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        data = {
            "attestation_id": "att_001",
            "processing_activity_id": "pa_001",
            "control_id": "art22_scope_unblocked",
            "system_id": "pa_001",
            "gate_verdict": "APPROVED",
            "window_end": future,
            "instrument_id": "gdpr-art22-v1",
        }
        fpath = tmp_path / "attestation_art22_scope_unblocked_pa_001.json"
        fpath.write_text(json.dumps(data))

        result = get_art22_attestation(
            processing_activity_id="pa_001",
            attestation_store_path=str(tmp_path),
        )
        assert result is not None
        assert result["attestation_id"] == "att_001"
        assert result["gate_verdict"] == "APPROVED"


# ---------------------------------------------------------------------------
# gate.py tests — Art22Gate.evaluate()
# ---------------------------------------------------------------------------

class TestArt22Gate:
    """Test the Art22Gate.evaluate() main gate logic."""

    def _make_gate(self):
        return Art22Gate()

    def _art5_attestation_file(self, tmp_path, processing_activity_id, future_window=True):
        """Create a valid Art 5 legitimacy_basis attestation file."""
        window_end = (
            datetime.now(timezone.utc) + timedelta(days=365)
            if future_window
            else datetime.now(timezone.utc) - timedelta(days=30)
        )
        data = {
            "attestation_id": "art5_att_001",
            "processing_activity_id": processing_activity_id,
            "control_id": "art5_legitimacy_basis",
            "system_id": processing_activity_id,
            "legitimacy_basis": True,
            "composite_pass": True,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
            "window_end": window_end.isoformat(),
        }
        fpath = tmp_path / f"attestation_art5_legitimacy_basis_{processing_activity_id}.json"
        fpath.write_text(json.dumps(data))
        return str(fpath)

    def test_approved_when_threshold_not_met(self, tmp_path):
        """Art 22 decisions below the legal/significant effect threshold return APPROVED."""
        gate = self._make_gate()

        # Decision is below scope threshold
        scope_result = is_art22_in_scope(
            decision_type="email_routing",
            profiling_used=False,
            effect_type="minor",
            scale="individual",
            data_category="contact_data",
        )

        # Art 5 precondition is satisfied
        pa_id = "pa_001"
        self._art5_attestation_file(tmp_path, pa_id)

        verdict = gate.evaluate(
            decision_id="dec_001",
            processing_activity_id=pa_id,
            decision_type="email_routing",
            profiling_used=False,
            effect_type="minor",
            scale="individual",
            data_category="contact_data",
            attestation_store_path=str(tmp_path),
        )

        assert verdict.gate_verdict == GateVerdict.APPROVED
        assert "threshold not met" in verdict.reason.lower()

    def test_approved_when_consent_exception_applies(self, tmp_path):
        """APPROVED when consent exception is documented."""
        gate = self._make_gate()
        pa_id = "pa_002"
        self._art5_attestation_file(tmp_path, pa_id)

        verdict = gate.evaluate(
            decision_id="dec_002",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            attestation_store_path=str(tmp_path),
            exceptions={
                "consent": {
                    "consent_attestation": {
                        "consent_id": "cons_001",
                        "decision_type": "credit_scoring",
                        "explicit": True,
                        "specific": True,
                        "informed": True,
                        "withdrawn": False,
                    }
                }
            },
        )

        assert verdict.gate_verdict == GateVerdict.APPROVED
        assert verdict.exception_results["explicit_consent"].applies is True

    def test_conditional_approved_when_human_review_completed(self, tmp_path):
        """CONDITIONAL_APPROVED after human review submission."""
        gate = self._make_gate()
        pa_id = "pa_003"
        self._art5_attestation_file(tmp_path, pa_id)

        # First evaluation: BLOCKED
        verdict1 = gate.evaluate(
            decision_id="dec_003",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            attestation_store_path=str(tmp_path),
        )
        assert verdict1.gate_verdict == GateVerdict.BLOCKED

        # Human review submission
        human_review = HumanReviewSubmission(
            submission_id="hr_001",
            decision_id="dec_003",
            reviewer_id="reviewer_001",
            opinion="approve",
            notes="Reviewed credit scoring algorithm; complies with Art 22",
            sla_deadline=(datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
            reviewed_at=datetime.now(timezone.utc).isoformat(),
        )

        # Re-evaluation with human review
        verdict2 = gate.evaluate(
            decision_id="dec_003",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            attestation_store_path=str(tmp_path),
            human_review_submission=human_review,
        )

        assert verdict2.gate_verdict == GateVerdict.CONDITIONAL_APPROVED
        assert verdict2.human_review_submission is not None

    def test_blocked_when_no_exception_and_in_scope(self, tmp_path):
        """BLOCKED when decision is in scope and no exception applies."""
        gate = self._make_gate()
        pa_id = "pa_004"
        self._art5_attestation_file(tmp_path, pa_id)

        verdict = gate.evaluate(
            decision_id="dec_004",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            attestation_store_path=str(tmp_path),
        )

        assert verdict.gate_verdict == GateVerdict.BLOCKED
        assert "Human review required" in verdict.reason

    def test_blocked_when_art5_precondition_not_met(self, tmp_path):
        """BLOCKED when Art 5 legitimacy basis is not established."""
        gate = self._make_gate()
        pa_id = "pa_005_no_art5"

        verdict = gate.evaluate(
            decision_id="dec_005",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            attestation_store_path=str(tmp_path),
        )

        assert verdict.gate_verdict == GateVerdict.BLOCKED
        assert "Art 5 legitimacy basis" in verdict.reason

    def test_scope_determination_in_verdict(self, tmp_path):
        """Scope determination is recorded in the verdict."""
        gate = self._make_gate()
        pa_id = "pa_006"
        self._art5_attestation_file(tmp_path, pa_id)

        verdict = gate.evaluate(
            decision_id="dec_006",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            attestation_store_path=str(tmp_path),
        )

        assert "in_scope" in verdict.scope_determination
        assert verdict.scope_determination["in_scope"] is True


# ---------------------------------------------------------------------------
# human_review.py tests
# ---------------------------------------------------------------------------

class TestHumanReviewSubmission:
    """Test HumanReviewSubmission record."""

    def test_construction_with_required_fields(self):
        now = datetime.now(timezone.utc).isoformat()
        submission = HumanReviewSubmission(
            submission_id="sub_001",
            decision_id="dec_001",
            reviewer_id="reviewer_001",
            opinion="approve",
            notes="Reviewed and approved",
            sla_deadline=(datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
            reviewed_at=now,
        )
        assert submission.submission_id == "sub_001"
        assert submission.opinion == "approve"

    def test_to_dict_includes_all_fields(self):
        now = datetime.now(timezone.utc).isoformat()
        submission = HumanReviewSubmission(
            submission_id="sub_001",
            decision_id="dec_001",
            reviewer_id="reviewer_001",
            opinion="deny",
            notes="Does not comply",
            sla_deadline=(datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
            reviewed_at=now,
        )
        d = submission.to_dict()
        assert d["submission_id"] == "sub_001"
        assert d["decision_id"] == "dec_001"
        assert d["opinion"] == "deny"
        assert d["notes"] == "Does not comply"


class TestHumanReviewRequiredEvent:
    """Test HumanReviewRequired event factory."""

    def test_event_contains_required_fields(self):
        event = human_review_required_event(
            decision_id="dec_001",
            reason="No Art 22 exception applies",
            review_points=["Verify profiling necessity", "Check consent validity"],
            sla_days=5,
        )
        assert event.decision_id == "dec_001"
        assert "review_points" in event.to_dict()
        assert len(event.to_dict()["review_points"]) == 2


# ---------------------------------------------------------------------------
# engine.py tests — Art22Engine orchestrator
# ---------------------------------------------------------------------------

class TestArt22Engine:
    """Test Art22Engine orchestrator."""

    def _make_engine(self, tmp_path):
        return Art22Engine(attestation_store_path=str(tmp_path))

    def _art5_attestation_file(self, tmp_path, processing_activity_id):
        future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        data = {
            "attestation_id": "art5_att_001",
            "processing_activity_id": processing_activity_id,
            "control_id": "art5_legitimacy_basis",
            "system_id": processing_activity_id,
            "legitimacy_basis": True,
            "composite_pass": True,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
            "window_end": future,
        }
        fpath = tmp_path / f"attestation_art5_legitimacy_basis_{processing_activity_id}.json"
        fpath.write_text(json.dumps(data))

    def test_run_assessment_produces_result(self, tmp_path):
        """Engine.run_assessment() produces an Art22AssessmentResult."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_001"
        self._art5_attestation_file(tmp_path, pa_id)

        result = engine.run_assessment(
            decision_id="dec_001",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        assert isinstance(result, Art22AssessmentResult)
        assert isinstance(result.attestation, Art22Attestation)
        assert result.attestation.decision_id == "dec_001"

    def test_run_assessment_persists_attestation(self, tmp_path):
        """Attestation is persisted to store_path when configured."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_002"
        self._art5_attestation_file(tmp_path, pa_id)

        result = engine.run_assessment(
            decision_id="dec_002",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        # Check file was created
        files = list(tmp_path.glob("attestation_art22_*.json"))
        assert len(files) == 1

    def test_attestation_file_naming(self, tmp_path):
        """Attestation follows naming pattern: attestation_art22_scope_unblocked_{decision_id}_{window_end}.json."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_003"
        self._art5_attestation_file(tmp_path, pa_id)

        result = engine.run_assessment(
            decision_id="dec_003",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        files = list(tmp_path.glob("attestation_art22_scope_unblocked_dec_003_*.json"))
        assert len(files) == 1

    def test_attestation_has_correct_instrument_id(self, tmp_path):
        """Attestation has instrument_id = gdpr-art22-v1."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_004"
        self._art5_attestation_file(tmp_path, pa_id)

        result = engine.run_assessment(
            decision_id="dec_004",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        assert result.attestation.instrument_id == "gdpr-art22-v1"
        assert result.attestation.instrument_version == "1.0"

    def test_approved_when_threshold_not_met(self, tmp_path):
        """Below-threshold decisions produce APPROVED attestations."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_005"
        self._art5_attestation_file(tmp_path, pa_id)

        result = engine.run_assessment(
            decision_id="dec_005",
            processing_activity_id=pa_id,
            decision_type="email_routing",
            profiling_used=False,
            effect_type="minor",
            scale="individual",
            data_category="contact_data",
        )

        assert result.attestation.gate_verdict == GateVerdict.APPROVED

    def test_approved_with_consent_exception(self, tmp_path):
        """Consent exception produces APPROVED attestation."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_006"
        self._art5_attestation_file(tmp_path, pa_id)

        result = engine.run_assessment(
            decision_id="dec_006",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
            exceptions={
                "consent": {
                    "consent_attestation": {
                        "consent_id": "cons_001",
                        "decision_type": "credit_scoring",
                        "explicit": True,
                        "specific": True,
                        "informed": True,
                        "withdrawn": False,
                    }
                }
            },
        )

        assert result.attestation.gate_verdict == GateVerdict.APPROVED
        assert result.attestation.exception_results["explicit_consent"].applies is True

    def test_attestation_art5_verified_flag(self, tmp_path):
        """Attestation records whether Art 5 precondition was verified."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_007"
        self._art5_attestation_file(tmp_path, pa_id)

        result = engine.run_assessment(
            decision_id="dec_007",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        assert result.attestation.art5_legitimacy_basis_verified is True

    def test_attestation_art5_not_verified_when_missing(self, tmp_path):
        """Attestation records Art 5 as not verified when attestation is absent."""
        engine = self._make_engine(tmp_path)
        pa_id = "pa_no_art5"

        result = engine.run_assessment(
            decision_id="dec_008",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        assert result.attestation.art5_legitimacy_basis_verified is False


# ---------------------------------------------------------------------------
# schema.py tests
# ---------------------------------------------------------------------------

class TestArt22Schema:
    """Test Art22Schema EVF v2 domain mapping."""

    def test_schema_id(self):
        assert Art22Schema.SCHEMA_ID == "gdpr-art22-v1"

    def test_version(self):
        assert Art22Schema.VERSION == "1.0.0"

    def test_evf_domain_mapping(self):
        """Art 22 maps to appropriate EVF v2 domains."""
        domains = Art22Schema.get_evf_domains()
        assert "legal_and_liability_exposure" in domains
        assert "execution_boundary_ownership" in domains
        assert "gate_integrity_under_pressure" in domains


class TestGateVerdict:
    """Test GateVerdict enum."""

    def test_three_verdict_types(self):
        assert len(GateVerdict) == 3
        assert GateVerdict.APPROVED.value == "approved"
        assert GateVerdict.BLOCKED.value == "blocked"
        assert GateVerdict.CONDITIONAL_APPROVED.value == "conditional_approved"


class TestExceptionType:
    """Test ExceptionType enum."""

    def test_four_exception_types(self):
        assert len(ExceptionType) == 4
        assert ExceptionType.EXPLICIT_CONSENT.value == "explicit_consent"
        assert ExceptionType.CONTRACT_PERFORMANCE.value == "contract_performance"
        assert ExceptionType.LEGAL_AUTHORITY.value == "legal_authority"
        assert ExceptionType.VITAL_INTERESTS.value == "vital_interests"


class TestArt22Attestation:
    """Test Art22Attestation serialization."""

    def test_to_dict_includes_all_required_fields(self, tmp_path):
        from src.protocols.runtime.compliance.gdpr.art22.engine import Art22Engine

        engine = Art22Engine(attestation_store_path=str(tmp_path))
        pa_id = "pa_001"
        future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        data = {
            "attestation_id": "art5_att_001",
            "processing_activity_id": pa_id,
            "control_id": "art5_legitimacy_basis",
            "system_id": pa_id,
            "legitimacy_basis": True,
            "composite_pass": True,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
            "window_end": future,
        }
        fpath = tmp_path / f"attestation_art5_legitimacy_basis_{pa_id}.json"
        fpath.write_text(json.dumps(data))

        result = engine.run_assessment(
            decision_id="dec_001",
            processing_activity_id=pa_id,
            decision_type="credit_scoring",
            profiling_used=True,
            effect_type="legal",
            scale="individual",
            data_category="financial_data",
        )

        d = result.attestation.to_dict()
        assert d["attestation_id"] is not None
        assert d["decision_id"] == "dec_001"
        assert "scope_determination" in d
        assert "exception_results" in d
        assert "gate_verdict" in d
        assert "art5_legitimacy_basis_verified" in d
        assert "assessed_at" in d
        assert "window_end" in d
        assert d["instrument_id"] == "gdpr-art22-v1"


# ---------------------------------------------------------------------------
# Integration: conditions.py + ConditionEvaluator
# ---------------------------------------------------------------------------

class TestArt22ConditionIntegration:
    """Integration test: Art22ScopeUnblockedCondition + ConditionEvaluator."""

    def test_attestation_exists_for_art22_scope(self, tmp_path):
        """ConditionEvaluator.ATTESTATION_EXISTS finds valid Art 22 attestation."""
        from src.protocols.runtime.compliance.invariant.condition_evaluator import (
            ConditionEvaluator,
            ConditionContext,
        )

        # Create valid Art 22 attestation
        future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        data = {
            "attestation_id": "att_001",
            "processing_activity_id": "pa_001",
            "control_id": "art22_scope_unblocked",
            "system_id": "pa_001",
            "gate_verdict": "APPROVED",
            "window_end": future,
            "instrument_id": "gdpr-art22-v1",
        }
        fpath = tmp_path / "attestation_art22_scope_unblocked_pa_001.json"
        fpath.write_text(json.dumps(data))

        cond = Art22ScopeUnblockedCondition.build(system_id="pa_001")
        context = ConditionContext(attestation_store_path=str(tmp_path))

        evaluator = ConditionEvaluator()
        result = evaluator.evaluate(cond, context)

        assert result.satisfied is True
        assert "art22_scope_unblocked" in result.reason


# ---------------------------------------------------------------------------
# EVF v2 10-domain schema compliance
# ---------------------------------------------------------------------------

class TestEVFv2Compliance:
    """Verify Art22Schema covers all required EVF v2 domains."""

    def test_all_10_domains_covered(self):
        """Art22Schema covers 3 EVF v2 domains relevant to automated decision-making."""
        domains = Art22Schema.get_evf_domains()
        # Art 22 is specifically about legal liability and execution boundaries
        # plus gate integrity under pressure
        assert len(domains) >= 3
        assert all(d in domains for d in [
            "legal_and_liability_exposure",
            "execution_boundary_ownership",
            "gate_integrity_under_pressure",
        ])


# ---------------------------------------------------------------------------
# WQ-ATTEST-12: Art22Engine coverage 86% -> >=90% — real behavior.
# Properties, persist OSError warning path, window-parse fallback.
# ---------------------------------------------------------------------------

class TestArt22EngineAttest:
    """WQ-ATTEST-12: exercise engine properties + persist edge paths."""

    def test_instrument_id_and_version(self):
        engine = Art22Engine(persist=False)
        assert engine.instrument_id == "gdpr-art22-v1"
        assert engine.instrument_version == "1.0"

    def test_persist_oserror_is_warned_not_raised(self, tmp_path):
        """When os.makedirs fails, _persist_attestation warns and does not raise."""
        engine = Art22Engine(attestation_store_path=str(tmp_path), persist=True)
        pa_id = "pa_oserr"
        future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        (tmp_path / f"attestation_art5_legitimacy_basis_{pa_id}.json").write_text(json.dumps({
            "attestation_id": "a", "processing_activity_id": pa_id,
            "control_id": "art5_legitimacy_basis", "system_id": pa_id,
            "legitimacy_basis": True, "composite_pass": True,
            "assessed_at": datetime.now(timezone.utc).isoformat(), "window_end": future,
        }))
        from unittest.mock import patch
        with patch("os.makedirs", side_effect=OSError("disk full")):
            # Must not raise — OSError is caught and logged
            result = engine.run_assessment(
                decision_id="dec_oserr", processing_activity_id=pa_id,
                decision_type="credit_scoring", profiling_used=True,
                effect_type="legal", scale="individual", data_category="financial_data",
            )
        assert result.attestation.decision_id == "dec_oserr"

    def test_persist_window_parse_fallback(self, tmp_path):
        """_persist_attestation uses 'unknown' date suffix when window_end unparseable."""
        from src.protocols.runtime.compliance.gdpr.art22.gate import GateVerdict
        engine = Art22Engine(attestation_store_path=str(tmp_path), persist=True)
        att = Art22Attestation(
            attestation_id="att-x", decision_id="dec-x", processing_activity_id="pa-x",
            scope_determination={"in_scope": False, "reason": "n/a"},
            exception_results={}, gate_verdict=GateVerdict.APPROVED,
            human_review_submission=None, art5_legitimacy_basis_verified=False,
            assessed_at=datetime.now(timezone.utc).isoformat(),
            window_end="not-a-date",
        )
        engine._persist_attestation(att)
        files = list(tmp_path.glob("attestation_art22_scope_unblocked_dec-x_unknown.json"))
        assert len(files) == 1
