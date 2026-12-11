#!/usr/bin/env python3
"""
InnerLight host router.

This module implements the deterministic pre-LLM command boundary described in
host_wrapper_spec.md. It is designed to sit *before* normal prompt assembly.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional
from datetime import datetime, timezone
from ..diagnostics.friction_mapper import map_friction
from ..diagnostics.handoff_packet import build_handoff_packet
from ..memory.memory_store import (
    create_event as _mem_create_event,
    append as _mem_append,
    count as _mem_count,
    session_events as _mem_session_events,
)
from ..memory.memory_access import bounded_query as _mem_bounded_query
from ..memory.persistent_context import (
    read_facts as _pc_read_facts,
    write_fact as _pc_write_fact,
    get_metadata as _pc_get_metadata,
)
from ..signal.signal_engine import SignalEngine as _SignalEngine
from ..signal.continuation_validator import (
    ContinuationValidator as _ContinuationValidator,
    ExperimentRecord as _ExperimentRecord,
)
from ..admissibility.admissibility_gate import AdmissibilityGate
from ..admissibility.admissibility_closure import AdmissibilityClosureGuard
from ..admissibility.decision_packet import FreshnessToken
from ..skills.skill_loader import SkillMetadata
from .app_state import (
    AppState,
    AdmissibilityResult,
    AttestationPayload,
    DenialRecord,
    IntegrityResult,
    IntegritySnapshot,
    PendingConfirmation,
    PermissionDecision,
)

try:
    from pypdf import PdfReader
except Exception:  # pragma: no cover
    PdfReader = None

from ..agents.verifier_agent import (
    CandidateOutput,
    OutputContract,
    StatePacket,
    VerifierAgent,
    VerifierRequest,
)
from ..diagnostics.host_environment import resolve_host_environment
from ..diagnostics.causal_trace import (
    RULE_EVALUATION,
    RULE_DECISION,
    GATE_EVALUATION,
    GATE_REJECTION,
)
from ..rule_engine.registry import GAP_TAXONOMY_RULES
from ..rule_engine.evaluation import evaluate_rule
from ..compliance.invariant.enforcement_gate import (
    ConditionType,
    EnforcementGate,
    EnforcementState,
    UnblockingCondition,
)
from ..compliance.invariant.binding_snapshot import Snapshotter
from ..compliance.invariant.shadow_mode import (
    ShadowMode,
    ShadowModeConfig,
    build_shadow_record,
    get_shadow_store,
)
from ..compliance.invariant.exception_registry import ExceptionRegistry
from ..compliance.invariant.violation_control_map import (
    UnblockingConditionTemplate,
    UnmappedRuleError,
    get_mapping,
)
from ..compliance.invariant.compliance_violation_mapper import (
    UnmappedViolationTypeError,
    get_compliance_mapping,
)
from ..compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
    canonical_incident_emit,
)
from ..state.immutable_event_log import ImmutableEventLog, EventType
from ..governance.classification_gate import classify_governed_input as _classify_governed_input

logger = logging.getLogger(__name__)

RegistryMap = dict[str, set[str]]
SchemaMap = dict[str, dict[str, Any]]
JSONDict = dict[str, Any]

# Project root derived from this file's location: runtime/router/ → runtime/ → project root
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class CommandContext:
    raw_input: str
    stripped_input: str
    command_token: str
    command_name: str
    args_text: str
    schema: dict[str, Any] | None = None


@dataclass
class RouteResult:
    mode: str
    response_text: str | None = None
    payload: JSONDict = field(default_factory=dict)


class HostRouterError(RuntimeError):
    pass


@dataclass
class RuntimeStateUpdate:
    """Carries runtime identity fields shared across _finalize_route_state and _update_runtime_health_state.

    Adding a new runtime identity field requires a single-location update here.
    """

    runtime_fingerprint: str = ""
    runtime_build: str = ""
    runtime_run_id: str = ""
    runtime_model_host: str = ""
    runtime_adapter: str = ""
    runtime_kernel_profile: str = ""
    runtime_loop: str = ""
    verify_suite: str = ""
    command_layer: str = ""
    # WQ-078 — Replaced multi_agent_execution with two fields that separate
    # topology definition from active execution state.
    agent_topology: str = ""  # "none" | "declared" | <agent_signal> (e.g. "creation")
    orchestration_mode: str = ""  # "single-router" | "multi-agent-handoff"


def _new_run_id() -> str:
    return f"run-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"


def _build_unblocking_conditions(
    templates: tuple,  # tuple[UnblockingConditionTemplate, ...]
    violation_context: dict,  # dict[str, str]
    violation_id: str,
) -> list:  # list[UnblockingCondition]
    """
    WQ-UNI-163 — Materialise UnblockingCondition objects from templates.

    Each {{placeholder}} key in parameter_template and description_template is
    replaced with the matching value from violation_context.  When a key is
    absent from violation_context the placeholder name itself is used as the
    value — this keeps the output traceable and avoids silent data loss.

    Parameters
    ----------
    templates:
        Ordered tuple of UnblockingConditionTemplate from ViolationControlEntry.
    violation_context:
        Runtime context dict.  Expected keys: system_id, actor_id,
        algorithm_id, required_role.  Callers supply safe defaults for any
        key that is not available from actual request context.
    violation_id:
        Identifier of the violation; used to construct unique condition_ids.

    Returns
    -------
    list[UnblockingCondition]
        Empty list when templates is empty (T1 rules — BLOCKED_HARD path).
        Non-empty list for T2/T3 rules that carry condition templates.
    """
    conditions = []
    for i, template in enumerate(templates):
        resolved_params: dict[str, str] = {}
        for k, v in template.parameter_template.items():
            resolved = v
            for ctx_key, ctx_val in violation_context.items():
                resolved = resolved.replace("{{" + ctx_key + "}}", ctx_val)
            resolved_params[k] = resolved

        description = template.description_template
        for ctx_key, ctx_val in violation_context.items():
            description = description.replace("{{" + ctx_key + "}}", ctx_val)

        conditions.append(UnblockingCondition(
            condition_id=f"{violation_id}_cond_{i}",
            condition_type=template.condition_type,
            parameters=resolved_params,
            description=description,
        ))
    return conditions


class HostRouter:
    APPROVED_THEME_MODES = {"dark", "minimal", "classic"}

    # WQ-074 — Context-pressure extraction constants.
    # CONTEXT_PRESSURE_TURN_THRESHOLD: extraction triggers after this many turns
    # since session start or last extraction. Rationale: a typical context window
    # fills meaningfully after ~30 general conversation turns. Threshold fires
    # before truncation risk (conservative).
    CONTEXT_PRESSURE_TURN_THRESHOLD: int = 30
    # CONTEXT_PRESSURE_DEBOUNCE: minimum turns between extraction triggers.
    # Prevents rapid-fire extraction under sustained pressure.
    CONTEXT_PRESSURE_DEBOUNCE: int = 15

    # WQ-076 — `ask` confirmation turn window. If user does not respond
    # within this many turns, the pending confirmation expires (fail-closed).
    ASK_CONFIRMATION_TURN_WINDOW: int = 3

    # WQ-154 — Freshness contract defaults.
    # TTL: maximum age in seconds before a candidate is considered stale.
    # Skew tolerance: allowed clock difference between nodes.
    FRESHNESS_TTL_SECONDS: int = 300
    FRESHNESS_SKEW_TOLERANCE_SECONDS: int = 5

    def __init__(
        self,
        runtime_root: str | Path,
        *,
        model_executor: Optional[Callable[[CommandContext], str]] = None,
        conversation_handler: Optional[Callable] = None,
        host_registry: Optional[dict[str, Callable]] = None,
        profile_resolver: Optional[Callable[[str], JSONDict | None]] = None,
        allow_legacy_commands: bool = False,
        integrity_mode: str = "permissive",
        enforcement_gate: Optional["EnforcementGate"] = None,
        exception_registry: Optional["ExceptionRegistry"] = None,
        violation_writer: Optional["ControlViolationWriter"] = None,
        event_log: Optional["ImmutableEventLog"] = None,
    ) -> None:
        self.runtime_root = Path(runtime_root)
        self.model_executor = model_executor
        self.conversation_handler = conversation_handler
        # WQ-057: optional per-turn host registry.
        # When non-empty, conversation turns are dispatched to the handler
        # matching the policy-resolved provider name. Falls back to
        # conversation_handler when registry is absent or provider not found.
        # InnerLight runtime remains reasoning authority — only generation
        # backend changes; payload contract is identical regardless of host.
        self.host_registry: dict[str, Callable] = host_registry or {}
        # Tracks the provider resolved for the most recent conversation turn.
        # Surfaced in /debug for observability. Empty string until first turn.
        self._last_resolved_provider: str = ""
        self.profile_resolver = profile_resolver
        self.allow_legacy_commands = allow_legacy_commands
        # WQ-053 — operator configuration for mismatch handling.
        # "permissive": flag mismatch, do not block (default).
        # "strict":     mismatch returns a blocked RouteResult.
        # "enforced":   identical to strict — mismatch returns blocked RouteResult.
        #               (WQ-078: added to make enforcement reachable via config.)
        # Lives on HostRouter, not AppState (policy ≠ observable state).
        _VALID_INTEGRITY_MODES = {"permissive", "strict", "enforced"}
        if integrity_mode not in _VALID_INTEGRITY_MODES:
            raise ValueError(
                f"integrity_mode must be one of {sorted(_VALID_INTEGRITY_MODES)}, "
                f"got {integrity_mode!r}"
            )
        self.integrity_mode: str = integrity_mode
        # WQ-078 — Track whether provider gate unevaluated warning has fired
        # this session. Prevents per-turn spam.
        self._provider_gate_warning_fired: bool = False

        self.registry_path = (
            _PROJECT_ROOT / "context" / "commands" / "command_registry.md"
        )
        self.schemas_path = (
            _PROJECT_ROOT / "context" / "schemas" / "innerlight_schemas.md"
        )
        self.renderer_path = (
            _PROJECT_ROOT / "runtime" / "build" / "render_client_package.py"
        )

        self.registry = self._load_registry(self.registry_path)
        self.schemas = self._load_schemas(self.schemas_path)
        self.verifier = VerifierAgent()
        self.host_environment = resolve_host_environment(self.runtime_root)

        # WQ-044 — Explicit shared runtime context object.
        # Replaces 4 formerly scattered HostRouter instance fields:
        #   runtime_run_id, _command_mode_active, _active_skill,
        #   last_permission_decision.
        # Router-private diagnostic state (last_event_state,
        # runtime_health_state, route_log, etc.) remains on HostRouter.
        self.app_state = AppState(runtime_run_id=_new_run_id())

        self.last_event_state: JSONDict = {}
        self.runtime_health_state: JSONDict = self._runtime_health_defaults()
        self.pending_state_packet: JSONDict = {}
        self.last_route_state: JSONDict = self.last_event_state
        self.last_state_packet: JSONDict = {}
        self.route_log: list[JSONDict] = []
        self.last_handoff_packet: JSONDict = {}

        # WQ-047 — Signal processing pipeline (stateless, single instance).
        self._signal_engine = _SignalEngine()
        self._continuation_validator = _ContinuationValidator()

        # WQ-154 — Current freshness token. Constructed once per route() call.
        # None until the first route() invocation.
        self._current_freshness_token: FreshnessToken | None = None

        # WQ-067 — Admissibility gate. Single owner, non-overridable.
        # Evaluates at pre-routing and commit-boundary points every turn.
        self._admissibility_gate = AdmissibilityGate()

        # WQ-070 — Admissibility closure guard.
        # Enforces system-wide admissibility invariant across state mutations,
        # influence paths, multi-step composition, and post-execution state.
        self._closure_guard = AdmissibilityClosureGuard()

        # Section 6A — Structurally isolated rejection counter.
        # Tracks inadmissible command rejections (invalid_command, schema_missing)
        # for /debug observability only. This counter is NOT fed into routing,
        # signal classification, memory tiers, or runtime health state.
        self._inadmissible_rejection_count: int = 0

        # WQ-UNI-161 — Enforcement gate and supporting components.
        # Injected via constructor for testability. If not provided, defaults
        # are constructed here. The enforcement gate is fail-closed: unmapped
        # rule IDs produce BLOCKED_HARD decisions regardless of gate state.
        self._enforcement_gate: EnforcementGate = enforcement_gate or EnforcementGate()
        self._exception_registry: ExceptionRegistry = exception_registry or ExceptionRegistry()
        # WQ-UNI-515 — Cross-domain consistent snapshotter.
        # Captures a frozen, content-addressed snapshot of all gate inputs at
        # bind time for deterministic replay and audit trail.
        self._snapshotter: Snapshotter = Snapshotter()
        # violation_writer is optional — when None, blocked violations are logged
        # via _record_event only (ControlViolationWriter requires an ImmutableEventLog
        # which is not always available at router construction time).
        self._violation_writer: Optional[ControlViolationWriter] = violation_writer
        # WQ-UNI-2963: optional ImmutableEventLog for dispatch_blocked events
        self._event_log: Optional["ImmutableEventLog"] = event_log

        # Load context identity context once at init.
        # Stored here so _handle_general_conversation() can prepend it each turn.
        from ..identity.identity_loader import load_identity_context

        self._identity_context: str = load_identity_context(self.runtime_root)
        self.runtime_health_state["identity_context_loaded"] = bool(
            self._identity_context
        )

    def _resolve_python_executable(self) -> str:
        """
        Resolve the best available Python executable for spawning subprocesses.

        sys.executable may point to a .app bundle Python on macOS
        (e.g. Python.app/Contents/MacOS/Python) which has a restricted sys.path
        that excludes user site-packages like reportlab.

        Prefer the standard bin/python3 sibling of the same install, which has
        the full site-packages path. Fall back to sys.executable if not found.
        """
        import sysconfig

        # Try the scripts/bin directory of the current Python install first
        bin_dir = Path(sysconfig.get_path("scripts"))
        candidates = [
            bin_dir / "python3",
            bin_dir / "python",
            Path(sys.executable).parent.parent / "bin" / "python3",
            Path(sys.executable).parent.parent / "bin" / "python",
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
        return sys.executable

    def route(self, raw_input: str) -> RouteResult:
        started = time.time()

        # WQ-074 — Increment monotonic turn counter for context-pressure tracking.
        self.app_state.turn_number += 1

        # WQ-154 — Bind time once at evaluation entry.
        # This is the single wall-clock read for the entire evaluation pass.
        # No further datetime.now() calls are permitted during evaluation.
        _evaluation_time = datetime.now(timezone.utc).isoformat()
        self._current_freshness_token = FreshnessToken(
            evaluated_at=_evaluation_time,
            time_source="system_utc",
            ttl_seconds=self.FRESHNESS_TTL_SECONDS,
            skew_tolerance_seconds=self.FRESHNESS_SKEW_TOLERANCE_SECONDS,
        )

        # WQ-076 — Resolve pending `ask` confirmation before normal routing.
        _pending = self.app_state.pending_confirmation
        if _pending is not None:
            _confirmation_result = self._resolve_ask_confirmation(raw_input, _pending)
            if _confirmation_result is not None:
                return _confirmation_result

        # WQ-053 — default integrity result for non-command routes and
        # commands blocked before execution. Overwritten with a real
        # pass/fail result when gate-cleared execution completes.
        _skip_snap = IntegritySnapshot(
            command_name="", active_skill_name=None, response_hash=None
        )
        self.app_state.last_integrity_result = IntegrityResult(
            status="skip",
            mismatch_fields=(),
            approved=_skip_snap,
            outbound=_skip_snap,
        )

        # WQ-067 — Pre-routing admissibility gate.
        # Evaluates before signal resolution and routing. Covers all turn classes.
        # Gate is unconditional — runs on every route() invocation.
        _pre_route_verdict = self._admissibility_gate.evaluate_pre_routing(
            self.app_state
        )
        self.app_state.last_admissibility_result = _pre_route_verdict
        if not _pre_route_verdict.admissible:
            self._record_event(
                "router.admissibility_blocked",
                stage="pre_routing",
                reason=_pre_route_verdict.reason,
            )
            # WQ-070 — Neutralize inadmissible influence on block.
            for _cv in self._closure_guard.neutralize_influence_on_block(
                self.app_state, "admissibility_gate_pre_routing"
            ):
                self._record_event(
                    "router.closure_violation",
                    property=_cv.property,
                    reason=_cv.reason,
                    zeroed=_cv.zeroed,
                )
            # WQ-148 — Emit denial artifact before return.
            _admissibility_class = (
                "unresolved"
                if _pre_route_verdict.reason.startswith("evaluation_failure")
                else "inadmissible"
            )
            self._emit_denial_record(
                bind_site="pre_routing",
                admissibility=_admissibility_class,
                reason=_pre_route_verdict.reason,
            )
            return RouteResult(
                mode="command",
                response_text=self._format_blocked("", "admissibility_gate"),
                payload={
                    "status": "blocked",
                    "blocked_stage": "admissibility_gate_pre_routing",
                    "reason": _pre_route_verdict.reason,
                    "token_issued": False,
                    "execution_path_entered": False,
                },
            )

        # WQ-UNI-3543 — Classify every inbound governed input before routing.
        # Applies DataClassification (default INTERNAL) and creates lineage record.
        try:
            _classification_result = _classify_governed_input(
                raw_input,
                source="user_submission",
                classified_by="host_router",
            )
            self.app_state.classification_state = _classification_result.to_dict()
        except Exception as exc:
            logger.warning("host_router: classification gate failed: %s", exc)
            self.app_state.classification_state = None

        stripped, observed_first_token, command_token, args_text, boundary_mode = (
            self._resolve_multiline_boundary(raw_input)
        )

        # --- Conversation paths: events record normally (not command-admissible). ---
        if not stripped:
            self._record_event(
                "router.input_received",
                raw_input_length=len(raw_input),
                first_token=observed_first_token,
            )
            result = self._route_conversation(raw_input)
            self._finalize_route_state(
                input_type="empty",
                first_token="",
                command_name="",
                command_category="conversation",
                mode=result.mode,
                target_slug="",
                validation_status="not_applicable",
                execution_status=result.payload.get("status", "conversation"),
                blocked_stage=result.payload.get("blocked_stage", ""),
                host_probe_results=result.payload.get("host_probe_results", {}),
            )
            self._record_event(
                "router.command_completed",
                command="",
                status=result.payload.get("status", "conversation"),
                duration_ms=int((time.time() - started) * 1000),
            )
            return result

        if not command_token:
            self._record_event(
                "router.input_received",
                raw_input_length=len(raw_input),
                first_token=observed_first_token,
            )
            result = self._route_conversation(raw_input)
            self._finalize_route_state(
                input_type="conversation",
                first_token=observed_first_token,
                command_name="",
                command_category="conversation",
                mode=result.mode,
                target_slug="",
                validation_status="not_command",
                execution_status=result.payload.get("status", "conversation"),
                blocked_stage=result.payload.get("blocked_stage", ""),
                host_probe_results=result.payload.get("host_probe_results", {}),
            )
            self._record_event(
                "router.command_completed",
                command="",
                status=result.payload.get("status", "conversation"),
                duration_ms=int((time.time() - started) * 1000),
            )
            return result

        # --- Command path: defer events until admissibility is known. ---
        # Section 6A — Non-realizable inadmissible state invariant.
        # Events (router.input_received, router.command_detected) are deferred
        # past _route_command(). If the result is inadmissible (invalid_command
        # or schema_missing_or_unusable), the events are never recorded,
        # preserving zero observable change on all pre-execution surfaces.

        # Execution lock — command_router.md section 11.
        # Lock is held for the entire duration of _route_command().
        # Any attempt to invoke _route_conversation() while locked is a
        # protocol violation and will return status: blocked.
        self.app_state.command_mode_active = True
        try:
            result = self._route_command(
                raw_input=raw_input,
                stripped=stripped,
                first_token=command_token,
                args_text=args_text,
            )
            # Post-execution mode assertion — command_router.md section 11.
            # _route_command() must always produce mode="command".
            # If it does not, surface this as an explicit execution lock violation
            # rather than silently allowing a non-command result to propagate.
            if result.mode != "command":
                _observed_mode = result.mode  # capture before reassignment
                result = RouteResult(
                    mode="command",
                    response_text=self._format_blocked(
                        command_token, "execution_lock_violation"
                    ),
                    payload={
                        "command": command_token,
                        "status": "blocked",
                        "reason": "execution_lock_violation",
                        "blocked_stage": "execution_lock",
                    },
                )
                self._finalize_route_state(
                    input_type="command",
                    first_token=command_token,
                    command_name=command_token,
                    command_category="unknown",
                    mode="command",
                    target_slug="",
                    validation_status="lock_violation",
                    execution_status="blocked",
                    blocked_stage="execution_lock",
                    host_probe_results={},
                )
                self._record_event(
                    "router.execution_lock_violation",
                    command=command_token,
                    observed_mode=_observed_mode,
                )
        finally:
            self.app_state.command_mode_active = False

        # Section 6A — INVARIANT: non-realizable inadmissible state.
        # If the command was inadmissible, return immediately.
        # No events are recorded, no route state is finalized.
        if self._is_inadmissible_result(result):
            return result

        # Admissible command — record deferred events normally.
        self._record_event(
            "router.input_received",
            raw_input_length=len(raw_input),
            first_token=observed_first_token,
        )
        self._record_event(
            "router.command_detected",
            token=command_token,
            classification_result=boundary_mode,
        )
        self._record_event(
            "router.command_completed",
            command=command_token,
            status=result.payload.get("status", "unknown"),
            duration_ms=int((time.time() - started) * 1000),
        )
        return result

    def _route_conversation(self, raw_input: str) -> RouteResult:
        # Execution lock guard — command_router.md section 11.
        # Conversation routing must never be invoked while command execution is active.
        # If this guard fires, it means a code path inside _route_command() attempted
        # to re-enter conversation routing — a protocol violation.
        if self.app_state.command_mode_active:
            self._record_event(
                "router.execution_lock_violation",
                reason="conversation_routing_attempted_during_command_execution",
            )
            return RouteResult(
                mode="command",
                response_text=self._format_blocked("", "execution_lock_violation"),
                payload={
                    "status": "blocked",
                    "reason": "execution_lock_violation — conversation routing attempted during command execution",
                    "blocked_stage": "execution_lock",
                },
            )

        from .conversation_mediator import (
            ConversationMediator,
            TURN_CLASS_COMMAND_FOLLOWUP,
            TURN_CLASS_SYSTEM_QUERY,
            TURN_CLASS_GENERAL,
        )
        from ..providers.policy import get_policy, resolve_provider

        mediator = ConversationMediator()
        mediation_ctx = mediator.mediate(
            raw_input,
            runtime_health_state=self.runtime_health_state,
            host_environment=(
                dict(self.host_environment) if self.host_environment else {}
            ),
        )

        # Resolve selection policy for this turn class.
        # policy is inspectable in mediation_summary — never hidden.
        # Read deployment_default_provider (set by 5c in handle_user_turn) so
        # policy resolution uses the original deployment intent, not the
        # already-resolved runtime_model_host.
        policy = get_policy(mediation_ctx.turn_class)
        deployment_default = str(
            (self.runtime_health_state or {}).get("deployment_default_provider")
            or (self.runtime_health_state or {}).get("runtime_model_host")
            or ""
        ).strip()
        resolved_provider = resolve_provider(
            mediation_ctx.turn_class, deployment_default
        )

        # Capability gate — enforce provider capability boundaries before dispatch.
        # Skips when:
        #   - required_capabilities is empty (no requirement declared for this turn class)
        #   - resolved_provider is "host_unspecified" (documented fallback, not a failure)
        # Fires when a real provider is resolved but lacks a declared required capability.
        _cap_gate_result = None
        if policy.required_capabilities and resolved_provider != "host_unspecified":
            from ..providers.capability_gate import check_all_capabilities

            _cap_gate_result = check_all_capabilities(
                resolved_provider, policy.required_capabilities
            )
            if not _cap_gate_result.allowed:
                self._record_event(
                    "router.provider_capability_gate_blocked",
                    turn_class=mediation_ctx.turn_class,
                    provider=resolved_provider,
                    reason=_cap_gate_result.reason,
                )
                return RouteResult(
                    mode="conversation",
                    response_text=self._format_blocked("", "provider_capability_gate"),
                    payload={
                        "status": "blocked",
                        "reason": _cap_gate_result.reason,
                        "blocked_stage": "provider_capability_gate",
                    },
                )

        mediation_summary: JSONDict = {
            "mediated": True,
            "turn_class": mediation_ctx.turn_class,
            "agent_activation_resolved": mediation_ctx.agent_activation_resolved,
            "active_agent": mediation_ctx.active_agent,
            "persona_constraints": mediation_ctx.persona_constraints,
            # Selection policy — explicit and inspectable
            "model_required": policy.model_required,
            "preferred_provider": policy.preferred_provider,  # None = defer to default
            "resolved_provider": resolved_provider,
            # Capability gate result — None when skipped, GatingResult when evaluated
            "capability_gate": (
                {"allowed": _cap_gate_result.allowed, "tier": _cap_gate_result.tier}
                if _cap_gate_result
                else {"allowed": True, "tier": "skipped"}
            ),
        }

        # WQ-018: surface capability_gate result in runtime_health_state for /runtime and /debug.
        self.runtime_health_state["provider_capability_gate"] = (
            {
                "allowed": _cap_gate_result.allowed,
                "tier": _cap_gate_result.tier,
                "reason": (
                    _cap_gate_result.reason if not _cap_gate_result.allowed else ""
                ),
            }
            if _cap_gate_result
            else {"allowed": True, "tier": "skipped", "reason": ""}
        )

        # WQ-018: surface capability_gate result in runtime_health_state for /runtime and /debug.
        self.runtime_health_state["provider_capability_gate"] = (
            {
                "allowed": _cap_gate_result.allowed,
                "tier": _cap_gate_result.tier,
                "reason": (
                    _cap_gate_result.reason if not _cap_gate_result.allowed else ""
                ),
            }
            if _cap_gate_result
            else {"allowed": True, "tier": "skipped", "reason": ""}
        )

        # WQ-078 Task 3 — Provider gate unevaluated warning.
        # Fire once per session when the gate is still not_yet_evaluated.
        _gate_tier = (
            self.runtime_health_state.get("provider_capability_gate") or {}
        ).get("tier", "")
        if _gate_tier == "not_yet_evaluated" and not self._provider_gate_warning_fired:
            self._record_event("router.provider_gate_unevaluated_warning")
            self._provider_gate_warning_fired = True

        # WQ-057: store last resolved provider for /debug surfacing.
        self._last_resolved_provider = resolved_provider

        # Decision policy — explicit routing based on turn_class.
        # Each class routes to a named path. Paths may produce similar output
        # today but are structurally distinct for future differentiation.
        if mediation_ctx.turn_class == TURN_CLASS_COMMAND_FOLLOWUP:
            return self._handle_command_followup(
                raw_input, mediation_summary, resolved_provider
            )

        if mediation_ctx.turn_class == TURN_CLASS_SYSTEM_QUERY:
            return self._handle_system_query(
                raw_input, mediation_summary, resolved_provider
            )

        # TURN_CLASS_GENERAL — default path.
        return self._handle_general_conversation(
            raw_input, mediation_summary, resolved_provider
        )

    def _handle_command_followup(
        self, raw_input: str, mediation_summary: JSONDict, resolved_provider: str = ""
    ) -> RouteResult:
        """
        Handle a turn that follows a recently completed command.

        Policy (4c): inject bounded context from the last executed command
        before forwarding to the conversation handler, so follow-up questions
        are answered with reference to actual command output rather than
        model inference.

        Injection rules:
        - Context is bounded to one command lookback only.
        - Only inject last_successful_command and its resolved state.
        - No multi-turn memory. No cross-command bleed.
        - If no prior command state is available, pass through cleanly.
        """
        context_block = self._build_command_followup_context()

        mediation_summary["command_followup_context_injected"] = bool(context_block)

        if self.conversation_handler is None and not self.host_registry:
            # WQ-053: return safe fallback — do not return context.
            return RouteResult(
                mode="conversation",
                response_text="I'm here. What's on your mind?",
                payload={"status": "no_handler", **mediation_summary},
            )
        payload = {"system_context": context_block or "", "user_input": raw_input}

        # WQ-067 — Commit boundary admissibility gate.
        # Evaluates before _dispatch(). No signal_ctx for this turn class.
        _commit_verdict = self._admissibility_gate.evaluate_commit_boundary(
            turn_class=mediation_summary.get("turn_class", ""),
            resolved_provider=resolved_provider,
            app_state=self.app_state,
        )
        self.app_state.last_admissibility_result = _commit_verdict
        if not _commit_verdict.admissible:
            self._record_event(
                "router.admissibility_blocked",
                stage="commit_boundary",
                turn_class=mediation_summary.get("turn_class", ""),
                reason=_commit_verdict.reason,
            )
            # WQ-070 — Neutralize inadmissible influence on block.
            for _cv in self._closure_guard.neutralize_influence_on_block(
                self.app_state, "admissibility_gate_commit_boundary"
            ):
                self._record_event(
                    "router.closure_violation",
                    property=_cv.property,
                    reason=_cv.reason,
                    zeroed=_cv.zeroed,
                )
            # WQ-148 — Emit denial artifact before return.
            _admissibility_class = (
                "unresolved"
                if _commit_verdict.reason.startswith("evaluation_failure")
                else "inadmissible"
            )
            self._emit_denial_record(
                bind_site="commit_boundary_command_followup",
                admissibility=_admissibility_class,
                reason=_commit_verdict.reason,
            )
            return RouteResult(
                mode="conversation",
                response_text=self._format_blocked("", "admissibility_gate"),
                payload={
                    "status": "blocked",
                    "blocked_stage": "admissibility_gate_commit_boundary",
                    "reason": _commit_verdict.reason,
                    "token_issued": False,
                    "execution_path_entered": False,
                },
            )

        # WQ-234 — Rule evaluation trace events (one per rule + aggregated decision).
        # Uses last_state_packet as the step candidate; missing fields yield None.
        _step = type("Step", (), {**(self.last_state_packet or {}), **mediation_summary})()
        try:
            _evaluated, _passed, _failed = self._emit_rule_evaluation_events(
                _step, self.app_state.turn_number
            )
        except Exception:  # non-blocking
            _evaluated, _passed, _failed = [], [], []

        # WQ-UNI-161 — Enforcement gate evaluation after rule evaluation.
        # Must execute before attestation issuance and before dispatch_cleared.
        if _failed:
            _enforcement_block = self._apply_enforcement_gate(
                failed_rule_ids=_failed,
                turn_number=self.app_state.turn_number,
                mediation_summary=mediation_summary,
            )
            if _enforcement_block is not None:
                return _enforcement_block

        # WQ-069 — Issue attestation proof before setting dispatch clearance.
        self.app_state.attestation_sequence_counter += 1
        self.app_state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class=mediation_summary.get("turn_class", ""),
            resolved_provider=resolved_provider,
            admissibility_reason=_commit_verdict.reason,
            dispatch_sequence=self.app_state.attestation_sequence_counter,
        )
        # WQ-068 — Set one-shot dispatch clearance after commit boundary gate passes.
        self.app_state.dispatch_cleared = True
        response_text = self._dispatch(payload, resolved_provider)
        # WQ-070 — Post-execution closure validation.
        for _cv in self._closure_guard.validate_post_execution(self.app_state):
            self._record_event(
                "router.closure_violation",
                property=_cv.property,
                reason=_cv.reason,
                zeroed=_cv.zeroed,
            )
        if not response_text:
            return RouteResult(
                mode="conversation",
                response_text="I'm here. What's on your mind?",
                payload={"status": "no_handler", **mediation_summary},
            )
        return RouteResult(
            mode="conversation",
            response_text=response_text,
            payload={"status": "conversation", **mediation_summary},
        )

    def _build_command_followup_context(self) -> str:
        """
        Build a bounded context block for the most recently executed command.

        Draws from runtime_health_state and last_state_packet.
        Returns empty string if no prior command has executed this session —
        never fabricates context.

        Bounded to one command lookback. Does not walk history.
        """
        health = self.runtime_health_state or {}
        _UNRESOLVED = {"", "none", "host_unspecified", "default", "unspecified"}

        last_cmd = str(health.get("last_successful_command") or "").strip()
        if not last_cmd or last_cmd in _UNRESOLVED:
            return ""

        fields: list[str] = [f"last_command: {last_cmd}"]

        last_status = str(health.get("last_successful_status") or "").strip()
        if last_status and last_status not in _UNRESOLVED:
            fields.append(f"last_status: {last_status}")

        # Pull execution and packaging readiness from state packet if available.
        state_packet = self.last_state_packet or {}
        exec_readiness = str(
            state_packet.get("execution_readiness")
            or health.get("execution_readiness")
            or ""
        ).strip()
        if exec_readiness and exec_readiness not in _UNRESOLVED:
            fields.append(f"execution_readiness: {exec_readiness}")

        pkg_readiness = str(
            state_packet.get("packaging_readiness")
            or health.get("packaging_readiness")
            or ""
        ).strip()
        if pkg_readiness and pkg_readiness not in _UNRESOLVED:
            fields.append(f"packaging_readiness: {pkg_readiness}")

        # Include ingress surface for turn-grounding.
        surface = str(health.get("ingress_surface") or "").strip()
        if surface and surface not in _UNRESOLVED:
            fields.append(f"ingress_surface: {surface}")

        return (
            "[INNERLIGHT COMMAND CONTEXT]\n"
            + "\n".join(fields)
            + "\n[/INNERLIGHT COMMAND CONTEXT]"
        )

    def _handle_system_query(
        self, raw_input: str, mediation_summary: JSONDict, resolved_provider: str = ""
    ) -> RouteResult:
        """
        Handle a turn asking about InnerLight OS state or behavior.

        Policy (4b): inject live runtime state context before the conversation
        handler so answers about host identity, surface, adapter, and runtime
        state draw from actual system state rather than model inference.

        Injection rules:
        - Only inject state that is resolved and non-placeholder.
        - If no meaningful state is available, pass through without a fake block.
        - The context block is clearly labelled so it is inspectable.
        - The conversation handler receives the enriched input, not raw_input.
        """
        context_block = self._build_system_query_context()

        mediation_summary["system_query_context_injected"] = bool(context_block)

        if self.conversation_handler is None and not self.host_registry:
            # WQ-053: return safe fallback — do not return context.
            return RouteResult(
                mode="conversation",
                response_text="I'm here. What's on your mind?",
                payload={"status": "no_handler", **mediation_summary},
            )
        payload = {"system_context": context_block or "", "user_input": raw_input}

        # WQ-067 — Commit boundary admissibility gate.
        # Evaluates before _dispatch(). No signal_ctx for this turn class.
        _commit_verdict = self._admissibility_gate.evaluate_commit_boundary(
            turn_class=mediation_summary.get("turn_class", ""),
            resolved_provider=resolved_provider,
            app_state=self.app_state,
        )
        self.app_state.last_admissibility_result = _commit_verdict
        if not _commit_verdict.admissible:
            self._record_event(
                "router.admissibility_blocked",
                stage="commit_boundary",
                turn_class=mediation_summary.get("turn_class", ""),
                reason=_commit_verdict.reason,
            )
            # WQ-070 — Neutralize inadmissible influence on block.
            for _cv in self._closure_guard.neutralize_influence_on_block(
                self.app_state, "admissibility_gate_commit_boundary"
            ):
                self._record_event(
                    "router.closure_violation",
                    property=_cv.property,
                    reason=_cv.reason,
                    zeroed=_cv.zeroed,
                )
            # WQ-148 — Emit denial artifact before return.
            _admissibility_class = (
                "unresolved"
                if _commit_verdict.reason.startswith("evaluation_failure")
                else "inadmissible"
            )
            self._emit_denial_record(
                bind_site="commit_boundary_system_query",
                admissibility=_admissibility_class,
                reason=_commit_verdict.reason,
            )
            return RouteResult(
                mode="conversation",
                response_text=self._format_blocked("", "admissibility_gate"),
                payload={
                    "status": "blocked",
                    "blocked_stage": "admissibility_gate_commit_boundary",
                    "reason": _commit_verdict.reason,
                    "token_issued": False,
                    "execution_path_entered": False,
                },
            )

        # WQ-234 — Rule evaluation trace events (one per rule + aggregated decision).
        _step = type("Step", (), {**(self.last_state_packet or {}), **mediation_summary})()
        try:
            _evaluated, _passed, _failed = self._emit_rule_evaluation_events(
                _step, self.app_state.turn_number
            )
        except Exception:  # non-blocking
            _evaluated, _passed, _failed = [], [], []

        # WQ-UNI-161 — Enforcement gate evaluation after rule evaluation.
        if _failed:
            _enforcement_block = self._apply_enforcement_gate(
                failed_rule_ids=_failed,
                turn_number=self.app_state.turn_number,
                mediation_summary=mediation_summary,
            )
            if _enforcement_block is not None:
                return _enforcement_block

        # WQ-069 — Issue attestation proof before setting dispatch clearance.
        self.app_state.attestation_sequence_counter += 1
        self.app_state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class=mediation_summary.get("turn_class", ""),
            resolved_provider=resolved_provider,
            admissibility_reason=_commit_verdict.reason,
            dispatch_sequence=self.app_state.attestation_sequence_counter,
        )
        # WQ-068 — Set one-shot dispatch clearance after commit boundary gate passes.
        self.app_state.dispatch_cleared = True
        response_text = self._dispatch(payload, resolved_provider)
        # WQ-070 — Post-execution closure validation.
        for _cv in self._closure_guard.validate_post_execution(self.app_state):
            self._record_event(
                "router.closure_violation",
                property=_cv.property,
                reason=_cv.reason,
                zeroed=_cv.zeroed,
            )
        if not response_text:
            return RouteResult(
                mode="conversation",
                response_text="I'm here. What's on your mind?",
                payload={"status": "no_handler", **mediation_summary},
            )
        return RouteResult(
            mode="conversation",
            response_text=response_text,
            payload={"status": "conversation", **mediation_summary},
        )

    def _build_system_query_context(self) -> str:
        """
        Build an OS-state context block for injection into system_query turns.

        Assembles only resolved, non-placeholder runtime state fields.
        Returns an empty string if no meaningful state is available —
        never fabricates context.

        The block is prefixed with [INNERLIGHT OS CONTEXT] so downstream
        handlers and future debugging can identify it clearly.
        """
        health = self.runtime_health_state or {}
        _UNRESOLVED = {"", "none", "host_unspecified", "default", "unspecified"}

        fields: list[str] = []

        def _add(label: str, key: str) -> None:
            value = str(health.get(key) or "").strip()
            if value and value not in _UNRESOLVED:
                fields.append(f"{label}: {value}")

        _add("model_host", "runtime_model_host")
        _add("adapter", "runtime_adapter")
        _add("ingress_surface", "ingress_surface")
        _add("build", "runtime_build")
        _add("fingerprint", "runtime_fingerprint")
        _add("execution_readiness", "execution_readiness")
        _add("packaging_readiness", "packaging_readiness")
        _add("last_successful_command", "last_successful_command")

        if not fields:
            return ""

        return (
            "[INNERLIGHT OS CONTEXT]\n"
            + "\n".join(fields)
            + "\n[/INNERLIGHT OS CONTEXT]"
        )

    # ------------------------------------------------------------------
    # WQ-076 — `ask` confirmation resolution
    # ------------------------------------------------------------------

    def _resolve_ask_confirmation(
        self, raw_input: str, pending: PendingConfirmation
    ) -> RouteResult | None:
        """Resolve a pending `ask` confirmation based on user input.

        Called at the top of route() when pending_confirmation is set.

        Returns:
            RouteResult if the confirmation was resolved (allow/deny/expired).
            None if the input is not a confirmation response — normal routing
            continues (but the pending confirmation remains, aging toward expiry).
        """
        stripped = raw_input.strip().lower()

        # Check turn-window expiry (fail-closed).
        turns_elapsed = self.app_state.turn_number - pending.requested_at_turn
        if turns_elapsed > self.ASK_CONFIRMATION_TURN_WINDOW:
            self.app_state.pending_confirmation = None
            self._record_event(
                "router.ask_confirmation_expired",
                command=pending.tool_name,
                turns_elapsed=turns_elapsed,
                window=self.ASK_CONFIRMATION_TURN_WINDOW,
            )
            return RouteResult(
                mode="command",
                response_text=(
                    f"⚠️ Confirmation for `{pending.tool_name}` expired "
                    f"(no response within {self.ASK_CONFIRMATION_TURN_WINDOW} turns). "
                    "Action was not executed (fail-closed)."
                ),
                payload={
                    "command": pending.tool_name,
                    "status": "blocked",
                    "blocked_stage": "ask_confirmation_expired",
                    "reason": "turn_window_expired",
                },
            )

        # Explicit approval.
        if stripped in ("yes", "y", "confirm", "allow", "approve"):
            self.app_state.pending_confirmation = None
            self._record_event(
                "router.ask_confirmation_approved",
                command=pending.tool_name,
                turn=self.app_state.turn_number,
            )
            # Re-route the original input through normal command dispatch,
            # but bypass the permission gate this time (user confirmed).
            return self._dispatch_confirmed_command(pending)

        # Explicit denial.
        if stripped in ("no", "n", "cancel", "deny", "reject"):
            self.app_state.pending_confirmation = None
            self._record_event(
                "router.ask_confirmation_denied",
                command=pending.tool_name,
                turn=self.app_state.turn_number,
            )
            return RouteResult(
                mode="command",
                response_text=(f"❌ `{pending.tool_name}` was cancelled by user."),
                payload={
                    "command": pending.tool_name,
                    "status": "blocked",
                    "blocked_stage": "ask_confirmation_denied",
                    "reason": "user_denied",
                },
            )

        # Input is not a confirmation response — let normal routing proceed.
        # Pending confirmation ages but remains active.
        return None

    def _dispatch_confirmed_command(self, pending: PendingConfirmation) -> RouteResult:
        """Re-dispatch a confirmed command through the normal command path.

        Overrides the permission gate to "allow" (user already confirmed).
        All other gates (skill gate, admissibility, attestation) still apply.
        """
        # Temporarily override permission_check to return allow for this command.
        _original_check = self.permission_check

        def _confirmed_allow(tool_name: str) -> PermissionDecision:
            if tool_name == pending.tool_name:
                return PermissionDecision(
                    decision="allow",
                    reason="user_confirmed_ask",
                    tool_name=tool_name,
                )
            return _original_check(tool_name)

        self.permission_check = _confirmed_allow  # type: ignore[assignment]
        try:
            result = self._route_command(pending.raw_input)
        finally:
            self.permission_check = _original_check  # type: ignore[assignment]
        return result

    def _check_context_pressure(self) -> dict:
        """WQ-074 — Check context pressure and trigger extraction if threshold exceeded.

        Fires when turn_number >= CONTEXT_PRESSURE_TURN_THRESHOLD AND at least
        CONTEXT_PRESSURE_DEBOUNCE turns have elapsed since the last extraction.

        Uses the same extraction path as handle_session_end (WQ-073) / /remember:
        _pc_write_fact via handle_session_end(). Idempotent via was_session_extracted
        guard in handle_session_end.

        Fail safe: all exceptions suppressed. Never degrades runtime responsiveness.

        Returns:
            dict with keys: triggered (bool), turn_number (int), reason (str).
        """
        try:
            tn = self.app_state.turn_number
            last = self.app_state.last_extraction_turn

            # Not enough total turns yet.
            if tn < self.CONTEXT_PRESSURE_TURN_THRESHOLD:
                return {
                    "triggered": False,
                    "turn_number": tn,
                    "reason": "below_threshold",
                }

            # Debounce: too soon since last extraction.
            if (tn - last) < self.CONTEXT_PRESSURE_DEBOUNCE:
                return {"triggered": False, "turn_number": tn, "reason": "debounce"}

            # Threshold crossed. Trigger extraction.
            # No facts passed — extraction checkpoint marks the session so
            # handle_session_end can make an informed decision at termination.
            # The extraction call uses the same WQ-073 path which is idempotent.
            from src.protocols.runtime.entry import runtime_entrypoint_wired as _ep

            result = _ep.handle_session_end(
                facts=None,
                session_id=self.app_state.runtime_run_id,
            )

            self.app_state.last_extraction_turn = tn
            self._record_event(
                "router.context_pressure_extraction",
                turn_number=tn,
                extraction_result=result,
            )
            return {
                "triggered": True,
                "turn_number": tn,
                "reason": "pressure_threshold",
                "extraction_result": result,
            }
        except Exception:
            return {
                "triggered": False,
                "turn_number": self.app_state.turn_number,
                "reason": "fail_safe",
            }

    def _handle_general_conversation(
        self, raw_input: str, mediation_summary: JSONDict, resolved_provider: str = ""
    ) -> RouteResult:
        """
        Handle a general conversation turn.
        No OS-state trigger matched. Standard forwarding path.

        Identity injection (core behavior):
        Prepends the context identity context block loaded from
        context/identity/ at init so the conversation handler receives
        Orin Blade's full identity grounding on every general turn.

        Memory injection (recall layer):
        After identity, prepends a memory context block summarising the
        most recent landmark events so the model is aware of prior
        meaningful state shifts across sessions.
        """
        enriched_input = raw_input

        # Build persistent context block — Tier 4 injection (WQ-046).
        # read_facts() enforces the v1 cap (10 facts) via persistent_context module.
        # Tier 4 injects BEFORE the Tier 2 event window — persistent truth anchors first.
        # Only fires on TURN_CLASS_GENERAL (same restriction as Tier 2).
        # Authority: context/schemas/memory_tier_definitions.md — Tier 4 definition.
        persistent_facts = _pc_read_facts(max_n=10)
        if persistent_facts:
            pc_lines = ["[INNERLIGHT PERSISTENT CONTEXT]"]
            for fact in persistent_facts:
                pc_lines.append(f"- {fact.strip()}")
            pc_lines.append("[/INNERLIGHT PERSISTENT CONTEXT]")
            persistent_context_block = "\n".join(pc_lines)
        else:
            persistent_context_block = ""

        # Build memory context block via governed Tier 2 path (WQ-020).
        # bounded_query() enforces the Tier 2 injection cap (20 events) through
        # memory_access, per context/schemas/memory_tier_definitions.md.
        memory_events = _mem_bounded_query()
        if memory_events:
            memory_lines = ["[INNERLIGHT MEMORY CONTEXT]"]
            for event in memory_events:
                what = str(event.get("what") or "").strip()
                when = str(event.get("when") or "").strip()
                why = str(event.get("why") or "").strip()
                if what:
                    memory_lines.append(f"- [{when}] {what} — {why}")
            memory_lines.append("[/INNERLIGHT MEMORY CONTEXT]")
            memory_block = "\n".join(memory_lines)
        else:
            memory_block = ""

        # WQ-047 — Run signal processing pipeline before model generation.
        # SignalContext determines dominant signal, archetype, and response type.
        # prior_signal enables cross-turn persistence scoring.
        signal_ctx = self._signal_engine.process(
            raw_input, prior_signal=self.app_state.prior_signal
        )

        # WQ-067 — Commit boundary admissibility gate.
        # Evaluates after signal resolution and before any forward-affecting
        # state mutation (prior_signal, active_experiment, last_continuation_verdict)
        # or _dispatch() call. Gate is unconditional on this turn class.
        _commit_verdict = self._admissibility_gate.evaluate_commit_boundary(
            turn_class=mediation_summary.get("turn_class", ""),
            resolved_provider=resolved_provider,
            app_state=self.app_state,
            signal_ctx=signal_ctx,
        )
        self.app_state.last_admissibility_result = _commit_verdict
        if not _commit_verdict.admissible:
            self._record_event(
                "router.admissibility_blocked",
                stage="commit_boundary",
                turn_class=mediation_summary.get("turn_class", ""),
                reason=_commit_verdict.reason,
            )
            # WQ-070 — Neutralize inadmissible influence on block.
            for _cv in self._closure_guard.neutralize_influence_on_block(
                self.app_state, "admissibility_gate_commit_boundary"
            ):
                self._record_event(
                    "router.closure_violation",
                    property=_cv.property,
                    reason=_cv.reason,
                    zeroed=_cv.zeroed,
                )
            # WQ-148 — Emit denial artifact before return.
            _admissibility_class = (
                "unresolved"
                if _commit_verdict.reason.startswith("evaluation_failure")
                else "inadmissible"
            )
            self._emit_denial_record(
                bind_site="commit_boundary_general_conversation",
                admissibility=_admissibility_class,
                reason=_commit_verdict.reason,
            )
            return RouteResult(
                mode="conversation",
                response_text=self._format_blocked("", "admissibility_gate"),
                payload={
                    "status": "blocked",
                    "blocked_stage": "admissibility_gate_commit_boundary",
                    "reason": _commit_verdict.reason,
                    "token_issued": False,
                    "execution_path_entered": False,
                },
            )

        # WQ-234 — Rule evaluation trace events (one per rule + aggregated decision).
        _step = type("Step", (), {**(self.last_state_packet or {}), **mediation_summary})()
        try:
            _evaluated, _passed, _failed_rules = self._emit_rule_evaluation_events(
                _step, self.app_state.turn_number
            )
        except Exception:  # non-blocking
            _evaluated, _passed, _failed_rules = [], [], []

        # Update cross-turn state: store dominant signal for next turn.
        # WQ-070 — Validate state transition before forward-affecting mutation.
        if signal_ctx.dominant_signal:
            _st_violation = self._closure_guard.validate_state_transition(
                self.app_state, "prior_signal"
            )
            if _st_violation is None:
                self.app_state.prior_signal = signal_ctx.dominant_signal
            else:
                self._record_event(
                    "router.closure_violation",
                    property=_st_violation.property,
                    reason=_st_violation.reason,
                    zeroed=_st_violation.zeroed,
                )

        # WQ-055 — Discrete continuation validation checkpoint.
        # If an experiment is active, validate whether it should continue.
        # Triggered by user return (this turn) while experiment is in progress.
        # Does not run continuously. Does not modify the signal pipeline.
        # WQ-070 — Validate temporal composition before continuation checkpoint.
        continuation_verdict = None
        if self.app_state.active_experiment is not None:
            _tc_violation = self._closure_guard.validate_temporal_composition(
                self.app_state, "continuation_checkpoint"
            )
            if _tc_violation is not None:
                self._record_event(
                    "router.closure_violation",
                    property=_tc_violation.property,
                    reason=_tc_violation.reason,
                    zeroed=_tc_violation.zeroed,
                )
            continuation_verdict = self._continuation_validator.validate(
                signal_ctx, self.app_state.active_experiment
            )
            # WQ-057 — Persist verdict so the execution enforcement gate
            # in _route_command() can read it on subsequent command turns.
            # WQ-070 — Validate state transition before forward-affecting mutation.
            _st_violation = self._closure_guard.validate_state_transition(
                self.app_state, "last_continuation_verdict"
            )
            if _st_violation is None:
                self.app_state.last_continuation_verdict = continuation_verdict
            else:
                self._record_event(
                    "router.closure_violation",
                    property=_st_violation.property,
                    reason=_st_violation.reason,
                    zeroed=_st_violation.zeroed,
                )
            if continuation_verdict.action == "terminate_and_recompute":
                # Clear the experiment — signal loop will re-establish.
                # WQ-070 — Validate state transition before forward-affecting mutation.
                _st_violation = self._closure_guard.validate_state_transition(
                    self.app_state, "active_experiment"
                )
                if _st_violation is None:
                    self.app_state.active_experiment = None
                else:
                    self._record_event(
                        "router.closure_violation",
                        property=_st_violation.property,
                        reason=_st_violation.reason,
                        zeroed=_st_violation.zeroed,
                    )
            else:
                # Experiment continues — increment turn count.
                # WQ-070 — Validate state transition before forward-affecting mutation.
                exp = self.app_state.active_experiment
                _st_violation = self._closure_guard.validate_state_transition(
                    self.app_state, "active_experiment"
                )
                if _st_violation is None:
                    self.app_state.active_experiment = _ExperimentRecord(
                        originating_signal=exp.originating_signal,
                        originating_archetype=exp.originating_archetype,
                        experiment_summary=exp.experiment_summary,
                        turn_count=exp.turn_count + 1,
                    )
                else:
                    self._record_event(
                        "router.closure_violation",
                        property=_st_violation.property,
                        reason=_st_violation.reason,
                        zeroed=_st_violation.zeroed,
                    )

        # WQ-055 — Experiment initiation.
        # When a resolve response is produced with a dominant signal and no
        # experiment is currently active, record the experiment start.
        # This enables continuation validation on subsequent turns.
        # WQ-070 — Validate temporal composition before experiment initiation.
        if (
            self.app_state.active_experiment is None
            and signal_ctx.response_type == "resolve"
            and signal_ctx.dominant_signal
        ):
            _tc_violation = self._closure_guard.validate_temporal_composition(
                self.app_state, "experiment_initiation"
            )
            if _tc_violation is not None:
                self._record_event(
                    "router.closure_violation",
                    property=_tc_violation.property,
                    reason=_tc_violation.reason,
                    zeroed=_tc_violation.zeroed,
                )
            # WQ-070 — Validate state transitions before forward-affecting mutations.
            _st_violation = self._closure_guard.validate_state_transition(
                self.app_state, "active_experiment"
            )
            if _st_violation is None:
                self.app_state.active_experiment = _ExperimentRecord(
                    originating_signal=signal_ctx.dominant_signal,
                    originating_archetype=signal_ctx.archetype,
                    turn_count=0,
                )
            else:
                self._record_event(
                    "router.closure_violation",
                    property=_st_violation.property,
                    reason=_st_violation.reason,
                    zeroed=_st_violation.zeroed,
                )
            # WQ-057 — New experiment means the signal loop has re-established
            # valid state. Clear any stale termination verdict so the
            # enforcement gate in _route_command() allows execution again.
            # WQ-070 — Validate state transition before forward-affecting mutation.
            _st_violation = self._closure_guard.validate_state_transition(
                self.app_state, "last_continuation_verdict"
            )
            if _st_violation is None:
                self.app_state.last_continuation_verdict = None
            else:
                self._record_event(
                    "router.closure_violation",
                    property=_st_violation.property,
                    reason=_st_violation.reason,
                    zeroed=_st_violation.zeroed,
                )

        # Build signal context injection block (WQ-047).
        # Internal scores and candidate lists are never forwarded.
        # WQ-054 — response_type behavioral instructions.
        # Each response_type carries explicit shaping so the host model
        # does not default to generic assistant scaffolding.
        _RESPONSE_TYPE_INSTRUCTIONS: dict[str, str] = {
            "clarify": (
                "- instruction: ask one focused question. do not scaffold. "
                "do not offer multiple options. one question only."
            ),
            "reflect": (
                "- instruction: mirror back what the user said. name the signal. "
                "stay short. do not ask clarifying questions unless the input "
                "is genuinely ambiguous."
            ),
            "resolve": (
                "- instruction: give a direct answer or direction. no hedging. "
                "no options unless genuinely equivalent. do not ask clarifying "
                "questions unless the input is genuinely ambiguous."
            ),
        }

        # WQ-055/WQ-056 — continuation context lines for signal block.
        # When continue: single status line (backward compatible).
        # When terminate_and_recompute: invalidation context + gating instruction.
        _continuation_lines = ""
        if continuation_verdict is not None:
            if continuation_verdict.action == "continue":
                _continuation_lines = "- continuation_action: continue"
            else:
                # WQ-056 — Internal response gating on invalid continuation.
                # Determine invalidation reason category for the host model.
                #
                # Precedence rule (explicit):
                #   friction > drift-with-new-signal > ambiguous
                #
                # If both friction_detected and drift_detected are true,
                # friction/boundary handling takes precedence over redirecting
                # to a new experiment. Boundary first, always.
                #
                # "drift" only applies when a new dominant signal actually
                # replaced the old one. If no signal resolved at all, that
                # is "ambiguous" — not drift.
                if continuation_verdict.friction_detected:
                    _inv_reason = "friction"
                    _inv_instruction = (
                        "- gating_instruction: the prior path is invalidated by "
                        "a boundary signal. honor the boundary first. do not "
                        "redirect to a new experiment. do not reframe. the "
                        "person said enough — hold that."
                    )
                elif continuation_verdict.drift_detected and signal_ctx.dominant_signal:
                    _inv_reason = "drift"
                    _inv_instruction = (
                        "- gating_instruction: the prior path is no longer "
                        "valid. a new signal is dominant. orient to the current "
                        "signal — do not bridge back to the old experiment. "
                        "name what changed. respond from the new signal."
                    )
                else:
                    _inv_reason = "ambiguous"
                    _inv_instruction = (
                        "- gating_instruction: the prior path cannot be "
                        "confirmed. signal is unclear. re-enter the signal "
                        "loop. do not continue the prior experiment. name "
                        "what is present now."
                    )
                _continuation_lines = (
                    f"- continuation_action: terminate_and_recompute\n"
                    f"- continuation_invalidated: true\n"
                    f"- invalidation_reason: {_inv_reason}\n"
                    f"- response_boundary: do_not_continue_prior_experiment\n"
                    f"{_inv_instruction}"
                )

        if signal_ctx.dominant_signal:
            rt = signal_ctx.response_type
            rt_instruction = _RESPONSE_TYPE_INSTRUCTIONS.get(rt, "")
            cont_part = f"\n{_continuation_lines}" if _continuation_lines else ""
            signal_context_block = (
                "[INNERLIGHT SIGNAL CONTEXT]\n"
                f"- dominant_signal: {signal_ctx.dominant_signal}\n"
                f"- archetype: {signal_ctx.archetype}\n"
                f"- response_type: {rt}\n"
                f"{rt_instruction}"
                f"{cont_part}\n"
                "[/INNERLIGHT SIGNAL CONTEXT]"
            )
        elif signal_ctx.clarification_needed:
            rt_instruction = _RESPONSE_TYPE_INSTRUCTIONS["clarify"]
            cont_part = f"\n{_continuation_lines}" if _continuation_lines else ""
            signal_context_block = (
                "[INNERLIGHT SIGNAL CONTEXT]\n"
                "- dominant_signal: unresolved\n"
                "- response_type: clarify\n"
                f"{rt_instruction}"
                f"{cont_part}\n"
                "[/INNERLIGHT SIGNAL CONTEXT]"
            )
        else:
            signal_context_block = ""

        # WQ-055/WQ-056 — Add continuation checkpoint result to mediation summary
        # for observability via /debug. Only present when checkpoint ran.
        if continuation_verdict is not None:
            checkpoint_entry: dict[str, object] = {
                "action": continuation_verdict.action,
                "signal_valid": continuation_verdict.signal_valid,
                "aligned": continuation_verdict.aligned,
                "drift_detected": continuation_verdict.drift_detected,
                "friction_detected": continuation_verdict.friction_detected,
            }
            # WQ-056 — include invalidation reason when gating is active.
            if continuation_verdict.action == "terminate_and_recompute":
                if continuation_verdict.friction_detected:
                    checkpoint_entry["invalidation_reason"] = "friction"
                elif continuation_verdict.drift_detected and signal_ctx.dominant_signal:
                    checkpoint_entry["invalidation_reason"] = "drift"
                else:
                    checkpoint_entry["invalidation_reason"] = "ambiguous"
                checkpoint_entry["gating_active"] = True
            mediation_summary["continuation_checkpoint"] = checkpoint_entry
        if self.app_state.active_experiment is not None:
            exp = self.app_state.active_experiment
            mediation_summary["active_experiment"] = {
                "originating_signal": exp.originating_signal,
                "originating_archetype": exp.originating_archetype,
                "turn_count": exp.turn_count,
            }

        # Injection order (WQ-047): identity → persistent context → signal context → event window
        # These are runtime instruction material — they go in the system channel, NOT user text.
        system_parts = [
            p
            for p in [
                self._identity_context,
                persistent_context_block,
                signal_context_block,
                memory_block,
            ]
            if p
        ]
        system_context = "\n".join(system_parts) if system_parts else ""

        if self.conversation_handler is None and not self.host_registry:
            # WQ-053: conversation_handler is not connected — return a safe
            # fallback instead of the assembled context. Returning
            # context here leaks all internal context blocks
            # ([INNERLIGHT IDENTITY CONTEXT], [INNERLIGHT SIGNAL CONTEXT],
            # [INNERLIGHT MEMORY CONTEXT]) directly to the caller as if they
            # were the model's reply. The fallback is intentionally generic
            # so no internal state is visible on the product surface.
            return RouteResult(
                mode="conversation",
                response_text="I'm here. What's on your mind?",
                payload={"status": "no_handler", **mediation_summary},
            )
        payload = {"system_context": system_context, "user_input": raw_input}

        # WQ-UNI-161 — Enforcement gate evaluation after rule evaluation.
        # Must execute before attestation issuance and before dispatch_cleared.
        if _failed_rules:
            _enforcement_block = self._apply_enforcement_gate(
                failed_rule_ids=_failed_rules,
                turn_number=self.app_state.turn_number,
                mediation_summary=mediation_summary,
            )
            if _enforcement_block is not None:
                return _enforcement_block

        # WQ-069 — Issue attestation proof before setting dispatch clearance.
        self.app_state.attestation_sequence_counter += 1
        self.app_state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class=mediation_summary.get("turn_class", ""),
            resolved_provider=resolved_provider,
            admissibility_reason=_commit_verdict.reason,
            dispatch_sequence=self.app_state.attestation_sequence_counter,
        )
        # WQ-068 — Set one-shot dispatch clearance after commit boundary gate passes.
        self.app_state.dispatch_cleared = True
        response_text = self._dispatch(payload, resolved_provider)
        # WQ-070 — Post-execution closure validation.
        for _cv in self._closure_guard.validate_post_execution(self.app_state):
            self._record_event(
                "router.closure_violation",
                property=_cv.property,
                reason=_cv.reason,
                zeroed=_cv.zeroed,
            )
        # WQ-074 — Context-pressure extraction trigger.
        # Fires after dispatch (post-execution, pre-return) so extraction
        # evaluates the full context including the current turn's response.
        # Non-blocking: fail-safe internally, result logged for /debug.
        _pressure_result = self._check_context_pressure()
        if _pressure_result.get("triggered"):
            mediation_summary["context_pressure_extraction"] = _pressure_result

        if not response_text:
            return RouteResult(
                mode="conversation",
                response_text="I'm here. What's on your mind?",
                payload={"status": "no_handler", **mediation_summary},
            )
        return RouteResult(
            mode="conversation",
            response_text=response_text,
            payload={"status": "conversation", **mediation_summary},
        )

    def _resolve_host_environment(self) -> JSONDict:
        state = self.runtime_health_state or {}
        prior_probe = state.get("host_probe_results") or {}
        self.host_environment = resolve_host_environment(
            self.runtime_root,
            prior_probe=prior_probe if isinstance(prior_probe, dict) else None,
        )
        return dict(self.host_environment)

    def _emit_denial_record(
        self,
        *,
        bind_site: str,
        admissibility: str,
        reason: str,
    ) -> DenialRecord:
        """
        WQ-148 — Emit a DenialRecord at every blocked bind transition.

        Must be called before returning on any path where admissibility resolves
        to inadmissible or unresolved. Stores the record on app_state and returns
        it for the caller to include in the event log.

        Invariants: token_issued=False, execution_path_entered=False are structural
        constants of this type — they are never overridden.

        Args:
            bind_site:     Which execution path is being blocked.
            admissibility: Outcome classification: "inadmissible" | "unresolved"
            reason:        Forwarded from AdmissibilityResult.reason or block reason.
        """
        record = DenialRecord(
            bind_site=bind_site,
            admissibility=admissibility,
            reason=reason,
            token_issued=False,
            execution_path_entered=False,
        )
        self.app_state.last_denial_record = record
        self._record_event(
            "router.denial_record_emitted",
            bind_site=bind_site,
            admissibility=admissibility,
            reason=reason,
            token_issued=False,
            execution_path_entered=False,
        )
        return record

    def _emit_rule_evaluation_events(
        self,
        step: Any,
        turn_number: int,
    ) -> tuple[list[str], list[str], list[str]]:
        """
        WQ-234 — Emit one RULE_EVALUATION event per GOV-Rule and one aggregated
        RULE_DECISION event.

        Returns (rule_ids_evaluated, rule_ids_passed, rule_ids_failed).
        All emissions are non-blocking (try/except swalloed).
        """
        evaluated: list[str] = []
        passed: list[str] = []
        failed: list[str] = []

        for rule_id, rule in GAP_TAXONOMY_RULES.items():
            result = evaluate_rule(rule, step)
            rule_passed = result  # True = pass (no gap), False = fail (gap detected)
            evaluated.append(rule_id)
            if rule_passed:
                passed.append(rule_id)
            else:
                failed.append(rule_id)

            _verdict = "pass" if rule_passed else "block"
            _cause = GATE_REJECTION if not rule_passed else None

            try:
                self._trace_emitter.emit(
                    event_type=RULE_EVALUATION,
                    actor="gate",
                    input_state={
                        "rule_id": rule_id,
                        "rule_name": rule.rule_name,
                        "condition": {
                            "field": rule.condition.field,
                            "operator": rule.condition.operator,
                            "value": rule.condition.value,
                        },
                        "candidate_value": getattr(step, rule.condition.field, None),
                    },
                    output_state={
                        "result": "pass" if rule_passed else "fail",
                        "reason": rule.definition,
                    },
                    verdict=_verdict,
                    cause=_cause,
                    turn_number=turn_number,
                )
            except Exception:  # non-blocking
                pass

        # Emit aggregated RULE_DECISION event
        _decision = "ALLOW" if not failed else "BLOCK"
        _decision_verdict = "pass" if not failed else "block"
        _decision_cause = GATE_REJECTION if failed else None

        try:
            self._trace_emitter.emit(
                event_type=RULE_DECISION,
                actor="gate",
                input_state={
                    "rule_ids_evaluated": evaluated,
                    "rule_ids_passed": passed,
                    "rule_ids_failed": failed,
                },
                output_state={
                    "decision": _decision,
                    "rules_triggering_denial": failed,
                },
                verdict=_decision_verdict,
                cause=_decision_cause,
                turn_number=turn_number,
            )
        except Exception:  # non-blocking
            pass

        return evaluated, passed, failed

    def _apply_enforcement_gate(
        self,
        failed_rule_ids: list[str],
        turn_number: int,
        mediation_summary: dict,
    ) -> Optional["RouteResult"]:
        """
        WQ-UNI-161 — Evaluate failed GOV-Rules through EnforcementGate.

        Called after _emit_rule_evaluation_events() returns a non-empty
        failed_rule_ids list.  For each failed rule:
          1. Look up the (control_id, resolution_type) from VIOLATION_CONTROL_MAP.
             Unmapped rule_id → treated as BLOCKED_HARD (fail-closed).
          2. Check ExceptionRegistry for an active exception on this violation.
          3. Call EnforcementGate.evaluate().
          4. If the decision is BLOCKED_HARD, BLOCKED_WITH_PATH, or
             BLOCKED_EXCEPTION:
             - Emit a GATE_EVALUATION trace event (non-blocking, swallowed).
             - Write a ControlViolationRecord with blocked=True (if writer available).
             - Record a router event.
             - Return a blocked RouteResult immediately (first blocking violation wins).
          5. ALLOWED and EXCEPTION_ACTIVE states permit dispatch to proceed.
             Return None to signal no block.

        Parameters
        ----------
        failed_rule_ids:
            List of rule IDs that failed evaluation (from _emit_rule_evaluation_events).
        turn_number:
            Current turn number from app_state.
        mediation_summary:
            The mediation_summary dict for this route() call (used in payload).

        Returns
        -------
        RouteResult
            A blocked RouteResult if any violation halts dispatch.
        None
            If all violations are ALLOWED or EXCEPTION_ACTIVE — proceed normally.
        """
        _BLOCKING_STATES = frozenset({
            EnforcementState.BLOCKED_HARD,
            EnforcementState.BLOCKED_WITH_PATH,
            EnforcementState.BLOCKED_EXCEPTION,
        })

        current_time = datetime.now(timezone.utc).isoformat()

        for rule_id in failed_rule_ids:
            # Step 1: Resolve control mapping — fail-closed on missing rule.
            try:
                entry = get_mapping(rule_id)
                control_id = entry.control_id
                resolution_type = entry.resolution_type
            except UnmappedRuleError as _map_err:
                # Fail-closed: unmapped rule treated as BLOCKED_HARD.
                # Log and block immediately without calling the gate.
                logger.warning(
                    "WQ-UNI-161: unmapped rule_id '%s' — blocking (fail-closed). %s",
                    rule_id,
                    str(_map_err),
                )
                self._record_event(
                    "router.enforcement_gate_blocked",
                    rule_id=rule_id,
                    reason="unmapped_rule_fail_closed",
                    enforcement_state="blocked_hard",
                )
                return RouteResult(
                    mode="conversation",
                    response_text=self._format_blocked(
                        "", "enforcement_gate_unmapped_rule"
                    ),
                    payload={
                        "status": "blocked",
                        "blocked_stage": "enforcement_gate",
                        "rule_id": rule_id,
                        "reason": "unmapped_rule_fail_closed",
                        "enforcement_state": "blocked_hard",
                        "token_issued": False,
                        "execution_path_entered": False,
                        **mediation_summary,
                    },
                )

            # Step 2: Check for an active exception.
            violation_id = f"violation-{rule_id}-turn{turn_number}"
            active_exc = self._exception_registry.get_active_exception(
                violation_id=violation_id,
                current_time=current_time,
            )

            # WQ-UNI-163 — Build unblocking conditions from templates.
            # Safe defaults ensure placeholders are traceable when context is absent.
            _violation_context: dict[str, str] = {
                "system_id": str(
                    (self.last_state_packet or {}).get("system_id", "unknown")
                ),
                "actor_id": str(
                    (self.last_state_packet or {}).get("actor_id", "unknown")
                ),
                "algorithm_id": str(
                    (self.last_state_packet or {}).get("algorithm_id", "unknown")
                ),
                "required_role": str(
                    (self.last_state_packet or {}).get("required_role", "unknown")
                ),
            }
            _unblocking_conditions = _build_unblocking_conditions(
                templates=entry.unblocking_condition_templates,
                violation_context=_violation_context,
                violation_id=violation_id,
            )

            # Step 3: Capture consistent snapshot before gate evaluation.
            # WQ-UNI-515: Freeze all gate inputs at a single bind-time point.
            _snapshot = self._snapshotter.capture(
                route_turn=turn_number,
                violation_id=violation_id,
                control_id=control_id,
                resolution_type=resolution_type,
                unblocking_conditions=_unblocking_conditions,
                active_exception=(active_exc is not None),
                trace_id=str(
                    (self.last_state_packet or {}).get("trace_id", f"trace-turn{turn_number}")
                ),
                source="gov_rule",
            )
            # Log snapshot to ImmutableEventLog when available.
            if self._event_log is not None:
                try:
                    from ..compliance.invariant.binding_snapshot import compute_snapshot_hash
                    _hash = compute_snapshot_hash(_snapshot)
                    self._event_log.append_event(
                        trace_id=_snapshot.trace_id,
                        turn_number=turn_number,
                        sequence=1,
                        event_type=EventType.enforcement_snapshot_captured.value,
                        region=(
                            _snapshot.condition_context.region
                            if _snapshot.condition_context is not None
                            and hasattr(_snapshot.condition_context, "region")
                            else ""
                        ),
                        jurisdiction=(
                            _snapshot.condition_context.jurisdiction
                            if _snapshot.condition_context is not None
                            and hasattr(_snapshot.condition_context, "jurisdiction")
                            else ""
                        ),
                        ai_system_id="host-router",
                        payload={
                            "snapshot_id": _snapshot.snapshot_id,
                            "snapshot_hash": _hash,
                            "source": _snapshot.source,
                            "route_turn": _snapshot.route_turn,
                            "violation_id": _snapshot.violation_id,
                            "control_id": _snapshot.control_id,
                        },
                    )
                except Exception:
                    pass  # Non-blocking — snapshot logging failure must not break enforcement

            # Step 4: Evaluate through the enforcement gate.
            try:
                decision = self._enforcement_gate.evaluate(
                    violation_id=violation_id,
                    control_id=control_id,
                    resolution_type=resolution_type,
                    unblocking_conditions=_unblocking_conditions,
                    active_exception=(active_exc is not None),
                )
            except Exception as _gate_err:
                # Unexpected gate error — fail-closed.
                logger.error(
                    "WQ-UNI-161: EnforcementGate.evaluate() raised unexpectedly "
                    "for rule '%s' / control '%s': %s",
                    rule_id,
                    control_id,
                    str(_gate_err),
                )
                self._record_event(
                    "router.enforcement_gate_error",
                    rule_id=rule_id,
                    control_id=control_id,
                    error=str(_gate_err),
                )
                return RouteResult(
                    mode="conversation",
                    response_text=self._format_blocked(
                        "", "enforcement_gate_error"
                    ),
                    payload={
                        "status": "blocked",
                        "blocked_stage": "enforcement_gate",
                        "rule_id": rule_id,
                        "control_id": control_id,
                        "reason": "enforcement_gate_error_fail_closed",
                        "enforcement_state": "blocked_hard",
                        "token_issued": False,
                        "execution_path_entered": False,
                        **mediation_summary,
                    },
                )

            # Step 4: Blocking states halt dispatch (or log shadow decision).
            if decision.enforcement_state in _BLOCKING_STATES:
                # WQ-UNI-167 — Shadow mode intercept.
                # In SHADOW mode: log what would have been blocked, do NOT block.
                if ShadowModeConfig.current_mode() == ShadowMode.SHADOW:
                    try:
                        _shadow_record = build_shadow_record(
                            violation_id=violation_id,
                            control_id=control_id,
                            would_have_been=decision.enforcement_state,
                            tier=decision.tier,
                            resolution_type=resolution_type,
                            unblocking_conditions=decision.unblocking_conditions,
                            temporal_context=decision.temporal_context,
                        )
                        get_shadow_store().record(_shadow_record)
                    except Exception:  # non-blocking shadow logging failure
                        pass

                    # Write ControlViolationRecord with blocked=False (not blocked
                    # in shadow mode, but violation was detected).
                    if self._violation_writer is not None:
                        try:
                            _vr = ControlViolationRecord(
                                control_id=control_id,
                                rule_id=rule_id,
                                actor_id=str(
                                    (self.last_state_packet or {}).get("actor_id", "unknown")
                                ),
                                violation_type=decision.enforcement_state.value,
                                detected_at=current_time,
                                blocked=False,  # shadow mode — not actually blocked
                                # WQ-UNI-161 fix: supply required ownership fields
                                consequence_owner=(
                                    (self.last_state_packet or {}).get("consequence_owner")
                                    or "engineering"
                                ),
                                accountable_role=(
                                    (self.last_state_packet or {}).get("accountable_role")
                                    or "architect"
                                ),
                                ownership_basis=(
                                    (self.last_state_packet or {}).get("ownership_basis")
                                    or f"enforcement_gate:{rule_id}:{violation_id}"
                                ),
                            )
                            self._violation_writer.write(
                                violation=_vr,
                                trace_id=str(
                                    (self.last_state_packet or {}).get(
                                        "trace_id", f"trace-turn{turn_number}"
                                    )
                                ),
                                turn_number=turn_number,
                                sequence=1,
                            )
                        except Exception:  # non-blocking write failure
                            pass

                    self._record_event(
                        "router.enforcement_gate_shadow",
                        rule_id=rule_id,
                        control_id=control_id,
                        enforcement_state=decision.enforcement_state.value,
                        decision_id=decision.decision_id,
                        tier=decision.tier.value,
                        shadow_mode=True,
                    )
                    # Allow dispatch to proceed — do NOT return a blocked result.
                    continue

                # ENFORCE mode — existing blocking logic below.

                # 4a: Emit GATE_EVALUATION trace event (non-blocking).
                try:
                    self._trace_emitter.emit(
                        event_type=GATE_EVALUATION,
                        actor="enforcement_gate",
                        input_state={
                            "rule_id": rule_id,
                            "control_id": control_id,
                            "resolution_type": resolution_type.value,
                            "active_exception": (active_exc is not None),
                        },
                        output_state={
                            "enforcement_state": decision.enforcement_state.value,
                            "decision_id": decision.decision_id,
                            "tier": decision.tier.value,
                            "exception_eligible": decision.exception_eligible,
                        },
                        verdict="block",
                        cause=GATE_REJECTION,
                        turn_number=turn_number,
                    )
                except Exception:  # non-blocking
                    pass

                # 4b: Write ControlViolationRecord with blocked=True (if writer available).
                if self._violation_writer is not None:
                    try:
                        _vr = ControlViolationRecord(
                            control_id=control_id,
                            rule_id=rule_id,
                            actor_id=str(
                                (self.last_state_packet or {}).get("actor_id", "unknown")
                            ),
                            violation_type=decision.enforcement_state.value,
                            detected_at=current_time,
                            blocked=True,
                            # WQ-UNI-161 fix: supply required ownership fields
                            consequence_owner=(
                                (self.last_state_packet or {}).get("consequence_owner")
                                or "engineering"
                            ),
                            accountable_role=(
                                (self.last_state_packet or {}).get("accountable_role")
                                or "architect"
                            ),
                            ownership_basis=(
                                (self.last_state_packet or {}).get("ownership_basis")
                                or f"enforcement_gate:{rule_id}:{violation_id}"
                            ),
                        )
                        self._violation_writer.write(
                            violation=_vr,
                            trace_id=str(
                                (self.last_state_packet or {}).get(
                                    "trace_id", f"trace-turn{turn_number}"
                                )
                            ),
                            turn_number=turn_number,
                            sequence=1,
                        )
                    except Exception:  # non-blocking write failure
                        pass

                # 4c: Record router event for /debug observability.
                self._record_event(
                    "router.enforcement_gate_blocked",
                    rule_id=rule_id,
                    control_id=control_id,
                    enforcement_state=decision.enforcement_state.value,
                    decision_id=decision.decision_id,
                    tier=decision.tier.value,
                )

                # WQ-UNI-2963: emit dispatch_blocked event to ImmutableEventLog
                if self._event_log is not None:
                    try:
                        self._event_log.append_event(
                            trace_id=f"dispatch-{decision.violation_id}",
                            turn_number=turn_number,
                            sequence=0,
                            event_type=EventType.dispatch_blocked.value,
                            region=(
                                condition_context.region
                                if condition_context is not None and condition_context.region
                                else ""
                            ),
                            jurisdiction=(
                                condition_context.jurisdiction
                                if condition_context is not None and condition_context.jurisdiction
                                else ""
                            ),
                            ai_system_id="host-router",
                            payload={
                                "decision_id": decision.decision_id,
                                "violation_id": decision.violation_id,
                                "control_id": decision.control_id,
                                "rule_id": rule_id,
                                "enforcement_state": decision.enforcement_state.value,
                                "tier": decision.tier.value,
                            },
                        )
                    except Exception:
                        pass  # non-blocking — logging failure must not break dispatch

                # 4d: Return blocked RouteResult — do NOT set dispatch_cleared.
                return RouteResult(
                    mode="conversation",
                    response_text=self._format_blocked(
                        "", "enforcement_gate"
                    ),
                    payload={
                        "status": "blocked",
                        "blocked_stage": "enforcement_gate",
                        "rule_id": rule_id,
                        "control_id": control_id,
                        "enforcement_state": decision.enforcement_state.value,
                        "decision_id": decision.decision_id,
                        "tier": decision.tier.value,
                        "token_issued": False,
                        "execution_path_entered": False,
                        **mediation_summary,
                    },
                )

            # Step 5: ALLOWED or EXCEPTION_ACTIVE — continue to next rule.
            # (all rules must pass; loop only reaches here for non-blocking states)

        # No blocking decision reached — permit dispatch.
        return None

    def _apply_compliance_enforcement(
        self,
        compliance_violations: list,  # list[ControlViolationRecord]
        turn_number: int,
        mediation_summary: dict,
        condition_context: Optional["ConditionContext"] = None,
    ) -> "Optional[RouteResult]":
        """
        WQ-UNI-169 — Evaluate compliance engine violations through EnforcementGate.

        Called after compliance checks produce ControlViolationRecord entries,
        before dispatch_cleared is set. For each ControlViolationRecord:
          1. Look up the (control_id, resolution_type) from COMPLIANCE_VIOLATION_MAP.
             Unmapped violation_type → treated as BLOCKED_HARD (fail-closed).
          2. Check ExceptionRegistry for an active exception on this violation.
          3. Call EnforcementGate.evaluate().
          4. If the decision is BLOCKED_HARD, BLOCKED_WITH_PATH, or
             BLOCKED_EXCEPTION:
             - Write a ControlViolationRecord with blocked=True (if writer available).
             - Record a router event.
             - Return a blocked RouteResult immediately (first blocking violation wins).
          5. ALLOWED and EXCEPTION_ACTIVE states permit dispatch to proceed.
             Return None to signal no block.

        This method intentionally mirrors _apply_enforcement_gate() in structure.
        The existing GOV-Rule enforcement path is unaffected — this method
        operates only on compliance violation_type strings, not GOV-Rule IDs.

        Parameters
        ----------
        compliance_violations:
            List of ControlViolationRecord objects written by compliance engines
            during this route() call (source="runtime.compliance", blocked=False).
        turn_number:
            Current turn number from app_state.
        mediation_summary:
            The mediation_summary dict for this route() call (used in payload).

        Returns
        -------
        RouteResult
            A blocked RouteResult if any compliance violation halts dispatch.
        None
            If all compliance violations are ALLOWED or EXCEPTION_ACTIVE.
        """
        _BLOCKING_STATES = frozenset({
            EnforcementState.BLOCKED_HARD,
            EnforcementState.BLOCKED_WITH_PATH,
            EnforcementState.BLOCKED_EXCEPTION,
        })

        current_time = datetime.now(timezone.utc).isoformat()

        for violation in compliance_violations:
            violation_type = violation.violation_type

            # Step 1: Resolve compliance mapping — fail-closed on missing type.
            try:
                entry = get_compliance_mapping(violation_type)
                control_id = entry.control_id
                resolution_type = entry.resolution_type
            except UnmappedViolationTypeError as _map_err:
                # Fail-closed: unmapped violation_type treated as BLOCKED_HARD.
                logger.warning(
                    "WQ-UNI-169: unmapped compliance violation_type '%s' — "
                    "blocking (fail-closed). %s",
                    violation_type,
                    str(_map_err),
                )
                self._record_event(
                    "router.compliance_enforcement_blocked",
                    violation_type=violation_type,
                    reason="unmapped_violation_type_fail_closed",
                    enforcement_state="blocked_hard",
                )
                return RouteResult(
                    mode="conversation",
                    response_text=self._format_blocked(
                        "", "compliance_enforcement_unmapped_type"
                    ),
                    payload={
                        "status": "blocked",
                        "blocked_stage": "compliance_enforcement_gate",
                        "violation_type": violation_type,
                        "reason": "unmapped_violation_type_fail_closed",
                        "enforcement_state": "blocked_hard",
                        "token_issued": False,
                        "execution_path_entered": False,
                        **mediation_summary,
                    },
                )

            # Step 2: Check for an active exception.
            violation_id = (
                f"compliance-violation-{violation_type}-turn{turn_number}"
            )
            active_exc = self._exception_registry.get_active_exception(
                violation_id=violation_id,
                current_time=current_time,
            )

            # Step 3: Capture consistent snapshot before gate evaluation.
            # WQ-UNI-515: Freeze all gate inputs at a single bind-time point.
            _snapshot = self._snapshotter.capture(
                route_turn=turn_number,
                violation_id=violation_id,
                control_id=control_id,
                resolution_type=resolution_type,
                unblocking_conditions=[],
                active_exception=(active_exc is not None),
                condition_context=condition_context,
                compliance_violations=compliance_violations,
                trace_id=(
                    condition_context.trace_id
                    if condition_context is not None and condition_context.trace_id is not None
                    else f"compliance-turn{turn_number}"
                ),
                source="compliance",
            )
            # Log snapshot to ImmutableEventLog when available.
            if self._event_log is not None:
                try:
                    from ..compliance.invariant.binding_snapshot import compute_snapshot_hash
                    _hash = compute_snapshot_hash(_snapshot)
                    self._event_log.append_event(
                        trace_id=_snapshot.trace_id,
                        turn_number=turn_number,
                        sequence=1,
                        event_type=EventType.enforcement_snapshot_captured.value,
                        region=(
                            _snapshot.condition_context.region
                            if _snapshot.condition_context is not None
                            and hasattr(_snapshot.condition_context, "region")
                            else ""
                        ),
                        jurisdiction=(
                            _snapshot.condition_context.jurisdiction
                            if _snapshot.condition_context is not None
                            and hasattr(_snapshot.condition_context, "jurisdiction")
                            else ""
                        ),
                        ai_system_id="host-router",
                        payload={
                            "snapshot_id": _snapshot.snapshot_id,
                            "snapshot_hash": _hash,
                            "source": _snapshot.source,
                            "route_turn": _snapshot.route_turn,
                            "violation_id": _snapshot.violation_id,
                            "control_id": _snapshot.control_id,
                        },
                    )
                except Exception:
                    pass  # Non-blocking — snapshot logging failure must not break enforcement

            # Step 4: Evaluate through the enforcement gate.
            # Compliance violations carry no unblocking condition templates —
            # the gate derives blocking state purely from control tier and
            # resolution type.
            try:
                decision = self._enforcement_gate.evaluate(
                    violation_id=violation_id,
                    control_id=control_id,
                    resolution_type=resolution_type,
                    unblocking_conditions=[],
                    active_exception=(active_exc is not None),
                )
            except Exception as _gate_err:
                # Unexpected gate error — fail-closed.
                logger.error(
                    "WQ-UNI-169: EnforcementGate.evaluate() raised unexpectedly "
                    "for compliance violation_type '%s' / control '%s': %s",
                    violation_type,
                    control_id,
                    str(_gate_err),
                )
                self._record_event(
                    "router.compliance_enforcement_error",
                    violation_type=violation_type,
                    control_id=control_id,
                    error=str(_gate_err),
                )
                return RouteResult(
                    mode="conversation",
                    response_text=self._format_blocked(
                        "", "compliance_enforcement_gate_error"
                    ),
                    payload={
                        "status": "blocked",
                        "blocked_stage": "compliance_enforcement_gate",
                        "violation_type": violation_type,
                        "control_id": control_id,
                        "reason": "compliance_enforcement_gate_error_fail_closed",
                        "enforcement_state": "blocked_hard",
                        "token_issued": False,
                        "execution_path_entered": False,
                        **mediation_summary,
                    },
                )

            # Step 4: Blocking states halt dispatch.
            if decision.enforcement_state in _BLOCKING_STATES:
                # 4a: Write ControlViolationRecord with blocked=True.
                if self._violation_writer is not None:
                    try:
                        _vr = ControlViolationRecord(
                            control_id=control_id,
                            rule_id=violation.rule_id,
                            actor_id=violation.actor_id,
                            violation_type=violation_type,
                            detected_at=current_time,
                            blocked=True,
                            consequence_owner=(
                                (self.last_state_packet or {}).get("consequence_owner")
                                or "engineering"
                            ),
                            accountable_role=(
                                (self.last_state_packet or {}).get("accountable_role")
                                or "architect"
                            ),
                            ownership_basis=(
                                (self.last_state_packet or {}).get("ownership_basis")
                                or f"compliance_enforcement:{violation.rule_id}:{control_id}"
                            ),
                        )
                        self._violation_writer.write(
                            violation=_vr,
                            trace_id=str(
                                (self.last_state_packet or {}).get(
                                    "trace_id", f"trace-turn{turn_number}"
                                )
                            ),
                            turn_number=turn_number,
                            sequence=1,
                        )
                    except Exception:  # non-blocking write failure
                        pass

                # 4b: Record router event for /debug observability.
                self._record_event(
                    "router.compliance_enforcement_blocked",
                    violation_type=violation_type,
                    control_id=control_id,
                    enforcement_state=decision.enforcement_state.value,
                    decision_id=decision.decision_id,
                    tier=decision.tier.value,
                )

                # WQ-UNI-2963: emit dispatch_blocked event to ImmutableEventLog
                if self._event_log is not None:
                    try:
                        self._event_log.append_event(
                            trace_id=f"dispatch-{decision.violation_id}",
                            turn_number=turn_number,
                            sequence=0,
                            event_type=EventType.dispatch_blocked.value,
                            region=(
                                condition_context.region
                                if condition_context is not None and condition_context.region
                                else ""
                            ),
                            jurisdiction=(
                                condition_context.jurisdiction
                                if condition_context is not None and condition_context.jurisdiction
                                else ""
                            ),
                            ai_system_id="host-router",
                            payload={
                                "decision_id": decision.decision_id,
                                "violation_id": decision.violation_id,
                                "control_id": control_id,
                                "violation_type": violation_type,
                                "enforcement_state": decision.enforcement_state.value,
                                "tier": decision.tier.value,
                            },
                        )
                    except Exception:
                        pass  # non-blocking — logging failure must not break dispatch

                # 4c: Return blocked RouteResult — do NOT set dispatch_cleared.
                return RouteResult(
                    mode="conversation",
                    response_text=self._format_blocked(
                        "", "compliance_enforcement_gate"
                    ),
                    payload={
                        "status": "blocked",
                        "blocked_stage": "compliance_enforcement_gate",
                        "violation_type": violation_type,
                        "control_id": control_id,
                        "enforcement_state": decision.enforcement_state.value,
                        "decision_id": decision.decision_id,
                        "tier": decision.tier.value,
                        "token_issued": False,
                        "execution_path_entered": False,
                        **mediation_summary,
                    },
                )

            # Step 5: ALLOWED or EXCEPTION_ACTIVE — continue to next violation.

        # No blocking decision reached — permit dispatch.
        return None

    def _dispatch(self, payload: dict[str, str], resolved_provider: str) -> str:
        """
        WQ-057: dispatch structured payload to the correct generation backend.

        Resolution order:
        1. host_registry[resolved_provider] — per-turn provider match
        2. conversation_handler              — legacy single-handler fallback
        3. None                              — caller must handle (no_handler path)

        Payload contract:
            {"system_context": str, "user_input": str}

        system_context = InnerLight runtime instruction material (identity,
        persistent context, signal context, memory context, OS state, command
        followup).  This MUST be sent via the model's system/instruction
        channel — never in the user message.

        user_input = only the human's words.

        InnerLight runtime remains reasoning authority; only the generation
        backend changes.
        """
        # WQ-068 — Non-Bypassable Execution Choke Point.
        # This is the single execution path for all model generation.
        # dispatch_cleared is a one-shot token set exclusively by the commit
        # boundary gate pass path. Any call that reaches here without gate
        # clearance is structurally inadmissible — fail closed immediately.
        if not self.app_state.dispatch_cleared:
            _choke_reason = "dispatch_cleared not set — commit boundary gate not cleared for this invocation"
            self._record_event(
                "router.dispatch_choke_blocked",
                reason=_choke_reason,
            )
            # WQ-148 — Emit denial artifact before return.
            self._emit_denial_record(
                bind_site="dispatch_choke",
                admissibility="inadmissible",
                reason=_choke_reason,
            )
            return ""  # sentinel — callers use no_handler fallback
        self.app_state.dispatch_cleared = False  # consume one-shot clearance

        # WQ-069 — Attestation validation.
        # Validates pending_attestation before any handler invocation.
        # Fail closed: any structural or semantic failure blocks dispatch.
        _attestation = self.app_state.pending_attestation
        if _attestation is None:
            _attest_reason = (
                "pending_attestation is None — no attestation issued for this dispatch"
            )
            self._record_event(
                "router.dispatch_attestation_blocked",
                reason=_attest_reason,
            )
            # WQ-148 — Emit denial artifact before return.
            self._emit_denial_record(
                bind_site="dispatch_attestation",
                admissibility="unresolved",
                reason=_attest_reason,
            )
            return ""
        _BLOCK_REASONS = (
            "authority_violation",
            "pipeline_bypass",
            "evaluation_failure",
        )
        _struct_ok = (
            bool(_attestation.attester)
            and bool(_attestation.turn_class)
            and bool(_attestation.resolved_provider)
            and bool(_attestation.admissibility_reason)
            and isinstance(_attestation.dispatch_sequence, int)
            and _attestation.dispatch_sequence > 0
        )
        if not _struct_ok:
            _struct_reason = "attestation failed structural validation — missing or empty required field"
            self._record_event(
                "router.dispatch_attestation_blocked",
                reason=_struct_reason,
            )
            self.app_state.pending_attestation = None
            # WQ-148 — Emit denial artifact before return.
            self._emit_denial_record(
                bind_site="dispatch_attestation",
                admissibility="unresolved",
                reason=_struct_reason,
            )
            return ""
        if _attestation.attester != "commit_boundary_gate":
            _attester_reason = f"attester mismatch — expected 'commit_boundary_gate', got '{_attestation.attester}'"
            self._record_event(
                "router.dispatch_attestation_blocked",
                reason=_attester_reason,
            )
            self.app_state.pending_attestation = None
            # WQ-148 — Emit denial artifact before return.
            self._emit_denial_record(
                bind_site="dispatch_attestation",
                admissibility="inadmissible",
                reason=_attester_reason,
            )
            return ""
        if any(_attestation.admissibility_reason.startswith(r) for r in _BLOCK_REASONS):
            _block_reason = f"admissibility_reason is a block-reason: {_attestation.admissibility_reason}"
            self._record_event(
                "router.dispatch_attestation_blocked",
                reason=_block_reason,
            )
            self.app_state.pending_attestation = None
            # WQ-148 — Emit denial artifact before return.
            self._emit_denial_record(
                bind_site="dispatch_attestation",
                admissibility="inadmissible",
                reason=_block_reason,
            )
            return ""
        if (
            _attestation.dispatch_sequence
            <= self.app_state.last_consumed_attestation_sequence
        ):
            _replay_reason = f"stale dispatch_sequence {_attestation.dispatch_sequence} — replay detected"
            self._record_event(
                "router.dispatch_attestation_blocked",
                reason=_replay_reason,
            )
            self.app_state.pending_attestation = None
            # WQ-148 — Emit denial artifact before return.
            self._emit_denial_record(
                bind_site="dispatch_attestation",
                admissibility="inadmissible",
                reason=_replay_reason,
            )
            return ""
        # Consume attestation — clear payload, update last consumed sequence.
        self.app_state.last_consumed_attestation_sequence = (
            _attestation.dispatch_sequence
        )
        self.app_state.pending_attestation = None

        if self.host_registry and resolved_provider in self.host_registry:
            return self.host_registry[resolved_provider](payload)
        if self.conversation_handler is not None:
            return self.conversation_handler(payload)
        return ""  # sentinel — callers check for None/empty and use no_handler fallback

    def _delivery_mode(self) -> str:
        host_environment = self._resolve_host_environment()
        return str(host_environment.get("delivery_mode") or "none").strip()

    def _delivery_access_confirmed(self) -> bool:
        host_environment = self._resolve_host_environment()
        return bool(host_environment.get("delivery_access_confirmed"))

    @staticmethod
    def _result_missing_inputs(result: RouteResult) -> list[str]:
        missing = result.payload.get("missing") or []
        return list(missing) if isinstance(missing, list) else []

    @staticmethod
    def _result_reason(result: RouteResult) -> str:
        return str(result.payload.get("reason") or "")

    def _update_handoff_packet(
        self,
        *,
        command_name: str,
        target_slug: str,
        execution_status: str,
        blocked_stage: str,
        host_probe_results: JSONDict,
        missing_inputs: list[str] | None = None,
        reason: str = "",
    ) -> None:
        missing_inputs = missing_inputs or []

        friction = map_friction(
            status=execution_status,
            blocked_stage=blocked_stage,
            missing_inputs=missing_inputs,
            reason=reason,
            diagnostics_available=True,
        )

        changed_fields: JSONDict = {
            "status": execution_status,
        }
        if blocked_stage:
            changed_fields["blocked_stage"] = blocked_stage
        if missing_inputs:
            changed_fields["missing_inputs"] = list(missing_inputs)
        if reason:
            changed_fields["reason"] = reason

        delivery_mode = "none"
        if isinstance(host_probe_results, dict):
            delivery_mode = str(host_probe_results.get("delivery_mode") or "none")

        self.last_handoff_packet = build_handoff_packet(
            command_name=command_name,
            target_slug=target_slug,
            execution_status=execution_status,
            blocked_stage=blocked_stage,
            friction=friction,
            active_owner=friction.get("friction_owner", ""),
            changed_fields=changed_fields,
            artifacts_state=dict(host_probe_results or {}),
            delivery_mode=delivery_mode,
        )

    @staticmethod
    def _result_status(result: RouteResult) -> str:
        return str(result.payload.get("status") or "blocked")

    @staticmethod
    def _result_blocked_stage(result: RouteResult) -> str:
        return str(result.payload.get("blocked_stage") or "")

    @staticmethod
    def _result_host_probe_results(result: RouteResult) -> JSONDict:
        payload = result.payload.get("host_probe_results") or {}
        return dict(payload) if isinstance(payload, dict) else {}

    @staticmethod
    def _result_target_slug(result: RouteResult) -> str:
        return str(result.payload.get("target_slug") or "")

    def _route_command(
        self, *, raw_input: str, stripped: str, first_token: str, args_text: str
    ) -> RouteResult:
        command_name = first_token
        validity = self._classify_command(command_name)

        # Section 6A — Event recording deferred past admissibility check.
        # router.command_validated is recorded only for admissible commands
        # (after Gate 2 and Gate 3 pass). Inadmissible paths return before
        # any _record_event() call.

        if validity == "invalid":
            # Section 6A — Non-realizable inadmissible state invariant.
            # Invalid commands produce zero observable change in routing
            # decisions, signal classification, memory tiers, or diagnostics.
            # No _finalize_route_state(), no _record_event() — only the
            # structurally isolated rejection counter is incremented.
            # State packet IS populated so /runtime and /debug reflect current turn.
            self._inadmissible_rejection_count += 1
            self.last_state_packet = asdict(
                self._build_state_packet(
                    mode="command",
                    command_name=command_name,
                    command_category="invalid",
                    validation_status="invalid_command",
                    execution_status="invalid_command",
                    blocked_stage="",
                    host_probe_results={},
                )
            )
            return RouteResult(
                mode="command",
                response_text=self._format_invalid_command(command_name),
                payload={"command": command_name, "status": "invalid_command"},
            )

        schema = self.schemas.get(command_name)
        if not schema:
            # Section 6A — Non-realizable inadmissible state invariant.
            # Schema-unbound commands are structurally equivalent to invalid
            # commands — a missing schema is not a resolvable runtime condition.
            # No _finalize_route_state(), no _record_event() — only the
            # structurally isolated rejection counter is incremented.
            # State packet IS populated so /runtime and /debug reflect current turn.
            self._inadmissible_rejection_count += 1
            self.last_state_packet = asdict(
                self._build_state_packet(
                    mode="command",
                    command_name=command_name,
                    command_category="invalid",
                    validation_status="invalid_command",
                    execution_status="invalid_command",
                    blocked_stage="",
                    host_probe_results={},
                )
            )
            return RouteResult(
                mode="command",
                response_text=self._format_invalid_command(command_name),
                payload={
                    "command": command_name,
                    "status": "invalid_command",
                    "reason": "schema_missing_or_unusable",
                },
            )

        # Argument grammar validation.
        # Commands that define no argument grammar must reject trailing args.
        # Only /profile, /client, and /advice accept freeform args_text.
        _ARGS_PERMITTED = {"/profile", "/client", "/advice", "/memory", "/remember"}
        if command_name not in _ARGS_PERMITTED and args_text.strip():
            # Section 6A — Non-realizable inadmissible state invariant.
            # Argument grammar violations are inadmissible — zero state mutation.
            self._inadmissible_rejection_count += 1
            return RouteResult(
                mode="command",
                response_text=self._format_invalid_command(command_name),
                payload={"command": command_name, "status": "invalid_command"},
            )

        ctx = CommandContext(
            raw_input=raw_input,
            stripped_input=stripped,
            command_token=first_token,
            command_name=command_name,
            args_text=args_text,
            schema=schema,
        )
        # Section 6A — Deferred event: command is now confirmed admissible
        # (passed Gate 2 registry + Gate 3 schema). Record validation event.
        self._record_event(
            "router.command_validated", command=command_name, category=validity
        )
        self._record_event(
            "router.dispatched",
            command=command_name,
            handler="client" if command_name == "/client" else "schema_bound",
            mode=validity,
        )

        # WQ-043 — global permission gate (runs before skill tool gate).
        _perm = self.permission_check(tool_name=command_name)
        self.app_state.last_permission_decision = _perm
        if _perm.decision == "deny":
            return RouteResult(
                mode="command",
                response_text=self._format_blocked(command_name, "permission_denied"),
                payload={
                    "command": command_name,
                    "status": "blocked",
                    "blocked_stage": "permission_denied",
                    "reason": _perm.reason,
                },
            )
        # WQ-076 — `ask` confirmation mechanism.
        # When permission_check() returns "ask", pause execution and surface
        # a confirmation request. Execution resumes only on explicit user
        # approval in the next turn. Fail-closed on timeout.
        if _perm.decision == "ask":
            self.app_state.pending_confirmation = PendingConfirmation(
                tool_name=command_name,
                reason=_perm.reason,
                requested_at_turn=self.app_state.turn_number,
                raw_input=raw_input,
                args_text=args_text,
            )
            self._record_event(
                "router.ask_confirmation_requested",
                command=command_name,
                reason=_perm.reason,
                turn=self.app_state.turn_number,
            )
            return RouteResult(
                mode="command",
                response_text=(
                    f"⚠️ Confirmation required for `{command_name}`.\n"
                    f"Reason: {_perm.reason}\n\n"
                    "Reply **yes** to proceed or **no** to cancel."
                ),
                payload={
                    "command": command_name,
                    "status": "awaiting_confirmation",
                    "blocked_stage": "ask_confirmation",
                    "reason": _perm.reason,
                },
            )

        # WQ-042 — skill tool gate check before dispatch.
        # Uses app_state.active_skill set via set_active_skill().
        # None (default) → gate always passes (unrestricted, backward compatible).
        _gate_reason = self._skill_dispatch_hook(
            tool_name=command_name,
            active_skill=self.app_state.active_skill,
        )
        if _gate_reason is not None:
            return RouteResult(
                mode="command",
                response_text=self._format_blocked(
                    command_name, "skill_tool_gate_blocked"
                ),
                payload={
                    "command": command_name,
                    "status": "blocked",
                    "blocked_stage": "skill_tool_gate",
                    "reason": _gate_reason,
                },
            )

        # WQ-057 — continuation admissibility gate.
        # When an active experiment has been terminated by ContinuationValidator,
        # system-executed commands are blocked until the signal loop
        # re-establishes valid state.
        # Precedence: friction > drift > ambiguous (consistent with WQ-056).
        _cv = self.app_state.last_continuation_verdict
        if _cv is not None and _cv.action == "terminate_and_recompute":
            # Determine invalidation reason: friction takes precedence over drift.
            if _cv.friction_detected:
                _inv_reason = "friction"
            elif _cv.drift_detected:
                _inv_reason = "drift"
            else:
                _inv_reason = "ambiguous"

            self._record_event(
                "router.execution_enforcement_blocked",
                command=command_name,
                invalidation_reason=_inv_reason,
                verdict_reason=_cv.reason,
            )

            return RouteResult(
                mode="command",
                response_text=self._format_blocked(
                    command_name, "invalid_continuation"
                ),
                payload={
                    "command": command_name,
                    "status": "blocked",
                    "blocked_stage": "continuation_admissibility",
                    "execution_blocked": True,
                    "block_reason": "invalid_continuation",
                    "invalidation_reason": _inv_reason,
                    "required_action": "reenter_signal_loop",
                },
            )

        # WQ-057 — log enforcement allow for observability (/debug).
        self._record_event(
            "router.execution_enforcement_allowed",
            command=command_name,
            verdict_action=_cv.action if _cv is not None else None,
            active_experiment=self.app_state.active_experiment is not None,
        )

        # Section 6B — Commitment predicate (execution-boundary proof condition).
        # Independent re-verification of admissibility at the point of commitment,
        # before model/builder invocation. Structural constraints (Section 6A)
        # reduce influence surface but do not replace execution-boundary enforcement.
        _predicate_block = self._verify_commitment_predicate(ctx)
        if _predicate_block is not None:
            return _predicate_block

        # WQ-053 — approved state snapshot: captured after both gates clear,
        # before execution begins. Records command identity and active skill
        # context at the moment the system committed to executing this command.
        _approved_snapshot = self._capture_integrity_snapshot(command_name=command_name)

        result = (
            self._execute_client(ctx)
            if command_name == "/client"
            else self._execute_schema_bound_command(ctx)
        )

        self._finalize_route_state(
            input_type="command",
            first_token=first_token,
            command_name=command_name,
            command_category=validity,
            mode="command",
            target_slug=self._result_target_slug(result),
            validation_status="valid",
            execution_status=self._result_status(result),
            blocked_stage=self._result_blocked_stage(result),
            host_probe_results=self._result_host_probe_results(result),
        )

        if self._result_status(result) == "blocked" and self._result_blocked_stage(
            result
        ):
            self._record_event(
                "router.command_blocked",
                command=command_name,
                blocked_stage=self._result_blocked_stage(result),
                reason=str(result.payload.get("reason") or "blocked"),
            )

        # WQ-053 — outbound state capture and integrity comparison.
        # Runs after finalize, before return. Stores result on app_state.
        _integrity_result = self._run_integrity_check(
            approved=_approved_snapshot,
            command_name=command_name,
            result=result,
        )
        self.app_state.last_integrity_result = _integrity_result

        if _integrity_result.status == "fail":
            self._record_event(
                "router.integrity_mismatch",
                command=command_name,
                mismatch_fields=list(_integrity_result.mismatch_fields),
            )
            # WQ-078: "enforced" behaves identically to "strict".
            if self.integrity_mode in ("strict", "enforced"):
                return RouteResult(
                    mode="command",
                    response_text=self._format_blocked(
                        command_name, "integrity_check_failed"
                    ),
                    payload={
                        "command": command_name,
                        "status": "blocked",
                        "blocked_stage": "integrity_check_failed",
                        "mismatch_fields": list(_integrity_result.mismatch_fields),
                    },
                )

        return result

    # ------------------------------------------------------------------
    # WQ-043 — Global permission gate
    # ------------------------------------------------------------------

    def permission_check(self, tool_name: str) -> PermissionDecision:
        """
        Global permission gate. Called before any tool dispatch.

        Returns a PermissionDecision with one of three states:
          allow — proceed with dispatch (current default for all commands)
          deny  — block; dispatch path returns blocked RouteResult
          ask   — (WQ-076) pause execution, surface confirmation request to
                  user. Execution resumes only on explicit user approval.
                  Fail-closed on turn-window expiry.

        Args:
            tool_name: The command/tool name being evaluated.

        Returns:
            PermissionDecision with decision, reason, and tool_name set.

        Default behavior: allow all commands. No behavioral change in
        current executions — gate is present and wired but permissive.
        Override this method or extend with policy rules to add real
        permission logic.
        """
        # Add deny/ask rules here when permission policy is defined.
        # Example: if tool_name in _DENIED_TOOLS: return PermissionDecision("deny", ...)
        # Example: if tool_name in _ASK_TOOLS: return PermissionDecision("ask", ...)
        return PermissionDecision(
            decision="allow",
            reason="default_allow — no permission policy defined",
            tool_name=tool_name,
        )

    # ------------------------------------------------------------------
    # WQ-042 — Active skill context management
    # ------------------------------------------------------------------

    def set_active_skill(self, skill: SkillMetadata | None) -> None:
        """
        Set the active skill context for per-skill tool gating.

        Call before dispatching commands on behalf of a skill.
        The gate in _skill_dispatch_hook will enforce allowed-tools
        restrictions against this skill for all subsequent dispatches
        until clear_active_skill() is called.

        Args:
            skill: SkillMetadata instance, or None to clear the context.
                   Must not load or resolve skills — callers are responsible
                   for loading via skill_loader.load_skill() before passing.
        """
        if skill is not None and not isinstance(skill, SkillMetadata):
            raise TypeError(
                f"set_active_skill requires SkillMetadata | None; got {type(skill).__name__}"
            )
        self.app_state.active_skill = skill

    def clear_active_skill(self) -> None:
        """
        Clear the active skill context, restoring unrestricted dispatch.

        Call after skill execution ends to prevent the skill's
        tool restrictions from persisting to subsequent dispatches.
        """
        self.app_state.active_skill = None

    # ------------------------------------------------------------------
    # WQ-053 — Send-time state integrity
    # ------------------------------------------------------------------

    def _capture_integrity_snapshot(
        self,
        command_name: str,
        response_text: str | None = None,
    ) -> IntegritySnapshot:
        """
        Capture an IntegritySnapshot at the current execution point.

        For the approved snapshot (pre-execution): response_text=None → response_hash=None.
        For the outbound snapshot (post-execution): response_text is provided → hashed.

        Uses SHA-256 for deterministic, process-stable hashing.
        """
        response_hash: str | None = None
        if response_text is not None:
            response_hash = hashlib.sha256(response_text.encode()).hexdigest()

        return IntegritySnapshot(
            command_name=command_name,
            active_skill_name=(
                self.app_state.active_skill.name
                if self.app_state.active_skill
                else None
            ),
            response_hash=response_hash,
        )

    def _run_integrity_check(
        self,
        approved: IntegritySnapshot,
        command_name: str,
        result: RouteResult,
    ) -> IntegrityResult:
        """
        Compare approved snapshot against outbound snapshot.

        Captures the outbound snapshot from the completed RouteResult,
        then checks command_name and active_skill_name for drift.
        response_hash is recorded on outbound but not compared (no
        approved hash exists — response is produced by execution).

        Returns IntegrityResult with status "pass" or "fail".
        """
        outbound = self._capture_integrity_snapshot(
            command_name=command_name,
            response_text=result.response_text,
        )

        mismatches: list[str] = []
        if approved.command_name != outbound.command_name:
            mismatches.append("command_name")
        if approved.active_skill_name != outbound.active_skill_name:
            mismatches.append("active_skill_name")

        return IntegrityResult(
            status="fail" if mismatches else "pass",
            mismatch_fields=tuple(mismatches),
            approved=approved,
            outbound=outbound,
        )

    # ------------------------------------------------------------------
    # WQ-042 — Per-skill allowed-tools enforcement
    #
    # Wired by WQ-042. Foundation created by WQ-052.
    #
    # Call this method before any tool is dispatched.
    # Returns None when dispatch is permitted.
    # Returns a blocking reason string when the active skill's
    # allowed-tools list does not include the requested tool.
    #
    # active_skill=None means no skill context is active → unrestricted.
    # Skill tracking (passing non-None active_skill at call sites) is
    # deferred to future work when skills gain runtime execution context.
    #
    # See: context/schemas/skill_schema.md — allowed-tools field
    #      runtime/skills/skill_loader.py — SkillMetadata.allowed_tools
    # ------------------------------------------------------------------

    def _skill_dispatch_hook(
        self,
        tool_name: str,
        active_skill: SkillMetadata | None = None,
    ) -> str | None:
        """
        Per-skill allowed-tools enforcement gate.

        Returns None when tool dispatch is permitted.
        Returns a blocking reason string when the active skill's
        allowed-tools declaration does not include tool_name.

        Args:
            tool_name:     Name of the tool being dispatched.
            active_skill:  SkillMetadata for the currently active skill,
                           or None if no skill context is active.

        Returns:
            None — dispatch permitted (no active skill, unrestricted skill,
                   or tool is in the allowed set).
            str  — blocking reason when tool is not in allowed_tools.
        """
        if active_skill is None:
            return None  # no skill context → unrestricted

        if not active_skill.tools_restricted:
            return None  # skill declared no allowed-tools → unrestricted

        if tool_name in active_skill.allowed_tools:
            return None  # tool explicitly allowed

        # Tool not in declared allowed set — block with explicit reason.
        allowed_sorted = sorted(active_skill.allowed_tools)
        return (
            f"skill_tool_gate_blocked — skill '{active_skill.name}' "
            f"does not permit tool '{tool_name}'; "
            f"allowed: {allowed_sorted}"
        )

    def _execute_schema_bound_command(self, ctx: CommandContext) -> RouteResult:
        if self.model_executor is None:
            return RouteResult(
                mode="command",
                response_text=self._format_blocked(
                    ctx.command_name, "model_executor_not_configured"
                ),
                payload={
                    "command": ctx.command_name,
                    "status": "blocked",
                    "reason": "model_executor_not_configured",
                    "blocked_stage": "execution_bridge",
                },
            )

        self.pending_state_packet = asdict(
            self._build_state_packet(
                mode="command",
                command_name=ctx.command_name,
                command_category=self._classify_command(ctx.command_name),
                validation_status="valid",
                execution_status="executing",
                blocked_stage="",
                host_probe_results={},
            )
        )

        try:
            response_text = self.model_executor(ctx)
        finally:
            self.pending_state_packet = {}

        output_contract = self._build_output_contract(ctx)
        state_packet = self._build_state_packet(
            mode="command",
            command_name=ctx.command_name,
            command_category=self._classify_command(ctx.command_name),
            validation_status="valid",
            execution_status=self._extract_status_value(response_text),
            blocked_stage="",
            host_probe_results={},
        )

        verdict = self.verifier.verify(
            VerifierRequest(
                output_contract=output_contract,
                state_packet=state_packet,
                candidate_output=CandidateOutput(
                    response_text=response_text,
                    payload={
                        "command": ctx.command_name,
                        "status": self._extract_status_value(response_text),
                    },
                ),
                execution_class="chat_only",
            )
        )

        if not verdict.ok:
            blocked_stage = verdict.blocked_stage or "verifier_layer"
            detail = verdict.detail or "command output rejected by verifier"
            response_text = (
                f"command: {ctx.command_name}\n"
                "status: blocked\n"
                f"blocked_stage: {blocked_stage}\n"
                f"detail: {detail}\n"
            )
            return RouteResult(
                mode="command",
                response_text=response_text,
                payload={
                    "command": ctx.command_name,
                    "status": "blocked",
                    "reason": verdict.reason or "output_contract_violation",
                    "blocked_stage": blocked_stage,
                    "verification": asdict(verdict),
                    "output_contract": asdict(output_contract),
                    "state_packet": asdict(state_packet),
                },
            )

        return RouteResult(
            mode="command",
            response_text=response_text,
            payload={
                "command": ctx.command_name,
                "status": verdict.status,
                "verification": asdict(verdict),
                "output_contract": asdict(output_contract),
                "state_packet": asdict(state_packet),
            },
        )

    def _execute_client(self, ctx: CommandContext) -> RouteResult:
        target = self._extract_client_target(ctx.args_text)
        if not target:
            return RouteResult(
                mode="command",
                response_text=(
                    "command: /client\n"
                    "status: incomplete\n\n"
                    f"{self._hybrid_banner('/client', 'incomplete')}\n\n"
                    "Target client: unresolved\n"
                    "missing_inputs:\n"
                    "- target_client_identifier\n"
                ),
                payload={
                    "command": "/client",
                    "status": "incomplete",
                    "reason": "target_client_identifier_missing",
                    "target_slug": "",
                },
            )

        hydrated = self.profile_resolver(target) if self.profile_resolver else None
        if hydrated is None:
            return RouteResult(
                mode="command",
                response_text=(
                    "command: /client\n"
                    "status: incomplete\n\n"
                    f"{self._hybrid_banner('/client', 'incomplete')}\n\n"
                    f"Target client: {target}\n"
                    "missing_inputs:\n"
                    "- build_eligible_profile\n"
                ),
                payload={
                    "command": "/client",
                    "status": "incomplete",
                    "reason": "hydrated_profile_context_missing",
                    "target_slug": target,
                },
            )

        delivered_root = self._resolve_runtime_path(
            hydrated.get("delivered_root"),
            default=Path("artifacts") / "delivered",
        )
        profile_json_path = self._resolve_runtime_path(
            hydrated.get("profile_json_path"),
            default=delivered_root / f"{target}.json",
        )
        profile_json_path.parent.mkdir(parents=True, exist_ok=True)
        if not profile_json_path.exists():
            profile_json_path.write_text(
                json.dumps(hydrated, indent=2), encoding="utf-8"
            )

        profession_md = (
            self._resolve_runtime_path(hydrated.get("profession_md"))
            if hydrated.get("profession_md")
            else None
        )
        reflection_md = (
            self._resolve_runtime_path(hydrated.get("reflection_md"))
            if hydrated.get("reflection_md")
            else None
        )
        prompts_dir = (
            self._resolve_runtime_path(hydrated.get("prompts_dir"))
            if hydrated.get("prompts_dir")
            else None
        )
        theme_mode = str(hydrated.get("theme_mode", "dark")).strip().lower() or "dark"

        missing = []
        if not profession_md:
            missing.append("profession_md")
        if not reflection_md:
            missing.append("reflection_md")
        if not prompts_dir:
            missing.append("prompts_dir")
        if missing:
            return RouteResult(
                mode="command",
                response_text=(
                    "command: /client\n"
                    "status: incomplete\n\n"
                    f"{self._hybrid_banner('/client', 'incomplete')}\n\n"
                    f"Target client: {target}\n"
                    "missing_inputs:\n" + "".join(f"- {name}\n" for name in missing)
                ),
                payload={
                    "command": "/client",
                    "status": "incomplete",
                    "reason": "artifact_inputs_missing",
                    "missing": missing,
                    "target_slug": target,
                },
            )

        if theme_mode not in self.APPROVED_THEME_MODES:
            return RouteResult(
                mode="command",
                response_text=(
                    "command: /client\n"
                    "status: blocked\n\n"
                    f"{self._hybrid_banner('/client', 'blocked')}\n\n"
                    f"Target client: {target}\n"
                    "blocked_stage: pdf_theme_compliance\n"
                    f"detail: unapproved theme_mode '{theme_mode}'\n"
                ),
                payload={
                    "command": "/client",
                    "status": "blocked",
                    "reason": "unapproved_theme_mode",
                    "theme_mode": theme_mode,
                    "blocked_stage": "pdf_theme_compliance",
                    "target_slug": target,
                },
            )

        host_probe_results = self._probe_client_capabilities(
            delivered_root=delivered_root
        )
        if not self.renderer_path.exists():
            return RouteResult(
                mode="command",
                response_text=(
                    "command: /client\n"
                    "status: blocked\n\n"
                    f"{self._hybrid_banner('/client', 'blocked')}\n\n"
                    f"Target client: {target}\n"
                    "blocked_stage: renderer_discovery\n"
                    "detail: context renderer unavailable\n"
                ),
                payload={
                    "command": "/client",
                    "status": "blocked",
                    "reason": "renderer_unavailable",
                    "blocked_stage": "renderer_discovery",
                    "host_probe_results": host_probe_results,
                    "target_slug": target,
                },
            )

        cmd = [
            self._resolve_python_executable(),
            str(self.renderer_path),
            "--slug",
            target,
            "--profile-json",
            str(profile_json_path),
            "--out",
            str(delivered_root),
            "--profession-md",
            str(profession_md),
            "--reflection-md",
            str(reflection_md),
            "--prompts-dir",
            str(prompts_dir),
            "--theme-mode",
            theme_mode,
        ]

        proc = subprocess.run(
            cmd, capture_output=True, text=True, cwd=str(self.runtime_root)
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            response = (
                "command: /client\n"
                "status: blocked\n\n"
                f"Target client: {target}\n"
                "blocked_stage: pdf_render_or_delivery\n"
            )
            if detail:
                response += f"detail: {self._single_line(detail)}\n"
            return RouteResult(
                mode="command",
                response_text=response,
                payload={
                    "command": "/client",
                    "status": "blocked",
                    "reason": "renderer_failed",
                    "detail": detail,
                    "blocked_stage": "pdf_render_or_delivery",
                    "host_probe_results": host_probe_results,
                    "target_slug": target,
                },
            )

        delivered_dir = delivered_root / target
        staged_dir = profile_json_path.parent
        delivered_dir.mkdir(parents=True, exist_ok=True)

        for item in staged_dir.iterdir():
            dest = delivered_dir / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)

        profession_pdf = delivered_dir / "profession_os.pdf"
        reflection_pdf = delivered_dir / "reflection.pdf"
        prompts_output_dir = delivered_dir / "agent_prompts"

        compliance = self._verify_client_pdf_theme_compliance(
            client_name=str(
                hydrated.get("name") or hydrated.get("client_name") or target
            ).strip(),
            theme_mode=theme_mode,
            profession_pdf=profession_pdf,
            reflection_pdf=reflection_pdf,
            prompts_dir=prompts_output_dir,
        )
        if not compliance["ok"]:
            detail = compliance.get("detail", "theme compliance validation failed")
            return RouteResult(
                mode="command",
                response_text=(
                    "command: /client\n"
                    "status: blocked\n\n"
                    f"{self._hybrid_banner('/client', 'blocked')}\n\n"
                    f"Target client: {target}\n"
                    "blocked_stage: pdf_theme_compliance\n"
                    f"detail: {detail}\n"
                ),
                payload={
                    "command": "/client",
                    "status": "blocked",
                    "reason": "pdf_theme_compliance_failed",
                    "detail": detail,
                    "blocked_stage": "pdf_theme_compliance",
                    "host_probe_results": host_probe_results,
                    "target_slug": target,
                },
            )

        delivery_bundle = self._create_delivery_bundle(delivered_root, target)

        delivery_check = self._validate_client_delivery(
            delivered_dir=delivered_dir,
            profession_pdf=profession_pdf,
            reflection_pdf=reflection_pdf,
            prompts_output_dir=prompts_output_dir,
            delivery_bundle=delivery_bundle,
        )

        if not delivery_check["ok"]:
            return RouteResult(
                mode="command",
                response_text=(
                    "command: /client\n"
                    "status: blocked\n\n"
                    f"Target client: {target}\n"
                    f"blocked_stage: {delivery_check['blocked_stage']}\n"
                    f"detail: {delivery_check['detail']}\n"
                ),
                payload={
                    "command": "/client",
                    "status": "blocked",
                    "reason": delivery_check["reason"],
                    "blocked_stage": delivery_check["blocked_stage"],
                    "detail": delivery_check["detail"],
                    "host_probe_results": host_probe_results,
                    "target_slug": target,
                },
            )

        host_probe_results["package_creation"] = True

        delivery_mode = str(host_probe_results.get("delivery_mode") or "none")
        delivery_access_confirmed = bool(
            host_probe_results.get("delivery_access_confirmed")
        )

        if not delivery_access_confirmed:
            response = (
                "command: /client\n"
                "status: blocked\n\n"
                "CLIENT BUILD — /client · blocked\n\n"
                f"target_client: {target}\n"
                f"output_root: {self._display_path(delivered_dir)}\n"
                f"profession_os_pdf: {self._display_path(profession_pdf)}\n"
                f"reflection_pdf: {self._display_path(reflection_pdf)}\n"
                f"agent_prompts_dir: {self._display_path(prompts_output_dir)}\n"
                f"theme_mode: {theme_mode}\n"
                f"delivery_mode: {delivery_mode}\n"
                f"delivery_bundle: {self._display_path(delivery_bundle)}\n"
                "blocked_stage: artifact_handoff\n"
                "detail: delivery_bundle_created_but_not_user_visible_in_host\n"
            )
            return RouteResult(
                mode="command",
                response_text=response,
                payload={
                    "command": "/client",
                    "status": "blocked",
                    "reason": "artifact_handoff_unavailable",
                    "blocked_stage": "artifact_handoff",
                    "detail": "delivery_bundle_created_but_not_user_visible_in_host",
                    "host_probe_results": host_probe_results,
                    "target_slug": target,
                },
            )

        response = (
            "command: /client\n"
            "status: executed\n\n"
            "CLIENT BUILD — /client · executed\n\n"
            f"target_client: {target}\n"
            f"output_root: {self._display_path(delivered_dir)}\n"
            f"profession_os_pdf: {self._display_path(profession_pdf)}\n"
            f"reflection_pdf: {self._display_path(reflection_pdf)}\n"
            f"agent_prompts_dir: {self._display_path(prompts_output_dir)}\n"
            f"theme_mode: {theme_mode}\n"
            f"delivery_mode: {delivery_mode}\n"
            f"delivery_bundle: {self._display_path(delivery_bundle)}\n"
        )
        return RouteResult(
            mode="command",
            response_text=response,
            payload={
                "command": "/client",
                "status": "executed",
                "host_probe_results": host_probe_results,
                "target_slug": target,
            },
        )

    def _probe_client_capabilities(self, *, delivered_root: Path) -> JSONDict:
        probe_dir = delivered_root / ".probe"
        probe_file = probe_dir / "write_test.txt"
        host_environment = self._resolve_host_environment()
        results: JSONDict = {
            "staging_root": str(host_environment.get("staging_root") or "none"),
            "staging_mode": str(host_environment.get("staging_mode") or "none"),
            "delivery_mode": str(host_environment.get("delivery_mode") or "none"),
            "staged_artifact_access": bool(
                host_environment.get("staged_artifact_access")
            ),
            "supports_user_visible_paths": bool(
                host_environment.get("supports_user_visible_paths")
            ),
            "delivery_access_confirmed": self._delivery_access_confirmed(),
            "writable_temporary_storage": False,
            "file_creation": False,
            "pdf_rendering": self.renderer_path.exists(),
            "package_creation": False,
            "downloadable_artifact_handoff": bool(
                host_environment.get("downloadable_artifact_handoff")
            ),
        }
        try:
            probe_dir.mkdir(parents=True, exist_ok=True)
            results["writable_temporary_storage"] = True
            probe_file.write_text("ok\n", encoding="utf-8")
            results["file_creation"] = probe_file.exists()
            zip_probe = shutil.make_archive(
                str(probe_dir / "bundle_test"), "zip", root_dir=probe_dir
            )
            results["package_creation"] = Path(zip_probe).exists()
        except Exception as exc:
            logger.warning("host_router: host probe failed: %s", exc)
        return results

    def _create_delivery_bundle(self, delivered_root: Path, target: str) -> Path | None:
        delivered_root = delivered_root.resolve()
        delivered_dir = (delivered_root / target).resolve()
        if not delivered_dir.exists():
            return None

        try:
            archive_base = (delivered_root / target).resolve()
            archive = shutil.make_archive(
                str(archive_base), "zip", root_dir=str(delivered_root), base_dir=target
            )
            archive_path = Path(archive).resolve()
            return archive_path if archive_path.exists() else None
        except Exception as exc:
            logger.warning("host_router: delivery bundle creation failed: %s", exc)
            return None

    def _validate_client_delivery(
        self,
        *,
        delivered_dir: Path,
        profession_pdf: Path,
        reflection_pdf: Path,
        prompts_output_dir: Path,
        delivery_bundle: Path | None,
    ) -> JSONDict:
        required_paths = [
            delivered_dir,
            profession_pdf,
            reflection_pdf,
            prompts_output_dir,
        ]
        missing_outputs = [str(path) for path in required_paths if not path.exists()]
        if missing_outputs:
            return {
                "ok": False,
                "reason": "required_outputs_missing",
                "blocked_stage": "pdf_render_or_delivery",
                "detail": ", ".join(missing_outputs),
            }

        if delivery_bundle is None or not delivery_bundle.exists():
            return {
                "ok": False,
                "reason": "delivery_bundle_not_found",
                "blocked_stage": "delivery_bundle_packaging",
                "detail": "delivery_bundle_not_found",
            }

        return {"ok": True}

    def _extract_status_value(self, response_text: str) -> str:
        lines = response_text.splitlines()
        if len(lines) < 2:
            return "blocked"
        status_line = lines[1]
        if ":" not in status_line:
            return "blocked"
        return status_line.split(":", 1)[1].strip() or "blocked"

    def _build_output_contract(self, ctx: CommandContext) -> OutputContract:
        schema = ctx.schema or {}
        fields = list(schema.get("fields") or [])
        if "command" not in fields:
            fields.insert(0, "command")
        if "status" not in fields:
            fields.insert(1 if fields else 0, "status")

        sections = [
            str(section).strip()
            for section in (schema.get("sections") or [])
            if str(section).strip()
        ]
        required_order = [
            str(item).strip()
            for item in (schema.get("required_order") or [])
            if str(item).strip()
        ]

        return OutputContract(
            command_name=ctx.command_name,
            required_prefix=f"command: {ctx.command_name}\nstatus: ",
            allowed_statuses={"executed", "blocked", "incomplete", "invalid_command"},
            required_order=required_order,
            required_fields=fields,
            schema_sections=sections,
        )

    def _record_event(self, event: str, **fields: Any) -> None:
        payload: JSONDict = {"event": event, **fields}
        self.route_log.append(payload)
        self.route_log = self.route_log[-50:]

    def _build_state_packet(
        self,
        *,
        mode: str,
        command_name: str,
        command_category: str,
        validation_status: str,
        execution_status: str,
        blocked_stage: str,
        host_probe_results: JSONDict,
        target_slug: str = "",
    ) -> StatePacket:
        health_state = self.runtime_health_state or {}
        last_stable_event = self.last_route_state or self.last_event_state or {}
        return StatePacket(
            mode=mode,
            command=command_name,
            command_category=command_category,
            target_slug=target_slug,
            validation_status=validation_status,
            execution_status=execution_status,
            blocked_stage=blocked_stage,
            host_probe_results=dict(host_probe_results),
            packaging_readiness=str(
                health_state.get("packaging_readiness") or "conditional"
            ),
            execution_readiness=str(
                health_state.get("execution_readiness") or "complete"
            ),
            last_stable_event=(
                dict(last_stable_event) if isinstance(last_stable_event, dict) else {}
            ),
        )

    @staticmethod
    def _runtime_state_defaults() -> dict[str, str]:
        return {
            "runtime_fingerprint": "active",
            "runtime_build": "wired",
            "runtime_run_id": _new_run_id(),
            "runtime_model_host": "host_unspecified",
            "runtime_adapter": "generic+host",
            "runtime_kernel_profile": "default",
            "runtime_loop": "host_router",
            "verify_suite": "basic",
            "command_layer": "active",
            # WQ-078 — topology and orchestration replace multi_agent_execution.
            "agent_topology": "none",
            "orchestration_mode": "single-router",
        }

    @classmethod
    def _runtime_health_defaults(cls) -> JSONDict:
        runtime_defaults = cls._runtime_state_defaults()
        return {
            **runtime_defaults,
            "execution_readiness": "complete",
            "packaging_readiness": "conditional",
            "host_probe_results": {},
            "last_successful_command": "",
            "last_successful_status": "",
            "last_meaningful_status": "",
            "last_state_packet": {},
            # WQ-018: pre-initialized so /runtime and /debug always show the field.
            # Overwritten on every conversation turn by _route_conversation().
            # WQ-086: "not_yet_evaluated" is the intentional pre-turn sentinel — not an anomaly.
            # The gate only fires for turn classes with required_capabilities declared (currently
            # only "general_conversation"). Before the first qualifying conversation turn, the gate
            # has no evaluation to report. integrity_mode: permissive is the intentional default
            # (see HostRouter constructor) — gate is wired but non-blocking by design.
            "provider_capability_gate": {
                "allowed": True,
                "tier": "not_yet_evaluated",
                "reason": "",
            },
        }

    def _update_runtime_health_state(
        self,
        *,
        command_name: str,
        execution_status: str,
        host_probe_results: JSONDict,
        runtime_state: RuntimeStateUpdate | None = None,
    ) -> None:
        rs = runtime_state or RuntimeStateUpdate()
        runtime_defaults = self._runtime_state_defaults()
        self.runtime_health_state.update(
            {
                "runtime_fingerprint": rs.runtime_fingerprint
                or runtime_defaults["runtime_fingerprint"],
                "runtime_build": rs.runtime_build or runtime_defaults["runtime_build"],
                "runtime_run_id": rs.runtime_run_id
                or runtime_defaults["runtime_run_id"],
                "runtime_model_host": rs.runtime_model_host
                or runtime_defaults["runtime_model_host"],
                "runtime_adapter": rs.runtime_adapter
                or runtime_defaults["runtime_adapter"],
                "runtime_kernel_profile": rs.runtime_kernel_profile
                or runtime_defaults["runtime_kernel_profile"],
                "runtime_loop": rs.runtime_loop or runtime_defaults["runtime_loop"],
                "verify_suite": rs.verify_suite or runtime_defaults["verify_suite"],
                "command_layer": rs.command_layer or runtime_defaults["command_layer"],
                # WQ-078 — topology and orchestration replace multi_agent_execution.
                "agent_topology": rs.agent_topology
                or runtime_defaults["agent_topology"],
                "orchestration_mode": rs.orchestration_mode
                or runtime_defaults["orchestration_mode"],
            }
        )

        if host_probe_results:
            self.runtime_health_state["host_probe_results"] = dict(host_probe_results)
            build_ready = bool(
                host_probe_results.get("file_creation")
                and host_probe_results.get("pdf_rendering")
                and host_probe_results.get("package_creation")
            )
            self.runtime_health_state["packaging_readiness"] = (
                "ready" if build_ready else "conditional"
            )

        if execution_status in {"executed", "blocked", "incomplete"}:
            self.runtime_health_state["execution_readiness"] = (
                "complete" if execution_status == "executed" else execution_status
            )
            self.runtime_health_state["last_meaningful_status"] = execution_status
            self.runtime_health_state["last_state_packet"] = (
                dict(self.last_state_packet) if self.last_state_packet else {}
            )
            if execution_status == "executed" and command_name:
                self.runtime_health_state["last_successful_command"] = command_name
                self.runtime_health_state["last_successful_status"] = execution_status

    def _finalize_route_state(
        self,
        *,
        input_type: str,
        first_token: str,
        command_name: str,
        command_category: str,
        mode: str,
        target_slug: str,
        validation_status: str,
        execution_status: str,
        blocked_stage: str,
        host_probe_results: JSONDict,
        missing_inputs: list[str] | None = None,
        reason: str = "",
        runtime_state: RuntimeStateUpdate | None = None,
    ) -> None:
        rs = runtime_state or RuntimeStateUpdate()
        runtime_defaults = self._runtime_state_defaults()
        self.last_event_state = {
            "input_type": input_type,
            "first_token": first_token,
            "command_name": command_name,
            "command_category": command_category,
            "mode": mode,
            "target_slug": target_slug,
            "validation_status": validation_status,
            "execution_status": execution_status,
            "blocked_stage": blocked_stage,
            "missing": list(missing_inputs or []),
            "reason": reason,
            "host_probe_results": host_probe_results,
            "runtime_fingerprint": rs.runtime_fingerprint
            or runtime_defaults["runtime_fingerprint"],
            "runtime_build": rs.runtime_build or runtime_defaults["runtime_build"],
            "runtime_run_id": rs.runtime_run_id or runtime_defaults["runtime_run_id"],
            "runtime_model_host": rs.runtime_model_host
            or runtime_defaults["runtime_model_host"],
            "runtime_adapter": rs.runtime_adapter
            or runtime_defaults["runtime_adapter"],
            "runtime_kernel_profile": rs.runtime_kernel_profile
            or runtime_defaults["runtime_kernel_profile"],
            "runtime_loop": rs.runtime_loop or runtime_defaults["runtime_loop"],
            "verify_suite": rs.verify_suite or runtime_defaults["verify_suite"],
            "command_layer": rs.command_layer or runtime_defaults["command_layer"],
            # WQ-078 — topology and orchestration replace multi_agent_execution.
            "agent_topology": rs.agent_topology or runtime_defaults["agent_topology"],
            "orchestration_mode": rs.orchestration_mode
            or runtime_defaults["orchestration_mode"],
        }
        self.last_route_state = self.last_event_state
        self.last_state_packet = asdict(
            self._build_state_packet(
                mode=mode,
                command_name=command_name,
                command_category=command_category,
                validation_status=validation_status,
                execution_status=execution_status,
                blocked_stage=blocked_stage,
                host_probe_results=host_probe_results,
                target_slug=target_slug,
            )
        )
        self._update_handoff_packet(
            command_name=command_name,
            target_slug=target_slug,
            execution_status=execution_status,
            blocked_stage=blocked_stage,
            host_probe_results=host_probe_results,
            missing_inputs=missing_inputs or [],
            reason=reason,
        )

        if execution_status != "invalid_command":
            self._update_runtime_health_state(
                command_name=command_name,
                execution_status=execution_status,
                host_probe_results=host_probe_results,
                runtime_state=rs,
            )

        # Memory activation — fires after all state is resolved.
        # Only writes when the selection rule is satisfied (meaningful state shift).
        self._maybe_record_memory_event(
            command_name=command_name,
            execution_status=execution_status,
        )

    def _maybe_record_memory_event(
        self,
        *,
        command_name: str,
        execution_status: str,
    ) -> None:
        """
        Write a memory_event when a meaningful state shift is detected.

        Selection rule (from memory_event_schema.md):
        - Only first-of-type, high-weight events qualify.
        - Routine executions and repeated runs do not qualify.
        - No emotion in field values.
        """
        if execution_status != "executed" or not command_name:
            return

        health = self.runtime_health_state or {}
        active_agents = list(health.get("active_agents") or ["Router / Dispatcher"])
        ingress_surface = str(health.get("ingress_surface") or "unspecified").strip()
        adapter = str(health.get("runtime_adapter") or "generic+host").strip()
        run_id = str(health.get("runtime_run_id") or "none").strip()

        # First successful command execution this session.
        if _mem_count() == 0:
            event = _mem_create_event(
                what=f"First command executed this session: {command_name}",
                why="First successful runtime boundary execution — marks session as live",
                who=active_agents,
                where="runtime/router/host_router.py — _finalize_route_state",
                how=(
                    f"handle_user_turn → HostRouter.route → _route_command → "
                    f"_finalize_route_state; ingress_surface={ingress_surface}; "
                    f"adapter={adapter}; run_id={run_id}"
                ),
            )
            event["memory_admissibility_marker"] = {
                "admissible": True,
                "source_turn_id": run_id,
                "admitted_at": datetime.now(timezone.utc).isoformat(),
                "authority_class": "context",
            }
            _mem_append(event)
            return

        # First /verify execution — verified proof of runtime behavior.
        if command_name == "/verify":
            already_verified = any(
                "/verify" in (e.get("what") or "") for e in _mem_session_events()
            )
            if not already_verified:
                event = _mem_create_event(
                    what="/verify executed and returned SYSTEM VERIFIED",
                    why="First verified proof of runtime behavioral correctness this session",
                    who=active_agents,
                    where="runtime/router/host_router.py — _finalize_route_state",
                    how=(
                        f"handle_user_turn → HostRouter.route → _route_command → "
                        f"command_model_executor(/verify) → _finalize_route_state; "
                        f"ingress_surface={ingress_surface}; run_id={run_id}"
                    ),
                )
                event["memory_admissibility_marker"] = {
                    "admissible": True,
                    "source_turn_id": run_id,
                    "admitted_at": datetime.now(timezone.utc).isoformat(),
                    "authority_class": "context",
                }
                _mem_append(event)

    def _verify_client_pdf_theme_compliance(
        self,
        *,
        client_name: str,
        theme_mode: str,
        profession_pdf: Path,
        reflection_pdf: Path,
        prompts_dir: Path,
    ) -> JSONDict:
        if theme_mode not in self.APPROVED_THEME_MODES:
            return {"ok": False, "detail": f"theme mode '{theme_mode}' is not approved"}
        if not prompts_dir.exists() or not any(prompts_dir.iterdir()):
            return {"ok": False, "detail": "agent_prompts directory missing or empty"}

        profession_check = self._verify_single_pdf(
            profession_pdf,
            required_markers=[
                "InnerLight",
                client_name,
            ],
        )
        if not profession_check["ok"]:
            return profession_check

        reflection_check = self._verify_single_pdf(
            reflection_pdf,
            required_markers=[
                "Reflection",
                "InnerLight reflection delivery",
                client_name,
            ],
        )
        if not reflection_check["ok"]:
            return reflection_check

        return {"ok": True}

    def _verify_single_pdf(
        self, path: Path, *, required_markers: list[str]
    ) -> JSONDict:
        if not path.exists():
            return {"ok": False, "detail": f"missing pdf: {path.name}"}
        if path.stat().st_size < 2048:
            return {
                "ok": False,
                "detail": f"pdf too small to be treated as themed output: {path.name}",
            }
        if PdfReader is None:
            return {
                "ok": False,
                "detail": "pypdf unavailable for compliance verification",
            }

        try:
            reader = PdfReader(str(path))
        except Exception as exc:
            return {"ok": False, "detail": f"unable to read pdf {path.name}: {exc}"}

        if len(reader.pages) < 1:
            return {"ok": False, "detail": f"pdf has no pages: {path.name}"}

        text_chunks = []
        for page in reader.pages[:3]:
            try:
                text_chunks.append(page.extract_text() or "")
            except Exception:
                text_chunks.append("")

        text = "\n".join(text_chunks)
        missing = [marker for marker in required_markers if marker not in text]
        if missing:
            return {
                "ok": False,
                "detail": f"pdf theme compliance markers missing in {path.name}: {', '.join(missing)}",
            }

        return {"ok": True}

    def _load_registry(self, path: Path) -> RegistryMap:
        if not path.exists():
            raise FileNotFoundError(f"command registry not found: {path}")

        buckets: RegistryMap = {"public": set(), "developer": set(), "legacy": set()}
        current_bucket: str | None = None

        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped == "## Public Commands":
                current_bucket = "public"
                continue
            if stripped == "## Developer Commands":
                current_bucket = "developer"
                continue
            if stripped == "## Legacy Compatibility Commands":
                current_bucket = "legacy"
                continue
            if current_bucket and re.fullmatch(r"/[a-z][a-z-]*", stripped):
                buckets[current_bucket].add(stripped)

        return buckets

    def _load_schemas(self, path: Path) -> SchemaMap:
        if not path.exists():
            raise FileNotFoundError(f"schema file not found: {path}")

        text = path.read_text(encoding="utf-8")
        header_pattern = re.compile(r"^###\s+(/[A-Za-z][\w-]*)\s*$", flags=re.MULTILINE)
        command_matches = list(header_pattern.finditer(text))
        result: SchemaMap = {}

        for index, match in enumerate(command_matches):
            command = match.group(1).strip().lower()
            start = match.end()
            end = (
                command_matches[index + 1].start()
                if index + 1 < len(command_matches)
                else len(text)
            )
            block = text[start:end].strip()
            result[command] = {
                "raw": block,
                "sections": self._extract_list_after_label(block, "Sections:"),
                "required_order": self._extract_list_after_label(
                    block, "Required order:"
                ),
                "fields": self._extract_list_after_label(block, "Fields:"),
                "possible_fields": self._extract_list_after_label(
                    block, "Possible fields:"
                ),
            }

        return result

    def _classify_command(self, command_name: str) -> str:
        command_name = command_name.lower()
        if command_name in self.registry["public"]:
            return "public"
        if command_name in self.registry["developer"]:
            return "developer"
        if self.allow_legacy_commands and command_name in self.registry["legacy"]:
            return "legacy"
        return "invalid"

    @staticmethod
    def _split_first_two_tokens(stripped_input: str) -> tuple[str, str, str]:
        parts = stripped_input.split(maxsplit=2)
        first = parts[0] if len(parts) > 0 else ""
        second = parts[1] if len(parts) > 1 else ""
        remainder = parts[2] if len(parts) > 2 else ""
        return first, second, remainder

    def _resolve_command_boundary(
        self, raw_input: str
    ) -> tuple[str, str, str, str, str]:
        stripped = raw_input.lstrip()
        if not stripped:
            return stripped, "", "", "", "none"

        first_token, second_token, remainder = self._split_first_two_tokens(stripped)
        if first_token.startswith("/"):
            args_text = stripped[len(first_token) :].lstrip()
            return (
                stripped,
                first_token,
                first_token.lower(),
                args_text,
                "slash_prefixed",
            )

        return stripped, first_token, "", "", "conversation"

    def _resolve_multiline_boundary(
        self, raw_input: str
    ) -> tuple[str, str, str, str, str]:
        """Newline-aware command boundary resolution.

        Scans each line of multiline input independently. The first
        slash-prefixed line wins command routing; lines after it are
        appended to args_text. If no slash-prefixed line exists, falls
        through to single-line conversation behavior.

        Zero behavioral change for single-line input.
        """
        if "\n" not in raw_input:
            return self._resolve_command_boundary(raw_input)

        lines = raw_input.split("\n")
        for idx, line in enumerate(lines):
            result = self._resolve_command_boundary(line)
            _stripped, _first, _cmd, _args, _mode = result
            if _mode == "slash_prefixed":
                # Append remaining lines as continuation args.
                remaining = "\n".join(lines[idx + 1 :]).strip()
                if remaining:
                    _args = f"{_args}\n{remaining}".strip() if _args else remaining
                return _stripped, _first, _cmd, _args, _mode

        # No slash-prefixed line found — full input is conversation.
        return self._resolve_command_boundary(raw_input)

    @staticmethod
    def _extract_client_target(args_text: str) -> str:
        if not args_text.strip():
            return ""
        try:
            return shlex.split(args_text)[0].strip().lower()
        except ValueError:
            return args_text.strip().split()[0].strip().lower()

    def _resolve_runtime_path(
        self, value: str | Path | None, *, default: Path | None = None
    ) -> Path:
        candidate = (
            Path(value)
            if value is not None
            else Path(default) if default is not None else self.runtime_root
        )
        if not candidate.is_absolute():
            candidate = (self.runtime_root / candidate).resolve()
        return candidate

    def _display_path(self, path: str | Path) -> str:
        candidate = Path(path)
        try:
            return str(candidate.resolve().relative_to(self.runtime_root.resolve()))
        except Exception:
            return str(candidate)

    @staticmethod
    def _extract_list_after_label(block: str, label: str) -> list[str]:
        pattern = rf"{re.escape(label)}\n((?:\n|- .*\n|\* .*\n)+)"
        match = re.search(pattern, block)
        if not match:
            return []

        items: list[str] = []
        for line in match.group(1).splitlines():
            stripped = line.strip()
            if stripped.startswith("- "):
                items.append(stripped[2:].strip())
            elif stripped.startswith("* "):
                items.append(stripped[2:].strip())

        return items

    @staticmethod
    def _hybrid_banner(command_name: str, status: str) -> str:
        return f"{command_name} — {status}"

    @staticmethod
    def _format_invalid_command(command_name: str) -> str:
        return f"command: {command_name}\nstatus: invalid_command\n"

    @staticmethod
    def _format_blocked(command_name: str, reason: str) -> str:
        return f"command: {command_name}\nstatus: blocked\nreason: {reason}\n"

    def _verify_commitment_predicate(self, ctx: CommandContext) -> RouteResult | None:
        """Section 6B — Execution-boundary proof condition.

        Independent re-verification of admissibility at the point of commitment,
        immediately before model/builder invocation. Three conditions must hold:

        1. Registry re-check: command_name still classifies as valid.
        2. Schema binding: ctx.schema is non-None.
        3. Context integrity: command_name matches command_token (no mutation
           between classification and commitment).

        Returns None when all conditions pass (execution may proceed).
        Returns a blocked RouteResult on any failure.
        """
        # Condition 1 — Registry re-check.
        if self._classify_command(ctx.command_name) == "invalid":
            return RouteResult(
                mode="command",
                response_text=self._format_blocked(
                    ctx.command_name, "commitment_predicate_failed_registry_invalid"
                ),
                payload={
                    "command": ctx.command_name,
                    "status": "blocked",
                    "reason": "commitment_predicate_failed_registry_invalid",
                },
            )
        # Condition 2 — Schema binding.
        if ctx.schema is None:
            return RouteResult(
                mode="command",
                response_text=self._format_blocked(
                    ctx.command_name, "commitment_predicate_failed_schema_unbound"
                ),
                payload={
                    "command": ctx.command_name,
                    "status": "blocked",
                    "reason": "commitment_predicate_failed_schema_unbound",
                },
            )
        # Condition 3 — Context integrity.
        if ctx.command_name != ctx.command_token:
            return RouteResult(
                mode="command",
                response_text=self._format_blocked(
                    ctx.command_name, "commitment_predicate_failed_context_mismatch"
                ),
                payload={
                    "command": ctx.command_name,
                    "status": "blocked",
                    "reason": "commitment_predicate_failed_context_mismatch",
                },
            )
        return None

    @staticmethod
    def _is_inadmissible_result(result: RouteResult) -> bool:
        """Section 6A — Identify results from inadmissible command paths.

        Returns True when the RouteResult was produced by a path that should
        leave zero observable change on routing, signal, memory, or diagnostics
        surfaces. Used by route() to skip deferred event recording.

        After schema-missing reclassification, all inadmissible paths produce
        status == "invalid_command". The blocked+schema_missing branch is
        eliminated.
        """
        return result.payload.get("status") == "invalid_command"

    @staticmethod
    def _single_line(value: str) -> str:
        return re.sub(r"\s+", " ", value).strip()


def demo_model_executor(ctx: CommandContext) -> str:
    if ctx.command_name == "/help":
        return (
            "command: /help\n"
            "status: executed\n\n"
            "Available public commands:\n"
            "- /profile\n- /client\n- /advice\n- /reveal\n- /help\n\n"
            "Available developer commands:\n"
            "- /runtime\n- /verify\n- /debug\n- /test\n"
        )

    if ctx.command_name == "/runtime":
        return (
            "command: /runtime\n"
            "status: executed\n\n"
            "INNERLIGHT RUNTIME:\n"
            "fingerprint: dev\n"
            "build: local\n"
            "run_id: demo\n"
            "model_host: host_unspecified\n"
            "adapter: generic+host\n"
            "timestamp: local\n"
            "kernel_profile: unset\n"
            "runtime_loop: host_router\n"
            "verify_suite: pending\n"
            "command_layer: active\n"
            "agent_topology: none\n"
            "orchestration_mode: single-router\n"
        )

    return f"command: {ctx.command_name}\nstatus: blocked\nreason: no_demo_executor_for_command\n"


if __name__ == "__main__":
    import argparse
    from src.protocols.runtime.entry.runtime_entrypoint_wired import handle_user_turn

    parser = argparse.ArgumentParser(
        description="Run the context InnerLight wired entrypoint."
    )
    parser.add_argument("input", help="Raw user input")
    args = parser.parse_args()
    print(handle_user_turn(args.input), end="")
