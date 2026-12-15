"""
runtime.compliance.availability — SOC 2 A1.1/A1.3 Availability SLAs & Recovery Testing.

WQ-UNI-106 — Availability SLA and Recovery Testing Module.

Public API:
  Schema types:
    AvailabilitySLA    — Immutable SLA commitment record
    AvailabilityTier   — Enum of uptime percentage targets (99%, 99.9%, etc.)
    RecoveryTarget     — Immutable RTO/RPO target specification
    RecoveryTestType   — Enum of test types (tabletop, failover, etc.)
    RecoveryTestRecord — Immutable record of a test execution
    TestResult         — Enum of test outcomes
    SLAReport          — Immutable compliance report

  Engine:
    AvailabilityEngine — Tracks SLAs, schedules tests, generates reports
"""

from .schema import (
    AvailabilitySLA,
    AvailabilityTier,
    RecoveryTarget,
    RecoveryTestRecord,
    RecoveryTestType,
    SLAReport,
    TestResult,
)

from .engine import AvailabilityEngine

__all__ = [
    # Schema types
    "AvailabilitySLA",
    "AvailabilityTier",
    "RecoveryTarget",
    "RecoveryTestRecord",
    "RecoveryTestType",
    "SLAReport",
    "TestResult",
    # Engine
    "AvailabilityEngine",
]
