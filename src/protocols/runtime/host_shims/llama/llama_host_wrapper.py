from __future__ import annotations

"""
Thin Llama host ingress wrapper for InnerLight.

Purpose:
- route all input through the shared entrypoint (handle_user_turn_structured)
- command detection and registry validation happen inside the shared surface
- return command payloads directly through the Llama response guard
- no artifact handoff or runtime append at partial tier

Sovereign provider note:
  Llama is a local/self-hosted provider. This shim handles the command
  surface only — it does not connect to Ollama, llama.cpp, or any local
  model runtime. Model identity is set via INNERLIGHT_HOST=llama at the
  bootstrap layer. Conversation routing to a local model is a future
  concern and does not belong in this command shim.

Tier: partial
Capabilities: host_wrapper, response_guard
Promotion path: add artifact_handoff + kernel_state + runtime_append to reach implemented
"""

from typing import Callable
from pathlib import Path

from ...entry.runtime_entrypoint_wired import (
    handle_user_turn_structured,
    TurnResult,
)
from .llama_response_guard import finalize_assistant_output


def process_user_turn(
    user_input: str,
    *,
    artifact_handoff_handler: Callable[[Path], bool] | None = None,
) -> str:
    """
    Host-owned user-turn boundary for Llama.

    All input enters through the shared entrypoint boundary.
    Slash-prefix detection and command registry validation happen inside
    handle_user_turn_structured() — no per-host prefix guard needed here.

    artifact_handoff_handler is accepted for interface parity with claude/gpt
    wrappers but is not invoked at partial tier — Llama artifact handoff
    is not yet implemented.
    """
    result: TurnResult = handle_user_turn_structured(user_input or "")
    return finalize_assistant_output(result.output)
