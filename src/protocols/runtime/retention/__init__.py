"""
runtime/retention

Data retention and deletion policy engine (WQ-273).

This package enforces regulatory data retention and deletion requirements
across all data categories managed by the InnerLight runtime.

Public surface
--------------
DataCategory        — enum of governed data object types
RetentionUnit       — time unit enum (days, years)
RetentionPolicy     — frozen policy record
DeletionRecord      — immutable audit record for a deletion operation
LegalHold           — immutable record for an active or released hold
LegalHoldActiveError — raised when deletion is blocked by a legal hold

RetentionPolicyStore — in-memory policy registry
LegalHoldRegistry   — legal hold placement and release
DeletionEngine      — policy-governed deletion and expiry purge
"""

from src.protocols.runtime.retention.schema import (
    DataCategory,
    DeletionRecord,
    LegalHold,
    LegalHoldActiveError,
    RetentionPolicy,
    RetentionUnit,
)
from src.protocols.runtime.retention.policy_store import RetentionPolicyStore
from src.protocols.runtime.retention.hold_registry import LegalHoldRegistry
from src.protocols.runtime.retention.deletion_engine import DeletionEngine

__all__ = [
    "DataCategory",
    "RetentionUnit",
    "RetentionPolicy",
    "DeletionRecord",
    "LegalHold",
    "LegalHoldActiveError",
    "RetentionPolicyStore",
    "LegalHoldRegistry",
    "DeletionEngine",
]
