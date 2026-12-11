"""Endpoint agent — pass-through delegate (WQ-UNI-3299).

Implements the 6-row state table from the architect design. Every
high-risk evaluation goes through the Level 3 proxy. No bypass.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Union

from src.protocols.runtime.agencyos_local.endpoint_agent.denial import (
    Denial,
    DenialReason,
    build_denial,
)
from src.protocols.runtime.agencyos_local.endpoint_agent.proxy_client import (
    InvalidProxyResponse,
    ProxyClient,
    ProxyResponse,
)
from src.protocols.runtime.agencyos_local.onboarding.modes import Mode
from src.protocols.runtime.agencyos_local.onboarding.selection import current_mode

_REMEDIATION_HINTS: dict[DenialReason, str] = {
    DenialReason.PROXY_UNREACHABLE: "Tool proxy unreachable. Restore connectivity then retry.",
    DenialReason.PROXY_DENIED: "Proxy denied per policy.",
    DenialReason.PROXY_INVALID_RESPONSE: "Tool proxy returned an invalid response. Check proxy version and configuration.",
    DenialReason.OFFLINE_WITH_FRESH_CACHE: "Offline with cached policy. High-risk actions blocked until online.",
    DenialReason.STALE_CACHE: "Policy cache stale. Refresh policy then retry.",
    DenialReason.POLICY_INVALID: "Active policy failed validation. Reinstall rule pack.",
    DenialReason.POLICY_REVOKED: "Active policy revoked. Acquire current rule pack.",
    DenialReason.PRIVACY_BOUNDARY_VIOLATION: "Privacy boundary violated. Disable monitoring or grant explicit consent.",
}


_HIGH_RISK_CLASSES = frozenset(
    {
        "tool_execution",
        "credential",
        "deploy",
        "publish",
        "payment",
        "export",
        "shell",
        "file",
    }
)
_LOW_RISK_READONLY = frozenset({"read_only_assessment", "read_only_query"})


class AgentState(str, Enum):
    ONLINE_PROXY_REACHABLE = "online+proxy-reachable"
    ONLINE_PROXY_UNREACHABLE = "online+proxy-unreachable"
    OFFLINE_FRESH_CACHE = "offline+fresh-cache"
    OFFLINE_STALE_CACHE = "offline+stale-cache"
    POLICY_INVALID = "policy-invalid"
    POLICY_REVOKED = "policy-revoked"


@dataclass(frozen=True)
class AgentContext:
    online: bool
    proxy_reachable: bool
    cache_state: str  # fresh | stale | invalid | revoked | none
    privacy_boundary_intact: bool


def _resolve_state(ctx: AgentContext) -> AgentState:
    if ctx.cache_state == "invalid":
        return AgentState.POLICY_INVALID
    if ctx.cache_state == "revoked":
        return AgentState.POLICY_REVOKED
    if ctx.online and ctx.proxy_reachable:
        return AgentState.ONLINE_PROXY_REACHABLE
    if ctx.online and not ctx.proxy_reachable:
        return AgentState.ONLINE_PROXY_UNREACHABLE
    if ctx.cache_state == "fresh":
        return AgentState.OFFLINE_FRESH_CACHE
    return AgentState.OFFLINE_STALE_CACHE


def _is_high_risk(action_class: str) -> bool:
    return action_class in _HIGH_RISK_CLASSES


def _is_low_risk_readonly(action_class: str) -> bool:
    return action_class in _LOW_RISK_READONLY


class EndpointAgent:
    """Pass-through delegate. No decision authority of its own."""

    def __init__(self, proxy: ProxyClient) -> None:
        self._proxy = proxy

    def evaluate(
        self,
        action_class: str,
        payload_ref: str,
        context: dict,
        *,
        agent_context: AgentContext,
        mode: Optional[Mode] = None,
    ) -> Union[ProxyResponse, Denial]:
        active_mode = mode if mode is not None else current_mode()

        if not agent_context.privacy_boundary_intact:
            return build_denial(
                DenialReason.PRIVACY_BOUNDARY_VIOLATION,
                mode=active_mode,
                remediation_hint=_REMEDIATION_HINTS[
                    DenialReason.PRIVACY_BOUNDARY_VIOLATION
                ],
            )

        state = _resolve_state(agent_context)

        if state is AgentState.POLICY_INVALID:
            return build_denial(
                DenialReason.POLICY_INVALID,
                mode=active_mode,
                remediation_hint=_REMEDIATION_HINTS[DenialReason.POLICY_INVALID],
            )
        if state is AgentState.POLICY_REVOKED:
            return build_denial(
                DenialReason.POLICY_REVOKED,
                mode=active_mode,
                remediation_hint=_REMEDIATION_HINTS[DenialReason.POLICY_REVOKED],
            )

        if state is AgentState.ONLINE_PROXY_REACHABLE:
            return self._delegate(action_class, payload_ref, context, active_mode)

        # State implies offline or proxy-unreachable. High-risk always blocked.
        if _is_high_risk(action_class):
            reason = {
                AgentState.ONLINE_PROXY_UNREACHABLE: DenialReason.PROXY_UNREACHABLE,
                AgentState.OFFLINE_FRESH_CACHE: DenialReason.OFFLINE_WITH_FRESH_CACHE,
                AgentState.OFFLINE_STALE_CACHE: DenialReason.STALE_CACHE,
            }[state]
            return build_denial(
                reason,
                mode=active_mode,
                remediation_hint=_REMEDIATION_HINTS[reason],
            )

        # Low-risk read-only: allow per cached approval policy (online+unreachable
        # or offline+fresh-cache). Stale cache blocks everything policy-dependent.
        if state is AgentState.OFFLINE_STALE_CACHE:
            return build_denial(
                DenialReason.STALE_CACHE,
                mode=active_mode,
                remediation_hint=_REMEDIATION_HINTS[DenialReason.STALE_CACHE],
            )
        if _is_low_risk_readonly(action_class):
            # Synthesize a "permit" ProxyResponse without contacting proxy.
            return ProxyResponse(
                decision="permit",
                evidence_block_ref="cache-approval",
                rule_id="cached-low-risk-readonly",
            )

        # Unclassified action under degraded state: fail closed.
        reason = (
            DenialReason.PROXY_UNREACHABLE
            if state is AgentState.ONLINE_PROXY_UNREACHABLE
            else DenialReason.OFFLINE_WITH_FRESH_CACHE
        )
        return build_denial(
            reason,
            mode=active_mode,
            remediation_hint=_REMEDIATION_HINTS[reason],
        )

    def _delegate(
        self,
        action_class: str,
        payload_ref: str,
        context: dict,
        active_mode: Mode,
    ) -> Union[ProxyResponse, Denial]:
        try:
            response = self._proxy.evaluate(action_class, payload_ref, context)
        except InvalidProxyResponse:
            return build_denial(
                DenialReason.PROXY_INVALID_RESPONSE,
                mode=active_mode,
                remediation_hint=_REMEDIATION_HINTS[
                    DenialReason.PROXY_INVALID_RESPONSE
                ],
            )
        if response.decision == "deny":
            return build_denial(
                DenialReason.PROXY_DENIED,
                mode=active_mode,
                remediation_hint=response.remediation_hint
                or _REMEDIATION_HINTS[DenialReason.PROXY_DENIED],
                missing_authority_fields=response.missing_authority_fields,
                rule_id=response.rule_id,
                evidence_digest=response.evidence_block_ref,
                # WQ-ARCH-04: forward the §11 receipt + state token from the
                # proxy verdict so guard_via_proxy can surface the same custody
                # evidence as the inline path.
                enforcement_state=response.enforcement_state,
                receipt=response.receipt,
            )
        return response
