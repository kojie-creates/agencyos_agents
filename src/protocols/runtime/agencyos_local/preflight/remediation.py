"""Failure reason -> remediation hint catalogue (WQ-UNI-3308).

Closed set. Adding a new reason here requires updating the architect
design + the corresponding check + the test catalogue assertion.
"""

from __future__ import annotations

from enum import Enum
from types import MappingProxyType
from typing import Mapping


class FailureReason(str, Enum):
    AGENT_DOWN = "agent-down"
    AGENT_DEGRADED_MODE_STRICT = "agent-degraded-mode-strict"
    AGENT_MODE_MISMATCH = "agent-mode-mismatch"
    PROXY_UNREACHABLE = "proxy-unreachable"
    STALE_POLICY = "stale-policy"
    REVOKED_POLICY = "revoked-policy"
    INVALID_POLICY = "invalid-policy"
    BOUNDARY_VIOLATION = "boundary-violation"
    PRECONDITION_FAILURE = "precondition-failure"


_HINTS: dict[FailureReason, str] = {
    FailureReason.AGENT_DOWN: "Endpoint agent not running. Start agent service then retry.",
    FailureReason.AGENT_DEGRADED_MODE_STRICT: (
        "Endpoint agent degraded; current mode does not allow degraded session "
        "start. Restore proxy connectivity or switch mode via re-onboarding."
    ),
    FailureReason.AGENT_MODE_MISMATCH: "Agent-reported mode differs from configured mode. Re-onboard to reconcile.",
    FailureReason.PROXY_UNREACHABLE: "Tool proxy unreachable within timeout. Verify proxy service then retry.",
    FailureReason.STALE_POLICY: "Active rule pack stale. Refresh policy then retry.",
    FailureReason.REVOKED_POLICY: "Active rule pack revoked. Acquire current pack then retry.",
    FailureReason.INVALID_POLICY: "Active rule pack failed signature/structure validation. Reinstall pack then retry.",
    FailureReason.BOUNDARY_VIOLATION: (
        "Privacy boundary violated (recording/monitoring enabled without consent). "
        "Disable or approve per privacy boundary contract."
    ),
    FailureReason.PRECONDITION_FAILURE: (
        "Threat-model precondition failure (tenant isolation, operator boundaries, "
        "or misuse guards inactive). Restore preconditions then retry."
    ),
}


REMEDIATION_HINTS: Mapping[FailureReason, str] = MappingProxyType(_HINTS)


def remediation_for(reason: FailureReason) -> str:
    """Return the canonical remediation hint for ``reason``."""
    return REMEDIATION_HINTS[reason]
