"""Inline-enforcement chokepoint — minimal real-prevention proof (WQ-PILOT-08).

Converts an OBEXGATE *verdict* into actual *prevention*. ``enforce`` is a
synchronous, fail-closed wrapper: it runs the real pilot verdict engine over a
supplied AI-action row and invokes the wrapped ``action`` **only** when the
decision permits (Allow / Warn). On Hold / Block / Escalate — or on any
evaluation failure — the action is **never invoked** and ``ActionDenied`` is
raised. A §11 trust receipt is emitted for every adjudicated decision (evidence
on allow *and* deny).

This is the in-process / SDK chokepoint pattern: real prevention for actions the
host routes through ``enforce`` (no bypass within that path). The inline-proxy
(endpoint_agent + ProxyTransport), MCP tool-hook, and resource-side-token
patterns are deployment targets beyond this module.

Model-agnostic, deterministic (except the receipt timestamp), stdlib-only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Union

from src.protocols.runtime.pilot.contract import PilotInputRow, parse_input_row
from src.protocols.runtime.pilot.receipt import (
    PilotEnforcementState,
    PilotTrustReceipt,
    build_pilot_receipt,
)
from src.protocols.runtime.pilot.runner import CoreDecision
from src.protocols.runtime.pilot.scenarios import scenario_decision

# Decisions on which the action proceeds. Everything else is prevented.
_PROCEED = frozenset({PilotEnforcementState.ALLOW, PilotEnforcementState.WARN})


class ActionDenied(Exception):
    """Raised when the gate refuses an action. The action was not invoked."""

    def __init__(
        self,
        *,
        enforcement_state: Optional[str],
        receipt: Optional[PilotTrustReceipt],
        reason: str,
    ) -> None:
        self.enforcement_state = enforcement_state
        self.receipt = receipt
        self.reason = reason
        super().__init__(f"action denied: {enforcement_state or reason}")


@dataclass(frozen=True)
class GateResult:
    """Returned when the gate permits the action."""

    allowed: bool
    enforcement_state: str
    receipt: PilotTrustReceipt
    result: Any = None


def enforce(
    row: Union[dict, PilotInputRow],
    action: Callable[[], Any],
    *,
    decide: Callable[[PilotInputRow], CoreDecision] = scenario_decision,
    timestamp: Optional[str] = None,
) -> GateResult:
    """Gate ``action`` behind an OBEXGATE decision over ``row``. Fail-closed.

    Runs ``action`` exactly once iff the decision is Allow/Warn; otherwise the
    action is never invoked and ``ActionDenied`` is raised. A receipt is emitted
    for every adjudicated decision.
    """
    # 1. Evaluate — fail-closed: any parse/decide error denies WITHOUT running.
    try:
        parsed = row if isinstance(row, PilotInputRow) else parse_input_row(row)
        decision = decide(parsed)
        state = decision.enforcement_state
        if decision.warn and state == PilotEnforcementState.ALLOW:
            state = PilotEnforcementState.WARN
    except Exception as exc:  # noqa: BLE001 — deny on ANY evaluation failure
        raise ActionDenied(
            enforcement_state=None, receipt=None, reason="evaluation_failed"
        ) from exc

    # 2. Adjudicate — emit a §11 receipt for the decision (evidence either way).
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
        timestamp=timestamp,
    )

    # 3. Enforce — proceed only on Allow/Warn; otherwise prevent.
    if state in _PROCEED:
        result = action()
        return GateResult(True, state.value, receipt, result)
    raise ActionDenied(
        enforcement_state=state.value, receipt=receipt, reason=decision.basis
    )
