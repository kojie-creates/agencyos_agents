"""
Control Violation Writer — WQ-UNI-194
======================================
Governed artifact — do not modify without architectural review.

Writes ControlViolationRecord entries with PII/PHI/SECRET discipline.
All payloads are classified and redacted before emission via RedactionLayer.

Fail-closed: unclassified fields raise UnclassifiedPayloadFieldError.

WQ-UNI-3157 note: this ControlViolationRecord is the WQ-UNI-194 redaction-layer
projection (with `redacted_payload`/`correlation_hash`/`framework`/
`jurisdiction`), not the canonical compliance ControlViolationRecord defined in
``runtime/compliance/control_violation_writer.py``. Canonical V110 incident
promotion via ``canonical_incident_emit`` is performed by the upstream caller
on the canonical record before this redaction-layer writer is invoked. This
module is therefore intentionally OUT-OF-SCOPE for the canonical-promote
ratchet — see ``knowledge/docs/architecture/incident_pipeline_canonical_2026-05-02.md``.
"""

from __future__ import annotations

import os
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
class ControlViolationRecord:
    """
    Frozen control violation record with redacted payload.

    Attributes:
        violation_id: Unique violation identifier
        control_id: UCL control violated
        violation_type: Compliance engine violation type string
        severity: Severity level (critical/high/medium/low)
        redacted_payload: Redacted payload dict (PII hashed, PHI/SECRET dropped)
        correlation_hash: Deterministic hash for cross-record correlation
        timestamp: ISO8601 timestamp of violation
        framework: Compliance framework name
        jurisdiction: Jurisdiction identifier
    """
    violation_id: str
    control_id: str
    violation_type: str
    severity: str
    redacted_payload: Dict[str, Any]
    correlation_hash: str
    timestamp: str
    framework: str
    jurisdiction: str


class ControlViolationWriter:
    """
    Writes control violation records with data classification discipline.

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
        violation_id: str,
        control_id: str,
        violation_type: str,
        payload: Dict[str, Any],
        severity: str = "high",
        framework: str = "UCL",
        jurisdiction: str = "EU",
    ) -> ControlViolationRecord:
        """
        Write a control violation record.

        Parameters
        ----------
        violation_id:
            Unique violation identifier.
        control_id:
            UCL control violated.
        violation_type:
            Compliance engine violation type string.
        payload:
            Raw payload dict — will be classified and redacted.
        severity:
            Severity level (default: "high").
        framework:
            Compliance framework name (default: "UCL").
        jurisdiction:
            Jurisdiction identifier (default: "EU").

        Returns
        -------
        ControlViolationRecord
            The frozen violation record with redacted payload.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If any payload field is not classified.
        """
        # Add standard audit fields to payload for classification
        full_payload = dict(payload)
        full_payload["violation_id"] = violation_id
        full_payload["control_id"] = control_id
        full_payload["violation_type"] = violation_type
        full_payload["severity"] = severity
        full_payload["framework"] = framework
        full_payload["jurisdiction"] = jurisdiction

        # Redact payload (fail-closed)
        redaction_result = RedactionLayer.redact_payload(full_payload, self._salt)

        timestamp = datetime.now(tz=timezone.utc).isoformat()

        return ControlViolationRecord(
            violation_id=violation_id,
            control_id=control_id,
            violation_type=violation_type,
            severity=severity,
            redacted_payload=redaction_result.redacted_payload,
            correlation_hash=redaction_result.correlation_hash,
            timestamp=timestamp,
            framework=framework,
            jurisdiction=jurisdiction,
        )

    def write_batch(
        self,
        violations: List[Dict[str, Any]],
    ) -> List[ControlViolationRecord]:
        """
        Write multiple control violation records.

        Parameters
        ----------
        violations:
            List of violation dicts with keys:
            - violation_id
            - control_id
            - violation_type
            - payload
            - severity (optional)
            - framework (optional)
            - jurisdiction (optional)

        Returns
        -------
        List[ControlViolationRecord]
            List of frozen violation records.

        Raises
        ------
        UnclassifiedPayloadFieldError
            If any payload field in any violation is not classified.
        """
        records = []
        for v in violations:
            record = self.write(
                violation_id=v["violation_id"],
                control_id=v["control_id"],
                violation_type=v["violation_type"],
                payload=v.get("payload", {}),
                severity=v.get("severity", "high"),
                framework=v.get("framework", "UCL"),
                jurisdiction=v.get("jurisdiction", "EU"),
            )
            records.append(record)
        return records
