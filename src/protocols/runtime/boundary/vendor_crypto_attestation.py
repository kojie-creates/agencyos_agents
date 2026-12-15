"""
Vendor Cryptographic Attestation & Supply-Chain Binding — WQ-UNI-279.

Provides:
  VendorCryptoRecord        — immutable per-vendor cryptographic posture record
  VendorAttestationRegistry — register, retrieve, and drift-check vendor records
  VendorCryptoDriftEvent    — emitted when a vendor's crypto posture is out of bounds

PQC_REQUIRED_BY deadline is configurable via the registry constructor.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Configurable PQC deadline
# ---------------------------------------------------------------------------

def _default_pqc_required_by() -> Optional[datetime]:
    """
    Return the PQC_REQUIRED_BY deadline from the environment variable
    PQC_REQUIRED_BY_ISO (ISO-8601 string), or None if not configured.
    """
    raw = os.environ.get("PQC_REQUIRED_BY_ISO")
    if raw:
        try:
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            pass
    return None


# ---------------------------------------------------------------------------
# Attestation source enum
# ---------------------------------------------------------------------------

class AttestationSource(str, Enum):
    SOC2_REPORT = "SOC2_REPORT"
    PQC_ROADMAP = "PQC_ROADMAP"
    SELF_DECLARED = "SELF_DECLARED"
    UNKNOWN = "UNKNOWN"


# ---------------------------------------------------------------------------
# VendorCryptoRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VendorCryptoRecord:
    """
    Immutable cryptographic posture record for a single upstream vendor.

    Fields:
        vendor_id:           str                    — unique vendor identifier
        algorithms:          tuple[str, ...]        — cryptographic algorithms in use (non-empty)
        key_types:           tuple[str, ...]        — key types in use
        fips_status:         str                    — FIPS certification status (e.g. "FIPS-140-2")
        pqc_certified:       bool                   — True if vendor holds PQC certification
        deprecations:        tuple[str, ...]        — algorithms flagged as deprecated
        attestation_source:  AttestationSource      — evidence source for this record
        last_verified_at:    datetime               — UTC timestamp of last verification
    """

    vendor_id: str
    algorithms: tuple
    key_types: tuple
    fips_status: str
    pqc_certified: bool
    deprecations: tuple
    attestation_source: AttestationSource
    last_verified_at: datetime

    def __post_init__(self) -> None:
        if not self.algorithms:
            raise ValueError(
                f"VendorCryptoRecord for vendor_id={self.vendor_id!r}: "
                "'algorithms' must be non-empty."
            )
        if not isinstance(self.last_verified_at, datetime):
            raise TypeError(
                f"VendorCryptoRecord for vendor_id={self.vendor_id!r}: "
                "'last_verified_at' must be a datetime instance."
            )


# ---------------------------------------------------------------------------
# VendorCryptoDriftEvent
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VendorCryptoDriftEvent:
    """
    Emitted when a vendor's crypto posture is determined to be out of bounds.

    Fields:
        vendor_id:       str       — vendor with drift
        drift_reasons:   tuple     — human-readable list of drift causes
        boundary_id:     str|None  — boundary contract to which this vendor is bound (if any)
        detected_at:     datetime  — UTC timestamp of detection
    """

    vendor_id: str
    drift_reasons: tuple
    boundary_id: Optional[str]
    detected_at: datetime


# ---------------------------------------------------------------------------
# VendorAttestationRegistry
# ---------------------------------------------------------------------------

class VendorAttestationRegistry:
    """
    In-memory registry of vendor cryptographic attestation records.

    Responsibilities:
      - register_vendor(): store a VendorCryptoRecord
      - get_vendor(): retrieve by vendor_id
      - list_vendors(): return all registered records
      - check_drift(): determine if a vendor's posture is out of bounds
      - bind_vendor_attestation(): bind a vendor to a boundary contract
      - emit_vendor_drift_events(): return drift events for all out-of-bounds vendors
      - get_vendors_out_of_bounds(): return all VendorCryptoRecords with drift

    Parameters
    ----------
    pqc_required_by:
        Configurable PQC deadline. If a vendor has pqc_certified=False and
        this deadline has passed (relative to ``now_fn``), check_drift() returns
        True. Defaults to the PQC_REQUIRED_BY_ISO environment variable, or None
        (deadline-based drift not applied when None).
    now_fn:
        Injection seam for testable time. Defaults to datetime.now(timezone.utc).
    """

    def __init__(
        self,
        pqc_required_by: Optional[datetime] = None,
        now_fn=None,
    ) -> None:
        if pqc_required_by is None:
            pqc_required_by = _default_pqc_required_by()
        self._pqc_required_by = pqc_required_by
        self._now_fn = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        self._vendors: Dict[str, VendorCryptoRecord] = {}
        # boundary_id -> list of vendor_ids
        self._boundary_bindings: Dict[str, List[str]] = {}

    # ------------------------------------------------------------------
    # Core registry operations
    # ------------------------------------------------------------------

    def register_vendor(self, record: VendorCryptoRecord) -> None:
        """Register or replace a vendor's cryptographic attestation record."""
        self._vendors[record.vendor_id] = record

    def get_vendor(self, vendor_id: str) -> Optional[VendorCryptoRecord]:
        """Return the VendorCryptoRecord for vendor_id, or None if not registered."""
        return self._vendors.get(vendor_id)

    def list_vendors(self) -> List[VendorCryptoRecord]:
        """Return all registered VendorCryptoRecord instances."""
        return list(self._vendors.values())

    # ------------------------------------------------------------------
    # Drift detection
    # ------------------------------------------------------------------

    def check_drift(self, vendor_id: str) -> bool:
        """
        Return True if the vendor's crypto posture is out of bounds.

        Drift conditions:
          1. Any algorithm in record.algorithms is also in record.deprecations.
          2. record.pqc_certified is False AND pqc_required_by deadline has passed.

        Returns False if the vendor_id is not registered.
        """
        record = self._vendors.get(vendor_id)
        if record is None:
            return False

        # Condition 1: deprecated algorithm in use
        deprecated_set = set(record.deprecations)
        for algo in record.algorithms:
            if algo in deprecated_set:
                return True

        # Condition 2: PQC not certified and deadline has passed
        if not record.pqc_certified and self._pqc_required_by is not None:
            now = self._now_fn()
            if now.tzinfo is None:
                now = now.replace(tzinfo=timezone.utc)
            deadline = self._pqc_required_by
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=timezone.utc)
            if now >= deadline:
                return True

        return False

    def _drift_reasons(self, record: VendorCryptoRecord) -> List[str]:
        """Return list of human-readable drift reasons for a record."""
        reasons = []
        deprecated_set = set(record.deprecations)
        for algo in record.algorithms:
            if algo in deprecated_set:
                reasons.append(f"algorithm '{algo}' is deprecated")
        if not record.pqc_certified and self._pqc_required_by is not None:
            now = self._now_fn()
            if now.tzinfo is None:
                now = now.replace(tzinfo=timezone.utc)
            deadline = self._pqc_required_by
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=timezone.utc)
            if now >= deadline:
                reasons.append(
                    f"pqc_certified=False and PQC_REQUIRED_BY deadline "
                    f"({deadline.isoformat()}) has passed"
                )
        return reasons

    # ------------------------------------------------------------------
    # Boundary binding
    # ------------------------------------------------------------------

    def bind_vendor_attestation(self, boundary_id: str, vendor_id: str) -> None:
        """
        Bind a vendor attestation record to a boundary contract.

        Parameters
        ----------
        boundary_id:
            Identifier of the boundary contract to bind to. Must not be None or empty.
        vendor_id:
            Vendor to bind. Must be registered in this registry.

        Raises
        ------
        ValueError
            If boundary_id is not a non-empty string, or vendor_id is not registered.
        """
        if not boundary_id:
            raise ValueError(
                "bind_vendor_attestation: boundary_id must be a non-empty string."
            )
        if vendor_id not in self._vendors:
            raise ValueError(
                f"bind_vendor_attestation: vendor_id={vendor_id!r} is not registered. "
                "Register the vendor before binding."
            )
        if boundary_id not in self._boundary_bindings:
            self._boundary_bindings[boundary_id] = []
        if vendor_id not in self._boundary_bindings[boundary_id]:
            self._boundary_bindings[boundary_id].append(vendor_id)

    def get_bound_vendors(self, boundary_id: str) -> List[str]:
        """Return vendor_ids bound to a given boundary_id."""
        return list(self._boundary_bindings.get(boundary_id, []))

    # ------------------------------------------------------------------
    # Drift events and out-of-bounds reporting
    # ------------------------------------------------------------------

    def emit_vendor_drift_events(
        self,
        boundary_id: Optional[str] = None,
    ) -> List[VendorCryptoDriftEvent]:
        """
        Return VendorCryptoDriftEvent for every vendor with drift=True.

        If boundary_id is provided, only vendors bound to that boundary are checked.
        If boundary_id is None, all registered vendors are checked.
        """
        now = self._now_fn()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

        if boundary_id is not None:
            vendor_ids = self.get_bound_vendors(boundary_id)
        else:
            vendor_ids = list(self._vendors.keys())

        events = []
        for vid in vendor_ids:
            record = self._vendors.get(vid)
            if record is None:
                continue
            if self.check_drift(vid):
                reasons = self._drift_reasons(record)
                events.append(
                    VendorCryptoDriftEvent(
                        vendor_id=vid,
                        drift_reasons=tuple(reasons),
                        boundary_id=boundary_id,
                        detected_at=now,
                    )
                )
        return events

    def get_vendors_out_of_bounds(self) -> List[VendorCryptoRecord]:
        """Return all VendorCryptoRecord instances where check_drift() is True."""
        return [r for r in self._vendors.values() if self.check_drift(r.vendor_id)]
