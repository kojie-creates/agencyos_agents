"""WQ-SEC-007 -- HSM/KMS custody adapter sub-package.

Provides the CustodyAdapter abstract interface and the
SoftwareKeystoreAdapter concrete implementation.
"""

from src.protocols.runtime.compliance.admissibility.custody.base import (
    AdapterHealth,
    CustodyAdapter,
    CustodyError,
)
from src.protocols.runtime.compliance.admissibility.custody.software_keystore import (
    KeyNotFoundError,
    SoftwareKeystoreAdapter,
)

__all__ = [
    "AdapterHealth",
    "CustodyAdapter",
    "CustodyError",
    "KeyNotFoundError",
    "SoftwareKeystoreAdapter",
]
