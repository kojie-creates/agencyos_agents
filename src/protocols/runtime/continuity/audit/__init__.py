"""continuity.audit — facade re-export of auditor export + monitor verification.

REQ-3412-009. Re-exports the audit-family primitives from the existing
implementations:

- ``runtime/monitor/`` (WQ-UNI-3376) — MonitorRegistry, verification
  surface, freshness, backpressure + saturation event tracking.
- ``runtime/governance/system_integrity_assurance.py`` (WQ-UNI-3368) —
  SystemIntegrityAssurance, testimony output, bypass/pattern detection.

Consumers import the Memory-node audit surface via
``from src.protocols.runtime.continuity import audit``.

No behavior duplication. No edits to source modules. Re-export-first.
"""
from __future__ import annotations

from src.protocols.runtime.governance.system_integrity_assurance import (  # noqa: F401
    AssuranceFinding,
    AssuranceTestimony,
    ControlAssuranceState,
    ControlClass,
    SystemIntegrityAssurance,
    VerdictBlock,
)
from src.protocols.runtime.monitor import (  # noqa: F401
    AssuranceClaimRejected,
    AssuranceStatus,
    BackpressureConfig,
    BackpressurePolicy,
    FreshnessWindow,
    MonitorRegistry,
    MonitorRegistryError,
    MonitorTarget,
    SaturationEvent,
    UnknownMonitorError,
    VerificationResult,
    assured_verdict_allowed,
)

__all__ = [
    "AssuranceClaimRejected",
    "AssuranceFinding",
    "AssuranceStatus",
    "AssuranceTestimony",
    "BackpressureConfig",
    "BackpressurePolicy",
    "ControlAssuranceState",
    "ControlClass",
    "FreshnessWindow",
    "MonitorRegistry",
    "MonitorRegistryError",
    "MonitorTarget",
    "SaturationEvent",
    "SystemIntegrityAssurance",
    "UnknownMonitorError",
    "VerdictBlock",
    "VerificationResult",
    "assured_verdict_allowed",
]
