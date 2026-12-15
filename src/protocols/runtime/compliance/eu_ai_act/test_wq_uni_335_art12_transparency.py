"""
WQ-UNI-335 — Tests for EU AI Act Article 12 Transparency Obligations.

Tests cover:
  - DecisionTransparencyRecord dataclass construction and to_dict
  - AuditTrailGapRecord dataclass construction
  - AuditTrailCompletenessReport dataclass construction, completeness_rate, to_dict
  - DecisionTransparencyStore: store, get_by_record_id, get_by_trace_id,
    get_by_decision_id, list_all, count
  - Art12TransparencyEngine.create_transparency_record
  - Art12TransparencyEngine.verify_audit_trail_completeness
  - Art12TransparencyEngine.get_transparency_record
  - Period filtering on completeness verification
  - Gap type classification (trace_only, explanation_only, both_missing)
  - Determinism: same decisions produce same gaps
  - Store thread-safety
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art12_transparency_schema import (
    AuditTrailCompletenessReport,
    AuditTrailGapRecord,
    DecisionTransparencyRecord,
)
from src.protocols.runtime.compliance.eu_ai_act.art12_transparency_store import (
    DecisionTransparencyStore,
)
from src.protocols.runtime.compliance.eu_ai_act.art12_transparency_engine import (
    Art12TransparencyEngine,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_transparency_record(
    record_id: str = "dtr-001",
    trace_id: str = "trace-001",
    decision_id: str = "gdec_1_1",
    governance_action: str = "allow",
    authoritative_artifact_uri: str = "https://authority.example/wq-235",
    system_behavior_description: str = "System allowed the request after evaluation.",
    prism_explanation_ref: str = "expl-abc123",
    created_at: str = "2026-04-20T00:00:00Z",
) -> DecisionTransparencyRecord:
    return DecisionTransparencyRecord(
        record_id=record_id,
        trace_id=trace_id,
        decision_id=decision_id,
        governance_action=governance_action,
        authoritative_artifact_uri=authoritative_artifact_uri,
        system_behavior_description=system_behavior_description,
        prism_explanation_ref=prism_explanation_ref,
        created_at=created_at,
    )


def _make_gap_record(
    decision_id: str = "gdec_1_1",
    trace_id: str = "trace-001",
    missing_trace: bool = False,
    missing_explanation: bool = True,
    gap_type: str = "explanation_only",
) -> AuditTrailGapRecord:
    return AuditTrailGapRecord(
        decision_id=decision_id,
        trace_id=trace_id,
        missing_trace=missing_trace,
        missing_explanation=missing_explanation,
        gap_type=gap_type,
    )


def _make_mock_event_log(governance_decisions=None, trace_events=None):
    """Create a mock ImmutableEventLog."""
    mock_log = MagicMock()
    governance_decisions = governance_decisions or []
    trace_events = trace_events or []

    def get_events(trace_id=None, **kwargs):
        if trace_id is not None:
            combined = governance_decisions + trace_events
            return [e for e in combined if e.trace_id == trace_id]
        return list(governance_decisions) + list(trace_events)

    mock_log.get_events.side_effect = get_events
    return mock_log


def _make_gov_dec_event(
    decision_id: str,
    trace_id: str,
    governance_action: str = "allow",
    authoritative_artifact: str = "https://authority.example/wq-235",
    timestamp: str = "2026-04-20T00:00:00Z",
) -> MagicMock:
    event = MagicMock()
    event.event_type = "governance_decision"
    event.trace_id = trace_id
    event.timestamp = timestamp
    event.payload = {
        "decision_id": decision_id,
        "trace_id": trace_id,
        "turn_number": 1,
        "governance_action": governance_action,
        "binding_invariant": "trace_exists",
        "authoritative_artifact": authoritative_artifact,
        "created_at": timestamp,
    }
    return event


def _make_trace_event(
    trace_id: str,
    sequence: int = 1,
    timestamp: str = "2026-04-20T00:00:00Z",
) -> MagicMock:
    event = MagicMock()
    event.event_type = "rule_applied"
    event.trace_id = trace_id
    event.sequence = sequence
    event.timestamp = timestamp
    event.payload = {"action": "evaluate"}
    return event


# ---------------------------------------------------------------------------
# DecisionTransparencyRecord
# ---------------------------------------------------------------------------

class TestDecisionTransparencyRecord:
    """Tests for the DecisionTransparencyRecord dataclass."""

    def test_record_creation(self) -> None:
        """Verify DecisionTransparencyRecord can be constructed."""
        record = _make_transparency_record()
        assert record.record_id == "dtr-001"
        assert record.trace_id == "trace-001"
        assert record.decision_id == "gdec_1_1"
        assert record.governance_action == "allow"
        assert record.authoritative_artifact_uri == "https://authority.example/wq-235"
        assert record.system_behavior_description == "System allowed the request after evaluation."
        assert record.prism_explanation_ref == "expl-abc123"
        assert record.created_at == "2026-04-20T00:00:00Z"

    def test_record_to_dict(self) -> None:
        """Verify to_dict serialization."""
        record = _make_transparency_record()
        d = record.to_dict()
        assert d["record_id"] == "dtr-001"
        assert d["trace_id"] == "trace-001"
        assert d["decision_id"] == "gdec_1_1"
        assert d["governance_action"] == "allow"
        assert d["authoritative_artifact_uri"] == "https://authority.example/wq-235"
        assert d["prism_explanation_ref"] == "expl-abc123"

    def test_record_frozen(self) -> None:
        """Verify record is immutable (frozen)."""
        record = _make_transparency_record()
        with pytest.raises(AttributeError):
            record.record_id = "new-id"  # type: ignore


# ---------------------------------------------------------------------------
# AuditTrailGapRecord
# ---------------------------------------------------------------------------

class TestAuditTrailGapRecord:
    """Tests for the AuditTrailGapRecord dataclass."""

    def test_gap_record_creation(self) -> None:
        """Verify AuditTrailGapRecord can be constructed."""
        gap = _make_gap_record(
            decision_id="gdec_2_1",
            trace_id="trace-002",
            missing_trace=True,
            missing_explanation=False,
            gap_type="trace_only",
        )
        assert gap.decision_id == "gdec_2_1"
        assert gap.trace_id == "trace-002"
        assert gap.missing_trace is True
        assert gap.missing_explanation is False
        assert gap.gap_type == "trace_only"

    def test_gap_record_both_missing(self) -> None:
        """Verify gap record for both trace and explanation missing."""
        gap = _make_gap_record(
            decision_id="gdec_3_1",
            trace_id="trace-003",
            missing_trace=True,
            missing_explanation=True,
            gap_type="both_missing",
        )
        assert gap.missing_trace is True
        assert gap.missing_explanation is True
        assert gap.gap_type == "both_missing"


# ---------------------------------------------------------------------------
# AuditTrailCompletenessReport
# ---------------------------------------------------------------------------

class TestAuditTrailCompletenessReport:
    """Tests for the AuditTrailCompletenessReport dataclass."""

    def test_report_creation(self) -> None:
        """Verify AuditTrailCompletenessReport can be constructed."""
        gaps = (
            _make_gap_record(
                decision_id="gdec_2_1",
                trace_id="trace-002",
                missing_trace=True,
                missing_explanation=False,
                gap_type="trace_only",
            ),
        )
        report = AuditTrailCompletenessReport(
            report_id="atcr-001",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-20T23:59:59Z",
            total_decisions=5,
            decisions_with_trace=4,
            decisions_with_explanation=4,
            decisions_complete=4,
            gaps=gaps,
            generated_at="2026-04-20T12:00:00Z",
        )
        assert report.report_id == "atcr-001"
        assert report.total_decisions == 5
        assert report.decisions_with_trace == 4
        assert report.decisions_with_explanation == 4
        assert report.decisions_complete == 4
        assert len(report.gaps) == 1

    def test_completeness_rate(self) -> None:
        """Verify completeness_rate property."""
        gaps = (
            _make_gap_record(
                decision_id="gdec_2_1",
                trace_id="trace-002",
                missing_trace=True,
                missing_explanation=False,
                gap_type="trace_only",
            ),
        )
        report = AuditTrailCompletenessReport(
            report_id="atcr-002",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-20T23:59:59Z",
            total_decisions=5,
            decisions_with_trace=4,
            decisions_with_explanation=4,
            decisions_complete=4,
            gaps=gaps,
            generated_at="2026-04-20T12:00:00Z",
        )
        assert report.completeness_rate == 0.8

    def test_completeness_rate_zero_decisions(self) -> None:
        """Verify completeness_rate returns 1.0 when there are no decisions."""
        report = AuditTrailCompletenessReport(
            report_id="atcr-003",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-20T23:59:59Z",
            total_decisions=0,
            decisions_with_trace=0,
            decisions_with_explanation=0,
            decisions_complete=0,
            gaps=(),
            generated_at="2026-04-20T12:00:00Z",
        )
        assert report.completeness_rate == 1.0

    def test_report_to_dict(self) -> None:
        """Verify to_dict serialization."""
        gaps = (
            _make_gap_record(
                decision_id="gdec_2_1",
                trace_id="trace-002",
                missing_trace=True,
                missing_explanation=False,
                gap_type="trace_only",
            ),
        )
        report = AuditTrailCompletenessReport(
            report_id="atcr-004",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-20T23:59:59Z",
            total_decisions=3,
            decisions_with_trace=2,
            decisions_with_explanation=2,
            decisions_complete=2,
            gaps=gaps,
            generated_at="2026-04-20T12:00:00Z",
        )
        d = report.to_dict()
        assert d["report_id"] == "atcr-004"
        assert d["total_decisions"] == 3
        assert d["decisions_complete"] == 2
        assert len(d["gaps"]) == 1
        assert d["gaps"][0]["gap_type"] == "trace_only"

    def test_report_frozen(self) -> None:
        """Verify report is immutable (frozen)."""
        report = AuditTrailCompletenessReport(
            report_id="atcr-005",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-20T23:59:59Z",
            total_decisions=1,
            decisions_with_trace=1,
            decisions_with_explanation=1,
            decisions_complete=1,
            gaps=(),
            generated_at="2026-04-20T12:00:00Z",
        )
        with pytest.raises(AttributeError):
            report.report_id = "new-id"  # type: ignore


# ---------------------------------------------------------------------------
# DecisionTransparencyStore
# ---------------------------------------------------------------------------

class TestDecisionTransparencyStore:
    """Tests for the DecisionTransparencyStore."""

    def test_store_and_get_by_record_id(self) -> None:
        """Verify store and get_by_record_id."""
        store = DecisionTransparencyStore()
        record = _make_transparency_record(record_id="dtr-test-001")
        store.store(record)

        retrieved = store.get_by_record_id("dtr-test-001")
        assert retrieved is not None
        assert retrieved.record_id == "dtr-test-001"

    def test_get_by_record_id_not_found(self) -> None:
        """Verify get_by_record_id returns None for unknown id."""
        store = DecisionTransparencyStore()
        result = store.get_by_record_id("nonexistent")
        assert result is None

    def test_get_by_trace_id(self) -> None:
        """Verify get_by_trace_id returns matching records."""
        store = DecisionTransparencyStore()
        record = _make_transparency_record(trace_id="trace-find-001")
        store.store(record)

        results = store.get_by_trace_id("trace-find-001")
        assert len(results) == 1
        assert results[0].trace_id == "trace-find-001"

    def test_get_by_trace_id_not_found(self) -> None:
        """Verify get_by_trace_id returns empty list for unknown trace."""
        store = DecisionTransparencyStore()
        results = store.get_by_trace_id("nonexistent-trace")
        assert results == []

    def test_get_by_decision_id(self) -> None:
        """Verify get_by_decision_id returns matching records."""
        store = DecisionTransparencyStore()
        record = _make_transparency_record(decision_id="gdec_find_1_1")
        store.store(record)

        results = store.get_by_decision_id("gdec_find_1_1")
        assert len(results) == 1
        assert results[0].decision_id == "gdec_find_1_1"

    def test_list_all(self) -> None:
        """Verify list_all returns all records."""
        store = DecisionTransparencyStore()
        store.store(_make_transparency_record(record_id="dtr-all-001"))
        store.store(_make_transparency_record(record_id="dtr-all-002"))

        all_records = store.list_all()
        assert len(all_records) == 2

    def test_count(self) -> None:
        """Verify count returns correct total."""
        store = DecisionTransparencyStore()
        assert store.count() == 0
        store.store(_make_transparency_record(record_id="dtr-count-001"))
        assert store.count() == 1
        store.store(_make_transparency_record(record_id="dtr-count-002"))
        assert store.count() == 2

    def test_store_multiple_same_trace(self) -> None:
        """Verify multiple records can be stored for same trace_id."""
        store = DecisionTransparencyStore()
        store.store(_make_transparency_record(record_id="dtr-multi-001", trace_id="shared-trace"))
        store.store(_make_transparency_record(record_id="dtr-multi-002", trace_id="shared-trace"))

        results = store.get_by_trace_id("shared-trace")
        assert len(results) == 2

    def test_store_thread_safety(self) -> None:
        """Verify store operations are thread-safe."""
        store = DecisionTransparencyStore()
        errors: List[Exception] = []

        def store_records(start: int, count: int) -> None:
            try:
                for i in range(start, start + count):
                    store.store(_make_transparency_record(record_id=f"dtr-thread-{i}"))
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=store_records, args=(0, 50)),
            threading.Thread(target=store_records, args=(50, 50)),
            threading.Thread(target=store_records, args=(100, 50)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert store.count() == 150


# ---------------------------------------------------------------------------
# Art12TransparencyEngine — create_transparency_record
# ---------------------------------------------------------------------------

class TestCreateTransparencyRecord:
    """Tests for Art12TransparencyEngine.create_transparency_record."""

    def test_create_transparency_record(self) -> None:
        """Verify transparency record is created from governance decision."""
        gov_dec_event = _make_gov_dec_event(
            decision_id="gdec_1_1",
            trace_id="trace-001",
            governance_action="allow",
        )
        trace_event = _make_trace_event(trace_id="trace-001")
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec_event],
            trace_events=[trace_event],
        )

        mock_expl_gen = MagicMock()
        mock_exp = MagicMock()
        mock_exp.explanation_id = "expl-001"
        mock_expl_gen.get_explanation_by_trace.return_value = mock_exp

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        record = engine.create_transparency_record(
            trace_id="trace-001",
            system_behavior_description="System allowed the request.",
        )

        assert record.trace_id == "trace-001"
        assert record.decision_id == "gdec_1_1"
        assert record.governance_action == "allow"
        assert record.prism_explanation_ref == "expl-001"

    def test_create_transparency_record_no_decision_raises(self) -> None:
        """Verify ValueError when no governance decision is found."""
        mock_log = _make_mock_event_log(governance_decisions=[], trace_events=[])
        engine = Art12TransparencyEngine(event_log=mock_log)

        with pytest.raises(ValueError, match="No governance decision found"):
            engine.create_transparency_record(
                trace_id="nonexistent-trace",
                system_behavior_description="Test.",
            )

    def test_create_transparency_record_stored_in_store(self) -> None:
        """Verify created record is stored in the transparency store."""
        gov_dec_event = _make_gov_dec_event(
            decision_id="gdec_store_1",
            trace_id="trace-store",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec_event],
            trace_events=[],
        )
        engine = Art12TransparencyEngine(event_log=mock_log)

        engine.create_transparency_record(
            trace_id="trace-store",
            system_behavior_description="Stored test.",
        )

        retrieved = engine.get_transparency_record(trace_id="trace-store")
        assert retrieved is not None
        assert retrieved.decision_id == "gdec_store_1"

    def test_create_transparency_record_with_explicit_decision_id(self) -> None:
        """Verify transparency record can be looked up by explicit decision_id."""
        gov_dec_event = _make_gov_dec_event(
            decision_id="gdec_explicit_1",
            trace_id="trace-explicit",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec_event],
            trace_events=[],
        )
        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        record = engine.create_transparency_record(
            trace_id="trace-explicit",
            system_behavior_description="Explicit decision_id test.",
            decision_id="gdec_explicit_1",
        )

        assert record.decision_id == "gdec_explicit_1"


# ---------------------------------------------------------------------------
# Art12TransparencyEngine — verify_audit_trail_completeness
# ---------------------------------------------------------------------------

class TestVerifyAuditTrailCompleteness:
    """Tests for Art12TransparencyEngine.verify_audit_trail_completeness."""

    def test_verify_all_complete(self) -> None:
        """Verify report shows all complete when no gaps."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_full_1",
            trace_id="trace-full-1",
        )
        trace_ev = _make_trace_event(trace_id="trace-full-1")
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[trace_ev],
        )

        mock_expl_gen = MagicMock()
        mock_exp = MagicMock()
        mock_exp.explanation_id = "expl-full-1"
        mock_exp.decision_id = "gdec_full_1"
        mock_expl_gen.get_explanation_by_trace.return_value = mock_exp
        mock_expl_gen._explanations = {"expl-full-1": mock_exp}

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        report = engine.verify_audit_trail_completeness()

        assert report.total_decisions == 1
        assert report.decisions_complete == 1
        assert report.decisions_with_trace == 1
        assert report.decisions_with_explanation == 1
        assert len(report.gaps) == 0

    def test_verify_gap_trace_only(self) -> None:
        """Verify trace_only gap is detected when trace is missing."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_gap_1",
            trace_id="trace-gap-1",
        )
        # No trace event for this trace_id
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[],
        )

        mock_expl_gen = MagicMock()
        mock_exp = MagicMock()
        mock_exp.explanation_id = "expl-gap-1"
        mock_exp.decision_id = "gdec_gap_1"
        mock_expl_gen.get_explanation_by_trace.return_value = mock_exp
        mock_expl_gen._explanations = {"expl-gap-1": mock_exp}

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        report = engine.verify_audit_trail_completeness()

        assert report.total_decisions == 1
        assert report.decisions_complete == 0
        assert len(report.gaps) == 1
        assert report.gaps[0].gap_type == "trace_only"
        assert report.gaps[0].missing_trace is True
        assert report.gaps[0].missing_explanation is False

    def test_verify_gap_explanation_only(self) -> None:
        """Verify explanation_only gap is detected when explanation is missing."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_gap_2",
            trace_id="trace-gap-2",
        )
        trace_ev = _make_trace_event(trace_id="trace-gap-2")
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[trace_ev],
        )

        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        mock_expl_gen._explanations = {}

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        report = engine.verify_audit_trail_completeness()

        assert report.total_decisions == 1
        assert report.decisions_complete == 0
        assert len(report.gaps) == 1
        assert report.gaps[0].gap_type == "explanation_only"
        assert report.gaps[0].missing_trace is False
        assert report.gaps[0].missing_explanation is True

    def test_verify_gap_both_missing(self) -> None:
        """Verify both_missing gap when trace and explanation are absent."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_gap_3",
            trace_id="trace-gap-3",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[],
        )

        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        mock_expl_gen._explanations = {}

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        report = engine.verify_audit_trail_completeness()

        assert len(report.gaps) == 1
        assert report.gaps[0].gap_type == "both_missing"

    def test_verify_multiple_decisions_mixed_gaps(self) -> None:
        """Verify correct gap classification across multiple decisions.

        Scenario:
          - gdec_multi_1: complete (has trace + explanation)
          - gdec_multi_2: both_missing (no trace, no explanation)
          - gdec_multi_3: complete (has trace + explanation)
        """
        # Decision 1: complete
        gov1 = _make_gov_dec_event(
            decision_id="gdec_multi_1",
            trace_id="trace-multi-1",
        )
        trace1 = _make_trace_event(trace_id="trace-multi-1")

        # Decision 2: both_missing (no trace, no explanation)
        gov2 = _make_gov_dec_event(
            decision_id="gdec_multi_2",
            trace_id="trace-multi-2",
        )
        # No trace event for this trace_id

        # Decision 3: complete
        gov3 = _make_gov_dec_event(
            decision_id="gdec_multi_3",
            trace_id="trace-multi-3",
        )
        trace3 = _make_trace_event(trace_id="trace-multi-3")

        mock_log = _make_mock_event_log(
            governance_decisions=[gov1, gov2, gov3],
            trace_events=[trace1, trace3],
        )

        mock_expl_gen = MagicMock()
        mock_exp1 = MagicMock()
        mock_exp1.explanation_id = "expl-m1"
        mock_exp1.decision_id = "gdec_multi_1"
        mock_exp3 = MagicMock()
        mock_exp3.explanation_id = "expl-m3"
        mock_exp3.decision_id = "gdec_multi_3"

        def get_by_trace(tid):
            if tid == "trace-multi-1":
                return mock_exp1
            if tid == "trace-multi-3":
                return mock_exp3
            return None

        mock_expl_gen.get_explanation_by_trace.side_effect = get_by_trace
        mock_expl_gen._explanations = {"expl-m1": mock_exp1, "expl-m3": mock_exp3}

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        report = engine.verify_audit_trail_completeness()

        # Results: gdec_multi_1 complete, gdec_multi_2 both_missing, gdec_multi_3 complete
        assert report.total_decisions == 3
        assert report.decisions_with_trace == 2  # multi_1, multi_3
        assert report.decisions_with_explanation == 2  # multi_1, multi_3
        assert report.decisions_complete == 2  # multi_1, multi_3
        assert len(report.gaps) == 1
        assert report.gaps[0].gap_type == "both_missing"
        assert report.gaps[0].decision_id == "gdec_multi_2"

    def test_verify_empty_log(self) -> None:
        """Verify report handles empty event log."""
        mock_log = _make_mock_event_log(governance_decisions=[], trace_events=[])
        engine = Art12TransparencyEngine(event_log=mock_log)

        report = engine.verify_audit_trail_completeness()

        assert report.total_decisions == 0
        assert report.decisions_complete == 0
        assert report.decisions_with_trace == 0
        assert report.decisions_with_explanation == 0
        assert len(report.gaps) == 0
        assert report.completeness_rate == 1.0

    def test_verify_period_filter(self) -> None:
        """Verify period_start and period_end filters are applied."""
        gov1 = _make_gov_dec_event(
            decision_id="gdec_period_1",
            trace_id="trace-period-1",
            timestamp="2026-04-10T00:00:00Z",
        )
        gov2 = _make_gov_dec_event(
            decision_id="gdec_period_2",
            trace_id="trace-period-2",
            timestamp="2026-04-25T00:00:00Z",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov1, gov2],
            trace_events=[],
        )

        engine = Art12TransparencyEngine(event_log=mock_log)

        # Filter to only include decisions before 2026-04-15
        report = engine.verify_audit_trail_completeness(
            period_start=None,
            period_end="2026-04-15T00:00:00Z",
        )

        assert report.total_decisions == 1
        assert report.period_end == "2026-04-15T00:00:00Z"

    def test_verify_determinism(self) -> None:
        """Verify same decisions produce same gaps (determinism)."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_det_1",
            trace_id="trace-det",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[],
        )
        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        mock_expl_gen._explanations = {}

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        report1 = engine.verify_audit_trail_completeness()
        report2 = engine.verify_audit_trail_completeness()

        assert report1.total_decisions == report2.total_decisions
        assert report1.decisions_complete == report2.decisions_complete
        assert len(report1.gaps) == len(report2.gaps)
        assert report1.gaps[0].decision_id == report2.gaps[0].decision_id


# ---------------------------------------------------------------------------
# Art12TransparencyEngine — get_transparency_record
# ---------------------------------------------------------------------------

class TestGetTransparencyRecord:
    """Tests for Art12TransparencyEngine.get_transparency_record."""

    def test_get_by_trace_id(self) -> None:
        """Verify get by trace_id."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_get_1",
            trace_id="trace-get",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[],
        )
        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        mock_expl_gen._explanations = {}
        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        engine.create_transparency_record(
            trace_id="trace-get",
            system_behavior_description="Test.",
        )

        result = engine.get_transparency_record(trace_id="trace-get")
        assert result is not None
        assert result.trace_id == "trace-get"

    def test_get_by_decision_id(self) -> None:
        """Verify get by decision_id."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_get_2",
            trace_id="trace-get-2",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[],
        )
        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        mock_expl_gen._explanations = {}
        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        engine.create_transparency_record(
            trace_id="trace-get-2",
            system_behavior_description="Test.",
            decision_id="gdec_get_2",
        )

        result = engine.get_transparency_record(decision_id="gdec_get_2")
        assert result is not None
        assert result.decision_id == "gdec_get_2"

    def test_get_not_found(self) -> None:
        """Verify None returned when no record found."""
        mock_log = _make_mock_event_log(governance_decisions=[], trace_events=[])
        engine = Art12TransparencyEngine(event_log=mock_log)

        result = engine.get_transparency_record(trace_id="nonexistent")
        assert result is None

    def test_get_trace_id_takes_precedence(self) -> None:
        """Verify trace_id lookup takes precedence over decision_id when both given."""
        gov_dec = _make_gov_dec_event(
            decision_id="gdec_precedence",
            trace_id="trace-precedence",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[],
        )
        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        mock_expl_gen._explanations = {}
        engine = Art12TransparencyEngine(
            event_log=mock_log,
            explanation_generator=mock_expl_gen,
        )

        engine.create_transparency_record(
            trace_id="trace-precedence",
            system_behavior_description="Test.",
            decision_id="gdec_precedence",
        )

        # When both trace_id and decision_id are given, trace_id takes precedence
        result = engine.get_transparency_record(
            trace_id="trace-precedence",
            decision_id="wrong-decision-id",
        )
        assert result is not None
        assert result.trace_id == "trace-precedence"


# ---------------------------------------------------------------------------
# Store retrieval helpers
# ---------------------------------------------------------------------------

class TestTransparencyStoreIntegration:
    """Integration tests verifying store and engine work together."""

    def test_store_persists_across_engine_instances(self) -> None:
        """Verify a shared store can be used across engine instances."""
        shared_store = DecisionTransparencyStore()

        gov_dec = _make_gov_dec_event(
            decision_id="gdec_shared",
            trace_id="trace-shared",
        )
        mock_log = _make_mock_event_log(
            governance_decisions=[gov_dec],
            trace_events=[],
        )
        mock_expl_gen = MagicMock()
        mock_expl_gen.get_explanation_by_trace.return_value = None
        mock_expl_gen._explanations = {}

        engine = Art12TransparencyEngine(
            event_log=mock_log,
            transparency_store=shared_store,
            explanation_generator=mock_expl_gen,
        )

        engine.create_transparency_record(
            trace_id="trace-shared",
            system_behavior_description="Shared store test.",
        )

        # Second engine instance with same store
        mock_log2 = _make_mock_event_log(governance_decisions=[], trace_events=[])
        engine2 = Art12TransparencyEngine(
            event_log=mock_log2,
            transparency_store=shared_store,
            explanation_generator=None,
        )

        result = engine2.get_transparency_record(trace_id="trace-shared")
        assert result is not None
        assert result.decision_id == "gdec_shared"
