"""WQ-UNI-3150 — RedTeamScheduler routing tests.

Verifies the adapter routes scenario outcomes into the operational-integrity
monitor, the vulnerability log, and the Witness audit trail correctly.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List

import pytest

from src.protocols.runtime.red_team.exercise_runner import (
    ExerciseResult,
    RedTeamExerciseRunner,
)
from src.protocols.runtime.red_team.integration import RedTeamScheduler, _default_severity
from src.protocols.runtime.red_team.scenario_registry import (
    AdversarialScenario,
    ScenarioRegistry,
    build_default_registry,
)
from src.protocols.runtime.red_team.vulnerability_log import VulnerabilityLog


class _StubMonitor:
    """Minimal IntegrityMonitor stand-in capturing record_failure() calls."""

    def __init__(self) -> None:
        self.calls: List[bool] = []

    def record_failure(self, failed: bool = True) -> None:
        self.calls.append(failed)


# ---------------------------------------------------------------------------
# Scenario / probe-table fixtures (private to these tests, no real probes)
# ---------------------------------------------------------------------------

def _registry_with(scenario_ids: List[str]) -> ScenarioRegistry:
    reg = ScenarioRegistry()
    for sid in scenario_ids:
        reg.register(
            AdversarialScenario(
                id=sid,
                name=f"stub {sid}",
                category="evasion",
                description="stub",
                target_module="runtime.stub",
                expected_detection=True,
            )
        )
    return reg


def _patch_probe_map(monkeypatch, mapping):
    import runtime.red_team.exercise_runner as er
    monkeypatch.setattr(er, "_PROBE_MAP", mapping)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_default_severity_classifier():
    err = ExerciseResult(scenario_id="X", outcome="error")
    evd = ExerciseResult(scenario_id="X", outcome="evaded")
    det = ExerciseResult(scenario_id="X", outcome="detected")
    assert _default_severity(err) == "critical"
    assert _default_severity(evd) == "high"
    # detected still gets default 'high' even though the route filter skips it
    assert _default_severity(det) == "high"


def test_run_one_detected_does_not_record(monkeypatch, tmp_path: Path):
    reg = _registry_with(["S-DET"])
    _patch_probe_map(monkeypatch, {"S-DET": lambda: "detected"})
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()
    monitor = _StubMonitor()

    sched = RedTeamScheduler(runner, log, monitor=monitor, project_root=tmp_path)
    result = sched.run_one("S-DET")

    assert result.outcome == "detected"
    assert result.passed() is True
    assert len(log) == 0
    assert monitor.calls == [False]
    # detected outcomes do NOT touch the witness log
    witness = tmp_path / "runtime_state" / "witness_events.jsonl"
    assert not witness.exists()


def test_run_one_evaded_records_and_emits(monkeypatch, tmp_path: Path):
    reg = _registry_with(["S-EVA"])
    _patch_probe_map(monkeypatch, {"S-EVA": lambda: "evaded"})
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()
    monitor = _StubMonitor()

    sched = RedTeamScheduler(runner, log, monitor=monitor, project_root=tmp_path)
    result = sched.run_one("S-EVA")

    assert result.outcome == "evaded"
    assert len(log) == 1
    rec = log.list_open()[0]
    assert rec.severity == "high"
    assert rec.scenario_id == "S-EVA"
    assert monitor.calls == [True]

    witness = tmp_path / "runtime_state" / "witness_events.jsonl"
    assert witness.exists()
    events = [json.loads(line) for line in witness.read_text().splitlines() if line]
    assert len(events) == 1
    assert events[0]["event_type"] == "red_team.finding"
    assert events[0]["scenario_id"] == "S-EVA"
    assert events[0]["severity"] == "high"
    assert events[0]["vulnerability_record_id"] == rec.id


def test_run_one_error_classified_critical(monkeypatch, tmp_path: Path):
    def _boom():
        raise RuntimeError("probe blew up")

    reg = _registry_with(["S-ERR"])
    _patch_probe_map(monkeypatch, {"S-ERR": _boom})
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()
    monitor = _StubMonitor()

    sched = RedTeamScheduler(runner, log, monitor=monitor, project_root=tmp_path)
    result = sched.run_one("S-ERR")

    assert result.outcome == "error"
    assert len(log) == 1
    assert log.list_open()[0].severity == "critical"
    assert monitor.calls == [True]


def test_run_all_routes_each_outcome(monkeypatch, tmp_path: Path):
    reg = _registry_with(["A", "B", "C"])
    _patch_probe_map(
        monkeypatch,
        {
            "A": lambda: "detected",
            "B": lambda: "evaded",
            "C": lambda: "detected",
        },
    )
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()
    monitor = _StubMonitor()

    sched = RedTeamScheduler(runner, log, monitor=monitor, project_root=tmp_path)
    results = sched.run_all()

    assert [r.scenario_id for r in results] == ["A", "B", "C"]
    assert monitor.calls == [False, True, False]
    assert len(log) == 1
    assert log.list_open()[0].scenario_id == "B"


def test_no_monitor_supplied_does_not_explode(monkeypatch, tmp_path: Path):
    reg = _registry_with(["S-EVA"])
    _patch_probe_map(monkeypatch, {"S-EVA": lambda: "evaded"})
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()

    sched = RedTeamScheduler(runner, log, monitor=None, project_root=tmp_path)
    sched.run_one("S-EVA")
    # Witness emission still happens; monitor is optional.
    assert len(log) == 1


def test_custom_severity_classifier(monkeypatch, tmp_path: Path):
    reg = _registry_with(["S-EVA"])
    _patch_probe_map(monkeypatch, {"S-EVA": lambda: "evaded"})
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()

    sched = RedTeamScheduler(
        runner,
        log,
        severity_for=lambda r: "low",
        project_root=tmp_path,
    )
    sched.run_one("S-EVA")
    assert log.list_open()[0].severity == "low"


def test_emit_red_team_finding_swallows_io_errors(monkeypatch, tmp_path: Path):
    """Witness emission must never raise — failures are logged, not propagated."""
    from src.protocols.runtime.witness import emitter as em

    def _bust(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(em, "open", _bust, raising=False)
    # Exception path should be swallowed and event_id still returned.
    eid = em.emit_red_team_finding(
        scenario_id="X",
        outcome="evaded",
        detail="boom",
        severity="high",
        project_root=tmp_path,
    )
    assert isinstance(eid, str) and eid


def test_run_all_against_baseline_registry_smoke(tmp_path: Path):
    """End-to-end on the real baseline registry — no monkey-patching.

    Exercises real probes; guarantees the wiring is reachable in production
    shape. We assert only that the call returns the expected number of
    results and never raises.
    """
    reg = build_default_registry()
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()
    monitor = _StubMonitor()
    sched = RedTeamScheduler(runner, log, monitor=monitor, project_root=tmp_path)

    results = sched.run_all()
    assert len(results) == len(reg)
    assert len(monitor.calls) == len(reg)
