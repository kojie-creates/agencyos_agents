"""
runtime.availability — SLA definitions and degraded mode behavior.

Public API:
  SLATier           — enum of service availability tiers (FULL, DEGRADED, UNAVAILABLE)
  DegradedMode      — enum of named degradation causes
  SystemStatus      — dataclass representing current system availability state
  get_system_status — callable surface returning current SystemStatus
  CapabilityState   — enum of feature-level capability states (WQ-UNI-3507)
  capability_state_from_string — safe string-to-enum converter
"""

from src.protocols.runtime.availability.sla import (
    SLATier,
    DegradedMode,
    SystemStatus,
    get_system_status,
)
from src.protocols.runtime.availability.capability import (
    CapabilityState,
    capability_state_from_string,
)

__all__ = [
    "SLATier",
    "DegradedMode",
    "SystemStatus",
    "get_system_status",
    "CapabilityState",
    "capability_state_from_string",
]
