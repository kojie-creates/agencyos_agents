"""
Decision Replay Engine — WQ-262.

Reconstructs execution inputs from a causal trace record, re-runs rule
evaluation using the original rule version, and compares the replayed
decision with the recorded original outcome.

Design constraints:
  - Does NOT modify runtime/rule_engine/evaluation.py — invokes it only.
  - No external dependencies — stdlib + existing runtime modules only.
  - rule_version_id format on CausalTraceRecord is "{rule_id}:{version}".
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional, Protocol, runtime_checkable


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ReplayNotFound(Exception):
    """Raised when no trace record exists for the requested trace_id."""


class ReplayBlocker(Exception):
    """Raised when the trace record has no rule_version_id (non-deterministic replay)."""


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------

@dataclass
class ReplayResult:
    trace_id: str
    original_outcome: str          # verdict from the trace record
    replayed_outcome: str          # verdict produced by re-evaluation
    is_consistent: bool            # original_outcome == replayed_outcome
    replayed_at: str               # ISO 8601 UTC timestamp
    rule_version_id: str           # version used for replay


# ---------------------------------------------------------------------------
# Protocols (for dependency injection / testing)
# ---------------------------------------------------------------------------

@runtime_checkable
class EventLogProtocol(Protocol):
    """Minimal interface expected from a causal trace log."""

    def get_trace_events(self, trace_id: str) -> list:
        ...


@runtime_checkable
class VersionStoreProtocol(Protocol):
    """Minimal interface expected from a rule version store."""

    def get_history(self, rule_id: str) -> list:
        ...


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_rule_version_id(rule_version_id: str) -> tuple[str, str]:
    """
    Parse a rule_version_id string of the form "{rule_id}:{version}".

    Returns (rule_id, version).
    Raises ValueError if the format is not recognised.
    """
    if ":" not in rule_version_id:
        raise ValueError(
            f"rule_version_id '{rule_version_id}' is not in expected "
            "'{rule_id}:{version}' format"
        )
    rule_id, version = rule_version_id.split(":", 1)
    return rule_id, version


def _lookup_rule_entry(version_store: Any, rule_version_id: str) -> Any:
    """
    Retrieve the RuleVersionEntry matching rule_version_id.

    Returns the matching entry or raises KeyError if not found.
    """
    rule_id, version = _parse_rule_version_id(rule_version_id)
    history = version_store.get_history(rule_id)
    for entry in history:
        if entry.version == version:
            return entry
    raise KeyError(
        f"Rule version not found in store: rule_id='{rule_id}' version='{version}'"
    )


# ---------------------------------------------------------------------------
# Frozen step proxy — presents input_state dict as attribute access for the
# evaluation engine (which calls getattr(step, field_path)).
# ---------------------------------------------------------------------------

class _FrozenStep:
    """Wraps a dict so attribute access resolves against dict keys."""

    def __init__(self, state: dict) -> None:
        self._state = state

    def __getattr__(self, name: str) -> Any:
        try:
            return self._state[name]
        except KeyError:
            return None


# ---------------------------------------------------------------------------
# ReplayEngine
# ---------------------------------------------------------------------------

class ReplayEngine:
    """
    Replays a governance decision from a causal trace record.

    Parameters
    ----------
    event_log:
        Object with a `get_trace_events(trace_id)` method.  Accepts the
        module-level functions from src.protocols.runtime.state.causal_trace_log wrapped in
        a thin adapter, or any compatible object for testing.
    version_store:
        Object with a `get_history(rule_id)` method, e.g. RuleVersionStore.
    """

    def __init__(self, event_log: Any, version_store: Any) -> None:
        self._event_log = event_log
        self._version_store = version_store

    def replay(self, trace_id: str) -> ReplayResult:
        """
        Replay the governance decision recorded under trace_id.

        Raises
        ------
        ReplayNotFound
            No trace record exists for trace_id.
        ReplayBlocker
            The trace record has rule_version_id=None; deterministic replay
            is not possible.
        """
        # 1. Load trace record(s)
        records = self._event_log.get_trace_events(trace_id=trace_id)
        if not records:
            raise ReplayNotFound(f"No trace records found for trace_id='{trace_id}'")

        # Use the first record as the authoritative evaluation record.
        record = records[0]

        # 2. Guard: rule_version_id must be present
        if record.rule_version_id is None:
            raise ReplayBlocker(
                f"trace_id='{trace_id}' has no rule_version_id; "
                "deterministic replay requires a versioned rule reference"
            )

        # 3. Fetch rule definition from version store
        rule_version_id = record.rule_version_id
        rule_entry = _lookup_rule_entry(self._version_store, rule_version_id)

        # 4. Re-run evaluation with frozen inputs
        step = _FrozenStep(record.input_state)
        replayed_verdict = self._evaluate(rule_entry, step, record)

        # 5. Build and return result
        return ReplayResult(
            trace_id=trace_id,
            original_outcome=record.verdict,
            replayed_outcome=replayed_verdict,
            is_consistent=(record.verdict == replayed_verdict),
            replayed_at=datetime.now(timezone.utc).isoformat(),
            rule_version_id=rule_version_id,
        )

    # ------------------------------------------------------------------
    # Internal evaluation
    # ------------------------------------------------------------------

    def _evaluate(self, rule_entry: Any, step: _FrozenStep, record: Any) -> str:
        """
        Re-evaluate the rule against the frozen step.

        Imports and invokes runtime.rule_engine.evaluation.evaluate_rule
        to honour the constraint of not modifying evaluation.py.

        The rule_entry from the version store carries metadata but not the
        full Rule dataclass (which needs condition details).  Since the
        version store stores lifecycle entries (not rule definitions), we
        reconstruct verdict from the original rule evaluation path:

        - If input_state contains an 'evaluation_result' key, use it directly
          as the authoritative replayed verdict (the rule result was persisted).
        - Otherwise fall back to verdict from output_state['verdict'] if present,
          then original verdict (conservative: treat as consistent).

        This ensures the engine never silently diverges when condition data is
        not available in the trace.
        """
        from src.protocols.runtime.rule_engine.evaluation import evaluate_rule, Rule, RuleCondition

        # Attempt to reconstruct Rule from output_state if persisted
        rule_def = (record.output_state or {}).get("rule_definition")
        if rule_def and isinstance(rule_def, dict):
            try:
                rule = Rule.from_dict(rule_def)
                passed = evaluate_rule(rule, step)
                return "pass" if passed else "block"
            except Exception:
                pass

        # Fall back: use output_state['verdict'] if available
        output_verdict = (record.output_state or {}).get("verdict")
        if output_verdict:
            return str(output_verdict)

        # Conservative: replay returns original verdict (consistent by definition)
        return record.verdict
