# WQ-UNI-377
"""
WQ-UNI-377 — NIS2 Article 18 Supply Chain Risk Management Module.

Implements supply chain obligations for NIS2 Article 18 including:
  - Supplier risk register with Art 18-specific risk categories
  - Security requirements catalog for procurement
  - Subcontractor chain mapping
  - Supplier security posture monitoring
  - Supply chain incident escalation

Exports:
  - SupplierCriticalityLevel: NIS2 criticality classification enum
  - DependencyChainDepth: Subcontractor depth enum
  - IncidentTier: Supply chain incident severity enum
  - IncidentStatus: Incident lifecycle status enum
  - RequirementCategory: Security requirement category enum
  - PostureStatus: Security posture status enum
  - SecurityRequirement: Immutable security requirement record
  - SupplierCriticalityRecord: Immutable supplier criticality record
  - SubcontractorLink: Immutable subcontractor relationship record
  - SubcontractorChain: Immutable subcontractor chain record
  - SecurityPostureReading: Immutable posture measurement record
  - SupplyChainIncidentEscalation: Immutable incident escalation record
  - SupplyChainRiskRegisterEntry: Immutable risk register entry
  - ComplianceResult: Immutable compliance check result
  - SupplyChainRiskEngine: Main supplier risk register engine
  - SecurityRequirementsCatalogEngine: Security requirements catalog
  - SubcontractorChainMapper: Subcontractor chain mapping
  - SupplierSecurityPostureMonitor: Security posture monitoring
  - SupplyChainIncidentEscalator: Supply chain incident escalation
"""

from .schema import (
    SupplierCriticalityLevel,
    DependencyChainDepth,
    IncidentTier,
    IncidentStatus,
    RequirementCategory,
    PostureStatus,
    SecurityRequirement,
    SupplierCriticalityRecord,
    SubcontractorLink,
    SubcontractorChain,
    SecurityPostureReading,
    SupplyChainIncidentEscalation,
    SupplyChainRiskRegisterEntry,
    ComplianceResult,
)
from .engine import (
    SupplyChainRiskEngine,
    SecurityRequirementsCatalogEngine,
    SubcontractorChainMapper,
    SupplierSecurityPostureMonitor,
    SupplyChainIncidentEscalator,
)

__all__ = [
    # Schema enums
    "SupplierCriticalityLevel",
    "DependencyChainDepth",
    "IncidentTier",
    "IncidentStatus",
    "RequirementCategory",
    "PostureStatus",
    # Schema dataclasses
    "SecurityRequirement",
    "SupplierCriticalityRecord",
    "SubcontractorLink",
    "SubcontractorChain",
    "SecurityPostureReading",
    "SupplyChainIncidentEscalation",
    "SupplyChainRiskRegisterEntry",
    "ComplianceResult",
    # Engine classes
    "SupplyChainRiskEngine",
    "SecurityRequirementsCatalogEngine",
    "SubcontractorChainMapper",
    "SupplierSecurityPostureMonitor",
    "SupplyChainIncidentEscalator",
]