"""
WQ-UNI-3110 — ComplianceOrchestrator.

Sibling-of-EnforcementGate. Runs AFTER UCL gate. For each decision:
  1. Run UCL gate first (caller hands us the result via context.ucl_state).
  2. If UCL is BLOCKED_*, return immediately (no engines run).
  3. Three-stage select engines (tenant × jurisdiction × predicate).
  4. Evaluate each engine inside a (timeout, try/except) seam.
  5. Aggregate verdicts, ordering blocked_by by precedence (Decision H).
  6. Emit exactly one `compliance_orchestration_decision` to the Witness ledger.

Approved additive deviations (Kojie 2026-04-30):
  - Injectable `time_fn` (clock seam) — replay determinism + 100% coverage
    of the timeout branch.
  - Injectable `executor` (sync executor seam) — default is an inline
    executor; tests substitute a deterministic timing executor to cover
    the timeout path without real wallclock dependence.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional

from src.protocols.runtime.compliance.orchestrator.decision_context import (
    AggregatedComplianceResult,
    ComplianceDecisionContext,
    FrameworkDecision,
    FrameworkVerdict,
    TenantComplianceConfig,
    precedence_key,
)
from src.protocols.runtime.compliance.orchestrator.engine_selector import (
    EngineDescriptor,
    EngineSelector,
)
from src.protocols.runtime.compliance.orchestrator.orchestration_event import (
    ORCHESTRATION_EVENT_TYPE,
    UCL_050_CONTROL_ID,
    build_orchestration_event_payload,
    register_orchestration_event_type,
)


# Resolved relative to project root (Orin/runtime_state/...)
DEFAULT_TENANT_CONFIG_DIR: Path = (
    Path(__file__).resolve().parents[3] / "runtime_state" / "tenant_compliance_config"
)


# EnforcementState string values (avoid hard import — keep IP boundary clean
# at the orchestrator surface; the enum lives behind EnforcementGate).
_STATE_ALLOWED = "allowed"
_STATE_BLOCKED_WITH_PATH = "blocked_with_path"
_STATE_BLOCKED_HARD = "blocked_hard"


# ---------------------------------------------------------------------------
# Executor seam (Decision: additive)
# ---------------------------------------------------------------------------


class TimeoutExceeded(Exception):
    """Raised by an executor when the engine exceeds per_engine_timeout_ms."""


def _inline_executor(
    fn: Callable[[], Any],
    *,
    timeout_ms: int,
    time_fn: Callable[[], float],
) -> Any:
    """Default executor: inline-call, then check elapsed against budget.

    This mirrors a true sync executor: we run the work, then if it exceeded
    the budget, we raise TimeoutExceeded. This is sufficient for the
    governance contract because (a) all engines are pure-Python predicates
    with O(microseconds) expected latency (design §2.1) and (b) the
    governance value is "this engine took too long → quarantine," not
    "preempt the engine mid-flight." Tests substitute a deterministic
    executor (`runtime/compliance/orchestrator/tests/...`) to drive the
    timeout branch without flakiness.
    """
    started = time_fn()
    result = fn()
    elapsed_ms = (time_fn() - started) * 1000.0
    if elapsed_ms > timeout_ms:
        raise TimeoutExceeded(
            f"engine exceeded per_engine_timeout_ms={timeout_ms} "
            f"(observed {elapsed_ms:.3f}ms)"
        )
    return result


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class ComplianceOrchestrator:
    """Sibling-of-EnforcementGate fan-out orchestrator."""

    def __init__(
        self,
        descriptors: Iterable[EngineDescriptor],
        *,
        event_log: Any,
        time_fn: Optional[Callable[[], float]] = None,
        now_fn: Optional[Callable[[], datetime]] = None,
        executor: Optional[Callable[..., Any]] = None,
        engagement_service: Any = None,
        engagement_regulator: Optional[str] = None,
        witness_governed_action_emitter: Any = None,
    ) -> None:
        self._selector = EngineSelector(descriptors)
        self._event_log = event_log
        self._time_fn: Callable[[], float] = time_fn or time.monotonic
        self._now_fn: Callable[[], datetime] = (
            now_fn or (lambda: datetime.now(timezone.utc))
        )
        self._executor: Callable[..., Any] = executor or _inline_executor
        # WQ-UNI-3148 — optional regulatory-engagement wiring.
        self._engagement_service = engagement_service
        self._engagement_regulator = engagement_regulator
        # WQ-UNI-3548-CHILD-09b — opt-in Witness emission for governed actions.
        # None = no-op (test/legacy default). Production bootstrap injects a
        # GovernedActionEmitter; emission is failure-isolated by the emitter
        # itself (catches + structured-logs), so we don't double-wrap here.
        self._witness_governed_action_emitter = witness_governed_action_emitter
        # Ensure the orchestration event type + UCL-050 are registered the
        # first time anyone constructs an orchestrator.
        register_orchestration_event_type()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(
        self,
        *,
        context: ComplianceDecisionContext,
        tenant_config: TenantComplianceConfig,
    ) -> AggregatedComplianceResult:
        """Evaluate a decision against tenant-selected applicable engines."""
        evaluated_at = self._now_fn().isoformat()

        # UCL precedence: if UCL already blocked, no engines run.
        if context.ucl_state in (_STATE_BLOCKED_HARD, _STATE_BLOCKED_WITH_PATH):
            aggregated = AggregatedComplianceResult(
                overall_state=context.ucl_state,
                contributing_decisions=(),
                blocked_by=(),
                quarantined=(),
                evaluated_at=evaluated_at,
                latency_ms_per_engine={},
            )
            # Decision F: emit only when tenant has enabled frameworks.
            if tenant_config.enabled_frameworks:
                self._emit(aggregated, context=context, tenant_config=tenant_config,
                           selected_framework_ids=())
            return aggregated

        selected = self._selector.select(context=context, tenant_config=tenant_config)

        # Decision F: missing/empty config ⇒ no enabled frameworks ⇒ run UCL
        # only and emit no orchestration event.
        if not tenant_config.enabled_frameworks:
            return AggregatedComplianceResult(
                overall_state=context.ucl_state or _STATE_ALLOWED,
                contributing_decisions=(),
                blocked_by=(),
                quarantined=(),
                evaluated_at=evaluated_at,
                latency_ms_per_engine={},
            )

        contributing: list[FrameworkDecision] = []
        latencies: dict[str, int] = {}
        blocked_by_set: list[str] = []
        quarantined: list[str] = []

        for descriptor in selected:
            t0 = self._time_fn()
            try:
                outcome = self._executor(
                    lambda d=descriptor: d.evaluate(context),
                    timeout_ms=tenant_config.per_engine_timeout_ms,
                    time_fn=self._time_fn,
                )
                fd = self._coerce_decision(descriptor, outcome)
                contributing.append(fd)
                if fd.verdict is FrameworkVerdict.BLOCK:
                    blocked_by_set.append(fd.framework_id)
            except Exception as exc:
                quarantined.append(descriptor.framework_id)
                contributing.append(
                    FrameworkDecision(
                        framework_id=descriptor.framework_id,
                        engine_class=descriptor.engine_class,
                        verdict=FrameworkVerdict.ERROR,
                        cvr_emitted=False,
                        details={
                            "error_type": type(exc).__name__,
                            "error_message": str(exc),
                        },
                    )
                )
            finally:
                latencies[descriptor.framework_id] = int(
                    (self._time_fn() - t0) * 1000.0
                )

        # Decide aggregated state.
        if quarantined and tenant_config.block_on_engine_error:
            overall = _STATE_BLOCKED_HARD
            # Quarantine attribution surfaces under control_id=UCL-050 in the
            # emitted event payload (see _emit).
        elif blocked_by_set:
            overall = _STATE_BLOCKED_WITH_PATH
        else:
            overall = context.ucl_state or _STATE_ALLOWED

        # Decision H — order blocked_by by precedence (statutory severity).
        blocked_by_ordered: tuple[str, ...] = tuple(
            sorted(blocked_by_set, key=precedence_key)
        )

        aggregated = AggregatedComplianceResult(
            overall_state=overall,
            contributing_decisions=tuple(contributing),
            blocked_by=blocked_by_ordered,
            quarantined=tuple(quarantined),
            evaluated_at=evaluated_at,
            latency_ms_per_engine=latencies,
        )

        self._emit(
            aggregated,
            context=context,
            tenant_config=tenant_config,
            selected_framework_ids=tuple(d.framework_id for d in selected),
        )
        return aggregated

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _coerce_decision(
        descriptor: EngineDescriptor,
        outcome: Any,
    ) -> FrameworkDecision:
        """Coerce engine output into a FrameworkDecision.

        Engines may return either:
          - a `FrameworkDecision` directly, OR
          - a string verdict ("pass" / "block" / "advisory"), OR
          - a (verdict, details) tuple.

        Anything else is coerced to PASS with the raw outcome captured in
        `details["raw"]` so the audit trail is preserved.
        """
        if isinstance(outcome, FrameworkDecision):
            return outcome
        if isinstance(outcome, str):
            return FrameworkDecision(
                framework_id=descriptor.framework_id,
                engine_class=descriptor.engine_class,
                verdict=FrameworkVerdict(outcome),
            )
        if isinstance(outcome, tuple) and len(outcome) == 2:
            verdict_str, details = outcome
            return FrameworkDecision(
                framework_id=descriptor.framework_id,
                engine_class=descriptor.engine_class,
                verdict=FrameworkVerdict(verdict_str),
                details=dict(details) if isinstance(details, Mapping) else {"raw": details},
            )
        return FrameworkDecision(
            framework_id=descriptor.framework_id,
            engine_class=descriptor.engine_class,
            verdict=FrameworkVerdict.PASS,
            details={"raw": repr(outcome)},
        )

    def _emit(
        self,
        aggregated: AggregatedComplianceResult,
        *,
        context: ComplianceDecisionContext,
        tenant_config: TenantComplianceConfig,
        selected_framework_ids: tuple[str, ...],
    ) -> None:
        if self._event_log is None:
            return
        payload = build_orchestration_event_payload(
            aggregated=aggregated.to_dict(),
            tenant_id=tenant_config.tenant_id,
            selected_framework_ids=selected_framework_ids,
        )
        # Quarantine attribution: surface UCL-050 in the event payload when
        # the BLOCKED_HARD path was driven by an engine error.
        if aggregated.quarantined and aggregated.overall_state == _STATE_BLOCKED_HARD:
            payload["control_id"] = UCL_050_CONTROL_ID

        self._event_log.append_event(
            trace_id=context.trace_id,
            turn_number=context.turn_number,
            sequence=context.sequence,
            event_type=ORCHESTRATION_EVENT_TYPE,
            payload=payload,
            region=context.region,
            jurisdiction=context.jurisdiction,
            ai_system_id="obexgate",
        )
        # WQ-UNI-3548-CHILD-09b — Witness primitive emission for governed
        # actions. Opt-in via constructor; default = None = no-op. Emitter
        # is internally failure-isolated; even so the call is wrapped here
        # as belt-and-suspenders so a buggy emitter cannot mask the decision.
        if self._witness_governed_action_emitter is not None:
            try:
                decided_at = self._now_fn().isoformat().replace("+00:00", "Z")
                self._witness_governed_action_emitter.emit(
                    trace_id=context.trace_id,
                    tenant_id=tenant_config.tenant_id,
                    turn_number=context.turn_number,
                    sequence=context.sequence,
                    overall_state=aggregated.overall_state,
                    selected_framework_ids=list(selected_framework_ids),
                    region=context.region,
                    jurisdiction=context.jurisdiction,
                    decided_at=decided_at,
                )
            except Exception:  # noqa: BLE001
                # Failure isolation belt-and-suspenders. Emitter itself
                # should never raise (it catches), but if construction
                # somehow surfaces here we still must not block the
                # decision. The emitter logs the underlying cause.
                pass
        # WQ-UNI-3148 — auto-open regulator engagement on blocking outcomes.
        self._maybe_open_engagement(aggregated, context=context, tenant_config=tenant_config)

    def _maybe_open_engagement(
        self,
        aggregated: AggregatedComplianceResult,
        *,
        context: ComplianceDecisionContext,
        tenant_config: TenantComplianceConfig,
    ) -> Optional[str]:
        """If blocked AND engagement service+regulator configured, open an
        audit_challenge engagement and return its ID. Best-effort; never raises."""
        if self._engagement_service is None or not self._engagement_regulator:
            return None
        if aggregated.overall_state not in (
            _STATE_BLOCKED_HARD,
            _STATE_BLOCKED_WITH_PATH,
        ):
            return None
        try:
            from src.protocols.runtime.regulatory_engagement.schema import EngagementType

            blocked_by = ",".join(aggregated.blocked_by) or "engine_error"
            eng = self._engagement_service.open_engagement(
                engagement_type=EngagementType.audit_challenge,
                regulator=self._engagement_regulator,
                subject=f"Auto-opened: compliance block ({blocked_by})",
                description=(
                    f"Compliance orchestrator returned overall_state="
                    f"{aggregated.overall_state}; trace_id={context.trace_id}"
                ),
                received_by=f"tenant:{tenant_config.tenant_id}",
            )
            return eng.engagement_id
        except Exception:  # pragma: no cover — defensive
            return None
