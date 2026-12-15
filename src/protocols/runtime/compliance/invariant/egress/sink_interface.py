"""
Sink Interface — WQ-UNI-202
===========================
Governed artifact — do not modify without architectural review.

Pluggable sink interface contract for SIEM egress.
All SIEM adapters (Splunk HEC, Datadog, SentinelOne, Elastic) implement SinkInterface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    pass


# ---------------------------------------------------------------------------
# Output format registry
# ---------------------------------------------------------------------------


class OutputFormat(str, Enum):
    """
    Supported output format labels for the format mapping registry.

    Each sink adapter declares which formats it can consume via
    SinkInterface.supported_formats().
    """

    CEF = "cef"  # Common Event Format — Splunk
    OCSF = "ocsf"  # Open Cybersecurity Schema Framework
    JSON = "json"  # Generic JSON — Datadog, Sentinel, Elastic


# ---------------------------------------------------------------------------
# Egress event envelope
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EgressEvent:
    """
    Canonical envelope for egress emission.

    This is the form presented to each sink adapter after WQ-UNI-194
    redaction has been applied and the WQ-UNI-191 signature envelope
    is attached for transit integrity.

    The WQ-UNI-191 signature fields (entry_signature, public_key, prev_hash)
    are included verbatim in all egress formats so receivers can verify
    the chain integrity of the event without access to the ImmutableEventLog.
    """

    event_id: str
    trace_id: str
    timestamp: str
    event_type: str
    payload: dict  # post-WQ-UNI-194 redaction
    entry_signature: str  # WQ-UNI-191 Ed25519 signature (hex, 128 chars)
    public_key: str  # WQ-UNI-191 public key (hex, 64 chars)
    prev_hash: str  # WQ-UNI-191 chain link (hex, 64 chars)
    egress_format: OutputFormat = OutputFormat.JSON
    # WQ-UNI-204: data-residency binding — must be set at emit time
    region: str = ""
    jurisdiction: str = ""

    def with_format(self, fmt: OutputFormat) -> EgressEvent:
        """Return a copy of this event with a different egress format."""
        return EgressEvent(
            event_id=self.event_id,
            trace_id=self.trace_id,
            timestamp=self.timestamp,
            event_type=self.event_type,
            payload=self.payload,
            entry_signature=self.entry_signature,
            public_key=self.public_key,
            prev_hash=self.prev_hash,
            egress_format=fmt,
            region=self.region,
            jurisdiction=self.jurisdiction,
        )


# ---------------------------------------------------------------------------
# Egress result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EgressResult:
    """
    Return type for SinkInterface.push() and SinkInterface.retry().

    Attributes:
        acknowledged: True if the sink confirmed receipt. False indicates
            a transient or permanent failure; inspect failure_reason.
        sink_name: Identifier of the sink that processed this event.
        delivery_timestamp: ISO8601 UTC timestamp of confirmed delivery,
            or None if not yet confirmed.
        sink_response: Raw response body from the sink, or None.
        failure_reason: One of the typed failure reason strings, or None
            if acknowledged is True.
    """

    acknowledged: bool
    sink_name: str
    delivery_timestamp: str | None = None
    sink_response: str | None = None
    failure_reason: str | None = None

    @property
    def is_transient_failure(self) -> bool:
        """Return True if this is a transient failure that may succeed on retry."""
        return (
            not self.acknowledged
            and self.failure_reason
            in (
                "timeout",
                "transient_error",
                "rate_limited",
            )
        )

    @property
    def is_permanent_failure(self) -> bool:
        """Return True if this failure is permanent and retrying will not help."""
        return (
            not self.acknowledged
            and self.failure_reason
            in (
                "auth_failure",
                "unsupported_format",
                "invalid_payload",
                "max_retries_exceeded",
            )
        )


# ---------------------------------------------------------------------------
# Sink interface protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class SinkInterface(Protocol):
    """
    Pluggable sink interface for SIEM egress.

    All sinks implement this protocol. The EgressLayer holds a registry
    of active sinks.

    Lifecycle:
      1. configure(credential_refs) — supply runtime credentials (env var names,
         secrets manager paths). Credentials are NEVER hardcoded in the repo.
      2. push(event) — emit one EgressEvent; return EgressResult
      3. acknowledge(event_id) — check delivery confirmation for a prior push
      4. retry(event) — retry a previously failed push

    Sinks MUST implement backpressure-safe behavior: push() returns
    EgressResult(acknowledged=False) on transient failure rather than raising,
    allowing the EgressLayer to enqueue for retry.
    """

    @property
    def sink_name(self) -> str:
        """Human-readable sink identifier. e.g. 'splunk_hec', 'datadog_logs'."""

    def configure(self, credential_refs: dict[str, str]) -> None:
        """
        Supply credential references for this sink.

        credential_refs: mapping of credential role -> env var name or
            secrets manager path.
            e.g. {"hec_token": "SPLUNK_HEC_TOKEN_ENV",
                  "hec_url": "SPLUNK_HEC_URL_ENV"}
        """

    def supported_formats(self) -> tuple[OutputFormat, ...]:
        """Return the output formats this sink can consume."""

    def push(self, event: EgressEvent) -> EgressResult:
        """
        Push one egress event to the sink.

        Must be backpressure-safe: transient failures return
        EgressResult(acknowledged=False, failure_reason='transient_error')
        rather than raising. Permanent failures return
        EgressResult(acknowledged=False, failure_reason='...').

        Do NOT raise SIEMEgressUnconfirmedError here — that is the
        EgressLayer's job after all retries are exhausted.
        """

    def acknowledge(self, event_id: str) -> bool:
        """
        Check whether the sink has confirmed receipt of event_id.

        Returns True if confirmed, False otherwise.
        """

    def retry(self, event: EgressEvent) -> EgressResult:
        """
        Retry a previously failed push.

        Same semantics as push(). The EgressLayer calls this after
        push() returns a transient failure.
        """
