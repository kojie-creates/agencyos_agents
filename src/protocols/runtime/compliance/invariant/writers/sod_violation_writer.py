"""
SoD Violation Writer — WQ-UNI-194
==================================
Governed artifact — do not modify without architectural review.

Writes SoD (Separation of Duties) violation records with PII/PHI/SECRET discipline.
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
class SoDViolationRecord:
    """
    Frozen Separation of Duties violation record with redacted payload.

    Attributes:
        violation_id: Unique violation identifier
        control_id: UCL control violated (typically UCL-016)
        conflict_type: Type of SoD conflict detected
        redacted_payload: Redacted payload dict (PII hashed, PHI/SECRET dropped)
        correlation_hash: Deterministic hash for cross-record correlation
        timestamp: ISO8601 timestamp of violation
        framework: Compliance framework name
        jurisdiction: Jurisdiction identifier
        conflicting_roles: List of conflicting roles if present
    """
    violation_id: str
    control_id: str
    conflict_type: str
    redacted_payload: Dict[str, Any]
    correlation_hash: str
    timestamp: str
    framework: str
    jurisdiction: str
    conflicting_roles: tuple


class SoDViolationWriter:
    """
    Writes SoD violation records with data classification discipline.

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
        conflict_type: str,
        payload: Dict[str, Any],
        framework: str = "UCL",
        jurisdiction: str = "EU",
        conflicting_roles: Optional[List[str]] = None,
    ) -> SoDViolationRecord:
        """
        Write an SoD violation record.

        Parameters
        ----------
        violation_id:
            Unique violation identifier.
        control_id:
            UCL control violated (typically UCL-016).
        conflict_type:
            Type of SoD conflict detected.
        payload:
            Raw payload dict — will be classified and redacted.
        framework:
            Compliance framework name (default: "UCL").
        jurisdiction:
            Jurisdiction identifier (default: "EU").
        conflicting_roles:
            Optional list of conflicting roles.

        Returns
        -------
        SoDViolationRecord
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
        full_payload["conflict_type"] = conflict_type
        full_payload["framework"] = framework
        full_payload["jurisdiction"] = jurisdiction
        if conflicting_roles:
            full_payload["conflicting_roles"] = conflicting_roles

        # Redact payload (fail-closed)
        redaction_result = RedactionLayer.redact_payload(full_payload, self._salt)

        timestamp = datetime.now(tz=timezone.utc).isoformat()

        return SoDViolationRecord(
            violation_id=violation_id,
            control_id=control_id,
            conflict_type=conflict_type,
            redacted_payload=redaction_result.redacted_payload,
            correlation_hash=redaction_result.correlation_hash,
            timestamp=timestamp,
            framework=framework,
            jurisdiction=jurisdiction,
            conflicting_roles=tuple(conflicting_roles) if conflicting_roles else (),
        )

    def write_batch(
        self,
        violations: List[Dict[str, Any]],
    ) -> List[SoDViolationRecord]:
        """
        Write multiple SoD violation records.

        Parameters
        ----------
        violations:
            List of violation dicts with keys:
            - violation_id
            - control_id
            - conflict_type
            - payload
            - framework (optional)
            - jurisdiction (optional)
            - conflicting_roles (optional)

        Returns
        -------
        List[SoDViolationRecord]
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
                conflict_type=v["conflict_type"],
                payload=v.get("payload", {}),
                framework=v.get("framework", "UCL"),
                jurisdiction=v.get("jurisdiction", "EU"),
                conflicting_roles=v.get("conflicting_roles"),
            )
            records.append(record)
        return records
