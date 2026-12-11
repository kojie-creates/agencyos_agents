"""Tests for WQ-UNI-3299 endpoint agent.

Covers REQ-3299-001..010: pass-through delegation, six-state state table,
eight denial reasons, agent_health schema, mode binding, surface
forbidden-input rejection, invalid proxy response handling.
"""

from __future__ import annotations

from typing import Any, Optional

import pytest

from src.protocols.runtime.agencyos_local import endpoint_agent as ea
from src.protocols.runtime.agencyos_local.endpoint_agent.agent import (
    AgentContext,
    AgentState,
    EndpointAgent,
    _resolve_state,
)
from src.protocols.runtime.agencyos_local.endpoint_agent.denial import (
    Denial,
    DenialReason,
    build_denial,
)
from src.protocols.runtime.agencyos_local.endpoint_agent.health import (
    HealthPayload,
    HealthStatus,
    agent_health,
)
from src.protocols.runtime.agencyos_local.endpoint_agent.proxy_client import (
    InvalidProxyResponse,
    ProxyClient,
    ProxyResponse,
)
from src.protocols.runtime.agencyos_local.endpoint_agent.surfaces import (
    SURFACES,
    ForbiddenInputError,
    Surface,
    SurfaceContract,
    sanitize_surface_input,
)
from src.protocols.runtime.agencyos_local.onboarding import selection as selection_mod
from src.protocols.runtime.agencyos_local.onboarding.modes import Mode


@pytest.fixture(autouse=True)
def _reset():
    selection_mod.reset_selection()
    yield
    selection_mod.reset_selection()


# ---------------------------------------------------------------------------
# Transports / fakes
# ---------------------------------------------------------------------------


def _permit_transport(*_a, **_k):
    return {
        "decision": "permit",
        "evidence_block_ref": "ev-1",
        "rule_id": "R-001",
        "contact_ts": "2026-05-17T00:00:00Z",
    }


def _deny_transport(*_a, **_k):
    return {
        "decision": "deny",
        "evidence_block_ref": "ev-2",
        "rule_id": "R-002",
        "reason": "missing-authority",
        "missing_authority_fields": ["operator_id"],
        "remediation_hint": "Provide operator_id.",
    }


def _malformed_transport(*_a, **_k):
    return {"decision": "wat"}


def _none_transport(*_a, **_k):
    return None


def _raising_transport(*_a, **_k):
    raise RuntimeError("boom")


# ---------------------------------------------------------------------------
# REQ-3299-002 — state table (six rows)
# ---------------------------------------------------------------------------


def _ctx(
    *, online: bool, proxy_reachable: bool, cache: str, boundary: bool = True
) -> AgentContext:
    return AgentContext(
        online=online,
        proxy_reachable=proxy_reachable,
        cache_state=cache,
        privacy_boundary_intact=boundary,
    )


@pytest.mark.parametrize(
    "ctx, expected",
    [
        (
            _ctx(online=True, proxy_reachable=True, cache="fresh"),
            AgentState.ONLINE_PROXY_REACHABLE,
        ),
        (
            _ctx(online=True, proxy_reachable=False, cache="fresh"),
            AgentState.ONLINE_PROXY_UNREACHABLE,
        ),
        (
            _ctx(online=False, proxy_reachable=False, cache="fresh"),
            AgentState.OFFLINE_FRESH_CACHE,
        ),
        (
            _ctx(online=False, proxy_reachable=False, cache="stale"),
            AgentState.OFFLINE_STALE_CACHE,
        ),
        (
            _ctx(online=True, proxy_reachable=True, cache="invalid"),
            AgentState.POLICY_INVALID,
        ),
        (
            _ctx(online=True, proxy_reachable=True, cache="revoked"),
            AgentState.POLICY_REVOKED,
        ),
    ],
)
def test_state_table_covers_six_rows(ctx, expected):
    assert _resolve_state(ctx) is expected


# ---------------------------------------------------------------------------
# REQ-3299-001 — pass-through delegation; no bypass
# ---------------------------------------------------------------------------


def test_online_reachable_delegates_to_proxy_and_returns_permit():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "tool_execution",
        "ref-1",
        {},
        agent_context=_ctx(online=True, proxy_reachable=True, cache="fresh"),
    )
    assert isinstance(out, ProxyResponse)
    assert out.decision == "permit"
    assert out.rule_id == "R-001"


def test_proxy_deny_returns_denial_with_proxy_denied_reason():
    agent = EndpointAgent(ProxyClient(_deny_transport))
    out = agent.evaluate(
        "deploy",
        "ref-2",
        {},
        agent_context=_ctx(online=True, proxy_reachable=True, cache="fresh"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.PROXY_DENIED
    assert out.missing_authority_fields == ("operator_id",)
    assert out.rule_id == "R-002"
    assert out.evidence_digest == "ev-2"


# ---------------------------------------------------------------------------
# REQ-3299-006 + REQ-3299-010 — denial schema (all eight reasons)
# ---------------------------------------------------------------------------


def test_proxy_invalid_response_denial():
    agent = EndpointAgent(ProxyClient(_malformed_transport))
    out = agent.evaluate(
        "tool_execution",
        "ref-3",
        {},
        agent_context=_ctx(online=True, proxy_reachable=True, cache="fresh"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.PROXY_INVALID_RESPONSE


def test_proxy_invalid_when_transport_returns_none():
    with pytest.raises(InvalidProxyResponse):
        ProxyClient(_none_transport).evaluate("x", "y", {})


def test_proxy_invalid_when_transport_raises():
    with pytest.raises(InvalidProxyResponse):
        ProxyClient(_raising_transport).evaluate("x", "y", {})


def test_proxy_invalid_when_response_not_dict():
    client = ProxyClient(lambda *_a, **_k: "not-a-dict")
    with pytest.raises(InvalidProxyResponse):
        client.evaluate("x", "y", {})


def test_proxy_invalid_when_missing_required_permit_keys():
    client = ProxyClient(lambda *_a, **_k: {"decision": "permit"})
    with pytest.raises(InvalidProxyResponse):
        client.evaluate("x", "y", {})


def test_proxy_invalid_when_deny_missing_reason():
    client = ProxyClient(
        lambda *_a, **_k: {
            "decision": "deny",
            "evidence_block_ref": "e",
            "rule_id": "r",
        }
    )
    with pytest.raises(InvalidProxyResponse):
        client.evaluate("x", "y", {})


def test_proxy_unreachable_denial_when_online_but_proxy_unreachable():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "tool_execution",
        "ref-4",
        {},
        agent_context=_ctx(online=True, proxy_reachable=False, cache="fresh"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.PROXY_UNREACHABLE


def test_offline_with_fresh_cache_denial_for_high_risk():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "publish",
        "ref-5",
        {},
        agent_context=_ctx(online=False, proxy_reachable=False, cache="fresh"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.OFFLINE_WITH_FRESH_CACHE


def test_stale_cache_denial_high_risk():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "export",
        "ref-6",
        {},
        agent_context=_ctx(online=False, proxy_reachable=False, cache="stale"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.STALE_CACHE


def test_stale_cache_denial_low_risk_readonly():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "read_only_assessment",
        "ref-6b",
        {},
        agent_context=_ctx(online=False, proxy_reachable=False, cache="stale"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.STALE_CACHE


def test_policy_invalid_denial():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "tool_execution",
        "ref-7",
        {},
        agent_context=_ctx(online=True, proxy_reachable=True, cache="invalid"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.POLICY_INVALID


def test_policy_revoked_denial():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "tool_execution",
        "ref-8",
        {},
        agent_context=_ctx(online=True, proxy_reachable=True, cache="revoked"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.POLICY_REVOKED


# REQ-3299-004 — privacy boundary violation precedes all other checks
def test_privacy_boundary_violation_denial_overrides_other_checks():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "tool_execution",
        "ref-9",
        {},
        agent_context=_ctx(
            online=True, proxy_reachable=True, cache="fresh", boundary=False
        ),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.PRIVACY_BOUNDARY_VIOLATION


def test_low_risk_readonly_permitted_under_online_unreachable():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "read_only_assessment",
        "ref-10",
        {},
        agent_context=_ctx(online=True, proxy_reachable=False, cache="fresh"),
    )
    assert isinstance(out, ProxyResponse)
    assert out.decision == "permit"
    assert out.rule_id == "cached-low-risk-readonly"


def test_low_risk_readonly_permitted_under_offline_fresh_cache():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "read_only_query",
        "ref-11",
        {},
        agent_context=_ctx(online=False, proxy_reachable=False, cache="fresh"),
    )
    assert isinstance(out, ProxyResponse)
    assert out.decision == "permit"


def test_unclassified_action_under_unreachable_fails_closed_proxy_unreachable():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "unknown_class",
        "ref-12",
        {},
        agent_context=_ctx(online=True, proxy_reachable=False, cache="fresh"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.PROXY_UNREACHABLE


def test_unclassified_action_under_offline_fresh_fails_closed_offline():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "unknown_class",
        "ref-13",
        {},
        agent_context=_ctx(online=False, proxy_reachable=False, cache="fresh"),
    )
    assert isinstance(out, Denial)
    assert out.reason is DenialReason.OFFLINE_WITH_FRESH_CACHE


# REQ-3299-007 — mode override + binding propagation
def test_evaluate_carries_explicit_mode_through_denial():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    out = agent.evaluate(
        "publish",
        "ref-14",
        {},
        agent_context=_ctx(online=False, proxy_reachable=False, cache="fresh"),
        mode=Mode.M3,
    )
    assert isinstance(out, Denial)
    assert out.mode is Mode.M3


def test_evaluate_defaults_to_current_mode_when_unset():
    agent = EndpointAgent(ProxyClient(_permit_transport))
    selection_mod.record_selection(Mode.M4)
    out = agent.evaluate(
        "publish",
        "ref-15",
        {},
        agent_context=_ctx(online=False, proxy_reachable=False, cache="fresh"),
    )
    assert isinstance(out, Denial)
    assert out.mode is Mode.M4


# ---------------------------------------------------------------------------
# Denial schema serialisation
# ---------------------------------------------------------------------------


def test_denial_to_dict_shape():
    d = build_denial(
        DenialReason.PROXY_UNREACHABLE,
        mode=Mode.M2,
        remediation_hint="restart proxy",
        missing_authority_fields=("operator_id",),
        rule_id="R-1",
        evidence_digest="sha256:abc",
    )
    serialised = d.to_dict()
    assert serialised == {
        "decision": "deny",
        "reason": "proxy-unreachable",
        "missing_authority_fields": ["operator_id"],
        "remediation_hint": "restart proxy",
        "rule_id": "R-1",
        "evidence_digest": "sha256:abc",
        "mode": "M2",
    }


def test_build_denial_rejects_non_enum_reason():
    with pytest.raises(TypeError):
        build_denial("proxy-unreachable", mode=Mode.M2, remediation_hint="x")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# REQ-3299-005 + REQ-3299-009 — health interface + status resolution
# ---------------------------------------------------------------------------


def test_agent_health_healthy_when_reachable_fresh_intact():
    payload = agent_health(
        proxy_reachable=True,
        cache_state="fresh",
        privacy_boundary_intact=True,
        active_rule_packs=("pack-a",),
        last_proxy_contact_ts="2026-05-17T00:00:00Z",
        mode=Mode.M2,
    )
    assert isinstance(payload, HealthPayload)
    assert payload.status is HealthStatus.HEALTHY
    d = payload.to_dict()
    assert d["status"] == "healthy"
    assert d["active_rule_packs"] == ["pack-a"]
    assert d["mode"] == "M2"


def test_agent_health_degraded_reachable_stale():
    p = agent_health(
        proxy_reachable=True,
        cache_state="stale",
        privacy_boundary_intact=True,
        mode=Mode.M2,
    )
    assert p.status is HealthStatus.DEGRADED


def test_agent_health_degraded_unreachable_fresh():
    p = agent_health(
        proxy_reachable=False,
        cache_state="fresh",
        privacy_boundary_intact=True,
        mode=Mode.M1,
    )
    assert p.status is HealthStatus.DEGRADED


def test_agent_health_down_when_boundary_breached():
    p = agent_health(
        proxy_reachable=True,
        cache_state="fresh",
        privacy_boundary_intact=False,
        mode=Mode.M2,
    )
    assert p.status is HealthStatus.DOWN


def test_agent_health_down_when_cache_invalid():
    p = agent_health(
        proxy_reachable=True,
        cache_state="invalid",
        privacy_boundary_intact=True,
        mode=Mode.M2,
    )
    assert p.status is HealthStatus.DOWN


def test_agent_health_down_when_cache_revoked():
    p = agent_health(
        proxy_reachable=True,
        cache_state="revoked",
        privacy_boundary_intact=True,
        mode=Mode.M2,
    )
    assert p.status is HealthStatus.DOWN


def test_agent_health_down_when_unreachable_stale():
    p = agent_health(
        proxy_reachable=False,
        cache_state="stale",
        privacy_boundary_intact=True,
        mode=Mode.M2,
    )
    assert p.status is HealthStatus.DOWN


def test_agent_health_uses_current_mode_when_unset():
    selection_mod.record_selection(Mode.M3)
    p = agent_health(
        proxy_reachable=True, cache_state="fresh", privacy_boundary_intact=True
    )
    assert p.mode is Mode.M3


def test_agent_health_rejects_unknown_cache_state():
    with pytest.raises(ValueError):
        agent_health(
            proxy_reachable=True,
            cache_state="lol",
            privacy_boundary_intact=True,
            mode=Mode.M2,
        )


# ---------------------------------------------------------------------------
# REQ-3299-008 — surface contracts + forbidden inputs
# ---------------------------------------------------------------------------


def test_surface_contracts_all_three_present():
    assert set(SURFACES.keys()) == {
        Surface.BROWSER_EXTENSION,
        Surface.IDE_CLI,
        Surface.DIRECT_API,
    }
    for contract in SURFACES.values():
        assert isinstance(contract, SurfaceContract)
        assert contract.allowed_keys
        assert contract.forbidden_examples


def test_sanitize_browser_extension_allowed_keys():
    ok = sanitize_surface_input(
        Surface.BROWSER_EXTENSION,
        {
            "action_class": "tool_execution",
            "target_url": "https://example.com",
            "operator_id": "u1",
            "requested_scope": "read",
        },
    )
    assert "action_class" in ok and "target_url" in ok


def test_sanitize_rejects_browser_forbidden_key():
    with pytest.raises(ForbiddenInputError):
        sanitize_surface_input(
            Surface.BROWSER_EXTENSION,
            {"action_class": "x", "page_content": "secrets"},
        )


def test_sanitize_rejects_ide_shell_history():
    with pytest.raises(ForbiddenInputError):
        sanitize_surface_input(
            Surface.IDE_CLI,
            {"action_class": "shell", "shell_history": ["rm -rf /"]},
        )


def test_sanitize_rejects_direct_api_raw_credential():
    with pytest.raises(ForbiddenInputError):
        sanitize_surface_input(
            Surface.DIRECT_API,
            {"action_class": "credential", "raw_credential": "hunter2"},
        )


def test_sanitize_surfaces_mapping_immutable():
    with pytest.raises(TypeError):
        SURFACES[Surface.BROWSER_EXTENSION] = SURFACES[Surface.IDE_CLI]  # type: ignore[index]


# ---------------------------------------------------------------------------
# Public surface exports
# ---------------------------------------------------------------------------


def test_public_surface_exports():
    expected = {
        "EndpointAgent",
        "Denial",
        "DenialReason",
        "build_denial",
        "HealthStatus",
        "agent_health",
        "InvalidProxyResponse",
        "ProxyClient",
        "ProxyResponse",
        "SURFACES",
        "ForbiddenInputError",
        "Surface",
        "SurfaceContract",
        "sanitize_surface_input",
    }
    assert expected.issubset(set(ea.__all__))


def test_proxy_client_records_contact_ts():
    client = ProxyClient(_permit_transport)
    assert client.last_contact_ts is None
    client.evaluate("tool_execution", "r", {})
    assert client.last_contact_ts == "2026-05-17T00:00:00Z"


def test_proxy_response_dataclass_fields():
    r = ProxyResponse(decision="permit", evidence_block_ref="e", rule_id="r")
    assert r.decision == "permit"
    assert r.missing_authority_fields == ()
    assert r.reason is None
