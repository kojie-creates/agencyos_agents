"""
Egress Filter — WQ-UNI-202
==========================
Governed artifact — do not modify without architectural review.

Applies WQ-UNI-194 data classification + redaction at the egress boundary.
Every event is filtered before format mapping. No silent format-loss.
"""

from __future__ import annotations

from typing import Any

from src.protocols.runtime.compliance.invariant.egress.sink_interface import EgressEvent
from src.protocols.runtime.compliance.invariant.redaction_layer import RedactionLayer


class EgressFilter:
    """
    Applies WQ-UNI-194 data classification + redaction at the egress layer.

    Every event presented to a sink adapter is first processed through
    EgressFilter. This is the single enforcement point for the constraint:
    "no silent format-loss — if a sink can't carry a field, the projection
    rule is explicit."

    How it works:
      1. Each sink adapter declares its supported formats via supported_formats().
      2. EgressLayer calls EgressFilter.project(event, supported_formats) before
         selecting the format mapper.
      3. EgressFilter applies WQ-UNI-194 redaction via RedactionLayer.
      4. If the sink's supported formats cannot carry a required field class,
         SIEMEGRESS_UNCONFIRMED (via EgressLayer) is raised with explicit reason.

    Dropped fields (PHI, SECRET per WQ-UNI-194):
      These are never sent to any sink. The sink never sees them.

    Hashed fields (PII_DIRECT, RAW_INPUT, RAW_OUTPUT):
      These are hashed with sha256(salt + value). Receivers can correlate
      events using the hash without seeing raw PII.

    Retained fields (AUDIT_META):
      These are sent verbatim.
    """

    def __init__(self) -> None:
        self._redaction_layer = RedactionLayer()

    def project(
        self,
        event: EgressEvent,
        supported_formats: tuple["OutputFormat", ...],
    ) -> EgressEvent:
        """
        Apply WQ-UNI-194 redaction to an egress event.

        Parameters
        ----------
        event:
            The egress event to filter.
        supported_formats:
            The formats supported by the target sink.

        Returns
        -------
        EgressEvent
            A new EgressEvent with the payload redacted per WQ-UNI-194.

        Raises
        ------
        SIEMEgressUnconfirmedError
            If the sink's supported formats cannot represent a required field.
            (Currently no such case since all formats handle all field classes
            — this is for future sinks with restricted schemas.)
        """
        from src.protocols.runtime.compliance.invariant.egress.sink_interface import OutputFormat
        from src.protocols.runtime.compliance.invariant.egress.exceptions import (
            SIEMEgressUnconfirmedError,
            EGRESS_REASON_UNSUPPORTED_FORMAT,
        )

        # Apply WQ-UNI-194 redaction to the payload
        redacted_payload, correlation_hash = RedactionLayer.classify_and_redact(
            event.payload
        )

        # Check for format compatibility — each format can carry all field classes
        # so this is a no-op for current sinks. Future sinks with restricted
        # schemas would return a compatibility matrix here.
        self._check_format_compatibility(event.payload, supported_formats)

        # Return a new EgressEvent with redacted payload
        return EgressEvent(
            event_id=event.event_id,
            trace_id=event.trace_id,
            timestamp=event.timestamp,
            event_type=event.event_type,
            payload=redacted_payload,
            entry_signature=event.entry_signature,
            public_key=event.public_key,
            prev_hash=event.prev_hash,
            egress_format=event.egress_format,
        )

    def _check_format_compatibility(
        self,
        payload: dict[str, Any],
        supported_formats: tuple["OutputFormat", ...],
    ) -> None:
        """
        Check whether the sink's supported formats can carry all field classes.

        Currently all defined formats (CEF, OCSF, JSON) can carry all field
        classes, so this is a pass-through. This method exists for future
        sinks with restricted schemas (e.g., a sink that cannot carry free-text
        fields would reject RAW_INPUT).
        """
        # Current sinks: no restrictions
        pass
