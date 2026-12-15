"""
WQ-SEC-006: Ceremony audit trail writing.

Writes ceremony events to the ImmutableEventLog with source="arbiter_ceremony".
Does NOT modify ImmutableEventLog — imports and calls append_event() only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.protocols.runtime.ceremony.types import CeremonyRecord

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def write_ceremony_audit(
    record: CeremonyRecord,
    event_log: "ImmutableEventLog",
    *,
    region: str = "GLOBAL",
    jurisdiction: str = "GLOBAL",
    ai_system_id: str = "obexgate-arbiter",
) -> str:
    """Write a ceremony audit event to the immutable event log.

    Constructs a payload with all ceremony record fields and appends it
    via ``event_log.append_event()``.  The event_type is the free-form
    string ``"arbiter_ceremony_event"`` (backwards-compatible with the
    EventType enum which accepts unregistered strings).

    Args:
        record: The CeremonyRecord produced by a ceremony trigger.
        event_log: An ImmutableEventLog instance (imported, not modified).
        region: Data-residency region (default "GLOBAL").
        jurisdiction: Jurisdiction label (default "GLOBAL").
        ai_system_id: AI system identifier for Art. 12 traceability.

    Returns:
        The ``event_id`` assigned by the event log.
    """
    payload = {
        "source": "arbiter_ceremony",
        "ceremony_id": record.ceremony_id,
        "trigger": record.trigger.value,
        "topology": record.topology.value,
        "m": record.m,
        "n": record.n,
        "key_fingerprint_pre": record.key_fingerprint_pre,
        "key_fingerprint_post": record.key_fingerprint_post,
        "shareholder_fingerprints": record.shareholder_fingerprints,
        "attestation": record.attestation,
        "timestamp": record.timestamp,
    }
    return event_log.append_event(
        trace_id=record.ceremony_id,
        turn_number=1,
        sequence=1,
        event_type="arbiter_ceremony_event",
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
    )
