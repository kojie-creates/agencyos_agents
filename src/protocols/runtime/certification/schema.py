"""
runtime/certification/schema.py — WQ-274.

Frozen dataclasses and sentinel constants for the cryptographic certification
layer.  Zero runtime dependencies beyond the standard library.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Optional

# Sentinel SHA-256 value used as `previous_hash` for the first link in a chain.
GENESIS_HASH: str = "0" * 64


class CertificationError(Exception):
    """Raised when a certification or verification operation fails unrecoverably."""


# ---------------------------------------------------------------------------
# CertifiedRecord
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CertifiedRecord:
    """
    Immutable record that binds an evidence record to the hash chain.

    Attributes:
        record_id:      Matches event_id / evidence_id of the wrapped record.
        record_hash:    SHA-256 hex digest of the canonical JSON of the wrapped
                        record (json.dumps sort_keys=True, no spaces).
        previous_hash:  SHA-256 of the previous CertifiedRecord's link_hash,
                        or GENESIS_HASH for position 0.
        link_hash:      SHA-256(previous_hash + record_hash) — used as
                        previous_hash for the next record.
        chain_position: Monotonically increasing integer (0-based).
        certified_at:   ISO-8601 UTC timestamp of certification.
    """

    record_id: str
    record_hash: str
    previous_hash: str
    link_hash: str
    chain_position: int
    certified_at: str

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "record_hash": self.record_hash,
            "previous_hash": self.previous_hash,
            "link_hash": self.link_hash,
            "chain_position": self.chain_position,
            "certified_at": self.certified_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "CertifiedRecord":
        return cls(
            record_id=d["record_id"],
            record_hash=d["record_hash"],
            previous_hash=d["previous_hash"],
            link_hash=d["link_hash"],
            chain_position=d["chain_position"],
            certified_at=d["certified_at"],
        )


# ---------------------------------------------------------------------------
# ChainHead
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChainHead:
    """
    Current tail of the hash chain — written atomically after each append.

    Attributes:
        head_hash:    link_hash of the most-recently appended CertifiedRecord.
        chain_length: Number of records in the chain (= last chain_position + 1).
        updated_at:   ISO-8601 UTC timestamp of the last update.
    """

    head_hash: str
    chain_length: int
    updated_at: str

    def to_dict(self) -> dict:
        return {
            "head_hash": self.head_hash,
            "chain_length": self.chain_length,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ChainHead":
        return cls(
            head_hash=d["head_hash"],
            chain_length=d["chain_length"],
            updated_at=d["updated_at"],
        )


# ---------------------------------------------------------------------------
# ExportManifest
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExportManifest:
    """
    Signed manifest covering a snapshot of the evidence chain.

    Attributes:
        export_id:      UUID4 string.
        exported_at:    ISO-8601 UTC timestamp.
        record_count:   Number of CertifiedRecord entries covered.
        root_hash:      SHA-256 of the concatenated record_hashes in chain order.
        signature:      Base64-encoded Ed25519 signature over root_hash bytes,
                        or None if the manifest is unsigned.
        public_key_pem: PEM-encoded Ed25519 public key for offline verification,
                        or None if unsigned.
    """

    export_id: str
    exported_at: str
    record_count: int
    root_hash: str
    signature: Optional[str]
    public_key_pem: Optional[str]

    def to_dict(self) -> dict:
        return {
            "export_id": self.export_id,
            "exported_at": self.exported_at,
            "record_count": self.record_count,
            "root_hash": self.root_hash,
            "signature": self.signature,
            "public_key_pem": self.public_key_pem,
        }
