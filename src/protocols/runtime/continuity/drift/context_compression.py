"""continuity.drift.context_compression — re-export of runtime.governance.context_fidelity (WQ-UNI-3373).

Context representation drift / compression protocol surface. Surface
re-exported verbatim; no behavior duplication.
"""
from __future__ import annotations

from src.protocols.runtime.governance.context_fidelity import (  # noqa: F401
    REQUIRED_FIELDS,
    ContextDriftEvent,
    ContextManifest,
    LastVerifiedGroundTruth,
    ManifestSelfCheckError,
    RequiredFields,
    Severity,
    build_manifest,
    detect_context_drift,
    manifest_self_check,
)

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
