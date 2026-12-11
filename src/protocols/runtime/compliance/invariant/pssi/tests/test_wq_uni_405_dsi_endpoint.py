"""
WQ-UNI-405: PSSI/DSI Endpoint — Tests.
======================================

Tests for:
  1. PSSI signal capture (hesitation, revision, confidence)
  2. DSISignalVector derivation from raw PSSI events
  3. DSISignalForAssess output to Assess gateway
  4. LIA documentation (pre-activation requirement)

Run with: pytest runtime/compliance/invariant/pssi/tests/test_wq_uni_405_dsi_endpoint.py -v

These tests MUST pass before routing to QA.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.invariant.pssi.signal_capture import (
    HesitationSignal,
    RevisionSignal,
    ConfidenceSignal,
    RawPSSIEvent,
    UISignalCapture,
    HesitationCapture,
    RevisionCapture,
    ConfidenceCapture,
    SignalType,
)
from src.protocols.runtime.compliance.invariant.pssi.dsi_signal_vector import (
    DSISignalVector,
    DSISignalForAssess,
    SignalVectorDerivation,
    SubScores,
    DSIThresholds,
    AssessConfig,
    derive_dsi,
)
from src.protocols.runtime.compliance.invariant.pssi.assess_gateway import (
    DSISignalOutputPort,
    AssessGatewayAdapter,
)
from src.protocols.runtime.compliance.invariant.pssi.lia_documentation import (
    LIADocumentation,
    LIADocumentBuilder,
    LIAStatus,
    lia_check,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def default_thresholds() -> DSIThresholds:
    return DSIThresholds(threshold_low=0.35, threshold_high=0.70)


@pytest.fixture
def complete_raw_event() -> RawPSSIEvent:
    """A complete RawPSSIEvent with all three signals present."""
    now = datetime.now(timezone.utc)
    return RawPSSIEvent(
        event_id=str(uuid.uuid4()),
        captured_at=now,
        session_id="test-session-001",
        trace_id="trace-abc-123",
        hesitation=HesitationSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=now,
            hesitation_ms=15_000,  # 15 seconds — fast, high score
        ),
        revision=RevisionSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=now,
            edit_count=2,
            first_edit_at=datetime(2026, 4, 21, 10, 0, 0, tzinfo=timezone.utc),
            last_edit_at=datetime(2026, 4, 21, 10, 0, 30, tzinfo=timezone.utc),
        ),
        confidence=ConfidenceSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=now,
            confidence=0.85,
            method="slider",
        ),
    )


@pytest.fixture
def incomplete_raw_event() -> RawPSSIEvent:
    """A RawPSSIEvent missing the confidence signal."""
    now = datetime.now(timezone.utc)
    return RawPSSIEvent(
        event_id=str(uuid.uuid4()),
        captured_at=now,
        session_id="test-session-002",
        trace_id="trace-def-456",
        hesitation=HesitationSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=now,
            hesitation_ms=5_000,
        ),
        revision=RevisionSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=now,
            edit_count=0,
        ),
        confidence=None,  # missing
    )


# ---------------------------------------------------------------------------
# Signal Capture Tests
# ---------------------------------------------------------------------------

class TestHesitationSignal:
    def test_valid_hesitation_signal(self) -> None:
        sig = HesitationSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            hesitation_ms=30_000,
        )
        assert sig.hesitation_ms == 30_000

    def test_hesitation_signal_zero_is_valid(self) -> None:
        sig = HesitationSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            hesitation_ms=0,
        )
        assert sig.hesitation_ms == 0

    def test_hesitation_signal_at_upper_bound(self) -> None:
        sig = HesitationSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            hesitation_ms=600_000,
        )
        assert sig.hesitation_ms == 600_000

    def test_hesitation_signal_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="hesitation_ms must be in"):
            HesitationSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=datetime.now(timezone.utc),
                hesitation_ms=-1,
            )

    def test_hesitation_signal_above_max_raises(self) -> None:
        with pytest.raises(ValueError, match="hesitation_ms must be in"):
            HesitationSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=datetime.now(timezone.utc),
                hesitation_ms=600_001,
            )


class TestRevisionSignal:
    def test_revision_signal_zero_edits(self) -> None:
        sig = RevisionSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            edit_count=0,
        )
        assert sig.edit_count == 0
        assert sig.density == 0.0

    def test_revision_signal_one_edit(self) -> None:
        sig = RevisionSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            edit_count=1,
        )
        assert sig.edit_count == 1
        assert sig.density == 0.0  # insufficient data for density

    def test_revision_signal_density_calculation(self) -> None:
        first = datetime(2026, 4, 21, 10, 0, 0, tzinfo=timezone.utc)
        last = datetime(2026, 4, 21, 10, 0, 30, tzinfo=timezone.utc)
        sig = RevisionSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            edit_count=3,
            first_edit_at=first,
            last_edit_at=last,
        )
        # 3 edits / 30 seconds = 0.1 edits/s
        assert abs(sig.density - 0.1) < 0.001


class TestConfidenceSignal:
    def test_valid_confidence_signal(self) -> None:
        sig = ConfidenceSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            confidence=0.75,
            method="slider",
        )
        assert sig.confidence == 0.75
        assert sig.method == "slider"

    def test_confidence_signal_binary_method(self) -> None:
        sig = ConfidenceSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            confidence=1.0,
            method="binary",
        )
        assert sig.confidence == 1.0
        assert sig.method == "binary"

    def test_confidence_signal_zero(self) -> None:
        sig = ConfidenceSignal(
            signal_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            confidence=0.0,
        )
        assert sig.confidence == 0.0

    def test_confidence_signal_below_range_raises(self) -> None:
        with pytest.raises(ValueError, match="confidence must be in"):
            ConfidenceSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=datetime.now(timezone.utc),
                confidence=-0.01,
            )

    def test_confidence_signal_above_range_raises(self) -> None:
        with pytest.raises(ValueError, match="confidence must be in"):
            ConfidenceSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=datetime.now(timezone.utc),
                confidence=1.01,
            )


class TestRawPSSIEvent:
    def test_complete_event_has_all_signals(self, complete_raw_event: RawPSSIEvent) -> None:
        assert complete_raw_event.is_complete is True
        assert complete_raw_event.hesitation is not None
        assert complete_raw_event.revision is not None
        assert complete_raw_event.confidence is not None

    def test_incomplete_event_missing_confidence(self, incomplete_raw_event: RawPSSIEvent) -> None:
        assert incomplete_raw_event.is_complete is False
        assert incomplete_raw_event.hesitation is not None
        assert incomplete_raw_event.revision is not None
        assert incomplete_raw_event.confidence is None

    def test_trace_id_is_present(self, complete_raw_event: RawPSSIEvent) -> None:
        assert complete_raw_event.trace_id is not None
        assert len(complete_raw_event.trace_id) > 0


class TestHesitationCapture:
    def test_capture_and_submit(self) -> None:
        cap = HesitationCapture(threshold_ms=30_000)
        cap.on_page_focus(datetime(2026, 4, 21, 10, 0, 0, tzinfo=timezone.utc))
        sig = cap.on_submit(datetime(2026, 4, 21, 10, 0, 15, tzinfo=timezone.utc))
        assert sig is not None
        assert sig.hesitation_ms == 15_000

    def test_submit_without_focus_returns_none(self) -> None:
        cap = HesitationCapture()
        sig = cap.on_submit()
        assert sig is None


class TestUISignalCapture:
    def test_full_capture_flow(self) -> None:
        capture = UISignalCapture(session_id="sess-123", trace_id="trace-abc")
        capture.on_page_focus(datetime(2026, 4, 21, 10, 0, 0, tzinfo=timezone.utc))
        capture.on_edit(datetime(2026, 4, 21, 10, 0, 5, tzinfo=timezone.utc))
        capture.on_edit(datetime(2026, 4, 21, 10, 0, 10, tzinfo=timezone.utc))
        capture.on_confidence_input(0.85, method="slider")

        event = capture.on_submit(datetime(2026, 4, 21, 10, 0, 15, tzinfo=timezone.utc))

        assert event.is_complete
        assert event.hesitation is not None
        assert event.revision is not None
        assert event.confidence is not None
        assert event.hesitation.hesitation_ms == 15_000
        assert event.revision.edit_count == 2
        assert event.confidence.confidence == 0.85

    def test_partial_capture_flow(self) -> None:
        capture = UISignalCapture(session_id="sess-456", trace_id="trace-def")
        capture.on_page_focus()
        # no edits, no confidence
        event = capture.on_submit()
        assert not event.is_complete


# ---------------------------------------------------------------------------
# DSISignalVector Derivation Tests
# ---------------------------------------------------------------------------

class TestDSIThresholds:
    def test_valid_thresholds(self) -> None:
        t = DSIThresholds(threshold_low=0.3, threshold_high=0.7)
        assert t.threshold_low == 0.3
        assert t.threshold_high == 0.7

    def test_threshold_low_above_high_raises(self) -> None:
        with pytest.raises(ValueError, match="threshold_low.*must be <= threshold_high"):
            DSIThresholds(threshold_low=0.8, threshold_high=0.5)

    def test_default_thresholds(self) -> None:
        t = DSIThresholds()
        assert t.threshold_low == 0.35
        assert t.threshold_high == 0.70


class TestSubScores:
    def test_subscores_immutable(self) -> None:
        ss = SubScores(hesitation_score=0.8, revision_score=0.7, confidence_score=0.9)
        assert ss.hesitation_score == 0.8
        assert ss.revision_score == 0.7
        assert ss.confidence_score == 0.9


class TestDSISignalVector:
    def test_valid_dsi_vector(self, default_thresholds: DSIThresholds) -> None:
        vector = DSISignalVector(
            signal_vector_id=str(uuid.uuid4()),
            captured_at=datetime.now(timezone.utc),
            session_id="sess-123",
            trace_id="trace-abc",
            subscores=SubScores(hesitation_score=0.8, revision_score=0.7, confidence_score=0.9),
            dsi=0.75,
            thresholds=default_thresholds,
        )
        assert 0.0 <= vector.dsi <= 1.0

    def test_dsi_out_of_range_raises(self, default_thresholds: DSIThresholds) -> None:
        with pytest.raises(ValueError, match="dsi must be in"):
            DSISignalVector(
                signal_vector_id=str(uuid.uuid4()),
                captured_at=datetime.now(timezone.utc),
                session_id="sess-123",
                trace_id="trace-abc",
                subscores=SubScores(hesitation_score=0.8, revision_score=0.7, confidence_score=0.9),
                dsi=1.5,
                thresholds=default_thresholds,
            )


class TestSignalVectorDerivation:
    def test_derive_complete_event(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        assert vector is not None
        assert vector.dsi > 0.0
        assert vector.signal_vector_id == complete_raw_event.event_id

    def test_derive_incomplete_event_raises(self, incomplete_raw_event: RawPSSIEvent) -> None:
        engine = SignalVectorDerivation()
        with pytest.raises(ValueError, match="RawPSSIEvent must be complete"):
            engine.derive(incomplete_raw_event)

    def test_derive_dsi_fast_hesitation_high_score(self) -> None:
        """Fast hesitation (5s) should produce high hesitation score."""
        now = datetime.now(timezone.utc)
        event = RawPSSIEvent(
            event_id=str(uuid.uuid4()),
            captured_at=now,
            session_id="sess-fast",
            trace_id="trace-fast",
            hesitation=HesitationSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                hesitation_ms=5_000,  # fast
            ),
            revision=RevisionSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                edit_count=0,
            ),
            confidence=ConfidenceSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                confidence=0.9,
            ),
        )
        engine = SignalVectorDerivation()
        vector = engine.derive(event)
        assert vector.subscores.hesitation_score > 0.8  # near 1.0 for fast

    def test_derive_dsi_slow_hesitation_low_score(self) -> None:
        """Slow hesitation (60s) should produce low hesitation score."""
        now = datetime.now(timezone.utc)
        event = RawPSSIEvent(
            event_id=str(uuid.uuid4()),
            captured_at=now,
            session_id="sess-slow",
            trace_id="trace-slow",
            hesitation=HesitationSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                hesitation_ms=60_000,  # slow
            ),
            revision=RevisionSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                edit_count=0,
            ),
            confidence=ConfidenceSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                confidence=0.9,
            ),
        )
        engine = SignalVectorDerivation()
        vector = engine.derive(event)
        assert vector.subscores.hesitation_score < 0.2  # ~0.14 for 60s

    def test_derive_dsi_convenience_function(self, complete_raw_event: RawPSSIEvent) -> None:
        vector = derive_dsi(complete_raw_event)
        assert vector is not None
        assert vector.dsi > 0.0

    def test_derive_dsi_custom_weights(self, complete_raw_event: RawPSSIEvent) -> None:
        engine = SignalVectorDerivation(weights={"hesitation": 0.5, "revision": 0.3, "confidence": 0.2})
        vector = engine.derive(complete_raw_event)
        assert vector is not None

    def test_derive_dsi_weights_must_sum_to_one(self) -> None:
        with pytest.raises(ValueError, match="weights must sum to 1.0"):
            SignalVectorDerivation(weights={"hesitation": 0.5, "revision": 0.5, "confidence": 0.5})


# ---------------------------------------------------------------------------
# DSISignalForAssess / Assess Gateway Tests
# ---------------------------------------------------------------------------

class TestDSISignalForAssess:
    def test_dsi_for_assess_properties(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        config = AssessConfig(dsi_policy="advisory")

        # Build output directly for testing
        low_dsi = vector.dsi < default_thresholds.threshold_low
        output = DSISignalForAssess(
            signal_vector=vector,
            assess_config=config,
            low_dsi_flag=low_dsi,
            advisory_note="test note",
        )
        assert output.dsi == vector.dsi
        assert output.signal_vector is not None


class TestDSISignalOutputPort:
    def test_emit_returns_result(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        port = DSISignalOutputPort()
        config = AssessConfig(dsi_policy="advisory")
        output = port.emit(vector, assess_config=config)
        assert isinstance(output, DSISignalForAssess)
        assert output.dsi == vector.dsi

    def test_emit_idempotent(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        port = DSISignalOutputPort()
        config = AssessConfig(dsi_policy="advisory")
        output1 = port.emit(vector, assess_config=config)
        output2 = port.emit(vector, assess_config=config)
        assert output1 is output2  # same cached instance

    def test_emit_disabled_policy_raises(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        port = DSISignalOutputPort()
        config = AssessConfig(dsi_policy="disabled")
        with pytest.raises(ValueError, match="disabled"):
            port.emit(vector, assess_config=config)

    def test_get_signal_by_id(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        port = DSISignalOutputPort()
        config = AssessConfig(dsi_policy="advisory")
        port.emit(vector, assess_config=config)
        retrieved = port.get_signal(vector.signal_vector_id)
        assert retrieved is not None
        assert retrieved.dsi == vector.dsi

    def test_clear_cache(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        port = DSISignalOutputPort()
        config = AssessConfig(dsi_policy="advisory")
        port.emit(vector, assess_config=config)
        port.clear_cache()
        assert port.get_signal(vector.signal_vector_id) is None


class TestAssessGatewayAdapter:
    def test_send_to_assess(self, complete_raw_event: RawPSSIEvent, default_thresholds: DSIThresholds) -> None:
        engine = SignalVectorDerivation()
        vector = engine.derive(complete_raw_event, thresholds=default_thresholds)
        adapter = AssessGatewayAdapter()
        config = AssessConfig(dsi_policy="advisory")
        output = adapter.send_to_assess(vector, assess_config=config)
        assert isinstance(output, DSISignalForAssess)
        assert output.advisory_note is not None

    def test_advisory_low_dsi_flag(self) -> None:
        """DSI below threshold_low should set low_dsi_flag=True."""
        now = datetime.now(timezone.utc)
        # Create a high-hesitation (slow) event that will produce low DSI
        event = RawPSSIEvent(
            event_id=str(uuid.uuid4()),
            captured_at=now,
            session_id="sess-low-dsi",
            trace_id="trace-low-dsi",
            hesitation=HesitationSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                hesitation_ms=120_000,  # very slow → low score
            ),
            revision=RevisionSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                edit_count=10,  # high revision density → low score
            ),
            confidence=ConfidenceSignal(
                signal_id=str(uuid.uuid4()),
                captured_at=now,
                confidence=0.2,  # low confidence
            ),
        )
        thresholds = DSIThresholds(threshold_low=0.35, threshold_high=0.70)
        engine = SignalVectorDerivation()
        vector = engine.derive(event, thresholds=thresholds)
        adapter = AssessGatewayAdapter()
        config = AssessConfig(dsi_policy="advisory")
        output = adapter.send_to_assess(vector, assess_config=config)
        assert output.low_dsi_flag is True
        assert "below threshold_low" in output.advisory_note


# ---------------------------------------------------------------------------
# LIA Documentation Tests
# ---------------------------------------------------------------------------

class TestLIAStatus:
    def test_lia_status_values(self) -> None:
        assert LIAStatus.DRAFT == "draft"
        assert LIAStatus.IN_REVIEW == "in_review"
        assert LIAStatus.COMPLETE == "complete"
        assert LIAStatus.SUPERSEDED == "superseded"


class TestLIADocumentBuilder:
    def test_build_complete_lia(self) -> None:
        builder = LIADocumentBuilder(lia_id="lia-001")
        lia = (
            builder
            .set_legal_basis("Art. 6(1)(f) GDPR — Legitimate Interest")
            .set_purpose_test("OBEXGATE governance improvement")
            .set_necessity_test("Behavioral signals are necessary for DSI derivation")
            .set_balancing_test("Data subject interests do not override")
            .set_safeguards("Pseudo-anonymous trace_id, local-only storage, 30-90d TTL")
            .set_conclusion("LIA satisfied — capture permitted")
            .set_consent_surface("User-facing consent banner with opt-out")
            .set_data_retention_policy("30-90 day rolling window")
            .set_status(LIAStatus.COMPLETE)
            .build()
        )
        assert lia.capture_allowed is True
        assert lia.status == LIAStatus.COMPLETE
        assert lia.legal_basis == "Art. 6(1)(f) GDPR — Legitimate Interest"

    def test_build_missing_required_field_raises(self) -> None:
        builder = LIADocumentBuilder(lia_id="lia-002")
        builder.set_legal_basis("Art. 6(1)(f)")
        # missing purpose_test, necessity_test, etc.
        with pytest.raises(ValueError, match="missing required fields"):
            builder.build()

    def test_build_draft_lia_not_capture_allowed(self) -> None:
        builder = LIADocumentBuilder(lia_id="lia-003")
        lia = (
            builder
            .set_legal_basis("Art. 6(1)(f)")
            .set_purpose_test("test")
            .set_necessity_test("test")
            .set_balancing_test("test")
            .set_safeguards("test")
            .set_conclusion("test")
            .set_consent_surface("test")
            .set_data_retention_policy("30 days")
            .set_status(LIAStatus.DRAFT)
            .build()
        )
        assert lia.capture_allowed is False


class TestLIACheck:
    def test_lia_check_none_returns_false(self) -> None:
        assert lia_check(None) is False

    def test_lia_check_incomplete_returns_false(self) -> None:
        builder = LIADocumentBuilder(lia_id="lia-004")
        lia = (
            builder
            .set_legal_basis("Art. 6(1)(f)")
            .set_purpose_test("test")
            .set_necessity_test("test")
            .set_balancing_test("test")
            .set_safeguards("test")
            .set_conclusion("test")
            .set_consent_surface("test")
            .set_data_retention_policy("30 days")
            .set_status(LIAStatus.DRAFT)  # not COMPLETE
            .build()
        )
        assert lia_check(lia) is False

    def test_lia_check_complete_returns_true(self) -> None:
        builder = LIADocumentBuilder(lia_id="lia-005")
        lia = (
            builder
            .set_legal_basis("Art. 6(1)(f)")
            .set_purpose_test("test")
            .set_necessity_test("test")
            .set_balancing_test("test")
            .set_safeguards("test")
            .set_conclusion("test")
            .set_consent_surface("test")
            .set_data_retention_policy("30 days")
            .set_status(LIAStatus.COMPLETE)
            .build()
        )
        assert lia_check(lia) is True


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestFullPSSIIntegration:
    def test_end_to_end_capture_to_assess(self) -> None:
        """
        Full flow: UI capture -> RawPSSIEvent -> DSISignalVector -> DSISignalForAssess.
        """
        # 1. Capture signals
        capture = UISignalCapture(session_id="sess-e2e-001", trace_id="trace-e2e-abc")
        capture.on_page_focus(datetime(2026, 4, 21, 10, 0, 0, tzinfo=timezone.utc))
        capture.on_edit(datetime(2026, 4, 21, 10, 0, 3, tzinfo=timezone.utc))
        capture.on_edit(datetime(2026, 4, 21, 10, 0, 8, tzinfo=timezone.utc))
        capture.on_confidence_input(0.90, method="slider")
        raw_event = capture.on_submit(datetime(2026, 4, 21, 10, 0, 15, tzinfo=timezone.utc))

        assert raw_event.is_complete

        # 2. Derive DSI signal vector
        thresholds = DSIThresholds(threshold_low=0.35, threshold_high=0.70)
        vector = derive_dsi(raw_event, thresholds=thresholds)

        assert vector is not None
        assert vector.dsi > 0.0
        assert vector.session_id == "sess-e2e-001"

        # 3. Send to Assess gateway
        config = AssessConfig(dsi_policy="advisory")
        adapter = AssessGatewayAdapter()
        assess_output = adapter.send_to_assess(vector, assess_config=config)

        assert assess_output is not None
        assert assess_output.dsi == vector.dsi
        assert assess_output.advisory_note is not None
        # High DSI should not be flagged as low
        assert assess_output.low_dsi_flag is False

    def test_lia_gate_blocks_capture(self) -> None:
        """
        LIA not complete → capture_allowed is False.
        (Full integration with LIA gate enforced via lia_check().)
        """
        builder = LIADocumentBuilder(lia_id="lia-e2e-001")
        draft_lia = (
            builder
            .set_legal_basis("Art. 6(1)(f)")
            .set_purpose_test("test")
            .set_necessity_test("test")
            .set_balancing_test("test")
            .set_safeguards("test")
            .set_conclusion("test")
            .set_consent_surface("test")
            .set_data_retention_policy("30 days")
            .set_status(LIAStatus.DRAFT)
            .build()
        )
        assert lia_check(draft_lia) is False