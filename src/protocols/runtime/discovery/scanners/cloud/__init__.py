"""
Cloud-side shadow AI scanners (WQ-UNI-3210).

Read-only cloud-API surfaces enumerating agent-shaped workloads on AWS,
GCP, and Azure. Reuses the WQ-UNI-3091 ScannerProvider ABC and the
WQ-UNI-3209 DiscoveredAgent / persistence model. Cloud SDKs are
lazy-imported per provider so test imports never require all three SDKs.

IP boundary: Kojie. No EVF / PRISM coupling.
"""

from src.protocols.runtime.discovery.scanners.cloud.auth import (
    CloudCredentialResolver,
    CloudCredentialError,
)
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket

__all__ = (
    "CloudCredentialResolver",
    "CloudCredentialError",
    "TokenBucket",
)
