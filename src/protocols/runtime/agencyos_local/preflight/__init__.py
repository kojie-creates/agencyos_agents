"""OBEXGATE Local Builder Compliance Preflight (WQ-UNI-3308).

Session-entry checkpoint that verifies all lower OBEXGATE Local layers
(endpoint agent, tool proxy, rule pack, privacy boundary, threat model)
before a builder session starts. Failure blocks the session.
"""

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
)
from src.protocols.runtime.agencyos_local.preflight.packet import (
    ComponentStatus,
    PacketInvariantError,
    PreflightPacket,
)
from src.protocols.runtime.agencyos_local.preflight.remediation import (
    FailureReason,
    remediation_for,
)
from src.protocols.runtime.agencyos_local.preflight.runner import (
    Trigger,
    run_preflight,
)

__all__ = [
    "AgentHealthProbe",
    "PrivacyBoundaryProbe",
    "ProxyReachabilityProbe",
    "RulePackValidityProbe",
    "ThreatModelProbe",
    "check_agent_health",
    "check_privacy_boundary",
    "check_proxy_reachability",
    "check_rule_pack_validity",
    "check_threat_model_preconditions",
    "ComponentStatus",
    "PacketInvariantError",
    "PreflightPacket",
    "FailureReason",
    "remediation_for",
    "Trigger",
    "run_preflight",
]
