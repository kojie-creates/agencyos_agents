"""
WQ-289 — Closed-Loop Governance Feedback Engine.

Tests for:
  - feedback_schema.py: GovernanceFeedbackEvent, RiskScore, FeedbackStore
  - feedback_loop.py: FeedbackLoop.ingest_all(), score dynamics,
    feedback event emission, re-evaluation triggering
"""

import threading
import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.governance.feedback_loop import FeedbackLoop
from src.protocols.runtime.governance.feedback_schema import (
    FeedbackSignalKind,
    FeedbackStore,
    GovernanceFeedbackEvent,
    RiskLevel,
    RiskScore,
)
from src.protocols.runtime.enforcement.outcome_store import OutcomeStore
from src.protocols.runtime.enforcement.verification_schema import (
    ExecutionOutcomeRecord,
    VerificationStatus,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_outcome(
    outcome_id: str,
    decision_id: str,
    expected_action: str,
    actual_outcome: str,
    status: VerificationStatus,
    source: str = "test-source",
    consequence_owner: str = "Engineering",
    accountable_role: str = "Engineering",
    ownership_basis: str = "WQ-UNI-289 test fixture — Pillar 5 admission gate",
) -> ExecutionOutcomeRecord:
    return ExecutionOutcomeRecord(
        outcome_id=outcome_id,
        decision_id=decision_id,
        expected_action=expected_action,
        actual_outcome=actual_outcome,
        verification_status=status,
        received_at=datetime.now(timezone.utc).isoformat(),
        source=source,
        consequence_owner=consequence_owner,
        accountable_role=accountable_role,
        ownership_basis=ownership_basis,
    )


# ---------------------------------------------------------------------------
# feedback_schema tests
# ---------------------------------------------------------------------------

class TestGovernanceFeedbackEvent:
    def test_to_dict_all_fields(self):
        event = GovernanceFeedbackEvent(
            feedback_id="gf_test123",
            org_id="org_a",
            workflow_name="wf_x",
            decision_id="gdec_1_1",
            signal_kind=FeedbackSignalKind.MISMATCH_DETECTED,
            risk_level=RiskLevel.HIGH,
            risk_score=0.55,
            triggered_by_outcome_id="out_abc",
            reason="mismatch reason",
            emitted_at="2026-04-12T00:00:00+00:00",
            re_evaluation_triggered=True,
        )
        d = event.to_dict()
        assert d["feedback_id"] == "gf_test123"
        assert d["org_id"] == "org_a"
        assert d["workflow_name"] == "wf_x"
        assert d["decision_id"] == "gdec_1_1"
        assert d["signal_kind"] == "mismatch_detected"
        assert d["risk_level"] == "high"
        assert d["risk_score"] == 0.55
        assert d["triggered_by_outcome_id"] == "out_abc"
        assert d["reason"] == "mismatch reason"
        assert d["emitted_at"] == "2026-04-12T00:00:00+00:00"
        assert d["re_evaluation_triggered"] is True

    def test_signal_kind_enum_values(self):
        assert FeedbackSignalKind.MISMATCH_DETECTED.value == "mismatch_detected"
        assert FeedbackSignalKind.RISK_ESCALATION.value == "risk_escalation"
        assert FeedbackSignalKind.OUTCOME_ANOMALY.value == "outcome_anomaly"
        assert FeedbackSignalKind.RE_EVALUATION_TRIGGERED.value == "re_evaluation_triggered"
        assert FeedbackSignalKind.CONFIRMED_OUTCOME.value == "confirmed_outcome"
        assert FeedbackSignalKind.PENDING_OUTCOME.value == "pending_outcome"

    def test_risk_level_enum_values(self):
        assert RiskLevel.LOW.value == "low"
        assert RiskLevel.MEDIUM.value == "medium"
        assert RiskLevel.HIGH.value == "high"
        assert RiskLevel.CRITICAL.value == "critical"


class TestRiskScore:
    def test_to_dict(self):
        rs = RiskScore(
            org_id="org1",
            workflow_name="wf1",
            score=0.42,
            level=RiskLevel.MEDIUM,
            mismatch_count=3,
            unknown_count=2,
            confirmed_count=10,
            last_updated_at="2026-04-12T10:00:00+00:00",
            outcome_ids=["out_1", "out_2"],
        )
        d = rs.to_dict()
        assert d["org_id"] == "org1"
        assert d["workflow_name"] == "wf1"
        assert d["score"] == 0.42
        assert d["level"] == "medium"
        assert d["mismatch_count"] == 3
        assert d["unknown_count"] == 2
        assert d["confirmed_count"] == 10
        assert d["last_updated_at"] == "2026-04-12T10:00:00+00:00"
        assert d["outcome_ids"] == ["out_1", "out_2"]

    def test_recompute_level_critical(self):
        rs = RiskScore(org_id="o", workflow_name="w", score=0.80)
        rs._recompute_level()
        assert rs.level == RiskLevel.CRITICAL

    def test_recompute_level_high(self):
        rs = RiskScore(org_id="o", workflow_name="w", score=0.55)
        rs._recompute_level()
        assert rs.level == RiskLevel.HIGH

    def test_recompute_level_medium(self):
        rs = RiskScore(org_id="o", workflow_name="w", score=0.30)
        rs._recompute_level()
        assert rs.level == RiskLevel.MEDIUM

    def test_recompute_level_low(self):
        rs = RiskScore(org_id="o", workflow_name="w", score=0.10)
        rs._recompute_level()
        assert rs.level == RiskLevel.LOW


class TestFeedbackStore:
    def test_put_and_list_all(self):
        store = FeedbackStore()
        event = GovernanceFeedbackEvent(
            feedback_id="gf_1",
            org_id="org1",
            workflow_name="wf1",
            decision_id="gdec_1_1",
            signal_kind=FeedbackSignalKind.CONFIRMED_OUTCOME,
            risk_level=RiskLevel.LOW,
            risk_score=0.0,
            triggered_by_outcome_id="out_1",
            reason="test",
            emitted_at="2026-04-12T00:00:00+00:00",
        )
        store.put(event)
        all_events = store.list_all()
        assert len(all_events) == 1
        assert all_events[0].feedback_id == "gf_1"

    def test_get_by_decision(self):
        store = FeedbackStore()
        event = GovernanceFeedbackEvent(
            feedback_id="gf_2",
            org_id="org1",
            workflow_name="wf1",
            decision_id="gdec_1_5",
            signal_kind=FeedbackSignalKind.MISMATCH_DETECTED,
            risk_level=RiskLevel.HIGH,
            risk_score=0.60,
            triggered_by_outcome_id="out_2",
            reason="test mismatch",
            emitted_at="2026-04-12T00:00:00+00:00",
        )
        store.put(event)
        matches = store.get_by_decision("gdec_1_5")
        assert len(matches) == 1
        assert matches[0].feedback_id == "gf_2"

    def test_get_by_decision_not_found(self):
        store = FeedbackStore()
        assert store.get_by_decision("nonexistent") == []

    def test_get_by_org(self):
        store = FeedbackStore()
        event1 = GovernanceFeedbackEvent(
            feedback_id="gf_org1",
            org_id="org_alpha",
            workflow_name="wf1",
            decision_id="gdec_1_1",
            signal_kind=FeedbackSignalKind.CONFIRMED_OUTCOME,
            risk_level=RiskLevel.LOW,
            risk_score=0.0,
            triggered_by_outcome_id="out_1",
            reason="test",
            emitted_at="2026-04-12T00:00:00+00:00",
        )
        event2 = GovernanceFeedbackEvent(
            feedback_id="gf_org2",
            org_id="org_alpha",
            workflow_name="wf2",
            decision_id="gdec_1_2",
            signal_kind=FeedbackSignalKind.CONFIRMED_OUTCOME,
            risk_level=RiskLevel.LOW,
            risk_score=0.0,
            triggered_by_outcome_id="out_2",
            reason="test",
            emitted_at="2026-04-12T00:00:00+00:00",
        )
        event3 = GovernanceFeedbackEvent(
            feedback_id="gf_org3",
            org_id="org_beta",
            workflow_name="wf1",
            decision_id="gdec_1_3",
            signal_kind=FeedbackSignalKind.CONFIRMED_OUTCOME,
            risk_level=RiskLevel.LOW,
            risk_score=0.0,
            triggered_by_outcome_id="out_3",
            reason="test",
            emitted_at="2026-04-12T00:00:00+00:00",
        )
        store.put(event1)
        store.put(event2)
        store.put(event3)
        alpha_events = store.get_by_org("org_alpha")
        assert len(alpha_events) == 2

    def test_get_triggered(self):
        store = FeedbackStore()
        event1 = GovernanceFeedbackEvent(
            feedback_id="gf_triggered",
            org_id="org1",
            workflow_name="wf1",
            decision_id="gdec_1_1",
            signal_kind=FeedbackSignalKind.RE_EVALUATION_TRIGGERED,
            risk_level=RiskLevel.HIGH,
            risk_score=0.60,
            triggered_by_outcome_id="out_1",
            reason="test",
            emitted_at="2026-04-12T00:00:00+00:00",
            re_evaluation_triggered=True,
        )
        event2 = GovernanceFeedbackEvent(
            feedback_id="gf_not_triggered",
            org_id="org1",
            workflow_name="wf1",
            decision_id="gdec_1_2",
            signal_kind=FeedbackSignalKind.CONFIRMED_OUTCOME,
            risk_level=RiskLevel.LOW,
            risk_score=0.0,
            triggered_by_outcome_id="out_2",
            reason="test",
            emitted_at="2026-04-12T00:00:00+00:00",
            re_evaluation_triggered=False,
        )
        store.put(event1)
        store.put(event2)
        triggered = store.get_triggered()
        assert len(triggered) == 1
        assert triggered[0].feedback_id == "gf_triggered"

    def test_thread_safety(self):
        store = FeedbackStore()
        errors: list[str] = []

        def writer(n: int):
            try:
                for i in range(50):
                    event = GovernanceFeedbackEvent(
                        feedback_id=f"gf_{n}_{i}",
                        org_id="org1",
                        workflow_name="wf1",
                        decision_id=f"gdec_{n}_{i}",
                        signal_kind=FeedbackSignalKind.CONFIRMED_OUTCOME,
                        risk_level=RiskLevel.LOW,
                        risk_score=0.0,
                        triggered_by_outcome_id=f"out_{n}_{i}",
                        reason="test",
                        emitted_at="2026-04-12T00:00:00+00:00",
                    )
                    store.put(event)
            except Exception as exc:
                errors.append(str(exc))

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"Thread safety violations: {errors}"
        assert len(store.list_all()) == 200


# ---------------------------------------------------------------------------
# feedback_loop tests
# ---------------------------------------------------------------------------

class TestFeedbackLoopIngest:
    def test_ingest_mismatch_increases_score(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_m1",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
        ))

        events = engine.ingest_all()
        assert len(events) == 1
        assert events[0].signal_kind == FeedbackSignalKind.MISMATCH_DETECTED
        score = engine.get_score("test-source", "workflow_1")
        assert score is not None
        assert score.score == 0.25  # _DELTA_MISMATCH

    def test_ingest_confirmed_decreases_score(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # Add both outcomes first, then call ingest_all() once to process all.
        # ingest_all() processes ALL records in the OutcomeStore each call,
        # so a single call avoids re-processing.
        outcome_store.put(_make_outcome(
            outcome_id="out_mm1",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
        ))
        outcome_store.put(_make_outcome(
            outcome_id="out_c1",
            decision_id="gdec_1_2",
            expected_action="allow",
            actual_outcome="allowed",
            status=VerificationStatus.confirmed,
        ))
        engine.ingest_all()

        # gdec_1_1 → workflow_1, gdec_1_2 → workflow_1 (same org)
        # Score: 0.25 (mismatch) + (-0.02) (confirmed) = 0.23
        score = engine.get_score("test-source", "workflow_1")
        assert score is not None
        assert score.score == pytest.approx(0.23)
        assert score.confirmed_count == 1
        assert score.mismatch_count == 1

    def test_ingest_unknown_increments_streak(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        for i in range(3):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_u{i}",
                decision_id=f"gdec_1_{i}",
                expected_action="allow",
                actual_outcome="",
                status=VerificationStatus.unknown,
            ))
        events = engine.ingest_all()
        assert len(events) == 3
        # Third unknown triggers streak bonus (3 consecutive unknowns):
        # out_u0: +0.05
        # out_u1: +0.05
        # out_u2: +0.05 + 0.15 (streak) = +0.20
        # Total: 0.05 + 0.05 + 0.20 = 0.30
        score = engine.get_score("test-source", "workflow_1")
        assert score is not None
        assert score.score == pytest.approx(0.30)

    def test_ingest_all_processes_all_records(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_a", decision_id="gdec_1_1",
            expected_action="allow", actual_outcome="allowed",
            status=VerificationStatus.confirmed,
        ))
        outcome_store.put(_make_outcome(
            outcome_id="out_b", decision_id="gdec_1_2",
            expected_action="deny", actual_outcome="denied",
            status=VerificationStatus.confirmed,
        ))
        outcome_store.put(_make_outcome(
            outcome_id="out_c", decision_id="gdec_1_3",
            expected_action="allow", actual_outcome="allowed",
            status=VerificationStatus.confirmed,
        ))

        events = engine.ingest_all()
        assert len(events) == 3
        # Confirmed outcomes produce CONFIRMED_OUTCOME signal
        for e in events:
            assert e.signal_kind == FeedbackSignalKind.CONFIRMED_OUTCOME

    def test_duplicate_outcome_ids_not_double_counted(self):
        """
        An outcome_id already in the score's outcome_ids list must not be re-applied.

        The FeedbackLoop._seen_outcome_ids guard prevents both:
          (a) within-call double-counting when list_all() returns duplicate records
          (b) cross-call re-processing when ingest_all() is called multiple times
        """
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # Same record stored twice in OutcomeStore ( OutcomeStore allows duplicates)
        record = _make_outcome(
            outcome_id="out_dup",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
        )
        outcome_store.put(record)
        outcome_store.put(record)  # duplicate in store

        # ingest_all() processes list_all() which returns both records,
        # but _seen_outcome_ids guard skips the second as already processed
        events = engine.ingest_all()
        assert len(events) == 1  # second record skipped by seen-ids guard

        score = engine.get_score("test-source", "workflow_1")
        assert score.outcome_ids.count("out_dup") == 1

        # A second ingest_all() call also produces no additional events (cross-call guard)
        events2 = engine.ingest_all()
        assert len(events2) == 0

    def test_confirmed_outcome_signal_kind(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_conf",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="allowed",
            status=VerificationStatus.confirmed,
        ))
        events = engine.ingest_all()
        assert events[0].signal_kind == FeedbackSignalKind.CONFIRMED_OUTCOME

    def test_unknown_outcome_signal_kind(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_unk",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="",
            status=VerificationStatus.unknown,
        ))
        events = engine.ingest_all()
        assert events[0].signal_kind == FeedbackSignalKind.PENDING_OUTCOME

    def test_mismatch_outcome_signal_kind(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_mis",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="blocked",
            status=VerificationStatus.mismatch,
        ))
        events = engine.ingest_all()
        assert events[0].signal_kind == FeedbackSignalKind.MISMATCH_DETECTED


class TestFeedbackLoopRiskScoring:
    def test_score_floor_at_zero(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # Add many confirmed outcomes — score should floor at 0
        for i in range(20):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_c{i}",
                decision_id=f"gdec_1_{i}",
                expected_action="allow",
                actual_outcome="allowed",
                status=VerificationStatus.confirmed,
            ))
        engine.ingest_all()
        # 20 * -0.02 = -0.40 → floor to 0.0
        # But each is on a different workflow (different key)
        # Let's do same workflow to compound
        for i in range(20):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_c2_{i}",
                decision_id="gdec_1_1",  # same decision
                expected_action="allow",
                actual_outcome="allowed",
                status=VerificationStatus.confirmed,
            ))
        # Score starts at 0 after first mismatch reset; do it differently:
        # First build up with mismatches then apply confirms
        outcome_store2 = OutcomeStore()
        feedback_store2 = FeedbackStore()
        engine2 = FeedbackLoop(outcome_store2, feedback_store2)
        for i in range(5):
            outcome_store2.put(_make_outcome(
                outcome_id=f"out_m{i}",
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="denied",
                status=VerificationStatus.mismatch,
            ))
        engine2.ingest_all()  # 5 * 0.25 = 1.25 → capped at 1.0

        for i in range(60):
            outcome_store2.put(_make_outcome(
                outcome_id=f"out_cf{i}",
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="allowed",
                status=VerificationStatus.confirmed,
            ))
        engine2.ingest_all()
        score = engine2.get_score("test-source", "workflow_1")
        # 5 * 0.25 = 1.25 → capped at 1.0
        # then 60 * -0.02 = -1.2 → 1.0 - 1.2 = -0.2 → floor to 0.0
        assert score.score == 0.0

    def test_score_cap_at_one(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        for i in range(10):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_over{i}",
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="denied",
                status=VerificationStatus.mismatch,
            ))
        engine.ingest_all()
        score = engine.get_score("test-source", "workflow_1")
        assert score.score == 1.0  # capped

    def test_risk_level_escalation_triggers_re_eval(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # 3 mismatches = 0.75 → CRITICAL → re_eval
        for i in range(3):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_esc{i}",
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="denied",
                status=VerificationStatus.mismatch,
            ))
        events = engine.ingest_all()
        # Third event should have re_evaluation_triggered=True (HIGH/CRITICAL)
        assert events[-1].re_evaluation_triggered is True
        assert events[-1].risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)

    def test_low_risk_no_re_eval_trigger(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # Single confirmed outcome → LOW → no re_eval
        outcome_store.put(_make_outcome(
            outcome_id="out_low",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="allowed",
            status=VerificationStatus.confirmed,
        ))
        events = engine.ingest_all()
        assert events[0].re_evaluation_triggered is False

    def test_medium_risk_no_re_eval_trigger(self):
        # MEDIUM (0.25–0.49) does NOT trigger re_eval per design
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # 1 mismatch = 0.25 → MEDIUM
        outcome_store.put(_make_outcome(
            outcome_id="out_med",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
        ))
        events = engine.ingest_all()
        assert events[0].risk_level == RiskLevel.MEDIUM
        assert events[0].re_evaluation_triggered is False

    def test_high_risk_triggers_re_eval(self):
        # 3 mismatches = 0.75 → CRITICAL
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        for i in range(3):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_hr{i}",
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="denied",
                status=VerificationStatus.mismatch,
            ))
        events = engine.ingest_all()
        # After 1st: score=0.25 → MEDIUM → re_eval=False
        # After 2nd: score=0.50 → HIGH → re_eval=True
        # After 3rd: score=0.75 → CRITICAL → re_eval=True
        assert events[0].re_evaluation_triggered is False
        assert events[1].re_evaluation_triggered is True  # crossed HIGH threshold
        assert events[2].re_evaluation_triggered is True

    def test_score_per_workflow_isolation(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # 4 mismatches on wf1
        for i in range(4):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_wf1_{i}",
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="denied",
                status=VerificationStatus.mismatch,
                source="org_a",
            ))
        engine.ingest_all()
        wf1_score = engine.get_score("org_a", "workflow_1")
        assert wf1_score is not None
        assert wf1_score.score == 1.0  # capped at 1.0

        # wf2 has never received any outcomes, so get_score returns None
        wf2_score = engine.get_score("org_a", "workflow_2")
        assert wf2_score is None  # never ingested anything

    def test_get_all_scores(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_s1",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
            source="org1",
        ))
        outcome_store.put(_make_outcome(
            outcome_id="out_s2",
            decision_id="gdec_2_1",
            expected_action="deny",
            actual_outcome="denied",
            status=VerificationStatus.confirmed,
            source="org2",
        ))
        engine.ingest_all()
        scores = engine.get_all_scores()
        assert len(scores) == 2


class TestFeedbackLoopCallback:
    def test_monitor_callback_called_on_re_eval(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        calls: list[GovernanceFeedbackEvent] = []

        def callback(event: GovernanceFeedbackEvent):
            calls.append(event)

        engine = FeedbackLoop(
            outcome_store,
            feedback_store,
            monitor_callback=callback,
        )

        # 3 mismatches:
        # 1st: score=0.25 → MEDIUM → no callback
        # 2nd: score=0.50 → HIGH → callback fires
        # 3rd: score=0.75 → CRITICAL → callback fires
        for i in range(3):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_cb{i}",
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="denied",
                status=VerificationStatus.mismatch,
            ))
        engine.ingest_all()
        # 2nd event (HIGH) and 3rd event (CRITICAL) both trigger callback
        assert len(calls) == 2
        assert calls[0].risk_level == RiskLevel.HIGH
        assert calls[1].risk_level == RiskLevel.CRITICAL

    def test_monitor_callback_not_called_below_threshold(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        calls: list[GovernanceFeedbackEvent] = []

        def callback(event: GovernanceFeedbackEvent):
            calls.append(event)

        engine = FeedbackLoop(
            outcome_store,
            feedback_store,
            monitor_callback=callback,
        )

        # 1 mismatch → MEDIUM → no callback
        outcome_store.put(_make_outcome(
            outcome_id="out_ncb",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
        ))
        engine.ingest_all()
        assert len(calls) == 0

    def test_monitor_callback_fire_and_forget(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()

        def bad_callback(event: GovernanceFeedbackEvent):
            raise RuntimeError("callback error")

        engine = FeedbackLoop(
            outcome_store,
            feedback_store,
            monitor_callback=bad_callback,
        )

        # Should not raise — fire-and-forget
        outcome_store.put(_make_outcome(
            outcome_id="out_ff",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
        ))
        engine.ingest_all()


class TestFeedbackLoopConcurrentIntegrity:
    """GAP-1 fix: concurrent interleaving of ingest_all() and get_score()."""

    def test_concurrent_ingest_and_get_score_no_integrity_violations(self):
        """
        Concurrent stress test: multiple threads simultaneously call ingest_all()
        and get_score() on the same FeedbackLoop instance.

        Integrity invariants checked per read:
          - score is in [0.0, 1.0]
          - outcome_ids has no duplicates
          - counts are non-negative

        Any half-updated state visible to a reader constitutes a violation.
        """
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        # Pre-populate store with diverse outcomes so ingest has real work
        statuses = [
            VerificationStatus.mismatch,
            VerificationStatus.confirmed,
            VerificationStatus.unknown,
        ]
        for i in range(60):
            outcome_store.put(_make_outcome(
                outcome_id=f"out_concurrent_{i}",
                decision_id=f"gdec_{i // 3}_{i % 3}",
                expected_action="allow",
                actual_outcome="denied" if i % 3 == 0 else "allowed",
                status=statuses[i % 3],
            ))

        errors: list[str] = []
        barrier = threading.Barrier(4)

        def ingest_worker():
            barrier.wait()  # synchronize start
            for _ in range(5):
                engine.ingest_all()

        def reader_worker():
            barrier.wait()
            for _ in range(50):
                score = engine.get_score("test-source", "workflow_1")
                if score is not None:
                    if not (0.0 <= score.score <= 1.0):
                        errors.append(f"score out of range: {score.score}")
                    if len(score.outcome_ids) != len(set(score.outcome_ids)):
                        errors.append(f"duplicate outcome_ids: {score.outcome_ids}")
                    if score.mismatch_count < 0 or score.confirmed_count < 0 or score.unknown_count < 0:
                        errors.append(f"negative count: mismatch={score.mismatch_count}, "
                                      f"confirmed={score.confirmed_count}, unknown={score.unknown_count}")

        threads = [
            threading.Thread(target=ingest_worker),
            threading.Thread(target=ingest_worker),
            threading.Thread(target=reader_worker),
            threading.Thread(target=reader_worker),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"Concurrent integrity violations: {errors}"

    def test_get_feedback_events_by_decision(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_q1",
            decision_id="gdec_1_10",
            expected_action="allow",
            actual_outcome="allowed",
            status=VerificationStatus.confirmed,
        ))
        outcome_store.put(_make_outcome(
            outcome_id="out_q2",
            decision_id="gdec_1_20",
            expected_action="deny",
            actual_outcome="denied",
            status=VerificationStatus.confirmed,
        ))
        engine.ingest_all()

        events = engine.get_feedback_events(decision_id="gdec_1_10")
        assert len(events) == 1
        assert events[0].triggered_by_outcome_id == "out_q1"

    def test_get_feedback_events_by_org(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_o1",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="allowed",
            status=VerificationStatus.confirmed,
            source="org_x",
        ))
        outcome_store.put(_make_outcome(
            outcome_id="out_o2",
            decision_id="gdec_1_2",
            expected_action="allow",
            actual_outcome="allowed",
            status=VerificationStatus.confirmed,
            source="org_y",
        ))
        engine.ingest_all()

        events = engine.get_feedback_events(org_id="org_x")
        assert len(events) == 1
        assert events[0].triggered_by_outcome_id == "out_o1"

    def test_get_triggered_events(self):
        outcome_store = OutcomeStore()
        feedback_store = FeedbackStore()
        engine = FeedbackLoop(outcome_store, feedback_store)

        outcome_store.put(_make_outcome(
            outcome_id="out_t1",
            decision_id="gdec_1_1",
            expected_action="allow",
            actual_outcome="denied",
            status=VerificationStatus.mismatch,
        ))
        outcome_store.put(_make_outcome(
            outcome_id="out_t2",
            decision_id="gdec_1_2",
            expected_action="allow",
            actual_outcome="allowed",
            status=VerificationStatus.confirmed,
        ))
        # Only mismatch event should trigger re_eval (score 0.25 = MEDIUM → no)
        # Need 3 mismatches for HIGH
        for _ in range(2):
            outcome_store.put(_make_outcome(
                outcome_id=str(uuid.uuid4()),
                decision_id="gdec_1_1",
                expected_action="allow",
                actual_outcome="denied",
                status=VerificationStatus.mismatch,
            ))
        engine.ingest_all()

        triggered = engine.get_triggered_events()
        # Only events with re_evaluation_triggered=True
        for t in triggered:
            assert t.re_evaluation_triggered is True


class TestFeedbackSignalKinds:
    def test_all_signal_kinds_present(self):
        kinds = list(FeedbackSignalKind)
        assert len(kinds) == 6
        assert FeedbackSignalKind.MISMATCH_DETECTED in kinds
        assert FeedbackSignalKind.RISK_ESCALATION in kinds
        assert FeedbackSignalKind.OUTCOME_ANOMALY in kinds
        assert FeedbackSignalKind.RE_EVALUATION_TRIGGERED in kinds
        assert FeedbackSignalKind.CONFIRMED_OUTCOME in kinds
        assert FeedbackSignalKind.PENDING_OUTCOME in kinds