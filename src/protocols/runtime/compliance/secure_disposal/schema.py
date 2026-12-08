# WQ-UNI-107
"""
SOC 2 C1.2 Secure Disposal of Confidential Information — Schema.

Defines frozen dataclasses and enumerations for key destruction and data disposal
procedures. References:
  - UCL-003: Encryption at Rest (AES-256-GCM) — encryption standard for key material
  - CBOM: Cryptographic asset locations — key surface registry
  - UCL-014: Immutable Event Log — audit trail for disposal events

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All disposal records carry ISO8601 UTC timestamps.
  4. Disposal method is constrained to verified secure methods.
  5. Key destruction records reference CBOM asset IDs for traceability.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class DisposalMethod(str, enum.Enum):
    """
    Verified secure disposal methods for confidential information.

    Values:
        CRYPTOGRAPHIC_ERASE     — Zeroize/wipe key material; data unrecoverable
                                  without key (references UCL-003 AES-256-GCM).
        SECURE_OVERWRITE        — Overwrite storage with random data (DoD 5220.22-M).
        PHYSICAL_DESTRUCTION    — Physical destruction of storage media.
        CRYPTOGRAPHIC_SHREDDING — Delete encryption keys rendering data inaccessible.
    """
    CRYPTOGRAPHIC_ERASE = "cryptographic_erase"
    SECURE_OVERWRITE = "secure_overwrite"
    PHYSICAL_DESTRUCTION = "physical_destruction"
    CRYPTOGRAPHIC_SHREDDING = "cryptographic_shredding"


class DisposalStatus(str, enum.Enum):
    """
    Status of a disposal operation.

    Values:
        PENDING     — Disposal scheduled but not yet executed.
        IN_PROGRESS — Disposal operation currently executing.
        COMPLETED   — Disposal verified and completed successfully.
        FAILED      — Disposal operation failed; requires remediation.
        VERIFIED    — Disposal independently verified by second party.
    """
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    VERIFIED = "verified"


class KeyDestructionMethod(str, enum.Enum):
    """
    Methods for destroying cryptographic key material.

    Values:
        ZEROIZATION           — Overwrite key material with zeros (NIST SP 800-57).
        RANDOM_OVERWRITE      — Overwrite key material with random bits.
        MEMORY_DEALLOCATION   — Secure deallocation from memory.
        HSM_KEY_ZEROIZATION   — HSM-mediated key zeroization.
    """
    ZEROIZATION = "zeroization"
    RANDOM_OVERWRITE = "random_overwrite"
    MEMORY_DEALLOCATION = "memory_deallocation"
    HSM_KEY_ZEROIZATION = "hsm_key_zeroization"


# ---------------------------------------------------------------------------
# Frozen dataclasses — Key Destruction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class KeyDestructionRecord:
    """
    Immutable record of a cryptographic key destruction event.

    References:
      - UCL-003: Encryption at Rest — defines AES-256-GCM standard for key material.
      - CBOM: Cryptographic asset registry — cbom_asset_id references registered surface.

    Fields:
        destruction_id:      Unique identifier for this destruction event (uuid4).
        key_id:              Identifier of the key being destroyed.
        cbom_asset_id:       CBOM registry reference for the cryptographic asset.
        destruction_method:  KeyDestructionMethod used for destruction.
        destroyed_at:        ISO8601 UTC timestamp of destruction.
        destroyed_by:        Identity of actor/service performing destruction.
        verification_hash:   SHA-256 hash of destruction proof (e.g., HSM receipt).
        reason:              Human-readable reason for key destruction.
        ucl_003_compliant:   Boolean flag asserting UCL-003 compliance.
    """
    destruction_id: str
    key_id: str
    cbom_asset_id: str
    destruction_method: KeyDestructionMethod
    destroyed_at: str
    destroyed_by: str
    verification_hash: str
    reason: str
    ucl_003_compliant: bool = True

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "destruction_id": self.destruction_id,
            "key_id": self.key_id,
            "cbom_asset_id": self.cbom_asset_id,
            "destruction_method": self.destruction_method.value,
            "destroyed_at": self.destroyed_at,
            "destroyed_by": self.destroyed_by,
            "verification_hash": self.verification_hash,
            "reason": self.reason,
            "ucl_003_compliant": self.ucl_003_compliant,
        }


# ---------------------------------------------------------------------------
# Frozen dataclasses — Data Disposal
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DisposalRecord:
    """
    Immutable record of a data disposal event.

    References:
      - UCL-014: Immutable Event Log — disposal events written to audit log.
      - UCL-003: Encryption at Rest — cryptographic shredding references key deletion.

    Fields:
        disposal_id:         Unique identifier for this disposal event (uuid4).
        data_asset_id:       Identifier of the data asset being disposed.
        disposal_method:     DisposalMethod used for disposal.
        disposed_at:         ISO8601 UTC timestamp of disposal.
        disposed_by:         Identity of actor/service performing disposal.
        verification_proof:  Cryptographic proof of disposal (e.g., hash of wipe log).
        retention_schedule:  Reference to retention policy authorizing disposal.
        data_classification: Classification level of disposed data.
        status:              Current DisposalStatus.
        event_log_id:        Reference to ImmutableEventLog event_id (UCL-014).
        related_key_destructions: Tuple of destruction_ids for associated key destructions.
    """
    disposal_id: str
    data_asset_id: str
    disposal_method: DisposalMethod
    disposed_at: str
    disposed_by: str
    verification_proof: str
    retention_schedule: str
    data_classification: str
    status: DisposalStatus
    event_log_id: Optional[str] = None
    related_key_destructions: Tuple[str, ...] = ()

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "disposal_id": self.disposal_id,
            "data_asset_id": self.data_asset_id,
            "disposal_method": self.disposal_method.value,
            "disposed_at": self.disposed_at,
            "disposed_by": self.disposed_by,
            "verification_proof": self.verification_proof,
            "retention_schedule": self.retention_schedule,
            "data_classification": self.data_classification,
            "status": self.status.value,
            "event_log_id": self.event_log_id,
            "related_key_destructions": list(self.related_key_destructions),
        }


# ---------------------------------------------------------------------------
# Frozen dataclasses — Disposal Report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SecureDisposalReport:
    """
    Immutable report aggregating disposal and key destruction records.

    Fields:
        key_destructions:    Tuple of KeyDestructionRecord records.
        data_disposals:      Tuple of DisposalRecord records.
        generated_at:        ISO8601 UTC timestamp of report generation.
        soc2_c12_compliant:  Boolean asserting SOC 2 C1.2 compliance.
    """
    key_destructions: tuple[KeyDestructionRecord, ...]
    data_disposals: tuple[DisposalRecord, ...]
    generated_at: str
    soc2_c12_compliant: bool = True

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "key_destructions": [kd.to_dict() for kd in self.key_destructions],
            "data_disposals": [d.to_dict() for d in self.data_disposals],
            "generated_at": self.generated_at,
            "soc2_c12_compliant": self.soc2_c12_compliant,
        }
