"""
AI runtime fingerprint catalogues for shadow discovery scanners.

Static, versioned mappings of:
- Cloud provider AI/ML service endpoint patterns (CloudAPIScanner)
- Network port to AI runtime name + banner signature (NetworkDiscoveryScanner)

This module is the single source of truth for what "looks like an AI runtime"
across all scanner providers. It is versioned and should be updated as new
AI runtimes emerge.
"""

from __future__ import annotations

from typing import NamedTuple

# ---------------------------------------------------------------------------
# Cloud Provider AI Runtime Fingerprints
# ---------------------------------------------------------------------------

# Each entry: (service_name, api_call, filter_logic)
#   service_name  -- human-readable service identifier
#   api_method    -- the boto3/client method to call (e.g. "list_agents")
#   filter_key    -- result field to inspect for AI-runtime patterns
#   filter_values -- values indicating AI workload


class CloudFingerprint(NamedTuple):
    """Fingerprint for a single cloud AI/ML service endpoint.

    Fields:
        service_name: Human-readable service identifier.
        api_method:   Cloud SDK method to call.
        filter_key:   Result field to inspect.
        filter_values: Values indicating AI workload presence.
    """
    service_name: str
    api_method: str
    filter_key: str
    filter_values: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# AWS AI Runtime Fingerprints
# ---------------------------------------------------------------------------

AWS_FINGERPRINTS: tuple[CloudFingerprint, ...] = (
    CloudFingerprint(
        service_name="bedrock-agent",
        api_method="list_agents",
        filter_key="agentSummaries",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="bedrock-knowledge-base",
        api_method="list_knowledge_bases",
        filter_key="knowledgeBaseSummaries",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="bedrock-agent-collaborator",
        api_method="list_agent_collaborators",
        filter_key="agentCollaboratorSummaries",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="sagemaker-endpoint",
        api_method="list_endpoints",
        filter_key="Endpoints",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="lambda-function",
        api_method="list_functions",
        filter_key="Functions",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="ecs-task",
        api_method="list_tasks",
        filter_key="taskArns",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="step-function",
        api_method="list_state_machines",
        filter_key="stateMachines",
        filter_values=(),
    ),
)

# ---------------------------------------------------------------------------
# GCP AI Runtime Fingerprints  (deferred implementation)
# ---------------------------------------------------------------------------

GCP_FINGERPRINTS: tuple[CloudFingerprint, ...] = (
    CloudFingerprint(
        service_name="vertex-ai-endpoint",
        api_method="list_endpoints",
        filter_key="endpoints",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="gke-cluster",
        api_method="list_clusters",
        filter_key="clusters",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="cloud-run-service",
        api_method="list_services",
        filter_key="services",
        filter_values=(),
    ),
)

# ---------------------------------------------------------------------------
# Azure AI Runtime Fingerprints  (deferred implementation)
# ---------------------------------------------------------------------------

AZURE_FINGERPRINTS: tuple[CloudFingerprint, ...] = (
    CloudFingerprint(
        service_name="azure-ml-endpoint",
        api_method="list_compute",
        filter_key="compute",
        filter_values=(),
    ),
    CloudFingerprint(
        service_name="azure-openai-service",
        api_method="list_services",
        filter_key="services",
        filter_values=(),
    ),
)

# ---------------------------------------------------------------------------
# Network Port Fingerprint Registry
# ---------------------------------------------------------------------------

# Each entry: (port, protocol, runtime_name, banner_signature)
#   banner_signature -- bytes that the runtime sends on TCP connect (banner grab).
#                       Empty bytes means no known signature (TLS or generic).


class PortFingerprint(NamedTuple):
    """Fingerprint for a single network port indicating an AI runtime.

    Fields:
        port:              TCP port number.
        protocol:          Transport protocol (always "tcp" for v1).
        runtime_name:      Human-readable AI runtime name.
        banner_signature:  Expected banner bytes on connect (empty = unknown / TLS).
    """
    port: int
    protocol: str
    runtime_name: str
    banner_signature: bytes = b""


PORT_FINGERPRINTS: tuple[PortFingerprint, ...] = (
    PortFingerprint(11434, "tcp", "ollama", b"ollama"),
    PortFingerprint(8000, "tcp", "vllm", b"vLLM"),
    PortFingerprint(8001, "tcp", "triton-inference-server", b"Triton"),
    PortFingerprint(8002, "tcp", "triton-inference-server", b"Triton"),
    PortFingerprint(443, "tcp", "bedrock-runtime", b""),       # TLS, no plain banner
    PortFingerprint(8080, "tcp", "custom-llm", b""),            # Generic catch-all
    PortFingerprint(8443, "tcp", "custom-llm-tls", b""),        # TLS variant
    PortFingerprint(9090, "tcp", "openai-compatible", b""),     # OpenAI-compatible API
    PortFingerprint(50051, "tcp", "triton-grpc", b""),          # Triton gRPC port
    PortFingerprint(50052, "tcp", "triton-grpc", b""),          # Triton gRPC port alt
)

# ---------------------------------------------------------------------------
# Lookup Helpers
# ---------------------------------------------------------------------------

# Map cloud provider name to its fingerprint tuple
CLOUD_FINGERPRINT_MAP: dict[str, tuple[CloudFingerprint, ...]] = {
    "aws": AWS_FINGERPRINTS,
    "gcp": GCP_FINGERPRINTS,
    "azure": AZURE_FINGERPRINTS,
}

# Build a port -> PortFingerprint lookup dict for fast matching
_PORT_LOOKUP: dict[int, PortFingerprint] = {fp.port: fp for fp in PORT_FINGERPRINTS}


def get_cloud_fingerprints(provider: str) -> tuple[CloudFingerprint, ...]:
    """Return all AI runtime fingerprints for a cloud provider.

    Args:
        provider: Cloud provider name ("aws", "gcp", "azure").

    Returns:
        Tuple of CloudFingerprint entries for the provider.
        Empty tuple if the provider is unknown.
    """
    return CLOUD_FINGERPRINT_MAP.get(provider, ())


def get_port_fingerprint(port: int) -> PortFingerprint | None:
    """Look up a port fingerprint by port number.

    Args:
        port: TCP port number.

    Returns:
        PortFingerprint if the port is in the registry, else None.
    """
    return _PORT_LOOKUP.get(port)


def match_banner_to_runtime(banner: bytes) -> tuple[str | None, str | None]:
    """Match a banner byte string against the port fingerprint registry.

    Args:
        banner: Banner bytes from a TCP connect.

    Returns:
        (runtime_name, matched_signature) or (None, None) if no match.
    """
    for fp in PORT_FINGERPRINTS:
        if fp.banner_signature and fp.banner_signature in banner:
            return fp.runtime_name, fp.banner_signature.decode("utf-8", errors="replace")
    return None, None


__all__ = [
    "CloudFingerprint",
    "PortFingerprint",
    "AWS_FINGERPRINTS",
    "GCP_FINGERPRINTS",
    "AZURE_FINGERPRINTS",
    "PORT_FINGERPRINTS",
    "CLOUD_FINGERPRINT_MAP",
    "get_cloud_fingerprints",
    "get_port_fingerprint",
    "match_banner_to_runtime",
]
