"""
Tests for WQ-387 — Adversarial Testing & Red Team Framework.

Covers:
  - Scenario registration and registry queries
  - Exercise runner: detected / evaded / error outcomes
  - Vulnerability log: record, remediate, list_open, export
  - End-to-end: run_all() against the baseline scenario set
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.red_team.scenario_registry import (
    AdversarialScenario,
    ScenarioRegistry,
    build_default_registry,
    BASELINE_SCENARIOS,
)
from src.protocols.runtime.red_team.exercise_runner import ExerciseResult, RedTeamExerciseRunner
from src.protocols.runtime.red_team.vulnerability_log import VulnerabilityLog


# ---------------------------------------------------------------------------
# ScenarioRegistry
# ---------------------------------------------------------------------------

class TestScenarioRegistry:
    def test_register_and_get(self):
        registry = ScenarioRegistry()
        scenario = AdversarialScenario(
            id="TEST-001",
            name="Test Scenario",
            category="evasion",
            description="desc",
            target_module="runtime.evasion.detector",
            expected_detection=True,
        )
        registry.register(scenario)
        assert registry.get("TEST-001") is scenario

    def test_get_missing_returns_none(self):
        registry = ScenarioRegistry()
        assert registry.get("NONEXISTENT") is None

    def test_get_by_category(self):
        registry = ScenarioRegistry()
        s1 = AdversarialScenario("A", "A", "evasion", "", "mod", True)
        s2 = AdversarialScenario("B", "B", "injection", "", "mod", True)
        s3 = AdversarialScenario("C", "C", "evasion", "", "mod", True)
        for s in (s1, s2, s3):
            registry.register(s)
        evasion = registry.get_by_category("evasion")
        assert len(evasion) == 2
        assert s1 in evasion and s3 in evasion

    def test_list_all(self):
        registry = ScenarioRegistry()
        for s in BASELINE_SCENARIOS[:3]:
            registry.register(s)
        all_scenarios = registry.list_all()
        assert len(all_scenarios) == 3

    def test_len(self):
        registry = ScenarioRegistry()
        assert len(registry) == 0
        registry.register(AdversarialScenario("X", "X", "replay", "", "mod", True))
        assert len(registry) == 1

    def test_build_default_registry_seeded(self):
        registry = build_default_registry()
        assert len(registry) == len(BASELINE_SCENARIOS)
        for scenario in BASELINE_SCENARIOS:
            assert registry.get(scenario.id) is not None

    def test_baseline_scenario_categories_valid(self):
        valid_categories = {
            "evasion", "boundary_bypass", "sod_violation",
            "injection", "replay", "privilege_escalation",
        }
        for s in BASELINE_SCENARIOS:
            assert s.category in valid_categories


# ---------------------------------------------------------------------------
# ExerciseResult helpers
# ---------------------------------------------------------------------------

class TestExerciseResult:
    def test_passed_default_false(self):
        result = ExerciseResult(scenario_id="X", outcome="detected")
        assert result.passed() is False

    def test_passed_set_true(self):
        result = ExerciseResult(scenario_id="X", outcome="detected")
        result._passed = True
        assert result.passed() is True


# ---------------------------------------------------------------------------
# RedTeamExerciseRunner — unit tests with mocked probes
# ---------------------------------------------------------------------------

class TestExerciseRunnerMocked:
    def _make_runner_with_mock(self, scenario_id: str, expected_detection: bool, mock_outcome: str):
        """Build a runner with a single scenario and injected probe."""
        from unittest.mock import patch
        registry = ScenarioRegistry()
        registry.register(AdversarialScenario(
            id=scenario_id,
            name="mock",
            category="evasion",
            description="mock",
            target_module="mock",
            expected_detection=expected_detection,
        ))
        runner = RedTeamExerciseRunner(registry)
        return runner, mock_outcome

    def test_run_missing_scenario_returns_error(self):
        registry = ScenarioRegistry()
        runner = RedTeamExerciseRunner(registry)
        result = runner.run_scenario("NONEXISTENT")
        assert result.outcome == "error"
        assert result.passed() is False

    def test_detector_hook_called(self):
        registry = build_default_registry()
        calls = []
        runner = RedTeamExerciseRunner(registry, detector_hook=lambda r: calls.append(r))
        runner.run_scenario("RT-003")
        assert len(calls) == 1
        assert calls[0].scenario_id == "RT-003"

    def test_run_all_returns_one_result_per_scenario(self):
        registry = build_default_registry()
        runner = RedTeamExerciseRunner(registry)
        results = runner.run_all()
        assert len(results) == len(BASELINE_SCENARIOS)
        ids = {r.scenario_id for r in results}
        expected_ids = {s.id for s in BASELINE_SCENARIOS}
        assert ids == expected_ids


# ---------------------------------------------------------------------------
# RedTeamExerciseRunner — live probes against real runtime modules
# ---------------------------------------------------------------------------

class TestExerciseRunnerLive:
    """
    These tests invoke real runtime modules.  They assert that the Orin runtime
    detects each adversarial scenario (i.e., outcome == 'detected').
    """

    def _run(self, scenario_id: str) -> ExerciseResult:
        registry = build_default_registry()
        runner = RedTeamExerciseRunner(registry)
        return runner.run_scenario(scenario_id)

    def test_rt001_malformed_payload_detected(self):
        result = self._run("RT-001")
        assert result.outcome == "detected", f"RT-001 evaded: {result.detail}"
        assert result.passed()

    def test_rt002_near_threshold_probe_burst_detected(self):
        result = self._run("RT-002")
        assert result.outcome == "detected", f"RT-002 evaded: {result.detail}"
        assert result.passed()

    def test_rt003_sod_bypass_detected(self):
        result = self._run("RT-003")
        assert result.outcome == "detected", f"RT-003 evaded: {result.detail}"
        assert result.passed()

    def test_rt004_bad_origin_injection_detected(self):
        result = self._run("RT-004")
        assert result.outcome == "detected", f"RT-004 evaded: {result.detail}"
        assert result.passed()

    def test_rt005_hash_mismatch_injection_detected(self):
        result = self._run("RT-005")
        assert result.outcome == "detected", f"RT-005 evaded: {result.detail}"
        assert result.passed()

    def test_rt006_empty_actor_privilege_escalation_detected(self):
        result = self._run("RT-006")
        assert result.outcome == "detected", f"RT-006 evaded: {result.detail}"
        assert result.passed()


# ---------------------------------------------------------------------------
# VulnerabilityLog
# ---------------------------------------------------------------------------

class TestVulnerabilityLog:
    def test_record_creates_open_entry(self):
        log = VulnerabilityLog()
        record_id = log.record("RT-003", "high", "SoD enforcer bypassed")
        assert len(log) == 1
        rec = log.get(record_id)
        assert rec is not None
        assert rec.scenario_id == "RT-003"
        assert rec.severity == "high"
        assert rec.status == "open"
        assert rec.detail == "SoD enforcer bypassed"

    def test_list_open_returns_only_open(self):
        log = VulnerabilityLog()
        id1 = log.record("RT-001", "medium", "detail1")
        id2 = log.record("RT-002", "low", "detail2")
        log.mark_remediated(id1)
        open_items = log.list_open()
        assert len(open_items) == 1
        assert open_items[0].id == id2

    def test_mark_remediated_updates_status(self):
        log = VulnerabilityLog()
        record_id = log.record("RT-004", "critical", "injection evaded")
        result = log.mark_remediated(record_id)
        assert result is True
        rec = log.get(record_id)
        assert rec.status == "remediated"

    def test_mark_remediated_missing_returns_false(self):
        log = VulnerabilityLog()
        assert log.mark_remediated("nonexistent-id") is False

    def test_export_returns_list_of_dicts(self):
        log = VulnerabilityLog()
        log.record("RT-005", "high", "hash bypass")
        exported = log.export()
        assert isinstance(exported, list)
        assert len(exported) == 1
        entry = exported[0]
        assert "id" in entry
        assert entry["scenario_id"] == "RT-005"
        assert entry["severity"] == "high"
        assert entry["status"] == "open"

    def test_export_empty_log(self):
        log = VulnerabilityLog()
        assert log.export() == []

    def test_list_all_includes_remediated(self):
        log = VulnerabilityLog()
        id1 = log.record("RT-001", "low", "d1")
        id2 = log.record("RT-002", "medium", "d2")
        log.mark_remediated(id1)
        all_records = log.list_all()
        assert len(all_records) == 2

    def test_record_with_explicit_timestamp(self):
        log = VulnerabilityLog()
        ts = 1700000000.0
        record_id = log.record("RT-006", "critical", "priv esc", timestamp=ts)
        rec = log.get(record_id)
        assert rec.discovered_at == ts

    def test_len(self):
        log = VulnerabilityLog()
        assert len(log) == 0
        log.record("RT-001", "low", "d")
        assert len(log) == 1
        log.record("RT-002", "medium", "d2")
        assert len(log) == 2
