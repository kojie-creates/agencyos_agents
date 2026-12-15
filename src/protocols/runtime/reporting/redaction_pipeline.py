"""
Redaction Pipeline — WQ-UNI-222
===============================
Governed artifact — do not modify without architectural review.

Applies WQ-UNI-194 redaction to report payloads before delivery.
All report content passes through RedactionLayer before delivery.

Authority: WQ-UNI-222 §7
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from src.protocols.runtime.compliance.invariant.redaction_layer import (
    RedactionLayer,
    RedactionResult,
)
from src.protocols.runtime.reporting.schemas import RedactionMetadata as RedactionMetadataBase


# ---------------------------------------------------------------------------
# RedactionPipeline
# ---------------------------------------------------------------------------

class RedactionPipeline:
    """
    Applies WQ-UNI-194 redaction to a scheduled report payload.

    Pipeline per WQ-UNI-222 §7:
      1. Generate raw report content from event-log aggregation.
      2. Run RedactionLayer.redact_payload() — all PII/PHI/SECRET fields
         are hashed or dropped per classification registry.
      3. Compute correlation_hash for the original (pre-redaction) payload.
      4. Attach redaction_metadata block to the report.

    This class is stateless — all methods are static.
    """

    @staticmethod
    def redact_report(
        report_payload: Dict[str, Any],
        *,
        salt: str | None = None,
    ) -> Tuple[Dict[str, Any], RedactionMetadataBase]:
        """
        Redact a report payload and return (redacted_payload, redaction_metadata).

        Parameters
        ----------
        report_payload:
            The raw (unredacted) report payload dict.
        salt:
            Optional hash salt. Uses env/default if not provided.

        Returns
        -------
        Tuple[Dict[str, Any], RedactionMetadataBase]
            The redacted payload suitable for delivery and the redaction
            metadata block to attach to the report.
        """
        result: RedactionResult = RedactionLayer.redact_payload(
            report_payload,
            salt=salt,
            skip_unclassified=True,  # Allow unknown fields rather than fail-closed
        )

        metadata = RedactionMetadataBase(
            correlation_hash=result.correlation_hash,
            hashed_count=result.hashed_count,
            dropped_count=result.dropped_count,
            retained_count=result.retained_count,
        )

        return result.redacted_payload, metadata
