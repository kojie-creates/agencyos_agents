# WQ-UNI-010
"""
WQ-UNI-010 — External System Compliance Ingestion.

ExternalRecordNormalizer converts raw dicts from external systems into
validated ExternalComplianceRecord instances.

Required fields: source_id, framework_id, control_id, status.
Optional fields: evidence (defaults to {}), ingested_at (defaults to UTC now).
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.ingestion.schema import ExternalComplianceRecord, IngestionStatus

_REQUIRED_FIELDS = ("source_id", "framework_id", "control_id", "status")


class ExternalRecordNormalizer:
    """
    Normalizes raw external compliance record dicts into ExternalComplianceRecord instances.

    Usage::

        normalizer = ExternalRecordNormalizer()
        record = normalizer.normalize(raw_dict, source_system="servicenow")

    Raises:
        ValueError: If any required field (source_id, framework_id, control_id, status)
                    is missing or empty, or if status is not a valid IngestionStatus value.
    """

    def normalize(self, raw: dict, source_system: str) -> ExternalComplianceRecord:
        """
        Convert a raw dict from an external system into an ExternalComplianceRecord.

        Args:
            raw:           Raw payload dict from the external system.
            source_system: Identifier of the originating system.

        Returns:
            A validated, frozen ExternalComplianceRecord.

        Raises:
            ValueError: On missing required fields or invalid status value.
        """
        if not source_system or not source_system.strip():
            raise ValueError("source_system must be a non-empty string")

        missing = [f for f in _REQUIRED_FIELDS if not raw.get(f)]
        if missing:
            raise ValueError(
                f"Missing required fields: {', '.join(missing)}"
            )

        raw_status = raw["status"]
        try:
            status = IngestionStatus(raw_status)
        except ValueError:
            valid = [s.value for s in IngestionStatus]
            raise ValueError(
                f"Invalid status '{raw_status}'. Must be one of: {valid}"
            )

        ingested_at = raw.get("ingested_at") or datetime.now(timezone.utc).isoformat()
        evidence = raw.get("evidence") or {}

        if not isinstance(evidence, dict):
            raise ValueError("evidence must be a dict if provided")

        return ExternalComplianceRecord(
            source_system=source_system.strip(),
            source_id=str(raw["source_id"]).strip(),
            framework_id=str(raw["framework_id"]).strip(),
            control_id=str(raw["control_id"]).strip(),
            status=status,
            evidence=evidence,
            ingested_at=ingested_at,
        )
