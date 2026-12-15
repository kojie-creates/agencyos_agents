# WQ-UNI-107
"""
SOC 2 C1.2 Secure Disposal of Confidential Information Module.

This module provides:
  - schema.py: Frozen dataclasses (DisposalRecord, KeyDestructionRecord) and enums
  - engine.py: DisposalEngine with destroy_key(), dispose_data(), record_disposal()

References:
  - UCL-003: Encryption at Rest (AES-256-GCM)
  - CBOM: Cryptographic asset registry
  - UCL-014: Immutable Event Log
"""

from .schema import (
    DisposalMethod,
    DisposalRecord,
    DisposalStatus,
    KeyDestructionMethod,
    KeyDestructionRecord,
    SecureDisposalReport,
)
from .engine import DisposalEngine

__all__ = [
    "DisposalMethod",
    "DisposalRecord",
    "DisposalStatus",
    "KeyDestructionMethod",
    "KeyDestructionRecord",
    "SecureDisposalReport",
    "DisposalEngine",
]
