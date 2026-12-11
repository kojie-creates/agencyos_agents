"""Evidence Packager — WQ-UNI-3236 (MOCK-BR-002).

Audit-ready evidence packaging for Brian's Gate 6 compliance.
Produces tamper-evident evidence bundles from existing compliance data sources.

Components:
  EvidenceBundle        — serialisable dataclass with hash-chain integrity
  EvidenceBundleExporter — orchestrates bundle assembly from runtime data
  JSONExporter / CSVExporter — format-specific export serializers
  evidence_api          — FastAPI REST endpoints for bundle retrieval
"""
from src.protocols.runtime.reporting.evidence_packager.bundle_schema import EvidenceBundle
from src.protocols.runtime.reporting.evidence_packager.packager import EvidenceBundleExporter
from src.protocols.runtime.reporting.evidence_packager.export_formats import (
    EvidenceExporter,
    JSONExporter,
    CSVExporter,
)

__all__ = [
    "EvidenceBundle",
    "EvidenceBundleExporter",
    "EvidenceExporter",
    "JSONExporter",
    "CSVExporter",
]
