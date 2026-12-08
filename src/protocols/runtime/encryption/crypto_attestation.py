# WQ-UNI-017
"""Cryptographic Attestation Layer — WQ-UNI-017."""

from __future__ import annotations

import hmac
import os
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class CryptoOperationType(str, Enum):
    KEY_DERIVATION = "KEY_DERIVATION"
    ENCRYPTION = "ENCRYPTION"
    SIGNING = "SIGNING"
    MAC = "MAC"
    KDF = "KDF"


# ---------------------------------------------------------------------------
# Proof scheme interface (pluggable — PQC-ready)
# ---------------------------------------------------------------------------


class ProofScheme(ABC):
    """Pluggable proof scheme for CryptoAttestationRecord."""

    @property
    @abstractmethod
    def scheme_id(self) -> str:
        """Unique identifier for this proof scheme."""
        ...

    @abstractmethod
    def compute(
        self,
        operation: CryptoOperationType,
        algorithm: str,
        key_id: str,
        timestamp: str,
    ) -> str:
        """Compute a proof over the given attestation fields."""
        ...


class HMACProofScheme(ProofScheme):
    """HMAC-SHA256 proof scheme (default, pre-PQC)."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    @property
    def scheme_id(self) -> str:
        return "HMAC-SHA256"

    def compute(
        self,
        operation: CryptoOperationType,
        algorithm: str,
        key_id: str,
        timestamp: str,
    ) -> str:
        message = f"{operation.value}{algorithm}{key_id}{timestamp}".encode()
        return hmac.new(self._key, message, digestmod="sha256").hexdigest()


# ---------------------------------------------------------------------------
# Chained attestation record
# ---------------------------------------------------------------------------


GENESIS_HASH: str = "0" * 64


@dataclass(frozen=True)
class CryptoAttestationRecord:
    attestation_id: str
    operation: CryptoOperationType
    algorithm: str
    key_id: str
    timestamp: str  # ISO8601
    proof: str
    previous_hash: str = GENESIS_HASH
    link_hash: Optional[str] = None
    chain_position: int = 0
    scheme_id: str = "HMAC-SHA256"

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "operation": self.operation.value,
            "algorithm": self.algorithm,
            "key_id": self.key_id,
            "timestamp": self.timestamp,
            "proof": self.proof,
            "previous_hash": self.previous_hash,
            "link_hash": self.link_hash,
            "chain_position": self.chain_position,
            "scheme_id": self.scheme_id,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "CryptoAttestationRecord":
        return cls(
            attestation_id=d["attestation_id"],
            operation=CryptoOperationType(d["operation"]),
            algorithm=d["algorithm"],
            key_id=d["key_id"],
            timestamp=d["timestamp"],
            proof=d["proof"],
            previous_hash=d.get("previous_hash", GENESIS_HASH),
            link_hash=d.get("link_hash"),
            chain_position=d.get("chain_position", 0),
            scheme_id=d.get("scheme_id", "HMAC-SHA256"),
        )


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class CryptoAttestationEngine:
    """Engine for attesting and verifying cryptographic operations."""

    def __init__(
        self,
        store: Optional["CryptoAttestationStore"] = None,
        proof_scheme: Optional[ProofScheme] = None,
    ) -> None:
        raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY")
        if not raw_key:
            raise ValueError(
                "Environment variable ORIN_CRYPTO_ATTESTATION_KEY is required but not set."
            )
        self._proof_scheme = proof_scheme or HMACProofScheme(raw_key.encode())
        self._store = store

    @property
    def store(self) -> Optional["CryptoAttestationStore"]:
        return self._store

    def attest(
        self,
        operation: CryptoOperationType,
        algorithm: str,
        key_id: str,
    ) -> CryptoAttestationRecord:
        """Create and return an attestation record for a crypto operation."""
        timestamp = datetime.now(tz=timezone.utc).isoformat()
        proof = self._proof_scheme.compute(operation, algorithm, key_id, timestamp)
        record = CryptoAttestationRecord(
            attestation_id=str(uuid.uuid4()),
            operation=operation,
            algorithm=algorithm,
            key_id=key_id,
            timestamp=timestamp,
            proof=proof,
            scheme_id=self._proof_scheme.scheme_id,
        )
        if self._store is not None:
            self._store.append(record)
        return record

    def verify(self, record: CryptoAttestationRecord) -> bool:
        """Verify that a record's proof is valid."""
        scheme: ProofScheme
        if record.scheme_id == "HMAC-SHA256":
            raw_key = os.environ.get("ORIN_CRYPTO_ATTESTATION_KEY", "")
            scheme = HMACProofScheme(raw_key.encode())
        else:
            return False  # Unknown scheme — cannot verify
        expected = scheme.compute(
            record.operation, record.algorithm, record.key_id, record.timestamp
        )
        return hmac.compare_digest(expected, record.proof)

    def get_attestations(
        self, operation_type: Optional[CryptoOperationType] = None
    ) -> list[CryptoAttestationRecord]:
        """Return stored attestation records, optionally filtered by operation type."""
        if self._store is None:
            return []
        records = self._store.get_all()
        if operation_type is None:
            return records
        return [r for r in records if r.operation == operation_type]


# ---------------------------------------------------------------------------
# Forward reference for type hints
# ---------------------------------------------------------------------------


class CryptoAttestationStore:
    ...
