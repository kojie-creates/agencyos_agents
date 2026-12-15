"""
Scanner Capability Matrix -- WQ-UNI-3487.

Maps every registered ScannerProvider to its CapabilityState (WQ-UNI-3507),
evidence outputs, dependencies, and applicable topology tiers.

Programmatically consumable. Frozen. No fake readiness.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.protocols.runtime.availability.capability import CapabilityState


@dataclass(frozen=True)
class ScannerCapabilityEntry:
    """Capability report for a single discovery scanner.

    Fields:
        scanner_id:      provider_name value (e.g. "cloud_api", "host_process")
        scanner_class:   fully qualified class name
        capability:      CapabilityState per WQ-UNI-3507
        description:     what the scanner observes
        evidence_outputs: evidence types produced by a successful scan
        dependencies:    runtime dependencies (empty tuple if none)
        topology_tiers:  which topology tiers this scanner applies to
    """
    scanner_id: str
    scanner_class: str
    capability: CapabilityState
    description: str
    evidence_outputs: tuple[str, ...]
    dependencies: tuple[str, ...]
    topology_tiers: tuple[int, ...]

    def to_dict(self) -> dict:
        return {
            "scanner_id": self.scanner_id,
            "scanner_class": self.scanner_class,
            "capability": self.capability.value,
            "description": self.description,
            "evidence_outputs": list(self.evidence_outputs),
            "dependencies": list(self.dependencies),
            "topology_tiers": list(self.topology_tiers),
        }


SCANNER_CAPABILITY_MATRIX: tuple[ScannerCapabilityEntry, ...] = (
    ScannerCapabilityEntry(
        scanner_id="cloud_api",
        scanner_class="runtime.discovery.scanner.CloudAPIScanner",
        capability=CapabilityState.AVAILABLE,
        description="Queries cloud provider APIs (AWS, Azure, GCP) for deployed AI agent instances",
        evidence_outputs=("DiscoveredAgent", "provider_statuses"),
        dependencies=("cloud_credentials",),
        topology_tiers=(3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="aws_cloud",
        scanner_class="runtime.discovery.scanners.cloud.aws.AwsCloudScanner",
        capability=CapabilityState.AVAILABLE,
        description="Enumerates AWS AI/ML services (SageMaker, Bedrock, Lambda, ECS) for unregistered agents",
        evidence_outputs=("DiscoveredAgent",),
        dependencies=("aws_credentials", "boto3"),
        topology_tiers=(3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="azure_cloud",
        scanner_class="runtime.discovery.scanners.cloud.azure.AzureCloudScanner",
        capability=CapabilityState.AVAILABLE,
        description="Enumerates Azure AI services (Azure ML, OpenAI Service, Cognitive Services) for unregistered agents",
        evidence_outputs=("DiscoveredAgent",),
        dependencies=("azure_credentials", "azure-cli"),
        topology_tiers=(3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="gcp_cloud",
        scanner_class="runtime.discovery.scanners.cloud.gcp.GcpCloudScanner",
        capability=CapabilityState.AVAILABLE,
        description="Enumerates GCP AI services (Vertex AI, Cloud Run, AI Platform) for unregistered agents",
        evidence_outputs=("DiscoveredAgent",),
        dependencies=("gcp_credentials", "gcloud-cli"),
        topology_tiers=(3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="network",
        scanner_class="runtime.discovery.scanner.NetworkDiscoveryScanner",
        capability=CapabilityState.AVAILABLE,
        description="TCP port scan with banner detection against CIDR ranges to discover AI runtime endpoints",
        evidence_outputs=("DiscoveredAgent", "banner_snippet", "port_open"),
        dependencies=("network_access",),
        topology_tiers=(2, 3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="log_audit",
        scanner_class="runtime.discovery.scanner.LogAuditScanner",
        capability=CapabilityState.AVAILABLE,
        description="Audits Witness event log for agent activity without registration events (shadow agents)",
        evidence_outputs=("DiscoveredAgent",),
        dependencies=("witness_log",),
        topology_tiers=(1, 2, 3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="config_audit",
        scanner_class="runtime.discovery.scanner.ConfigAuditScanner",
        capability=CapabilityState.AVAILABLE,
        description="Parses IaC definitions (Terraform, Ansible, Helm, CloudFormation) for undeclared agent configs",
        evidence_outputs=("DiscoveredAgent",),
        dependencies=("config_source",),
        topology_tiers=(2, 3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="host_process",
        scanner_class="runtime.discovery.scanners.host_process.HostProcessScanner",
        capability=CapabilityState.AVAILABLE,
        description="Scans local process table for SDK-bearing processes (OpenAI, Anthropic, Ollama, etc.)",
        evidence_outputs=("DiscoveredAgent",),
        dependencies=("psutil",),
        topology_tiers=(1,),
    ),
    ScannerCapabilityEntry(
        scanner_id="api_key_inventory",
        scanner_class="runtime.discovery.scanners.api_key_inventory.ApiKeyInventoryScanner",
        capability=CapabilityState.AVAILABLE,
        description="Detects AI provider API keys in process environment variables and command-line arguments",
        evidence_outputs=("DiscoveredAgent",),
        dependencies=("psutil",),
        topology_tiers=(1, 2, 3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="sbom",
        scanner_class="runtime.discovery.scanners.sbom.SbomScanner",
        capability=CapabilityState.AVAILABLE,
        description="Parses SBOM documents (CycloneDX, SPDX) for AI/ML SDK dependencies",
        evidence_outputs=("SbomObservation",),
        dependencies=(),
        topology_tiers=(1, 2, 3, 4),
    ),
    ScannerCapabilityEntry(
        scanner_id="container_image",
        scanner_class="runtime.discovery.scanners.container.ContainerImageScanner",
        capability=CapabilityState.AVAILABLE,
        description="Scans container images for AI/ML SDK installations via Syft-generated SBOM",
        evidence_outputs=("ContainerImageObservation",),
        dependencies=("syft", "docker"),
        topology_tiers=(2, 3, 4),
    ),
)


def get_entry(scanner_id: str) -> ScannerCapabilityEntry | None:
    """Look up a scanner by its provider_name. Returns None if not found."""
    for entry in SCANNER_CAPABILITY_MATRIX:
        if entry.scanner_id == scanner_id:
            return entry
    return None


def get_entries_by_tier(tier: int) -> tuple[ScannerCapabilityEntry, ...]:
    """Return all scanners applicable to a given topology tier."""
    return tuple(e for e in SCANNER_CAPABILITY_MATRIX if tier in e.topology_tiers)


def get_entries_by_capability(state: CapabilityState) -> tuple[ScannerCapabilityEntry, ...]:
    """Return all scanners with a given capability state."""
    return tuple(e for e in SCANNER_CAPABILITY_MATRIX if e.capability == state)


def to_dict() -> dict:
    """Return the full matrix as a JSON-serialisable dict."""
    return {
        "scanners": [e.to_dict() for e in SCANNER_CAPABILITY_MATRIX],
        "total": len(SCANNER_CAPABILITY_MATRIX),
        "available": len(get_entries_by_capability(CapabilityState.AVAILABLE)),
        "degraded": len(get_entries_by_capability(CapabilityState.DEGRADED)),
        "unavailable": len(get_entries_by_capability(CapabilityState.UNAVAILABLE)),
        "not_implemented": len(get_entries_by_capability(CapabilityState.NOT_IMPLEMENTED)),
    }


__all__ = [
    "ScannerCapabilityEntry",
    "SCANNER_CAPABILITY_MATRIX",
    "get_entry",
    "get_entries_by_tier",
    "get_entries_by_capability",
    "to_dict",
]
