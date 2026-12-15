"""
WQ-UNI-416 — ART-9 Risk Management ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when HIGH/CRITICAL residual risks
   remain unmitigated at generate_package() time
2. Compliant path (all risks mitigated) does NOT emit
3. Missing control_writer (None) does not crash

WQ-UNI-416 control_id: UCL-026
WQ-UNI-416 violation_type: "art9_risk_management_violation"
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import (
    AnnexIIIClassificationResult,
    AnnexIIICategory,
    ANNEX_III_CATEGORIES,
)
from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management import ART9RiskManagementEngine
from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management_schema import (
    RiskEntry,
    RiskManagementPhase,
)


# ---------------------------------------------------------------------------
# In-memory mock ImmutableEventLog
# ---------------------------------------------------------------------------

class MockImmutableEventLog:
    def __init__(self) -> None:
        self._events: list = []
        self._lock = threading.Lock()

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        ai_system_id: str | None = None,
        event_id: str | None = None,
    ) -> str:
        eid = event_id or str(uuid.uuid4())
        from dataclasses import dataclass

        @dataclass(frozen=True)
        class _MockEventRecord:
            event_id: str
            trace_id: str
            turn_number: int
            sequence: int
            event_type: str
            payload: dict
            timestamp: str
            region: str
            jurisdiction: str

        event = _MockEventRecord(
            event_id=eid,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=region,
            jurisdiction=jurisdiction,
        )
        with self._lock:
            self._events.append(event)
        return eid

    def get_events(self, trace_id: str | None = None):
        with self._lock:
            if trace_id is None:
                return list(self._events)
            return [e for e in self._events if e.trace_id == trace_id]


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_event_log():
    return MockImmutableEventLog()


@pytest.fixture
def mock_writer():
    return MagicMock()


# ---------------------------------------------------------------------------
# Test: violation path — HIGH/CRITICAL residual risk unmitigated
# ---------------------------------------------------------------------------

class TestART9ControlViolationIntegration:
    """Test ControlViolationWriter integration in ART9RiskManagementEngine."""

    def test_violation_path_emits_record_for_unmitigated_high_risk(self, mock_event_log, mock_writer):
        """Unmitigated HIGH/CRITICAL residual risk at generate_package() emits violation."""
        # Arrange: engine with control_writer
        engine = ART9RiskManagementEngine(
            event_log=mock_event_log,
            provider_name="Test Provider",
            system_id="sys-001",
            control_writer=mock_writer,
        )

        # Admit: classify as high-risk (Art 9 applies)
        classification = AnnexIIIClassificationResult(
            system_id="sys-001",
            category=AnnexIIICategory.EDUCATION,  # Annex III high-risk category
            bullet_ref="Annex III(1)(a)",
            classification_basis="Education sector AI system managing student outcomes",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        assert engine.classify_and_admit(classification) is True

        # Act: identify and estimate a HIGH severity risk but do NOT mitigate
        entry = engine.identify_risk(
            description="High-severity data bias risk",
            annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns implementation",
            trace_id="trace-001",
        )
        # likelihood=0.8, severity=0.9 → residual=0.72 (HIGH/CRITICAL), but phase stays IDENTIFICATION
        engine.estimate_risk(
            risk_id=entry.risk_id,
            likelihood=0.8,
            severity=0.9,
            trace_id="trace-001",
        )

        # Assert: generate_package() should emit violation
        engine.generate_package(trace_id="trace-001")
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-026"
        assert record.violation_type == "art9_risk_management_violation"
        assert record.actor_id == "sys-001"

    def test_compliant_path_no_emit_when_risks_mitigated(self, mock_event_log, mock_writer):
        """All risks mitigated (MITIGATION phase) does NOT emit violation."""
        # Arrange
        engine = ART9RiskManagementEngine(
            event_log=mock_event_log,
            provider_name="Test Provider",
            system_id="sys-002",
            control_writer=mock_writer,
        )

        classification = AnnexIIIClassificationResult(
            system_id="sys-002",
            category=AnnexIIICategory.EDUCATION,
            bullet_ref="Annex III(1)(a)",
            classification_basis="Education sector AI system",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        engine.classify_and_admit(classification)

        # Act: identify → estimate → evaluate → mitigate (full cycle)
        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns implementation",
            trace_id="trace-002",
        )
        engine.estimate_risk(entry.risk_id, likelihood=0.5, severity=0.5, trace_id="trace-002")
        engine.evaluate_risk(entry.risk_id, likelihood=0.5, severity=0.5, trace_id="trace-002")
        engine.mitigate_risk(entry.risk_id, mitigation_description="Applied mitigation", trace_id="trace-002")

        # Assert: no violation emitted
        engine.generate_package(trace_id="trace-002")
        mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self, mock_event_log):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: engine with no control_writer
        engine = ART9RiskManagementEngine(
            event_log=mock_event_log,
            provider_name="Test Provider",
            system_id="sys-003",
            control_writer=None,
        )

        classification = AnnexIIIClassificationResult(
            system_id="sys-003",
            category=AnnexIIICategory.EDUCATION,
            bullet_ref="Annex III(1)(a)",
            classification_basis="Education sector AI system",
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        engine.classify_and_admit(classification)

        entry = engine.identify_risk(
            description="Test risk",
            annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns implementation",
            trace_id="trace-003",
        )
        engine.estimate_risk(entry.risk_id, likelihood=0.8, severity=0.9, trace_id="trace-003")

        # Act + Assert: should not raise
        result = engine.generate_package(trace_id="trace-003")
        assert result is not None


# ---------------------------------------------------------------------------
# WQ-ATTEST-13: review-trigger + supersede-lookup coverage (art9 87% -> >=90%)
# Covers register_review_trigger / trigger_review firing + UCL emission, the
# no-registration and callback-returns-None branches, and the supersede
# not-found error path. Real engine behavior, not coverage padding.
# ---------------------------------------------------------------------------

def _admitted_engine(event_log, writer=None, sys_id="sys-rt"):
    engine = ART9RiskManagementEngine(
        event_log=event_log, provider_name="Test Provider",
        system_id=sys_id, control_writer=writer,
    )
    engine.classify_and_admit(AnnexIIIClassificationResult(
        system_id=sys_id, category=AnnexIIICategory.EDUCATION,
        bullet_ref="Annex III(1)(a)", classification_basis="Education sector AI system",
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    ))
    return engine


class TestART9ReviewTriggers:
    """register_review_trigger / trigger_review + supersede lookup (WQ-ATTEST-13)."""

    def test_trigger_review_fires_callback_and_emits_event(self, mock_event_log):
        """A registered trigger fires its callback, re-opens IDENTIFICATION, emits UCL event."""
        engine = _admitted_engine(mock_event_log)
        entry = engine.identify_risk(
            description="Re-opened risk", annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns implementation",
            trace_id="trace-rt",
        )
        engine.register_review_trigger("incident", lambda: entry)

        result = engine.trigger_review("incident", trace_id="trace-rt")

        assert result is entry
        assert engine._current_phase == RiskManagementPhase.IDENTIFICATION
        # UCL event emitted for the review trigger
        assert any(e.event_type == "risk_review_triggered"
                   for e in mock_event_log.get_events())

    def test_trigger_review_unregistered_signal_returns_none(self, mock_event_log):
        """An unregistered signal_type fires nothing and returns None."""
        engine = _admitted_engine(mock_event_log)
        assert engine.trigger_review("never-registered") is None

    def test_trigger_review_callback_returns_none_no_emit(self, mock_event_log):
        """A registered callback returning None fires no UCL event."""
        engine = _admitted_engine(mock_event_log)
        engine.register_review_trigger("noop", lambda: None)
        before = len(mock_event_log.get_events())
        assert engine.trigger_review("noop") is None
        assert len(mock_event_log.get_events()) == before

    def test_find_active_entry_unknown_risk_raises(self, mock_event_log):
        """estimate_risk on a non-existent risk_id raises ValueError via _find_active_entry."""
        engine = _admitted_engine(mock_event_log)
        with pytest.raises(ValueError, match="not found or already superseded"):
            engine.estimate_risk(
                risk_id="does-not-exist", likelihood=0.5, severity=0.5, trace_id="trace-rt",
            )

    def test_none_writer_skips_violation_emit(self, mock_event_log):
        """control_writer=None: the residual-risk violation emit guard returns early (line 498)."""
        engine = _admitted_engine(mock_event_log, writer=None)
        entry = engine.identify_risk(
            description="High risk", annex_category=AnnexIIICategory.EDUCATION.value,
            consequence_owner="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns implementation",
            trace_id="trace-rt",
        )
        engine.estimate_risk(entry.risk_id, likelihood=0.9, severity=0.9, trace_id="trace-rt")
        # Should not raise despite unmitigated HIGH risk + no writer
        assert engine.generate_package(trace_id="trace-rt") is not None
