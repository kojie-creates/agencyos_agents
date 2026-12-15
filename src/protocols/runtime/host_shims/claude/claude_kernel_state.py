# claude_kernel_state.py
"""
Claude-local kernel support layer for InnerLight.

Purpose:
- provide a context Claude-side state packet
- standardize runtime health fields
- give /runtime, /debug, and /verify one local truth source
- extend functionality without mutating the shared foundation
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, asdict, field
from typing import Any


@dataclass
class ClaudeKernelState:
    """
    context Claude-local support state.

    This is intentionally additive:
    - no routing logic
    - no command execution
    - no shared-runtime mutation
    """

    mode: str = "conversation"
    command: str = ""
    validation_status: str = "not_applicable"
    execution_status: str = "idle"
    blocked_stage: str = ""
    packaging_readiness: str = "unknown"
    execution_readiness: str = "unknown"
    last_stable_event: str = "boot"
    host_probe_results: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_kernel_state(
    *,
    mode: str = "conversation",
    command: str = "",
    validation_status: str = "not_applicable",
    execution_status: str = "idle",
    blocked_stage: str = "",
    packaging_readiness: str = "unknown",
    execution_readiness: str = "unknown",
    last_stable_event: str = "boot",
    host_probe_results: dict[str, Any] | None = None,
    notes: list[str] | None = None,
) -> dict[str, Any]:
    """
    Build a context Claude-local kernel state packet.
    """
    state = ClaudeKernelState(
        mode=mode,
        command=command,
        validation_status=validation_status,
        execution_status=execution_status,
        blocked_stage=blocked_stage,
        packaging_readiness=packaging_readiness,
        execution_readiness=execution_readiness,
        last_stable_event=last_stable_event,
        host_probe_results=deepcopy(host_probe_results or {}),
        notes=list(notes or []),
    )
    return state.to_dict()


def merge_kernel_state(
    base_state: dict[str, Any] | None,
    **updates: Any,
) -> dict[str, Any]:
    """
    Non-destructive state merge.

    Keeps the state packet stable while allowing narrow updates.
    """
    merged = deepcopy(base_state or build_kernel_state())

    for key, value in updates.items():
        if value is not None:
            merged[key] = value

    return merged


def ensure_kernel_state_shape(
    state: dict[str, Any] | None,
) -> dict[str, Any]:
    """
    Guarantee required support-layer keys exist.

    This lets Claude-side diagnostics read from a stable packet shape even
    before deeper integration is complete.
    """
    context = build_kernel_state()
    incoming = deepcopy(state or {})

    for key, default_value in context.items():
        incoming.setdefault(key, default_value)

    return incoming
