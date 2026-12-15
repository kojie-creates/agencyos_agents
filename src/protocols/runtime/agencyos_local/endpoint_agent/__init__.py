"""OBEXGATE Local endpoint agent (WQ-UNI-3299).

Pass-through delegate between AI tool invocation surfaces and the Level 3
tool proxy. No bypass path. Fail-closed on proxy unreachability, denial,
or invalid response.
"""

from src.protocols.runtime.agencyos_local.endpoint_agent.agent import EndpointAgent
from src.protocols.runtime.agencyos_local.endpoint_agent.denial import (
    Denial,
    DenialReason,
    build_denial,
)
from src.protocols.runtime.agencyos_local.endpoint_agent.health import HealthStatus, agent_health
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

__all__ = [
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
]
