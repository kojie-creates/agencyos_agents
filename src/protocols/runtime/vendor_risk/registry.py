# WQ-UNI-009
"""
WQ-UNI-009 — Third-Party Risk & Vendor Dependency Mapping: Registry.

VendorRegistry maintains the authoritative in-memory store of all registered
vendors, keyed by vendor_id.

Design:
    - register_vendor: Adds or replaces a VendorRecord in the store.
    - get_vendor: Returns a VendorRecord by vendor_id; raises KeyError if absent.
    - list_by_tier: Returns all vendors matching the given VendorTier.

Admissibility:
    - Unknown vendor_id raises KeyError — never returns None silently.
    - list_by_tier returns a sorted, deterministic list (by vendor_id).
    - Registry is not thread-safe; callers must synchronize if needed.
"""

from __future__ import annotations

from .schema import VendorRecord, VendorTier


class VendorRegistry:
    """In-memory registry of all known vendor records.

    Usage:
        registry = VendorRegistry()
        registry.register_vendor(record)
        vendor = registry.get_vendor("acme-corp")
        critical_vendors = registry.list_by_tier(VendorTier.CRITICAL)
    """

    def __init__(self) -> None:
        self._vendors: dict[str, VendorRecord] = {}

    def register_vendor(self, record: VendorRecord) -> None:
        """Register or replace a vendor record in the registry.

        Args:
            record: VendorRecord to register. If a record with the same
                vendor_id already exists, it is replaced.

        Raises:
            TypeError: If record is not a VendorRecord instance.
        """
        if not isinstance(record, VendorRecord):
            raise TypeError(
                f"record must be a VendorRecord, got {type(record).__name__}"
            )
        self._vendors[record.vendor_id] = record

    def get_vendor(self, vendor_id: str) -> VendorRecord:
        """Retrieve a vendor record by vendor_id.

        Args:
            vendor_id: The unique identifier of the vendor.

        Returns:
            VendorRecord for the given vendor_id.

        Raises:
            KeyError: If no vendor with vendor_id is registered.
        """
        if vendor_id not in self._vendors:
            raise KeyError(
                f"Vendor '{vendor_id}' not found in registry — "
                "register the vendor before accessing it"
            )
        return self._vendors[vendor_id]

    def list_by_tier(self, tier: VendorTier) -> list[VendorRecord]:
        """Return all vendors matching the given risk tier.

        Args:
            tier: VendorTier to filter by.

        Returns:
            List of VendorRecord instances with the given tier, sorted
            deterministically by vendor_id.

        Raises:
            TypeError: If tier is not a VendorTier instance.
        """
        if not isinstance(tier, VendorTier):
            raise TypeError(
                f"tier must be a VendorTier, got {type(tier).__name__}"
            )
        return sorted(
            (v for v in self._vendors.values() if v.tier == tier),
            key=lambda r: r.vendor_id,
        )

    def all_vendors(self) -> list[VendorRecord]:
        """Return all registered vendors sorted by vendor_id."""
        return sorted(self._vendors.values(), key=lambda r: r.vendor_id)

    def __len__(self) -> int:
        return len(self._vendors)
