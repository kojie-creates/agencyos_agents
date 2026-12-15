"""
External evidence schema — WQ-266.

Frozen dataclasses for normalising external system events into the
internal event schema.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Any


class ExternalEventKind(str, Enum):
    model_output = "model_output"
    human_override = "human_override"
    system_log = "system_log"


@dataclass(frozen=True)
class ExternalEvidenceRecord:
    """Normalised representation of a single ingested external event (legacy schema)."""

    evidence_id: str        # UUID4 string
    kind: ExternalEventKind
    source: str
    payload: dict
    ingested_at: str        # ISO8601 UTC
    decision_id: str | None
    # WQ-323: artifact schema version for migration routing.
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "evidence_id": self.evidence_id,
            "kind": self.kind.value,
            "source": self.source,
            "payload": self.payload,
            "ingested_at": self.ingested_at,
            "decision_id": self.decision_id,
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# Architect-ratified schema (WQ-266 v2) — NormalizedEvent
# ---------------------------------------------------------------------------

NORMALIZATION_VERSION = "1.0"


@dataclass(frozen=True)
class NormalizedEvent:
    """
    Canonical storage model for ingested external events.

    Matches the Architect structural design:
      event_id            — UUID4 string
      source              — origin system identifier
      event_type          — categorized event class
      occurred_at         — ISO-8601 datetime (from caller)
      received_at         — system timestamp at ingestion (UTC)
      payload             — raw event data dict (preserved for audit)
      correlation_id      — optional link to existing decision trace
      submitted_by        — optional actor identity
      normalization_version — schema version string
    """

    event_id: str
    source: str
    event_type: str
    occurred_at: str
    received_at: str
    payload: dict
    correlation_id: str | None
    submitted_by: str | None
    normalization_version: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "event_id": self.event_id,
            "source": self.source,
            "event_type": self.event_type,
            "occurred_at": self.occurred_at,
            "received_at": self.received_at,
            "payload": self.payload,
            "correlation_id": self.correlation_id,
            "submitted_by": self.submitted_by,
            "normalization_version": self.normalization_version,
        }
