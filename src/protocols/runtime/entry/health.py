#!/usr/bin/env python3
"""
InnerLight — MCP-facing health check.

Provides a lightweight server-up confirmation callable without invoking
handle_user_turn() or triggering router initialization.

This module is the MCP-surface equivalent of the FastAPI /healthz endpoint
in server/main.py. It intentionally has no runtime layer imports so it
can be called independently of the full runtime stack.

Confirms:
  - the process is running
  - this module is importable
  - the bridge is available for tool calls

Does NOT confirm:
  - command execution capability (use /runtime for that)
  - runtime health state
  - packaging or delivery readiness
"""

from __future__ import annotations

_SERVICE = "innerlight_mcp"
_BRIDGE = "up"


def check_health() -> str:
    """
    Return a minimal plain-text server-up confirmation.

    This function executes without importing from src.protocols.runtime.entry.entrypoint_wired,
    host_router, or any other runtime layer module. Calling it confirms only
    that the process is alive and this module is importable — not that any
    command has executed or that the full runtime stack is healthy.

    Returns:
        A plain-text string with ok, service, and bridge fields.
    """
    return f"ok: true\n" f"service: {_SERVICE}\n" f"bridge: {_BRIDGE}\n"
