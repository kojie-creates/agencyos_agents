#!/usr/bin/env python3
"""AGENCYOS-governed MCP tool — block a real AI tool call (WQ-PILOT-12 / D1).

Demonstrates *enforcement* (not just evaluation) over a genuine MCP tool call,
end-to-end, on one machine with no partner infrastructure. The single governed
tool routes each invocation through the in-process AGENCYOS chokepoint
(``runtime.pilot.inline_gate.enforce``): the action runs only on an Allow/Warn
verdict; on Hold/Block/Escalate — or a malformed request — it is refused and the
action never runs.

Isolated by design: this is a NEW server. It does not modify the live
``tools/mcp/agencyos_mcp.py`` registered in the operator's Claude Code.

Run standalone::

    python tools/mcp/governed_tool_demo.py

Register for a live demo (Claude Code MCP servers config)::

    {
      "mcpServers": {
        "agencyos-governed-demo": {
          "command": "python",
          "args": ["<repo>/tools/mcp/governed_tool_demo.py"]
        }
      }
    }

Then ask the host to call ``execute_governed_action`` with a governance_context;
an offshore / Ōku / ambiguous context is refused, a clean one runs. Inspect
``governed_sink`` to see exactly which actions executed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

# Allow running as a standalone script (repo root on sys.path).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastmcp import FastMCP  # noqa: E402

from src.protocols.runtime.pilot.inline_gate import ActionDenied, enforce  # noqa: E402

mcp = FastMCP("agencyos-governed-demo")

#: The demo "real action's" side effect. Stand-in for a downstream effect; a real
#: DB/API/payment enforcement point is tracker item D3, out of scope here.
_SINK: list[str] = []


def _perform(marker: str) -> str:
    _SINK.append(marker)
    return marker


@mcp.tool(tags={"governed"})
def execute_governed_action(governance_context: dict) -> dict[str, Any]:
    """Perform an action ONLY if AGENCYOS permits it; otherwise refuse without acting.

    ``governance_context`` is a governance-ready row (ai_action_id, scenario,
    sovereignty_class, authority_state, ...). Returns a structured decision so
    the host sees a clean governed permit or refusal.
    """
    marker = f"executed:{governance_context.get('ai_action_id', '?')}"
    try:
        res = enforce(governance_context, lambda: _perform(marker))
    except ActionDenied as denied:
        return {
            "decision": "denied",
            "enforcement_state": denied.enforcement_state,
            "reason": denied.reason,
        }
    return {
        "decision": "permitted",
        "enforcement_state": res.enforcement_state,
        "result": res.result,
        "evidence_hash": res.receipt.evidence_hash,
    }


@mcp.tool(tags={"governed"})
def governed_sink() -> list[str]:
    """Read-only: the actions that actually executed (proof of what ran)."""
    return list(_SINK)


if __name__ == "__main__":  # pragma: no cover
    mcp.run()
