"""Reflection Gate — structural governance closed loop (WQ-UNI-3384).

Deterministic post-execution check that compares every governed action
outcome against the rules that governed it. Drift detection auto-enters
the learning lifecycle — not optional, not human-gated.

See team/handoffs/WQ-UNI-3384_architect_design.md.

REQ coverage: REQ-3384-001 through REQ-3384-012, REQ-3410-001 through REQ-3410-010.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Iterable, Iterator, Mapping

from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode


class ReflectionVerdict(str, Enum):
    CONFIRMED = "confirmed"
    DRIFTED = "drifted"
    DRIFTED_UNRELIABLE = "drifted_unreliable"  # REQ-3410-001


@dataclass(frozen=True)
class RuleDef:
    rule_id: str
    expected_state: ExecutionBoundaryState


@dataclass(frozen=True)
class ReflectionGateConfig:
    drift_threshold_n: int = 3
    drift_window_days: int = 14


@dataclass(frozen=True)
class ReflectionResult:
    verdict: ReflectionVerdict
    decision_id: str
    rule_ref: str
    expected_state: ExecutionBoundaryState
    actual_state: ExecutionBoundaryState
    boundary_result: BoundaryResult
    reflected_at: str
    rule_pair_key: str
    drift_count: int
    window_start: str
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "decision_id": self.decision_id,
            "rule_ref": self.rule_ref,
            "expected_state": self.expected_state.value,
            "actual_state": self.actual_state.value,
            "boundary_result": self.boundary_result.to_dict(),
            "reflected_at": self.reflected_at,
            "rule_pair_key": self.rule_pair_key,
            "drift_count": self.drift_count,
            "window_start": self.window_start,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReflectionResult":
        br_data = payload["boundary_result"]
        boundary_result = BoundaryResult(
            state=ExecutionBoundaryState(br_data["state"]),
            reason_code=br_data["reason_code"],
            reason=br_data.get("reason"),
            next_action=br_data.get("next_action"),
            source_rule_refs=tuple(br_data["source_rule_refs"]),
            decision_id=br_data["decision_id"],
            mode=SimulationMode(br_data["mode"]),
            created_at=datetime.fromisoformat(br_data["created_at"]),
        )
        return cls(
            verdict=ReflectionVerdict(payload["verdict"]),
            decision_id=str(payload["decision_id"]),
            rule_ref=str(payload["rule_ref"]),
            expected_state=ExecutionBoundaryState(payload["expected_state"]),
            actual_state=ExecutionBoundaryState(payload["actual_state"]),
            boundary_result=boundary_result,
            reflected_at=str(payload["reflected_at"]),
            rule_pair_key=str(payload["rule_pair_key"]),
            drift_count=int(payload["drift_count"]),
            window_start=str(payload["window_start"]),
            note=payload.get("note"),
        )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_rule_pair_key(rule_ref: str, expected: ExecutionBoundaryState, actual: ExecutionBoundaryState) -> str:
    return f"{rule_ref}::{expected.value}->{actual.value}"


# --------------------------------------------------------------------------- reflect
def reflect(
    boundary_result: BoundaryResult,
    rules: Mapping[str, RuleDef],
    *,
    prior_results: Iterable[ReflectionResult] = (),
    config: ReflectionGateConfig | None = None,
    monitor_registry: "MonitorRegistry | None" = None,  # REQ-3410-002
) -> ReflectionResult:
    """REQ-3384-001, REQ-3384-002, REQ-3384-008, REQ-3384-011, REQ-3410-002 through REQ-3410-007, REQ-3410-010.

    Deterministic: compare boundary_result.state against RuleDef.expected_state
    for each governing rule_ref. First mismatch produces DRIFTED.
    When ``monitor_registry`` is provided, a non-current monitor status produces
    DRIFTED_UNRELIABLE instead of DRIFTED (REQ-3410-003, REQ-3410-004, REQ-3410-007).
    """
    if not boundary_result.source_rule_refs:
        raise ValueError("source_rule_refs must be non-empty")

    cfg = config if config is not None else ReflectionGateConfig()

    if monitor_registry is not None:
        from src.protocols.runtime.monitor.registry import UnknownMonitorError  # noqa: F811 — lazy local import
        from src.protocols.runtime.monitor.verification import AssuranceStatus  # noqa: F811 — lazy local import

    now = _utc_now_iso()
    window_start_dt = datetime.fromisoformat(now) - timedelta(days=cfg.drift_window_days)
    # strip TZ for pure-datetime arithmetic; reattach UTC
    if window_start_dt.tzinfo is not None:
        window_start_dt = window_start_dt.replace(tzinfo=None)
    window_start = window_start_dt.isoformat()

    prior_list = tuple(prior_results)
    actual_state = boundary_result.state

    for rule_ref in boundary_result.source_rule_refs:
        rule_def = rules.get(rule_ref)
        if rule_def is None:
            continue
        expected_state = rule_def.expected_state
        rule_pair_key = _make_rule_pair_key(rule_ref, expected_state, actual_state)

        prior_same_key = [
            r for r in prior_list
            if r.rule_pair_key == rule_pair_key
            and r.reflected_at >= window_start
        ]
        drift_count = len(prior_same_key) + (1 if expected_state != actual_state else 0)

        if expected_state != actual_state:
            # --- MonitorRegistry integration (WQ-UNI-3410) ---
            if monitor_registry is not None:
                try:
                    status = monitor_registry.status_for(monitor_id=rule_ref)
                except UnknownMonitorError:
                    status = AssuranceStatus.unknown

                if status is not AssuranceStatus.current:
                    # REQ-3410-003, REQ-3410-007: non-current monitor -> unreliable drift
                    return ReflectionResult(
                        verdict=ReflectionVerdict.DRIFTED_UNRELIABLE,
                        decision_id=boundary_result.decision_id,
                        rule_ref=rule_ref,
                        expected_state=expected_state,
                        actual_state=actual_state,
                        boundary_result=boundary_result,
                        reflected_at=now,
                        rule_pair_key=rule_pair_key,
                        drift_count=drift_count,
                        window_start=window_start,
                        note=f"monitor_status={status.value}",
                    )
            # --- end MonitorRegistry integration ---

            # REQ-3410-004, REQ-3410-010: current monitor or no registry -> DRIFTED
            return ReflectionResult(
                verdict=ReflectionVerdict.DRIFTED,
                decision_id=boundary_result.decision_id,
                rule_ref=rule_ref,
                expected_state=expected_state,
                actual_state=actual_state,
                boundary_result=boundary_result,
                reflected_at=now,
                rule_pair_key=rule_pair_key,
                drift_count=drift_count,
                window_start=window_start,
                note=None,
            )

    # All rules matched
    representative_ref = boundary_result.source_rule_refs[0]
    representative_rule = rules.get(representative_ref)
    representative_expected = representative_rule.expected_state if representative_rule else actual_state
    representative_key = _make_rule_pair_key(representative_ref, representative_expected, actual_state)

    return ReflectionResult(
        verdict=ReflectionVerdict.CONFIRMED,
        decision_id=boundary_result.decision_id,
        rule_ref=representative_ref,
        expected_state=representative_expected,
        actual_state=actual_state,
        boundary_result=boundary_result,
        reflected_at=now,
        rule_pair_key=representative_key,
        drift_count=0,
        window_start=window_start,
        note=None,
    )


# --------------------------------------------------------------------------- evaluate_window
def evaluate_window(
    results: Iterable[ReflectionResult],
    *,
    config: ReflectionGateConfig | None = None,
) -> list[str]:
    """REQ-3384-004, REQ-3384-005, REQ-3384-009.

    Return rule_pair_keys with >= N DRIFTED results within configurable window.
    Non-destructive: does not mutate results or trigger lifecycle directly.
    """
    cfg = config if config is not None else ReflectionGateConfig()
    now = _utc_now_iso()
    window_start = (datetime.fromisoformat(now) - timedelta(days=cfg.drift_window_days)).isoformat()

    counts: dict[str, int] = {}
    for r in results:
        if r.verdict is not ReflectionVerdict.DRIFTED:
            continue
        if r.reflected_at < window_start:
            continue
        counts[r.rule_pair_key] = counts.get(r.rule_pair_key, 0) + 1

    return sorted(k for k, v in counts.items() if v >= cfg.drift_threshold_n)


# --------------------------------------------------------------------------- auto_enter_lifecycle
def auto_enter_lifecycle(
    rule_pair_key: str,
    count: int,
    observer_id: str,
    *,
    store: Any = None,
) -> str:
    """REQ-3384-006, REQ-3384-012.

    Structural constraint: DRIFTED x N MUST auto-enter learning lifecycle.
    No human gate. Returns proposal_id from submit_observation.
    """
    from src.protocols.runtime.governance.resilience.learning_lifecycle import (
        submit_observation as _submit,
    )

    proposal_id = f"reflection-{rule_pair_key}-{_utc_now_iso()}"
    _submit(
        proposal_id=proposal_id,
        observation_author=observer_id,
        pattern_source=f"reflection_gate:{rule_pair_key}",
        proposed_policy_delta={
            "rule_pair_key": rule_pair_key,
            "drift_count": count,
            "source": "reflection_gate",
        },
        reason=f"DRIFTED x {count} for {rule_pair_key} in window",
        store=store,
    )
    return proposal_id


# --------------------------------------------------------------------------- export_results
def export_results(
    *,
    since: str | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """REQ-3384-007 — deterministic audit export sorted by reflected_at."""
    now = _utc_now_iso()

    if store is not None:
        raw = list(store.iter_reflection_results())
    else:
        raw = _load_from_default_store()

    results = [ReflectionResult.from_dict(d) for d in raw]
    if since is not None:
        results = [r for r in results if r.reflected_at >= since]
    results.sort(key=lambda r: (r.reflected_at, r.decision_id))

    return {
        "schema_version": "1",
        "generated_at": now,
        "results": [r.to_dict() for r in results],
    }


def _load_from_default_store() -> Iterator[dict[str, Any]]:  # pragma: no cover — default-store delegation (tests inject)
    from src.protocols.runtime.governance.resilience.store import get_default_store
    return get_default_store().iter_reflection_results()


# --------------------------------------------------------------------------- action memory integration
def observe_drift(
    result: ReflectionResult,
    *,
    store: Any = None,
) -> str:
    """REQ-3384-003 — route DRIFTED result into WQ-UNI-3290 action memory."""
    from src.protocols.runtime.governance.infrastructure.action_memory import (
        ActionMemory,
        MemoryEntry,
        observe,
        persist_entry,
    )
    from src.protocols.runtime.governance.infrastructure.pattern_signature import (
        PatternKind,
        PatternSignature,
    )
    from src.protocols.runtime.governance.infrastructure.store import get_default_store as get_infra_store

    signature = PatternSignature(
        kind=PatternKind.rule_drift,
        dimension_key=result.rule_pair_key,
        dimension_labels=(result.rule_ref, result.expected_state.value, result.actual_state.value),
        source_ref=f"reflection_gate:{result.decision_id}",
    )

    infra = get_infra_store() if store is None else store
    existing_raw = list(infra.iter_memory_entries()) if hasattr(infra, 'iter_memory_entries') else []
    existing_entries = [
        MemoryEntry(
            signature=PatternSignature.from_dict(d["signature"]),
            count=d["count"],
            first_seen=d["first_seen"],
            last_seen=d["last_seen"],
            expires_at=d["expires_at"],
            confidence=d["confidence"],
        )
        for d in existing_raw
    ]

    memory = ActionMemory(entries=tuple(existing_entries))
    update = observe(memory, signature, observed_at=result.reflected_at)
    persist_entry(update.entry, store=infra if hasattr(infra, 'append_memory_entry') else None)
    return update.entry.signature.dimension_key


__all__ = [
    "ReflectionGateConfig",
    "ReflectionResult",
    "ReflectionVerdict",
    "RuleDef",
    "auto_enter_lifecycle",
    "evaluate_window",
    "export_results",
    "observe_drift",
    "reflect",
]
