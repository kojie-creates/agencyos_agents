"""
WQ-UNI-3537 — Regulatory Drift Detection & Revalidation.

Extends existing validity/drift/expiry patterns. Adds expiration metadata
to framework mappings and a revalidation trigger mechanism.

Design:
    - ExpiryRecord / StaleComplianceReport: Frozen dataclasses.
    - RegulatoryExpiry: register → check_stale → trigger_revalidation → validate.
    - Human-in-the-loop for revalidation — system flags, human confirms.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


DEFAULT_TTL_DAYS = 90
DEFAULT_WARNING_WINDOW_DAYS = 14


@dataclass(frozen=True)
class ExpiryRecord:
    mapping_id: str
    framework: str
    mapped_at: str
    expires_at: str
    last_validated_at: str
    ttl_days: int
    is_stale: bool
    revalidation_triggered: bool

    def to_dict(self) -> dict:
        return {
            "mapping_id": self.mapping_id,
            "framework": self.framework,
            "mapped_at": self.mapped_at,
            "expires_at": self.expires_at,
            "last_validated_at": self.last_validated_at,
            "ttl_days": self.ttl_days,
            "is_stale": self.is_stale,
            "revalidation_triggered": self.revalidation_triggered,
        }


@dataclass(frozen=True)
class StaleComplianceReport:
    report_id: str
    generated_at: str
    total_mappings: int
    stale_mappings: int
    expiring_soon_mappings: int
    stale_records: tuple[ExpiryRecord, ...]
    expiring_soon_records: tuple[ExpiryRecord, ...]
    has_stale: bool

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "total_mappings": self.total_mappings,
            "stale_mappings": self.stale_mappings,
            "expiring_soon_mappings": self.expiring_soon_mappings,
            "stale_records": [r.to_dict() for r in self.stale_records],
            "expiring_soon_records": [r.to_dict() for r in self.expiring_soon_records],
            "has_stale": self.has_stale,
        }


class RegulatoryExpiry:
    """Expiration and revalidation for regulatory framework mappings."""

    def __init__(self, ttl_days: int = DEFAULT_TTL_DAYS, warning_window_days: int = DEFAULT_WARNING_WINDOW_DAYS):
        if ttl_days < 1:
            raise ValueError(f"ttl_days must be >= 1, got {ttl_days}")
        if warning_window_days < 1:
            raise ValueError(f"warning_window_days must be >= 1, got {warning_window_days}")
        self._ttl_days = ttl_days
        self._warning_window_days = warning_window_days
        self._mappings: dict[str, ExpiryRecord] = {}

    def register_mapping(
        self, mapping_id: str, framework: str, ttl_days: int | None = None
    ) -> ExpiryRecord:
        now = datetime.now(timezone.utc)
        effective_ttl = ttl_days if ttl_days is not None else self._ttl_days
        if effective_ttl < 1:
            raise ValueError(f"ttl_days must be >= 1, got {effective_ttl}")

        expires_at = now + timedelta(days=effective_ttl)
        record = ExpiryRecord(
            mapping_id=mapping_id,
            framework=framework,
            mapped_at=now.isoformat(),
            expires_at=expires_at.isoformat(),
            last_validated_at=now.isoformat(),
            ttl_days=effective_ttl,
            is_stale=False,
            revalidation_triggered=False,
        )
        self._mappings[mapping_id] = record
        return record

    def validate_mapping(self, mapping_id: str) -> ExpiryRecord:
        if mapping_id not in self._mappings:
            raise KeyError(f"Mapping '{mapping_id}' not found")
        existing = self._mappings[mapping_id]
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=existing.ttl_days)
        record = ExpiryRecord(
            mapping_id=mapping_id,
            framework=existing.framework,
            mapped_at=existing.mapped_at,
            expires_at=expires_at.isoformat(),
            last_validated_at=now.isoformat(),
            ttl_days=existing.ttl_days,
            is_stale=False,
            revalidation_triggered=False,
        )
        self._mappings[mapping_id] = record
        return record

    def trigger_revalidation(self, mapping_id: str) -> ExpiryRecord:
        if mapping_id not in self._mappings:
            raise KeyError(f"Mapping '{mapping_id}' not found")
        existing = self._mappings[mapping_id]
        record = ExpiryRecord(
            mapping_id=mapping_id,
            framework=existing.framework,
            mapped_at=existing.mapped_at,
            expires_at=existing.expires_at,
            last_validated_at=existing.last_validated_at,
            ttl_days=existing.ttl_days,
            is_stale=existing.is_stale,
            revalidation_triggered=True,
        )
        self._mappings[mapping_id] = record
        return record

    def check_stale(self) -> StaleComplianceReport:
        now = datetime.now(timezone.utc)
        generated_at = now.isoformat()
        report_id = str(uuid.uuid4())

        stale: list[ExpiryRecord] = []
        expiring_soon: list[ExpiryRecord] = []

        for record in self._mappings.values():
            expires_at = datetime.fromisoformat(record.expires_at)

            if expires_at < now:
                updated = ExpiryRecord(
                    mapping_id=record.mapping_id,
                    framework=record.framework,
                    mapped_at=record.mapped_at,
                    expires_at=record.expires_at,
                    last_validated_at=record.last_validated_at,
                    ttl_days=record.ttl_days,
                    is_stale=True,
                    revalidation_triggered=record.revalidation_triggered,
                )
                self._mappings[record.mapping_id] = updated
                stale.append(updated)
            elif expires_at <= now + timedelta(days=self._warning_window_days):
                expiring_soon.append(record)
            else:
                if record.is_stale:
                    updated = ExpiryRecord(
                        mapping_id=record.mapping_id,
                        framework=record.framework,
                        mapped_at=record.mapped_at,
                        expires_at=record.expires_at,
                        last_validated_at=record.last_validated_at,
                        ttl_days=record.ttl_days,
                        is_stale=False,
                        revalidation_triggered=record.revalidation_triggered,
                    )
                    self._mappings[record.mapping_id] = updated

        total = len(self._mappings)
        stale_count = len(stale)
        soon_count = len(expiring_soon)

        return StaleComplianceReport(
            report_id=report_id,
            generated_at=generated_at,
            total_mappings=total,
            stale_mappings=stale_count,
            expiring_soon_mappings=soon_count,
            stale_records=tuple(stale),
            expiring_soon_records=tuple(expiring_soon),
            has_stale=stale_count > 0,
        )

    def get_expired_mappings(self) -> tuple[ExpiryRecord, ...]:
        now = datetime.now(timezone.utc)
        expired: list[ExpiryRecord] = []
        for record in self._mappings.values():
            expires_at = datetime.fromisoformat(record.expires_at)
            if expires_at < now:
                expired.append(record)
        return tuple(expired)

    def get_mapping(self, mapping_id: str) -> ExpiryRecord | None:
        return self._mappings.get(mapping_id)
