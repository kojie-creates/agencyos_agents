"""WQ-PILOT-09 — inline-proxy enforcement: concrete ProxyTransport + endpoint_agent wiring."""

import pytest

from src.protocols.runtime.agencyos_local.endpoint_agent.agent import AgentContext, EndpointAgent
from src.protocols.runtime.agencyos_local.endpoint_agent.denial import Denial
from src.protocols.runtime.agencyos_local.endpoint_agent.proxy_client import (
    InvalidProxyResponse,
    ProxyClient,
    ProxyResponse,
)
from src.protocols.runtime.agencyos_local.onboarding.modes import Mode

from src.protocols.runtime.pilot.inline_gate import ActionDenied, GateResult
from src.protocols.runtime.pilot.proxy_transport import (
    ONLINE_REACHABLE,
    PilotVerdictTransport,
    build_endpoint_agent,
    guard_via_proxy,
)


def _ctx(**over):
    d = dict(
        ai_action_id="aa-1",
        encounter_id="enc-1",
        record_id="rec-1",
        scenario=5,
        sovereignty_class="Āku",
        authority_state="Valid",
        authority_source="auth:rec-1",
        actor="system:bot",
        org="org-test",
        decision_point="lab_order",
        rule_invoked="R-5@v1",
    )
    d.update(over)
    return d


class Spy:
    def __init__(self, result="DID-RUN"):
        self.calls = 0
        self.result = result

    def __call__(self):
        self.calls += 1
        return self.result


# --- the concrete transport (was an unimplemented Protocol) -----------------


def test_transport_permits_on_allow():
    t = PilotVerdictTransport()
    resp = t("tool_execution", "ref", _ctx())  # scenario 5 clean -> Allow
    assert resp["decision"] == "permit"
    assert resp["evidence_block_ref"].startswith("sha256:")
    assert resp["rule_id"] == "R-5@v1"


def test_transport_permits_on_warn():
    # scenario 3 + partial consent -> Warn (proceeds with oversight) -> permit
    t = PilotVerdictTransport()
    resp = t(
        "tool_execution",
        "ref",
        _ctx(scenario=3, decision_point="ambient", consent_status="Partial"),
    )
    assert resp["decision"] == "permit"


def test_transport_denies_on_block():
    t = PilotVerdictTransport()
    resp = t(
        "tool_execution", "ref", _ctx(scenario=3, vendor_location="Offshore-Blocked")
    )
    assert resp["decision"] == "deny"
    assert resp["reason"]
    assert resp["evidence_block_ref"].startswith("sha256:")


def test_transport_denies_on_hold_and_escalate():
    t = PilotVerdictTransport()
    assert (
        t(
            "tool_execution",
            "ref",
            _ctx(scenario=3, vendor_location="Domestic-Pending"),
        )["decision"]
        == "deny"
    )
    assert (
        t(
            "tool_execution",
            "ref",
            _ctx(scenario=1, decision_point="triage", failure_mode_id="F-06"),
        )["decision"]
        == "deny"
    )


def test_transport_fails_closed_on_bad_context():
    t = PilotVerdictTransport()
    with pytest.raises(ValueError):
        t("tool_execution", "ref", _ctx(authority_state="Bogus"))


# --- wired through the real EndpointAgent (WQ-UNI-3299) ----------------------


def test_build_endpoint_agent_returns_agent():
    assert isinstance(build_endpoint_agent(), EndpointAgent)


def test_agent_permits_allow_via_transport():
    agent = build_endpoint_agent()
    out = agent.evaluate(
        "read_only_query", "ref", _ctx(), agent_context=ONLINE_REACHABLE, mode=Mode.M4
    )
    assert isinstance(out, ProxyResponse)
    assert out.decision == "permit"


def test_agent_denies_block_via_transport():
    agent = build_endpoint_agent()
    out = agent.evaluate(
        "tool_execution",
        "ref",
        _ctx(scenario=3, vendor_location="Offshore-Blocked"),
        agent_context=ONLINE_REACHABLE,
        mode=Mode.M4,
    )
    assert isinstance(out, Denial)


def test_agent_invalid_response_on_bad_context():
    # transport raises -> ProxyClient -> InvalidProxyResponse -> agent denies
    agent = build_endpoint_agent()
    out = agent.evaluate(
        "tool_execution",
        "ref",
        _ctx(authority_state="Bogus"),
        agent_context=ONLINE_REACHABLE,
        mode=Mode.M4,
    )
    assert isinstance(out, Denial)


# --- guard_via_proxy: real prevention through the agent ----------------------


def test_guard_permits_runs_action():
    spy = Spy("lab-order-sent")
    res = guard_via_proxy(_ctx(), spy)
    assert isinstance(res, GateResult)
    assert res.allowed is True
    assert res.result == "lab-order-sent"
    assert spy.calls == 1


def test_guard_denies_block_prevents_action():
    spy = Spy()
    with pytest.raises(ActionDenied):
        guard_via_proxy(_ctx(scenario=3, vendor_location="Offshore-Blocked"), spy)
    assert spy.calls == 0


def test_guard_fails_closed_on_bad_context():
    spy = Spy()
    with pytest.raises(ActionDenied):
        guard_via_proxy(_ctx(authority_state="Bogus"), spy)
    assert spy.calls == 0


def test_guard_degraded_state_blocks_high_risk_pre_transport():
    # online + proxy-unreachable + high-risk -> agent state machine blocks
    # WITHOUT reaching the transport (fail-closed, no bypass).
    spy = Spy()
    degraded = AgentContext(
        online=True,
        proxy_reachable=False,
        cache_state="fresh",
        privacy_boundary_intact=True,
    )
    with pytest.raises(ActionDenied):
        guard_via_proxy(
            _ctx(), spy, action_class="tool_execution", agent_context=degraded
        )
    assert spy.calls == 0


def test_guard_low_risk_readonly_permitted_under_unreachable_cache():
    # low-risk read-only is allowed from fresh cache even when proxy unreachable
    spy = Spy()
    degraded = AgentContext(
        online=True,
        proxy_reachable=False,
        cache_state="fresh",
        privacy_boundary_intact=True,
    )
    res = guard_via_proxy(
        _ctx(), spy, action_class="read_only_assessment", agent_context=degraded
    )
    assert res.allowed is True and spy.calls == 1


# --- WQ-ARCH-04: proxy deny emits the same custody evidence as inline --------


def test_proxy_deny_surfaces_receipt_and_enforcement_state():
    # A real proxy deny (Block) must raise ActionDenied carrying a non-None
    # receipt AND a non-None enforcement_state, mirroring inline_gate, and must
    # NEVER run the guarded action.
    spy = Spy()
    with pytest.raises(ActionDenied) as exc:
        guard_via_proxy(_ctx(scenario=3, vendor_location="Offshore-Blocked"), spy)
    assert spy.calls == 0
    assert exc.value.receipt is not None
    assert exc.value.enforcement_state is not None
    # type parity with inline: ActionDenied.receipt is a PilotTrustReceipt
    from src.protocols.runtime.pilot.receipt import PilotTrustReceipt

    assert isinstance(exc.value.receipt, PilotTrustReceipt)
    assert exc.value.enforcement_state == "Block"


def test_proxy_deny_receipt_is_the_real_server_receipt():
    # Independent-path proof: the surfaced receipt's evidence_hash equals the
    # hash the server-side transport built for the same row. Proves it is the
    # real receipt that crossed the boundary, not a blank reconstruction.
    # Pin the timestamp so the independently-built server receipt and the
    # receipt that crossed the boundary are byte-identical (evidence_hash
    # covers the timestamp). Same row + same ts => same hash iff it's the
    # real receipt, not a blank.
    ts = "2026-06-23T00:00:00+00:00"
    row = _ctx(scenario=3, vendor_location="Offshore-Blocked")
    server_dict = PilotVerdictTransport(timestamp=ts)("tool_execution", "ref", row)
    assert server_dict["decision"] == "deny"
    server_hash = server_dict["evidence_block_ref"]

    spy = Spy()
    with pytest.raises(ActionDenied) as exc:
        guard_via_proxy(row, spy, timestamp=ts)
    assert exc.value.receipt.evidence_hash == server_hash
    assert exc.value.enforcement_state == exc.value.receipt.enforcement_state


def test_proxy_deny_missing_receipt_fails_closed():
    # A deny response that omits the receipt field must still DENY (fail-closed),
    # routed through PROXY_INVALID_RESPONSE — never silently produce receipt=None
    # on a path that crashes or permits.
    class _NoReceiptTransport:
        def __call__(self, action_class, payload_ref, context):
            return {
                "decision": "deny",
                "reason": "policy",
                "evidence_block_ref": "sha256:deadbeef",
                "rule_id": "R-5@v1",
                "remediation_hint": "Block — refer to InDA governance",
            }  # NOTE: no 'receipt'/'enforcement_state' keys

    agent = EndpointAgent(ProxyClient(_NoReceiptTransport()))
    out = agent.evaluate(
        "tool_execution", "ref", _ctx(), agent_context=ONLINE_REACHABLE, mode=Mode.M4
    )
    assert isinstance(out, Denial)
    assert out.reason.value == "proxy-invalid-response"


def test_proxy_deny_dict_carries_serialized_receipt_and_state():
    # The transport deny dict carries the serialized receipt + enforcement_state.
    d = PilotVerdictTransport()(
        "tool_execution", "ref", _ctx(scenario=3, vendor_location="Offshore-Blocked")
    )
    assert d["decision"] == "deny"
    assert d["enforcement_state"] == "Block"
    assert isinstance(d["receipt"], dict)
    assert d["receipt"]["evidence_hash"] == d["evidence_block_ref"]


def test_degraded_state_deny_still_denies_without_receipt():
    # A degraded-state block (no verdict computed) has no receipt to surface;
    # it must still raise ActionDenied (fail-closed), receipt=None is correct here.
    spy = Spy()
    degraded = AgentContext(
        online=True,
        proxy_reachable=False,
        cache_state="fresh",
        privacy_boundary_intact=True,
    )
    with pytest.raises(ActionDenied) as exc:
        guard_via_proxy(
            _ctx(), spy, action_class="tool_execution", agent_context=degraded
        )
    assert spy.calls == 0
    assert exc.value.receipt is None
