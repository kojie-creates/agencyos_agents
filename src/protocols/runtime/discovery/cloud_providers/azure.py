"""
Azure Cloud Provider scanner stub.

Discovery of unregistered AI agents in Azure infrastructure.
Implementation deferred -- requires azure-identity and azure-mgmt-ml
dependencies.

Current state: return [] (scaffold).
"""

from __future__ import annotations

from src.protocols.runtime.discovery.cloud_providers.base import CloudProvider
from src.protocols.runtime.discovery.fingerprints import AZURE_FINGERPRINTS, CloudFingerprint
from src.protocols.runtime.discovery.schema import DiscoveredAgent


class AzureProvider(CloudProvider):
    """Azure cloud provider scanner.

    Implementation deferred. Requires:
    - azure-identity (DefaultAzureCredential)
    - azureml-core (Azure ML workspaces)
    - azure-mgmt-cognitiveservices (OpenAI Service)
    """

    @property
    def provider_name(self) -> str:
        return "azure"

    @property
    def fingerprints(self) -> tuple[CloudFingerprint, ...]:
        return AZURE_FINGERPRINTS

    def scan(self, region: str, credentials: str) -> list[DiscoveredAgent]:
        """Azure scan -- scaffold, returns empty list."""
        return []


__all__ = ["AzureProvider"]
