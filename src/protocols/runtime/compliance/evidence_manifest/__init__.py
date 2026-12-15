"""Evidence Manifest — WQ-UNI-283.

Generalises the CBOM generator pattern to all compliance frameworks.
Exposes a manifest engine that accepts a framework identifier and returns
a structured artifact manifest per requirement.
"""
from src.protocols.runtime.compliance.evidence_manifest.manifest import (
    ArtifactRecord,
    RequirementEvidence,
    EvidenceManifest,
    ManifestEngine,
)
from src.protocols.runtime.compliance.evidence_manifest.frameworks import (
    FRAMEWORK_REGISTRY,
    FrameworkRequirement,
)

__all__ = [
    "ArtifactRecord",
    "RequirementEvidence",
    "EvidenceManifest",
    "ManifestEngine",
    "FRAMEWORK_REGISTRY",
    "FrameworkRequirement",
]
