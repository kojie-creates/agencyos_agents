"""Preflight packet schema with invariant enforcement (WQ-UNI-3308)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Optional

from src.protocols.runtime.agencyos_local.onboarding.modes import Mode

COMPONENT_ORDER = (
    "endpoint_agent",
    "tool_proxy",
    "rule_pack",
    "privacy_boundary",
    "threat_model",
)


class PacketInvariantError(RuntimeError):
    """Raised when a packet construction violates the documented invariants."""


@dataclass(frozen=True)
class ComponentStatus:
    component: str
    status: str  # pass | fail | skip
    reason: Optional[str]
    remediation_hint: Optional[str]

    def to_dict(self) -> dict:
        return {
            "component": self.component,
            "status": self.status,
            "reason": self.reason,
            "remediation_hint": self.remediation_hint,
        }


@dataclass(frozen=True)
class PreflightPacket:
    preflight_id: str
    timestamp: str
    trigger: str
    mode: Mode
    result: str
    decision: str
    component_status: tuple[ComponentStatus, ...]

    def to_dict(self) -> dict:
        return {
            "preflight_id": self.preflight_id,
            "timestamp": self.timestamp,
            "trigger": self.trigger,
            "mode": self.mode.value,
            "result": self.result,
            "decision": self.decision,
            "component_status": [c.to_dict() for c in self.component_status],
        }


def _enforce_invariants(packet: PreflightPacket) -> None:
    if len(packet.component_status) != len(COMPONENT_ORDER):
        raise PacketInvariantError(
            f"component_status must have exactly {len(COMPONENT_ORDER)} entries"
        )
    declared = tuple(cs.component for cs in packet.component_status)
    if declared != COMPONENT_ORDER:
        raise PacketInvariantError(f"component_status order/identity wrong: {declared}")
    any_fail = any(cs.status == "fail" for cs in packet.component_status)
    expected_result = "fail" if any_fail else "pass"
    if packet.result != expected_result:
        raise PacketInvariantError(
            f"result must be {expected_result!r} when any_fail={any_fail}; got {packet.result!r}"
        )
    expected_decision = (
        "session_allowed" if expected_result == "pass" else "session_blocked"
    )
    if packet.decision != expected_decision:
        raise PacketInvariantError(
            f"decision must be {expected_decision!r} when result={expected_result!r}; "
            f"got {packet.decision!r}"
        )
    for cs in packet.component_status:
        if cs.status not in ("pass", "fail", "skip"):
            raise PacketInvariantError(
                f"component status must be pass/fail/skip; got {cs.status!r}"
            )


def build_packet(
    *,
    trigger: str,
    mode: Mode,
    component_status: list[ComponentStatus],
    timestamp: str,
    preflight_id: Optional[str] = None,
) -> PreflightPacket:
    """Assemble a packet, enforce invariants, return frozen result."""
    any_fail = any(cs.status == "fail" for cs in component_status)
    result = "fail" if any_fail else "pass"
    decision = "session_blocked" if any_fail else "session_allowed"
    packet = PreflightPacket(
        preflight_id=preflight_id or str(uuid.uuid4()),
        timestamp=timestamp,
        trigger=trigger,
        mode=mode,
        result=result,
        decision=decision,
        component_status=tuple(component_status),
    )
    _enforce_invariants(packet)
    return packet
