"""
Adapter layer - WQ-UNI-3258.

Contract schema and registry for external high-risk systems connecting into
the OBEXGATE runtime governance layer.
"""

from src.protocols.runtime.adapters.baseline import BASELINE_ADAPTERS, ensure_baseline_seeded
from src.protocols.runtime.adapters.errors import AdapterAlreadyRegistered, AdapterError, AdapterNotRegistered
from src.protocols.runtime.adapters.registry import AdapterRegistry, default_registry
from src.protocols.runtime.adapters.schema import (
    AdapterContract,
    AdapterContractManifest,
    AdapterIndustry,
    AuthorityLevel,
    ConsentEvidenceRequirements,
    ConsentLevel,
    DataSovereigntyPosture,
    IdentityAuthorityRequirements,
    IdentityLevel,
    ResourcePressurePosture,
    RuntimeEnforcementMode,
    SourceSystemType,
)

__all__ = [
    "AdapterAlreadyRegistered",
    "AdapterContract",
    "AdapterContractManifest",
    "AdapterError",
    "AdapterIndustry",
    "AdapterNotRegistered",
    "AdapterRegistry",
    "AuthorityLevel",
    "BASELINE_ADAPTERS",
    "ConsentEvidenceRequirements",
    "ConsentLevel",
    "DataSovereigntyPosture",
    "IdentityAuthorityRequirements",
    "IdentityLevel",
    "ResourcePressurePosture",
    "RuntimeEnforcementMode",
    "SourceSystemType",
    "default_registry",
    "ensure_baseline_seeded",
]
