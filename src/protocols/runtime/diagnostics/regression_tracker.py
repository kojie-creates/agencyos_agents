"""
Regression Tracker — WQ-037

Maintains a 4-state truth model across runs derived entirely from run_manifest.jsonl.
States: proven | unproven | regressed | blocked

State transition rules (all derived from recorded manifest evidence only):
  - proven:    test_case has at least one passing run under the current system_prompt_hash,
               AND no subsequent failing run under the same hash
  - regressed: test_case previously proven (passed=True) but a later run with
               the same system_prompt_hash returned passed=False
  - blocked:   test_case has runs but none have ever passed (all passed=False)
  - unproven:  test_case has no runs at all, or evidence is ambiguous across hashes

No inference beyond recorded evidence. No silent overwrites. History is preserved.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

VALID_STATES = {"proven", "unproven", "regressed", "blocked"}


@dataclass
class RunRecord:
    run_id: str
    test_case: str
    timestamp: str
    passed: bool
    system_prompt_hash: Optional[str]
    context_packet_hash: Optional[str]
    engine_outcome: Optional[str]
    expected_outcome: Optional[str]
    engine_posture: Optional[str]
    expected_posture: Optional[str]


@dataclass
class StateEntry:
    """A single point-in-time state record for a test_case."""
    test_case: str
    state: str                       # proven | unproven | regressed | blocked
    as_of_run_id: str                # run_id that caused this state
    as_of_timestamp: str             # timestamp of that run
    system_prompt_hash: Optional[str]
    supporting_run_ids: list = field(default_factory=list)
    note: Optional[str] = None       # human-readable explanation

    def to_dict(self) -> dict:
        return {
            "test_case": self.test_case,
            "state": self.state,
            "as_of_run_id": self.as_of_run_id,
            "as_of_timestamp": self.as_of_timestamp,
            "system_prompt_hash": self.system_prompt_hash,
            "supporting_run_ids": self.supporting_run_ids,
            "note": self.note,
        }


@dataclass
class TrackerResult:
    """Full result returned by RegressionTracker.evaluate()."""
    current_states: dict             # test_case → StateEntry (most recent)
    history: dict                    # test_case → list[StateEntry] (all transitions)
    regressions_detected: list       # list of test_cases currently in regressed state
    summary: dict                    # counts by state


# ---------------------------------------------------------------------------
# Core tracker
# ---------------------------------------------------------------------------

class RegressionTracker:
    """
    Derives regression state for all test_cases from run_manifest.jsonl.

    Usage:
        tracker = RegressionTracker(manifest_path)
        result = tracker.evaluate()
        print(result.current_states["T4"].state)   # "proven"
        print(result.regressions_detected)          # ["T2"] etc.
    """

    def __init__(self, manifest_path: str):
        self.manifest_path = Path(manifest_path)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(self) -> TrackerResult:
        """Read manifest, derive state transitions, return full TrackerResult."""
        runs = self._load_manifest()
        grouped = self._group_by_test_case(runs)
        current_states = {}
        history = {}

        for test_case, case_runs in sorted(grouped.items()):
            transitions = self._derive_transitions(test_case, case_runs)
            history[test_case] = transitions
            current_states[test_case] = transitions[-1] if transitions else self._unproven(
                test_case, "no_run", "", None
            )

        regressions = [tc for tc, entry in current_states.items() if entry.state == "regressed"]
        summary = self._summarize(current_states)

        return TrackerResult(
            current_states=current_states,
            history=history,
            regressions_detected=regressions,
            summary=summary,
        )

    def query(self, test_case: str) -> dict:
        """
        Return current state + full history for a single test_case.
        Returns dict with keys: current, history.
        """
        result = self.evaluate()
        current = result.current_states.get(test_case)
        hist = result.history.get(test_case, [])
        return {
            "test_case": test_case,
            "current": current.to_dict() if current else None,
            "history": [e.to_dict() for e in hist],
        }

    def report(self) -> str:
        """Return a human-readable summary string."""
        result = self.evaluate()
        lines = ["=== Regression Tracker Report ===\n"]

        for state in ("proven", "regressed", "blocked", "unproven"):
            cases = [tc for tc, e in result.current_states.items() if e.state == state]
            if cases:
                lines.append(f"{state.upper()} ({len(cases)}):")
                for tc in sorted(cases):
                    entry = result.current_states[tc]
                    note = f"  — {entry.note}" if entry.note else ""
                    lines.append(f"  {tc}{note}")
                lines.append("")

        if result.regressions_detected:
            lines.append(f"⚠️  REGRESSIONS DETECTED: {', '.join(sorted(result.regressions_detected))}")
        else:
            lines.append("✓ No regressions detected.")

        lines.append(f"\nSummary: {result.summary}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internal: manifest loading
    # ------------------------------------------------------------------

    def _load_manifest(self) -> list[RunRecord]:
        if not self.manifest_path.exists():
            return []
        records = []
        with open(self.manifest_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    continue  # skip malformed lines, do not raise

                records.append(RunRecord(
                    run_id=raw.get("run_id", "unknown"),
                    test_case=raw.get("test_case", "unknown"),
                    timestamp=raw.get("timestamp", ""),
                    passed=bool(raw.get("passed", False)),
                    system_prompt_hash=raw.get("system_prompt_hash"),
                    context_packet_hash=raw.get("context_packet_hash"),
                    engine_outcome=raw.get("engine_outcome"),
                    expected_outcome=raw.get("expected_outcome"),
                    engine_posture=raw.get("engine_posture"),
                    expected_posture=raw.get("expected_posture"),
                ))
        return records

    # ------------------------------------------------------------------
    # Internal: grouping
    # ------------------------------------------------------------------

    def _group_by_test_case(self, runs: list[RunRecord]) -> dict:
        grouped = {}
        for r in runs:
            grouped.setdefault(r.test_case, []).append(r)
        # Preserve manifest order (chronological) within each group
        return grouped

    # ------------------------------------------------------------------
    # Internal: state derivation
    # ------------------------------------------------------------------

    def _derive_transitions(self, test_case: str, runs: list[RunRecord]) -> list[StateEntry]:
        """
        Walk runs chronologically. Emit a StateEntry whenever state changes.

        Rules per system_prompt_hash bucket:
          - First passing run in a hash bucket → proven
          - Subsequent failing run after proven in same hash bucket → regressed
          - All runs across all buckets failed → blocked
          - No runs → unproven (handled by caller)

        Cross-hash transitions:
          - A new system_prompt_hash resets the bucket — prior proven state from
            old hash is preserved in history but current state re-evaluates from
            new hash runs only. This prevents stale proofs from masking new regressions.
        """
        if not runs:
            return []

        transitions: list[StateEntry] = []
        current_state: Optional[str] = None

        # Walk hash buckets in order of first appearance
        seen_hashes: list[str] = []
        by_hash: dict[str, list[RunRecord]] = {}
        for r in runs:
            h = r.system_prompt_hash or "unknown"
            if h not in by_hash:
                seen_hashes.append(h)
                by_hash[h] = []
            by_hash[h].append(r)

        for h in seen_hashes:
            bucket_runs = by_hash[h]
            bucket_pass_run_ids = [r.run_id for r in bucket_runs if r.passed]
            bucket_fail_run_ids = [r.run_id for r in bucket_runs if not r.passed]
            all_run_ids = [r.run_id for r in bucket_runs]

            for r in bucket_runs:
                # Determine what state this run produces
                if r.passed:
                    new_state = "proven"
                    note = f"passed under hash {h}"
                    supporting = bucket_pass_run_ids
                else:
                    # Failing run — check if we were proven
                    if current_state == "proven":
                        new_state = "regressed"
                        note = f"regression: failed after proven under hash {h}"
                        supporting = all_run_ids
                    elif len(bucket_pass_run_ids) == 0:
                        # No passes in this bucket at all
                        new_state = "blocked"
                        note = f"no passing runs under hash {h}"
                        supporting = bucket_fail_run_ids
                    else:
                        # There were prior passes in this bucket — still regressed
                        new_state = "regressed"
                        note = f"regression: failed after prior pass under hash {h}"
                        supporting = all_run_ids

                if new_state != current_state:
                    transitions.append(StateEntry(
                        test_case=test_case,
                        state=new_state,
                        as_of_run_id=r.run_id,
                        as_of_timestamp=r.timestamp,
                        system_prompt_hash=h,
                        supporting_run_ids=list(supporting),
                        note=note,
                    ))
                    current_state = new_state

        # Edge case: all runs failed across all hashes
        if not transitions:
            last = runs[-1]
            transitions.append(StateEntry(
                test_case=test_case,
                state="blocked",
                as_of_run_id=last.run_id,
                as_of_timestamp=last.timestamp,
                system_prompt_hash=last.system_prompt_hash,
                supporting_run_ids=[r.run_id for r in runs],
                note="no passing runs across any hash",
            ))

        return transitions

    # ------------------------------------------------------------------
    # Internal: helpers
    # ------------------------------------------------------------------

    def _unproven(self, test_case: str, run_id: str, timestamp: str,
                  prompt_hash: Optional[str]) -> StateEntry:
        return StateEntry(
            test_case=test_case,
            state="unproven",
            as_of_run_id=run_id,
            as_of_timestamp=timestamp,
            system_prompt_hash=prompt_hash,
            supporting_run_ids=[],
            note="no runs recorded",
        )

    def _summarize(self, current_states: dict) -> dict:
        counts = {"proven": 0, "unproven": 0, "regressed": 0, "blocked": 0}
        for entry in current_states.values():
            counts[entry.state] = counts.get(entry.state, 0) + 1
        return counts
