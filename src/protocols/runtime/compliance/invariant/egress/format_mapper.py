"""
Format Mapper — WQ-UNI-202
=========================
Governed artifact — do not modify without architectural review.

Transforms EgressEvent into sink-specific wire formats (CEF, OCSF, JSON).
WQ-UNI-191 signature fields are preserved verbatim in all formats.
"""

from __future__ import annotations

import json
from typing import Any

from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    OutputFormat,
)


# ---------------------------------------------------------------------------
# CEF (Common Event Format) — Splunk HEC
# ---------------------------------------------------------------------------

# CEF format: Version|MIN|Device Vendor|Device Product|Device Version|Signature ID|Name|Severity|Extensions
# We emit a simplified CEF suitable for Splunk HEC raw endpoint.


def _format_cef_timestamp(iso_timestamp: str) -> str:
    """
    Convert ISO8601 timestamp to CEF-compatible format.

    CEF uses: "Month DD HH:MM:SS" or epoch.
    We use epoch millis for unambiguous parsing.
    """
    from datetime import datetime, timezone

    try:
        dt = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
        return str(int(dt.timestamp()))
    except (ValueError, OSError):
        return iso_timestamp


def _event_to_cef(event: EgressEvent) -> dict[str, Any]:
    """
    Transform EgressEvent to CEF wire format for Splunk HEC.

    CEF field mapping:
      - Device Vendor: "InnerLight"
      - Device Product: "OBEXGATE"
      - Device Version: "1.0"
      - Signature ID: event.event_id
      - Name: event.event_type
      - Severity: map to 0-10 (we use 5 as default; override in extensions)
      - Extensions: key-value pairs including all payload fields

    The WQ-UNI-191 signature envelope (entry_signature, public_key, prev_hash)
    is carried in extensions so receivers can verify the chain.
    """
    severity_map = {
        "critical": 10,
        "high": 8,
        "medium": 5,
        "low": 3,
        "info": 1,
    }
    payload_severity = event.payload.get("severity", "medium").lower()
    severity = severity_map.get(payload_severity, 5)

    extensions: dict[str, Any] = {}
    # Payload fields
    for key, value in event.payload.items():
        extensions[key] = value
    # WQ-UNI-191 signature envelope
    extensions["sig"] = event.entry_signature
    extensions["pk"] = event.public_key
    extensions["ph"] = event.prev_hash
    # Additional metadata
    extensions["trace_id"] = event.trace_id
    extensions["egress_fmt"] = event.egress_format.value

    # Build CEF string: "CEF:Version|Device Vendor|Product|Version|SigID|Name|Severity|ExtensionKey=Value..."
    # We emit as a dict with structured fields for HEC compatibility
    return {
        "event": event.event_type,
        "severity": severity,
        "signature_id": event.event_id,
        "timestamp": _format_cef_timestamp(event.timestamp),
        "extensions": extensions,
        # WQ-UNI-191 signature preserved verbatim
        "entry_signature": event.entry_signature,
        "public_key": event.public_key,
        "prev_hash": event.prev_hash,
        # Raw payload for receivers that want it
        "raw_payload": event.payload,
    }


# ---------------------------------------------------------------------------
# OCSF (Open Cybersecurity Schema Framework)
# ---------------------------------------------------------------------------

# OCSF schema: category, class, activity, metadata, data
# We emit a simplified OCSF event record.


def _event_to_ocsf(event: EgressEvent) -> dict[str, Any]:
    """
    Transform EgressEvent to OCSF wire format.

    OCSF fields:
      - metadata: OCSF metadata including product info and version
      - data: The event data including event_id, timestamp, event_type
      - category_uid: Derived from event type category
      - class_uid: Derived from event type
      - activity_id: The specific activity (1=Create, 2=Read, etc. — we use 1)

    The WQ-UNI-191 signature envelope is included in metadata for integrity.
    """
    metadata = {
        "product": {"name": "InnerLight OBEXGATE", "version": "1.0"},
        "version": "1.0",
        "signature": event.entry_signature,
        "public_key": event.public_key,
        "chain_link": event.prev_hash,
    }
    data = {
        "event_id": event.event_id,
        "trace_id": event.trace_id,
        "timestamp": event.timestamp,
        "event_type": event.event_type,
        "raw_payload": event.payload,
        "egress_format": event.egress_format.value,
    }

    return {
        "metadata": metadata,
        "data": data,
        "category_uid": _ocsf_category(event.event_type),
        "class_uid": _ocsf_class(event.event_type),
        "activity_id": 1,  # Create / Emit
    }


def _ocsf_category(event_type: str) -> int:
    """Map event_type to OCSF category_uid."""
    # OCSF category: 1=Foundation, 2=Access, 3=Web, 4=Network, etc.
    # We simplify to category 1 (Foundation events) for governance events.
    return 1


def _ocsf_class(event_type: str) -> int:
    """
    Map event_type string to OCSF class_uid.

    OCSF uses integer class IDs. We map our event_type strings to
    a governance-specific class space (1000-1999).
    """
    # Simple hash to get a consistent class_uid in range 1000-1999
    return 1000 + (hash(event_type) % 1000)


# ---------------------------------------------------------------------------
# JSON — Datadog, SentinelOne, Elastic
# ---------------------------------------------------------------------------

def _event_to_json(event: EgressEvent) -> dict[str, Any]:
    """
    Transform EgressEvent to generic JSON wire format.

    This is the native format for:
      - Datadog Logs API
      - SentinelOne log ingestion
      - Elastic Elasticsearch bulk API

    The WQ-UNI-191 signature envelope is included verbatim so receivers
    can verify the Ed25519 signature and chain linkage.
    """
    return {
        "event_id": event.event_id,
        "trace_id": event.trace_id,
        "timestamp": event.timestamp,
        "event_type": event.event_type,
        "payload": event.payload,
        # WQ-UNI-191 signature preservation — verbatim in transit
        "entry_signature": event.entry_signature,
        "public_key": event.public_key,
        "prev_hash": event.prev_hash,
        "egress_format": event.egress_format.value,
    }


# ---------------------------------------------------------------------------
# FormatMapper
# ---------------------------------------------------------------------------

class FormatMapper:
    """
    Applies sink-specific format transformation.

    Transformations are one-way from internal EgressEvent to the wire format.
    The WQ-UNI-191 signature fields (entry_signature, public_key, prev_hash)
    are included verbatim in all formats so receivers can verify chain integrity.

    Usage:
        mapper = FormatMapper()
        wire_event = mapper.map(event, OutputFormat.CEF)
        wire_event = mapper.map(event, OutputFormat.JSON)
    """

    @staticmethod
    def map(event: EgressEvent, target_format: OutputFormat) -> dict[str, Any]:
        """
        Transform an EgressEvent to the target wire format.

        Parameters
        ----------
        event:
            The egress event to transform.
        target_format:
            The desired output format.

        Returns
        -------
        dict[str, Any]
            The wire-format representation of the event.

        Raises
        ------
        ValueError
            If target_format is not supported.
        """
        if target_format == OutputFormat.CEF:
            return _event_to_cef(event)
        elif target_format == OutputFormat.OCSF:
            return _event_to_ocsf(event)
        elif target_format == OutputFormat.JSON:
            return _event_to_json(event)
        else:
            raise ValueError(f"Unsupported output format: {target_format}")

    @staticmethod
    def to_wire_json(event: EgressEvent, target_format: OutputFormat) -> str:
        """
        Serialize an EgressEvent to a JSON string in the target format.

        This is what gets sent over the wire to the sink.
        """
        return json.dumps(FormatMapper.map(event, target_format), ensure_ascii=False)
