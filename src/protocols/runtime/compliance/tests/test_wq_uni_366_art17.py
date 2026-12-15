"""
GDPR Art 17 Right to Erasure — Test Suite — WQ-UNI-366.

TDD: Tests written first, implementation follows.
Covers:
  - ErasureRequest lifecycle (RECEIVED → EVALUATION → ERASURE/REFUSAL)
  - Five Art 17(3) refusal grounds independently evaluated
  - Non-atomic cascading erasure with per-store status tracking
  - StorageLimitationBreach event subscription (Art 5 integration)
  - 72h SLA enforcement with LateErasureAlert
  - Two attestation types: ErasureAttestation, ErasureRefusalAttestation
  - EVF v2 10-domain schema compliance

Regulatory basis: GDPR Art 17 (EU) 2016/679
Instrument: gdpr-art17-v1
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Optional

import pytest

from src.protocols.runtime.compliance.gdpr.art17 import (
    # Schema
    ErasureAttestation,
    ErasureRefusalAttestation,
    StoreErasureStatus,
    ErasureRequest,
    ErasurePhase,
    ErasureRequestTrigger,
    # Grounds
    RefusalGround,
    GroundEvaluationResult,
    FreedomOfExpressionEvaluator,
    LegalObligationEvaluator,
    PublicInterestEvaluator,
    PublicHealthEvaluator,
    ArchivingResearchEvaluator,
    # Erasure engine
    CascadingErasureEngine,
    StoreErasureCommand,
    # Lifecycle
    Art17LifecycleStateMachine,
    LateErasureAlert,
    # Event handlers
    StorageLimitationBreachHandler,
    # Engine
    Art17Engine,
    Art17EngineResult,
)
from src.protocols.runtime.compliance.gdpr.art5.events import StorageLimitationBreach


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _days_hence(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def _hours_hence(hours: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


# ---------------------------------------------------------------------------
# schema.py tests
# ---------------------------------------------------------------------------

class TestStoreErasureStatus:
    def test_pending_value(self):
        assert StoreErasureStatus.PENDING.value == "pending"

    def test_erased_value(self):
        assert StoreErasureStatus.ERASED.value == "erased"

    def test_failed_value(self):
        assert StoreErasureStatus.FAILED.value == "failed"

    def test_not_found_value(self):
        assert StoreErasureStatus.NOT_FOUND.value == "not_found"


class TestErasureRequest:
    def test_creates_with_received_phase(self):
        req = ErasureRequest(
            request_id="req_001",
            data_subject_id="actor_123",
            triggered_by=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            request_received_at=_now(),
        )
        assert req.phase == ErasurePhase.REQUEST_RECEIVED
        assert req.data_subject_id == "actor_123"
        assert req.refusal_ground_results == {}

    def test_add_refusal_ground_result(self):
        req = ErasureRequest(
            request_id="req_002",
            data_subject_id="actor_456",
            triggered_by=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            request_received_at=_now(),
        )
        result = GroundEvaluationResult(
            ground=RefusalGround.FREEDOM_OF_EXPRESSION,
            applies=False,
            reason="Not a journalist",
            supporting_evidence=[],
        )
        req = req.add_ground_result(result)
        assert req.refusal_ground_results[RefusalGround.FREEDOM_OF_EXPRESSION] == result

    def test_per_store_status_empty_by_default(self):
        req = ErasureRequest(
            request_id="req_003",
            data_subject_id="actor_789",
            triggered_by=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            request_received_at=_now(),
        )
        assert req.per_store_status == {}

    def test_add_per_store_status(self):
        req = ErasureRequest(
            request_id="req_004",
            data_subject_id="actor_101",
            triggered_by=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            request_received_at=_now(),
        )
        req = req.add_store_status("store_alpha", StoreErasureStatus.PENDING)
        assert req.per_store_status["store_alpha"] == StoreErasureStatus.PENDING

    def test_to_dict_roundtrip(self):
        req = ErasureRequest(
            request_id="req_005",
            data_subject_id="actor_202",
            triggered_by=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            request_received_at=_now(),
        )
        d = req.to_dict()
        assert d["request_id"] == "req_005"
        assert d["data_subject_id"] == "actor_202"
        assert d["phase"] == "request_received"


class TestErasureAttestation:
    def test_attestation_fields(self):
        store_status = {"store_a": StoreErasureStatus.ERASED.value}
        att = ErasureAttestation(
            attestation_id="att_001",
            erasure_request_id="req_001",
            data_subject_id="actor_123",
            data_categories_erased=["personal_data", "contact_info"],
            per_store_status=store_status,
            erasure_completed_at=_now(),
            refused=False,
            assessed_at=_now(),
            window_end=_days_hence(365),
        )
        assert att.instrument_id == "gdpr-art17-v1"
        assert att.instrument_version == "1.0"
        assert att.refused is False
        assert att.data_categories_erased == ["personal_data", "contact_info"]

    def test_attestation_to_dict(self):
        store_status = {"store_a": StoreErasureStatus.ERASED.value}
        att = ErasureAttestation(
            attestation_id="att_002",
            erasure_request_id="req_002",
            data_subject_id="actor_456",
            data_categories_erased=["health_data"],
            per_store_status=store_status,
            erasure_completed_at=_now(),
            refused=False,
            assessed_at=_now(),
            window_end=_days_hence(365),
        )
        d = att.to_dict()
        assert d["instrument_id"] == "gdpr-art17-v1"
        assert d["refused"] is False
        assert d["per_store_status"]["store_a"] == "erased"


class TestErasureRefusalAttestation:
    def test_refusal_attestation_fields(self):
        att = ErasureRefusalAttestation(
            attestation_id="att_r_001",
            erasure_request_id="req_r_001",
            data_subject_id="actor_789",
            applicable_grounds=[RefusalGround.LEGAL_OBLIGATION.value],
            refusal_justification="Processing required by EU law",
            refusal_notice_sent_at=_now(),
            assessed_at=_now(),
            window_end=_days_hence(365),
        )
        assert att.refused is True
        assert RefusalGround.LEGAL_OBLIGATION.value in att.applicable_grounds

    def test_refusal_attestation_to_dict(self):
        att = ErasureRefusalAttestation(
            attestation_id="att_r_002",
            erasure_request_id="req_r_002",
            data_subject_id="actor_abc",
            applicable_grounds=[RefusalGround.PUBLIC_INTEREST.value],
            refusal_justification="Official authority mandate",
            refusal_notice_sent_at=None,
            assessed_at=_now(),
            window_end=_days_hence(365),
        )
        d = att.to_dict()
        assert d["refused"] is True
        assert d["refusal_notice_sent_at"] is None


class TestLateErasureAlert:
    def test_late_erasure_alert_fields(self):
        alert = LateErasureAlert(
            erasure_request_id="req_001",
            sla_deadline=_hours_hence(-1),  # 1 hour past
            alert_emitted_at=_now(),
        )
        assert alert.event_type == "late_erasure_alert"
        assert alert.erasure_request_id == "req_001"

    def test_late_erasure_alert_to_dict(self):
        alert = LateErasureAlert(
            erasure_request_id="req_002",
            sla_deadline=_hours_hence(-2),
            alert_emitted_at=_now(),
        )
        d = alert.to_dict()
        assert d["event_type"] == "late_erasure_alert"
        assert "sla_deadline" in d


# ---------------------------------------------------------------------------
# grounds.py tests — five Art 17(3) refusal ground evaluators
# ---------------------------------------------------------------------------

class TestFreedomOfExpressionEvaluator:
    def test_does_not_apply_when_not_journalist(self):
        ev = FreedomOfExpressionEvaluator()
        result = ev.evaluate({
            "is_journalist": False,
            "public_interest_justification": None,
        })
        assert result.applies is False
        assert "not a journalist" in result.reason.lower()

    def test_does_not_apply_when_no_public_interest(self):
        ev = FreedomOfExpressionEvaluator()
        result = ev.evaluate({
            "is_journalist": True,
            "public_interest_justification": None,
        })
        assert result.applies is False

    def test_applies_when_journalist_with_public_interest(self):
        ev = FreedomOfExpressionEvaluator()
        result = ev.evaluate({
            "is_journalist": True,
            "public_interest_justification": "National election coverage",
        })
        assert result.applies is True
        assert "journalist" in result.reason.lower()

    def test_evidence_collected(self):
        ev = FreedomOfExpressionEvaluator()
        result = ev.evaluate({
            "is_journalist": True,
            "public_interest_justification": "Whistleblower story",
        })
        assert len(result.supporting_evidence) >= 2


class TestLegalObligationEvaluator:
    def test_does_not_apply_without_legal_provision(self):
        ev = LegalObligationEvaluator()
        result = ev.evaluate({})
        assert result.applies is False

    def test_does_not_apply_without_eu_or_national_flag(self):
        ev = LegalObligationEvaluator()
        result = ev.evaluate({"legal_provision_cited": "some provision"})
        assert result.applies is False

    def test_applies_with_eu_legal_provision(self):
        ev = LegalObligationEvaluator()
        result = ev.evaluate({
            "legal_provision_cited": "EU Directive 2016/680",
            "is_eu_or_national_law": True,
        })
        assert result.applies is True
        assert "EU" in result.reason or "national" in result.reason.lower()


class TestPublicInterestEvaluator:
    def test_does_not_apply_without_official_authority(self):
        ev = PublicInterestEvaluator()
        result = ev.evaluate({})
        assert result.applies is False

    def test_does_not_apply_without_legal_basis(self):
        ev = PublicInterestEvaluator()
        result = ev.evaluate({
            "official_authority_designation": "National regulator",
        })
        assert result.applies is False

    def test_applies_with_authority_and_legal_basis(self):
        ev = PublicInterestEvaluator()
        result = ev.evaluate({
            "official_authority_designation": "Data protection authority",
            "legal_basis": "EU Regulation 2016/679 Art 6(1)(e)",
        })
        assert result.applies is True


class TestPublicHealthEvaluator:
    def test_does_not_apply_without_public_health_authority(self):
        ev = PublicHealthEvaluator()
        result = ev.evaluate({})
        assert result.applies is False

    def test_does_not_apply_without_mandate(self):
        ev = PublicHealthEvaluator()
        result = ev.evaluate({
            "public_health_authority_mandate": "WHO guidelines",
        })
        assert result.applies is False

    def test_applies_with_authority_and_mandate(self):
        ev = PublicHealthEvaluator()
        result = ev.evaluate({
            "public_health_authority_mandate": "EU Health Authority mandate",
            "public_interest_test": "epidemic response",
        })
        assert result.applies is True


class TestArchivingResearchEvaluator:
    def test_does_not_apply_without_research_institution(self):
        ev = ArchivingResearchEvaluator()
        result = ev.evaluate({})
        assert result.applies is False

    def test_does_not_apply_without_public_interest_test(self):
        ev = ArchivingResearchEvaluator()
        result = ev.evaluate({
            "research_institution_status": "EU university",
        })
        assert result.applies is False

    def test_applies_with_institution_and_public_interest(self):
        ev = ArchivingResearchEvaluator()
        result = ev.evaluate({
            "research_institution_status": "EU university",
            "public_interest_test": "historical research",
        })
        assert result.applies is True


# ---------------------------------------------------------------------------
# erasure_engine.py tests — cascading erasure with per-store tracking
# ---------------------------------------------------------------------------

class TestCascadingErasureEngine:
    def test_single_store_erased(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_001",
            store_ids=["store_a"],
        )
        assert result.erasure_request_id == "req_001"
        assert result.per_store_status["store_a"] == StoreErasureStatus.PENDING
        assert result.is_complete is False  # async, starts PENDING

    def test_all_stores_pending_at_start(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_002",
            store_ids=["store_a", "store_b", "store_c"],
        )
        assert result.per_store_status["store_a"] == StoreErasureStatus.PENDING
        assert result.per_store_status["store_b"] == StoreErasureStatus.PENDING
        assert result.per_store_status["store_c"] == StoreErasureStatus.PENDING

    def test_update_store_status(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_003",
            store_ids=["store_x"],
        )
        updated = engine.update_store_status("req_003", "store_x", StoreErasureStatus.ERASED)
        assert updated.per_store_status["store_x"] == StoreErasureStatus.ERASED

    def test_update_not_found(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_004",
            store_ids=["store_y"],
        )
        updated = engine.update_store_status("req_004", "store_y", StoreErasureStatus.NOT_FOUND)
        assert updated.per_store_status["store_y"] == StoreErasureStatus.NOT_FOUND

    def test_update_failed_store(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_005",
            store_ids=["store_z"],
        )
        updated = engine.update_store_status("req_005", "store_z", StoreErasureStatus.FAILED)
        assert updated.per_store_status["store_z"] == StoreErasureStatus.FAILED

    def test_completion_check_all_erased(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_006",
            store_ids=["store_m", "store_n"],
        )
        result = engine.update_store_status("req_006", "store_m", StoreErasureStatus.ERASED)
        result = engine.update_store_status("req_006", "store_n", StoreErasureStatus.ERASED)
        assert result.is_complete is True
        assert result.all_successful is True

    def test_completion_check_with_not_found(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_007",
            store_ids=["store_p", "store_q"],
        )
        result = engine.update_store_status("req_007", "store_p", StoreErasureStatus.ERASED)
        result = engine.update_store_status("req_007", "store_q", StoreErasureStatus.NOT_FOUND)
        assert result.is_complete is True
        assert result.all_successful is True

    def test_completion_check_with_failed_store(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_008",
            store_ids=["store_r", "store_s"],
        )
        result = engine.update_store_status("req_008", "store_r", StoreErasureStatus.ERASED)
        result = engine.update_store_status("req_008", "store_s", StoreErasureStatus.FAILED)
        assert result.is_complete is True
        assert result.all_successful is False  # FAILED means not fully successful

    def test_unknown_store_rejected(self):
        engine = CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id="req_009",
            store_ids=["store_t"],
        )
        with pytest.raises(ValueError, match="not found"):
            engine.update_store_status("req_009", "store_unknown", StoreErasureStatus.ERASED)


# ---------------------------------------------------------------------------
# lifecycle.py tests — four-phase state machine
# ---------------------------------------------------------------------------

class TestArt17LifecycleStateMachine:
    def test_initial_phase_request_received(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_001",
            data_subject_id="actor_001",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        assert sm.phase == ErasurePhase.REQUEST_RECEIVED
        assert sm.request_id == "req_lifecycle_001"

    def test_transition_to_refusal_grounds_evaluation(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_002",
            data_subject_id="actor_002",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        assert sm.phase == ErasurePhase.REFUSAL_GROUNDS_EVALUATION

    def test_transition_to_execute_erasure_when_no_refusal_grounds(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_003",
            data_subject_id="actor_003",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        sm.transition_to_erasure_or_refusal(all_grounds_apply=False)
        assert sm.phase == ErasurePhase.EXECUTE_ERASURE

    def test_transition_to_refusal_decision_when_refusal_ground_applies(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_004",
            data_subject_id="actor_004",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        sm.transition_to_erasure_or_refusal(all_grounds_apply=True)
        assert sm.phase == ErasurePhase.REFUSAL_DECISION

    def test_complete_erasure_phase(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_005",
            data_subject_id="actor_005",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        sm.transition_to_erasure_or_refusal(all_grounds_apply=False)
        sm.complete_erasure(
            per_store_status={"store_a": StoreErasureStatus.ERASED},
            data_categories_erased=["personal_data"],
        )
        assert sm.phase == ErasurePhase.REQUEST_RECEIVED  # resets but erasure_complete=True
        assert sm.erasure_complete is True

    def test_complete_refusal_phase(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_006",
            data_subject_id="actor_006",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        sm.transition_to_erasure_or_refusal(all_grounds_apply=True)
        sm.complete_refusal(
            applicable_grounds=[RefusalGround.FREEDOM_OF_EXPRESSION],
            refusal_justification="Journalistic exemption applies",
        )
        assert sm.phase == ErasurePhase.REQUEST_RECEIVED
        assert sm.refusal_complete is True

    def test_sla_check_not_late_within_window(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_007",
            data_subject_id="actor_007",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        # Within 72 hours
        alert = sm.check_sla(validation_completed_at=_hours_hence(-48))
        assert alert is None

    def test_sla_check_late_after_72h(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_008",
            data_subject_id="actor_008",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        sm.transition_to_evaluation()
        alert = sm.check_sla(validation_completed_at=_hours_hence(-73))
        assert alert is not None
        assert isinstance(alert, LateErasureAlert)
        assert alert.erasure_request_id == "req_lifecycle_008"

    def test_proactive_trigger_from_storage_breach(self):
        sm = Art17LifecycleStateMachine(
            request_id="req_lifecycle_009",
            data_subject_id="actor_009",
            trigger=ErasureRequestTrigger.ART5_STORAGE_BREACH,
        )
        assert sm.trigger == ErasureRequestTrigger.ART5_STORAGE_BREACH
        assert sm.phase == ErasurePhase.REQUEST_RECEIVED


# ---------------------------------------------------------------------------
# event_handlers.py tests — StorageLimitationBreach subscription
# ---------------------------------------------------------------------------

class TestStorageLimitationBreachHandler:
    def test_handler_creates_request_from_breach_event(self):
        handler = StorageLimitationBreachHandler()
        breach = StorageLimitationBreach(
            processing_activity_id="act_breach_001",
            retention_days=400,
            policy_limit_days=365,
            breach_detected_at=_now(),
        )
        req = handler.handle_storage_limitation_breach(breach)
        assert req.triggered_by == ErasureRequestTrigger.ART5_STORAGE_BREACH
        assert req.processing_activity_id == "act_breach_001"
        # Stub: actor_breach_ + processing_activity_id = "actor_breach_act_breach_001"
        assert req.data_subject_id == "actor_breach_act_breach_001"
        assert req.phase == ErasurePhase.REQUEST_RECEIVED

    def test_handler_accumulates_breach_events(self):
        handler = StorageLimitationBreachHandler()
        breach1 = StorageLimitationBreach(
            processing_activity_id="act_breach_002",
            retention_days=500,
            policy_limit_days=365,
            breach_detected_at=_now(),
        )
        breach2 = StorageLimitationBreach(
            processing_activity_id="act_breach_003",
            retention_days=600,
            policy_limit_days=365,
            breach_detected_at=_now(),
        )
        req1 = handler.handle_storage_limitation_breach(breach1)
        req2 = handler.handle_storage_limitation_breach(breach2)
        assert req1.request_id != req2.request_id


# ---------------------------------------------------------------------------
# engine.py tests — Art17Engine orchestration
# ---------------------------------------------------------------------------

class TestArt17Engine:
    def test_submit_erasure_request_data_subject(self):
        engine = Art17Engine()
        result = engine.submit_erasure_request(
            data_subject_id="actor_engine_001",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        assert result.erasure_request is not None
        assert result.erasure_request.phase == ErasurePhase.REQUEST_RECEIVED
        assert result.erasure_attestation is None  # not complete yet

    def test_submit_erasure_request_from_breach(self):
        engine = Art17Engine()
        breach = StorageLimitationBreach(
            processing_activity_id="act_engine_001",
            retention_days=500,
            policy_limit_days=365,
            breach_detected_at=_now(),
        )
        result = engine.submit_from_art5_breach(breach)
        assert result.erasure_request.triggered_by == ErasureRequestTrigger.ART5_STORAGE_BREACH
        assert result.erasure_request.processing_activity_id == "act_engine_001"

    def test_evaluate_refusal_grounds_all_not_apply(self):
        engine = Art17Engine()
        result = engine.submit_erasure_request(
            data_subject_id="actor_engine_002",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        req_id = result.erasure_request.request_id

        # All grounds do not apply
        evaluations = {
            RefusalGround.FREEDOM_OF_EXPRESSION: GroundEvaluationResult(
                ground=RefusalGround.FREEDOM_OF_EXPRESSION,
                applies=False,
                reason="Not a journalist",
                supporting_evidence=[],
            ),
            RefusalGround.LEGAL_OBLIGATION: GroundEvaluationResult(
                ground=RefusalGround.LEGAL_OBLIGATION,
                applies=False,
                reason="No legal obligation",
                supporting_evidence=[],
            ),
            RefusalGround.PUBLIC_INTEREST: GroundEvaluationResult(
                ground=RefusalGround.PUBLIC_INTEREST,
                applies=False,
                reason="No public interest",
                supporting_evidence=[],
            ),
            RefusalGround.PUBLIC_HEALTH: GroundEvaluationResult(
                ground=RefusalGround.PUBLIC_HEALTH,
                applies=False,
                reason="No public health ground",
                supporting_evidence=[],
            ),
            RefusalGround.ARCHIVING_RESEARCH: GroundEvaluationResult(
                ground=RefusalGround.ARCHIVING_RESEARCH,
                applies=False,
                reason="Not archiving/research",
                supporting_evidence=[],
            ),
        }

        result2 = engine.evaluate_refusal_grounds(req_id, evaluations)
        assert result2.next_phase == ErasurePhase.EXECUTE_ERASURE

    def test_evaluate_refusal_grounds_one_applies(self):
        engine = Art17Engine()
        result = engine.submit_erasure_request(
            data_subject_id="actor_engine_003",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        req_id = result.erasure_request.request_id

        evaluations = {
            RefusalGround.FREEDOM_OF_EXPRESSION: GroundEvaluationResult(
                ground=RefusalGround.FREEDOM_OF_EXPRESSION,
                applies=False,
                reason="Not a journalist",
                supporting_evidence=[],
            ),
            RefusalGround.LEGAL_OBLIGATION: GroundEvaluationResult(
                ground=RefusalGround.LEGAL_OBLIGATION,
                applies=True,
                reason="EU Directive requires retention",
                supporting_evidence=["EU Directive 2016/680 Art 12"],
            ),
            RefusalGround.PUBLIC_INTEREST: GroundEvaluationResult(
                ground=RefusalGround.PUBLIC_INTEREST,
                applies=False,
                reason="No public interest",
                supporting_evidence=[],
            ),
            RefusalGround.PUBLIC_HEALTH: GroundEvaluationResult(
                ground=RefusalGround.PUBLIC_HEALTH,
                applies=False,
                reason="No public health ground",
                supporting_evidence=[],
            ),
            RefusalGround.ARCHIVING_RESEARCH: GroundEvaluationResult(
                ground=RefusalGround.ARCHIVING_RESEARCH,
                applies=False,
                reason="Not archiving/research",
                supporting_evidence=[],
            ),
        }

        result2 = engine.evaluate_refusal_grounds(req_id, evaluations)
        assert result2.next_phase == ErasurePhase.REFUSAL_DECISION
        assert result2.refusal_attestation is not None

    def test_execute_erasure_flow(self):
        engine = Art17Engine()
        result = engine.submit_erasure_request(
            data_subject_id="actor_engine_004",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        req_id = result.erasure_request.request_id

        # Proceed to erasure (all grounds don't apply)
        evaluations = {
            g: GroundEvaluationResult(ground=g, applies=False, reason="N/A", supporting_evidence=[])
            for g in RefusalGround
        }
        engine.evaluate_refusal_grounds(req_id, evaluations)

        # Execute erasure across stores
        result3 = engine.execute_erasure(req_id, store_ids=["store_1", "store_2"])
        assert result3.erasure_request.phase == ErasurePhase.EXECUTE_ERASURE

        # Update store statuses to complete
        engine.update_store_status(req_id, "store_1", StoreErasureStatus.ERASED)
        final_result = engine.update_store_status(req_id, "store_2", StoreErasureStatus.ERASED)
        assert final_result.erasure_request.phase == ErasurePhase.EXECUTE_ERASURE
        assert final_result.erasure_attestation is not None

    def test_refusal_flow_produces_refusal_attestation(self):
        engine = Art17Engine()
        result = engine.submit_erasure_request(
            data_subject_id="actor_engine_005",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        req_id = result.erasure_request.request_id

        evaluations = {
            RefusalGround.FREEDOM_OF_EXPRESSION: GroundEvaluationResult(
                ground=RefusalGround.FREEDOM_OF_EXPRESSION,
                applies=True,
                reason="Journalistic exemption",
                supporting_evidence=["Press card ID 12345"],
            ),
            RefusalGround.LEGAL_OBLIGATION: GroundEvaluationResult(
                ground=RefusalGround.LEGAL_OBLIGATION,
                applies=False,
                reason="No legal obligation",
                supporting_evidence=[],
            ),
            RefusalGround.PUBLIC_INTEREST: GroundEvaluationResult(
                ground=RefusalGround.PUBLIC_INTEREST,
                applies=False,
                reason="No public interest",
                supporting_evidence=[],
            ),
            RefusalGround.PUBLIC_HEALTH: GroundEvaluationResult(
                ground=RefusalGround.PUBLIC_HEALTH,
                applies=False,
                reason="No public health ground",
                supporting_evidence=[],
            ),
            RefusalGround.ARCHIVING_RESEARCH: GroundEvaluationResult(
                ground=RefusalGround.ARCHIVING_RESEARCH,
                applies=False,
                reason="Not archiving/research",
                supporting_evidence=[],
            ),
        }

        result2 = engine.evaluate_refusal_grounds(req_id, evaluations)
        assert result2.refusal_attestation is not None
        assert result2.refusal_attestation.refused is True
        assert RefusalGround.FREEDOM_OF_EXPRESSION.value in result2.refusal_attestation.applicable_grounds

    def test_art17_engine_result_fields(self):
        engine = Art17Engine()
        result = engine.submit_erasure_request(
            data_subject_id="actor_engine_006",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
        )
        assert isinstance(result, Art17EngineResult)
        assert result.erasure_request is not None
        assert result.erasure_attestation is None
        assert result.refusal_attestation is None
        assert result.breach_events == []

    def test_engine_instrument_id(self):
        engine = Art17Engine()
        assert engine.instrument_id == "gdpr-art17-v1"
        assert engine.instrument_version == "1.0"

    def test_thread_safety(self):
        import concurrent.futures
        engine = Art17Engine()
        results = []

        def submit_request(i: int):
            result = engine.submit_erasure_request(
                data_subject_id=f"actor_thread_{i}",
                trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            )
            return result

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(submit_request, i) for i in range(20)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        assert len(results) == 20
        request_ids = {r.erasure_request.request_id for r in results}
        assert len(request_ids) == 20  # all unique
