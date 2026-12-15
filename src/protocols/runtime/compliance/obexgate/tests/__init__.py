# WQ-UNI-141
"""
Tests for WQ-UNI-141 — Gate 1 Admission Enforcement Engine.

Covers:
    - Verdict production when all criteria satisfied.
    - Verdict production when any criterion fails.
    - Policy criteria resolver reads from governance artefact.
    - Audit record produced on every admission check.
    - Event emitted on verdict production.
    - Unknown/jurisdiction-missing handled gracefully.
"""
from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.obexgate.gate1_admission_engine import (
    Gate1AdmissionVerdict,
    Gate1AdmissionEngine,
    Gate1CriteriaResolver,
    Gate1AuditRecord,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_session() -> MagicMock:
    session = MagicMock()
    session.session_id = str(uuid.uuid4())
    session.system_id = "test-system"
    session.schema_id = "evf-intake"
    session.field_values = {
        "legal_jurisdiction": "US-CA",
    }
    return session


@pytest.fixture
def mock_actor_context() -> MagicMock:
    ctx = MagicMock()
    ctx.actor_id = "test-actor"
    ctx.identity_verified = True
    return ctx


@pytest.fixture
def engine() -> Gate1AdmissionEngine:
    return Gate1AdmissionEngine()


# ---------------------------------------------------------------------------
# Gate1CriteriaResolver
# ---------------------------------------------------------------------------

class TestGate1CriteriaResolver:
    def test_resolve_returns_all_criteria(self) -> None:
        """Resolver returns all 4 criteria from policy."""
        resolver = Gate1CriteriaResolver()
        criteria = resolver.resolve_criteria(session=MagicMock(), actor_ctx=MagicMock())
        criterion_ids = [c["criterion"] for c in criteria]
        assert "session_jurisdiction_confirmed" in criterion_ids
        assert "session_actor_identity_verified" in criterion_ids
        assert "session_intake_type_eligible" in criterion_ids
        assert "session_prerequisites_met" in criterion_ids

    def test_resolve_jurisdiction_confirmed_when_populated(self) -> None:
        """jurisdiction confirmed = true when legal_jurisdiction is non-empty."""
        session = MagicMock()
        session.field_values = {"legal_jurisdiction": "EU-DE"}
        resolver = Gate1CriteriaResolver()
        criteria = resolver.resolve_criteria(session=session, actor_ctx=MagicMock())
        crit = next(c for c in criteria if c["criterion"] == "session_jurisdiction_confirmed")
        assert crit["satisfied"] is True

    def test_resolve_jurisdiction_missing_when_empty(self) -> None:
        """jurisdiction confirmed = false when legal_jurisdiction is absent."""
        session = MagicMock()
        session.field_values = {}
        resolver = Gate1CriteriaResolver()
        criteria = resolver.resolve_criteria(session=session, actor_ctx=MagicMock())
        crit = next(c for c in criteria if c["criterion"] == "session_jurisdiction_confirmed")
        assert crit["satisfied"] is False

    def test_resolve_actor_identity_verified(self) -> None:
        """actor identity verified = true when actor_ctx.identity_verified is True."""
        session = MagicMock()
        session.field_values = {}
        ctx = MagicMock()
        ctx.identity_verified = True
        resolver = Gate1CriteriaResolver()
        criteria = resolver.resolve_criteria(session=session, actor_ctx=ctx)
        crit = next(c for c in criteria if c["criterion"] == "session_actor_identity_verified")
        assert crit["satisfied"] is True

    def test_resolve_actor_identity_not_verified(self) -> None:
        """actor identity verified = false when actor_ctx.identity_verified is False."""
        session = MagicMock()
        session.field_values = {}
        ctx = MagicMock()
        ctx.identity_verified = False
        resolver = Gate1CriteriaResolver()
        criteria = resolver.resolve_criteria(session=session, actor_ctx=ctx)
        crit = next(c for c in criteria if c["criterion"] == "session_actor_identity_verified")
        assert crit["satisfied"] is False


# ---------------------------------------------------------------------------
# Gate1AdmissionVerdict
# ---------------------------------------------------------------------------

class TestGate1AdmissionVerdict:
    def test_verdict_is_frozen(self) -> None:
        session_id = str(uuid.uuid4())
        verdict = Gate1AdmissionVerdict(
            wq_id="WQ-UNI-141",
            verdict_id=str(uuid.uuid4()),
            session_id=session_id,
            gate="gate_1_admission",
            admitted=True,
            verdict_timestamp=datetime.now(timezone.utc).isoformat(),
            verdict_rationale="all criteria met",
            criteria=[],
            produced_by="engine:gate1_admission",
            audit_ref=str(uuid.uuid4()),
        )
        with pytest.raises(AttributeError):
            verdict.admitted = False

    def test_verdict_schema_fields_present(self) -> None:
        """Verdict contains all required schema fields."""
        session_id = str(uuid.uuid4())
        verdict_id = str(uuid.uuid4())
        audit_ref = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        verdict = Gate1AdmissionVerdict(
            wq_id="WQ-UNI-141",
            verdict_id=verdict_id,
            session_id=session_id,
            gate="gate_1_admission",
            admitted=True,
            verdict_timestamp=ts,
            verdict_rationale="all criteria met",
            criteria=[],
            produced_by="engine:gate1_admission",
            audit_ref=audit_ref,
        )
        assert verdict.wq_id == "WQ-UNI-141"
        assert verdict.verdict_id == verdict_id
        assert verdict.session_id == session_id
        assert verdict.gate == "gate_1_admission"
        assert verdict.admitted is True
        assert verdict.produced_by == "engine:gate1_admission"
        assert verdict.audit_ref == audit_ref


# ---------------------------------------------------------------------------
# Gate1AdmissionEngine
# ---------------------------------------------------------------------------

class TestGate1AdmissionEngine:
    def test_evaluate_all_criteria_met_admitted_true(self, engine, mock_session, mock_actor_context) -> None:
        """All criteria satisfied → admitted=True."""
        verdict = engine.evaluate(session=mock_session, actor_ctx=mock_actor_context)
        assert verdict.admitted is True
        assert verdict.gate == "gate_1_admission"

    def test_evaluate_any_criterion_fails_admitted_false(self, engine, mock_actor_context) -> None:
        """Any criterion fails → admitted=False."""
        session = MagicMock()
        session.session_id = str(uuid.uuid4())
        session.system_id = "test-system"
        session.field_values = {}  # jurisdiction missing
        ctx = MagicMock()
        ctx.identity_verified = False  # identity not verified
        verdict = engine.evaluate(session=session, actor_ctx=ctx)
        assert verdict.admitted is False

    def test_evaluate_criteria_results_populated(self, engine, mock_session, mock_actor_context) -> None:
        """Criteria list is populated with all 4 criteria results."""
        verdict = engine.evaluate(session=mock_session, actor_ctx=mock_actor_context)
        assert len(verdict.criteria) == 4
        criterion_ids = [c["criterion"] for c in verdict.criteria]
        assert "session_jurisdiction_confirmed" in criterion_ids
        assert "session_actor_identity_verified" in criterion_ids
        assert "session_intake_type_eligible" in criterion_ids
        assert "session_prerequisites_met" in criterion_ids

    def test_evaluate_produces_audit_record(self, engine, mock_session, mock_actor_context) -> None:
        """Audit record is produced and returned via audit_ref."""
        verdict = engine.evaluate(session=mock_session, actor_ctx=mock_actor_context)
        assert verdict.audit_ref is not None
        assert len(verdict.audit_ref) > 0

    def test_evaluate_emits_event(self, engine, mock_session, mock_actor_context) -> None:
        """gate_1_verdict_produced event is emitted on verdict production."""
        with patch.object(engine, "_emit_event") as mock_emit:
            engine.evaluate(session=mock_session, actor_ctx=mock_actor_context)
            mock_emit.assert_called_once()
            call_args = mock_emit.call_args[0]
            assert call_args[0] == "gate_1_verdict_produced"
            assert call_args[1].session_id == mock_session.session_id


# ---------------------------------------------------------------------------
# Gate1AuditRecord
# ---------------------------------------------------------------------------

class TestGate1AuditRecord:
    def test_audit_record_is_frozen(self) -> None:
        record = Gate1AuditRecord(
            audit_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-141",
            session_id=str(uuid.uuid4()),
            verdict_id=str(uuid.uuid4()),
            actor="test-actor",
            checked_at=datetime.now(timezone.utc).isoformat(),
            criteria_snapshot=[],
            raw_policy_ref="policy:gate1_admission_criteria/v1.0",
        )
        with pytest.raises(AttributeError):
            record.wq_id = "WQ-UNI-999"

    def test_audit_record_fields(self) -> None:
        audit_id = str(uuid.uuid4())
        verdict_id = str(uuid.uuid4())
        session_id = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        record = Gate1AuditRecord(
            audit_id=audit_id,
            wq_id="WQ-UNI-141",
            session_id=session_id,
            verdict_id=verdict_id,
            actor="test-actor",
            checked_at=ts,
            criteria_snapshot=[],
            raw_policy_ref="policy:gate1_admission_criteria/v1.0",
        )
        assert record.audit_id == audit_id
        assert record.wq_id == "WQ-UNI-141"
        assert record.session_id == session_id
        assert record.verdict_id == verdict_id
        assert record.actor == "test-actor"
        assert record.checked_at == ts
        assert record.raw_policy_ref == "policy:gate1_admission_criteria/v1.0"
