"""
Dispatch Enforcement Bridge — WQ-UNI-161.

Wires EnforcementGate into the dispatch pipeline.
Evaluates UCL controls before dispatch stage transitions.

Depends on:
  runtime/compliance/invariant/enforcement_gate.py  (EnforcementGate)
  runtime/state/immutable_event_log.py             (ImmutableEventLog)
  runtime/compliance/invariant/ucl_criticality_registry.py  (get_tier)
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Callable, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.regulation_version_binding import (
        RegulationVersionBindingStore,
    )

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    UnknownControlError,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# WQ-UNI-3138 — Aku/Oku (UCL-013) pre-gate composition root for IDA tenant.
#
# Architect decision (team/handoffs/WQ-UNI-3138_architect_design.md):
#   - Seat = OBEXGATE pre-gate composition root for the IDA tenant route.
#   - AkuOkuSupabasePersistence is a process singleton (one Supabase client
#     per process), constructed lazily here.
#   - AkuOkuBridge is constructed PER REQUEST with the singleton persistence
#     injected as the `persistence=` kwarg at
#     runtime/compliance/aku_oku/ucl013_bridge.py:205.
#   - No signature change to AkuOkuBridge.__init__.
#   - Tenant routing uses the existing tenant_context dict — no new primitive.
#
# This is the SINGLE production call site for AkuOkuBridge. Test-only
# constructions (tests/test_3087_aku_oku_*) continue to pass persistence=None.
# ---------------------------------------------------------------------------

_AKU_OKU_PERSISTENCE_LOCK = threading.Lock()
_AKU_OKU_PERSISTENCE_SINGLETON: Optional[Any] = None
_AKU_OKU_PERSISTENCE_UNCONFIGURED = object()  # sentinel — env not present


def _get_aku_oku_persistence_singleton() -> Optional[Any]:
    """Return the process-singleton AkuOkuSupabasePersistence, or None.

    Reads SUPABASE_URL + SUPABASE_SERVICE_KEY from the environment at first
    call. If unconfigured, caches a sentinel and returns None on every call.
    Construction is lazy so import order is independent of env presence.
    """
    global _AKU_OKU_PERSISTENCE_SINGLETON
    cached = _AKU_OKU_PERSISTENCE_SINGLETON
    if cached is _AKU_OKU_PERSISTENCE_UNCONFIGURED:
        return None
    if cached is not None:
        return cached
    with _AKU_OKU_PERSISTENCE_LOCK:
        cached = _AKU_OKU_PERSISTENCE_SINGLETON
        if cached is _AKU_OKU_PERSISTENCE_UNCONFIGURED:  # pragma: no cover - DCL race
            return None
        if cached is not None:  # pragma: no cover - DCL race
            return cached
        url = os.environ.get("SUPABASE_URL")
        key = (
            os.environ.get("SUPABASE_SECRET_KEY")
            or os.environ.get("SUPABASE_SERVICE_KEY")
        )
        if not url or not key:
            _AKU_OKU_PERSISTENCE_SINGLETON = _AKU_OKU_PERSISTENCE_UNCONFIGURED
            return None
        # Lazy import — keeps the dispatch module free of supabase-py / requests
        # at import time when Aku/Oku persistence is not configured.
        from src.protocols.runtime.compliance.aku_oku.supabase_persistence import (
            AkuOkuSupabasePersistence,
        )
        _AKU_OKU_PERSISTENCE_SINGLETON = AkuOkuSupabasePersistence(
            url=url, service_key=key
        )
        return _AKU_OKU_PERSISTENCE_SINGLETON


def _reset_aku_oku_persistence_singleton_for_tests() -> None:
    """Test-only hook: clear the cached singleton so env changes are picked up."""
    global _AKU_OKU_PERSISTENCE_SINGLETON
    with _AKU_OKU_PERSISTENCE_LOCK:
        _AKU_OKU_PERSISTENCE_SINGLETON = None


def evaluate_aku_oku_pregate_for_ida(
    elements,
    consent,
    *,
    tenant_id: str = "ida-nz",
    session_id: Optional[str] = None,
    trace_id: str = "",
    turn_number: int = 1,
    sequence: int = 1,
    event_log: Optional[ImmutableEventLog] = None,
    extra_tenant_context: Optional[dict] = None,
):
    """Run the Aku/Oku UCL-013 pre-gate for the IDA tenant request boundary.

    This is the SINGLE production call site for ``AkuOkuBridge``. It:
      0. Checks the Indigenous scope predicate — non-Indigenous tenants bypass.
      1. Resolves the process-singleton ``AkuOkuSupabasePersistence`` (env-gated).
      2. Constructs ``AkuOkuClassifierEngine`` + ``AkuOkuAuthorityGate``
         + ``ControlViolationWriter`` for this request.
      3. Constructs ``AkuOkuBridge`` per request with the singleton persistence
         injected via the ``persistence=`` kwarg (no signature change).
      4. Invokes ``bridge.evaluate(...)`` with a ``tenant_context`` carrying
         ``tenant_id`` (default ``"ida-nz"``) so persistence rows land tagged.

    Persistence failures are non-blocking inside the persistence adapter —
    a Supabase outage cannot block an OBEXGATE pre-gate decision.

    Args:
        elements: list[DataElementInput] — data elements to pre-gate.
        consent: ConsentContext for the request.
        tenant_id: Tenant identifier for metadata routing. Defaults to "ida-nz".
        session_id: Optional session id propagated into persistence metadata.
        trace_id: Causal trace id for ControlViolationWriter.
        turn_number: Turn number for ControlViolationWriter.
        sequence: Sequence number for ControlViolationWriter.
        event_log: Optional ImmutableEventLog for the violation writer. If
            ``None``, a new in-process log is constructed (request-scoped).
        extra_tenant_context: Optional extra metadata merged into tenant_context.

    Returns:
        AkuOkuBridgeResult.
    """
    # Step 0: Scope predicate — Indigenous-only activation
    from src.protocols.runtime.dispatch.aku_oku_scope_predicate import (
        default_indigenous_scope_predicate,
        ScopePredicateError,
    )

    try:
        if not default_indigenous_scope_predicate(tenant_id):
            # Non-Indigenous tenant: bypass Aku/Oku entirely
            from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
                AkuOkuBridgeResult,
            )
            return AkuOkuBridgeResult()
    except ScopePredicateError as exc:
        logger.error(
            "Aku/Oku scope predicate failed for tenant %s: %s",
            tenant_id, exc,
        )
        from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
            AkuOkuBridgeResult,
            BlockedElement,
        )
        from src.protocols.runtime.compliance.aku_oku.schema import (
            AkuOkuCategory,
            AkuOkuClassificationResult,
            AuthorityValidationResult,
        )
        from datetime import datetime, timezone
        _now = datetime.now(timezone.utc).isoformat()
        return AkuOkuBridgeResult(
            blocked_elements=(
                BlockedElement(
                    element_id="__scope_predicate_failure__",
                    element_type="__scope_predicate__",
                    reason=f"Indigenous scope determination failed: {exc}",
                    classification=AkuOkuClassificationResult(
                        data_element_id="__scope_predicate_failure__",
                        primary_category=AkuOkuCategory.AMBIGUOUS,
                        secondary_categories=(),
                        confidence=0.0,
                        classification_basis="Scope predicate failure",
                        requires_split_handling=False,
                        requires_collective_authority=False,
                        classified_at=_now,
                    ),
                    authority_result=AuthorityValidationResult(
                        data_element_id="__scope_predicate_failure__",
                        category=AkuOkuCategory.AMBIGUOUS,
                        individual_consent_granted=False,
                        collective_authority_granted=None,
                        collective_authority_body=None,
                        authority_basis="Scope predicate failure — cannot determine authority",
                        validated_at=_now,
                        passed=False,
                    ),
                ),
            ),
        )

    # Lazy imports — the pre-gate path is only paid for when called.
    from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import AkuOkuBridge
    from src.protocols.runtime.compliance.aku_oku.classifier import AkuOkuClassifierEngine
    from src.protocols.runtime.compliance.aku_oku.authority_gate import AkuOkuAuthorityGate
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
    )

    persistence = _get_aku_oku_persistence_singleton()

    classifier = AkuOkuClassifierEngine()
    authority_gate = AkuOkuAuthorityGate()
    if event_log is not None:
        log = event_log
    else:
        # Request-scoped, ephemeral event log when caller does not supply one.
        # ImmutableEventLog requires a log_path; use a per-request temp file.
        import tempfile
        from pathlib import Path
        _tmpdir = Path(tempfile.mkdtemp(prefix="aku_oku_pregate_"))
        log = ImmutableEventLog(
            log_path=_tmpdir / "events.jsonl",
            wal_path=_tmpdir / "wal",
            enable_crypto=False,
        )
    violation_writer = ControlViolationWriter(event_log=log)

    bridge = AkuOkuBridge(
        classifier=classifier,
        authority_gate=authority_gate,
        violation_writer=violation_writer,
        persistence=persistence,
    )

    tenant_context: dict = {"tenant_id": tenant_id}
    if session_id is not None:
        tenant_context["session_id"] = session_id
    if extra_tenant_context:
        tenant_context.update(extra_tenant_context)

    return bridge.evaluate(
        elements,
        consent,
        tenant_context=tenant_context,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
    )


# WQ-UNI-3110 — opt-in ComplianceOrchestrator hook. Imported lazily so
# the existing enforcement bridge contract has zero behavior change when
# no orchestrator/tenant_config is supplied to evaluate_with_orchestrator().
def evaluate_with_orchestrator(
    decision,
    *,
    orchestrator,
    context,
    tenant_config,
):
    """Opt-in: run the ComplianceOrchestrator AFTER an EnforcementGate
    decision. Returns the AggregatedComplianceResult.

    Existing UCL flow path is unchanged when this helper is not called.
    Per design §9 / constraint 1: EnforcementGate decision tree is NOT
    modified.
    """
    return orchestrator.evaluate(context=context, tenant_config=tenant_config)


class DispatchEnforcementBridge:
    """
    Bridge between dispatch pipeline and EnforcementGate.

    Evaluates UCL controls at dispatch admission points.
    All enforcement decisions are emitted to ImmutableEventLog.

    Thread-safe: all mutations use the ImmutableEventLog's own locking.
    """

    def __init__(
        self,
        binding_store: "Optional[RegulationVersionBindingStore]" = None,
    ) -> None:
        self._gate = EnforcementGate()
        self._event_log: Optional[ImmutableEventLog] = None
        # WQ-ARCH-14 — store for stamping regulation bindings onto decisions
        # produced by the framework-aware entrypoint (evaluate_for_framework).
        # Optional+default so generic callers never need to supply it.
        if binding_store is None:
            from src.protocols.runtime.compliance.regulation_version_binding import (
                RegulationVersionBindingStore,
            )
            binding_store = RegulationVersionBindingStore()
        self._binding_store = binding_store
        # WQ-UNI-3125 — optional Art 25 bridge for read-only downgrade.
        self._art25_bridge = None  # type: ignore[var-annotated]
        # WQ-ARCH-03 — PRISM per-decision explain. The generator persists
        # explanations keyed by trace/decision so the "why" is retrievable from
        # this decision/receipt surface, not generated then dropped.
        from src.protocols.runtime.prism.explanation_generator import ExplanationGenerator
        self._explanation_generator = ExplanationGenerator()

    def set_event_log(self, event_log: ImmutableEventLog) -> None:
        """Inject the ImmutableEventLog instance."""
        self._event_log = event_log

    def set_art25_bridge(self, art25_bridge) -> None:
        """
        WQ-UNI-3125 — inject the Art 25 reclassification bridge.

        When set, evaluate_dispatch_admission consults the bridge after
        the UCL EnforcementGate decision and downgrades ALLOWED to
        BLOCKED_HARD when the engine state is VOIDED or the latest gate
        response is BLOCK. Per architect plan §6 the bridge is read-only;
        no state is pushed back into the engine.
        """
        self._art25_bridge = art25_bridge

    def evaluate_dispatch_admission(
        self,
        violation_id: str,
        control_id: str,
        resolution_type: ResolutionType,
        unblocking_conditions: list,
        condition_context: Optional[ConditionContext] = None,
        *,
        now_fn: Optional[Callable[[], datetime]] = None,
        system_id: Optional[str] = None,
        explain_trace_id: Optional[str] = None,
        explain_data_items: Optional[list] = None,
        explain_confidence: float = 1.0,
    ) -> EnforcementDecision:
        """
        Evaluate whether dispatch admission is allowed for this control.

        This is the primary dispatch admission check. It calls EnforcementGate
        and emits the appropriate ImmutableEventLog events.

        Parameters
        ----------
        violation_id:
            Identifier for this specific violation instance.
        control_id:
            UCL control being evaluated.
        resolution_type:
            The ResolutionType classifying how the violation can be resolved.
        unblocking_conditions:
            Ordered list of UnblockingCondition objects the caller proposes as
            the resolution path.
        condition_context:
            Optional ConditionContext for evaluating unblocking conditions.
        now_fn:
            Injectable clock for replay determinism.

        Returns
        -------
        EnforcementDecision
            The enforcement decision from EnforcementGate.

        Raises
        ------
        UnknownControlError
            If control_id is not in the UCL criticality registry.
        """
        decision = self._gate.evaluate(
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=resolution_type,
            unblocking_conditions=unblocking_conditions,
            active_exception=False,  # Caller should check exception registry first
            condition_context=condition_context,
            event_log=self._event_log,
            now_fn=now_fn,
        )

        # WQ-UNI-3125 — Art 25 read-only downgrade. Strictly additive.
        art25_state_annotation: Optional[str] = None
        if self._art25_bridge is not None and system_id:
            try:
                eng_state, latest_response = (
                    self._art25_bridge.get_active_response(system_id)
                )
            except Exception:  # pragma: no cover - defensive
                eng_state, latest_response = (None, None)
            # Stringly compared to avoid hard import dep here.
            state_value = getattr(eng_state, "value", eng_state)
            response_value = getattr(latest_response, "value", latest_response)
            if state_value == "VOIDED" or response_value == "BLOCK":
                art25_state_annotation = "VOIDED"
                if decision.enforcement_state == EnforcementState.ALLOWED:
                    decision = replace(
                        decision,
                        enforcement_state=EnforcementState.BLOCKED_HARD,
                    )
            elif state_value == "RE_ASSESS_PENDING":
                art25_state_annotation = "RE_ASSESS_PENDING"
            elif state_value == "NOTIFIED":
                art25_state_annotation = "NOTIFIED"

        # Emit dispatch-specific events based on decision state
        if self._event_log is not None:
            self._emit_dispatch_events(
                decision, condition_context, art25_state_annotation
            )

        # WQ-ARCH-03 — generate the per-decision PRISM explanation AFTER the
        # decision is finalized (post Art 25 downgrade). The explanation is
        # stored on the generator and retrievable via get_decision_explanation;
        # it is bound to the supplied trace_id so the receipt surface can serve
        # the "why" without re-deriving it.
        self._explain_decision(
            decision,
            explain_trace_id=explain_trace_id,
            explain_data_items=explain_data_items,
            explain_confidence=explain_confidence,
        )

        return decision

    def evaluate_for_framework(
        self,
        *,
        framework_id: str,
        violation_id: str,
        control_id: str,
        resolution_type: ResolutionType,
        unblocking_conditions: list,
        condition_context: Optional[ConditionContext] = None,
        now_fn: Optional[Callable[[], datetime]] = None,
        system_id: Optional[str] = None,
        explain_trace_id: Optional[str] = None,
        explain_data_items: Optional[list] = None,
        explain_confidence: float = 1.0,
    ) -> EnforcementDecision:
        """WQ-ARCH-14 — framework-aware enforcement entrypoint.

        Additive over ``evaluate_dispatch_admission``. The caller supplies the
        regulation ``framework_id`` it is enforcing (e.g. an EU-AI-Act-scoped
        call passes "EU_AI_ACT"); this method delegates to the EXISTING
        ``evaluate_dispatch_admission`` unchanged, then stamps the current
        binding for that framework onto the returned decision via
        ``stamp_regulation_binding``. When no current binding exists for
        ``framework_id`` (unbound, or a ucl-only path), the decision is returned
        unchanged with ``regulation_binding=None`` — PRISM yields ``[]``, same as
        the generic path (no regression).

        ``framework_id`` is supplied by the caller and is NEVER derived from
        ``control_id`` (rejected reverse-map, see architect design).

        Parameters
        ----------
        framework_id:
            The regulation framework the caller is enforcing.
        violation_id, control_id, resolution_type, unblocking_conditions,
        condition_context, now_fn, system_id, explain_trace_id,
        explain_data_items, explain_confidence:
            Forwarded verbatim to ``evaluate_dispatch_admission``.

        Returns
        -------
        EnforcementDecision
            The decision from the existing path, with ``regulation_binding``
            stamped when a current binding exists for ``framework_id``.
        """
        from src.protocols.runtime.compliance.regulation_binding_stamp import (
            stamp_regulation_binding,
        )

        decision = self.evaluate_dispatch_admission(
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=resolution_type,
            unblocking_conditions=unblocking_conditions,
            condition_context=condition_context,
            now_fn=now_fn,
            system_id=system_id,
            explain_trace_id=explain_trace_id,
            explain_data_items=explain_data_items,
            explain_confidence=explain_confidence,
        )
        return stamp_regulation_binding(
            decision, framework_id, self._binding_store
        )

    def _explain_decision(
        self,
        decision: EnforcementDecision,
        *,
        explain_trace_id: Optional[str],
        explain_data_items: Optional[list],
        explain_confidence: float,
    ) -> None:
        """WQ-ARCH-03 — produce + store the per-decision PRISM explanation.

        Delegates derivation/rendering to the enforcement_explainer adapter.
        The trace_id defaults to the decision-scoped dispatch trace so the
        explanation is always retrievable even when the caller omits one.
        """
        from src.protocols.runtime.prism.enforcement_explainer import (
            explain_enforcement_decision,
        )

        trace_id = explain_trace_id or f"dispatch-{decision.violation_id}"
        data_items = explain_data_items if explain_data_items is not None else []
        explain_enforcement_decision(
            decision,
            trace_id=trace_id,
            data_items=data_items,
            confidence=explain_confidence,
            generator=self._explanation_generator,
        )

    def get_decision_explanation(self, trace_id: str):
        """WQ-ARCH-03 — retrieve the stored PRISM explanation for a trace.

        Returns the DecisionExplanation bound to ``trace_id`` (the receipt
        surface), or None if no explanation was generated for it.
        """
        return self._explanation_generator.get_explanation_by_trace(trace_id)

    def _emit_dispatch_events(
        self,
        decision: EnforcementDecision,
        condition_context: Optional[ConditionContext],
        art25_state: Optional[str] = None,
    ) -> None:
        """Emit dispatch-specific events to ImmutableEventLog."""
        def _annotate(payload: dict) -> dict:
            if art25_state is not None:
                payload = {**payload, "art25_state": art25_state}
            return payload

        if decision.enforcement_state == EnforcementState.BLOCKED_HARD:
            # Emit dispatch_admission_check event
            self._event_log.append_event(
                trace_id=f"dispatch-{decision.violation_id}",
                turn_number=0,
                sequence=0,
                event_type=EventType.dispatch_admission_check.value,
                region=condition_context.region if condition_context else "",
                jurisdiction=condition_context.jurisdiction if condition_context else "",
                ai_system_id="dispatch-bridge",
                payload=_annotate({
                    "decision_id": decision.decision_id,
                    "enforcement_state": decision.enforcement_state.value,
                    "violation_id": decision.violation_id,
                    "control_id": decision.control_id,
                }),
            )
            # Emit dispatch_blocked event
            self._event_log.append_event(
                trace_id=f"dispatch-{decision.violation_id}",
                turn_number=0,
                sequence=1,
                event_type=EventType.dispatch_blocked.value,
                region=condition_context.region if condition_context else "",
                jurisdiction=condition_context.jurisdiction if condition_context else "",
                ai_system_id="dispatch-bridge",
                payload=_annotate({
                    "decision_id": decision.decision_id,
                    "violation_id": decision.violation_id,
                    "control_id": decision.control_id,
                    "tier": decision.tier.value,
                    "enforcement_state": decision.enforcement_state.value,
                }),
            )
        elif decision.enforcement_state == EnforcementState.BLOCKED_EXCEPTION:
            # Emit dispatch_admission_check event
            self._event_log.append_event(
                trace_id=f"dispatch-{decision.violation_id}",
                turn_number=0,
                sequence=0,
                event_type=EventType.dispatch_admission_check.value,
                region=condition_context.region if condition_context else "",
                jurisdiction=condition_context.jurisdiction if condition_context else "",
                ai_system_id="dispatch-bridge",
                payload=_annotate({
                    "decision_id": decision.decision_id,
                    "enforcement_state": decision.enforcement_state.value,
                    "violation_id": decision.violation_id,
                    "control_id": decision.control_id,
                }),
            )
            # Emit dispatch_exception_held event
            self._event_log.append_event(
                trace_id=f"dispatch-{decision.violation_id}",
                turn_number=0,
                sequence=1,
                event_type=EventType.dispatch_exception_held.value,
                region=condition_context.region if condition_context else "",
                jurisdiction=condition_context.jurisdiction if condition_context else "",
                ai_system_id="dispatch-bridge",
                payload={
                    "decision_id": decision.decision_id,
                    "violation_id": decision.violation_id,
                    "control_id": decision.control_id,
                    "authority_required": decision.authority_required,
                },
            )
        elif decision.enforcement_state == EnforcementState.ALLOWED:
            # Emit dispatch_admission_check event only
            self._event_log.append_event(
                trace_id=f"dispatch-{decision.violation_id}",
                turn_number=0,
                sequence=0,
                event_type=EventType.dispatch_admission_check.value,
                region=condition_context.region if condition_context else "",
                jurisdiction=condition_context.jurisdiction if condition_context else "",
                ai_system_id="dispatch-bridge",
                payload=_annotate({
                    "decision_id": decision.decision_id,
                    "enforcement_state": decision.enforcement_state.value,
                    "violation_id": decision.violation_id,
                    "control_id": decision.control_id,
                }),
            )
        # EXCEPTION_ACTIVE and BLOCKED_WITH_PATH: no dispatch-specific events emitted
        # (they follow normal EnforcementGate flow which may have already logged appeal_filed)
