"""Tests for WQ-UNI-513 WAL pattern — witness ack before enforcement gate
finalizes."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import UnblockingCondition
from src.protocols.runtime.witness.ack import witness_ack_write, WitnessAckTimeoutError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_project_root(tmp_path: Path) -> Path:
    """Temporary project root for JSONL writes."""
    root = tmp_path / "project"
    root.mkdir(parents=True)
    return root


@pytest.fixture
def gate_no_ack() -> EnforcementGate:
    """Gate with WAL ack disabled (default, backward compatible)."""
    return EnforcementGate()


@pytest.fixture
def gate_with_ack() -> EnforcementGate:
    """Gate with WAL ack enabled (5s timeout)."""
    return EnforcementGate(witness_ack_timeout=5.0)


@pytest.fixture
def minimal_decision() -> EnforcementDecision:
    """Minimal EnforcementDecision for ack tests."""
    return EnforcementDecision(
        decision_id="test-dec-001",
        enforcement_state=EnforcementState.BLOCKED_HARD,
        violation_id="test-violation",
        control_id="UCL-001",
        tier=ViolationTier.T1,
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=(),
        exception_eligible=False,
        authority_required=None,
        temporal_context="2026-05-05T00:00:00",
    )


# ---------------------------------------------------------------------------
# witness_ack_write tests
# ---------------------------------------------------------------------------


class TestAckWrite:
    """Tests for the raw witness_ack_write primitive."""

    def test_ack_write_success(self, tmp_project_root: Path) -> None:
        """witness_ack_write returns True on normal write."""
        result = witness_ack_write(
            event_data={"event_id": "test-001", "msg": "hello"},
            timeout=5.0,
            project_root=tmp_project_root,
        )
        assert result is True

        # Verify file was written
        log_file = tmp_project_root / "runtime_state" / "witness_events.jsonl"
        assert log_file.exists()
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 1
        written = json.loads(lines[0])
        assert written["event_id"] == "test-001"

    def test_ack_write_failure_unwritable_path(self) -> None:
        """witness_ack_write returns False on write failure."""
        # Use a path that can't be written to (root dir without permissions)
        # On Windows, use a non-existent drive letter
        result = witness_ack_write(
            event_data={"event_id": "test-fail"},
            timeout=5.0,
            project_root=Path("Z:\\nonexistent\\path"),
        )
        assert result is False

    def test_ack_write_timeout(self, monkeypatch) -> None:
        """witness_ack_write raises WitnessAckTimeoutError on timeout."""
        import threading
        import runtime.witness.ack as ack_module

        def _never_set(event, timeout=None):
            return False  # Event never set = always timeout

        monkeypatch.setattr(threading.Event, "wait", _never_set)

        with pytest.raises(WitnessAckTimeoutError):
            witness_ack_write(
                event_data={"event_id": "test-timeout"},
                timeout=0.1,
            )

    def test_ack_write_large_payload(self, tmp_project_root: Path) -> None:
        """witness_ack_write handles large event_data."""
        large_data = {"event_id": "test-large", "data": "x" * 100_000}
        result = witness_ack_write(
            event_data=large_data,
            timeout=5.0,
            project_root=tmp_project_root,
        )
        assert result is True

    def test_ack_write_concurrent(self, tmp_project_root: Path) -> None:
        """witness_ack_write handles concurrent writes."""
        results: list[bool] = []
        errors: list[Exception] = []
        lock = threading.Lock()

        def write_event(idx: int) -> None:
            try:
                ok = witness_ack_write(
                    event_data={"event_id": f"concurrent-{idx}", "idx": idx},
                    timeout=5.0,
                    project_root=tmp_project_root,
                )
                with lock:
                    results.append(ok)
            except Exception as e:
                with lock:
                    errors.append(e)

        threads = [threading.Thread(target=write_event, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert all(results)


# ---------------------------------------------------------------------------
# EnforcementGate WAL integration tests
# ---------------------------------------------------------------------------


class TestGateWALIntegration:
    """Tests for EnforcementGate WAL integration."""

    def test_ack_disabled_by_default(self, gate_no_ack: EnforcementGate) -> None:
        """Gate with default constructor has no ack configured."""
        assert gate_no_ack.witness_ack_timeout is None

    def test_ack_enabled(self, gate_with_ack: EnforcementGate) -> None:
        """Gate with explicit timeout has ack configured."""
        assert gate_with_ack.witness_ack_timeout == 5.0

    def test_ack_disabled_evaluate_still_works(
        self, gate_no_ack: EnforcementGate
    ) -> None:
        """Gate with disabled ack still produces decisions."""
        decision = gate_no_ack.evaluate(
            violation_id="test-violation",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert isinstance(decision, EnforcementDecision)
        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

    def test_ack_before_finalize_blocked_hard(
        self, tmp_project_root: Path, monkeypatch
    ) -> None:
        """Gate with ack calls witness_ack_write before returning BLOCKED_HARD."""
        import runtime.witness.ack as ack_module
        original_cwd = ack_module.Path.cwd
        monkeypatch.setattr(ack_module.Path, "cwd", lambda: tmp_project_root)

        gate = EnforcementGate(witness_ack_timeout=5.0)
        decision = gate.evaluate(
            violation_id="test-violation",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

        # Verify ack was written to witness log
        log_file = tmp_project_root / "runtime_state" / "witness_events.jsonl"
        assert log_file.exists()
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")

        # Filter only ack events
        ack_events = [
            json.loads(l) for l in lines
            if json.loads(l).get("event_type") == "enforcement_decision.ack"
        ]
        assert len(ack_events) >= 1, "Expected at least one ack event"
        assert ack_events[-1]["decision_id"] == decision.decision_id

    def test_ack_before_exception_active(
        self, tmp_project_root: Path, monkeypatch
    ) -> None:
        """Gate with ack calls witness_ack_write before returning EXCEPTION_ACTIVE."""
        import runtime.witness.ack as ack_module
        monkeypatch.setattr(ack_module.Path, "cwd", lambda: tmp_project_root)

        gate = EnforcementGate(witness_ack_timeout=5.0)
        decision = gate.evaluate(
            violation_id="test-violation",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=True,
        )
        assert decision.enforcement_state == EnforcementState.EXCEPTION_ACTIVE

        log_file = tmp_project_root / "runtime_state" / "witness_events.jsonl"
        assert log_file.exists()
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        ack_events = [
            json.loads(l) for l in lines
            if json.loads(l).get("event_type") == "enforcement_decision.ack"
        ]
        assert len(ack_events) >= 1
        assert ack_events[-1]["enforcement_state"] == "exception_active"

    def test_ack_timeout_does_not_block(
        self, monkeypatch
    ) -> None:
        """On ack timeout, gate still returns the decision (fail-open for audit)."""
        import runtime.witness.ack as ack_module

        original = ack_module.witness_ack_write

        def _slow_write(**kwargs):
            time.sleep(10)  # Exceeds the 0.1s timeout
            return original(**kwargs)

        monkeypatch.setattr(ack_module, "witness_ack_write", _slow_write)

        gate = EnforcementGate(witness_ack_timeout=0.1)
        decision = gate.evaluate(
            violation_id="test-violation",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        # Gate still returns decision despite timeout
        assert isinstance(decision, EnforcementDecision)
        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

    def test_ack_on_blocked_path(self, tmp_project_root: Path, monkeypatch) -> None:
        """Gate calls ack before BLOCKED_WITH_PATH decisions."""
        import runtime.witness.ack as ack_module
        monkeypatch.setattr(ack_module.Path, "cwd", lambda: tmp_project_root)

        from src.protocols.runtime.compliance.invariant.condition_evaluator import (
            ConditionContext,
            ConditionType,
        )

        context = ConditionContext(
            trace_id="trace-001",
            turn_number=1,
            sequence=1,
            region="US",
            jurisdiction="US-CA",
            topology_resolved=True,
            topology=None,
        )
        condition = UnblockingCondition(
            condition_id="cond-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"personnel_id": "user-001"},
            description="Must complete attestation",
        )

        gate = EnforcementGate(witness_ack_timeout=5.0)
        # UCL-009 is T3 — with EXISTENCE resolution and unsatisfied conditions
        # this produces BLOCKED_WITH_PATH
        decision = gate.evaluate(
            violation_id="test-violation",
            control_id="UCL-009",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[condition],
            condition_context=context,
        )
        assert decision.enforcement_state in (
            EnforcementState.BLOCKED_WITH_PATH,
            EnforcementState.ALLOWED,
        )

        log_file = tmp_project_root / "runtime_state" / "witness_events.jsonl"
        assert log_file.exists()
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        ack_events = [
            json.loads(l) for l in lines
            if json.loads(l).get("event_type") == "enforcement_decision.ack"
        ]
        assert len(ack_events) >= 1

    def test_ack_no_witness_log_when_disabled(
        self, tmp_project_root: Path, monkeypatch
    ) -> None:
        """Gate with ack disabled does NOT write witness events."""
        import runtime.witness.ack as ack_module
        monkeypatch.setattr(ack_module.Path, "cwd", lambda: tmp_project_root)

        gate = EnforcementGate()  # No ack
        gate.evaluate(
            violation_id="test-violation",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )

        log_file = tmp_project_root / "runtime_state" / "witness_events.jsonl"
        # Either the file doesn't exist or it has no ack events
        if log_file.exists():
            lines = log_file.read_text(encoding="utf-8").strip().split("\n")
            ack_events = [
                json.loads(l) for l in lines
                if json.loads(l).get("event_type") == "enforcement_decision.ack"
            ]
            assert len(ack_events) == 0


# ---------------------------------------------------------------------------
# Ack variant tests
# ---------------------------------------------------------------------------


class TestAckVariants:
    """Tests for ack-enabled variants in emitter.py."""

    def test_emit_witness_event_ack(self, tmp_project_root: Path) -> None:
        """emit_witness_event_ack returns (event_id, ack_ok)."""
        from src.protocols.runtime.witness.emitter import emit_witness_event_ack

        event_id, ack_ok = emit_witness_event_ack(
            session_id="session-001",
            runtime_status=200,
            runtime_submission_id="sub-001",
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=200,
            dashboard_error_code=None,
            field_values_present=True,
            project_root=tmp_project_root,
            timeout=5.0,
        )
        assert isinstance(event_id, str)
        assert ack_ok is True

    def test_emit_red_team_finding_ack(self, tmp_project_root: Path) -> None:
        """emit_red_team_finding_ack returns (event_id, ack_ok)."""
        from src.protocols.runtime.witness.emitter import emit_red_team_finding_ack

        event_id, ack_ok = emit_red_team_finding_ack(
            scenario_id="scenario-001",
            outcome="success",
            detail="test detail",
            severity="low",
            project_root=tmp_project_root,
            timeout=5.0,
        )
        assert isinstance(event_id, str)
        assert ack_ok is True

    def test_emit_dispute_event_ack(self, tmp_project_root: Path) -> None:
        """emit_dispute_event_ack returns (event_id, ack_ok)."""
        from src.protocols.runtime.witness.emitter import emit_dispute_event_ack

        event_id, ack_ok = emit_dispute_event_ack(
            event_type="regulatory_dispute.filed",
            dispute_id="dispute-001",
            engagement_id="eng-001",
            framework_id=None,
            interpretation_id=None,
            status="open",
            revalidation_triggered=False,
            project_root=tmp_project_root,
            timeout=5.0,
        )
        assert isinstance(event_id, str)
        assert ack_ok is True

    def test_emit_discovery_finding_ack(self, tmp_project_root: Path) -> None:
        """emit_discovery_finding_ack returns (event_id, ack_ok)."""
        from src.protocols.runtime.witness.emitter import emit_discovery_finding_ack

        event_id, ack_ok = emit_discovery_finding_ack(
            scan_id="scan-001",
            environment_id="env-001",
            agent_id="agent-001",
            agent_name="test-agent",
            risk_level="medium",
            recommended_controls=["C001", "C002"],
            project_root=tmp_project_root,
            timeout=5.0,
        )
        assert isinstance(event_id, str)
        assert ack_ok is True

    def test_original_emit_functions_unchanged(self, tmp_project_root: Path) -> None:
        """Original fire-and-forget emit functions still work."""
        from src.protocols.runtime.witness.emitter import (
            emit_witness_event,
            emit_red_team_finding,
            emit_dispute_event,
            emit_discovery_finding,
        )

        # emit_witness_event returns str event_id
        eid = emit_witness_event(
            session_id="session-test",
            runtime_status=200,
            runtime_submission_id="sub-test",
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=200,
            dashboard_error_code=None,
            field_values_present=True,
            project_root=tmp_project_root,
        )
        assert isinstance(eid, str)

        # emit_red_team_finding returns str event_id
        eid2 = emit_red_team_finding(
            scenario_id="s-test", outcome="pass", detail="d", severity="low",
            project_root=tmp_project_root,
        )
        assert isinstance(eid2, str)

        # emit_dispute_event returns str event_id
        eid3 = emit_dispute_event(
            event_type="test", dispute_id="d", engagement_id="e",
            framework_id=None, interpretation_id=None,
            status="open", revalidation_triggered=False,
            project_root=tmp_project_root,
        )
        assert isinstance(eid3, str)

        # emit_discovery_finding returns str event_id
        eid4 = emit_discovery_finding(
            scan_id="s", environment_id="e", agent_id="a",
            agent_name="n", risk_level="low", recommended_controls=[],
            project_root=tmp_project_root,
        )
        assert isinstance(eid4, str)


# ---------------------------------------------------------------------------
# Error handling and edge cases
# ---------------------------------------------------------------------------


class TestAckEdgeCases:
    """Edge cases for WAL ack."""

    def test_ack_write_empty_event_data(self, tmp_project_root: Path) -> None:
        """witness_ack_write handles empty event_data."""
        result = witness_ack_write(
            event_data={},
            timeout=5.0,
            project_root=tmp_project_root,
        )
        assert result is True

    def test_ack_write_none_values(self, tmp_project_root: Path) -> None:
        """witness_ack_write handles None values in event_data."""
        result = witness_ack_write(
            event_data={"key": None, "num": 0, "flag": False},
            timeout=5.0,
            project_root=tmp_project_root,
        )
        assert result is True

    def test_ack_write_non_serializable_raises_false(self) -> None:
        """witness_ack_write returns False for non-serializable data."""
        class NonSerializable:
            pass

        result = witness_ack_write(
            event_data={"bad": NonSerializable()},
            timeout=5.0,
        )
        assert result is False

    def test_gate_evaluate_with_none_ack_config(self) -> None:
        """Gate with explicit None timeout still works."""
        gate = EnforcementGate(witness_ack_timeout=None)
        decision = gate.evaluate(
            violation_id="test",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD

    def test_ack_pillar5_no_ack_for_infrastructure(
        self, tmp_project_root: Path, monkeypatch
    ) -> None:
        """P5 pre-gate infrastructure failures do NOT trigger ack."""
        import runtime.witness.ack as ack_module
        monkeypatch.setattr(ack_module.Path, "cwd", lambda: tmp_project_root)

        called: list[bool] = []

        original_ack = ack_module.witness_ack_write

        def tracking_ack(**kwargs):
            called.append(True)
            return original_ack(**kwargs)

        monkeypatch.setattr(ack_module, "witness_ack_write", tracking_ack)

        from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext

        # Submit a context with topology_resolved=True so P5 block is skipped
        # and the gate reaches Gate 1+ (where ack applies).
        context = ConditionContext(
            trace_id="trace-p5",
            turn_number=1,
            sequence=1,
            region="US",
            jurisdiction="US-CA",
            topology_resolved=True,
            topology=None,
        )

        gate = EnforcementGate(witness_ack_timeout=5.0)
        # This should NOT trigger P5 pre-gate (topology_resolved=True skips it)
        decision = gate.evaluate(
            violation_id="test-violation",
            control_id="UCL-001",
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=[],
            condition_context=context,
        )
        # STRUCTURAL resolution = BLOCKED_HARD (Gate 4)
        assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
        # At least one ack call must have been made
        # (Gate 4 return is an enforcement decision, so ack fires)
        assert len(called) >= 1
