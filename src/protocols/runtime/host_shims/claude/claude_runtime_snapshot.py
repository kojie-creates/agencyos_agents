# claude_runtime_snapshot.py

"""
Claude-local runtime snapshot builder for InnerLight.

Purpose:
- create a stable, read-only snapshot of runtime state
- normalize kernel state shape for diagnostics
- extend system capability without modifying shared runtime
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .claude_kernel_state import build_kernel_state, ensure_kernel_state_shape


def _copy_dict(value: object) -> dict[str, Any]:
    return dict(deepcopy(value)) if isinstance(value, dict) else {}


def build_runtime_snapshot(router: Any) -> dict[str, Any]:
    """
    Build a Claude-local runtime snapshot from router state.

    This is additive and read-only.
    """

    # --- pull raw surfaces from router ---
    runtime_health = _copy_dict(getattr(router, "runtime_health_state", {}) or {})
    last_event = _copy_dict(getattr(router, "last_event_state", {}) or {})
    last_route = _copy_dict(getattr(router, "last_route_state", {}) or {})
    pending_packet = _copy_dict(getattr(router, "pending_state_packet", {}) or {})
    last_packet = _copy_dict(getattr(router, "last_state_packet", {}) or {})

    # --- determine source packet ---
    source_packet = (
        pending_packet
        or last_packet
        or _copy_dict(runtime_health.get("last_state_packet"))
        or {}
    )

    # --- build context kernel state ---
    kernel_state = ensure_kernel_state_shape(
        source_packet
        or build_kernel_state(
            mode=str(
                last_event.get("mode") or last_route.get("mode") or "conversation"
            ),
            command=str(
                last_event.get("command_name") or last_route.get("command_name") or ""
            ),
            validation_status=str(
                last_event.get("validation_status")
                or last_route.get("validation_status")
                or "not_applicable"
            ),
            execution_status=str(
                last_event.get("execution_status")
                or last_route.get("execution_status")
                or "idle"
            ),
            blocked_stage=str(
                last_event.get("blocked_stage") or last_route.get("blocked_stage") or ""
            ),
            packaging_readiness=str(
                runtime_health.get("packaging_readiness")
                or last_event.get("packaging_readiness")
                or "unknown"
            ),
            execution_readiness=str(
                runtime_health.get("execution_readiness")
                or last_event.get("execution_readiness")
                or "unknown"
            ),
            last_stable_event=str(
                runtime_health.get("last_meaningful_status")
                or last_event.get("event")
                or last_route.get("event")
                or "boot"
            ),
            host_probe_results=_copy_dict(
                runtime_health.get("host_probe_results")
                or last_event.get("host_probe_results")
                or last_route.get("host_probe_results")
                or {}
            ),
            notes=[],
        )
    )

    # --- identity block (mirrors runtime output surface) ---
    identity = {
        "fingerprint": str(runtime_health.get("runtime_fingerprint") or "local"),
        "build": str(runtime_health.get("runtime_build") or "wired"),
        "run_id": str(runtime_health.get("runtime_run_id") or "none"),
        "model_host": str(runtime_health.get("runtime_model_host") or "claude"),
        "model_variant": str(
            runtime_health.get("runtime_model_variant")
            or runtime_health.get("runtime_model_label")
            or "none"
        ),
        "adapter": str(runtime_health.get("runtime_adapter") or "generic+claude"),
        "kernel_profile": str(
            runtime_health.get("runtime_kernel_profile") or "default"
        ),
        "runtime_loop": str(runtime_health.get("runtime_loop") or "host_router"),
        "verify_suite": str(runtime_health.get("verify_suite") or "basic"),
        "command_layer": str(runtime_health.get("command_layer") or "active"),
        # WQ-078 — topology and orchestration replace multi_agent_execution.
        "agent_topology": str(runtime_health.get("agent_topology") or "none"),
        "orchestration_mode": str(
            runtime_health.get("orchestration_mode") or "single-router"
        ),
    }

    # --- final snapshot ---
    return {
        "identity": identity,
        "kernel_state": kernel_state,
        "runtime_health": runtime_health,
        "last_event": last_event,
        "last_route": last_route,
    }
