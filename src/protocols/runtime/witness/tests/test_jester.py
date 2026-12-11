"""Tests for runtime.witness.jester — JesterScheduler, DriftDetector, HistoryWriter, policy loading."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
from src.protocols.runtime.witness import jester as J
from src.protocols.runtime.witness.checks import Check


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture
def tmp_history(tmp_path: Path) -> Path:
    return tmp_path / "witness_history.jsonl"


@pytest.fixture
def default_policy() -> J.JesterPolicy:
    return J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.1,
                check_categories=("test_cat",),
            ),
        ),
        history_max_bytes=1024 * 1024,
    )


# --------------------------------------------------------------------------- #
# HistoryWriter — append, rotate, read_tail, file_size
# --------------------------------------------------------------------------- #


def test_history_writer_append(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    w.append({"record_id": "r1", "verdict": "PASS"})
    assert tmp_history.exists()
    lines = tmp_history.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["record_id"] == "r1"
    assert entry["verdict"] == "PASS"


def test_history_writer_append_multiple(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    w.append({"record_id": "r1"})
    w.append({"record_id": "r2"})
    lines = tmp_history.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2


def test_history_writer_read_tail_empty(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    records, truncated = w.read_tail(limit=10)
    assert records == []
    assert truncated is False


def test_history_writer_read_tail_newest_first(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    w.append({"record_id": "r1", "seq": 1})
    w.append({"record_id": "r2", "seq": 2})
    w.append({"record_id": "r3", "seq": 3})
    records, truncated = w.read_tail(limit=10)
    assert len(records) == 3
    assert records[0]["seq"] == 3
    assert records[-1]["seq"] == 1
    assert truncated is False


def test_history_writer_read_tail_truncated(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    for i in range(5):
        w.append({"record_id": f"r{i}", "seq": i})
    records, truncated = w.read_tail(limit=3)
    assert len(records) == 3
    assert records[0]["seq"] == 4
    assert truncated is True


def test_history_writer_read_tail_corrupted_line_skipped(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    w.append({"record_id": "r1", "seq": 1})
    # Manually append a corrupted line.
    with open(tmp_history, "a", encoding="utf-8") as fh:
        fh.write("not-json\n")
    w.append({"record_id": "r3", "seq": 3})
    records, truncated = w.read_tail(limit=10)
    assert len(records) == 2
    assert records[0]["seq"] == 3


def test_history_writer_rotate(tmp_history: Path):
    # Set a tiny max_bytes so the first write triggers rotation.
    w = J.HistoryWriter(tmp_history, max_bytes=1)
    w.append({"record_id": "r1"})
    assert tmp_history.exists()
    path_1 = tmp_history.with_suffix(tmp_history.suffix + ".1")
    w.append({"record_id": "r2"})
    assert path_1.exists()
    assert tmp_history.stat().st_size > 0


def test_history_writer_rotate_truncated_read_tail(tmp_history: Path):
    """Read tail across rotation boundary."""
    w = J.HistoryWriter(tmp_history, max_bytes=1)
    w.append({"record_id": "r1", "seq": 1})
    path_1 = tmp_history.with_suffix(tmp_history.suffix + ".1")
    w.append({"record_id": "r2", "seq": 2})
    w.append({"record_id": "r3", "seq": 3})

    records, truncated = w.read_tail(limit=10)
    assert len(records) >= 2
    assert records[0]["seq"] == 3


def test_history_writer_file_size(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    assert w.file_size() == 0
    w.append({"record_id": "r1"})
    assert w.file_size() > 0


def test_history_writer_path(tmp_history: Path):
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    assert w.path == tmp_history


# --------------------------------------------------------------------------- #
# DriftDetector — compare
# --------------------------------------------------------------------------- #


def _obs(checks: list[tuple[str, bool]], verdict: GateVerdict = GateVerdict.PASS) -> WitnessObservation:
    return WitnessObservation(
        verdict=verdict,
        observed_at="2026-04-30T00:00:00+00:00",
        checks=tuple(checks),
        reasons=(),
        source="test",
    )


def test_drift_detector_prior_none():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        )
    )
    cur = _obs([("check:1", True)])
    report = det.compare(None, cur)
    assert report.exceeded_threshold is False
    assert report.transitions == ()
    assert report.verdict_changed is False
    assert report.compared_record_id is None


def test_drift_detector_no_drift():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        )
    )
    prior = _obs([("check:1", True), ("check:2", False)])
    cur = _obs([("check:1", True), ("check:2", False)])
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is False
    assert report.transitions == ()
    assert report.verdict_changed is False


def test_drift_detector_transition_count_below_threshold():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=False,
        )
    )
    prior = _obs([("check:1", True)])
    cur = _obs([("check:1", False)])
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is False
    assert len(report.transitions) == 1
    assert report.transitions[0] == ("check:1", True, False)
    assert report.verdict_changed is False


def test_drift_detector_transition_count_exceeds_max():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=0,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=False,
        )
    )
    prior = _obs([("check:1", True)])
    cur = _obs([("check:1", False)])
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is True


def test_drift_detector_forbidden_transition():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset({("tls:api.example.com:443", True, False)}),
            verdict_regression_blocks=False,
        )
    )
    prior = _obs([("tls:api.example.com:443", True)])
    cur = _obs([("tls:api.example.com:443", False)])
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is True
    assert len(report.transitions) == 1


def test_drift_detector_verdict_regression():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=5,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        )
    )
    prior = _obs([("check:1", True)], verdict=GateVerdict.PASS)
    cur = _obs([("check:1", True)], verdict=GateVerdict.BLOCK)
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is True
    assert report.verdict_changed is True


def test_drift_detector_verdict_not_regression_pass_to_flag():
    """PASS -> FLAG is not a regression to BLOCK."""
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=5,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        )
    )
    prior = _obs([("check:1", True)], verdict=GateVerdict.PASS)
    cur = _obs([("check:1", True)], verdict=GateVerdict.FLAG)
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is False
    assert report.verdict_changed is True


def test_drift_detector_check_disappears():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=0,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=False,
        )
    )
    prior = _obs([("check:1", True), ("check:2", True)])
    cur = _obs([("check:1", True)])
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is True
    assert ("check:2", True, None) in report.transitions


def test_drift_detector_check_appears():
    det = J.DriftDetector(
        J.DriftThreshold(
            transition_count_max=0,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=False,
        )
    )
    prior = _obs([("check:1", True)])
    cur = _obs([("check:1", True), ("check:2", True)])
    report = det.compare(prior, cur)
    assert report.exceeded_threshold is True
    assert ("check:2", None, True) in report.transitions


# --------------------------------------------------------------------------- #
# DriftThreshold frozen
# --------------------------------------------------------------------------- #


def test_drift_threshold_frozen():
    th = J.DriftThreshold(
        transition_count_max=2,
        forbidden_transitions=frozenset(),
        verdict_regression_blocks=True,
    )
    with pytest.raises(AttributeError):
        th.transition_count_max = 3  # type: ignore[misc]


# --------------------------------------------------------------------------- #
# JesterScheduler — lifecycle
# --------------------------------------------------------------------------- #


class _PassCheck:
    """A check that always passes."""
    name = "test:pass"
    category = "test_cat"

    def check(self) -> tuple[bool, str]:
        return True, "ok"


class _FailCheck:
    """A check that always fails."""
    name = "test:fail"
    category = "test_cat"

    def check(self) -> tuple[bool, str]:
        return False, "something went wrong"


def _make_registry(checks: list[Check] | None = None) -> Any:
    from src.protocols.runtime.witness.checks.registry import CheckRegistry
    reg = CheckRegistry()
    if checks:
        for c in checks:
            reg.register(c)
    return reg


def _make_observer(checks: list[Check] | None = None) -> Any:
    from src.protocols.runtime.witness.observer import WitnessObserver
    return WitnessObserver(registry=_make_registry(checks))


@pytest.fixture
def jester_scheduler(tmp_path: Path) -> J.JesterScheduler:
    """Create a JesterScheduler with a single fast cohort and a pass check."""
    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.05,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=True,
    )
    emitted: list[dict] = []
    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    scheduler = J.JesterScheduler(
        observer=_make_observer([_PassCheck()]),
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=emitted.append,
    )
    return scheduler


def test_jester_scheduler_start_stop(jester_scheduler: J.JesterScheduler):
    """Start and immediately stop — no exceptions."""
    jester_scheduler.start()
    time.sleep(0.15)
    jester_scheduler.stop()
    alive = jester_scheduler.drain(timeout_seconds=2.0)
    assert alive == 0


def test_jester_scheduler_produces_history(jester_scheduler: J.JesterScheduler, tmp_path: Path):
    """Jester writes history rows when running."""
    jester_scheduler.start()
    time.sleep(0.3)
    jester_scheduler.stop()
    jester_scheduler.drain(timeout_seconds=2.0)

    history_path = tmp_path / "history.jsonl"
    assert history_path.exists()
    lines = history_path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) >= 1
    entry = json.loads(lines[0])
    assert entry["schema_version"] == "witness_history.v1"
    assert entry["source"] == "witness_jester"
    assert entry["cohort_velocity_class"] == "SUB_SECOND"


def test_jester_scheduler_drift_on_transition(tmp_path: Path):
    """When a check transitions, drift event is emitted."""
    emitted: list[dict] = []
    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.05,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=0,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=True,
    )
    from src.protocols.runtime.witness.checks.registry import CheckRegistry
    from src.protocols.runtime.witness.observer import WitnessObserver

    reg = CheckRegistry()
    reg.register(_PassCheck())
    observer = WitnessObserver(registry=reg)

    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    scheduler = J.JesterScheduler(
        observer=observer,
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=emitted.append,
    )

    scheduler.start()
    time.sleep(0.15)
    # Swap to fail check to trigger a transition.
    reg.unregister("test:pass")
    reg.register(_FailCheck())
    time.sleep(0.2)
    scheduler.stop()
    scheduler.drain(timeout_seconds=2.0)

    drift_events = [e for e in emitted if e.get("event_type") == "witness_drift.v1"]
    assert len(drift_events) >= 1, f"No drift events emitted in {emitted}"
    ev = drift_events[0]
    assert ev["verdict"] == "BLOCK"
    assert ev["emitted_by"] == "runtime.witness.jester"
    assert "transitions" in ev


def test_jester_scheduler_tetrad_no_direct_block(tmp_path: Path):
    """Jester does not block synchronous callers — only emits events."""
    emitted: list[dict] = []
    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.05,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=0,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=True,
    )
    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    scheduler = J.JesterScheduler(
        observer=_make_observer([_FailCheck()]),
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=emitted.append,
    )

    scheduler.start()
    time.sleep(0.2)
    scheduler.stop()
    scheduler.drain(timeout_seconds=2.0)

    # JesterScheduler has no public method returning a verdict.
    # Verify the scheduler object has no 'observe' method.
    assert not hasattr(scheduler, "observe")


# --------------------------------------------------------------------------- #
# Policy loading
# --------------------------------------------------------------------------- #


def test_load_policy_default():
    """Default policy is returned when env var is unset."""
    policy = J.load_policy_from_env(env={})
    assert len(policy.cohorts) == 3
    assert policy.history_path == J.DEFAULT_HISTORY_PATH
    assert policy.history_max_bytes == J.DEFAULT_HISTORY_MAX_BYTES
    assert policy.drift_threshold.transition_count_max == 2
    assert policy.drift_threshold.verdict_regression_blocks is True


def test_load_policy_default_env_unset(monkeypatch):
    monkeypatch.delenv("WITNESS_JESTER_POLICY_PATH", raising=False)
    policy = J.load_policy_from_env()
    assert len(policy.cohorts) == 3


def test_load_policy_from_json_file(tmp_path: Path):
    policy_file = tmp_path / "policy.json"
    policy_file.write_text(
        json.dumps(
            {
                "cohorts": [
                    {
                        "velocity_class": "SUB_SECOND",
                        "period_seconds": 1.0,
                        "check_categories": ["net"],
                    }
                ],
                "drift_threshold": {
                    "transition_count_max": 5,
                    "forbidden_transitions": [],
                    "verdict_regression_blocks": False,
                },
                "history_path": str(tmp_path / "hist.jsonl"),
                "history_max_bytes": 999,
                "emit_block_on_drift": False,
            }
        ),
        encoding="utf-8",
    )
    policy = J.load_policy_from_env(
        env={"WITNESS_JESTER_POLICY_PATH": str(policy_file)}
    )
    assert len(policy.cohorts) == 1
    assert policy.cohorts[0].velocity_class == "SUB_SECOND"
    assert policy.cohorts[0].period_seconds == 1.0
    assert policy.cohorts[0].check_categories == ("net",)
    assert policy.drift_threshold.transition_count_max == 5
    assert policy.drift_threshold.verdict_regression_blocks is False
    assert policy.history_max_bytes == 999
    assert policy.emit_block_on_drift is False


def test_load_policy_missing_file_falls_back_to_defaults(tmp_path: Path):
    missing = tmp_path / "nope.json"
    policy = J.load_policy_from_env(
        env={"WITNESS_JESTER_POLICY_PATH": str(missing)}
    )
    assert len(policy.cohorts) == 3


def test_load_policy_forbidden_transitions(tmp_path: Path):
    policy_file = tmp_path / "policy.json"
    policy_file.write_text(
        json.dumps(
            {
                "cohorts": [],
                "drift_threshold": {
                    "forbidden_transitions": [["tls:x", True, False]],
                },
            }
        ),
        encoding="utf-8",
    )
    policy = J.load_policy_from_env(
        env={"WITNESS_JESTER_POLICY_PATH": str(policy_file)}
    )
    assert ("tls:x", True, False) in policy.drift_threshold.forbidden_transitions
    assert len(policy.cohorts) == 3


# --------------------------------------------------------------------------- #
# Drift event emission helper
# --------------------------------------------------------------------------- #


def test_append_drift_event_writes_to_events_file(tmp_path: Path):
    event = {
        "event_id": "e1",
        "event_type": "witness_drift.v1",
        "verdict": "BLOCK",
    }
    J._append_drift_event(event, project_root=tmp_path)
    events_path = tmp_path / "runtime_state" / "witness_events.jsonl"
    assert events_path.exists()
    line = events_path.read_text(encoding="utf-8").strip()
    entry = json.loads(line)
    assert entry["event_id"] == "e1"
    assert entry["event_type"] == "witness_drift.v1"


def test_append_drift_event_append(tmp_path: Path):
    """Multiple drift events append, not overwrite."""
    J._append_drift_event({"event_id": "e1"}, project_root=tmp_path)
    J._append_drift_event({"event_id": "e2"}, project_root=tmp_path)
    events_path = tmp_path / "runtime_state" / "witness_events.jsonl"
    lines = events_path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2


# --------------------------------------------------------------------------- #
# Dataclass construction
# --------------------------------------------------------------------------- #


def test_cadence_cohort_defaults():
    c = J.CadenceCohort(
        velocity_class="SUB_SECOND", period_seconds=5.0, check_categories=("net",)
    )
    assert c.velocity_class == "SUB_SECOND"
    assert c.period_seconds == 5.0
    assert c.check_categories == ("net",)


def test_drift_report_fields():
    r = J.DriftReport(
        compared_record_id="rid",
        transitions=(("c1", True, False),),
        verdict_changed=True,
        exceeded_threshold=True,
    )
    assert r.compared_record_id == "rid"
    assert r.transitions == (("c1", True, False),)
    assert r.verdict_changed is True
    assert r.exceeded_threshold is True


def test_jester_policy_defaults():
    p = J.JesterPolicy(
        cohorts=(),
    )
    assert p.history_path == J.DEFAULT_HISTORY_PATH
    assert p.history_max_bytes == J.DEFAULT_HISTORY_MAX_BYTES
    assert p.drift_threshold.transition_count_max == 2
    assert p.drift_threshold.verdict_regression_blocks is True
    assert p.emit_block_on_drift is True


# --------------------------------------------------------------------------- #
# Default cohorts
# --------------------------------------------------------------------------- #


def test_default_cohorts_structure():
    cohorts = J._default_cohorts()
    assert len(cohorts) == 3
    velocity_classes = {c.velocity_class for c in cohorts}
    assert velocity_classes == {"SUB_SECOND", "HUMAN_READABLE", "BATCH"}
    for c in cohorts:
        assert c.period_seconds > 0
        assert len(c.check_categories) > 0


# --------------------------------------------------------------------------- #
# HistoryWriter thread safety (multiple appends)
# --------------------------------------------------------------------------- #


def test_history_writer_concurrent_appends(tmp_history: Path):
    """Multiple threads can append concurrently without data loss."""
    w = J.HistoryWriter(tmp_history, max_bytes=1024 * 1024)
    n = 50
    errors: list[Exception] = []

    def _append(i: int) -> None:
        try:
            w.append({"record_id": f"r{i}", "seq": i})
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=_append, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Append errors: {errors}"
    records, _ = w.read_tail(limit=n * 2)
    assert len(records) == n
