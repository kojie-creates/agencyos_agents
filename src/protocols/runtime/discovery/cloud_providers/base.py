"""
Abstract base class for cloud provider scanner implementations.

CloudProvider defines the interface that each cloud-specific provider
must implement. It mirrors ScannerProvider but is specialised for
cloud API interactions (credentials, regional endpoints, service discovery).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.protocols.runtime.discovery.fingerprints import CloudFingerprint
from src.protocols.runtime.discovery.schema import DiscoveredAgent


class DiscoveryQuotaError(Exception):
    """Raised when a cloud provider API returns a quota/rate-limit error.

    This is a controlled failure -- the caller (ScannerEngine) should
    log the error and continue with other providers rather than crashing.
    """


class CloudProvider(ABC):
    """Abstract base for cloud-provider-specific scan implementations.

    Each concrete subclass handles one cloud provider (AWS, GCP, Azure)
    and discovers unregistered AI agents using that provider's SDK.

    Providers are stateless: all configuration is passed at init time,
    and all state lives in the returned DiscoveredAgent records.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Cloud provider identifier (e.g. 'aws', 'gcp', 'azure')."""
        ...

    @property
    @abstractmethod
    def fingerprints(self) -> tuple[CloudFingerprint, ...]:
        """AI runtime fingerprints for this provider."""
        ...

    @abstractmethod
    def scan(self, region: str, credentials: str) -> list[DiscoveredAgent]:
        """Run discovery in a single region.

        Args:
            region: Cloud provider region string (e.g. 'us-east-1').
            credentials: Opaque credential string from IdentityFabric.

        Returns:
            List of DiscoveredAgent records found in the region.

        Raises:
            DiscoveryQuotaError: If the provider API returns a quota error.
        """
        ...

    def discover_regions(self, credentials: str) -> tuple[str, ...]:
        """Return the list of regions to scan for this provider.

        Default implementation returns all regions via the provider SDK.
        Override to restrict to a specific set of regions.

        Args:
            credentials: Opaque credential string from IdentityFabric.

        Returns:
            Tuple of region strings.
        """
        return ()

    def build_agent_id(self, region: str, service: str, resource_id: str) -> str:
        """Build a canonical cloud:// agent_id for a discovered resource.

        Format: cloud://<provider>/<region>/<service>/<resource-id>
        """
        return f"cloud://{self.provider_name}/{region}/{service}/{resource_id}"

    def build_agent_name(self, service: str, resource: Any) -> str:
        """Build a human-readable agent name from a cloud resource.

        Args:
            service: Service name (e.g. 'bedrock-agent').
            resource: Raw API resource object.

        Returns:
            Human-readable name string.
        """
        name = getattr(resource, "name", None) or getattr(resource, "agentName", None)
        if name:
            return str(name)
        resource_id = getattr(resource, "id", None) or getattr(resource, "agentId", None)
        return f"{service}/{resource_id or 'unknown'}"
