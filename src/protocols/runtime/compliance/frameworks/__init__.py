# WQ-UNI-351
"""
Compliance Frameworks Package — WQ-UNI-351 Phase 1.

Provides a unified abstraction layer for 11 security compliance frameworks.
Phase 1 (implemented): ISO 27001, PCI DSS, EU GDPR, CCPA (WQ-UNI-3084).
Phase 2 (deferred): HIPAA, FedRAMP, NIST CSF, CMMC, SOC 3, CSA STAR, NERC-CIP, NYDFS.

Public exports:
  ComplianceFramework    -- Enum of all 11 frameworks
  ComplianceStatus       -- Enum of compliance statuses
  FrameworkControlMapping -- Frozen dataclass mapping framework controls to internal vocabulary
  FrameworkControlReport  -- Frozen dataclass for framework control reports
  FrameworkCatalog       -- Unified facade for all frameworks
  ISO27001Mapper        -- ISO 27001 control mapper
  PCIDSSMapper          -- PCI DSS control mapper
  GDPRMapper            -- EU GDPR Art 32 control mapper
"""

from src.protocols.runtime.compliance.frameworks.catalog import FrameworkCatalog
from src.protocols.runtime.compliance.frameworks.gdpr.mapper import GDPRMapper
from src.protocols.runtime.compliance.frameworks.iso_27001.mapper import ISO27001Mapper
from src.protocols.runtime.compliance.frameworks.pci_dss.mapper import PCIDSSMapper
from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)

__all__ = [
    "ComplianceFramework",
    "ComplianceStatus",
    "FrameworkControlMapping",
    "FrameworkControlReport",
    "FrameworkCatalog",
    "ISO27001Mapper",
    "PCIDSSMapper",
    "GDPRMapper",
]
