# WQ-UNI-010
"""
WQ-UNI-010 — External System Compliance Ingestion.

ExternalComplianceStore is a thread-safe in-memory store for ExternalComplianceRecord
instances. Records are keyed by "<source_system>:<source_id>".

Provides:
  - ingest(record) → IngestionResult
  - get_by_framework(framework_id) → list[ExternalComplianceRecord]
  - get_by_source(source_system) → list[ExternalComplianceRecord]
"""

from __future__ import annotations

import threading
from typing import Dict, List

from src.protocols.runtime.ingestion.schema import ExternalComplianceRecord, IngestionResult


def _record_id(record: ExternalComplianceRecord) -> str:
    return f"{record.source_system}:{record.source_id}"


class ExternalComplianceStore:
    """
    Thread-safe in-memory store for ExternalComplianceRecord instances.

    Records are deduplicated by "<source_system>:<source_id>"; re-ingesting
    the same source_id from the same system overwrites the previous entry.

    Usage::

        store = ExternalComplianceStore()
        result = store.ingest(record)
        records = store.get_by_framework("SOC2")
    """

    def __init__(self) -> None:
        self._records: Dict[str, ExternalComplianceRecord] = {}
        self._lock = threading.Lock()

    def ingest(self, record: ExternalComplianceRecord) -> IngestionResult:
        """
        Store an ExternalComplianceRecord.

        Args:
            record: A validated ExternalComplianceRecord instance.

        Returns:
            IngestionResult with success=True and the composite record_id on success,
            or success=False with error details if the record is invalid.
        """
        errors: List[str] = []

        if not isinstance(record, ExternalComplianceRecord):
            errors.append(
                f"Expected ExternalComplianceRecord, got {type(record).__name__}"
            )
            return IngestionResult(record_id="", success=False, errors=errors)

        rid = _record_id(record)

        try:
            with self._lock:
                self._records[rid] = record
        except Exception as exc:  # pragma: no cover
            return IngestionResult(record_id=rid, success=False, errors=[str(exc)])

        return IngestionResult(record_id=rid, success=True, errors=[])

    def get_by_framework(self, framework_id: str) -> List[ExternalComplianceRecord]:
        """
        Return all records whose framework_id matches the given value.

        Args:
            framework_id: Framework identifier to filter by (exact match).

        Returns:
            List of matching ExternalComplianceRecord instances (may be empty).
        """
        with self._lock:
            return [r for r in self._records.values() if r.framework_id == framework_id]

    def get_by_source(self, source_system: str) -> List[ExternalComplianceRecord]:
        """
        Return all records originating from the given source system.

        Args:
            source_system: Source system identifier to filter by (exact match).

        Returns:
            List of matching ExternalComplianceRecord instances (may be empty).
        """
        with self._lock:
            return [r for r in self._records.values() if r.source_system == source_system]

    def list_all(self) -> List[ExternalComplianceRecord]:
        """Return a snapshot of all stored records."""
        with self._lock:
            return list(self._records.values())
