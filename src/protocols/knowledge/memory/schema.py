"""
memory_core.schema — context event envelope validator.

The raw event envelope extends the context memory_event schema with
routing and sequencing fields required for durable partitioned storage.

Envelope schema (all fields required):
    event_id:   str  — UUID4 identifier for this record
    session_id: str  — session this event belongs to
    user_id:    str  — user this event belongs to
    payload:    dict — context memory_event (what/when/why/who/where/how)

The sequence and byte_offset fields are assigned by the writer at append
time and are NOT part of the inbound envelope.

Validation raises ValueError with a descriptive message on any violation.
It never silently coerces, repairs, or drops fields.
"""

from __future__ import annotations

from typing import Any

# context memory_event required fields (from memory_event_schema.md).
_PAYLOAD_REQUIRED: tuple[str, ...] = ("what", "when", "why", "who", "where", "how")

# Raw envelope required fields (assigned by caller before append).
_ENVELOPE_REQUIRED: tuple[str, ...] = ("event_id", "session_id", "user_id", "payload")


def validate_envelope(envelope: Any) -> dict[str, Any]:
    """
    Validate a raw event envelope before write.

    Args:
        envelope: The envelope dict to validate.

    Returns:
        The validated envelope dict (unchanged).

    Raises:
        TypeError:  If envelope is not a dict.
        ValueError: If any required field is missing or malformed.
    """
    if not isinstance(envelope, dict):
        raise TypeError(f"event envelope must be a dict, got {type(envelope).__name__}")

    # Check top-level envelope fields.
    missing_envelope = [f for f in _ENVELOPE_REQUIRED if f not in envelope]
    if missing_envelope:
        raise ValueError(
            f"event envelope is missing required fields: {missing_envelope}"
        )

    # Validate field types.
    for field in ("event_id", "session_id", "user_id"):
        if not isinstance(envelope[field], str) or not envelope[field].strip():
            raise ValueError(
                f"event envelope field '{field}' must be a non-empty string"
            )

    # Validate payload type.
    payload = envelope["payload"]
    if not isinstance(payload, dict):
        raise TypeError(
            f"event envelope 'payload' must be a dict, got {type(payload).__name__}"
        )

    # Check payload (memory_event) required fields.
    missing_payload = [f for f in _PAYLOAD_REQUIRED if f not in payload]
    if missing_payload:
        raise ValueError(
            f"event envelope payload is missing required memory_event fields: {missing_payload}"
        )

    # 'who' must be a list.
    if not isinstance(payload["who"], list):
        raise ValueError("event envelope payload field 'who' must be a list")

    # String fields in payload must be non-empty strings.
    for field in ("what", "when", "why", "where", "how"):
        if not isinstance(payload[field], str) or not payload[field].strip():
            raise ValueError(
                f"event envelope payload field '{field}' must be a non-empty string"
            )

    return envelope
