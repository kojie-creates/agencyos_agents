#!/usr/bin/env python3
"""AGENCYOS MCP server.

WQ-CC-004: Exposes AGENCYOS governance ops to Claude Code as native MCP tools.
Replaces ~5+ ad-hoc bash invocations in .claude/settings.json that wrap
tools.ticketing.default_client() calls.

MVP scope (this file):
    - query_tickets, get_ticket, update_ticket, append_note, record_handoff
    - framework_coverage_lookup
    - verify_artifacts

DEFERRED (requires architect review):
    - evaluate_compliance(action) -> Decision + receipt
      (touches enforcement core; gated on WQ-PROOF-002 architect packet)

Usage::

    python tools/mcp/agencyos_mcp.py

Register in Claude Code by adding to MCP servers config:

    {
      "mcpServers": {
        "agencyos": {
          "command": "python",
          "args": ["C:\\\\Users\\\\felix\\\\Desktop\\\\Orin\\\\tools\\\\mcp\\\\agencyos_mcp.py"]
        }
      }
    }
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

# Make repo root importable so tools.ticketing resolves.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from fastmcp import FastMCP  # noqa: E402

mcp = FastMCP("agencyos")


# ---------------------------------------------------------------------------
# Ticketing tools
# ---------------------------------------------------------------------------


def _client():
    from tools.ticketing import default_client

    return default_client()


def _ticket_to_dict(t) -> dict[str, Any]:
    return {
        "wq_id": getattr(t, "wq_id", None),
        "title": getattr(t, "title", None),
        "stage": getattr(t, "stage", None),
        "status": getattr(t, "status", None),
        "priority": getattr(t, "priority", None),
        "current_owner": getattr(t, "current_owner", None),
        "description": getattr(t, "description", None),
    }


@mcp.tool(tags={"public"})
def query_tickets(status: str = "", stage: str = "", limit: int = 50) -> dict[str, Any]:
    """List AGENCYOS tickets filtered by status and/or stage.

    Args:
        status: filter by status (e.g. "open", "complete", "blocked"). Empty = all.
        stage:  filter by stage (e.g. "intake", "engineering", "qa-testing"). Empty = all.
        limit:  max rows returned. Default 50.
    """
    c = _client()
    kwargs: dict[str, Any] = {}
    if status:
        kwargs["status"] = status
    if stage:
        kwargs["stage"] = stage
    if hasattr(c.query_tickets, "__call__"):
        try:
            rows = c.query_tickets(**kwargs, limit=limit)
        except TypeError:
            rows = c.query_tickets(**kwargs)[:limit]
    else:
        rows = []
    return {"count": len(rows), "tickets": [_ticket_to_dict(r) for r in rows[:limit]]}


@mcp.tool(tags={"public"})
def get_ticket(wq_id: str) -> dict[str, Any]:
    """Fetch a single AGENCYOS ticket by wq_id."""
    c = _client()
    t = c.get_ticket(wq_id)
    return _ticket_to_dict(t)


@mcp.tool(tags={"public"})
def update_ticket(
    wq_id: str,
    status: str = "",
    stage: str = "",
    priority: str = "",
    current_owner: str = "",
) -> dict[str, Any]:
    """Update an AGENCYOS ticket. Only non-empty fields are written.

    Stage transitions are validated by the ticketing client; missing handoff rows
    will raise HandoffPersistenceError. Use record_handoff first when transitioning.
    """
    c = _client()
    kwargs: dict[str, Any] = {}
    if status:
        kwargs["status"] = status
    if stage:
        kwargs["stage"] = stage
    if priority:
        kwargs["priority"] = priority
    if current_owner:
        kwargs["current_owner"] = current_owner
    if not kwargs:
        return {"error": "no fields supplied"}
    c.update_ticket(wq_id, **kwargs)
    t = c.get_ticket(wq_id)
    return {"updated": _ticket_to_dict(t)}


@mcp.tool(tags={"public"})
def append_note(
    wq_id: str,
    body: str,
    kind: str = "progress",
    author: str = "agencyos-mcp",
) -> dict[str, Any]:
    """Append a note to an AGENCYOS ticket."""
    c = _client()
    c.append_note(wq_id, body=body, author=author, kind=kind)
    return {"ok": True, "wq_id": wq_id, "kind": kind, "len": len(body)}


@mcp.tool(tags={"public"})
def record_handoff(
    wq_id: str,
    from_stage: str,
    to_stage: str,
    packet_text: str,
    from_owner: str = "",
    to_owner: str = "",
    created_by: str = "agencyos-mcp",
) -> dict[str, Any]:
    """Record a lifecycle handoff row (precondition for cross-stage update_ticket).

    The packet is persisted as a dict {"text": packet_text, "from_owner": ...}.
    Evidence schema validation runs server-side; the call will raise on schema miss.
    """
    c = _client()
    packet = {
        "text": packet_text,
        "from_owner": from_owner or None,
        "to_owner": to_owner or None,
    }
    h = c.record_handoff(
        wq_id,
        from_stage=from_stage,
        to_stage=to_stage,
        packet=packet,
        from_owner=from_owner or None,
        to_owner=to_owner or None,
        created_by=created_by,
    )
    return {
        "ok": True,
        "handoff_id": getattr(h, "id", None),
        "from_stage": from_stage,
        "to_stage": to_stage,
    }


# ---------------------------------------------------------------------------
# Compliance + verification tools
# ---------------------------------------------------------------------------


@mcp.tool(tags={"public"})
def framework_coverage_lookup(framework: str) -> dict[str, Any]:
    """Map a regulation / framework / article identifier to shipped AGENCYOS modules.

    Returns cited file paths and a coverage verdict.
    Backed by `runtime/compliance/` directory inspection.
    """
    import glob

    repo = _REPO_ROOT
    compliance = repo / "runtime" / "compliance"
    needle = framework.lower().replace(" ", "_").replace("-", "_")

    # Top-level directory probe
    matches: list[str] = []
    for d in sorted(compliance.iterdir()):
        if d.is_dir() and needle.split("_")[0] in d.name.lower():
            matches.append(str(d.relative_to(repo)))

    # File-level probe — articles, annexes, mappers
    file_matches: list[str] = []
    for f in glob.glob(str(compliance / "**" / "*.py"), recursive=True):
        if needle in Path(f).name.lower():
            file_matches.append(str(Path(f).relative_to(repo)))

    # Verdict heuristic
    if matches or file_matches:
        verdict = "SHIPPED" if file_matches else "PARTIAL"
    else:
        verdict = "NOT YET"

    return {
        "framework": framework,
        "verdict": verdict,
        "matched_dirs": matches,
        "matched_files": file_matches[:20],
        "match_count": len(matches) + len(file_matches),
    }


@mcp.tool(tags={"public"})
def verify_artifacts(report_path: str) -> dict[str, Any]:
    """Run tools/validate/verify_artifacts.py against an implementation report.

    Returns the script's exit code and stdout/stderr verbatim.
    """
    script = _REPO_ROOT / "tools" / "validate" / "verify_artifacts.py"
    if not script.exists():
        return {"error": f"verifier script missing at {script}"}
    if not Path(report_path).exists():
        return {"error": f"report not found at {report_path}"}

    proc = subprocess.run(
        ["python", str(script), report_path],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
    )
    return {
        "exit_code": proc.returncode,
        "stdout": proc.stdout[-4000:],
        "stderr": proc.stderr[-2000:],
        "report_path": report_path,
        "verdict": "pass" if proc.returncode == 0 else "fail",
    }


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@mcp.tool(tags={"public"})
def health() -> dict[str, Any]:
    """AGENCYOS MCP health check."""
    return {
        "ok": True,
        "server": "agencyos",
        "version": "0.1.0",
        "tools": [
            "query_tickets",
            "get_ticket",
            "update_ticket",
            "append_note",
            "record_handoff",
            "framework_coverage_lookup",
            "verify_artifacts",
            "health",
        ],
        "deferred": ["evaluate_compliance (architect review pending)"],
    }


if __name__ == "__main__":
    mcp.run()
