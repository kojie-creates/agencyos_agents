"""WQ-UNI-3373 — Context Representation Drift and Compression Protocol.

Public surface:
    - schema: ContextManifest, ContextDriftEvent, Severity
    - manifest: REQUIRED_FIELDS, build_manifest, manifest_self_check, ManifestSelfCheckError
    - detector: detect_context_drift
"""

from runtime.governance.context_fidelity.schema import (
    ContextDriftEvent,
    ContextManifest,
    LastVerifiedGroundTruth,
    RequiredFields,
    Severity,
)
from runtime.governance.context_fidelity.manifest import (
    REQUIRED_FIELDS,
    ManifestSelfCheckError,
    build_manifest,
    manifest_self_check,
)
from runtime.governance.context_fidelity.detector import detect_context_drift

__all__ = [
    "ContextManifest",
    "ContextDriftEvent",
    "LastVerifiedGroundTruth",
    "RequiredFields",
    "Severity",
    "REQUIRED_FIELDS",
    "ManifestSelfCheckError",
    "build_manifest",
    "manifest_self_check",
    "detect_context_drift",
]
