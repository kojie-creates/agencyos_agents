# coding: utf-8
"""
runtime.compliance.brazil -- Brazil PL-2338/2023 AI Risk Classification Module (WQ-BRA-001).

Implements mandatory pre-market AI risk classification for Brazil jurisdiction
under PL-2338/2023 (Brazilian Artificial Intelligence Legal Framework).

Exports:
    BrazilRiskLevel                     -- enum: EXCESSIVE, HIGH, STANDARD (closed taxonomy)
    BrazilClassificationResult          -- frozen classification output record
    BrazilPublicAssessment              -- public-facing assessment (no sensitive data)
    BrazilRiskClassificationEngine      -- main classification engine
    BrazilClassificationError           -- raised on classification failure
    AIAWorkflowTrigger                  -- AIA workflow trigger record
    AIAWorkflowEngine                   -- AIA workflow management
    BrazilPublicationEngine             -- Publication mechanism
    BrazilPublicationRecord             -- Publication record
    ANPDCompliancePackage               -- WQ-BRA-004: ANPD evidence package
    ANPDPackageGenerator                -- WQ-BRA-004: Package generator
    PackageType, PackageStatus          -- WQ-BRA-004: Package enums
    ExportFormat                        -- WQ-BRA-004: Export format enum

Design constraints:
    - Additive implementation only -- does NOT modify global classification logic
    - Closed taxonomy enforcement -- no custom categories permitted
    - No sensitive data in public outputs
    - High-risk classification triggers AIA (Algorithmic Impact Assessment) workflow
    - All outputs deterministic and reproducible
    - Temporal validity context on all outputs
"""

from src.protocols.runtime.compliance.brazil.classification import (
    BrazilRiskLevel,
    BrazilClassificationResult,
    BrazilPublicAssessment,
    AIAWorkflowTrigger,
)
from src.protocols.runtime.compliance.brazil.engine import BrazilRiskClassificationEngine
from src.protocols.runtime.compliance.brazil.schema import (
    BrazilClassificationError,
    BrazilTaxonomyExtensionError,
)
from src.protocols.runtime.compliance.brazil.aia_workflow import (
    AIAWorkflowEngine,
    AIAWorkflowStatus,
    AIAWorkflowRecord,
    AIAArtifact,
    AIAArtifactType,
)
from src.protocols.runtime.compliance.brazil.aia_schema import (
    AIAReport,
    AIAReportStatus,
    AIAReportType,
    AIAExportResult,
    AIASubmissionRecord,
    ExportFormat,
    ValidationMetrics,
    HumanSupervisionLog,
    SupervisionSummary,
    SupervisionType,
)
from src.protocols.runtime.compliance.brazil.aia_engine import AIAEngine
from src.protocols.runtime.compliance.brazil.publication import (
    BrazilPublicationEngine,
    BrazilPublicationRecord,
    PublicationStatus,
    PublicationRegistryEntry,
)
from src.protocols.runtime.compliance.brazil.anpd_package_schema import (
    ANPDCompliancePackage,
    PackageType,
    PackageStatus,
    EvidenceItem,
    EvidenceType,
    EvidenceSensitivity,
    PackageManifest,
    ANPDSubmissionMetadata,
    IntegrityVerificationRecord,
    ANPDExportResult,
    ExportFormat as ANPDExportFormat,
)
from src.protocols.runtime.compliance.brazil.anpd_package_generator import ANPDPackageGenerator

__all__ = [
    # Core types
    "BrazilRiskLevel",
    "BrazilClassificationResult",
    "BrazilPublicAssessment",
    "AIAWorkflowTrigger",
    # Engine
    "BrazilRiskClassificationEngine",
    # Errors
    "BrazilClassificationError",
    "BrazilTaxonomyExtensionError",
    # AIA Workflow
    "AIAWorkflowEngine",
    "AIAWorkflowStatus",
    "AIAWorkflowRecord",
    "AIAArtifact",
    "AIAArtifactType",
    # AIA Schema (WQ-BRA-003)
    "AIAReport",
    "AIAReportStatus",
    "AIAReportType",
    "AIAExportResult",
    "AIASubmissionRecord",
    "ExportFormat",
    "ValidationMetrics",
    "HumanSupervisionLog",
    "SupervisionSummary",
    "SupervisionType",
    # AIA Engine (WQ-BRA-003)
    "AIAEngine",
    # Publication
    "BrazilPublicationEngine",
    "BrazilPublicationRecord",
    "PublicationStatus",
    "PublicationRegistryEntry",
    # WQ-BRA-004: ANPD Compliance Evidence Package
    "ANPDCompliancePackage",
    "ANPDPackageGenerator",
    "PackageType",
    "PackageStatus",
    "EvidenceItem",
    "EvidenceType",
    "EvidenceSensitivity",
    "PackageManifest",
    "ANPDSubmissionMetadata",
    "IntegrityVerificationRecord",
    "ANPDExportResult",
    "ANPDExportFormat",
]
