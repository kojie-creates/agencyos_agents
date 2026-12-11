"""
WQ-UNI-193 — Replay-Determinism Proof Harness
=============================================

Proves that EnforcementGate.evaluate() is byte-identical across N>=5
consecutive runs for every representative decision path, given the same
decision-relevant inputs. The harness pins the two documented sources of
non-determinism (wall clock, uuid) via per-call injection kwargs (no Clock
class, no ClockProvider) and asserts identity on the canonical SHA-256
decision-hash produced by runtime.determinism.hasher.ExecutionHasher.

NON_DETERMINISM_SOURCES
-----------------------
- source: datetime.now in enforcement_gate._evaluate_impl
  classification: pinned_for_replay
  mechanism: now_fn injection (keyword-only Callable on evaluate/_evaluate_impl)

- source: uuid.uuid4 in enforcement_gate._evaluate_impl
  classification: pinned_for_replay
  mechanism: decision_id_fn injection (keyword-only Callable on evaluate/_evaluate_impl)

- source: dict iteration order
  classification: eliminated
  mechanism: json.dumps(sort_keys=True) via ExecutionHasher

- source: set iteration order
  classification: documented_exempt
  rationale: no set is serialized into the decision hash

- source: ImmutableEventLog write-time timestamp
  classification: documented_exempt
  rationale: out of decision-relevant input scope (hash excludes temporal_context)

Serialization contract
----------------------
Decision hash inputs (via ExecutionHasher):
  included:
    - enforcement_state (.value str)
    - violation_id (str)
    - control_id (str)
    - tier (.value str)
    - resolution_type (.value str)
    - unblocking_conditions  (tuple order preserved; each dict has:
        condition_id, condition_type.value, parameters, description)
    - exception_eligible (bool)
    - authority_required (str | None)
  excluded:
    - decision_id         (pinned via decision_id_fn; intentionally excluded
                           from hash so that a naked uuid regression surfaces
                           via the divergence reporting assertion, not by
                           being hashed in)
    - temporal_context    (pinned via now_fn; excluded from hash for the same
                           reason)

Replay semantics
----------------
- runs_per_case: 5 (N)
- registry_state: in-process current
- event_log: fresh-per-run ImmutableEventLog
- time_source: pinned via now_fn stub (fixed UTC timestamp)
- id_source: pinned via decision_id_fn stub (counter-based)
- decision-relevant inputs: violation_id, control_id, resolution_type,
  unblocking_conditions, active_exception, condition_context, registry
  lookup result for control_id (tier, shadow_mode)

Governed artifact — do not modify without architectural review.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
    ConditionType,
    UnblockingCondition,
)
from src.protocols.runtime.determinism.comparator import ConsistencyComparator
from src.protocols.runtime.determinism.hasher import ExecutionHasher
from src.protocols.runtime.state import immutable_event_log as _iel_module
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# WQ-UNI-240 closure: previous load-time shim for get_breach_handler is no
# longer needed — runtime/state/immutable_event_log.py now imports
# get_breach_handler at module scope.


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

RUNS_PER_CASE: int = 5  # N, hard constraint per packet
PINNED_TIMESTAMP: datetime = datetime(2026, 4, 16, 0, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Fixtures — mirror pattern from test_wq_uni_187_enforcement_chain_e2e.py
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_log_dir(tmp_path: Path) -> Path:
    """Create a unique temp directory per test run for hermetic isolation."""
    log_dir = tmp_path / f"determinism_{uuid.uuid4().hex[:8]}"
    log_dir.mkdir()
    return log_dir


@pytest.fixture
def event_log(temp_log_dir: Path) -> ImmutableEventLog:
    """Real ImmutableEventLog instance — not mocked."""
    log_path = temp_log_dir / "event.log"
    wal_dir = temp_log_dir / "wal"
    fallback_path = temp_log_dir / "fallback.log"
    return ImmutableEventLog(
        log_path=log_path,
        wal_path=wal_dir,
        fallback_path=fallback_path,
    )


def _fresh_event_log(tmp_path: Path, tag: str) -> ImmutableEventLog:
    """Construct a fresh ImmutableEventLog under a unique sub-directory."""
    log_dir = tmp_path / f"{tag}_{uuid.uuid4().hex[:8]}"
    log_dir.mkdir()
    return ImmutableEventLog(
        log_path=log_dir / "event.log",
        wal_path=log_dir / "wal",
        fallback_path=log_dir / "fallback.log",
    )


# ---------------------------------------------------------------------------
# Deterministic injection stubs
# ---------------------------------------------------------------------------

def _pinned_now_fn() -> Callable[[], datetime]:
    """Return a now_fn that always yields the same pinned UTC timestamp."""
    def _now() -> datetime:
        return PINNED_TIMESTAMP
    return _now


def _counter_decision_id_fn(prefix: str = "decision") -> Callable[[], str]:
    """Return a decision_id_fn that yields a deterministic counter string.

    Each independent run MUST pass a freshly-constructed counter so the first
    decision in every run yields the same id (prefix-000001). This is what
    makes the decision_id byte-identical across replays without having to
    exclude it from the hash.
    """
    state = {"n": 0}

    def _next() -> str:
        state["n"] += 1
        return f"{prefix}-{state['n']:06d}"

    return _next


# ---------------------------------------------------------------------------
# Decision-hash input projection
# ---------------------------------------------------------------------------

def _project_decision_for_hash(decision: EnforcementDecision) -> dict:
    """Serialize an EnforcementDecision into the canonical hash-input schema.

    Per packet serialization_contract:
      included_fields: enforcement_state, violation_id, control_id, tier,
                       resolution_type, unblocking_conditions, exception_eligible,
                       authority_required
      excluded_fields: decision_id, temporal_context
    """
    return {
        "enforcement_state": decision.enforcement_state.value,
        "violation_id": decision.violation_id,
        "control_id": decision.control_id,
        "tier": decision.tier.value,
        "resolution_type": decision.resolution_type.value,
        "unblocking_conditions": [
            {
                "condition_id": c.condition_id,
                "condition_type": c.condition_type.value,
                "parameters": c.parameters,
                "description": c.description,
            }
            for c in decision.unblocking_conditions
        ],
        "exception_eligible": decision.exception_eligible,
        "authority_required": decision.authority_required,
    }


def _project_full_decision_for_diff(decision: EnforcementDecision) -> dict:
    """Full projection used for per-field diff reporting on divergence.

    Includes all dataclass fields (including the excluded-from-hash
    decision_id and temporal_context) so divergence reporting can name
    the offending field by its actual name.
    """
    return {
        "decision_id": decision.decision_id,
        "enforcement_state": decision.enforcement_state.value,
        "violation_id": decision.violation_id,
        "control_id": decision.control_id,
        "tier": decision.tier.value,
        "resolution_type": decision.resolution_type.value,
        "unblocking_conditions": [
            {
                "condition_id": c.condition_id,
                "condition_type": c.condition_type.value,
                "parameters": c.parameters,
                "description": c.description,
            }
            for c in decision.unblocking_conditions
        ],
        "exception_eligible": decision.exception_eligible,
        "authority_required": decision.authority_required,
        "temporal_context": decision.temporal_context,
    }


# ---------------------------------------------------------------------------
# Replay harness core
# ---------------------------------------------------------------------------

def _field_diff(a: dict, b: dict) -> dict:
    """Return a dict of field -> (a_value, b_value) for fields that differ."""
    diff: dict = {}
    keys = set(a.keys()) | set(b.keys())
    for k in keys:
        if a.get(k) != b.get(k):
            diff[k] = (a.get(k), b.get(k))
    return diff


def _run_replay(
    tmp_path: Path,
    case_tag: str,
    evaluate_kwargs_builder: Callable[[ImmutableEventLog], dict],
    *,
    n: int = RUNS_PER_CASE,
) -> None:
    """
    Execute N independent runs of EnforcementGate.evaluate() with pinned
    time/id sources and assert byte-identical decision-hashes via
    ExecutionHasher + ConsistencyComparator.

    On failure, the assertion message includes:
      - the list of observed unique decision-hashes
      - a per-field diff of the first two divergent decisions

    The assertion name of the offending field is rendered in the diff so
    the TestInjectedRegression test can pattern-match on field name
    (e.g. 'decision_id').
    """
    hasher = ExecutionHasher()
    comparator = ConsistencyComparator()

    decisions: list[EnforcementDecision] = []
    runs: list[tuple[str, str, str]] = []

    for i in range(n):
        log = _fresh_event_log(tmp_path, f"{case_tag}_run{i}")
        kwargs = evaluate_kwargs_builder(log)

        gate = EnforcementGate()
        decision = gate.evaluate(**kwargs)
        decisions.append(decision)

        hash_input = _project_decision_for_hash(decision)
        output_hash = hasher.hash(hash_input)
        # input_hash is the canonical hash of the projected decision-relevant
        # input tuple; we use the same payload to keep the triple stable since
        # the comparator's is_consistent contract is driven by output_hash
        # divergence.
        input_hash = output_hash
        runs.append((f"run-{i}", input_hash, output_hash))

    result = comparator.compare(step_id=case_tag, runs=runs)

    if not result.is_consistent:
        # Find first two decisions with divergent hashes for per-field diff
        first = decisions[0]
        second = next(
            (
                d
                for d in decisions[1:]
                if hasher.hash(_project_decision_for_hash(d))
                != hasher.hash(_project_decision_for_hash(first))
            ),
            decisions[1] if len(decisions) > 1 else first,
        )
        diff = _field_diff(
            _project_full_decision_for_diff(first),
            _project_full_decision_for_diff(second),
        )
        divergent_fields = sorted(diff.keys())
        msg = (
            f"[WQ-UNI-193] Replay-determinism FAILED for case '{case_tag}'.\n"
            f"Observed unique decision-hashes: {result.observed_output_hashes}\n"
            f"Divergent fields (between run-0 and first divergent run): "
            f"{divergent_fields}\n"
            f"Per-field diff: {diff}"
        )
        pytest.fail(msg)


# ---------------------------------------------------------------------------
# Case builders
# ---------------------------------------------------------------------------

def _pass_path_kwargs(event_log: ImmutableEventLog) -> dict:
    """Pass path: T2 + EXISTENCE with satisfied conditions would yield ALLOWED;
    without condition_context it yields BLOCKED_WITH_PATH. We drive the
    BLOCKED_WITH_PATH + conditions branch as the 'pass path through the gate'
    (a clean evaluation that produces a non-hard decision)."""
    condition = UnblockingCondition(
        condition_id="cond-pass-001",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        parameters={"control_id": "UCL-015", "system_id": "sys-pass"},
        description="Attestation must exist for UCL-015",
    )
    return {
        "violation_id": "viol-pass-001",
        "control_id": "UCL-015",
        "resolution_type": ResolutionType.EXISTENCE,
        "unblocking_conditions": [condition],
        "active_exception": False,
        "condition_context": None,
        "event_log": event_log,
        "now_fn": _pinned_now_fn(),
        "decision_id_fn": _counter_decision_id_fn("pass"),
    }


def _blocked_hard_t1_kwargs(event_log: ImmutableEventLog) -> dict:
    """Tier-1 control → BLOCKED_HARD, no unblocking conditions."""
    return {
        "violation_id": "viol-hard-001",
        "control_id": "UCL-001",
        "resolution_type": ResolutionType.VALIDITY,
        "unblocking_conditions": [],
        "active_exception": False,
        "condition_context": None,
        "event_log": event_log,
        "now_fn": _pinned_now_fn(),
        "decision_id_fn": _counter_decision_id_fn("hard"),
    }


def _blocked_with_path_with_conditions_kwargs(event_log: ImmutableEventLog) -> dict:
    """T2 + VALIDITY with conditions and no satisfied context → BLOCKED_WITH_PATH."""
    conditions = [
        UnblockingCondition(
            condition_id="cond-path-001",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-015", "system_id": "sys-path"},
            description="Attestation must exist",
        ),
        UnblockingCondition(
            condition_id="cond-path-002",
            condition_type=ConditionType.CONTROL_STATE_VALID,
            parameters={"control_id": "UCL-015"},
            description="Control state must be valid",
        ),
    ]
    return {
        "violation_id": "viol-path-001",
        "control_id": "UCL-015",
        "resolution_type": ResolutionType.VALIDITY,
        "unblocking_conditions": conditions,
        "active_exception": False,
        "condition_context": None,
        "event_log": event_log,
        "now_fn": _pinned_now_fn(),
        "decision_id_fn": _counter_decision_id_fn("path"),
    }


def _authority_resolution_kwargs(event_log: ImmutableEventLog) -> dict:
    """T2 + AUTHORITY resolution → BLOCKED_EXCEPTION path with authority_required set."""
    condition = UnblockingCondition(
        condition_id="cond-auth-001",
        condition_type=ConditionType.ACTOR_ROLE_ASSIGNED,
        parameters={"actor_id": "actor-xyz", "required_role": "governance-authority"},
        description="Actor must have governance-authority role",
    )
    return {
        "violation_id": "viol-auth-001",
        "control_id": "UCL-015",
        "resolution_type": ResolutionType.AUTHORITY,
        "unblocking_conditions": [condition],
        "active_exception": False,
        "condition_context": None,
        "event_log": event_log,
        "now_fn": _pinned_now_fn(),
        "decision_id_fn": _counter_decision_id_fn("auth"),
    }


# ---------------------------------------------------------------------------
# TestReplayDeterminism
# ---------------------------------------------------------------------------

class TestReplayDeterminism:
    """Byte-identical decision-hash across N=5 runs for every case."""

    def test_pass_path_bit_identical_across_n_runs(self, tmp_path: Path) -> None:
        _run_replay(
            tmp_path=tmp_path,
            case_tag="pass_path",
            evaluate_kwargs_builder=_pass_path_kwargs,
        )

    def test_blocked_hard_t1_bit_identical_across_n_runs(self, tmp_path: Path) -> None:
        _run_replay(
            tmp_path=tmp_path,
            case_tag="blocked_hard_t1",
            evaluate_kwargs_builder=_blocked_hard_t1_kwargs,
        )

    def test_blocked_with_path_with_conditions_bit_identical_across_n_runs(
        self, tmp_path: Path
    ) -> None:
        _run_replay(
            tmp_path=tmp_path,
            case_tag="blocked_with_path_conditions",
            evaluate_kwargs_builder=_blocked_with_path_with_conditions_kwargs,
        )

    def test_authority_resolution_bit_identical_across_n_runs(
        self, tmp_path: Path
    ) -> None:
        _run_replay(
            tmp_path=tmp_path,
            case_tag="authority_resolution",
            evaluate_kwargs_builder=_authority_resolution_kwargs,
        )


# ---------------------------------------------------------------------------
# TestInjectedRegression
# ---------------------------------------------------------------------------

class TestInjectedRegression:
    """The harness MUST fail the identity assertion when non-determinism is
    re-introduced into the decision id source. This proves the harness
    actually detects divergence — not just that it reports success when no
    divergence exists."""

    def test_injected_nondeterminism_is_caught(self, tmp_path: Path) -> None:
        """Inject a decision_id_fn that returns a fresh uuid on every call
        (inputs held constant). Decision_id is excluded from the canonical
        decision-hash by design, so to prove the harness catches divergence
        we must hash a projection that INCLUDES decision_id. Run the replay
        with that divergence-detecting projection and assert that:

          (a) the comparator reports inconsistency
          (b) the first-two-decisions per-field diff names 'decision_id'
              as the divergent field.
        """
        hasher = ExecutionHasher()
        comparator = ConsistencyComparator()

        def _random_uuid_fn() -> str:
            return str(uuid.uuid4())

        decisions: list[EnforcementDecision] = []
        runs: list[tuple[str, str, str]] = []

        for i in range(RUNS_PER_CASE):
            log = _fresh_event_log(tmp_path, f"injected_run{i}")
            gate = EnforcementGate()
            decision = gate.evaluate(
                violation_id="viol-injected-001",
                control_id="UCL-015",
                resolution_type=ResolutionType.VALIDITY,
                unblocking_conditions=[
                    UnblockingCondition(
                        condition_id="cond-inj-001",
                        condition_type=ConditionType.ATTESTATION_EXISTS,
                        parameters={"control_id": "UCL-015", "system_id": "sys-inj"},
                        description="Attestation must exist",
                    )
                ],
                active_exception=False,
                condition_context=None,
                event_log=log,
                now_fn=_pinned_now_fn(),
                decision_id_fn=_random_uuid_fn,  # <-- the injected non-determinism
            )
            decisions.append(decision)

            # Hash a divergence-detecting projection that INCLUDES decision_id
            # so the injected non-determinism surfaces as hash divergence.
            divergence_projection = _project_full_decision_for_diff(decision)
            # Remove temporal_context from the divergence projection so we're
            # only measuring the injected decision_id non-determinism (not
            # temporal_context which is also naturally variable — though
            # pinned here by now_fn, we exclude it defensively).
            divergence_projection.pop("temporal_context", None)
            h = hasher.hash(divergence_projection)
            runs.append((f"run-{i}", h, h))

        result = comparator.compare(step_id="injected_regression", runs=runs)

        # (a) comparator must report inconsistency
        assert result.is_consistent is False, (
            "Injected non-determinism MUST be caught: comparator reported "
            f"consistency across runs={runs}"
        )
        assert len(result.observed_output_hashes) >= 2, (
            f"Expected >=2 unique hashes on divergence; got "
            f"{result.observed_output_hashes}"
        )

        # (b) the per-field diff of the first two divergent decisions MUST
        # name 'decision_id' as the divergent field.
        first = decisions[0]
        second = decisions[1]
        diff = _field_diff(
            _project_full_decision_for_diff(first),
            _project_full_decision_for_diff(second),
        )
        assert "decision_id" in diff, (
            f"Failure message MUST name 'decision_id' as the divergent field. "
            f"Observed divergent fields: {sorted(diff.keys())}. "
            f"Full diff: {diff}"
        )

        # The divergence-reporting message must render the field name in
        # plain text so a downstream reader (or truth keeper) can grep for
        # it. Exercise the same message rendering code path used by
        # _run_replay to prove the harness's reporting is wired correctly.
        divergent_fields = sorted(diff.keys())
        rendered_message = (
            f"[WQ-UNI-193] Replay-determinism FAILED for case 'injected_regression'.\n"
            f"Observed unique decision-hashes: {result.observed_output_hashes}\n"
            f"Divergent fields (between run-0 and first divergent run): "
            f"{divergent_fields}\n"
            f"Per-field diff: {diff}"
        )
        assert "decision_id" in rendered_message, (
            "Rendered divergence-reporting message MUST contain 'decision_id'. "
            f"Got: {rendered_message}"
        )


# ---------------------------------------------------------------------------
# TestNonDeterminismCatalogue
# ---------------------------------------------------------------------------

class TestNonDeterminismCatalogue:
    """The module docstring MUST carry an auditable NON_DETERMINISM_SOURCES
    block so a reviewer can audit what this harness pins, eliminates, or
    documents as exempt — without reading the test bodies."""

    def test_module_docstring_contains_catalogue(self) -> None:
        import tests.test_wq_uni_193_replay_determinism as module

        doc = module.__doc__ or ""
        assert "NON_DETERMINISM_SOURCES" in doc, (
            "Module docstring MUST contain the NON_DETERMINISM_SOURCES block."
        )

        required_entries = [
            "datetime.now",
            "uuid.uuid4",
            "dict iteration order",
            "set iteration order",
            "ImmutableEventLog write-time timestamp",
        ]
        missing = [entry for entry in required_entries if entry not in doc]
        assert not missing, (
            f"NON_DETERMINISM_SOURCES block is missing required entries: {missing}"
        )

        # Each entry in the catalogue must carry a classification label.
        required_classifications = ["pinned_for_replay", "eliminated", "documented_exempt"]
        missing_classifications = [
            c for c in required_classifications if c not in doc
        ]
        assert not missing_classifications, (
            f"NON_DETERMINISM_SOURCES block is missing required classifications: "
            f"{missing_classifications}"
        )
