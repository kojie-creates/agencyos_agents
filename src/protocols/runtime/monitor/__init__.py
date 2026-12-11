"""Second-order monitor verification surface (WQ-UNI-3376).

OBEXGATE applies its own audit logic to its own governance controls.
Monitors, claim gates, evidence validators, reviewer checks, auditor
exports, and admin override paths all need a periodic verification
status so downstream consumers do not infer assurance from a stale or
failed monitor.

Public surface:

- :class:`AssuranceStatus` — five-state enum (current/stale/failed/
  saturated/unknown).
- :class:`MonitorTarget` — six monitor target categories.
- :class:`FreshnessWindow` — per-monitor freshness policy (WQ-UNI-3409).
- :class:`BackpressurePolicy` — saturation reaction (degrade/queue/drop/page).
- :class:`BackpressureConfig` — per-monitor backpressure policy (WQ-UNI-3411).
- :class:`SaturationEvent` — recorded when a monitor enters saturation.
- :class:`VerificationResult` — single (target, status, evidence) record.
- :class:`MonitorRegistry` — inventory + verification recording + export
  + freshness evaluation.
- :func:`assured_verdict_allowed` — gate predicate: only ``current``
  status permits a full-assurance claim.

Separation of observation from adjudication: a monitor reports a signal,
the registry records the verification status, and a separate downstream
consumer decides whether to surface an assured verdict. The registry
never silently decides its own adequacy.
"""
from src.protocols.runtime.monitor.backpressure import (
    BackpressureConfig,
    BackpressurePolicy,
    SaturationEvent,
)
from src.protocols.runtime.monitor.policy import (
    assured_verdict_allowed,
    AssuranceClaimRejected,
)
from src.protocols.runtime.monitor.registry import (
    FreshnessWindow,
    MonitorRegistry,
    MonitorRegistryError,
    MonitorTarget,
    UnknownMonitorError,
)
from src.protocols.runtime.monitor.verification import (
    AssuranceStatus,
    VerificationResult,
)


__all__ = [
    "AssuranceStatus",
    "BackpressureConfig",
    "BackpressurePolicy",
    "FreshnessWindow",
    "MonitorTarget",
    "SaturationEvent",
    "VerificationResult",
    "MonitorRegistry",
    "MonitorRegistryError",
    "UnknownMonitorError",
    "AssuranceClaimRejected",
    "assured_verdict_allowed",
]
