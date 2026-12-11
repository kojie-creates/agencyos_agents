"""
runtime/sod — Segregation of Duties enforcement package (WQ-271).

Public exports:
  SoDRole              — enum of all roles subject to SoD constraints
  SoDConstraint        — frozen dataclass describing one constraint rule
  SoDViolationRecord   — frozen dataclass describing one detected violation
  SoDEnforcer          — check-and-raise enforcement point
  SoDViolationWriter   — append-only violation event writer
"""

from src.protocols.runtime.sod.schema import SoDRole, SoDConstraint, SoDViolationRecord
from src.protocols.runtime.sod.enforcer import SoDEnforcer
from src.protocols.runtime.sod.violation_log import SoDViolationWriter

__all__ = [
    "SoDRole",
    "SoDConstraint",
    "SoDViolationRecord",
    "SoDEnforcer",
    "SoDViolationWriter",
]
