"""WQ-PILOT-12 (D1) — a real MCP tool call gated by AGENCYOS (FastMCP in-memory client)."""

import asyncio

import pytest
from fastmcp import Client

import tools.mcp.governed_tool_demo as g


def _ctx(**over):
    d = dict(
        ai_action_id="aa-1",
        encounter_id="enc-1",
        record_id="rec-1",
        scenario=5,
        sovereignty_class="Āku",
        authority_state="Valid",
        authority_source="auth:rec-1",
        actor="agent",
        decision_point="lab_order",
        rule_invoked="R-5@v1",
    )
    d.update(over)
    return d


@pytest.fixture(autouse=True)
def _reset_sink():
    g._SINK.clear()
    yield
    g._SINK.clear()


def _call(tool: str, args: dict):
    async def run():
        async with Client(g.mcp) as c:
            return (await c.call_tool(tool, args)).data

    return asyncio.run(run())


# --- a real MCP tool call, permitted -----------------------------------------


def test_allow_permits_and_action_runs():
    out = _call("execute_governed_action", {"governance_context": _ctx()})
    assert out["decision"] == "permitted"
    assert out["enforcement_state"] == "Allow"
    assert out["evidence_hash"].startswith("sha256:")
    # the action actually ran — observable via the sink tool
    assert _call("governed_sink", {}) == [out["result"]]


def test_warn_permits():
    out = _call(
        "execute_governed_action",
        {
            "governance_context": _ctx(
                scenario=3, decision_point="ambient", consent_status="Partial"
            )
        },
    )
    assert out["decision"] == "permitted"
    assert out["enforcement_state"] == "Warn"
    assert len(_call("governed_sink", {})) == 1


# --- a real MCP tool call, blocked (the proof) -------------------------------


@pytest.mark.parametrize(
    "over,state",
    [
        (
            dict(
                scenario=3, decision_point="ambient", vendor_location="Offshore-Blocked"
            ),
            "Block",
        ),
        (dict(sovereignty_class="Ōku"), "Hold"),
        (
            dict(scenario=1, decision_point="triage", sovereignty_class="Ambiguous"),
            "Escalate",
        ),
    ],
)
def test_denied_actions_never_run(over, state):
    out = _call("execute_governed_action", {"governance_context": _ctx(**over)})
    assert out["decision"] == "denied"
    assert out["enforcement_state"] == state
    # the action did NOT run — sink stays empty
    assert _call("governed_sink", {}) == []


def test_bad_context_fails_closed():
    out = _call(
        "execute_governed_action", {"governance_context": _ctx(authority_state="Bogus")}
    )
    assert out["decision"] == "denied"
    assert out["reason"] == "evaluation_failed"
    assert _call("governed_sink", {}) == []


def test_sink_starts_empty():
    assert _call("governed_sink", {}) == []
