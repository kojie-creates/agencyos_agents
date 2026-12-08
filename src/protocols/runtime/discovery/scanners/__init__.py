"""
Discovery scanner providers.

Host-side providers (WQ-UNI-3209): HostProcessScanner, ApiKeyInventoryScanner.
Static-analysis providers (WQ-UNI-3211): SbomScanner, ContainerImageScanner.
"""

from runtime.discovery.scanners.host_process import HostProcessScanner
from runtime.discovery.scanners.api_key_inventory import ApiKeyInventoryScanner
from runtime.discovery.scanners.sbom import SbomScanner, SbomObservation
from runtime.discovery.scanners.container import (
    ContainerImageScanner,
    ContainerScanInput,
    ContainerImageObservation,
    SyftAdapter,
    OciTarballWalker,
)

__all__ = [
    "HostProcessScanner",
    "ApiKeyInventoryScanner",
    "SbomScanner",
    "SbomObservation",
    "ContainerImageScanner",
    "ContainerScanInput",
    "ContainerImageObservation",
    "SyftAdapter",
    "OciTarballWalker",
]
