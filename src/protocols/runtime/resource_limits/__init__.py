"""
Resource Limits & Execution Guardrails -- WQ-364.

Public surface:
  ResourceLimitsEnforcer -- stateless enforcer for payload, execution-time,
                            and memory guardrails
  ResourceLimitsConfig   -- frozen configuration dataclass for all three
                            limit dimensions
  ResourceCheckResult    -- structured allow/deny artifact produced per check
  ResourceViolation      -- raised by check_*() methods when a limit is
                            exceeded
"""

from src.protocols.runtime.resource_limits.schema import (
    ResourceCheckResult,
    ResourceLimitsConfig,
    ResourceViolation,
)
from src.protocols.runtime.resource_limits.enforcer import ResourceLimitsEnforcer

__all__ = [
    "ResourceLimitsEnforcer",
    "ResourceLimitsConfig",
    "ResourceCheckResult",
    "ResourceViolation",
]
