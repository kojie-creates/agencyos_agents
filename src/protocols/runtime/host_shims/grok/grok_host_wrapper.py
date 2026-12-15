# grok_host_wrapper.py
"""
Thin Grok host wrapper for InnerLight.

Responsibilities:
- route all input through the shared entrypoint (handle_user_turn_structured)
- command detection and registry validation happen inside the shared surface
- pass command output directly through the Grok-specific response guard
- delegate non-command turns to the Grok-native conversation handler
- keep ingress and egress separated cleanly
"""

from __future__ import annotations

from typing import Callable

from ...entry.runtime_entrypoint_wired import (
    handle_user_turn_structured,
    TurnResult,
)
from .response_guard import finalize_assistant_output

def process_user_turn(
    user_text: str,
    normal_conversation_handler: Callable[[str], str] | None = None,
    *,
    suppress_startup_ack: bool = False,
) -> str:
    """
    Host-owned user-turn boundary.

    All input enters through the shared entrypoint boundary.
    Slash-prefix detection and command registry validation happen inside
    handle_user_turn_structured() — no per-host prefix guard needed here.
    The TurnResult.mode field determines whether the turn was a command.

    Command turns are returned directly through the response guard.
    Non-command turns are handed off to Grok's conversation handler if
    one is provided; otherwise a blocked response is returned, since the
    MCP surface is command-only and no conversational handler is injected.

    All output is finalized through response_guard before returning.
    """

    result: TurnResult = handle_user_turn_structured(user_text or "")

    if result.mode == "command":
        return finalize_assistant_output(
            result.output,
            suppress_startup_ack=suppress_startup_ack,
        )

    if normal_conversation_handler is None:
        raw_output = (
            "command: system\n"
            "status: blocked\n"
            "reason: no_conversation_handler\n"
            "detail: non-command input received on a command-only surface; "
            "provide a normal_conversation_handler to enable conversational turns"
        )
    else:
        raw_output = normal_conversation_handler(user_text)

    return finalize_assistant_output(
        raw_output,
        suppress_startup_ack=suppress_startup_ack,
    )
