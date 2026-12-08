"""
SIEM Egress Exceptions — WQ-UNI-202
===================================
Governed artifact — do not modify without architectural review.

Typed failure definitions for SIEM egress.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------------
# Typed failure reasons
# ---------------------------------------------------------------------------

#: Transient — retry may succeed
EGRESS_REASON_TIMEOUT = "timeout"
EGRESS_REASON_TRANSIENT_ERROR = "transient_error"
EGRESS_REASON_RATE_LIMITED = "rate_limited"

#: Permanent — retry will not help
EGRESS_REASON_AUTH_FAILURE = "auth_failure"
EGRESS_REASON_UNSUPPORTED_FORMAT = "unsupported_format"
EGRESS_REASON_INVALID_PAYLOAD = "invalid_payload"
EGRESS_REASON_MAX_RETRIES_EXCEEDED = "max_retries_exceeded"

# WQ-UNI-204: Jurisdiction boundary enforcement
EGRESS_REASON_JURISDICTION_BOUNDARY = "jurisdiction_boundary_violation"


# ---------------------------------------------------------------------------
# SIEM_EGRESS_UNCONFIRMED failure
# ---------------------------------------------------------------------------


class SIEMEgressUnconfirmedError(Exception):
    """
    Raised when a SIEM sink cannot confirm receipt of an event after
    all retry attempts are exhausted.

    This is a typed failure per WQ-UNI-202 success criterion 6.

    Attributes:
        event_id:        The event that could not be confirmed
        sink_name:       The sink that failed
        reason:          One of the EGRESS_REASON_* constants
        attempted_formats: The formats attempted
        last_result:      The last EgressResult from the sink

    Handling: Written to the ImmutableEventLog as a siem_egress_failure event
    (event_type: siem_egress_failure). The canonical governance event
    (event_id) is NOT lost — it remains in the log. Egress failure does
    NOT roll back the canonical log.

    This error is never silently swallowed.
    """

    def __init__(
        self,
        event_id: str,
        sink_name: str,
        reason: str,
        attempted_formats: tuple[str, ...],
        last_result: Optional["EgressResult"] = None,
        region: str = "",
        jurisdiction: str = "",
    ) -> None:
        self.event_id = event_id
        self.sink_name = sink_name
        self.reason = reason
        self.attempted_formats = attempted_formats
        self.last_result = last_result
        # WQ-UNI-204: data-residency binding on egress failures
        self.region = region
        self.jurisdiction = jurisdiction
        super().__init__(
            f"SIEM_EGRESS_UNCONFIRMED: event_id={event_id} "
            f"sink={sink_name} reason={reason}"
        )

    def to_payload(self) -> dict:
        """
        Convert to a dict suitable for writing to ImmutableEventLog
        as a siem_egress_failure event payload.
        """
        return {
            "event_id": self.event_id,
            "sink_name": self.sink_name,
            "reason": self.reason,
            "attempted_formats": list(self.attempted_formats),
            "sink_response": (
                self.last_result.sink_response
                if self.last_result and self.last_result.sink_response
                else None
            ),
            "failure_type": "siem_egress_failure",
            # WQ-UNI-204
            "region": self.region,
            "jurisdiction": self.jurisdiction,
        }
