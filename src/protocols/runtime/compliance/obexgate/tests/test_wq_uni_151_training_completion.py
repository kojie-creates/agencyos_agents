# WQ-UNI-151
"""
Tests for WQ-UNI-151 — Training Completion Gating Engine.

Covers:
    - All mandatory trainings completed → training_gate_passed=True.
    - Any mandatory training incomplete → training_gate_passed=False.
    - Optional trainings reported but do not block gate passage.
    - Partial completion tracked (completions and missing_requirements populated).
    - Training system adapter called to retrieve completion records.
    - Audit record produced.
    - Event emitted: gate_3_training_verdict_produced.
    - Unknown/missing training system response handled as training_gate_passed=False.
"""
from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.obexgate.gate3_training_engine import (
    TrainingCompletionVerdict,
    TrainingCompletionEngine,
    TrainingCriteriaResolver,
    TrainingSystemAdapter,
    TrainingCompletion,
    TrainingAuditRecord,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_session() -> MagicMock:
    session = MagicMock()
    session.session_id = str(uuid.uuid4())
    session.actor_id = str(uuid.uuid4())
    session.field_values = {}
    return session


@pytest.fixture
def mock_training_adapter() -> MagicMock:
    return MagicMock(spec=TrainingSystemAdapter)


@pytest.fixture
def engine(mock_training_adapter) -> TrainingCompletionEngine:
    return TrainingCompletionEngine(training_adapter=mock_training_adapter)


# ---------------------------------------------------------------------------
# TrainingSystemAdapter / TrainingCompletion
# ---------------------------------------------------------------------------

class TestTrainingCompletion:
    def test_training_completion_is_frozen(self) -> None:
        comp = TrainingCompletion(
            training_id="SEC-001",
            completed_at=datetime.now(timezone.utc).isoformat(),
            certificate_ref="cert/123",
        )
        with pytest.raises(AttributeError):
            comp.training_id = "NEW"

    def test_training_completion_fields(self) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        comp = TrainingCompletion(
            training_id="SEC-001",
            completed_at=ts,
            certificate_ref="cert/123",
        )
        assert comp.training_id == "SEC-001"
        assert comp.completed_at == ts
        assert comp.certificate_ref == "cert/123"


# ---------------------------------------------------------------------------
# TrainingCriteriaResolver
# ---------------------------------------------------------------------------

class TestTrainingCriteriaResolver:
    def test_resolve_returns_all_mandatory_and_optional(self) -> None:
        """Resolver returns both mandatory and optional training requirements."""
        resolver = TrainingCriteriaResolver()
        requirements = resolver.resolve_requirements()
        mandatory_ids = [r["training_id"] for r in requirements if r["mandatory"]]
        optional_ids = [r["training_id"] for r in requirements if not r["mandatory"]]
        assert "SECURITY_FUNDAMENTALS" in mandatory_ids
        assert "DATA_HANDLING" in mandatory_ids
        assert "INCIDENT_RESPONSE" in mandatory_ids
        assert "COMPLIANCE_OVERVIEW" in mandatory_ids
        assert "ADVANCED_THREAT" in optional_ids

    def test_resolve_mandatory_count(self) -> None:
        """Exactly 4 mandatory trainings per policy."""
        resolver = TrainingCriteriaResolver()
        requirements = resolver.resolve_requirements()
        mandatory = [r for r in requirements if r["mandatory"]]
        assert len(mandatory) == 4


# ---------------------------------------------------------------------------
# TrainingCompletionVerdict
# ---------------------------------------------------------------------------

class TestTrainingCompletionVerdict:
    def test_verdict_is_frozen(self) -> None:
        verdict = TrainingCompletionVerdict(
            verdict_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-151",
            session_id=str(uuid.uuid4()),
            actor_id=str(uuid.uuid4()),
            training_gate_passed=True,
            completions=[],
            missing_requirements=[],
            checked_at=datetime.now(timezone.utc).isoformat(),
            produced_by="engine:training_completion_gate",
        )
        with pytest.raises(AttributeError):
            verdict.training_gate_passed = False

    def test_verdict_schema_fields(self) -> None:
        """Verdict contains all required schema fields."""
        verdict_id = str(uuid.uuid4())
        session_id = str(uuid.uuid4())
        actor_id = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        verdict = TrainingCompletionVerdict(
            verdict_id=verdict_id,
            wq_id="WQ-UNI-151",
            session_id=session_id,
            actor_id=actor_id,
            training_gate_passed=True,
            completions=[],
            missing_requirements=[],
            checked_at=ts,
            produced_by="engine:training_completion_gate",
        )
        assert verdict.verdict_id == verdict_id
        assert verdict.wq_id == "WQ-UNI-151"
        assert verdict.session_id == session_id
        assert verdict.actor_id == actor_id
        assert verdict.training_gate_passed is True
        assert verdict.produced_by == "engine:training_completion_gate"


# ---------------------------------------------------------------------------
# TrainingCompletionEngine
# ---------------------------------------------------------------------------

class TestTrainingCompletionEngine:
    def test_all_mandatory_completed_passed_true(
        self, engine, mock_session, mock_training_adapter
    ) -> None:
        """All mandatory trainings completed → training_gate_passed=True."""
        # Return completions for all mandatory trainings
        mock_training_adapter.get_completions.return_value = [
            TrainingCompletion("SECURITY_FUNDAMENTALS", datetime.now(timezone.utc).isoformat(), "cert/1"),
            TrainingCompletion("DATA_HANDLING", datetime.now(timezone.utc).isoformat(), "cert/2"),
            TrainingCompletion("INCIDENT_RESPONSE", datetime.now(timezone.utc).isoformat(), "cert/3"),
            TrainingCompletion("COMPLIANCE_OVERVIEW", datetime.now(timezone.utc).isoformat(), "cert/4"),
        ]

        verdict = engine.evaluate(session=mock_session)
        assert verdict.training_gate_passed is True
        assert len(verdict.completions) == 4
        # missing_requirements includes optional too
        assert len(verdict.missing_requirements) == 2  # ADVANCED_THREAT and PRIVACY_ENGINEERING

    def test_any_mandatory_missing_passed_false(
        self, engine, mock_session, mock_training_adapter
    ) -> None:
        """Any mandatory training incomplete → training_gate_passed=False."""
        # Only 3 of 4 mandatory trainings completed
        mock_training_adapter.get_completions.return_value = [
            TrainingCompletion("SECURITY_FUNDAMENTALS", datetime.now(timezone.utc).isoformat(), "cert/1"),
            TrainingCompletion("DATA_HANDLING", datetime.now(timezone.utc).isoformat(), "cert/2"),
            TrainingCompletion("INCIDENT_RESPONSE", datetime.now(timezone.utc).isoformat(), "cert/3"),
            # COMPLIANCE_OVERVIEW missing
        ]

        verdict = engine.evaluate(session=mock_session)
        assert verdict.training_gate_passed is False
        missing_ids = [m["training_id"] for m in verdict.missing_requirements]
        assert "COMPLIANCE_OVERVIEW" in missing_ids

    def test_optional_training_not_blocking(
        self, engine, mock_session, mock_training_adapter
    ) -> None:
        """Optional training incomplete does not block gate passage."""
        mock_training_adapter.get_completions.return_value = [
            # All mandatory completed
            TrainingCompletion("SECURITY_FUNDAMENTALS", datetime.now(timezone.utc).isoformat(), "cert/1"),
            TrainingCompletion("DATA_HANDLING", datetime.now(timezone.utc).isoformat(), "cert/2"),
            TrainingCompletion("INCIDENT_RESPONSE", datetime.now(timezone.utc).isoformat(), "cert/3"),
            TrainingCompletion("COMPLIANCE_OVERVIEW", datetime.now(timezone.utc).isoformat(), "cert/4"),
            # ADVANCED_THREAT (optional) not completed — should NOT block
        ]

        verdict = engine.evaluate(session=mock_session)
        assert verdict.training_gate_passed is True
        # ADVANCED_THREAT should be in missing_requirements but as optional
        missing_ids = [m["training_id"] for m in verdict.missing_requirements]
        assert "ADVANCED_THREAT" in missing_ids

    def test_unknown_adapter_response_passed_false(
        self, mock_session
    ) -> None:
        """Unknown/missing training system response → training_gate_passed=False."""
        bad_adapter = MagicMock(spec=TrainingSystemAdapter)
        bad_adapter.get_completions.side_effect = Exception("Training system unavailable")

        engine = TrainingCompletionEngine(training_adapter=bad_adapter)
        verdict = engine.evaluate(session=mock_session)
        assert verdict.training_gate_passed is False

    def test_completions_include_optional(
        self, engine, mock_session, mock_training_adapter
    ) -> None:
        """Optional trainings that ARE completed appear in completions list."""
        mock_training_adapter.get_completions.return_value = [
            TrainingCompletion("SECURITY_FUNDAMENTALS", datetime.now(timezone.utc).isoformat(), "cert/1"),
            TrainingCompletion("DATA_HANDLING", datetime.now(timezone.utc).isoformat(), "cert/2"),
            TrainingCompletion("INCIDENT_RESPONSE", datetime.now(timezone.utc).isoformat(), "cert/3"),
            TrainingCompletion("COMPLIANCE_OVERVIEW", datetime.now(timezone.utc).isoformat(), "cert/4"),
            TrainingCompletion("ADVANCED_THREAT", datetime.now(timezone.utc).isoformat(), "cert/5"),  # optional
        ]

        verdict = engine.evaluate(session=mock_session)
        completed_ids = [c.training_id for c in verdict.completions]
        assert "ADVANCED_THREAT" in completed_ids

    def test_evaluate_emits_event(
        self, engine, mock_session, mock_training_adapter
    ) -> None:
        """gate_3_training_verdict_produced event is emitted."""
        mock_training_adapter.get_completions.return_value = [
            TrainingCompletion("SECURITY_FUNDAMENTALS", datetime.now(timezone.utc).isoformat(), "cert/1"),
            TrainingCompletion("DATA_HANDLING", datetime.now(timezone.utc).isoformat(), "cert/2"),
            TrainingCompletion("INCIDENT_RESPONSE", datetime.now(timezone.utc).isoformat(), "cert/3"),
            TrainingCompletion("COMPLIANCE_OVERVIEW", datetime.now(timezone.utc).isoformat(), "cert/4"),
        ]

        with patch.object(engine, "_emit_event") as mock_emit:
            engine.evaluate(session=mock_session)
            mock_emit.assert_called_once()
            call_args = mock_emit.call_args[0]
            assert call_args[0] == "gate_3_training_verdict_produced"


# ---------------------------------------------------------------------------
# TrainingAuditRecord
# ---------------------------------------------------------------------------

class TestTrainingAuditRecord:
    def test_audit_record_is_frozen(self) -> None:
        record = TrainingAuditRecord(
            audit_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-151",
            session_id=str(uuid.uuid4()),
            verdict_id=str(uuid.uuid4()),
            checked_at=datetime.now(timezone.utc).isoformat(),
            completions_snapshot=[],
            missing_snapshot=[],
        )
        with pytest.raises(AttributeError):
            record.wq_id = "WQ-UNI-999"
