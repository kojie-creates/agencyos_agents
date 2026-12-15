"""Jester continuous-drift detection loop — WQ-UNI-3119.

Jester runs inside the WitnessDaemon process as a second long-lived thread,
alongside the IPC accept loop.  It schedules checks by velocity class cohort,
records observations to a JSONL history file, and emits witness_drift.v1 events
when drift exceeds the configured threshold.

Tetrad role: Jester is Witness (continuous observation), not Arbiter.  It emits
testimony via drift events but never directly BLOCKs callers.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
from src.protocols.runtime.witness.checks.registry import CheckRegistry

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Defaults
# --------------------------------------------------------------------------- #

DEFAULT_HISTORY_PATH = Path("runtime_state") / "witness_history.jsonl"
DEFAULT_HISTORY_MAX_BYTES = 10 * 1024 * 1024  # 10 MiB

# --------------------------------------------------------------------------- #
# Dataclasses
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class CadenceCohort:
    """A group of checks that run at the same cadence."""

    velocity_class: str  # SUB_SECOND | HUMAN_READABLE | BATCH
    period_seconds: float
    check_categories: tuple[str, ...]


@dataclass(frozen=True)
class DriftThreshold:
    """Thresholds that trigger a drift event."""

    transition_count_max: int
    forbidden_transitions: frozenset[tuple[str, bool, bool]]
    verdict_regression_blocks: bool


@dataclass(frozen=True)
class JesterPolicy:
    """Complete policy for the Jester scheduler."""

    cohorts: tuple[CadenceCohort, ...]
    history_path: Path = field(default_factory=lambda: DEFAULT_HISTORY_PATH)
    history_max_bytes: int = DEFAULT_HISTORY_MAX_BYTES
    drift_threshold: DriftThreshold = field(
        default_factory=lambda: DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        )
    )
    emit_block_on_drift: bool = True


@dataclass(frozen=True)
class DriftReport:
    """Result of comparing two consecutive observations."""

    compared_record_id: str | None
    transitions: tuple[tuple[str, bool | None, bool | None], ...]
    verdict_changed: bool
    exceeded_threshold: bool


# --------------------------------------------------------------------------- #
# HistoryWriter
# --------------------------------------------------------------------------- #


class HistoryWriter:
    """Append-only JSONL writer for witness history.

    Handles file rotation: when the file exceeds ``max_bytes``, renames the
    current file to ``<path>.1`` (overwriting any existing ``.1``) and starts
    a fresh file.
    """

    def __init__(self, path: Path, max_bytes: int) -> None:
        self._path = path
        self._max_bytes = max_bytes
        self._lock = threading.Lock()

    # ---- public API ----------------------------------------------------- #

    def append(self, record: dict[str, Any]) -> None:
        """Append one JSONL record under a write lock."""
        self._maybe_rotate()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, separators=(",", ":"), ensure_ascii=False) + "\n"
        with self._lock:
            with open(self._path, "a", encoding="utf-8") as fh:
                fh.write(line)

    def read_tail(self, limit: int = 100) -> tuple[list[dict[str, Any]], bool]:
        """Read the most recent *limit* records from the history file.

        Returns ``(records, truncated)``.  Records are newest-first.
        Reads from ``.1`` sibling first if it exists, then the active file,
        to reconstruct the tail across the rotation boundary.
        """
        path_1 = self._path.with_suffix(self._path.suffix + ".1")
        lines: list[str] = []
        for p in (path_1, self._path):
            if p.exists():
                with open(p, "r", encoding="utf-8") as fh:
                    lines.extend(fh.readlines())

        # Strip trailing newlines and filter empties, newest first.
        lines = [l.rstrip("\n") for l in lines if l.strip()]

        # Read from the end (newest records appended last).
        all_records: list[dict[str, Any]] = []
        for line in reversed(lines):
            try:
                all_records.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # skip corrupted lines

        truncated = len(all_records) > limit
        return all_records[:limit], truncated

    @property
    def path(self) -> Path:
        return self._path

    def file_size(self) -> int:
        """Return current file size or 0 if the file does not exist."""
        if self._path.exists():
            return self._path.stat().st_size
        return 0

    # ---- internals ------------------------------------------------------ #

    def _maybe_rotate(self) -> None:
        """Rename to .1 if the current file exceeds max_bytes."""
        if self._path.exists() and self._path.stat().st_size >= self._max_bytes:
            path_1 = self._path.with_suffix(self._path.suffix + ".1")
            with self._lock:
                # Re-check under lock
                if self._path.exists() and self._path.stat().st_size >= self._max_bytes:
                    path_1.unlink(missing_ok=True)
                    self._path.rename(path_1)


# --------------------------------------------------------------------------- #
# DriftDetector
# --------------------------------------------------------------------------- #


class DriftDetector:
    """Compares two consecutive observations and produces a DriftReport."""

    def __init__(self, threshold: DriftThreshold) -> None:
        self._threshold = threshold

    def compare(
        self, prior: WitnessObservation | None, current: WitnessObservation
    ) -> DriftReport:
        """Compare two observations and produce a DriftReport.

        *prior* may be ``None`` for the first observation in a cohort, in which
        case the report will have ``exceeded_threshold=False``.
        """
        if prior is None:
            return DriftReport(
                compared_record_id=None,
                transitions=(),
                verdict_changed=False,
                exceeded_threshold=False,
            )

        # Build a name-indexed lookup for each observation's check results.
        prior_map: dict[str, bool] = {}
        for name, passed in prior.checks:
            prior_map[name] = passed
        current_map: dict[str, bool] = {}
        for name, passed in current.checks:
            current_map[name] = passed

        # Collect transitions: checks present in either observation.
        all_names = set(prior_map) | set(current_map)
        transitions: list[tuple[str, bool | None, bool | None]] = []
        for name in sorted(all_names):
            prev = prior_map.get(name)  # None if missing
            cur = current_map.get(name)  # None if missing
            if prev != cur:
                transitions.append((name, prev, cur))

        verdict_changed = prior.verdict != current.verdict
        verdict_regression = (
            prior.verdict == GateVerdict.PASS and current.verdict == GateVerdict.BLOCK
        )

        # Evaluate threshold.
        exceeded = False
        th = self._threshold

        # 1. Transition count exceeds max
        if len(transitions) > th.transition_count_max:
            exceeded = True

        # 2. Any forbidden transition matches
        for name, prev, cur in transitions:
            if (name, prev, cur) in th.forbidden_transitions:
                exceeded = True

        # 3. Verdict regression (PASS -> BLOCK) always trips
        if th.verdict_regression_blocks and verdict_regression:
            exceeded = True

        return DriftReport(
            compared_record_id=None,  # filled in by caller
            transitions=tuple(transitions),
            verdict_changed=verdict_changed,
            exceeded_threshold=exceeded,
        )


# --------------------------------------------------------------------------- #
# JesterScheduler
# --------------------------------------------------------------------------- #


class JesterScheduler:
    """Schedules per-cohort observation loops inside the WitnessDaemon.

    Each cohort gets its own thread that:
      1. Sleeps ``period_seconds`` (interruptible via stop event).
      2. Runs checks matching the cohort's category allowlist.
      3. Builds a ``WitnessObservation``.
      4. Appends to history.
      5. Runs drift detection vs the prior observation.
      6. On drift exceeding threshold: emits a Witness event.
    """

    def __init__(
        self,
        observer: WitnessObserver,
        policy: JesterPolicy,
        history_writer: HistoryWriter,
        drift_detector: DriftDetector,
        emit_event: Callable[[dict], None],
    ) -> None:
        self._observer = observer
        self._policy = policy
        self._history_writer = history_writer
        self._drift_detector = drift_detector
        self._emit_event = emit_event
        self._stop_events: list[threading.Event] = []
        self._threads: list[threading.Thread] = []
        # Prior observations per velocity class.
        self._priors: dict[str, WitnessObservation] = {}

    def history_writer(self) -> HistoryWriter:
        """Expose the history writer for IPC query handlers."""
        return self._history_writer

    def start(self) -> None:
        """Spawn one thread per cohort."""
        for cohort in self._policy.cohorts:
            stop_event = threading.Event()
            self._stop_events.append(stop_event)
            t = threading.Thread(
                target=self._cohort_loop,
                args=(cohort, stop_event),
                name=f"jester-{cohort.velocity_class.lower()}",
                daemon=True,
            )
            self._threads.append(t)
            t.start()

    def stop(self) -> None:
        """Signal all cohort threads to stop.  Idempotent."""
        for ev in self._stop_events:
            ev.set()

    def drain(self, timeout_seconds: float = 5.0) -> int:
        """Wait for all cohort threads to finish.  Returns alive count."""
        deadline = time.monotonic() + timeout_seconds
        for t in self._threads:
            remaining = max(0.0, deadline - time.monotonic())
            t.join(timeout=remaining)
        alive = sum(1 for t in self._threads if t.is_alive())
        return alive

    # ---- internals ------------------------------------------------------ #

    def _cohort_loop(self, cohort: CadenceCohort, stop_event: threading.Event) -> None:
        """Per-cohort infinite loop."""
        while not stop_event.is_set():
            # Sleep in small increments so stop is responsive.
            self._interruptible_sleep(cohort.period_seconds, stop_event)
            if stop_event.is_set():
                return

            try:
                self._run_cohort_cycle(cohort)
            except Exception:  # pragma: no cover -- defensive catch, unreachable in test
                logger.exception(
                    "jester cohort %s cycle failed", cohort.velocity_class
                )

    def _run_cohort_cycle(self, cohort: CadenceCohort) -> None:
        """Run one observation cycle for a single cohort."""
        # Build the observation using only the cohort's categories.
        observed_at = datetime.now(timezone.utc).isoformat()
        checks: list[tuple[str, bool]] = []
        reasons: list[str] = []

        for cat in cohort.check_categories:
            for check in self._observer.registry.by_category(cat):
                passed, detail = check.check()
                checks.append((check.name, passed))
                if not passed:
                    reasons.append(detail)

        verdict = GateVerdict.BLOCK if reasons else GateVerdict.PASS
        current = WitnessObservation(
            verdict=verdict,
            observed_at=observed_at,
            checks=tuple(checks),
            reasons=tuple(reasons),
            source="witness_jester",
        )

        # Drift detection vs prior.
        prior = self._priors.get(cohort.velocity_class)
        drift = self._drift_detector.compare(prior, current)

        # Build the history record.
        record_id = str(uuid.uuid4())
        drift_from_prior = {
            "compared_record_id": prior is not None and drift.compared_record_id or None,
            "transitions": list(list(t) for t in drift.transitions),
            "verdict_changed": drift.verdict_changed,
            "exceeded_threshold": drift.exceeded_threshold,
        }

        history_record = {
            "schema_version": "witness_history.v1",
            "record_id": record_id,
            "cohort_velocity_class": cohort.velocity_class,
            "observed_at": observed_at,
            "verdict": verdict.value,
            "checks": [list(c) for c in current.checks],
            "reasons": list(current.reasons),
            "source": "witness_jester",
            "drift_from_prior": drift_from_prior,
        }

        self._history_writer.append(history_record)

        # Update prior and fill in compared_record_id now that we have it.
        if prior is not None:
            object.__setattr__(drift, "compared_record_id", record_id)
        self._priors[cohort.velocity_class] = current

        # Emit drift event if threshold exceeded.
        if drift.exceeded_threshold and self._policy.emit_block_on_drift:
            drift_event = {
                "event_id": str(uuid.uuid4()),
                "event_type": "witness_drift.v1",
                "verdict": "BLOCK",
                "blocked_at": datetime.now(timezone.utc).isoformat(),
                "cohort_velocity_class": cohort.velocity_class,
                "transitions": [list(t) for t in drift.transitions],
                "prior_record_id": prior is not None and record_id or None,
                "current_record_id": record_id,
                "schema_version": "witness_drift.v1",
                "emitted_by": "runtime.witness.jester",
            }
            self._emit_event(drift_event)

    @staticmethod
    def _interruptible_sleep(seconds: float, stop_event: threading.Event) -> None:
        """Sleep for *seconds* but wake early if *stop_event* is set."""
        interval = min(seconds, 0.5)
        elapsed = 0.0
        while elapsed < seconds:
            if stop_event.wait(timeout=interval):
                return
            elapsed += interval


# --------------------------------------------------------------------------- #
# Policy loading
# --------------------------------------------------------------------------- #


def _default_cohorts() -> tuple[CadenceCohort, ...]:
    """Return the documented default cadence cohorts."""
    return (
        CadenceCohort(
            velocity_class="SUB_SECOND",
            period_seconds=5.0,
            check_categories=("net", "pid"),
        ),
        CadenceCohort(
            velocity_class="HUMAN_READABLE",
            period_seconds=60.0,
            check_categories=("fs", "env", "db", "http"),
        ),
        CadenceCohort(
            velocity_class="BATCH",
            period_seconds=3600.0,
            check_categories=("tls", "kernel"),
        ),
    )


def load_policy_from_env(
    env: dict[str, str] | None = None,
) -> JesterPolicy:
    """Load a :class:`JesterPolicy` from ``WITNESS_JESTER_POLICY_PATH``.

    If the env var is unset, returns a policy with the documented defaults.

    The policy file may be JSON or YAML (YAML requires ``PyYAML``; if
    unavailable, falls back to JSON-only).  Schema:

    .. code-block:: json

        {
          "history_path": "runtime_state/witness_history.jsonl",
          "history_max_bytes": 10485760,
          "emit_block_on_drift": true,
          "drift_threshold": {
            "transition_count_max": 2,
            "forbidden_transitions": [],
            "verdict_regression_blocks": true
          },
          "cohorts": [
            {"velocity_class": "SUB_SECOND", "period_seconds": 5.0,
             "check_categories": ["net", "pid"]},
            ...
          ]
        }
    """
    env_dict = env if env is not None else {}
    policy_path_str = env_dict.get("WITNESS_JESTER_POLICY_PATH")

    if not policy_path_str:
        return JesterPolicy(
            cohorts=_default_cohorts(),
            history_path=DEFAULT_HISTORY_PATH,
            history_max_bytes=DEFAULT_HISTORY_MAX_BYTES,
            drift_threshold=DriftThreshold(
                transition_count_max=2,
                forbidden_transitions=frozenset(),
                verdict_regression_blocks=True,
            ),
            emit_block_on_drift=True,
        )

    policy_path = Path(policy_path_str)
    if not policy_path.exists():
        logger.warning(
            "WITNESS_JESTER_POLICY_PATH=%s does not exist; using defaults",
            policy_path_str,
        )
        return JesterPolicy(
            cohorts=_default_cohorts(),
            history_path=DEFAULT_HISTORY_PATH,
            history_max_bytes=DEFAULT_HISTORY_MAX_BYTES,
            drift_threshold=DriftThreshold(
                transition_count_max=2,
                forbidden_transitions=frozenset(),
                verdict_regression_blocks=True,
            ),
            emit_block_on_drift=True,
        )

    raw = policy_path.read_text(encoding="utf-8")

    # Try JSON first, then YAML.
    data: dict[str, Any]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        try:
            import yaml

            data = yaml.safe_load(raw)
        except ImportError:  # pragma: no cover -- YAML dep not required in test env
            raise ValueError(
                f"policy file {policy_path_str} is not valid JSON and PyYAML is not installed"
            ) from None

    return _parse_policy_dict(data)


def _parse_policy_dict(data: dict[str, Any]) -> JesterPolicy:
    """Parse a dict (from JSON/YAML) into a :class:`JesterPolicy`."""

    # Cohorts
    raw_cohorts = data.get("cohorts", [])
    cohorts: list[CadenceCohort] = []
    for rc in raw_cohorts:
        cohorts.append(
            CadenceCohort(
                velocity_class=str(rc["velocity_class"]),
                period_seconds=float(rc["period_seconds"]),
                check_categories=tuple(str(c) for c in rc["check_categories"]),
            )
        )

    if not cohorts:
        cohorts = list(_default_cohorts())

    # Drift threshold
    raw_dt = data.get("drift_threshold", {})
    forbidden_raw = raw_dt.get("forbidden_transitions", [])
    forbidden: set[tuple[str, bool, bool]] = set()
    for item in forbidden_raw:
        if isinstance(item, list) and len(item) == 3:
            forbidden.add((str(item[0]), bool(item[1]), bool(item[2])))
    threshold = DriftThreshold(
        transition_count_max=int(raw_dt.get("transition_count_max", 2)),
        forbidden_transitions=frozenset(forbidden),
        verdict_regression_blocks=bool(
            raw_dt.get("verdict_regression_blocks", True)
        ),
    )

    history_path_str = data.get("history_path")
    history_path = (
        Path(history_path_str) if history_path_str else DEFAULT_HISTORY_PATH
    )
    history_max_bytes = int(
        data.get("history_max_bytes", DEFAULT_HISTORY_MAX_BYTES)
    )
    emit_block_on_drift = bool(data.get("emit_block_on_drift", True))

    return JesterPolicy(
        cohorts=tuple(cohorts),
        history_path=history_path,
        history_max_bytes=history_max_bytes,
        drift_threshold=threshold,
        emit_block_on_drift=emit_block_on_drift,
    )


# --------------------------------------------------------------------------- #
# Drift event emission helper
# --------------------------------------------------------------------------- #


def _append_drift_event(
    event: dict[str, Any], project_root: Path | None = None
) -> None:
    """Append a drift event to ``runtime_state/witness_events.jsonl``.

    This is the emitter passed to :class:`JesterScheduler` as ``emit_event``.
    It writes to the same events file that the dashboard-centric emitter
    uses, but with a different schema (``witness_drift.v1``).
    """
    events_path = (project_root or Path.cwd()) / "runtime_state" / "witness_events.jsonl"
    events_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(events_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except OSError as exc:  # pragma: no cover -- filesystem failure, unreachable in unit test
        logger.error("jester drift event write failed: %s", exc)


__all__ = [
    "CadenceCohort",
    "DriftThreshold",
    "DriftReport",
    "DriftDetector",
    "HistoryWriter",
    "JesterPolicy",
    "JesterScheduler",
    "load_policy_from_env",
    "_append_drift_event",
    "_default_cohorts",
]
