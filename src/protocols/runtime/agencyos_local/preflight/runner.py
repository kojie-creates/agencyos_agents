"""Preflight orchestrator (WQ-UNI-3308).

Runs the five component checks in fixed order; applies the
trigger-specific short-circuit policy; returns a structured packet.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from src.protocols.runtime.agencyos_local.onboarding.modes import Mode
from src.protocols.runtime.agencyos_local.onboarding.selection import current_mode as _current_mode
from src.protocols.runtime.agencyos_local.preflight.checks import (
    AgentHealthProbe,
    PrivacyBoundaryProbe,
    ProxyReachabilityProbe,
    RulePackValidityProbe,
    ThreatModelProbe,
    check_agent_health,
    check_privacy_boundary,
    check_proxy_reachability,
    check_rule_pack_validity,
    check_threat_model_preconditions,
    skip,
)
from src.protocols.runtime.agencyos_local.preflight.packet import (
    COMPONENT_ORDER,
    ComponentStatus,
    PreflightPacket,
    build_packet,
)


class Trigger(str, Enum):
    SESSION_START = "session_start"
    SESSION_RESUME = "session_resume"
    USER_REQUEST = "user_request"


_RESUME_SCOPE_COMPONENTS = frozenset({"endpoint_agent", "rule_pack"})


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S%z")


def run_preflight(
    *,
    trigger: Trigger,
    agent_probe: AgentHealthProbe,
    proxy_probe: ProxyReachabilityProbe,
    pack_probe: RulePackValidityProbe,
    boundary_probe: PrivacyBoundaryProbe,
    threat_probe: ThreatModelProbe,
    configured_mode: Optional[Mode] = None,
    timestamp: Optional[str] = None,
) -> PreflightPacket:
    """Run the preflight check suite.

    * ``session_start``: full preflight, short-circuit ON.
    * ``session_resume``: only endpoint_agent + rule_pack; other three skipped.
    * ``user_request``: full preflight, short-circuit OFF (full diagnostics).
    """
    mode = configured_mode if configured_mode is not None else _current_mode()
    ts = timestamp or _now_iso()

    statuses: dict[str, ComponentStatus] = {}

    # 1. agent health (always runs)
    agent_status, _agent_mode = check_agent_health(
        agent_probe, configured_mode=mode, trigger=trigger.value
    )
    statuses["endpoint_agent"] = agent_status

    short_circuit_active = trigger is Trigger.SESSION_START
    failed = agent_status.status == "fail"

    if trigger is Trigger.SESSION_RESUME:
        # Degraded scope: skip proxy, boundary, threat. Short-circuit pack
        # check if agent failed (session will be blocked regardless).
        statuses["tool_proxy"] = skip("tool_proxy", "resume-degraded-scope")
        if failed:
            statuses["rule_pack"] = skip("rule_pack", "short-circuit-after-agent-fail")
        else:
            statuses["rule_pack"] = check_rule_pack_validity(pack_probe)
        statuses["privacy_boundary"] = skip("privacy_boundary", "resume-degraded-scope")
        statuses["threat_model"] = skip("threat_model", "resume-degraded-scope")
        return _assemble(trigger, mode, ts, statuses)

    # session_start or user_request
    def _run_or_skip(name: str, runner_fn) -> None:
        nonlocal failed
        if failed and short_circuit_active:
            statuses[name] = skip(name, "short-circuit-after-prior-fail")
            return
        result = runner_fn()
        statuses[name] = result
        if result.status == "fail":
            failed = True

    _run_or_skip("tool_proxy", lambda: check_proxy_reachability(proxy_probe))
    _run_or_skip("rule_pack", lambda: check_rule_pack_validity(pack_probe))
    _run_or_skip("privacy_boundary", lambda: check_privacy_boundary(boundary_probe))
    _run_or_skip("threat_model", lambda: check_threat_model_preconditions(threat_probe))

    return _assemble(trigger, mode, ts, statuses)


def _assemble(
    trigger: Trigger,
    mode: Mode,
    timestamp: str,
    statuses: dict[str, ComponentStatus],
) -> PreflightPacket:
    ordered = [statuses[name] for name in COMPONENT_ORDER]
    return build_packet(
        trigger=trigger.value,
        mode=mode,
        component_status=ordered,
        timestamp=timestamp,
    )
