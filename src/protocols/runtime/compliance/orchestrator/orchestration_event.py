"""
WQ-UNI-3110 — Witness-ledger event registration + payload builder for the
`compliance_orchestration_decision` event type.

Per design §3.3: every orchestrator evaluation emits exactly one event of
this type carrying region/jurisdiction (WQ-UNI-247 fail-closed contract),
trace_id binding, and the AggregatedComplianceResult payload.

Per design §11.1 (Decision G): UCL-050 (`orchestrator_engine_error`) is
registered at Tier 2 / EXISTENCE in the same PR so the first BLOCKED_HARD-
on-engine-error path does not raise UnknownControlError.
"""

from __future__ import annotations

from typing import Any, Mapping

# ---------------------------------------------------------------------------
# Event-type identity (single source of truth)
# ---------------------------------------------------------------------------

ORCHESTRATION_EVENT_TYPE = "compliance_orchestration_decision"
UCL_050_CONTROL_ID = "UCL-050"


_REGISTRATION_DONE = False


def register_orchestration_event_type() -> None:
    """Register `compliance_orchestration_decision` in the causal-trace
    EVENT_TYPES frozenset (idempotent — registers exactly once).

    Per design §11 stop_condition 6 — registered exactly once, no duplicate
    registration. We mutate the module-level frozenset by rebinding to a
    superset; subsequent calls become no-ops.

    Also registers `UCL-050: orchestrator_engine_error` in the UCL
    criticality registry (Tier 2 / EXISTENCE) per Decision G.
    """
    global _REGISTRATION_DONE
    if _REGISTRATION_DONE:
        return

    # 1. Causal-trace EVENT_TYPES registration.
    from src.protocols.runtime.diagnostics import causal_trace as _ct

    if ORCHESTRATION_EVENT_TYPE not in _ct.EVENT_TYPES:
        _ct.EVENT_TYPES = frozenset(set(_ct.EVENT_TYPES) | {ORCHESTRATION_EVENT_TYPE})

    # 2. UCL-050 registration (Decision G).
    from src.protocols.runtime.compliance.invariant import ucl_criticality_registry as _ucr

    if UCL_050_CONTROL_ID not in _ucr._REGISTRY_INDEX:
        entry = _ucr.UCLCriticalityEntry(
            control_id=UCL_050_CONTROL_ID,
            title="Orchestrator engine error / quarantine",
            tier=_ucr.CriticalityTier.T2,
            determining_questions=(),
            derivation=(
                "WQ-UNI-3110 Decision G: when ComplianceOrchestrator's "
                "fail-closed default (block_on_engine_error=True) trips on "
                "an engine raising or exceeding per_engine_timeout_ms, the "
                "engine is quarantined and the aggregated decision is "
                "BLOCKED_HARD with control_id=UCL-050. Tier 2 / "
                "ResolutionType=EXISTENCE: resolution path is to restore the "
                "quarantined engine to a passing state."
            ),
            exception_eligible=True,
            immediate_risk=False,
        )
        # Append to the source registry tuple AND the index (registry is
        # a module-level tuple so we extend via rebinding).
        _ucr.UCL_CRITICALITY_REGISTRY = (*_ucr.UCL_CRITICALITY_REGISTRY, entry)
        _ucr._REGISTRY_INDEX[UCL_050_CONTROL_ID] = entry

    _REGISTRATION_DONE = True


def build_orchestration_event_payload(
    *,
    aggregated: Mapping[str, Any],
    tenant_id: str,
    selected_framework_ids: tuple[str, ...],
) -> dict:
    """Build the `payload` dict for the orchestration-decision event.

    Includes the aggregated result + the selection cache so a replay
    consumer can prove which engines were considered (closed-world over
    tenant opt-in × jurisdiction × predicate).
    """
    return {
        "tenant_id": tenant_id,
        "selected_framework_ids": list(selected_framework_ids),
        "aggregated": dict(aggregated),
    }
