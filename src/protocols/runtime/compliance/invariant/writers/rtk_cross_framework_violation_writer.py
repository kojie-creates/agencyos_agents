"""
RTK Cross-Framework Violation Writer — WQ-UNI-194
==================================================
Governed artifact — do not modify without architectural review.

Writes cross-framework violation records with PII/PHI/SECRET discipline.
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
class RTKCrossFrameworkViolationRecord:
    """
    Frozen cross-framework violation record with redacted payload.

    Attributes:
        violation_id: Unique violation identifier
        control_id: UCL control violated
        frameworks_involved: List of compliance frameworks involved in the conflict
        conflict_description: Description of the cross-framework conflict
        redacted_payload: Redacted payload dict (PII hashed, PHI/SECRET dropped)
        correlation_hash: Deterministic hash for cross-record correlation
        timestamp: ISO8601 timestamp of violation
        jurisdiction: Primary jurisdiction identifier
    """
    violation_id: str
    control_id: str
    frameworks_involved: tuple
    conflict_description: str
    redacted_payload: Dict[str, Any]
    correlation_hash: str
    timestamp: str
    jurisdiction: str


class RTKCrossFrameworkViolationWriter:
    """
    Writes cross-framework violation records with data classification discipline.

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
        frameworks_involved: List[str],
        conflict_description: str,
        payload: Dict[str, Any],
        jurisdiction: str = "EU",
    ) -> RTKCrossFrameworkViolationRecord:
        """
        Write a cross-framework violation record.

        Parameters
        ----------
        violation_id:
            Unique violation identifier.
        control_id:
            UCL control violated.
        frameworks_involved:
            List of compliance frameworks involved in the conflict.
        conflict_description:
            Description of the cross-framework conflict.
        payload:
            Raw payload dict — will be classified and redacted.
        jurisdiction:
            Primary jurisdiction identifier (default: "EU").

        Returns
        -------
        RTKCrossFrameworkViolationRecord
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
        full_payload["frameworks_involved"] = frameworks_involved
        full_payload["conflict_description"] = conflict_description
        full_payload["jurisdiction"] = jurisdiction

        # Redact payload (fail-closed)
        redaction_result = RedactionLayer.redact_payload(full_payload, self._salt)

        timestamp = datetime.now(tz=timezone.utc).isoformat()

        return RTKCrossFrameworkViolationRecord(
            violation_id=violation_id,
            control_id=control_id,
            frameworks_involved=tuple(frameworks_involved),
            conflict_description=conflict_description,
            redacted_payload=redaction_result.redacted_payload,
            correlation_hash=redaction_result.correlation_hash,
            timestamp=timestamp,
            jurisdiction=jurisdiction,
        )

    def write_batch(
        self,
        violations: List[Dict[str, Any]],
    ) -> List[RTKCrossFrameworkViolationRecord]:
        """
        Write multiple cross-framework violation records.

        Parameters
        ----------
        violations:
            List of violation dicts with keys:
            - violation_id
            - control_id
            - frameworks_involved
            - conflict_description
            - payload
            - jurisdiction (optional)

        Returns
        -------
        List[RTKCrossFrameworkViolationRecord]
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
                frameworks_involved=v["frameworks_involved"],
                conflict_description=v["conflict_description"],
                payload=v.get("payload", {}),
                jurisdiction=v.get("jurisdiction", "EU"),
            )
            records.append(record)
        return records
