"""
Cross-Mapping Surface — WQ-UNI-3090.

Customer-facing cross-framework control mapping surface. Derives all
cross-references from existing per-framework mappers via the shared
internal_control_id bridge.

Public exports:
  CrossMappingReference  -- Frozen dataclass for a single cross-reference
  CrossMappingQuery      -- Frozen dataclass for a cross-mapping query
  CrossMappingResult     -- Frozen dataclass for a complete query result
  CrossMappingSurface    -- Surface class that builds cross-references from FrameworkCatalog
"""

from src.protocols.runtime.compliance.cross_mapping.schema import (
    CrossMappingReference,
    CrossMappingQuery,
    CrossMappingResult,
)
from src.protocols.runtime.compliance.cross_mapping.surface import CrossMappingSurface

__all__ = [
    "CrossMappingReference",
    "CrossMappingQuery",
    "CrossMappingResult",
    "CrossMappingSurface",
]
