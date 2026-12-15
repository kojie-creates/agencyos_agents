"""
GCP Cloud Provider scanner stub.

Discovery of unregistered AI agents in GCP infrastructure.
Implementation deferred -- requires google-cloud-aiplatform and
google-auth dependencies.

Current state: return [] (scaffold).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.discovery.cloud_providers.base import CloudProvider
from src.protocols.runtime.discovery.fingerprints import GCP_FINGERPRINTS, CloudFingerprint
from src.protocols.runtime.discovery.schema import DiscoveredAgent


class GCPProvider(CloudProvider):
    """GCP cloud provider scanner.

    Implementation deferred. Requires:
    - google-cloud-aiplatform (Vertex AI)
    - google-cloud-container (GKE)
    - google-cloud-run (Cloud Run)
    - google-auth (service account impersonation)
    """

    @property
    def provider_name(self) -> str:
        return "gcp"

    @property
    def fingerprints(self) -> tuple[CloudFingerprint, ...]:
        return GCP_FINGERPRINTS

    def scan(self, region: str, credentials: str) -> list[DiscoveredAgent]:
        """GCP scan -- scaffold, returns empty list."""
        return []


__all__ = ["GCPProvider"]
