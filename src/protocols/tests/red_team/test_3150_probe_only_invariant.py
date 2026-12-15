"""WQ-UNI-3150 — Probe-only invariant.

The red-team integration adapter must NOT mutate persisted Orin state.
Allowed side-effects:
  * append to runtime_state/witness_events.jsonl
  * in-memory VulnerabilityLog mutation
  * in-memory IntegrityMonitor record_failure() ticks

Forbidden:
  * any other file written under the project root
  * importing any persistence writer (Supabase / EVF / OBEXGATE / SQLite)
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from src.protocols.runtime.red_team.exercise_runner import RedTeamExerciseRunner
from src.protocols.runtime.red_team.integration import RedTeamScheduler
from src.protocols.runtime.red_team.scenario_registry import build_default_registry
from src.protocols.runtime.red_team.vulnerability_log import VulnerabilityLog


_INTEGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "runtime"
    / "red_team"
    / "integration.py"
)


# Substrings that, if present in any imported module name from
# integration.py, would constitute a violation of the probe-only contract.
_FORBIDDEN_IMPORT_FRAGMENTS = (
    "supabase",
    "tools.ticketing",
    "runtime.evf.intake",
    "runtime.persistence",
    "runtime.compliance.aku_oku.supabase_persistence",
    "runtime.prism.api.history",
    "sqlite3",
)


def _imports(module_path: Path) -> set[str]:
    tree = ast.parse(module_path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.add(node.module)
    return found


def test_integration_module_has_no_persistence_imports():
    imports = _imports(_INTEGRATION_PATH)
    offenders = [
        i
        for i in imports
        if any(frag in i for frag in _FORBIDDEN_IMPORT_FRAGMENTS)
    ]
    assert offenders == [], (
        f"runtime/red_team/integration.py imports forbidden persistence modules: "
        f"{offenders}. The probe-only contract requires no persisted-state writers."
    )


def test_run_all_only_writes_witness_jsonl(tmp_path: Path):
    """Run all 6 baseline scenarios + RT-NO-PROBE (error outcome); assert only witness log created."""
    reg = build_default_registry()
    # Register scenario with no probe — runner returns error outcome, exercising witness path
    from src.protocols.runtime.red_team.scenario_registry import AdversarialScenario

    reg.register(AdversarialScenario(
        id="RT-NO-PROBE",
        name="No Probe",
        category="injection",
        description="No probe impl — forces error outcome for witness path test",
        target_module="runtime.red_team.exercise_runner",
        expected_detection=True,
    ))
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()
    sched = RedTeamScheduler(runner, log, monitor=None, project_root=tmp_path)

    # Snapshot before
    before = {p for p in tmp_path.rglob("*") if p.is_file()}
    sched.run_all()
    after = {p for p in tmp_path.rglob("*") if p.is_file()}

    new_files = after - before
    # Exactly one new file: the witness log.
    assert len(new_files) == 1, f"unexpected new files: {new_files}"
    new_path = next(iter(new_files))
    rel = new_path.relative_to(tmp_path).as_posix()
    assert rel == "runtime_state/witness_events.jsonl", (
        f"only runtime_state/witness_events.jsonl may be written, got {rel}"
    )


def test_scheduler_does_not_mutate_registry(tmp_path: Path):
    """The registry must be read-only across a run_all() invocation."""
    reg = build_default_registry()
    runner = RedTeamExerciseRunner(reg)
    log = VulnerabilityLog()
    sched = RedTeamScheduler(runner, log, project_root=tmp_path)

    before_ids = [s.id for s in reg.list_all()]
    before_len = len(reg)
    sched.run_all()
    after_ids = [s.id for s in reg.list_all()]

    assert after_ids == before_ids
    assert len(reg) == before_len
