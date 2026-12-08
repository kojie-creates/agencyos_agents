from __future__ import annotations

import logging
import os
from typing import Any


MAX_ORCHESTRATION_ITERATIONS = int(
    os.environ.get("INNERLIGHT_MAX_ORCHESTRATION_ITERATIONS", "10")
)

_logger = logging.getLogger(__name__)


class OrchestrationIterationLimitError(RuntimeError):
    """Raised when the orchestration iteration limit is exceeded."""

    def __init__(self, iteration_count: int, chain_path: list[str]) -> None:
        self.iteration_count = iteration_count
        self.chain_path = list(chain_path)
        path_display = " -> ".join(chain_path) if chain_path else "(empty)"
        super().__init__(
            f"ORCHESTRATION_ITERATION_LIMIT: iteration_count={iteration_count} "
            f"reached limit={MAX_ORCHESTRATION_ITERATIONS}. "
            f"Chain path: {path_display}"
        )


PROCESS_AGENTS = [
    "Router / Dispatcher",
    "Kernel Observer",
    "Profile Resolver",
    "Build Orchestrator",
    "Renderer / Theme Guardian",
    "Capability / Handoff Agent",
    "Verifier",
]


def _base_activation_payload(
    *,
    process_agents: list[str],
    active_agents: list[str],
    active_owner: str = "none",
    next_owner: str = "none",
    trigger: str = "none",
    delta: str = "none",
    command_name: str = "",
    status: str = "",
    blocked_stage: str = "",
    target_slug: str = "",
    missing_inputs: list[str] | None = None,
) -> dict[str, object]:
    return {
        "process_agents_count": len(process_agents),
        "process_agents": process_agents,
        "active_agents_count": len(active_agents),
        "active_agents": active_agents,
        "active_owner": active_owner or "none",
        "next_owner": next_owner or "none",
        "trigger": trigger or "none",
        "delta": delta or "none",
        "command_name": command_name or "",
        "status": status or "",
        "blocked_stage": blocked_stage or "",
        "target_slug": target_slug or "",
        "missing_inputs": list(missing_inputs or []),
        "activation_state": "idle" if not active_agents else "engaged",
    }


def derive_active_agents_from_delta(
    *,
    delta_packet: dict[str, object] | None = None,
    diagnostics_available: bool = True,
    iteration_count: int = 0,
    chain_path: list[str] | None = None,
) -> dict[str, object]:
    """Derive active agents from a delta packet.

    Parameters
    ----------
    iteration_count:
        Number of orchestration iterations already completed. Incremented on
        each call. When it reaches MAX_ORCHESTRATION_ITERATIONS, an
        OrchestrationIterationLimitError is raised.
    chain_path:
        List of owner names traversed so far, used for diagnostics on limit hit.
    """
    chain_path = list(chain_path or [])

    if iteration_count >= MAX_ORCHESTRATION_ITERATIONS:
        _logger.error(
            "ORCHESTRATION_ITERATION_LIMIT: iteration_count=%d limit=%d chain_path=%s",
            iteration_count,
            MAX_ORCHESTRATION_ITERATIONS,
            " -> ".join(chain_path) if chain_path else "(empty)",
        )
        raise OrchestrationIterationLimitError(iteration_count, chain_path)

    process_agents = list(PROCESS_AGENTS)

    if not diagnostics_available:
        result = _base_activation_payload(
            process_agents=process_agents,
            active_agents=["Kernel Observer"],
            active_owner="Kernel Observer",
            trigger="missing_diagnostics",
            delta="visibility_only",
        )
        result["iteration_count"] = iteration_count + 1
        result["chain_path"] = chain_path + ["Kernel Observer"]
        return result

    delta_packet = dict(delta_packet or {})
    owner = str(delta_packet.get("owner") or "").strip()
    next_owner = str(delta_packet.get("next_owner") or "").strip()
    trigger = str(delta_packet.get("trigger") or "").strip()
    delta = str(delta_packet.get("delta") or "").strip()
    command_name = str(delta_packet.get("command_name") or "").strip()
    status = str(delta_packet.get("status") or "").strip()
    blocked_stage = str(delta_packet.get("blocked_stage") or "").strip()
    target_slug = str(delta_packet.get("target_slug") or "").strip()
    missing_inputs = list(delta_packet.get("missing_inputs") or [])

    active = [
        "Router / Dispatcher",
        "Kernel Observer",
    ]

    if owner and owner not in {"none", "Router / Dispatcher", "Kernel Observer"}:
        active.append(owner)

    result = _base_activation_payload(
        process_agents=process_agents,
        active_agents=active,
        active_owner=owner or "none",
        next_owner=next_owner or "none",
        trigger=trigger or "none",
        delta=delta or "none",
        command_name=command_name,
        status=status,
        blocked_stage=blocked_stage,
        target_slug=target_slug,
        missing_inputs=missing_inputs,
    )
    result["iteration_count"] = iteration_count + 1
    result["chain_path"] = chain_path + [owner or "none"]
    return result


def derive_active_agents(**_: Any) -> dict[str, object]:
    raise RuntimeError(
        "derive_active_agents() is locked. Activation must come from derive_active_agents_from_delta() only."
    )


def apply_activation_hooks(
    *,
    runtime_state: dict[str, object] | None = None,
    event_state: dict[str, object] | None = None,
    activation: dict[str, object] | None = None,
) -> None:
    runtime_state = runtime_state if isinstance(runtime_state, dict) else {}
    event_state = event_state if isinstance(event_state, dict) else {}
    activation = activation if isinstance(activation, dict) else {}

    runtime_state["activation_state"] = activation.get("activation_state", "idle")
    runtime_state["active_agents"] = list(activation.get("active_agents") or [])
    runtime_state["active_owner"] = str(activation.get("active_owner") or "none")
    runtime_state["next_owner"] = str(activation.get("next_owner") or "none")
    runtime_state["activation_trigger"] = str(activation.get("trigger") or "none")
    runtime_state["activation_delta"] = str(activation.get("delta") or "none")

    event_state["active_agents"] = list(activation.get("active_agents") or [])
    event_state["active_owner"] = str(activation.get("active_owner") or "none")
    event_state["next_owner"] = str(activation.get("next_owner") or "none")
    event_state["activation_trigger"] = str(activation.get("trigger") or "none")
    event_state["activation_delta"] = str(activation.get("delta") or "none")
