"""
Red Team integration adapter — WQ-UNI-3150.

Wires the existing :class:`RedTeamExerciseRunner` into three operational
surfaces without modifying any red_team internals:

1. :class:`runtime.operational_integrity.monitor.IntegrityMonitor` — the
   adapter routes scenario outcomes into ``record_failure`` on the supplied
   monitor instance (probed → not-failed, evaded/error → failed).
2. :class:`runtime.red_team.vulnerability_log.VulnerabilityLog` — every
   ``evaded``/``error`` outcome is appended as a vulnerability record.
3. ``runtime/witness/emitter.emit_red_team_finding`` — every recorded
   vulnerability is also emitted to ``runtime_state/witness_events.jsonl``.

Probe-only contract
-------------------

This adapter never mutates persisted Orin state.  The only side-effects are:

* in-memory append to :class:`VulnerabilityLog`,
* append to the witness JSONL audit log, and
* in-memory ``record_failure`` ticks on the supplied :class:`IntegrityMonitor`.

It deliberately does **not** import any Supabase / EVF / OBEXGATE persistence
writer.  ``tests/red_team/test_3150_probe_only_invariant.py`` enforces this
at the AST level.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from src.protocols.runtime.red_team.exercise_runner import (
    ExerciseResult,
    RedTeamExerciseRunner,
)
from src.protocols.runtime.red_team.vulnerability_log import (
    VulnerabilityLog,
    VulnerabilitySeverity,
)
from src.protocols.runtime.witness.emitter import emit_red_team_finding


def _default_severity(_result: ExerciseResult) -> VulnerabilitySeverity:
    """Default severity classifier — error -> critical, evaded -> high."""
    if _result.outcome == "error":
        return "critical"
    return "high"


class RedTeamScheduler:
    """
    Adapter that drives a :class:`RedTeamExerciseRunner` and routes each
    scenario outcome into the operational-integrity monitor, the
    vulnerability log, and the Witness audit trail.
    """

    def __init__(
        self,
        runner: RedTeamExerciseRunner,
        vulnerability_log: VulnerabilityLog,
        *,
        monitor: Optional[object] = None,
        severity_for: Callable[[ExerciseResult], VulnerabilitySeverity] = _default_severity,
        project_root: Optional[Path] = None,
    ) -> None:
        self._runner = runner
        self._log = vulnerability_log
        self._monitor = monitor
        self._severity_for = severity_for
        self._project_root = project_root

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------

    def _route(self, result: ExerciseResult) -> None:
        """Route a single ExerciseResult to monitor + log + witness."""
        is_failure = result.outcome != "detected"

        if self._monitor is not None:
            # IntegrityMonitor.record_failure exists on the canonical monitor;
            # any scheduler hook with the same shape is acceptable.
            self._monitor.record_failure(failed=is_failure)

        if not is_failure:
            return

        severity = self._severity_for(result)
        record_id = self._log.record(
            scenario_id=result.scenario_id,
            severity=severity,
            detail=result.detail or f"outcome={result.outcome}",
        )
        emit_red_team_finding(
            scenario_id=result.scenario_id,
            outcome=result.outcome,
            detail=result.detail or "",
            severity=severity,
            record_id=record_id,
            project_root=self._project_root,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run_one(self, scenario_id: str) -> ExerciseResult:
        """Run a single scenario and route its outcome."""
        result = self._runner.run_scenario(scenario_id)
        self._route(result)
        return result

    def run_all(self) -> List[ExerciseResult]:
        """Run every scenario in the registry and route each outcome."""
        results = self._runner.run_all()
        for result in results:
            self._route(result)
        return results
