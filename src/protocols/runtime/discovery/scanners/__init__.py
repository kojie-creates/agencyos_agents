"""
Discovery scanner providers.

Host-side providers (WQ-UNI-3209): HostProcessScanner, ApiKeyInventoryScanner.
Static-analysis providers (WQ-UNI-3211): SbomScanner, ContainerImageScanner.
"""

from src.protocols.runtime.discovery.scanners.host_process import HostProcessScanner
from src.protocols.runtime.discovery.scanners.api_key_inventory import ApiKeyInventoryScanner
from src.protocols.runtime.discovery.scanners.sbom import SbomScanner, SbomObservation
from src.protocols.runtime.discovery.scanners.container import (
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
