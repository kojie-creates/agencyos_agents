"""Tests for reflection gate (WQ-UNI-3384).

Coverage target: 100%. REQ-3384-001 through REQ-3384-012.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode
from src.protocols.runtime.governance.reflection_gate import (
    ReflectionGateConfig,
    ReflectionResult,
    ReflectionVerdict,
    RuleDef,
    auto_enter_lifecycle,
    evaluate_window,
    export_results,
    observe_drift,
    reflect,
)
from src.protocols.runtime.monitor.registry import MonitorRegistry, UnknownMonitorError
from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
from src.protocols.runtime.monitor import MonitorTarget

# --------------------------------------------------------------------------- helpers


def _make_boundary_result(
    decision_id: str = "dec-001",
    state: ExecutionBoundaryState = ExecutionBoundaryState.approve,
    source_rule_refs: tuple[str, ...] = ("rule-001",),
    reason_code: str = "OK",
    mode: SimulationMode = SimulationMode.production,
) -> BoundaryResult:
    return BoundaryResult(
        state=state,
        reason_code=reason_code,
        reason=None,
        next_action=None,
        source_rule_refs=source_rule_refs,
        decision_id=decision_id,
        mode=mode,
        created_at=datetime.now(timezone.utc),
    )


def _make_rule_map(**kwargs: ExecutionBoundaryState) -> dict[str, RuleDef]:
    return {k: RuleDef(rule_id=k, expected_state=v) for k, v in kwargs.items()}


def _make_prior_drifted(
    rule_pair_key: str,
    count: int,
    reflected_at: str,
    decision_id_prefix: str = "dec-prior",
) -> list[ReflectionResult]:
    br = _make_boundary_result(decision_id=f"{decision_id_prefix}-0", state=ExecutionBoundaryState.block)
    return [
        ReflectionResult(
            verdict=ReflectionVerdict.DRIFTED,
            decision_id=f"{decision_id_prefix}-{i}",
            rule_ref="rule-001",
            expected_state=ExecutionBoundaryState.approve,
            actual_state=ExecutionBoundaryState.block,
            boundary_result=br,
            reflected_at=reflected_at,
            rule_pair_key=rule_pair_key,
            drift_count=i + 1,
            window_start=reflected_at,
            note=None,
        )
        for i in range(count)
    ]


# --------------------------------------------------------------------------- TestReflect


class TestReflect:
    """REQ-3384-001, REQ-3384-002, REQ-3384-008, REQ-3384-011."""

    def test_confirmed_when_state_matches(self):
        """REQ-3384-001: same state -> CONFIRMED."""
        br = _make_boundary_result(state=ExecutionBoundaryState.approve, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        result = reflect(br, rules)
        assert result.verdict == ReflectionVerdict.CONFIRMED
        assert result.decision_id == "dec-001"
        assert result.drift_count == 0
        assert result.note is None  # REQ-3384-011

    def test_drifted_when_state_mismatches(self):
        """REQ-3384-002: different state -> DRIFTED."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        result = reflect(br, rules)
        assert result.verdict == ReflectionVerdict.DRIFTED
        assert result.rule_pair_key == "rule-001::approve->block"
        assert result.drift_count == 1

    def test_drifted_on_first_mismatch(self):
        """First mismatched rule produces DRIFTED, subsequent rules not checked."""
        br = _make_boundary_result(
            state=ExecutionBoundaryState.block,
            source_rule_refs=("rule-001", "rule-002"),
        )
        rules = _make_rule_map(
            **{"rule-001": ExecutionBoundaryState.approve, "rule-002": ExecutionBoundaryState.approve}
        )
        result = reflect(br, rules)
        assert result.verdict == ReflectionVerdict.DRIFTED
        assert result.rule_ref == "rule-001"

    def test_confirmed_when_multiple_rules_all_match(self):
        """All rules match -> CONFIRMED."""
        br = _make_boundary_result(
            state=ExecutionBoundaryState.hold,
            source_rule_refs=("rule-001", "rule-002"),
        )
        rules = _make_rule_map(
            **{"rule-001": ExecutionBoundaryState.hold, "rule-002": ExecutionBoundaryState.hold}
        )
        result = reflect(br, rules)
        assert result.verdict == ReflectionVerdict.CONFIRMED

    def test_skips_missing_rule_defs(self):
        """Missing rule in map is skipped, not error."""
        br = _make_boundary_result(state=ExecutionBoundaryState.approve, source_rule_refs=("rule-missing", "rule-002"))
        rules = _make_rule_map(**{"rule-002": ExecutionBoundaryState.approve})
        result = reflect(br, rules)
        assert result.verdict == ReflectionVerdict.CONFIRMED

    def test_raises_on_empty_decision_id(self):
        """REQ-3384-008: empty decision_id raises ValueError at construction."""
        with pytest.raises(ValueError, match="decision_id must be non-empty"):
            BoundaryResult(
                state=ExecutionBoundaryState.approve,
                reason_code="OK",
                reason=None,
                next_action=None,
                source_rule_refs=("rule-001",),
                decision_id="",
                mode=SimulationMode.production,
                created_at=datetime.now(timezone.utc),
            )

    def test_raises_on_empty_source_rule_refs(self):
        """REQ-3384-008: empty source_rule_refs -> reflect raises ValueError."""
        br = BoundaryResult(
            state=ExecutionBoundaryState.approve,
            reason_code="OK",
            reason=None,
            next_action=None,
            source_rule_refs=tuple(),
            decision_id="dec-001",
            mode=SimulationMode.production,
            created_at=datetime.now(timezone.utc),
        )
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        with pytest.raises(ValueError, match="source_rule_refs must be non-empty"):
            reflect(br, rules)

    def test_drift_count_accumulates_with_prior_results(self):
        """Drift count includes prior results within window."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        now = datetime.now(timezone.utc).isoformat()
        priors = _make_prior_drifted("rule-001::approve->block", 2, now)
        result = reflect(br, rules, prior_results=priors)
        assert result.verdict == ReflectionVerdict.DRIFTED
        assert result.drift_count == 3  # 2 prior + 1 current

    def test_note_field_present_defaults_none(self):
        """REQ-3384-011: note field exists, defaults to None on CONFIRMED."""
        br = _make_boundary_result(state=ExecutionBoundaryState.approve, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        result = reflect(br, rules)
        assert hasattr(result, "note")
        assert result.note is None

    def test_config_drift_window_respected(self):
        """REQ-3384-009: custom config honored."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        config = ReflectionGateConfig(drift_threshold_n=5, drift_window_days=7)
        result = reflect(br, rules, config=config)
        assert result.verdict == ReflectionVerdict.DRIFTED


# --------------------------------------------------------------------------- TestEvaluateWindow


class TestEvaluateWindow:
    """REQ-3384-004, REQ-3384-005, REQ-3384-009."""

    def test_returns_keys_above_threshold(self):
        """REQ-3384-004: >= N drifts in window -> keys returned."""
        now = datetime.now(timezone.utc).isoformat()
        results = _make_prior_drifted("rule-001::approve->block", 3, now)
        keys = evaluate_window(results, config=ReflectionGateConfig(drift_threshold_n=3, drift_window_days=30))
        assert "rule-001::approve->block" in keys

    def test_does_not_return_keys_below_threshold(self):
        """REQ-3384-005: < N drifts -> empty list."""
        now = datetime.now(timezone.utc).isoformat()
        results = _make_prior_drifted("rule-001::approve->block", 2, now)
        keys = evaluate_window(results, config=ReflectionGateConfig(drift_threshold_n=3, drift_window_days=30))
        assert keys == []

    def test_filters_by_window(self):
        """Expired results outside window are not counted."""
        now = datetime.now(timezone.utc).isoformat()
        old = (datetime.now(timezone.utc) - timedelta(days=20)).isoformat()
        results = list(_make_prior_drifted("rule-001::approve->block", 3, old))
        # Only 3 results but all are 20 days old, window is 14 days
        keys = evaluate_window(results, config=ReflectionGateConfig(drift_threshold_n=3, drift_window_days=14))
        assert keys == []

    def test_ignores_confirmed_results(self):
        """CONFIRMED results do not contribute to drift counts."""
        br = _make_boundary_result(state=ExecutionBoundaryState.approve, source_rule_refs=("rule-001",))
        now = datetime.now(timezone.utc).isoformat()
        confirmed = ReflectionResult(
            verdict=ReflectionVerdict.CONFIRMED,
            decision_id="dec-conf",
            rule_ref="rule-001",
            expected_state=ExecutionBoundaryState.approve,
            actual_state=ExecutionBoundaryState.approve,
            boundary_result=br,
            reflected_at=now,
            rule_pair_key="rule-001::approve->approve",
            drift_count=0,
            window_start=now,
            note=None,
        )
        keys = evaluate_window([confirmed], config=ReflectionGateConfig(drift_threshold_n=1, drift_window_days=30))
        assert keys == []

    def test_multiple_rule_pairs(self):
        """Multiple distinct rule_pair_keys handled independently."""
        now = datetime.now(timezone.utc).isoformat()
        a = _make_prior_drifted("rule-a::approve->block", 3, now)
        b = _make_prior_drifted("rule-b::hold->deny", 5, now)
        keys = evaluate_window(a + b, config=ReflectionGateConfig(drift_threshold_n=3, drift_window_days=30))
        assert "rule-a::approve->block" in keys
        assert "rule-b::hold->deny" in keys

    def test_sorted_output(self):
        """Output is sorted alphabetically by key."""
        now = datetime.now(timezone.utc).isoformat()
        b = _make_prior_drifted("rule-b::hold->deny", 3, now)
        a = _make_prior_drifted("rule-a::approve->block", 3, now)
        keys = evaluate_window(a + b, config=ReflectionGateConfig(drift_threshold_n=3, drift_window_days=30))
        assert keys == sorted(keys)


# --------------------------------------------------------------------------- TestAutoEnterLifecycle


class TestAutoEnterLifecycle:
    """REQ-3384-006, REQ-3384-012."""

    def test_returns_proposal_id(self):
        """REQ-3384-006: returns proposal_id on successful submit_observation."""
        with patch(
            "runtime.governance.resilience.learning_lifecycle.submit_observation",
            return_value=(MagicMock(proposal_id="prop-001"), MagicMock()),
        ) as mock_submit:
            proposal_id = auto_enter_lifecycle(
                "rule-001::approve->block",
                count=3,
                observer_id="reflection_gate",
            )
            assert proposal_id is not None
            assert "reflection-rule-001" in proposal_id

    def test_calls_submit_observation_with_correct_payload(self):
        """submit_observation receives structured payload with drift metadata."""
        with patch(
            "runtime.governance.resilience.learning_lifecycle.submit_observation",
            return_value=(MagicMock(proposal_id="prop-001"), MagicMock()),
        ) as mock_submit:
            auto_enter_lifecycle(
                "rule-001::approve->block",
                count=3,
                observer_id="reflection_gate",
            )
            call_kwargs = mock_submit.call_args.kwargs
            assert call_kwargs["observation_author"] == "reflection_gate"
            assert call_kwargs["pattern_source"] == "reflection_gate:rule-001::approve->block"
            assert call_kwargs["proposed_policy_delta"]["rule_pair_key"] == "rule-001::approve->block"
            assert call_kwargs["proposed_policy_delta"]["drift_count"] == 3
            assert call_kwargs["proposed_policy_delta"]["source"] == "reflection_gate"

    def test_no_human_gate_between_detection_and_entry(self):
        """REQ-3384-012: structural constraint — no intermediate gate."""
        call_count = [0]

        def _fake_submit(**kwargs):
            call_count[0] += 1
            return MagicMock(proposal_id="prop-001"), MagicMock()

        with patch(
            "runtime.governance.resilience.learning_lifecycle.submit_observation",
            _fake_submit,
        ):
            auto_enter_lifecycle("rule-001::approve->block", 3, "reflection_gate")
        assert call_count[0] == 1  # called directly, no gates in between


# --------------------------------------------------------------------------- TestExportResults


class TestExportResults:
    """REQ-3384-007."""

    def test_uses_default_store_when_none_injected(self):
        """Fallback path loads from default ResilienceStore."""
        with patch(
            "runtime.governance.reflection_gate._load_from_default_store",
            return_value=iter([]),
        ):
            exported = export_results()
            assert exported["schema_version"] == "1"
            assert exported["results"] == []

    def test_returns_schema_version_and_generated_at(self):
        """Export has schema_version and generated_at."""
        store = MagicMock()
        store.iter_reflection_results.return_value = iter([])
        exported = export_results(store=store)
        assert exported["schema_version"] == "1"
        assert "generated_at" in exported
        assert exported["results"] == []

    def test_sorts_by_reflected_at(self):
        """Results sorted by (reflected_at, decision_id)."""
        br = _make_boundary_result()
        early = "2026-01-01T00:00:00+00:00"
        late = "2026-06-01T00:00:00+00:00"

        r1 = {
            "verdict": "confirmed",
            "decision_id": "dec-a",
            "rule_ref": "rule-001",
            "expected_state": "approve",
            "actual_state": "approve",
            "boundary_result": br.to_dict(),
            "reflected_at": late,
            "rule_pair_key": "rule-001::approve->approve",
            "drift_count": 0,
            "window_start": early,
            "note": None,
        }
        r2 = dict(r1)
        r2["reflected_at"] = early
        r2["decision_id"] = "dec-b"

        store = MagicMock()
        store.iter_reflection_results.return_value = iter([r1, r2])
        exported = export_results(store=store)
        assert exported["results"][0]["reflected_at"] == early
        assert exported["results"][1]["reflected_at"] == late

    def test_filters_by_since(self):
        """since parameter filters results."""
        br = _make_boundary_result()
        early = "2026-01-01T00:00:00+00:00"
        mid = "2026-03-01T00:00:00+00:00"
        late = "2026-06-01T00:00:00+00:00"

        r1 = {
            "verdict": "confirmed",
            "decision_id": "dec-1",
            "rule_ref": "rule-001",
            "expected_state": "approve",
            "actual_state": "approve",
            "boundary_result": br.to_dict(),
            "reflected_at": early,
            "rule_pair_key": "rule-001::approve->approve",
            "drift_count": 0,
            "window_start": early,
            "note": None,
        }
        r2 = dict(r1)
        r2["reflected_at"] = mid
        r2["decision_id"] = "dec-2"
        r3 = dict(r1)
        r3["reflected_at"] = late
        r3["decision_id"] = "dec-3"

        store = MagicMock()
        store.iter_reflection_results.return_value = iter([r1, r2, r3])
        exported = export_results(since=mid, store=store)
        assert len(exported["results"]) == 2


# --------------------------------------------------------------------------- TestActionMemoryIntegration


class TestActionMemoryIntegration:
    """REQ-3384-003."""

    def test_observe_drift_creates_pattern_signature(self):
        """DRIFTED result -> PatternSignature with rule_drift kind."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        result = reflect(br, rules)
        assert result.verdict == ReflectionVerdict.DRIFTED

        with (
            patch(
                "runtime.governance.infrastructure.action_memory.observe",
                return_value=MagicMock(
                    entry=MagicMock(
                        signature=MagicMock(dimension_key="rule-001::approve->block"),
                    ),
                    was_new=True,
                    prior_count=0,
                    memory=MagicMock(),
                ),
            ) as mock_observe,
            patch("runtime.governance.infrastructure.action_memory.persist_entry") as mock_persist,
            patch(
                "runtime.governance.infrastructure.store.get_default_store",
                return_value=MagicMock(iter_memory_entries=MagicMock(return_value=iter([])), append_memory_entry=MagicMock()),
            ),
        ):
            key = observe_drift(result)
            assert key == "rule-001::approve->block"
            assert mock_observe.called
            assert mock_persist.called


# --------------------------------------------------------------------------- TestRoundTrip


class TestRoundTrip:
    """REQ-3384-010."""

    def test_reflection_result_round_trip(self):
        """REQ-3384-010: write -> read -> same values."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        now = datetime.now(timezone.utc).isoformat()
        original = ReflectionResult(
            verdict=ReflectionVerdict.DRIFTED,
            decision_id="dec-001",
            rule_ref="rule-001",
            expected_state=ExecutionBoundaryState.approve,
            actual_state=ExecutionBoundaryState.block,
            boundary_result=br,
            reflected_at=now,
            rule_pair_key="rule-001::approve->block",
            drift_count=1,
            window_start=now,
            note=None,
        )

        # Round-trip through JSONL store
        with tempfile.TemporaryDirectory() as tmpdir:
            from src.protocols.runtime.governance.resilience.store import ResilienceStore
            store = ResilienceStore(base_path=tmpdir)
            store.append_reflection_result(original.to_dict())

            raw = list(store.iter_reflection_results())
            assert len(raw) == 1
            restored = ReflectionResult.from_dict(raw[0])

            assert restored.verdict == original.verdict
            assert restored.decision_id == original.decision_id
            assert restored.rule_ref == original.rule_ref
            assert restored.expected_state == original.expected_state
            assert restored.actual_state == original.actual_state
            assert restored.rule_pair_key == original.rule_pair_key
            assert restored.drift_count == original.drift_count
            assert restored.note == original.note

    def test_confirmed_result_round_trips(self):
        """CONFIRMED result round-trips correctly."""
        br = _make_boundary_result(state=ExecutionBoundaryState.approve, source_rule_refs=("rule-001",))
        now = datetime.now(timezone.utc).isoformat()
        original = ReflectionResult(
            verdict=ReflectionVerdict.CONFIRMED,
            decision_id="dec-conf",
            rule_ref="rule-001",
            expected_state=ExecutionBoundaryState.approve,
            actual_state=ExecutionBoundaryState.approve,
            boundary_result=br,
            reflected_at=now,
            rule_pair_key="rule-001::approve->approve",
            drift_count=0,
            window_start=now,
            note="future anomalous annotation",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            from src.protocols.runtime.governance.resilience.store import ResilienceStore
            store = ResilienceStore(base_path=tmpdir)
            store.append_reflection_result(original.to_dict())

            raw = list(store.iter_reflection_results())
            restored = ReflectionResult.from_dict(raw[0])
            assert restored.verdict == ReflectionVerdict.CONFIRMED
            assert restored.note == "future anomalous annotation"

    def test_to_dict_from_dict_all_verdicts(self):
        """Every verdict state survives to_dict/from_dict round-trip."""
        br = _make_boundary_result()
        now = datetime.now(timezone.utc).isoformat()
        for verdict in ReflectionVerdict:
            original = ReflectionResult(
                verdict=verdict,
                decision_id="dec-001",
                rule_ref="rule-001",
                expected_state=ExecutionBoundaryState.approve,
                actual_state=ExecutionBoundaryState.approve if verdict == ReflectionVerdict.CONFIRMED else ExecutionBoundaryState.block,
                boundary_result=br,
                reflected_at=now,
                rule_pair_key="rule-001::approve->approve",
                drift_count=0,
                window_start=now,
                note=None,
            )
            restored = ReflectionResult.from_dict(original.to_dict())
            assert restored.verdict == verdict


# --------------------------------------------------------------------------- TestToDict


class TestToDict:
    def test_to_dict_includes_all_fields(self):
        """to_dict() includes every ReflectionResult field."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        now = datetime.now(timezone.utc).isoformat()
        result = ReflectionResult(
            verdict=ReflectionVerdict.DRIFTED,
            decision_id="dec-001",
            rule_ref="rule-001",
            expected_state=ExecutionBoundaryState.approve,
            actual_state=ExecutionBoundaryState.block,
            boundary_result=br,
            reflected_at=now,
            rule_pair_key="rule-001::approve->block",
            drift_count=1,
            window_start=now,
            note="test",
        )
        d = result.to_dict()
        assert d["verdict"] == "drifted"
        assert d["decision_id"] == "dec-001"
        assert d["rule_ref"] == "rule-001"
        assert d["expected_state"] == "approve"
        assert d["actual_state"] == "block"
        assert d["rule_pair_key"] == "rule-001::approve->block"
        assert d["drift_count"] == 1
        assert d["note"] == "test"
        assert "boundary_result" in d
        assert "reflected_at" in d
        assert "window_start" in d


# --------------------------------------------------------------------------- TestBoundaryResultContract


class TestBoundaryResultContract:
    """Validate BoundaryResult used correctly in reflection gate."""

    def test_boundary_result_immutable(self):
        """ReflectionResult preserves BoundaryResult immutably."""
        br = _make_boundary_result(
            decision_id="dec-original",
            state=ExecutionBoundaryState.hold,
            source_rule_refs=("rule-x",),
        )
        now = datetime.now(timezone.utc).isoformat()
        result = ReflectionResult(
            verdict=ReflectionVerdict.CONFIRMED,
            decision_id="dec-001",
            rule_ref="rule-x",
            expected_state=ExecutionBoundaryState.hold,
            actual_state=ExecutionBoundaryState.hold,
            boundary_result=br,
            reflected_at=now,
            rule_pair_key="rule-x::hold->hold",
            drift_count=0,
            window_start=now,
        )
        assert result.boundary_result.decision_id == "dec-original"
        assert result.boundary_result.state == ExecutionBoundaryState.hold
        assert result.boundary_result.source_rule_refs == ("rule-x",)


# --------------------------------------------------------------------------- TestDefaultConfig


class TestDefaultConfig:
    def test_default_n_is_3(self):
        cfg = ReflectionGateConfig()
        assert cfg.drift_threshold_n == 3

    def test_default_window_is_14_days(self):
        cfg = ReflectionGateConfig()
        assert cfg.drift_window_days == 14

    def test_custom_config(self):
        cfg = ReflectionGateConfig(drift_threshold_n=5, drift_window_days=30)
        assert cfg.drift_threshold_n == 5
        assert cfg.drift_window_days == 30


# --------------------------------------------------------------------------- TestReflectionGateMonitorIntegration


class TestReflectionGateMonitorIntegration:
    """REQ-3410-003 through REQ-3410-010 — MonitorRegistry wiring tests."""

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _make_registry_with_status(monitor_id: str, status: AssuranceStatus) -> MonitorRegistry:
        """Create a real MonitorRegistry with a monitor whose latest verification has the given status."""
        registry = MonitorRegistry()
        registry.register(
            monitor_id=monitor_id,
            target=MonitorTarget.claim_gate,
            owner="test-owner",
        )
        registry.record_verification(
            VerificationResult(
                monitor_id=monitor_id,
                target=MonitorTarget.claim_gate,
                status=status,
            ),
            verifier="test-verifier",
        )
        return registry

    @staticmethod
    def _make_registry_unregistered() -> MonitorRegistry:
        """Create an empty MonitorRegistry with no registered monitors."""
        return MonitorRegistry()

    # ----------------------------------------------------------------- REQ-3410-003 non-current status tests

    def test_drifted_unreliable_on_stale_monitor(self):
        """REQ-3410-003: state mismatch + stale monitor -> DRIFTED_UNRELIABLE."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        registry = self._make_registry_with_status("rule-001", AssuranceStatus.stale)

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert result.note == "monitor_status=stale"

    def test_drifted_unreliable_on_failed_monitor(self):
        """REQ-3410-003: state mismatch + failed monitor -> DRIFTED_UNRELIABLE."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        registry = self._make_registry_with_status("rule-001", AssuranceStatus.failed)

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert result.note == "monitor_status=failed"

    def test_drifted_unreliable_on_saturated_monitor(self):
        """REQ-3410-003: state mismatch + saturated monitor -> DRIFTED_UNRELIABLE."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        registry = self._make_registry_with_status("rule-001", AssuranceStatus.saturated)

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert result.note == "monitor_status=saturated"

    def test_drifted_unreliable_on_unknown_monitor(self):
        """REQ-3410-003: state mismatch + unknown monitor -> DRIFTED_UNRELIABLE."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        # Register a monitor but don't record any verification -> unknown status
        registry = MonitorRegistry()
        registry.register(
            monitor_id="rule-001",
            target=MonitorTarget.claim_gate,
            owner="test-owner",
        )

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert result.note == "monitor_status=unknown"

    # ----------------------------------------------------------------- REQ-3410-007 UnknownMonitorError

    def test_drifted_unreliable_when_monitor_unknown_error(self):
        """REQ-3410-007: UnknownMonitorError treated as unknown -> DRIFTED_UNRELIABLE."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-unreg",))
        rules = _make_rule_map(**{"rule-unreg": ExecutionBoundaryState.approve})
        registry = self._make_registry_unregistered()

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE
        assert result.note == "monitor_status=unknown"

    # ----------------------------------------------------------------- REQ-3410-004 current monitor preserves DRIFTED

    def test_drifted_preserved_on_current_monitor(self):
        """REQ-3410-004: state mismatch + current monitor -> DRIFTED (existing path)."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        registry = self._make_registry_with_status("rule-001", AssuranceStatus.current)

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.DRIFTED
        assert result.note is None

    # ----------------------------------------------------------------- REQ-3410-010 backward compat

    def test_drifted_preserved_when_no_registry(self):
        """REQ-3410-010: monitor_registry=None preserves DRIFTED path (backward compat)."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})

        result = reflect(br, rules)
        assert result.verdict == ReflectionVerdict.DRIFTED
        assert result.note is None

    # ----------------------------------------------------------------- REQ-3410-006 action memory

    def test_observe_drift_records_drifted_unreliable_to_action_memory(self):
        """REQ-3410-006: DRIFTED_UNRELIABLE result recorded to action_memory."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        registry = self._make_registry_with_status("rule-001", AssuranceStatus.stale)

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE

        with (
            patch(
                "runtime.governance.infrastructure.action_memory.observe",
                return_value=MagicMock(
                    entry=MagicMock(
                        signature=MagicMock(dimension_key="rule-001::approve->block"),
                    ),
                    was_new=True,
                    prior_count=0,
                    memory=MagicMock(),
                ),
            ) as mock_observe,
            patch("runtime.governance.infrastructure.action_memory.persist_entry") as mock_persist,
            patch(
                "runtime.governance.infrastructure.store.get_default_store",
                return_value=MagicMock(iter_memory_entries=MagicMock(return_value=iter([])), append_memory_entry=MagicMock()),
            ),
        ):
            key = observe_drift(result)
            assert key == "rule-001::approve->block"
            assert mock_observe.called
            assert mock_persist.called

    # ----------------------------------------------------------------- REQ-3410-005 no auto lifecycle for unreliable

    def test_evaluate_window_excludes_drifted_unreliable(self):
        """REQ-3410-005, REQ-3410-008: DRIFTED_UNRELIABLE excluded from evaluate_window threshold."""
        br = _make_boundary_result(state=ExecutionBoundaryState.block, source_rule_refs=("rule-001",))
        now = datetime.now(timezone.utc).isoformat()

        # Create N DRIFTED_UNRELIABLE results (should NOT trigger threshold)
        unreliable_results = []
        for i in range(5):
            unreliable_results.append(ReflectionResult(
                verdict=ReflectionVerdict.DRIFTED_UNRELIABLE,
                decision_id=f"dec-unrel-{i}",
                rule_ref="rule-001",
                expected_state=ExecutionBoundaryState.approve,
                actual_state=ExecutionBoundaryState.block,
                boundary_result=br,
                reflected_at=now,
                rule_pair_key="rule-001::approve->block",
                drift_count=i + 1,
                window_start=now,
                note="monitor_status=stale",
            ))

        keys = evaluate_window(unreliable_results, config=ReflectionGateConfig(drift_threshold_n=1, drift_window_days=30))
        assert keys == []  # DRIFTED_UNRELIABLE not counted toward threshold

    # ----------------------------------------------------------------- REQ-3410 no mismatch = CONFIRMED

    def test_confirmed_regardless_of_monitor_status(self):
        """No state mismatch -> CONFIRMED even with non-current monitor."""
        br = _make_boundary_result(state=ExecutionBoundaryState.approve, source_rule_refs=("rule-001",))
        rules = _make_rule_map(**{"rule-001": ExecutionBoundaryState.approve})
        registry = self._make_registry_with_status("rule-001", AssuranceStatus.stale)

        result = reflect(br, rules, monitor_registry=registry)
        assert result.verdict == ReflectionVerdict.CONFIRMED
        assert result.note is None
