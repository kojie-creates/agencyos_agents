"""
Incident Log Writer — WQ-UNI-194
=================================
Governed artifact — do not modify without architectural review.

Writes incident log records with PII/PHI/SECRET discipline.
All payloads are classified and redacted before emission via RedactionLayer.

Fail-closed: unclassified fields raise UnclassifiedPayloadFieldError.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.protocols.runtime.compliance.invariant.redaction_layer import (
    RedactionLayer,
    RedactionResult,
)
from src.protocols.runtime.compliance.invariant.data_classification_registry import (
    UnclassifiedPayloadFieldError,
)


@dataclass(frozen=True)
class IncidentLogRecord:
    """
    Frozen incident log record with redacted payload.

    Attributes:
        incident_id: Unique incident identifier
        severity: Incident severity (critical/high/medium/low)
        incident_type: Type of incident
        redacted_payload: Redacted payload dict (PII hashed, PHI/SECRET dropped)
        correlation_hash: Deterministic hash for cross-record correlation
        timestamp: ISO8601 timestamp of incident
        jurisdiction: Jurisdiction identifier
        status: Incident status (open/investigating/resolved/closed)
        affected_frameworks: List of affected compliance frameworks
    """
    incident_id: str
    severity: str
    incident_type: str
    redacted_payload: Dict[str, Any]
    correlation_hash: str
    timestamp: str
    jurisdiction: str
    status: str
    affected_frameworks: tuple


class IncidentLogWriter:
    """
    Writes incident log records with data classification discipline.

    All payloads are classified and redacted before emission.
    Fail-closed: unclassified fields raise UnclassifiedPayloadFieldError.
    """

    def __init__(self, salt: Optional[str] = None):
        """
        Initialize the writer.

        Parameters
        ----------
        salt:
            Optional salt for hashing. Uses env/default if not provided.
        """
        self._salt = salt

    def write(
        self,
        incident_id: str,
        severity: str,
        incident_type: str,
        payload: Dict[str, Any],
        jurisdiction: str = "EU",
        status: str = "open",
        affected_frameworks: Optional[List[str]] = None,
    ) -> IncidentLogRecord:
        """
        Write an incident log record.

        Parameters
        ----------
        incident_id:
            Unique incident identifier.
        severity:
            Incident severity (critical/high/medium/low).
        incident_type:
            Type of incident.
        payload:
            Raw payload dict — will be classified and redacted.
        jurisdiction:
            Jurisdiction identifier (default: "EU").
        status:
            Incident status (default: "open").
        affected_frameworks:
            Optional list of affected compliance frameworks.

        Returns
        -------
        IncidentLogRecord
            The frozen incident record with redacted payload.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If any payload field is not classified.
        """
        # Add standard audit fields to payload for classification
        full_payload = dict(payload)
        full_payload["incident_id"] = incident_id
        full_payload["severity"] = severity
        full_payload["incident_type"] = incident_type
        full_payload["jurisdiction"] = jurisdiction
        full_payload["status"] = status
        if affected_frameworks:
            full_payload["affected_frameworks"] = affected_frameworks

        # Redact payload (fail-closed)
        redaction_result = RedactionLayer.redact_payload(full_payload, self._salt)

        timestamp = datetime.now(tz=timezone.utc).isoformat()

        return IncidentLogRecord(
            incident_id=incident_id,
            severity=severity,
            incident_type=incident_type,
            redacted_payload=redaction_result.redacted_payload,
            correlation_hash=redaction_result.correlation_hash,
            timestamp=timestamp,
            jurisdiction=jurisdiction,
            status=status,
            affected_frameworks=tuple(affected_frameworks) if affected_frameworks else (),
        )

    def write_batch(
        self,
        incidents: List[Dict[str, Any]],
    ) -> List[IncidentLogRecord]:
        """
        Write multiple incident log records.

        Parameters
        ----------
        incidents:
            List of incident dicts with keys:
            - incident_id
            - severity
            - incident_type
            - payload
            - jurisdiction (optional)
            - status (optional)
            - affected_frameworks (optional)

        Returns
        -------
        List[IncidentLogRecord]
            List of frozen incident records.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If any payload field in any incident is not classified.
        """
        records = []
        for inc in incidents:
            record = self.write(
                incident_id=inc["incident_id"],
                severity=inc["severity"],
                incident_type=inc["incident_type"],
                payload=inc.get("payload", {}),
                jurisdiction=inc.get("jurisdiction", "EU"),
                status=inc.get("status", "open"),
                affected_frameworks=inc.get("affected_frameworks"),
            )
            records.append(record)
        return records
