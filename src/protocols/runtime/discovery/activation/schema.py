"""
Shadow discovery activation form schema (WQ-UNI-3106).

Frozen dataclasses representing the eight sections of the discovery
activation intake form. All enum values are explicit strings (stdlib-only,
no Python Enum class). All timestamps are plain ISO8601 strings.

Admissibility rules (consistent with runtime.discovery.schema):
  1. All dataclasses are frozen -- no mutation after construction.
  2. All enum values are explicit strings -- no inference or defaults.
  3. All timestamps are ISO8601 UTC as plain str.
  4. stdlib only -- no third-party imports.
"""

from __future__ import annotations

from dataclasses import dataclass

# Valid string literals for scan_mode
SCAN_MODE_ACTIVE = "active"
SCAN_MODE_PASSIVE = "passive"
_VALID_SCAN_MODES = frozenset({SCAN_MODE_ACTIVE, SCAN_MODE_PASSIVE})

# Valid string literals for cloud_provider
CLOUD_PROVIDER_AWS = "aws"
CLOUD_PROVIDER_AZURE = "azure"
CLOUD_PROVIDER_GCP = "gcp"
CLOUD_PROVIDER_ON_PREM = "on_prem"
_VALID_CLOUD_PROVIDERS = frozenset({
    CLOUD_PROVIDER_AWS,
    CLOUD_PROVIDER_AZURE,
    CLOUD_PROVIDER_GCP,
    CLOUD_PROVIDER_ON_PREM,
})

# Valid topology tiers
_VALID_TOPOLOGY_TIERS = frozenset({1, 2, 3, 4})


@dataclass(frozen=True)
class EnvironmentScope:
    """Network and environment boundary definition for a discovery engagement.

    Fields:
        cidr_ranges      -- IPv4/IPv6 CIDR ranges to include in scope.
        vpc_vnet_ids     -- Cloud VPC or VNet identifiers.
        envs_in_scope    -- Environment tier labels (e.g. "prod", "staging", "dev").
    """
    cidr_ranges: tuple[str, ...]
    vpc_vnet_ids: tuple[str, ...]
    envs_in_scope: tuple[str, ...]


@dataclass(frozen=True)
class AIRuntimeInventory:
    """Known AI runtime endpoints and gateways within scope.

    Fields:
        known_ports          -- TCP/UDP port numbers associated with AI runtimes.
        custom_endpoints     -- Fully qualified endpoint URLs for known AI services.
        api_gateway_base_urls -- Base URLs for API gateways fronting AI backends.
    """
    known_ports: tuple[int, ...]
    custom_endpoints: tuple[str, ...]
    api_gateway_base_urls: tuple[str, ...]


@dataclass(frozen=True)
class ScanAuthorization:
    """Practitioner-signed authorization record for a scan engagement.

    Fields:
        scan_mode       -- Scan mode: "active" (probe) or "passive" (observe).
        authorized_by   -- Full name of the authorizing individual.
        authorized_role -- Organizational role of the authorizing individual.
        authorized_at   -- ISO8601 UTC timestamp of authorization.
        scope_limit     -- Plain-text description of any explicit out-of-scope areas.

    Raises:
        ValueError: if scan_mode is not "active" or "passive".
    """
    scan_mode: str
    authorized_by: str
    authorized_role: str
    authorized_at: str
    scope_limit: str

    def __post_init__(self) -> None:
        if self.scan_mode not in _VALID_SCAN_MODES:
            raise ValueError(
                f"scan_mode must be one of {sorted(_VALID_SCAN_MODES)!r}, "
                f"got {self.scan_mode!r}"
            )


@dataclass(frozen=True)
class LogSources:
    """Log source availability flags and export mechanism for a discovery engagement.

    Fields:
        vpc_flow_logs        -- True if VPC/VNet flow logs are available.
        dns_query_logs       -- True if DNS query logs are available.
        proxy_egress_logs    -- True if proxy or egress logs are available.
        log_export_mechanism -- Description of how logs are exported (e.g. "S3", "SIEM").
    """
    vpc_flow_logs: bool
    dns_query_logs: bool
    proxy_egress_logs: bool
    log_export_mechanism: str


@dataclass(frozen=True)
class IdentityFabric:
    """Cloud identity and credential scope for a discovery engagement.

    Fields:
        cloud_provider       -- Cloud provider: "aws", "azure", "gcp", or "on_prem".
        iam_credential_scope -- Description of IAM credential access granted for the scan.

    Raises:
        ValueError: if cloud_provider is not a recognized value.
    """
    cloud_provider: str
    iam_credential_scope: str

    def __post_init__(self) -> None:
        if self.cloud_provider not in _VALID_CLOUD_PROVIDERS:
            raise ValueError(
                f"cloud_provider must be one of {sorted(_VALID_CLOUD_PROVIDERS)!r}, "
                f"got {self.cloud_provider!r}"
            )


@dataclass(frozen=True)
class ExistingGovernance:
    """Pre-existing governance registrations relevant to the discovery engagement.

    Fields:
        registered_agent_ids       -- IDs of agents already registered in Witness.
        registration_export_format -- Format of the registration export (e.g. "json", "csv").
    """
    registered_agent_ids: tuple[str, ...]
    registration_export_format: str


@dataclass(frozen=True)
class DeploymentContext:
    """Deployment topology and jurisdictional context for the engagement.

    Fields:
        topology_tier         -- Deployment topology tier (1–4, matching OBEXGATE topology).
        jurisdiction          -- Primary legal jurisdiction (e.g. "UK", "EU", "US").
        sovereign_constraints -- Plain-text description of sovereignty or data-residency limits.

    Raises:
        ValueError: if topology_tier is not in range 1–4.
    """
    topology_tier: int
    jurisdiction: str
    sovereign_constraints: str

    def __post_init__(self) -> None:
        if self.topology_tier not in _VALID_TOPOLOGY_TIERS:
            raise ValueError(
                f"topology_tier must be 1, 2, 3, or 4, got {self.topology_tier!r}"
            )


@dataclass(frozen=True)
class DiscoveryActivationConfig:
    """Complete activation form for a shadow discovery engagement.

    Composes all seven section schemas into a single intake record.
    This is the root object accepted by submit_activation.

    Fields:
        environment_scope    -- Network and environment boundary definition.
        ai_runtime_inventory -- Known AI runtime endpoints and gateways.
        scan_authorization   -- Practitioner-signed authorization record.
        log_sources          -- Log source availability and export mechanism.
        identity_fabric      -- Cloud identity and credential scope.
        existing_governance  -- Pre-existing Witness governance registrations.
        deployment_context   -- Deployment topology and jurisdictional context.
    """
    environment_scope: EnvironmentScope
    ai_runtime_inventory: AIRuntimeInventory
    scan_authorization: ScanAuthorization
    log_sources: LogSources
    identity_fabric: IdentityFabric
    existing_governance: ExistingGovernance
    deployment_context: DeploymentContext


__all__ = [
    "SCAN_MODE_ACTIVE",
    "SCAN_MODE_PASSIVE",
    "CLOUD_PROVIDER_AWS",
    "CLOUD_PROVIDER_AZURE",
    "CLOUD_PROVIDER_GCP",
    "CLOUD_PROVIDER_ON_PREM",
    "EnvironmentScope",
    "AIRuntimeInventory",
    "ScanAuthorization",
    "LogSources",
    "IdentityFabric",
    "ExistingGovernance",
    "DeploymentContext",
    "DiscoveryActivationConfig",
]
