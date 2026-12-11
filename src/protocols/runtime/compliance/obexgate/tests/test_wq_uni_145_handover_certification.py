# WQ-UNI-145
"""
Tests for WQ-UNI-145 — Handover Certification Engine.

Covers:
    - Certification granted when all mandatory criteria satisfied.
    - Certification denied when any mandatory criterion fails.
    - Partial completion tracked (criteria_failed populated).
    - Certifier identity bound from production and field signoff records.
    - Audit record produced.
    - Event emitted: gate_2_handover_verdict_produced.
"""
from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, ANY

from src.protocols.runtime.compliance.obexgate.gate2_handover_engine import (
    HandoverCertificationVerdict,
    HandoverCertificationEngine,
    HandoverCriteriaResolver,
    HandoverAuditRecord,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_session() -> MagicMock:
    session = MagicMock()
    session.session_id = str(uuid.uuid4())
    session.system_id = "test-system"
    session.field_values = {}
    return session


@pytest.fixture
def mock_production_signoff() -> MagicMock:
    record = MagicMock()
    record.actor_id = "production-actor"
    record.signed_off_at = datetime.now(timezone.utc).isoformat()
    return record


@pytest.fixture
def mock_field_acknowledgment() -> MagicMock:
    record = MagicMock()
    record.actor_id = "field-actor"
    record.acknowledged_at = datetime.now(timezone.utc).isoformat()
    return record


@pytest.fixture
def engine() -> HandoverCertificationEngine:
    return HandoverCertificationEngine()


# ---------------------------------------------------------------------------
# HandoverCriteriaResolver
# ---------------------------------------------------------------------------

class TestHandoverCriteriaResolver:
    def test_resolve_returns_all_4_criteria(self) -> None:
        """Resolver returns all 4 mandatory criteria from policy."""
        resolver = HandoverCriteriaResolver()
        session = MagicMock()
        session.field_values = {}
        production = MagicMock()
        production.signed_off_at = datetime.now(timezone.utc).isoformat()
        field_ack = MagicMock()
        field_ack.acknowledged_at = datetime.now(timezone.utc).isoformat()
        env_ready = MagicMock()
        env_ready.confirmed_at = datetime.now(timezone.utc).isoformat()
        rollback = MagicMock()
        rollback.defined = True

        criteria = resolver.resolve_criteria(
            session=session,
            production_signoff=production,
            field_acknowledgment=field_ack,
            environment_ready=env_ready,
            rollback_plan=rollback,
        )
        criterion_ids = [c["criterion"] for c in criteria]
        assert "production_signoff_received" in criterion_ids
        assert "field_acknowledgment_received" in criterion_ids
        assert "environment_ready_confirmed" in criterion_ids
        assert "rollback_plan_defined" in criterion_ids

    def test_production_signoff_satisfied(self) -> None:
        """production_signoff_received = true when signed_off_at is set."""
        resolver = HandoverCriteriaResolver()
        session = MagicMock()
        session.field_values = {}
        production = MagicMock()
        production.signed_off_at = datetime.now(timezone.utc).isoformat()
        criteria = resolver.resolve_criteria(
            session=session,
            production_signoff=production,
            field_acknowledgment=MagicMock(),
            environment_ready=MagicMock(),
            rollback_plan=MagicMock(),
        )
        crit = next(c for c in criteria if c["criterion"] == "production_signoff_received")
        assert crit["satisfied"] is True

    def test_production_signoff_missing(self) -> None:
        """production_signoff_received = false when signed_off_at is absent."""
        resolver = HandoverCriteriaResolver()
        session = MagicMock()
        session.field_values = {}
        production = MagicMock()
        production.signed_off_at = None
        criteria = resolver.resolve_criteria(
            session=session,
            production_signoff=production,
            field_acknowledgment=MagicMock(),
            environment_ready=MagicMock(),
            rollback_plan=MagicMock(),
        )
        crit = next(c for c in criteria if c["criterion"] == "production_signoff_received")
        assert crit["satisfied"] is False

    def test_environment_ready_not_confirmed(self) -> None:
        """environment_ready_confirmed = false when confirmed_at is absent."""
        resolver = HandoverCriteriaResolver()
        session = MagicMock()
        session.field_values = {}
        env_ready = MagicMock()
        env_ready.confirmed_at = None
        criteria = resolver.resolve_criteria(
            session=session,
            production_signoff=MagicMock(),
            field_acknowledgment=MagicMock(),
            environment_ready=env_ready,
            rollback_plan=MagicMock(),
        )
        crit = next(c for c in criteria if c["criterion"] == "environment_ready_confirmed")
        assert crit["satisfied"] is False


# ---------------------------------------------------------------------------
# HandoverCertificationVerdict
# ---------------------------------------------------------------------------

class TestHandoverCertificationVerdict:
    def test_verdict_is_frozen(self) -> None:
        verdict = HandoverCertificationVerdict(
            certification_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-145",
            session_id=str(uuid.uuid4()),
            handover_certified=True,
            certifier="actor-1",
            certified_at=datetime.now(timezone.utc).isoformat(),
            criteria_satisfied=[],
            criteria_failed=[],
            policy_ref="policy:handover_certification_criteria/v1.0",
            produced_by="engine:handover_certification",
            gate="gate_2_handover",
        )
        with pytest.raises(AttributeError):
            verdict.handover_certified = False

    def test_verdict_schema_fields(self) -> None:
        """Verdict contains all required schema fields."""
        cert_id = str(uuid.uuid4())
        verdict = HandoverCertificationVerdict(
            certification_id=cert_id,
            wq_id="WQ-UNI-145",
            session_id=str(uuid.uuid4()),
            handover_certified=True,
            certifier="actor-1",
            certified_at=datetime.now(timezone.utc).isoformat(),
            criteria_satisfied=[],
            criteria_failed=[],
            policy_ref="policy:handover_certification_criteria/v1.0",
            produced_by="engine:handover_certification",
            gate="gate_2_handover",
        )
        assert verdict.wq_id == "WQ-UNI-145"
        assert verdict.certification_id == cert_id
        assert verdict.handover_certified is True
        assert verdict.produced_by == "engine:handover_certification"
        assert verdict.gate == "gate_2_handover"


# ---------------------------------------------------------------------------
# HandoverCertificationEngine
# ---------------------------------------------------------------------------

class TestHandoverCertificationEngine:
    def test_evaluate_all_criteria_met_certified_true(
        self, engine, mock_session, mock_production_signoff, mock_field_acknowledgment
    ) -> None:
        """All criteria satisfied → handover_certified=True."""
        env_ready = MagicMock()
        env_ready.confirmed_at = datetime.now(timezone.utc).isoformat()
        rollback = MagicMock()
        rollback.defined = True

        verdict = engine.evaluate(
            session=mock_session,
            production_signoff=mock_production_signoff,
            field_acknowledgment=mock_field_acknowledgment,
            environment_ready=env_ready,
            rollback_plan=rollback,
        )
        assert verdict.handover_certified is True
        assert verdict.gate == "gate_2_handover"

    def test_evaluate_any_criterion_fails_certified_false(
        self, engine, mock_session, mock_field_acknowledgment
    ) -> None:
        """Any criterion fails → handover_certified=False."""
        production = MagicMock()
        production.signed_off_at = None  # missing signoff
        env_ready = MagicMock()
        env_ready.confirmed_at = None
        rollback = MagicMock()
        rollback.defined = False

        verdict = engine.evaluate(
            session=mock_session,
            production_signoff=production,
            field_acknowledgment=mock_field_acknowledgment,
            environment_ready=env_ready,
            rollback_plan=rollback,
        )
        assert verdict.handover_certified is False
        assert len(verdict.criteria_failed) > 0

    def test_evaluate_criteria_failed_populated(
        self, engine, mock_session, mock_field_acknowledgment
    ) -> None:
        """criteria_failed is populated when any criterion fails."""
        production = MagicMock()
        production.signed_off_at = None
        env_ready = MagicMock()
        env_ready.confirmed_at = None
        rollback = MagicMock()
        rollback.defined = False

        verdict = engine.evaluate(
            session=mock_session,
            production_signoff=production,
            field_acknowledgment=mock_field_acknowledgment,
            environment_ready=env_ready,
            rollback_plan=rollback,
        )
        assert len(verdict.criteria_failed) > 0

    def test_evaluate_certifier_from_production_and_field(
        self, engine, mock_session, mock_production_signoff, mock_field_acknowledgment
    ) -> None:
        """Certifier combines production and field actor IDs."""
        env_ready = MagicMock()
        env_ready.confirmed_at = datetime.now(timezone.utc).isoformat()
        rollback = MagicMock()
        rollback.defined = True

        verdict = engine.evaluate(
            session=mock_session,
            production_signoff=mock_production_signoff,
            field_acknowledgment=mock_field_acknowledgment,
            environment_ready=env_ready,
            rollback_plan=rollback,
        )
        assert mock_production_signoff.actor_id in verdict.certifier
        assert mock_field_acknowledgment.actor_id in verdict.certifier

    def test_evaluate_emits_event(
        self, engine, mock_session, mock_production_signoff, mock_field_acknowledgment
    ) -> None:
        """gate_2_handover_verdict_produced event is emitted."""
        env_ready = MagicMock()
        env_ready.confirmed_at = datetime.now(timezone.utc).isoformat()
        rollback = MagicMock()
        rollback.defined = True

        with patch.object(engine, "_emit_event") as mock_emit:
            engine.evaluate(
                session=mock_session,
                production_signoff=mock_production_signoff,
                field_acknowledgment=mock_field_acknowledgment,
                environment_ready=env_ready,
                rollback_plan=rollback,
            )
            mock_emit.assert_called_once_with(
                "gate_2_handover_verdict_produced",
                ANY,
            )


# ---------------------------------------------------------------------------
# HandoverAuditRecord
# ---------------------------------------------------------------------------

class TestHandoverAuditRecord:
    def test_audit_record_is_frozen(self) -> None:
        record = HandoverAuditRecord(
            audit_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-145",
            session_id=str(uuid.uuid4()),
            certification_id=str(uuid.uuid4()),
            certifier="actor-1",
            criteria_checked_at=datetime.now(timezone.utc).isoformat(),
            criteria_snapshot=[],
            outcome="certified",
        )
        with pytest.raises(AttributeError):
            record.outcome = "not_certified"

    def test_audit_record_fields(self) -> None:
        record = HandoverAuditRecord(
            audit_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-145",
            session_id=str(uuid.uuid4()),
            certification_id=str(uuid.uuid4()),
            certifier="actor-1",
            criteria_checked_at=datetime.now(timezone.utc).isoformat(),
            criteria_snapshot=[],
            outcome="certified",
        )
        assert record.wq_id == "WQ-UNI-145"
        assert record.outcome == "certified"
