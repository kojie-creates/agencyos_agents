# coding: utf-8
# WQ-UNI-3114
"""
Tests for WQ-UNI-3114-A — EU AI Act Article 25 substantial-modification
engine.

Coverage target: 100% line + branch on:
    - runtime.compliance.eu_ai_act.art25_substantial_modification
    - runtime.compliance.eu_ai_act.art25_substantial_modification_schema
    - runtime.compliance.eu_ai_act.art25_event_types
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art25_event_types import (
    ART25_ANCHORS,
    ART25_CHANGE_CLASSIFIED_PAYLOAD_FIELDS,
    ART25_CONFORMITY_VOIDED_PAYLOAD_FIELDS,
    ART25_GATE_RESPONSE_RECORDED_PAYLOAD_FIELDS,
    ART25_RECLASSIFICATION_EMITTED_PAYLOAD_FIELDS,
    ART25_VALID_DIMENSIONS,
    art25_category,
    art25_change_classified,
    art25_conformity_voided,
    art25_gate_response_recorded,
    art25_reclassification_emitted,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification import (
    ART25_CONTROL_ID,
    ART25_RULE_ID,
    Art25SubstantialModificationEngine,
    _band_for_severity,
    _classify,
    _hash_dataclass,
)
from src.protocols.runtime.compliance.eu_ai_act.art25_substantial_modification_schema import (
    Art25ReclassificationPackage,
    Band,
    ChangeDescriptor,
    Classification,
    EngineState,
    GateResponse,
    ReclassificationRecord,
    SubstantialModificationDecision,
    SubstantialModificationThresholds,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _fixed_now():
    """Deterministic clock for tests."""
    return datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc)


def _make_engine(*, control_writer=None, thresholds=None):
    return Art25SubstantialModificationEngine(
        event_log=MagicMock(),
        provider_name="TestProvider",
        system_id="sys-001",
        region="EU",
        jurisdiction="EU",
        thresholds=thresholds,
        control_writer=control_writer,
        now_fn=_fixed_now,
    )


def _make_change(
    dimension="performance",
    severity=0.85,
    prior_cert_id="cert-001",
    change_id="chg-001",
):
    return ChangeDescriptor(
        change_id=change_id,
        dimension=dimension,
        severity=severity,
        divergence=0.5,
        baseline={"k": "v"},
        observed={"k": "w"},
        evidence_refs=("ev-1",),
        detected_at="2026-05-01T11:00:00+00:00",
        prior_cert_id=prior_cert_id,
    )


# ---------------------------------------------------------------------------
# Pure thresholding (table-driven)
# ---------------------------------------------------------------------------

class TestBandForSeverity:
    """Boundary tests for _band_for_severity."""

    @pytest.mark.parametrize(
        "severity,expected",
        [
            (0.0, Band.LOW),
            (0.39, Band.LOW),
            (0.40, Band.MEDIUM),
            (0.50, Band.MEDIUM),
            (0.74, Band.MEDIUM),
            (0.75, Band.HIGH),
            (1.0, Band.HIGH),
        ],
    )
    def test_band_boundaries(self, severity, expected):
        assert _band_for_severity(severity, SubstantialModificationThresholds()) == expected


class TestClassify:
    """Decision-rule branch coverage for _classify."""

    def test_all_low_returns_not_substantial(self):
        assert _classify((Band.LOW, Band.LOW)) == Classification.NOT_SUBSTANTIAL

    def test_one_medium_returns_borderline(self):
        assert _classify((Band.LOW, Band.MEDIUM)) == Classification.BORDERLINE

    def test_two_medium_returns_substantial(self):
        assert _classify((Band.MEDIUM, Band.MEDIUM)) == Classification.SUBSTANTIAL

    def test_any_high_returns_substantial(self):
        assert _classify((Band.LOW, Band.HIGH)) == Classification.SUBSTANTIAL

    def test_empty_returns_not_substantial(self):
        assert _classify(()) == Classification.NOT_SUBSTANTIAL


class TestThresholdsOverride:
    def test_default(self):
        t = SubstantialModificationThresholds()
        assert t.low_max == 0.40
        assert t.high_min == 0.75

    def test_override(self):
        t = SubstantialModificationThresholds(low_max=0.30, high_min=0.80)
        assert _band_for_severity(0.29, t) == Band.LOW
        assert _band_for_severity(0.30, t) == Band.MEDIUM
        assert _band_for_severity(0.79, t) == Band.MEDIUM
        assert _band_for_severity(0.80, t) == Band.HIGH


# ---------------------------------------------------------------------------
# classify_change behavior + emission
# ---------------------------------------------------------------------------

class TestClassifyChange:
    def test_low_emits_only_classification_event(self):
        engine = _make_engine()
        change = _make_change(severity=0.10)
        decision = engine.classify_change(change, trace_id="t-1")

        assert decision.classification == Classification.NOT_SUBSTANTIAL
        assert decision.severity_max == 0.10
        assert decision.entry_hash != ""

        calls = engine._event_log.append_event.call_args_list
        assert len(calls) == 1
        assert calls[0].kwargs["event_type"] == art25_change_classified

    def test_high_emits_classification_and_reclassification(self):
        engine = _make_engine()
        change = _make_change(severity=0.90, dimension="intended_purpose")
        decision = engine.classify_change(change, trace_id="t-2")

        assert decision.classification == Classification.SUBSTANTIAL

        calls = engine._event_log.append_event.call_args_list
        assert len(calls) == 2
        types = [c.kwargs["event_type"] for c in calls]
        assert art25_change_classified in types
        assert art25_reclassification_emitted in types

        recl = next(
            c for c in calls
            if c.kwargs["event_type"] == art25_reclassification_emitted
        )
        payload = recl.kwargs["payload"]
        for f in ART25_RECLASSIFICATION_EMITTED_PAYLOAD_FIELDS:
            assert f in payload
        assert payload["agent_id"] == "sys-001"
        assert payload["art25_anchor"] == ART25_ANCHORS["intended_purpose"]

    def test_borderline_does_not_emit_reclassification(self):
        engine = _make_engine()
        change = _make_change(severity=0.50)
        decision = engine.classify_change(change, trace_id="t-3")

        assert decision.classification == Classification.BORDERLINE
        types = [
            c.kwargs["event_type"]
            for c in engine._event_log.append_event.call_args_list
        ]
        assert art25_reclassification_emitted not in types

    def test_classification_event_payload_is_complete(self):
        engine = _make_engine()
        change = _make_change(severity=0.10, prior_cert_id=None)
        engine.classify_change(change, trace_id="t-payload")

        call = engine._event_log.append_event.call_args_list[0]
        payload = call.kwargs["payload"]
        for f in ART25_CHANGE_CLASSIFIED_PAYLOAD_FIELDS:
            assert f in payload
        assert payload["prior_cert_id"] == ""

    def test_append_event_carries_required_kwargs(self):
        engine = _make_engine()
        engine.classify_change(_make_change(severity=0.10), trace_id="t-bind")
        kwargs = engine._event_log.append_event.call_args.kwargs
        assert kwargs["region"] == "EU"
        assert kwargs["jurisdiction"] == "EU"
        assert kwargs["ai_system_id"] == "sys-001"


class TestClassifyChangeValidation:
    def test_empty_change_id_raises(self):
        engine = _make_engine()
        with pytest.raises(ValueError, match="change_id"):
            engine.classify_change(_make_change(change_id=""), trace_id="t")

    @pytest.mark.parametrize("severity", [-0.1, 1.5])
    def test_severity_out_of_range_raises(self, severity):
        engine = _make_engine()
        with pytest.raises(ValueError, match="severity"):
            engine.classify_change(
                _make_change(severity=severity), trace_id="t"
            )

    def test_unknown_dimension_raises(self):
        engine = _make_engine()
        with pytest.raises(ValueError, match="dimension"):
            engine.classify_change(
                _make_change(dimension="bogus"), trace_id="t"
            )

    def test_bad_iso_detected_at_raises(self):
        engine = _make_engine()
        bad = ChangeDescriptor(
            change_id="c",
            dimension="performance",
            severity=0.5,
            divergence=0.0,
            baseline={},
            observed={},
            evidence_refs=(),
            detected_at="not-a-date",
            prior_cert_id=None,
        )
        with pytest.raises(ValueError, match="ISO8601"):
            engine.classify_change(bad, trace_id="t")


# ---------------------------------------------------------------------------
# Gate-response state machine
# ---------------------------------------------------------------------------

class TestRecordGateResponse:
    def test_block_with_cert_no_grace(self):
        writer = MagicMock()
        engine = _make_engine(control_writer=writer)
        decision = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        record = engine.record_gate_response(decision.decision_id)

        assert record.response == GateResponse.BLOCK
        assert engine._engine_state == EngineState.VOIDED

        types = [
            c.kwargs["event_type"]
            for c in engine._event_log.append_event.call_args_list
        ]
        assert art25_conformity_voided in types
        assert art25_gate_response_recorded in types

        # ControlViolationWriter received exactly one record
        writer.write.assert_called_once()
        violation = writer.write.call_args.kwargs["violation"]
        assert violation.control_id == ART25_CONTROL_ID
        assert violation.rule_id == ART25_RULE_ID

    def test_block_with_cert_no_writer_is_noop(self):
        engine = _make_engine(control_writer=None)
        decision = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        # Should not raise
        record = engine.record_gate_response(decision.decision_id)
        assert record.response == GateResponse.BLOCK

    def test_re_assess_with_grace(self):
        engine = _make_engine()
        decision = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        record = engine.record_gate_response(
            decision.decision_id,
            grace_window_iso="2026-06-01T00:00:00+00:00",
            notify_targets=("regulator-eu",),
        )
        assert record.response == GateResponse.RE_ASSESS
        assert engine._engine_state == EngineState.RE_ASSESS_PENDING
        assert record.grace_window_iso == "2026-06-01T00:00:00+00:00"
        assert record.notify_targets == ("regulator-eu",)

    def test_notify_only_no_cert(self):
        engine = _make_engine()
        decision = engine.classify_change(
            _make_change(severity=0.90, prior_cert_id=None), trace_id="t"
        )
        record = engine.record_gate_response(decision.decision_id)
        assert record.response == GateResponse.NOTIFY_ONLY
        assert engine._engine_state == EngineState.NOTIFIED

        types = [
            c.kwargs["event_type"]
            for c in engine._event_log.append_event.call_args_list
        ]
        assert art25_conformity_voided not in types

    def test_unknown_decision_id_raises(self):
        engine = _make_engine()
        with pytest.raises(ValueError, match="not found"):
            engine.record_gate_response("nope")

    def test_non_substantial_decision_raises(self):
        engine = _make_engine()
        decision = engine.classify_change(
            _make_change(severity=0.10), trace_id="t"
        )
        with pytest.raises(ValueError, match="SUBSTANTIAL"):
            engine.record_gate_response(decision.decision_id)


# ---------------------------------------------------------------------------
# mark_conformity_voided idempotency / supersede
# ---------------------------------------------------------------------------

class TestMarkConformityVoided:
    def test_supersede_on_second_call(self):
        engine = _make_engine()
        decision = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        first = engine.mark_conformity_voided(
            decision.decision_id, prior_cert_id="cert-old"
        )
        second = engine.mark_conformity_voided(
            decision.decision_id, prior_cert_id="cert-old"
        )
        # The first record is now superseded by the second
        active = [r for r in engine._records if r.superseded_by is None]
        assert len(active) == 1
        assert active[0].decision_id == decision.decision_id
        assert second.decision_id == decision.decision_id
        # Both records reference the same decision_id; supersede semantics
        # are verified via `active` above, not via record inequality.
        assert first.superseded_by is None or first.superseded_by == second.decision_id

    def test_unknown_decision_id_raises(self):
        engine = _make_engine()
        with pytest.raises(ValueError, match="not found"):
            engine.mark_conformity_voided("nope", prior_cert_id="x")

    def test_writer_invoked_when_configured(self):
        writer = MagicMock()
        engine = _make_engine(control_writer=writer)
        decision = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        engine.mark_conformity_voided(
            decision.decision_id, prior_cert_id="cert-X"
        )
        # Two writes possible if record_gate_response was also called; here
        # only mark_conformity_voided was, so exactly one violation write.
        assert writer.write.call_count == 1


# ---------------------------------------------------------------------------
# generate_package + get_active_response seam
# ---------------------------------------------------------------------------

class TestPackageAndSeam:
    def test_generate_package_snapshot_reflects_active(self):
        engine = _make_engine()
        d = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        engine.record_gate_response(d.decision_id)
        package = engine.generate_package(trace_id="t-pkg")

        assert isinstance(package, Art25ReclassificationPackage)
        assert package.system_id == "sys-001"
        assert package.engine_state == EngineState.VOIDED
        assert len(package.decisions) == 1
        assert len(package.active_records) == 1

    def test_get_active_response_matches_engine_state(self):
        engine = _make_engine()
        d = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        engine.record_gate_response(d.decision_id)
        state, response = engine.get_active_response("sys-001")
        assert state == EngineState.VOIDED
        assert response == GateResponse.BLOCK

    def test_get_active_response_unknown_system_id_returns_none(self):
        engine = _make_engine()
        state, response = engine.get_active_response("other")
        assert state == EngineState.STABLE
        assert response is None

    def test_get_active_response_skips_void_only_records(self):
        engine = _make_engine()
        d = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        # Only mark_conformity_voided — no gate response with action
        engine.mark_conformity_voided(d.decision_id, prior_cert_id="c")
        state, response = engine.get_active_response("sys-001")
        assert state == EngineState.STABLE
        assert response is None

    def test_get_active_response_skips_superseded(self):
        engine = _make_engine()
        d = engine.classify_change(
            _make_change(severity=0.90), trace_id="t"
        )
        engine.record_gate_response(d.decision_id)
        # Supersede the gate-response record manually
        from dataclasses import replace
        engine._records[0] = replace(
            engine._records[0], superseded_by="other"
        )
        state, response = engine.get_active_response("sys-001")
        # Engine state remains VOIDED, but no active gate record found
        assert state == EngineState.VOIDED
        assert response is None


# ---------------------------------------------------------------------------
# entry_hash determinism + tamper-evidence
# ---------------------------------------------------------------------------

class TestEntryHash:
    def test_equal_records_same_hash(self):
        rec_a = ReclassificationRecord(
            decision_id="d", response=GateResponse.BLOCK,
            recorded_at="t", grace_window_iso="", notify_targets=(),
        )
        rec_b = ReclassificationRecord(
            decision_id="d", response=GateResponse.BLOCK,
            recorded_at="t", grace_window_iso="", notify_targets=(),
        )
        assert _hash_dataclass(rec_a) == _hash_dataclass(rec_b)

    def test_changing_field_changes_hash(self):
        rec_a = ReclassificationRecord(
            decision_id="d", response=GateResponse.BLOCK,
            recorded_at="t", grace_window_iso="", notify_targets=(),
        )
        rec_b = ReclassificationRecord(
            decision_id="d", response=GateResponse.RE_ASSESS,
            recorded_at="t", grace_window_iso="", notify_targets=(),
        )
        assert _hash_dataclass(rec_a) != _hash_dataclass(rec_b)


# ---------------------------------------------------------------------------
# art25_event_types module
# ---------------------------------------------------------------------------

class TestEventTypesModule:
    def test_category_mapping(self):
        assert art25_category(art25_change_classified) == "action"
        assert art25_category(art25_reclassification_emitted) == "action"
        assert art25_category(art25_gate_response_recorded) == "action"
        assert art25_category(art25_conformity_voided) == "violation"
        assert art25_category("unknown_event_type") == "unknown"

    def test_payload_field_constants_are_frozen(self):
        for fields in (
            ART25_CHANGE_CLASSIFIED_PAYLOAD_FIELDS,
            ART25_RECLASSIFICATION_EMITTED_PAYLOAD_FIELDS,
            ART25_GATE_RESPONSE_RECORDED_PAYLOAD_FIELDS,
            ART25_CONFORMITY_VOIDED_PAYLOAD_FIELDS,
        ):
            assert isinstance(fields, frozenset)
            assert len(fields) > 0

    def test_valid_dimensions_match_anchors(self):
        assert ART25_VALID_DIMENSIONS == frozenset(ART25_ANCHORS.keys())


# ---------------------------------------------------------------------------
# Default now_fn path (covers the lambda fallback line)
# ---------------------------------------------------------------------------

class TestDefaultNowFn:
    def test_engine_constructs_without_now_fn(self):
        engine = Art25SubstantialModificationEngine(
            event_log=MagicMock(),
            provider_name="P",
            system_id="s",
        )
        # Calling the lambda should produce a tz-aware datetime
        ts = engine._now_fn()
        assert ts.tzinfo is not None
