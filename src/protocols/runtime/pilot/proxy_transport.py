"""Inline-proxy enforcement — concrete ProxyTransport backed by OBEXGATE (WQ-PILOT-09).

Wires the existing out-of-process endpoint agent (``obexgate_local.endpoint_agent``,
WQ-UNI-3299: pass-through delegate, fail-closed, no-bypass, 6-row state machine) to
the real pilot verdict engine. Its "Level 3 tool proxy" was an unimplemented
``ProxyTransport`` Protocol; ``PilotVerdictTransport`` is the concrete backend.

An out-of-process AI tool whose invocation surface routes through the endpoint
agent is therefore governed by OBEXGATE: permitted only on Allow/Warn, prevented
on Hold/Block/Escalate, and fail-closed on a bad row or a degraded agent state.

Model-agnostic, deterministic (except the receipt timestamp), stdlib-only.
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Union

from src.protocols.runtime.agencyos_local.endpoint_agent.agent import AgentContext, EndpointAgent
from src.protocols.runtime.agencyos_local.endpoint_agent.denial import Denial
from src.protocols.runtime.agencyos_local.endpoint_agent.proxy_client import (
    ProxyClient,
    ProxyResponse,
)
from src.protocols.runtime.agencyos_local.onboarding.modes import Mode

from src.protocols.runtime.pilot.contract import parse_input_row
from src.protocols.runtime.pilot.inline_gate import ActionDenied, GateResult
from src.protocols.runtime.pilot.receipt import (
    PilotEnforcementState,
    PilotTrustReceipt,
    build_pilot_receipt,
)
from src.protocols.runtime.pilot.runner import CoreDecision
from src.protocols.runtime.pilot.scenarios import scenario_decision

#: Healthy agent context — online, proxy reachable, fresh policy, boundary intact.
ONLINE_REACHABLE = AgentContext(
    online=True, proxy_reachable=True, cache_state="fresh", privacy_boundary_intact=True
)

_PROCEED = frozenset({PilotEnforcementState.ALLOW, PilotEnforcementState.WARN})


class PilotVerdictTransport:
    """Concrete ``ProxyTransport``: the Level-3 proxy backed by the verdict engine.

    Maps the proxy call's ``context`` to a governance-ready row, runs the real
    decision, emits a §11 receipt, and returns a permit/deny dict conforming to
    the ``ProxyClient`` contract. A bad row raises ``ValueError`` (fail-closed):
    ``ProxyClient`` converts it to ``InvalidProxyResponse`` and the agent denies.
    """

    def __init__(
        self,
        *,
        decide: Callable[[Any], CoreDecision] = scenario_decision,
        timestamp: Optional[str] = None,
    ) -> None:
        self._decide = decide
        self._timestamp = timestamp

    def __call__(self, action_class: str, payload_ref: str, context: dict) -> dict:
        parsed = parse_input_row(context)  # raises ValueError on a bad row
        decision = self._decide(parsed)
        state = decision.enforcement_state
        if decision.warn and state == PilotEnforcementState.ALLOW:
            state = PilotEnforcementState.WARN
        receipt = build_pilot_receipt(
            enforcement_state=state,
            receipt_id=f"r:{parsed.ai_action_id}",
            ai_action_id=parsed.ai_action_id,
            encounter_id=parsed.encounter_id,
            record_id=parsed.record_id,
            scenario=parsed.scenario,
            decision_point=parsed.decision_point,
            actor=parsed.actor,
            org=parsed.org,
            authority_source=parsed.authority_source,
            authority_state=parsed.authority_state,
            sovereignty_class=parsed.sovereignty_class,
            rule_invoked=parsed.rule_invoked,
            consent_status=parsed.consent_status,
            vendor_location=parsed.vendor_location,
            demographic_context=parsed.demographic_context,
            fairness_flag=parsed.fairness_flag,
            equity_assessment_outcome=parsed.equity_assessment_outcome,
            escalation_target=decision.escalation_target,
            lineage_ref=parsed.lineage_hash or "",
            prior_evidence_hash=None,
            timestamp=self._timestamp,
        )
        if state in _PROCEED:
            return {
                "decision": "permit",
                "evidence_block_ref": receipt.evidence_hash,
                "rule_id": parsed.rule_invoked,
                "contact_ts": receipt.timestamp,
            }
        return {
            "decision": "deny",
            "reason": decision.basis,
            "evidence_block_ref": receipt.evidence_hash,
            "rule_id": parsed.rule_invoked,
            "remediation_hint": f"{state.value} — refer to InDA governance",
            # WQ-ARCH-04: carry the full §11 receipt + state token across the
            # proxy boundary so a proxy deny emits the same custody evidence as
            # the inline path. Receipt already built at :62 — do not rebuild.
            "enforcement_state": state.value,
            "receipt": receipt.to_dict(),
        }


def build_endpoint_agent(
    *,
    decide: Callable[[Any], CoreDecision] = scenario_decision,
    timestamp: Optional[str] = None,
) -> EndpointAgent:
    """The WQ-UNI-3299 endpoint agent wired to OBEXGATE's verdict engine."""
    return EndpointAgent(
        ProxyClient(PilotVerdictTransport(decide=decide, timestamp=timestamp))
    )


def guard_via_proxy(
    context: dict,
    action: Callable[[], Any],
    *,
    action_class: str = "tool_execution",
    agent_context: AgentContext = ONLINE_REACHABLE,
    mode: Mode = Mode.M4,
    decide: Callable[[Any], CoreDecision] = scenario_decision,
    timestamp: Optional[str] = None,
) -> GateResult:
    """Gate an out-of-process ``action`` behind the endpoint agent + OBEXGATE.

    Runs the full agent path; invokes ``action`` exactly once iff the agent
    returns a permit ``ProxyResponse``. Any ``Denial`` (proxy deny, invalid
    response, or a degraded-state block) prevents the action and raises
    ``ActionDenied``.
    """
    agent = build_endpoint_agent(decide=decide, timestamp=timestamp)
    outcome: Union[ProxyResponse, Denial] = agent.evaluate(
        action_class, "payload-ref", context, agent_context=agent_context, mode=mode
    )
    if isinstance(outcome, ProxyResponse) and outcome.decision == "permit":
        return GateResult(True, "permit", outcome, action())  # type: ignore[arg-type]
    reason = outcome.reason.value if isinstance(outcome, Denial) else "denied"
    # WQ-ARCH-04: on a proxy deny the Denial carries the serialized §11 receipt
    # + state token; reconstruct the receipt object so ActionDenied.receipt is
    # the same TYPE the inline path raises (PilotTrustReceipt). Degraded-state /
    # invalid-response denials carry no verdict -> receipt stays None (still
    # denies, fail-closed — mirrors inline_gate's evaluation_failed branch).
    enforcement_state = (
        outcome.enforcement_state if isinstance(outcome, Denial) else None
    )
    receipt = None
    if isinstance(outcome, Denial) and outcome.receipt is not None:
        receipt = PilotTrustReceipt(**outcome.receipt)
    raise ActionDenied(
        enforcement_state=enforcement_state, receipt=receipt, reason=f"proxy:{reason}"
    )
