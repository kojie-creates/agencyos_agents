"""
Transaction boundary module — WQ-332.

Public API for transaction boundary and partial failure handling.
"""

from .boundary import TransactionBoundary
from .schema import (
    PartialFailureRecord,
    StepRecord,
    TransactionRecord,
    TransactionStatus,
)

__all__ = [
    "TransactionBoundary",
    "PartialFailureRecord",
    "StepRecord",
    "TransactionRecord",
    "TransactionStatus",
]
