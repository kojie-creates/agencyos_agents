"""
Metering Module -- WQ-UNI-218 / WQ-UNI-3178
============================================
Usage metering framework for OBEXGATE: events-based billing surface.

WQ-UNI-3178 additions:
    MeteringStore       -- PG-backed distributed counter
    MeteringStoreError  -- persistent failure for MeteringStore
    MeteringBuffer      -- batched async ImmutableEventLog writes

Exports:
    MeteringService       -- event recording and billing export
    MeteringStore         -- PG-backed distributed counter
    MeteringStoreError    -- persistent failure for MeteringStore
    MeteringBuffer        -- batched async event log writes
    MeteringEvent         -- metering event dataclass
    MeteringExport        -- billing export dataclass
    MeteringCaptureError  -- typed failure for capture failures

    METERING_CAPTURE_FAILURE         -- typed failure constant
    METERING_ADMISSION               -- event type string
    METERING_ENFORCEMENT             -- event type string
    METERING_VIOLATION               -- event type string
    METERING_VERIFICATION            -- event type string
    METERING_EGRESS                  -- event type string
    METERING_CAPTURE_FAILURE_EVENT   -- event type string

    METERING_CATEGORIES               -- frozenset of valid categories
    METERING_EVENT_TYPES              -- frozenset of all metering event type strings

Governing Rule:
  OBEXGATE metering records what the system does, not what the system decides.
  Metering captures event counts per tenant per period for billing surface export.
  Metering does not compute billing amounts, does not enforce tier limits,
  does not store payload content, and does not emit metering data outside the
  defined export surface.
"""

from __future__ import annotations

from src.protocols.runtime.metering.metering_models import (
    MeteringEvent,
    MeteringExport,
    MeteringCaptureError,
    MeteringStoreError,
    METERING_ADMISSION,
    METERING_ENFORCEMENT,
    METERING_VIOLATION,
    METERING_VERIFICATION,
    METERING_EGRESS,
    METERING_CAPTURE_FAILURE,
    METERING_CATEGORY_ADMISSION,
    METERING_CATEGORY_ENFORCEMENT,
    METERING_CATEGORY_VIOLATION,
    METERING_CATEGORY_VERIFICATION,
    METERING_CATEGORY_EGRESS,
    METERING_CATEGORIES,
    METERING_EVENT_TYPES,
)
from src.protocols.runtime.metering.metering_service import MeteringService
from src.protocols.runtime.metering.store import MeteringStore, MeteringStoreError
from src.protocols.runtime.metering.buffer import MeteringBuffer


# Re-export for convenience
__all__ = [
    # Classes
    "MeteringService",
    "MeteringStore",
    "MeteringStoreError",
    "MeteringBuffer",
    "MeteringEvent",
    "MeteringExport",
    "MeteringCaptureError",
    # Constants
    "METERING_CAPTURE_FAILURE",
    "METERING_ADMISSION",
    "METERING_ENFORCEMENT",
    "METERING_VIOLATION",
    "METERING_VERIFICATION",
    "METERING_EGRESS",
    "METERING_CAPTURE_FAILURE",
    # Categories
    "METERING_CATEGORY_ADMISSION",
    "METERING_CATEGORY_ENFORCEMENT",
    "METERING_CATEGORY_VIOLATION",
    "METERING_CATEGORY_VERIFICATION",
    "METERING_CATEGORY_EGRESS",
    "METERING_CATEGORIES",
    "METERING_EVENT_TYPES",
]
