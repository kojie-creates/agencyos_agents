"""WQ-SEC-007 -- Custody adapter abstract interface.

Defines the single contract that all key-custody backends must implement.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum


class AdapterHealth(str, Enum):
    """Operational status of a custody adapter.

    CONNECTED  -- adapter is operational; signing will succeed barring key-material errors.
    DEGRADED   -- adapter is reachable but operating in a reduced-capability mode
                  (e.g., one of two algorithm keys is unavailable, or the backend
                  responded with a soft-error that permits retry).
    OFFLINE    -- adapter is unreachable; signing will fail.
    """
    CONNECTED = "connected"
    DEGRADED = "degraded"
    OFFLINE = "offline"


class CustodyError(RuntimeError):
    """Raised when a custody adapter operation fails.

    Subclasses (e.g. KeyNotFoundError, BackendUnreachableError) are
    defined per adapter and are NOT part of the abstract interface.
    """


class CustodyAdapter(ABC):
    """Abstract custody adapter for Witness signing keys.

    Implementations provide the signing primitive for Ed25519 and ML-DSA-65.
    The adapter abstracts key-material location: software keystore (PEM files),
    on-prem HSM (YubiHSM, Thales Luna), cloud KMS (AWS, Azure, GCP), or
    federated per-node keys.

    All signing methods accept raw bytes and return raw signature bytes.
    Encoding (base64url, hex) is the caller's responsibility and is NOT
    part of this interface.
    """

    @abstractmethod
    def sign_ed25519(self, data: bytes) -> bytes:
        """Sign `data` with the Ed25519 witness key.

        Returns raw Ed25519 signature bytes (64 bytes per RFC 8032).
        Raises CustodyError on any failure (key unavailable, backend
        unreachable, cryptographic error).
        """
        ...

    @abstractmethod
    def sign_mldsa(self, data: bytes) -> bytes:
        """Sign `data` with the ML-DSA-65 witness key.

        Returns raw ML-DSA-65 signature bytes.
        Raises CustodyError on any failure.
        """
        ...

    @abstractmethod
    def health(self) -> AdapterHealth:
        """Report the adapter's current operational status.

        Implementations SHOULD perform a lightweight reachability check
        (e.g., file existence for software keystore, ping/status for HSM/KMS).
        This method MUST NOT throw; errors are reported as OFFLINE.
        """
        ...

    @abstractmethod
    def key_id(self) -> str:
        """Return the identifier for the currently loaded witness key.

        This is the `witness_key_id` that appears in SignedVerdict responses
        (parent design doc SS3.2). It MUST be stable for the lifetime of the
        loaded key bundle.
        """
        ...
