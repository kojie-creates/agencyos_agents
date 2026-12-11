# InnerLight runtime entrypoint
#!/usr/bin/env python3
"""
InnerLight wired host entrypoint.

Use this as the real first boundary for every incoming user turn.
Slash-prefixed inputs must hit this file before any ordinary prompt assembly,
conversation middleware, or model invocation.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
import sys
import re
from dataclasses import dataclass, field
from typing import Callable

logger = logging.getLogger(__name__)

# WQ-UNI-3126 Step 0a — wire Niti contract registrations once per process,
# before any compliance / EVF / PRISM-touching import. Idempotent and safe
# to call from tests; degrades to no-op when the Niti package is absent.
from src.protocols.runtime.contracts.bootstrap import ensure_bootstrapped as _ensure_bootstrapped
_ensure_bootstrapped()

from ..diagnostics.friction_mapper import map_friction
from ..diagnostics.handoff_packet import summarize_handoff_packet
from ..diagnostics.delta_handoff import build_delta_packet
from ..agents.active_agent_mapper import (
    apply_activation_hooks,
    derive_active_agents_from_delta,
)
from ..state.runtime_bootstrap import ensure_runtime_dirs
from ..router.host_router import HostRouter, CommandContext
from ..resolution.profile_resolver import profile_resolver
from .execution_proof import run_execution_proof
from ..diagnostics.regression_tracker import RegressionTracker
from .hook_dispatcher import fire_pre_model_hook, fire_post_turn_hook
from ..canonical.vocabulary import validate_term, resolve_synonym  # WQ-164 vocabulary enforcement
from ..canonical.hygiene import run_hygiene_scan  # WQ-153 hygiene enforcement
from ..feature_flags import FeatureFlagStore, evaluate  # WQ-356 feature flags
from ..memory.memory_store import (
    count as _mem_count,
    session_events as _mem_session_events,
    append as _mem_append,
    get_all_events as _mem_get_all_events,
)
from ..memory.compression import compress_session as _compress_session
from ..memory.memory_access import bounded_query as _mem_bounded_query
from ..memory.memory_retrieval import query as _mem_query
from ..memory.persistent_context import (
    write_fact as _pc_write_fact,
    get_metadata as _pc_get_metadata,
    was_session_extracted as _pc_was_session_extracted,
    mark_session_extracted as _pc_mark_session_extracted,
    _CONTEXT_FILE as _pc_context_file,
)
from ..diagnostics.environment_parity import EnvironmentParity, ParityResult
from ..diagnostics.causal_trace import TraceEmitter, INGRESS_EVENT, RECOVERY_ACTION, RULE_DECISION
from ..diagnostics.orchestrator_recovery import recover as _recover_from_failure


@dataclass
class TurnResult:
    """Structured return from handle_user_turn_structured().

    Carries both the textual output and routing metadata so host wrappers
    can branch on structured fields instead of regex-scanning the output string.

    Fields:
        output: The full textual response from the runtime.
        command_name: The resolved command (e.g. "/runtime", "/client") or None for conversation.
        execution_status: Status from the router event state (e.g. "complete", "blocked").
        mode: The route mode (e.g. "command", "conversation", "batch").
        blocked_stage: If execution_status is "blocked", the stage that blocked.
        requires_snapshot_append: True when the host wrapper should append a runtime snapshot.
        requires_artifact_handoff: True when the host wrapper should finalize artifact handoff.
        target_slug: The resolved profile slug for /client and /profile commands, or empty.
    """

    output: str = ""
    command_name: str | None = None
    execution_status: str = ""
    mode: str = ""
    blocked_stage: str = ""
    requires_snapshot_append: bool = False
    requires_artifact_handoff: bool = False
    target_slug: str = ""


RUNTIME_ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_PATHS = ensure_runtime_dirs(RUNTIME_ROOT)
STATE_ROOT = BOOTSTRAP_PATHS["runtime_state"]
DELIVERED_ROOT = BOOTSTRAP_PATHS["delivered"]
_CANDIDATE_DATA_DIR = (
    Path(__file__).resolve().parents[1] / "data" / "profile_candidates"
)

EXECUTED_COMMANDS = {
    "/help",
    "/runtime",
    "/verify",
    "/debug",
    "/test",
    "/memory",
    "/trace",
    "/profile",
    "/advice",
    "/reveal",
    "/remember",
    "/red-team",
    "/discover",
}


def _build_profile_payload(
    *,
    display_name: str,
    primary_use_case: str,
    target_audience: str,
    biggest_current_friction: str,
    desired_outcome: str,
    summary: str,
    profile_context: str,
    reflection: str,
    source_type: str = "manual_profile",
    source_excerpt: str = "",
    generated_at: str | None = None,
    signal_phrases: list | None = None,
) -> dict:
    payload: dict = {
        "display_name": display_name,
        "source_type": source_type,
        "generated_at": generated_at,
        "primary_use_case": primary_use_case,
        "target_audience": target_audience,
        "biggest_current_friction": biggest_current_friction,
        "desired_outcome": desired_outcome,
        "summary": summary,
        "profile_context": profile_context,
        "reflection": reflection,
        "source_excerpt": source_excerpt,
    }
    if signal_phrases:
        payload["signal_phrases"] = signal_phrases
    return payload


def _save_profile_payload(slug: str, payload: dict[str, str]) -> str:
    profile_dir = STATE_ROOT / "profiles"
    profile_dir.mkdir(parents=True, exist_ok=True)

    cache_path = profile_dir / f"{slug}.json"
    cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return str(cache_path)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _single_line(value: str) -> str:
    return " ".join(str(value).split())


def _hybrid_banner(command_name: str, status: str) -> str:
    return f"{command_name} — {status}"


def normal_prompt_assembly(payload) -> str:
    """Passthrough stub — accepts new dict contract or legacy str.

    When called via host_router._dispatch the argument is a dict with
    ``system_context`` and ``user_input`` keys.  Legacy callers may still
    pass a plain string.  Both paths return the user text unchanged.
    """
    if isinstance(payload, dict):
        return payload.get("user_input") or ""
    return payload


def _parse_profile_args(ctx: CommandContext) -> tuple[str, bool]:
    parts = (ctx.args_text or "").split()
    save = False
    cleaned: list[str] = []

    for part in parts:
        if part == "--save":
            save = True
        else:
            cleaned.append(part)

    slug = cleaned[0].strip().lower() if cleaned else ""
    return slug, save


def _render_profile_resolution(slug: str) -> str:
    resolved = profile_resolver(slug)
    if resolved is None:
        return (
            "command: /profile\n"
            "status: incomplete\n\n"
            f"{_hybrid_banner('/profile', 'incomplete')}\n\n"
            f"Target client: {slug}\n"
            "missing_inputs:\n"
            "- build_eligible_profile\n"
        )

    profile_name = str(resolved.get("name") or slug.replace("-", " ").title()).strip()
    profile_json_path = str(resolved.get("profile_json_path") or "").strip()
    delivered_root = str(resolved.get("delivered_root") or "").strip()

    # Pull inferred build inputs from the candidate source when available.
    candidate = _get_profile_candidate_source(slug) or {}

    primary_use_case = str(candidate.get("primary_use_case") or "unresolved").strip()
    target_audience = str(candidate.get("target_audience") or "unresolved").strip()
    biggest_current_friction = str(
        candidate.get("biggest_current_friction") or "unresolved"
    ).strip()
    desired_outcome = str(candidate.get("desired_outcome") or "unresolved").strip()

    lines = [
        "command: /profile",
        "status: executed",
        "",
        _hybrid_banner("/profile", "executed"),
        "",
        "Identity",
        f"- Subject: {profile_name}",
        f"- Profile slug: {slug}",
        "",
        "System Pattern",
        "- profile_mode: artifact",
        "- build_eligible: true",
        "- resolver_authority: profile_resolver.py",
        "",
        "Artifact Loops",
        "- Active loop: profile -> client hydration -> artifact build",
    ]

    if profile_json_path:
        lines.append(f"- profile_json_path: {profile_json_path}")
    if delivered_root:
        lines.append(f"- delivered_root: {delivered_root}")

    lines.extend(
        [
            "",
            "Friction",
            f"- biggest_current_friction: {biggest_current_friction}",
            "",
            "Build Inputs (Inferred)",
            f"- primary_use_case: {primary_use_case}",
            f"- target_audience: {target_audience}",
            f"- biggest_current_friction: {biggest_current_friction}",
            f"- desired_outcome: {desired_outcome}",
            "",
            "Summary",
            "- Profile eligibility confirmed by resolver. /client may proceed.",
        ]
    )

    return "\n".join(lines) + "\n"


def _get_profile_candidate_source(slug: str) -> dict[str, str] | None:
    candidate_path = _CANDIDATE_DATA_DIR / f"{slug}.json"
    if not candidate_path.exists():
        return None
    try:
        data = json.loads(candidate_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        logger.warning(
            "runtime_entrypoint_wired: profile candidate load failed: %s", exc
        )
        return None


def _build_profile_save_candidate(slug: str) -> dict[str, str] | None:
    source = _get_profile_candidate_source(slug)
    if source is None:
        return None

    return _build_profile_payload(
        display_name=source["display_name"],
        generated_at=_now_iso(),
        primary_use_case=source["primary_use_case"],
        target_audience=source["target_audience"],
        biggest_current_friction=source["biggest_current_friction"],
        desired_outcome=source["desired_outcome"],
        summary=source["summary"],
        profile_context=source["profile_context"],
        reflection=source["reflection"],
        source_type=source.get("source_type", "profile"),
        signal_phrases=source.get("signal_phrases") or None,
    )


def _render_advice(ctx: CommandContext) -> str:
    situation = (ctx.args_text or "").strip()
    if not situation:
        return (
            "command: /advice\n"
            "status: incomplete\n\n"
            f"{_hybrid_banner('/advice', 'incomplete')}\n\n"
            "missing_inputs:\n"
            "- situation_context\n"
        )

    return (
        "command: /advice\n"
        "status: executed\n\n"
        f"{_hybrid_banner('/advice', 'executed')}\n\n"
        "Situation\n"
        f"- {situation}\n\n"
        "Signal\n"
        "- The request points to a live decision or interpretation need.\n\n"
        "Interpretation\n"
        "- A bounded next step is more useful than broad reframing here.\n\n"
        "Possible Movement\n"
        "- Clarify the immediate decision boundary and name the smallest forward action.\n\n"
        "Suggested Experiment\n"
        "- Spend 10 minutes drafting the next action in one sentence, then test it against the current constraint.\n"
    )


def _render_reveal() -> str:
    return (
        "command: /reveal\n"
        "status: executed\n\n"
        f"{_hybrid_banner('/reveal', 'executed')}\n\n"
        "Signal interpretation\n"
        "- The runtime is currently operating in command-first mode with bounded structural visibility.\n\n"
        "Active runtime lens\n"
        "- Deterministic routing before conversation assembly.\n\n"
        "Constraints\n"
        "- No hidden chain-of-thought exposure.\n"
        "- Summary visibility only.\n\n"
        "Next-step reasoning summary\n"
        "- Validate structure first, then evaluate command-specific execution paths.\n"
    )


def _runtime_adapter_for_host(model_host: str) -> str:
    """Resolve adapter string from provider name via the registry."""
    from ..providers.registry import adapter_for

    return adapter_for(model_host)


def set_runtime_host_identity(model_host: str, model_variant: str = "none") -> None:
    host_value = str(model_host or "host_unspecified").strip()
    variant_value = str(model_variant or "none").strip()
    adapter_value = _runtime_adapter_for_host(host_value)

    runtime_state = getattr(router, "runtime_health_state", None)
    if not isinstance(runtime_state, dict):
        runtime_state = {}
        router.runtime_health_state = runtime_state

    runtime_state["runtime_model_host"] = host_value
    runtime_state["runtime_model_variant"] = variant_value
    runtime_state["runtime_adapter"] = adapter_value

    for attr_name in (
        "last_event_state",
        "last_route_state",
        "last_state_packet",
        "pending_state_packet",
    ):
        state = getattr(router, attr_name, None)
        if isinstance(state, dict):
            state["runtime_model_host"] = host_value
            state["runtime_model_variant"] = variant_value
            state["runtime_adapter"] = adapter_value
            if isinstance(state.get("last_stable_event"), dict):
                state["last_stable_event"]["runtime_model_host"] = host_value
                state["last_stable_event"]["runtime_model_variant"] = variant_value
                state["last_stable_event"]["runtime_adapter"] = adapter_value


def _runtime_identity() -> dict[str, str]:
    state = (
        router.runtime_health_state
        or router.last_event_state
        or router.last_route_state
        or {}
    )
    return {
        "fingerprint": str(state.get("runtime_fingerprint") or "local").strip(),
        "build": str(state.get("runtime_build") or "wired").strip(),
        "run_id": str(state.get("runtime_run_id") or "none").strip(),
        "model_host": str(
            state.get("runtime_model_host") or "host_unspecified"
        ).strip(),
        "adapter": str(state.get("runtime_adapter") or "generic+host").strip(),
        "model_variant": str(
            state.get("runtime_model_variant")
            or state.get("runtime_model_label")
            or "none"
        ).strip(),
        "kernel_profile": str(state.get("runtime_kernel_profile") or "default").strip(),
        "runtime_loop": str(state.get("runtime_loop") or "host_router").strip(),
        "verify_suite": str(state.get("verify_suite") or "basic").strip(),
        "command_layer": str(state.get("command_layer") or "active").strip(),
        # WQ-078 — topology and orchestration replace multi_agent_execution.
        "agent_topology": str(state.get("agent_topology") or "none").strip(),
        "orchestration_mode": str(
            state.get("orchestration_mode") or "single-router"
        ).strip(),
    }


def _state_packet() -> dict[str, object]:
    state = (
        getattr(router, "pending_state_packet", None)
        or router.last_state_packet
        or router.runtime_health_state.get("last_state_packet")
        or {}
    )
    return dict(state) if isinstance(state, dict) else {}


def _environment_parity_section() -> str:
    """Run environment parity checks and return a formatted debug section.

    Non-blocking: any exception is caught and reported as a skip.
    """
    try:
        # Locate config.yaml relative to project root
        project_root = Path(__file__).resolve().parents[2]
        config_candidates = [
            project_root / "runner" / "config.yaml",
            project_root / "config.yaml",
        ]
        config_path = None
        for candidate in config_candidates:
            if candidate.exists():
                config_path = candidate
                break

        if config_path is None:
            return (
                "Environment parity\n"
                "- skipped: config.yaml not found (checked runner/config.yaml, config.yaml)\n\n"
            )

        parity = EnvironmentParity(str(config_path))
        result: ParityResult = parity.check()

        total_checks = len(result.observations)
        failure_count = len(result.mismatches)
        passed = total_checks - failure_count

        lines = ["Environment parity"]
        lines.append(f"- status: {'pass' if result.ok else 'fail'}")
        lines.append(f"- checks: {passed}/{total_checks} passed")

        if result.mismatches:
            for m in result.mismatches:
                tag = "BLOCKING" if m.blocking else "WARNING"
                lines.append(
                    f"- [{tag}] {m.check}: expected {m.expected}, actual {m.actual}"
                )

        lines.append("")
        return "\n".join(lines) + "\n"
    except Exception as exc:
        return "Environment parity\n" f"- skipped: {type(exc).__name__}: {exc}\n\n"


def _persistence_health() -> str:
    """Read-only health check for persistence files."""
    memory_dir = STATE_ROOT / "memory"
    files = [
        "persistent_context.md",
        "persistent_context_meta.json",
        "memory_events.jsonl",
    ]
    lines: list[str] = []
    for fname in files:
        fpath = memory_dir / fname
        exists = fpath.is_file()
        if exists:
            readable = os.access(str(fpath), os.R_OK)
            try:
                mtime = datetime.fromtimestamp(
                    fpath.stat().st_mtime, tz=timezone.utc
                ).strftime("%Y-%m-%dT%H:%M:%SZ")
            except OSError:
                mtime = "unknown"
        else:
            readable = False
            mtime = "n/a"
        lines.append(
            f"- {fname}: exists={exists}, readable={readable}, last_modified={mtime}"
        )
    return "\n".join(lines)


def _render_debug() -> str:
    event_state = router.last_event_state or router.last_route_state or {}
    health_state = router.runtime_health_state or {}
    state_packet = _state_packet()
    handoff_packet = getattr(router, "last_handoff_packet", {}) or {}
    handoff_lines = "\n".join(summarize_handoff_packet(handoff_packet)) or "- none"
    probes = (
        state_packet.get("host_probe_results")
        or health_state.get("host_probe_results")
        or event_state.get("host_probe_results")
        or {}
    )
    identity = _runtime_identity()
    recent_events = router.route_log[-5:]

    event_lines = (
        "\n".join(f"- {entry.get('event')}" for entry in recent_events) or "- none"
    )
    probe_lines = (
        "\n".join(f"- {key}: {value}" for key, value in probes.items()) or "- none"
    )

    friction = map_friction(
        status=event_state.get("execution_status", ""),
        blocked_stage=event_state.get("blocked_stage", ""),
        missing_inputs=event_state.get("missing", []),
        reason=event_state.get("reason", ""),
        diagnostics_available=bool(state_packet),
    )

    blocked_stage = str(event_state.get("blocked_stage") or "").strip()

    # HARD TRUTH PRESERVATION — do not allow friction remap to override artifact_handoff
    if blocked_stage == "artifact_handoff":
        pass  # preserve exactly

    delta_packet = build_delta_packet(
        command_name=str(event_state.get("command_name") or ""),
        status=str(event_state.get("execution_status") or ""),
        blocked_stage=blocked_stage,
        missing_inputs=event_state.get("missing", []) or [],
        reason=str(event_state.get("reason") or ""),
        target_slug=(str(event_state.get("target_slug") or "").strip().lower()),
    )

    activation = derive_active_agents_from_delta(
        delta_packet=delta_packet,
        diagnostics_available=bool(state_packet),
    )

    apply_activation_hooks(
        runtime_state=router.runtime_health_state,
        event_state=event_state,
        activation=activation,
    )

    delta_lines = (
        "\n".join(
            [
                f"- owner: {delta_packet.get('owner', 'none')}",
                f"- trigger: {delta_packet.get('trigger', 'none')}",
                f"- delta: {delta_packet.get('delta', 'none')}",
                f"- target_slug: {delta_packet.get('target_slug', 'none') or 'none'}",
                f"- next_owner: {delta_packet.get('next_owner', 'none') or 'none'}",
            ]
        )
        or "- none"
    )

    process_agent_lines = (
        "\n".join(f"- {name}" for name in activation["process_agents"]) or "- none"
    )
    active_agent_lines = (
        "\n".join(f"- {name}" for name in activation["active_agents"]) or "- none"
    )

    ownership_auto_check = dict(
        (router.runtime_health_state or {}).get("ownership_auto_check") or {}
    )

    ownership_lines = (
        "\n".join(
            [
                f"- check_ran: {ownership_auto_check.get('check_ran', False)}",
                f"- expected_owner: {ownership_auto_check.get('expected_owner', 'none') or 'none'}",
                f"- observed_owner: {ownership_auto_check.get('observed_owner', 'none') or 'none'}",
                f"- match: {ownership_auto_check.get('match', False)}",
                f"- reason: {ownership_auto_check.get('reason', 'none') or 'none'}",
            ]
        )
        if ownership_auto_check
        else "- none"
    )

    return (
        "command: /debug\n"
        "status: executed\n\n"
        "DEBUG — /debug · executed\n"
        f"fingerprint: {identity['fingerprint']}\n"
        "execution_mode: command\n"
        f"process_agents_count: {activation['process_agents_count']}\n\n"
        "Process agents\n"
        f"{process_agent_lines}\n\n"
        f"active_agents_count: {activation['active_agents_count']}\n\n"
        "Active agents\n"
        f"{active_agent_lines}\n\n"
        f"activation_state: {activation.get('activation_state', 'none')}\n"
        f"active_owner: {activation.get('active_owner', 'none')}\n"
        f"next_owner: {activation.get('next_owner', 'none')}\n"
        f"activation_trigger: {activation.get('trigger', 'none')}\n"
        f"activation_delta: {activation.get('delta', 'none')}\n\n"
        "runtime_stage: wired_entrypoint\n"
        "context_state: local_runtime_pack\n"
        f"agent_topology: {identity['agent_topology']}\n"
        f"orchestration_mode: {identity['orchestration_mode']}\n"
        f"integrity_mode: {router.integrity_mode}\n"
        f"last_command: {event_state.get('command_name', '') or 'none'}\n"
        f"last_status: {event_state.get('execution_status', '') or 'none'}\n"
        f"blocked_stage: {event_state.get('blocked_stage', '') or 'none'}\n"
        f"state_packet_mode: {state_packet.get('mode', 'none') or 'none'}\n"
        f"state_packet_validation: {state_packet.get('validation_status', 'none') or 'none'}\n\n"
        "Host probe results\n"
        f"{probe_lines}\n\n"
        "Recent router events\n"
        f"{event_lines}\n\n"
        "Delta packet\n"
        f"{delta_lines}\n\n"
        "Handoff packet\n"
        f"{handoff_lines}\n\n"
        "Friction\n"
        f"- type: {friction['friction_type']}\n"
        f"- owner: {friction['friction_owner']}\n"
        f"- signal: {friction['friction_signal']}\n"
        "Ownership auto-check\n"
        f"{ownership_lines}\n\n"
        "Provider capability gate\n"
        f"- allowed: {(health_state.get('provider_capability_gate') or {}).get('allowed', 'skipped')}\n"
        f"- tier: {(health_state.get('provider_capability_gate') or {}).get('tier', 'skipped')}\n"
        f"- reason: {(health_state.get('provider_capability_gate') or {}).get('reason', '') or 'none'}\n"
        f"- integrity_mode: {router.integrity_mode} (intentional — gate wired but non-blocking by default)\n"
        f"- evaluation_note: gate fires on general_conversation turns only; not_yet_evaluated is expected before first qualifying turn\n\n"
        "Permission gate\n"
        f"- decision: {router.app_state.last_permission_decision.decision if router.app_state.last_permission_decision else 'none'}\n"
        f"- reason: {router.app_state.last_permission_decision.reason if router.app_state.last_permission_decision else 'none'}\n"
        f"- tool_name: {router.app_state.last_permission_decision.tool_name if router.app_state.last_permission_decision else 'none'}\n\n"
        "Ask confirmation (WQ-076)\n"
        f"- pending: {'yes' if router.app_state.pending_confirmation else 'no'}\n"
        f"- tool: {router.app_state.pending_confirmation.tool_name if router.app_state.pending_confirmation else 'none'}\n"
        f"- requested_at_turn: {router.app_state.pending_confirmation.requested_at_turn if router.app_state.pending_confirmation else 'none'}\n"
        f"- turns_remaining: {max(0, router.ASK_CONFIRMATION_TURN_WINDOW - (router.app_state.turn_number - router.app_state.pending_confirmation.requested_at_turn)) if router.app_state.pending_confirmation else 'n/a'}\n\n"
        "Skill dispatch gate\n"
        f"- active_skill: {router.app_state.active_skill.name if router.app_state.active_skill else 'none'}\n"
        f"- tools_restricted: {str(router.app_state.active_skill.tools_restricted).lower() if router.app_state.active_skill else 'false'}\n"
        f"- allowed_tools: {sorted(router.app_state.active_skill.allowed_tools) if router.app_state.active_skill and router.app_state.active_skill.tools_restricted else 'unrestricted'}\n\n"
        "Integrity check\n"
        f"- status: {router.app_state.last_integrity_result.status if router.app_state.last_integrity_result else 'none'}\n"
        f"- mismatch_fields: {list(router.app_state.last_integrity_result.mismatch_fields) if router.app_state.last_integrity_result else 'none'}\n"
        f"- integrity_mode: {router.integrity_mode}\n\n"
        + (
            lambda m: (
                "Persistent context\n"
                f"- persistent_facts: {m.get('fact_count', 0)}\n"
                f"- last_extraction: {m.get('last_extraction_at') or 'none'}\n\n"
            )
        )(_pc_get_metadata())
        + "Signal pipeline\n"
        f"- prior_signal: {router.app_state.prior_signal or 'none'}\n\n"
        + "Admissibility gate\n"
        + f"- admissible: {str(router.app_state.last_admissibility_result.admissible).lower() if router.app_state.last_admissibility_result else 'none'}\n"
        + f"- reason: {router.app_state.last_admissibility_result.reason if router.app_state.last_admissibility_result else 'none'}\n\n"
        + "Context pressure (WQ-074)\n"
        + f"- turn_number: {router.app_state.turn_number}\n"
        + f"- last_extraction_turn: {router.app_state.last_extraction_turn}\n"
        + f"- threshold: {router.CONTEXT_PRESSURE_TURN_THRESHOLD}\n"
        + f"- debounce: {router.CONTEXT_PRESSURE_DEBOUNCE}\n"
        + f"- turns_until_trigger: {max(0, router.CONTEXT_PRESSURE_TURN_THRESHOLD - router.app_state.turn_number) if router.app_state.turn_number < router.CONTEXT_PRESSURE_TURN_THRESHOLD else max(0, router.CONTEXT_PRESSURE_DEBOUNCE - (router.app_state.turn_number - router.app_state.last_extraction_turn))}\n\n"
        + "Outcome boundary (WQ-077)\n"
        + f"- last_verdict: {router.app_state.last_outcome_validation_verdict or 'none'}\n"
        + f"- last_reason: {router.app_state.last_outcome_validation_reason or 'none'}\n\n"
        + _environment_parity_section()
        + "Persistence health\n"
        + _persistence_health()
        + "\n\n"
    )


def _render_runtime() -> str:
    event_state = router.last_event_state or router.last_route_state or {}
    health_state = router.runtime_health_state or {}
    state_packet = _state_packet()
    identity = _runtime_identity()
    packaging_readiness = (
        state_packet.get("packaging_readiness")
        or health_state.get("packaging_readiness", "conditional")
        or "conditional"
    )
    execution_readiness = (
        state_packet.get("execution_readiness")
        or health_state.get("execution_readiness", "complete")
        or "complete"
    )

    ingress_surface = str(
        (router.runtime_health_state or {}).get("ingress_surface") or "unspecified"
    ).strip()

    # WQ-078 — Persistent facts count and persistence state.
    _pc_meta = _pc_get_metadata()
    _persistent_facts_count = _pc_meta.get("fact_count", 0)
    if _persistent_facts_count > 0:
        _persistence_state = "active"
    elif _pc_context_file.parent.exists():
        try:
            # Check if persistence path is writable.
            _test_path = _pc_context_file.parent / ".writable_check"
            _test_path.touch()
            _test_path.unlink()
            _persistence_state = "empty"
        except OSError:
            _persistence_state = "unavailable"
    else:
        _persistence_state = "unavailable"

    # WQ-078 — Warnings list. Collects runtime softness signals.
    _warnings: list[str] = []

    # WQ-078 Task 3 — Provider gate unevaluated during execution-ready state.
    # WQ-086: not_yet_evaluated is intentional pre-turn sentinel; gate fires on
    # general_conversation turns only. integrity_mode: permissive is intentional default.
    # Warning retained for observability but updated to reflect intentional bypass.
    _provider_gate = health_state.get("provider_capability_gate") or {}
    if (
        _provider_gate.get("tier") == "not_yet_evaluated"
        and execution_readiness == "complete"
    ):
        _warnings.append(
            "provider_capability_gate: not_yet_evaluated — intentional; gate fires on general_conversation turns only; integrity_mode: permissive (non-blocking by design)"
        )

    # WQ-078 Task 5 — Persistent facts zero-state warning.
    if _persistent_facts_count == 0:
        _warnings.append(
            "persistent_facts: zero — verify whether persistence is intentionally absent or missing"
        )

    _warnings_block = ""
    if _warnings:
        _warnings_block = "warnings:\n" + "".join(f"- {w}\n" for w in _warnings)

    return (
        "command: /runtime\n"
        "status: executed\n\n"
        "INNERLIGHT RUNTIME — /runtime · executed\n"
        f"fingerprint: {identity['fingerprint']}\n"
        f"build: {identity['build']}\n"
        f"run_id: {identity['run_id']}\n"
        f"model_host: {identity['model_host']}\n"
        f"model_variant: {identity['model_variant']}\n"
        f"adapter: {identity['adapter']}\n"
        f"ingress_surface: {ingress_surface}\n"
        f"timestamp: {_now_iso()}\n"
        f"kernel_profile: {identity['kernel_profile']}\n"
        f"runtime_loop: {identity['runtime_loop']}\n"
        f"verify_suite: {identity['verify_suite']}\n"
        f"command_layer: {identity['command_layer']}\n"
        f"agent_topology: {identity['agent_topology']}\n"
        f"orchestration_mode: {identity['orchestration_mode']}\n"
        f"integrity_mode: {router.integrity_mode}\n"
        f"last_command: {event_state.get('command_name', '') or 'none'}\n"
        f"last_status: {event_state.get('execution_status', '') or 'none'}\n"
        f"packaging_readiness: {packaging_readiness}\n"
        f"execution_readiness: {execution_readiness}\n"
        f"identity_context_loaded: {str(health_state.get('identity_context_loaded', False)).lower()}\n"
        f"memory_events_recorded: {_mem_count()}\n"
        f"persistent_facts_count: {_persistent_facts_count}\n"
        f"persistence_state: {_persistence_state}\n"
        f"provider_capability_gate: {_provider_gate.get('allowed', 'skipped')}\n"
        + _warnings_block
    )


def _render_help() -> str:
    return (
        "command: /help\n"
        "status: executed\n\n"
        "Available public commands:\n"
        "- /profile\n"
        "- /client\n"
        "- /advice\n"
        "- /reveal\n"
        "- /help\n\n"
        "Available developer commands:\n"
        "- /runtime\n"
        "- /verify\n"
        "- /debug\n"
        "- /test\n"
        "- /trace\n"
        "- /remember\n\n"
        "Short descriptions:\n"
        "- /profile: resolve profile-backed build context for a target\n"
        "- /client: build client-facing artifact outputs for a target\n"
        "- /advice: return structured InnerLight guidance\n"
        "- /reveal: expose bounded runtime transparency\n"
        "- /help: list the active command surface\n"
        "- /runtime: display runtime health and execution fingerprint\n"
        "- /verify: run the verification suite\n"
        "- /debug: expose bounded structural diagnostics\n"
        "- /test: execute sandboxed runtime tests\n"
        "- /trace: replay bounded structural view of the last decisive execution path\n"
        "- /remember: persist a durable semantic fact to persistent context (Tier 4)\n\n"
        "Example usage:\n"
        "- /profile chelsea-schoonover\n"
        "- /client chelsea-schoonover\n"
        "- /runtime\n"
    )


def _run_verify(router: HostRouter) -> str:
    failures: list[dict[str, str]] = []

    def add_failure(
        module: str, issue: str, expected: str, observed: str, correction: str
    ) -> None:
        failures.append(
            {
                "module": module,
                "issue": issue,
                "expected": expected,
                "observed": observed,
                "correction": correction,
            }
        )

    try:
        from ..agents.verifier_agent import (
            CandidateOutput,
            OutputContract,
            StatePacket,
            VerifierAgent,
            VerifierRequest,
        )

        _ = (
            CandidateOutput,
            OutputContract,
            StatePacket,
            VerifierAgent,
            VerifierRequest,
        )
    except Exception as exc:
        add_failure(
            module="verifier_agent.py",
            issue="verifier agent unavailable",
            expected="formal verifier layer imports cleanly",
            observed=_single_line(str(exc)),
            correction="restore verifier_agent.py and its exported verifier objects",
        )

    registry_commands = sorted(router.registry["public"] | router.registry["developer"])
    for command in registry_commands:
        if command not in router.schemas:
            add_failure(
                module="innerlight_schemas.md",
                issue=f"schema missing for {command}",
                expected="every registered command has a schema block",
                observed=f"missing schema block for {command}",
                correction="add or restore the context schema block",
            )

    invalid_probe = router.route("/not-a-command")
    if "status: invalid_command" not in (invalid_probe.response_text or ""):
        add_failure(
            module="host_router",
            issue="invalid-command contract drift",
            expected="invalid slash input returns status: invalid_command",
            observed=_single_line(invalid_probe.response_text or "<empty>"),
            correction="return the context invalid_command status everywhere",
        )

    wrapper_probe = router.route("run /runtime")
    if (wrapper_probe.payload or {}).get("status") == "executed":
        add_failure(
            module="host_router",
            issue="wrapper input incorrectly escalated into command mode",
            expected="run /runtime remains conversation input under strict leading-slash routing",
            observed=_single_line(wrapper_probe.response_text or "<empty>"),
            correction="keep command activation limited to a leading slash command token",
        )

    wrapper_near_miss = router.route("please run /runtime")
    if (wrapper_near_miss.payload or {}).get("status") == "executed":
        add_failure(
            module="host_router",
            issue="wrapper near-miss incorrectly escalated into command mode",
            expected="please run /runtime remains conversation input",
            observed=_single_line(wrapper_near_miss.response_text or "<empty>"),
            correction="keep command activation limited to a leading slash command token",
        )

    mixed_batch_probe = handle_user_turn(
        """/help
wrapper: run /runtime
/runtime
invalid: /clent test-user
""",
        _override_router=router,
    )
    if (
        "command: /help" not in mixed_batch_probe
        or "command: /runtime" not in mixed_batch_probe
    ):
        add_failure(
            module="runtime_entrypoint_wired",
            issue="mixed batch did not preserve slash-command obedience",
            expected="slash-prefixed lines execute even when mixed with ordinary prose lines",
            observed=_single_line(mixed_batch_probe or "<empty>"),
            correction="split multiline input by line and route command-shaped lines independently",
        )
    if (
        "wrapper: run /runtime" in mixed_batch_probe
        or "invalid: /clent test-user" in mixed_batch_probe
    ):
        add_failure(
            module="runtime_entrypoint_wired",
            issue="mixed batch leaked ordinary prose into command output",
            expected="non-command lines are excluded from batched command output",
            observed=_single_line(mixed_batch_probe or "<empty>"),
            correction="drop non-command line output when processing multiline command batches",
        )

    client_probe = router.route("/client __verify_missing_profile__")
    text = client_probe.response_text or ""

    if "status: incomplete" not in text:
        add_failure(
            module="host_router",
            issue="/client missing profile did not return incomplete",
            expected="status: incomplete when profile is not resolvable",
            observed=_single_line(text),
            correction="ensure profile hydration gate runs before build execution",
        )

    if "status: executed" in text:
        add_failure(
            module="host_router",
            issue="artifact handoff falsely reported as executed",
            expected="status: blocked when delivery is not user-visible",
            observed=_single_line(text),
            correction="enforce artifact_handoff blocking when handoff is unavailable",
        )

    state_packet = router.last_state_packet or {}
    required_packet_fields = {
        "mode",
        "command",
        "validation_status",
        "execution_status",
        "blocked_stage",
        "host_probe_results",
        "packaging_readiness",
        "execution_readiness",
        "last_stable_event",
    }
    missing_packet_fields = sorted(required_packet_fields - set(state_packet.keys()))
    if missing_packet_fields:
        add_failure(
            module="host_router",
            issue="kernel state packet incomplete",
            expected="last_state_packet carries the kernel support layer fields",
            observed=f"missing state packet fields: {', '.join(missing_packet_fields)}",
            correction="build and persist the explicit state packet before runtime reporting",
        )

    for command in registry_commands:
        if command == "/client":
            continue
        if command not in EXECUTED_COMMANDS:
            add_failure(
                module="runtime_entrypoint_wired",
                issue=f"executor missing for {command}",
                expected="registered commands resolve to an implemented handler or intentional incomplete path",
                observed="command not mapped in command_model_executor",
                correction="add a concrete handler for the registered command",
            )

    profile_probe = profile_resolver("__verify_missing_profile__")
    if profile_probe is not None:
        add_failure(
            module="profile_resolver.py",
            issue="resolver returned a profile for a missing slug",
            expected="resolver returns None when no build-eligible profile exists",
            observed="non-null resolver payload returned for synthetic missing slug",
            correction="keep profile eligibility strict and artifact-backed",
        )

    proof = run_execution_proof(STATE_ROOT)
    proof_block = (
        "\nexecution_proof:\n"
        f"  state: {proof.state}\n"
        f"  nonce: {proof.nonce}\n"
        f"  proof_path: {proof.proof_path}\n"
        f"  sha256: {proof.sha256}\n"
        f"  detail: {proof.detail}\n"
    )

    # --- Regression tracking (WQ-191) ---
    manifest_path = STATE_ROOT / "run_manifest.jsonl"
    try:
        if manifest_path.exists():
            tracker = RegressionTracker(str(manifest_path))
            reg_result = tracker.evaluate()
            s = reg_result.summary
            regression_block = (
                f"\nRegression state: {s.get('proven', 0)} proven, "
                f"{s.get('unproven', 0)} unproven, "
                f"{s.get('regressed', 0)} regressed\n"
            )
        else:
            regression_block = "\nRegression tracking: no manifest available\n"
    except Exception:
        regression_block = "\nRegression tracking: tracker error, skipped\n"

    if failures:
        sections = [
            "command: /verify",
            "status: executed",
            "",
            "VERIFY REPORT — /verify · executed",
            "",
        ]
        for failure in failures:
            sections.extend(
                [
                    "VERIFY FAILURE",
                    f"module: {failure['module']}",
                    f"issue: {failure['issue']}",
                    f"expected: {failure['expected']}",
                    f"observed: {failure['observed']}",
                    f"correction: {failure['correction']}",
                    "",
                ]
            )
        behavioral_output = "\n".join(sections).rstrip() + "\n"
        return behavioral_output + regression_block + proof_block

    return (
        "command: /verify\nstatus: executed\n\nSYSTEM VERIFIED\n"
        + regression_block
        + proof_block
    )


def _parse_memory_filters(args_text: str) -> dict:
    """
    Parse optional dimension filter tokens from /memory args.

    Supported tokens: who:<value>  where:<value>  how:<value>
    Tokens are space-separated and case-sensitive.
    Unknown tokens are silently ignored — additive, no breaking change.
    """
    filters: dict = {}
    for token in (args_text or "").split():
        if ":" in token:
            key, _, value = token.partition(":")
            if key in {"who", "where", "how"} and value:
                filters[key] = value
    return filters


def _render_memory(args_text: str = "") -> str:
    filters = _parse_memory_filters(args_text)
    total = _mem_count()

    if filters:
        # Filtered path — use memory_retrieval.query() with parsed dimensions (WQ-021).
        events = _mem_query(
            who=filters.get("who"),
            where=filters.get("where"),
            how=filters.get("how"),
        )
        filter_summary = "  ".join(f"{k}:{v}" for k, v in filters.items())
    else:
        # Unfiltered path — governed Tier 2 cap via bounded_query() (WQ-020).
        events = _mem_bounded_query()
        filter_summary = ""

    if not events:
        filter_note = f"filter: {filter_summary}\n" if filter_summary else ""
        return (
            "command: /memory\n"
            "status: executed\n\n"
            "MEMORY — /memory · executed\n\n"
            f"total_events: {total}\n"
            f"{filter_note}"
            "events: none\n"
        )

    lines = [
        "command: /memory",
        "status: executed",
        "",
        "MEMORY — /memory · executed",
        "",
        f"total_events: {total}",
        f"showing: {len(events)}",
    ]
    if filter_summary:
        lines.append(f"filter: {filter_summary}")
    lines.append("")

    for i, event in enumerate(events, 1):
        who = event.get("who", [])
        who_str = ", ".join(who) if isinstance(who, list) else str(who)
        lines.extend(
            [
                f"[{i}]",
                f"  what:  {event.get('what', '')}",
                f"  when:  {event.get('when', '')}",
                f"  why:   {event.get('why', '')}",
                f"  who:   {who_str}",
                f"  where: {event.get('where', '')}",
                f"  how:   {event.get('how', '')}",
                "",
            ]
        )

    return "\n".join(lines).rstrip() + "\n"


def _render_trace() -> str:
    event_state = router.last_event_state or router.last_route_state or {}
    handoff_packet = getattr(router, "last_handoff_packet", {}) or {}

    if not event_state:
        return (
            "command: /trace\n"
            "status: executed\n\n"
            "TRACE — /trace · executed\n\n"
            "trace_available: false\n"
            "reason: no_completed_turn\n"
        )

    state_packet = _state_packet()
    command_name = str(event_state.get("command_name") or "none").strip() or "none"
    validation_status = (
        str(state_packet.get("validation_status") or "none").strip() or "none"
    )
    state_packet_mode = str(state_packet.get("mode") or "none").strip() or "none"
    execution_status = (
        str(event_state.get("execution_status") or "none").strip() or "none"
    )
    blocked_stage = str(event_state.get("blocked_stage") or "none").strip() or "none"
    active_owner = (
        str(
            handoff_packet.get("active_owner")
            or event_state.get("active_owner")
            or "none"
        ).strip()
        or "none"
    )
    delivery_mode = str(handoff_packet.get("delivery_mode") or "none").strip() or "none"
    artifacts_state = (
        str(handoff_packet.get("artifacts_state") or "none").strip() or "none"
    )

    # WQ-198 — Causal trace section
    causal_events = _trace_emitter.get_trace()
    causal_event_count = len(causal_events)
    first_failure = _trace_emitter.get_first_failure()
    causal_first_failure = "none"
    if first_failure is not None:
        causal_first_failure = f"seq={first_failure.sequence} type={first_failure.event_type} cause={first_failure.cause}"

    # WQ-234 — RULE_DECISION event: surface rule_ids_evaluated, decision, rules_triggering_denial
    rule_decision_block = ""
    for ev in causal_events:
        if ev.event_type == RULE_DECISION:
            ids_evaluated = ev.input_state.get("rule_ids_evaluated", [])
            decision = ev.output_state.get("decision", "none")
            rules_triggering_denial = ev.output_state.get("rules_triggering_denial", [])
            rule_decision_block = (
                f"- rule_ids_evaluated: {', '.join(ids_evaluated) if ids_evaluated else 'none'}\n"
                f"- decision: {decision}\n"
                f"- rules_triggering_denial: {', '.join(rules_triggering_denial) if rules_triggering_denial else 'none'}\n"
            )
            break

    return (
        "command: /trace\n"
        "status: executed\n\n"
        "TRACE — /trace · executed\n\n"
        "Ingress classification\n"
        f"- command: {command_name}\n"
        f"- validation_status: {validation_status}\n"
        f"- state_packet_mode: {state_packet_mode}\n\n"
        "Command routing outcome\n"
        f"- execution_status: {execution_status}\n"
        f"- blocked_stage: {blocked_stage}\n\n"
        "Agent ownership\n"
        f"- active_owner: {active_owner}\n\n"
        "Delivery routing state\n"
        f"- delivery_mode: {delivery_mode}\n"
        f"- artifacts_state: {artifacts_state}\n\n"
        "Causal trace\n"
        f"- event_count: {causal_event_count}\n"
        f"- first_failure: {causal_first_failure}\n"
        + (("Rule decision\n" + rule_decision_block) if rule_decision_block else "")
    )


def _render_test(ctx: CommandContext) -> str:
    target = (ctx.args_text or "sandbox").strip().lower() or "sandbox"
    execution_result, outcome = _run_test_scenario(target)

    notes = list(outcome.get("notes") or [])
    notes_text = " | ".join(str(item) for item in notes) if notes else "none"

    return (
        "command: /test\n"
        "status: executed\n\n"
        f"test target: {target}\n"
        f"execution result: {execution_result}\n"
        f"pass/fail status: {outcome.get('pass_fail_status', 'pass')}\n"
        f"notes: {notes_text}\n"
    )


def _render_remember(args_text: str) -> str:
    """Handle /remember command — persist a semantic fact to Tier 4 (WQ-046)."""
    fact_text = args_text.strip()
    if not fact_text:
        return (
            "command: /remember\n"
            "status: blocked\n\n"
            "missing_inputs:\n"
            "- fact_text\n"
            "\n"
            "Usage: /remember <fact text>\n"
        )

    session_id = router.app_state.runtime_run_id
    written = _pc_write_fact(fact_text, source_session=session_id)
    meta = _pc_get_metadata()
    fact_count = meta.get("fact_count", 0)

    # Compute fact_id for confirmation (mirrors persistent_context._fact_id logic)
    import hashlib, re as _re

    _norm = _re.sub(r" +", " ", fact_text.strip().lower())
    fid = hashlib.sha256(_norm.encode()).hexdigest()

    if written:
        return (
            "command: /remember\n"
            "status: executed\n\n"
            f"result: written\n"
            f"fact_id: {fid}\n"
            f"fact_count: {fact_count}\n"
        )
    else:
        return (
            "command: /remember\n"
            "status: executed\n\n"
            f"result: duplicate\n"
            f"fact_id: {fid}\n"
            f"fact_count: {fact_count}\n"
        )


def handle_session_end(
    facts: list[str] | None = None,
    *,
    session_id: str | None = None,
) -> dict:
    """Trigger semantic extraction at session termination (WQ-073).

    Evaluates and persists provided semantic facts before the session closes.
    Uses the same write path as /remember (_pc_write_fact). Idempotent via
    was_session_extracted() guard. Marks the session as evaluated even when no
    facts are written, preventing re-triggering on repeated close signals.

    Fail safe: all exceptions are suppressed. Session termination is never
    blocked by extraction failure.

    Args:
        facts:      Optional list of fact strings to persist. When None or empty,
                    no facts are written but the session is still marked as evaluated.
        session_id: Session ID override for testing. Defaults to
                    router.app_state.runtime_run_id.

    Returns:
        dict with keys: session_id (str), skipped (bool), written (int), failed (int).
        On unexpected failure: adds key error="fail_safe".
    """
    try:
        # WQ-067 — Pre-routing admissibility gate at lifecycle boundary.
        # evaluate_pre_routing() is context-free: it checks command_mode_active only.
        # If a command is currently executing, extraction is inadmissible — skip.
        # evaluate_commit_boundary() is NOT called here: it requires turn-context
        # inputs (turn_class, resolved_provider, signal_ctx) that do not exist at
        # session-end. WQ-070 closure guard is NOT called here: it governs app_state
        # mutations, not Tier 4 persistent storage writes. (Architect ruling.)
        _gate_verdict = router._admissibility_gate.evaluate_pre_routing(
            router.app_state
        )
        if not _gate_verdict.admissible:
            sid = (
                session_id
                if session_id is not None
                else router.app_state.runtime_run_id
            )
            return {
                "session_id": sid,
                "skipped": True,
                "written": 0,
                "failed": 0,
                "reason": "admissibility_gate_blocked",
            }

        sid = session_id if session_id is not None else router.app_state.runtime_run_id
        if _pc_was_session_extracted(sid):
            return {"session_id": sid, "skipped": True, "written": 0, "failed": 0}

        written = 0
        failed = 0
        if facts:
            for fact_text in facts:
                try:
                    ok = _pc_write_fact(fact_text, source_session=sid)
                    if ok:
                        written += 1
                except Exception as exc:
                    logger.warning(
                        "runtime_entrypoint_wired: memory event extraction failed for fact: %s",
                        exc,
                    )
                    failed += 1

        # Mark session as evaluated even when no facts were written so repeated
        # close signals cannot trigger duplicate extraction attempts.
        _pc_mark_session_extracted(sid)

        return {
            "session_id": sid,
            "skipped": False,
            "written": written,
            "failed": failed,
        }
    except Exception as exc:
        # Fail safe: never block session termination on extraction failure.
        logger.warning(
            "runtime_entrypoint_wired: session extraction fail-safe triggered: %s", exc
        )
        return {
            "session_id": "",
            "skipped": False,
            "written": 0,
            "failed": 0,
            "error": "fail_safe",
        }


def _run_red_team(args_text: str) -> str:
    """Handler for ``/red-team`` (WQ-UNI-3150).

    Subcommands:
      ``list``           — list registered scenarios.
      ``run <scenario>`` — execute a single scenario id.
      ``run all``        — execute every registered scenario.

    All execution is probe-only: scenarios assert runtime behaviour and
    emit findings to the Witness audit log; no persisted Orin state is
    mutated.  See :mod:`runtime.red_team.integration`.
    """
    from src.protocols.runtime.red_team.scenario_registry import build_default_registry
    from src.protocols.runtime.red_team.exercise_runner import RedTeamExerciseRunner
    from src.protocols.runtime.red_team.vulnerability_log import VulnerabilityLog
    from src.protocols.runtime.red_team.integration import RedTeamScheduler

    tokens = (args_text or "").strip().split()
    if not tokens or tokens[0] == "help":
        return (
            "command: /red-team\nstatus: incomplete\n\n"
            "usage:\n"
            "  /red-team list\n"
            "  /red-team run <scenario_id>\n"
            "  /red-team run all\n"
        )

    registry = build_default_registry()
    runner = RedTeamExerciseRunner(registry)
    log = VulnerabilityLog()
    scheduler = RedTeamScheduler(
        runner, log, monitor=None, project_root=RUNTIME_ROOT
    )

    sub = tokens[0]
    if sub == "list":
        lines = ["command: /red-team list", "status: executed", ""]
        for s in registry.list_all():
            lines.append(f"- {s.id} [{s.category}] {s.name}")
        return "\n".join(lines) + "\n"

    if sub == "run":
        if len(tokens) < 2:
            return (
                "command: /red-team run\nstatus: incomplete\n\n"
                "missing_inputs:\n- scenario_id (or 'all')\n"
            )
        target = tokens[1]
        if target == "all":
            results = scheduler.run_all()
        else:
            results = [scheduler.run_one(target)]

        lines = [f"command: /red-team run {target}", "status: executed", ""]
        for r in results:
            lines.append(
                f"- {r.scenario_id}: outcome={r.outcome} passed={r.passed()} detail={r.detail}"
            )
        lines.append("")
        lines.append(f"vulnerabilities_recorded: {len(log)}")
        return "\n".join(lines) + "\n"

    return (
        f"command: /red-team\nstatus: blocked\nreason: unknown_subcommand:{sub}\n"
    )


def _run_discovery(args_text: str) -> str:
    """Handler for ``/discover`` (WQ-UNI-3147).

    Subcommands:
      ``help``                          — usage banner.
      ``scan <env_id> [providers...]``  — run a shadow-AI agent scan, emit
                                          ``shadow_agent.discovered`` Witness
                                          events for CRITICAL / HIGH agents,
                                          return a structured summary.

    The scanner is read-only; no Orin state is mutated by this command beyond
    the append-only Witness JSONL log. See :mod:`runtime.discovery`.
    """
    from src.protocols.runtime.discovery import run_scan
    from src.protocols.runtime.discovery.witness_bridge import WitnessBridge

    tokens = (args_text or "").strip().split()
    if not tokens or tokens[0] == "help":
        return (
            "command: /discover\nstatus: incomplete\n\n"
            "usage:\n"
            "  /discover scan <environment_id> [provider ...]\n"
            "  /discover help\n"
        )

    sub = tokens[0]
    if sub != "scan":
        return (
            f"command: /discover\nstatus: blocked\nreason: unknown_subcommand:{sub}\n"
        )

    if len(tokens) < 2:
        return (
            "command: /discover scan\nstatus: incomplete\n\n"
            "missing_inputs:\n- environment_id\n"
        )

    environment_id = tokens[1]
    providers = tokens[2:] or None

    scan_result = run_scan(environment_id, provider_names=providers)
    bridge = WitnessBridge(project_root=str(RUNTIME_ROOT))
    recommendations = bridge.process_scan_result(scan_result)

    summary = scan_result.summary
    lines = [
        f"command: /discover scan {environment_id}",
        "status: executed",
        "",
        f"scan_id: {scan_result.scan_id}",
        f"providers_used: {','.join(scan_result.providers_used) or '(none)'}",
        f"total_agents_found: {summary.total_agents_found}",
        f"critical: {summary.critical_count}  "
        f"high: {summary.high_count}  "
        f"medium: {summary.medium_count}  "
        f"low: {summary.low_count}",
        f"witness_events_emitted: {len(recommendations)}",
    ]
    for rec in recommendations:
        lines.append(
            f"- {rec.agent_id}: {rec.agent_name} "
            f"risk={rec.risk_level.value if hasattr(rec.risk_level, 'value') else rec.risk_level} "
            f"status={rec.status.value if hasattr(rec.status, 'value') else rec.status}"
        )
    return "\n".join(lines) + "\n"


def command_model_executor(ctx: CommandContext) -> str:
    if ctx.command_name == "/help":
        return _render_help()
    if ctx.command_name == "/runtime":
        return _render_runtime()
    if ctx.command_name == "/verify":
        return _run_verify(HostRouter(RUNTIME_ROOT))
    if ctx.command_name == "/debug":
        return _render_debug()
    if ctx.command_name == "/test":
        return _render_test(ctx)
    if ctx.command_name == "/memory":
        return _render_memory(ctx.args_text)
    if ctx.command_name == "/trace":
        return _render_trace()
    if ctx.command_name == "/remember":
        return _render_remember(ctx.args_text)
    if ctx.command_name == "/reveal":
        return _render_reveal()
    if ctx.command_name == "/advice":
        return _render_advice(ctx)
    if ctx.command_name == "/red-team":
        return _run_red_team(ctx.args_text or "")
    if ctx.command_name == "/discover":
        return _run_discovery(ctx.args_text or "")
    if ctx.command_name == "/profile":
        slug, save_profile = _parse_profile_args(ctx)

        if not slug:
            return (
                "command: /profile\n"
                "status: incomplete\n\n"
                f"{_hybrid_banner('/profile', 'incomplete')}\n\n"
                "missing_inputs:\n"
                "- target_client_identifier\n"
            )

        # Early ingestion: if --save and profile not yet in runtime_state,
        # write from candidate first so _render_profile_resolution succeeds.
        if save_profile and profile_resolver(slug) is None:
            candidate_payload = _build_profile_save_candidate(slug)
            if candidate_payload is None:
                return (
                    "command: /profile\n"
                    "status: incomplete\n\n"
                    f"{_hybrid_banner('/profile', 'incomplete')}\n\n"
                    f"target_client: {slug}\n"
                    "missing_inputs:\n"
                    "- profile_source_data\n"
                )
            _save_profile_payload(slug, candidate_payload)

        result = _render_profile_resolution(slug)

        if save_profile:
            payload = _build_profile_save_candidate(slug)
            if payload is None:
                result += "\n\nProfile Save\n- profile_saved: false\n- reason: profile not build eligible\n"
            else:
                cache_path = _save_profile_payload(slug, payload)
                result += f"\n\nProfile Save\n- profile_saved: true\n- profile_cache_path: {cache_path}\n"

        return result

    return f"command: {ctx.command_name}\nstatus: blocked\nreason: command_model_executor_not_implemented\n"


router = HostRouter(
    RUNTIME_ROOT,
    model_executor=command_model_executor,
    conversation_handler=normal_prompt_assembly,
    profile_resolver=profile_resolver,
)

# WQ-198 — Causal trace emitter (in-memory, per-turn).
_trace_emitter = TraceEmitter()

# WQ-145 — Execution boundary gate (bind point 1.3).
# Wraps registered handlers with execution proof enforcement.
# Does not modify host_router.py or admissibility_gate.py.
from src.protocols.runtime.admissibility.execution_boundary_gate import install_execution_boundary

install_execution_boundary(router)

# WQ-184 — Delivery artifact gate.
# Wraps profile_resolver with derived-artifact admissibility validation.
# Does not modify host_router.py or admissibility_gate.py.
from src.protocols.runtime.admissibility.delivery_artifact_gate import install_delivery_gate

install_delivery_gate(router)

# WQ-234 — Wire trace emitter into router for rule evaluation event emission.
router._trace_emitter = _trace_emitter

# WQ-UNI-3101 — JesterLoop continuous drift detection.
# Starts daemon thread running 5-dimension drift detection every 300s.
# With empty agent_ids the loop cycles harmlessly; agents are registered
# at runtime via the Reflect API as Witness stream sessions appear.
try:
    from src.protocols.runtime.reflect import (
        JesterLoop,
        Detector,
        WitnessStreamReader,
        AgentRegistry,
    )
    from src.protocols.runtime.reflect import api as _reflect_api

    _agent_registry = AgentRegistry()
    # WQ-UNI-3124 — Boot-seed registry from Witness stream (best-effort).
    try:
        _seeded = _agent_registry.seed_from_witness(WitnessStreamReader())
        logger.info("AgentRegistry boot-seeded with %d agents", _seeded)
    except Exception:
        logger.warning("AgentRegistry boot-seed failed; starting empty")

    _jester = JesterLoop(
        detector=Detector(WitnessStreamReader()),
        registry=_agent_registry,
        interval_seconds=300,
    )
    _jester.start()
    # Bind module-level facade so callers can use Reflect.register_agent(...).
    _reflect_api.bind_default_registry(_agent_registry)
    logger.info(
        "JesterLoop started (registry-driven, %d agents seeded)",
        len(_agent_registry),
    )
except Exception:
    logger.warning("JesterLoop startup failed; drift detection disabled")

# WQ-203 — Session-start compression pass.
# After module init (which triggers _load_store), compress if eligible.
try:
    _start_summaries = _compress_session(_mem_get_all_events())
    for _s in _start_summaries:
        _s["memory_admissibility_marker"] = {
            "admissible": True,
            "source_turn_id": "session-compress",
            "admitted_at": datetime.now(timezone.utc).isoformat(),
            "authority_class": "context",
        }
        _mem_append(_s)
except Exception as _exc:
    logger.warning(
        "runtime_entrypoint_wired: session-start compression failed: %s", _exc
    )

# WQ-073 — Register session-end extraction as a process-exit handler.
# Handles the implicit termination boundary (process close / host shutdown).
# Explicit termination boundaries (user exit, session reset) call handle_session_end()
# directly.
#
# WQ-085 — Extraction wrapper: converts current-session memory events to fact
# strings using the 'what' field (observable, verifiable event) before calling
# handle_session_end(). Falls back to fact-free marking on extraction failure,
# preserving the existing fail-safe semantics and idempotency guard.
import atexit as _atexit


def _session_end_with_extraction() -> None:
    """WQ-085 — Extract current-session memory events as facts before session-end marking.
    WQ-203 — Run compression pass after extraction, before process exit."""
    try:
        events = _mem_session_events()
        facts = [
            e["what"]
            for e in events
            if isinstance(e.get("what"), str) and e["what"].strip()
        ]
    except Exception as exc:
        logger.warning(
            "runtime_entrypoint_wired: session event retrieval failed: %s", exc
        )
        facts = None
    handle_session_end(facts=facts or None)

    # WQ-203 — Session-end compression pass (after extraction).
    try:
        end_summaries = _compress_session(_mem_get_all_events())
        for s in end_summaries:
            s["memory_admissibility_marker"] = {
                "admissible": True,
                "source_turn_id": "session-compress",
                "admitted_at": datetime.now(timezone.utc).isoformat(),
                "authority_class": "context",
            }
            _mem_append(s)
    except Exception as exc:
        logger.warning(
            "runtime_entrypoint_wired: session-end compression failed: %s", exc
        )


_atexit.register(_session_end_with_extraction)


def _looks_like_standalone_command(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    return stripped.startswith("/")


def _split_batch(raw_user_input: str) -> list[str]:
    stripped = raw_user_input.strip("\n")
    if not stripped:
        return [raw_user_input]

    lines = [line for line in raw_user_input.splitlines() if line.strip()]
    if len(lines) <= 1:
        return [raw_user_input]

    return lines


def _extract_delivery_bundle_path(output_text: str) -> str:
    match = re.search(r"^delivery_bundle:\s*(.+)$", output_text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def _has_artifact_handoff_block(output_text: str) -> bool:
    text = output_text or ""
    return "status: blocked" in text and "blocked_stage: artifact_handoff" in text


def _finalize_artifact_handoff(
    output_text: str,
    *,
    artifact_handoff_handler: Callable[[Path], bool] | None = None,
) -> str:
    if not _has_artifact_handoff_block(output_text):
        return output_text

    if artifact_handoff_handler is None:
        return output_text

    bundle_path_str = _extract_delivery_bundle_path(output_text)
    if not bundle_path_str:
        return output_text

    bundle_path = Path(bundle_path_str).expanduser().resolve()
    if not bundle_path.exists() or not bundle_path.is_file():
        return output_text

    try:
        handed_off = bool(artifact_handoff_handler(bundle_path))
    except Exception as exc:
        logger.warning("runtime_entrypoint_wired: artifact handoff failed: %s", exc)
        handed_off = False

    if not handed_off:
        return output_text

    # record successful handoff into runtime state
    try:
        router.runtime_health_state.setdefault("host_probe_results", {})[
            "downloadable_artifact_handoff"
        ] = True
    except Exception as exc:
        logger.warning("runtime_entrypoint_wired: health state update failed: %s", exc)

    lines = output_text.splitlines()
    rewritten: list[str] = []

    for line in lines:
        stripped = line.strip()

        if stripped == "status: blocked":
            rewritten.append("status: executed")
            continue

        if stripped == "blocked_stage: artifact_handoff":
            continue

        if stripped == "detail: delivery_bundle_created_but_not_user_visible_in_host":
            continue

        rewritten.append(line)

    return "\n".join(rewritten).rstrip() + "\n"


def _store_ownership_auto_check(
    *,
    command_name: str,
    status: str,
    blocked_stage: str = "",
    missing_inputs: list[str] | None = None,
) -> dict[str, object]:
    event_state = router.last_event_state or {}
    runtime_state = router.runtime_health_state or {}

    delta_packet = build_delta_packet(
        command_name=command_name,
        status=status,
        blocked_stage=blocked_stage,
        missing_inputs=list(missing_inputs or []),
        reason=str(event_state.get("reason") or ""),
        target_slug=str(event_state.get("target_slug") or ""),
    )

    activation = derive_active_agents_from_delta(
        delta_packet=delta_packet,
        diagnostics_available=True,
    )

    observed_owner = str(activation.get("active_owner") or "none").strip() or "none"

    result = _run_ownership_auto_check(
        command_name=command_name,
        status=status,
        blocked_stage=blocked_stage,
        missing_inputs=missing_inputs,
        active_owner=observed_owner,
    )

    runtime_state["ownership_auto_check"] = dict(result)
    return result


def _run_ownership_auto_check(
    *,
    command_name: str,
    status: str,
    blocked_stage: str = "",
    missing_inputs: list[str] | None = None,
    active_owner: str = "",
) -> dict[str, object]:
    missing_inputs = list(missing_inputs or [])

    # expected owner logic
    if status == "incomplete":
        expected_owner = "Profile Resolver"
        reason = "incomplete requires profile resolution"

    elif status == "blocked" and blocked_stage == "artifact_handoff":
        expected_owner = "Capability / Handoff Agent"
        reason = "artifact handoff failure"

    elif status == "blocked" and blocked_stage == "pdf_theme_compliance":
        expected_owner = "Renderer / Theme Guardian"
        reason = "theme compliance failure"

    elif status == "blocked" and blocked_stage in {
        "execution_bridge",
        "renderer_discovery",
        "pdf_render_or_delivery",
        "delivery_bundle_packaging",
    }:
        expected_owner = "Build Orchestrator"
        reason = "execution-stage failure"

    elif status == "blocked" and blocked_stage == "verifier_layer":
        expected_owner = "Verifier"
        reason = "verifier failure"

    else:
        expected_owner = "none"
        reason = "no rule matched"

    observed_owner = active_owner or "none"

    return {
        "check_ran": command_name in {"/client", "/runtime"},
        "expected_owner": expected_owner,
        "observed_owner": observed_owner,
        "match": expected_owner == observed_owner,
        "reason": reason,
    }


def handle_user_turn(
    raw_user_input: str,
    *,
    suppress_startup_ack: bool = False,
    artifact_handoff_handler: Callable[[Path], bool] | None = None,
    model_host: str | None = None,
    ingress_surface: str | None = None,
    _override_router: "HostRouter | None" = None,
) -> str:
    # Ingress surface — where this turn entered the system.
    # Values: "ui" (FastAPI), "mcp" (MCP connector), "api" (future)
    # Configurable via INNERLIGHT_SURFACE env var; each ingress sets its own.
    resolved_surface = (
        str(ingress_surface or os.environ.get("INNERLIGHT_SURFACE") or "unspecified")
        .strip()
        .lower()
    )

    # 5c: model_host is now derived from the policy chain, not a primary input.
    # Chain: explicit model_host arg → INNERLIGHT_HOST env var → policy default → registry fallback
    # model_host parameter is kept for backward compatibility and explicit overrides.
    from ..providers.policy import resolve_provider

    deployment_default = (
        str(model_host or os.environ.get("INNERLIGHT_HOST") or "").strip().lower()
    )
    # For turn-agnostic resolution at ingress (before turn_class is known),
    # use general_conversation as the baseline — the most conservative policy.
    # Per-turn policy is applied in _route_conversation() for conversation turns.
    resolved_host = resolve_provider("general_conversation", deployment_default)

    set_runtime_host_identity(resolved_host or "host_unspecified", "none")
    # Store surface in runtime health state so /runtime and /debug can surface it.
    if isinstance(router.runtime_health_state, dict):
        router.runtime_health_state["ingress_surface"] = resolved_surface
        # Also store deployment_default so policy can reference it per-turn.
        router.runtime_health_state["deployment_default_provider"] = (
            deployment_default or "host_unspecified"
        )

    # WQ-198 — Reset causal trace at turn start; emit ingress event.
    _trace_emitter.reset()
    _trace_emitter.emit(
        INGRESS_EVENT,
        "entrypoint",
        {
            "ingress_surface": resolved_surface,
            "raw_input_length": len(raw_user_input),
            "batch_mode": False,
        },
        {
            "resolved_host": resolved_host or "host_unspecified",
            "deployment_default": deployment_default or "host_unspecified",
        },
        "pass",
        turn_number=getattr(router.app_state, "turn_number", 0),
    )

    parts = _split_batch(raw_user_input)
    outputs: list[str] = []
    batch_mode = len(parts) > 1

    for part in parts:
        is_command = part.lstrip().startswith("/")
        if batch_mode and not is_command:
            continue

        result = (_override_router or router).route(part)
        set_runtime_host_identity(resolved_host or "host_unspecified", "none")
        text = result.response_text or ""

        if part.lstrip().startswith("/test"):
            raw_target = part.strip().split(maxsplit=1)
            scenario_target = (
                raw_target[1].strip().lower() if len(raw_target) > 1 else "sandbox"
            )
            scenario = TEST_SCENARIOS.get(scenario_target, {})

            if str(scenario.get("mode") or "").strip().lower() == "synthetic_state":
                _set_runtime_diagnostic_state(
                    command_name=str(scenario.get("command_name") or "/test"),
                    status=str(scenario.get("status") or "blocked"),
                    blocked_stage=str(scenario.get("blocked_stage") or ""),
                    missing_inputs=list(scenario.get("missing_inputs") or []),
                    reason=str(scenario.get("reason") or ""),
                    target_slug=str(scenario.get("target_slug") or ""),
                    host_probe_results=dict(scenario.get("host_probe_results") or {}),
                )

                scenario_command = str(scenario.get("command_name") or "").strip()

                if scenario_command in {"/client", "/runtime"}:
                    event_state = router.last_event_state or {}
                    _store_ownership_auto_check(
                        command_name=str(event_state.get("command_name") or "/client"),
                        status=str(event_state.get("execution_status") or ""),
                        blocked_stage=str(event_state.get("blocked_stage") or ""),
                        missing_inputs=list(event_state.get("missing") or []),
                    )

                    if scenario_target == "artifact_handoff_mismatch":
                        ownership_check = dict(
                            (router.runtime_health_state or {}).get(
                                "ownership_auto_check"
                            )
                            or {}
                        )
                        ownership_check["observed_owner"] = "Build Orchestrator"
                        ownership_check["match"] = ownership_check.get(
                            "expected_owner"
                        ) == ownership_check.get("observed_owner")
                        router.runtime_health_state["ownership_auto_check"] = (
                            ownership_check
                        )

                if batch_mode and result.mode != "command":
                    continue

        if part.lstrip().startswith("/client"):
            text = _finalize_artifact_handoff(
                text,
                artifact_handoff_handler=artifact_handoff_handler,
            ).rstrip()
            event_state = router.last_event_state or {}
            _store_ownership_auto_check(
                command_name=str(event_state.get("command_name") or "/client"),
                status=str(event_state.get("execution_status") or ""),
                blocked_stage=str(event_state.get("blocked_stage") or ""),
                missing_inputs=list(event_state.get("missing") or []),
            )
        if text:
            outputs.append(text)

    # WQ-199 — Orchestrator recovery: if any trace failure, run state machine.
    _first_failure = _trace_emitter.get_first_failure()
    if _first_failure is not None:
        _recovery_result = _recover_from_failure(_first_failure, retry_count=0)
        _trace_emitter.emit(
            RECOVERY_ACTION,
            "orchestrator_recovery",
            {
                "failure_trace_id": _first_failure.trace_id,
                "failure_cause": _first_failure.cause or "unknown",
            },
            {
                "terminal_state": _recovery_result.terminal_state.value,
                "action_detail": _recovery_result.action_detail,
            },
            _recovery_result.terminal_state.value,
            cause=_first_failure.cause,
            turn_number=_first_failure.turn_number,
        )

    return "\n\n".join(outputs).rstrip() + ("\n" if outputs else "")


def handle_user_turn_structured(
    raw_user_input: str,
    *,
    suppress_startup_ack: bool = False,
    artifact_handoff_handler: Callable[[Path], bool] | None = None,
    model_host: str | None = None,
    ingress_surface: str | None = None,
) -> TurnResult:
    """Structured variant of handle_user_turn().

    Returns a TurnResult carrying the textual output plus routing metadata
    extracted from the router's last_event_state. Host wrappers should call
    this instead of handle_user_turn() and branch on the structured fields
    rather than regex-scanning output text.

    The textual output is identical to what handle_user_turn() produces.
    """
    # Turn ID: generated once per structured turn, shared across pre and post hooks.
    # Enables WQ-015 closure logic to correlate pre_model and post_turn results by turn.
    # Format: YYYYMMDDTHHMMSSZ — consistent with execution_proof session ID format.
    from datetime import datetime, timezone as _tz

    _turn_id = datetime.now(_tz.utc).strftime("%Y%m%dT%H%M%SZ")

    # Pre-model lifecycle hook — fires before execution begins.
    fire_pre_model_hook(
        state_root=STATE_ROOT,
        router=router,
        raw_user_input=raw_user_input,
        turn_id=_turn_id,
    )

    output = handle_user_turn(
        raw_user_input,
        suppress_startup_ack=suppress_startup_ack,
        artifact_handoff_handler=artifact_handoff_handler,
        model_host=model_host,
        ingress_surface=ingress_surface,
    )

    event_state = router.last_event_state or {}
    command_name = event_state.get("command_name") or None
    execution_status = str(event_state.get("execution_status") or "")
    mode = str(event_state.get("mode") or "")
    blocked_stage = str(event_state.get("blocked_stage") or "")
    target_slug = str(event_state.get("target_slug") or "")

    requires_snapshot_append = command_name == "/runtime" and execution_status in {
        "complete",
        "",
    }
    requires_artifact_handoff = command_name == "/client"

    # Post-turn lifecycle hook — fires after TurnResult is assembled.
    fire_post_turn_hook(
        state_root=STATE_ROOT,
        router=router,
        output=output,
        command_name=command_name,
        execution_status=execution_status,
        mode=mode,
        blocked_stage=blocked_stage,
        target_slug=target_slug,
        turn_id=_turn_id,
    )

    # Closure gate — automatic post-turn eligibility evaluation (WQ-019).
    # Reads the hook record written by fire_post_turn_hook() for this turn_id,
    # evaluates ClosureGate, and writes the verdict alongside the hook files.
    # Non-blocking: all exceptions are suppressed; gate failure never affects the turn.
    try:
        import json as _json
        from .verification_result_consumer import VerificationResultConsumer
        from .closure_gate import ClosureGate

        _hook_result = VerificationResultConsumer(STATE_ROOT).get_post_turn(_turn_id)
        _closure_verdict = ClosureGate().evaluate(_hook_result)
        _verdict_record = {
            "turn_id": _turn_id,
            "timestamp_utc": datetime.now(_tz.utc).strftime("%Y%m%dT%H%M%SZ"),
            "eligible": _closure_verdict.eligible,
            "basis": _closure_verdict.basis,
            "gap": _closure_verdict.gap,
            "verdict_turn_id": _closure_verdict.turn_id,
        }
        _verdict_path = STATE_ROOT / "hooks" / f"closure_verdict_{_turn_id}.json"
        _verdict_path.parent.mkdir(parents=True, exist_ok=True)
        _verdict_path.write_text(
            _json.dumps(_verdict_record, indent=2), encoding="utf-8"
        )
    except Exception as exc:
        logger.warning(
            "runtime_entrypoint_wired: closure gate verdict write failed: %s", exc
        )

    return TurnResult(
        output=output,
        command_name=command_name,
        execution_status=execution_status,
        mode=mode,
        blocked_stage=blocked_stage,
        requires_snapshot_append=requires_snapshot_append,
        requires_artifact_handoff=requires_artifact_handoff,
        target_slug=target_slug,
    )


if __name__ == "__main__":
    import sys

    raw_input_text = " ".join(sys.argv[1:]).strip()
    if not raw_input_text:
        raise SystemExit("Usage: python runtime_entrypoint_wired.py '<input>'")

    def artifact_handoff_handler(bundle_path: Path) -> bool:
        try:
            # replace this with real host-native attachment later
            print(f"[ATTACHMENT] {bundle_path}", file=sys.stderr)
            return True
        except Exception as exc:
            logger.warning(
                "runtime_entrypoint_wired: main artifact handoff failed: %s", exc
            )
            return False

    print(
        handle_user_turn(
            raw_input_text,
            artifact_handoff_handler=artifact_handoff_handler,
        ),
        end="",
    )


# WQ-UNI-3110 — opt-in ComplianceOrchestrator entry seam.
# Imported lazily so the existing runtime entrypoint behavior is unchanged
# when no orchestrator/tenant_config is supplied. See
# runtime/dispatch/enforcement_bridge.evaluate_with_orchestrator for the
# sibling helper used by the dispatch path.
def evaluate_with_orchestrator_at_entry(
    *, orchestrator, context, tenant_config
):
    """Opt-in entry-seam invocation of ComplianceOrchestrator.evaluate."""
    return orchestrator.evaluate(context=context, tenant_config=tenant_config)
