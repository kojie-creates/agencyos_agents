"""Per-component preflight check functions (WQ-UNI-3308)."""

from __future__ import annotations

from typing import Callable, Iterable, Optional, Protocol

from src.protocols.runtime.agencyos_local.endpoint_agent.health import HealthPayload, HealthStatus
from src.protocols.runtime.agencyos_local.onboarding.modes import (
    MODE_BINDINGS,
    Mode,
    PreflightTolerance,
)
from src.protocols.runtime.agencyos_local.preflight.packet import ComponentStatus
from src.protocols.runtime.agencyos_local.preflight.remediation import (
    FailureReason,
    remediation_for,
)


class AgentHealthProbe(Protocol):
    def __call__(self) -> HealthPayload: ...


class ProxyReachabilityProbe(Protocol):
    def __call__(self) -> bool: ...


class RulePackValidityProbe(Protocol):
    def __call__(self) -> tuple[str, Iterable[str]]:
        """Return ``(status, pack_ids)`` where status in {valid,stale,revoked,invalid}."""


class PrivacyBoundaryProbe(Protocol):
    def __call__(self) -> bool: ...


class ThreatModelProbe(Protocol):
    def __call__(self) -> bool: ...


def _pass(component: str) -> ComponentStatus:
    return ComponentStatus(
        component=component, status="pass", reason=None, remediation_hint=None
    )


def _fail(component: str, reason: FailureReason) -> ComponentStatus:
    return ComponentStatus(
        component=component,
        status="fail",
        reason=reason.value,
        remediation_hint=remediation_for(reason),
    )


def _skip(component: str, reason: str) -> ComponentStatus:
    return ComponentStatus(
        component=component, status="skip", reason=reason, remediation_hint=None
    )


def check_agent_health(
    probe: AgentHealthProbe,
    *,
    configured_mode: Mode,
    trigger: str,
) -> tuple[ComponentStatus, Optional[Mode]]:
    """Return (status, agent-reported mode-or-None).

    The agent-reported mode is the source of truth for downstream checks;
    callers thread it into subsequent probes via the runner.
    """
    try:
        payload = probe()
    except Exception:
        return _fail("endpoint_agent", FailureReason.AGENT_DOWN), None

    if payload.status is HealthStatus.DOWN:
        return _fail("endpoint_agent", FailureReason.AGENT_DOWN), payload.mode

    if payload.mode != configured_mode:
        return _fail("endpoint_agent", FailureReason.AGENT_MODE_MISMATCH), payload.mode

    if payload.status is HealthStatus.DEGRADED:
        tolerance = MODE_BINDINGS[payload.mode].preflight_tolerance
        if (
            tolerance is PreflightTolerance.DEGRADED_OK_ON_RESUME
            and trigger == "session_resume"
        ):
            return _pass("endpoint_agent"), payload.mode
        return (
            _fail("endpoint_agent", FailureReason.AGENT_DEGRADED_MODE_STRICT),
            payload.mode,
        )

    return _pass("endpoint_agent"), payload.mode


def check_proxy_reachability(probe: ProxyReachabilityProbe) -> ComponentStatus:
    try:
        ok = bool(probe())
    except Exception:
        ok = False
    if ok:
        return _pass("tool_proxy")
    return _fail("tool_proxy", FailureReason.PROXY_UNREACHABLE)


_PACK_FAILURE_MAP: dict[str, FailureReason] = {
    "stale": FailureReason.STALE_POLICY,
    "revoked": FailureReason.REVOKED_POLICY,
    "invalid": FailureReason.INVALID_POLICY,
}


def check_rule_pack_validity(probe: RulePackValidityProbe) -> ComponentStatus:
    try:
        status, _packs = probe()
    except Exception:
        return _fail("rule_pack", FailureReason.INVALID_POLICY)
    if status == "valid":
        return _pass("rule_pack")
    reason = _PACK_FAILURE_MAP.get(status, FailureReason.INVALID_POLICY)
    return _fail("rule_pack", reason)


def check_privacy_boundary(probe: PrivacyBoundaryProbe) -> ComponentStatus:
    try:
        ok = bool(probe())
    except Exception:
        ok = False
    if ok:
        return _pass("privacy_boundary")
    return _fail("privacy_boundary", FailureReason.BOUNDARY_VIOLATION)


def check_threat_model_preconditions(probe: ThreatModelProbe) -> ComponentStatus:
    try:
        ok = bool(probe())
    except Exception:
        ok = False
    if ok:
        return _pass("threat_model")
    return _fail("threat_model", FailureReason.PRECONDITION_FAILURE)


def skip(component: str, reason: str) -> ComponentStatus:
    """Public re-export of the skip helper for runner short-circuit use."""
    return _skip(component, reason)
