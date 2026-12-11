"""
Evidence ingester — WQ-266.

Wraps ImmutableEventLog writes; fire-and-forget (never raises to caller).
Constructor injection only — no module-level filesystem access.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.evidence.schema import ExternalEvidenceRecord, ExternalEventKind

_log = logging.getLogger(__name__)


class EvidenceIngester:
    """Ingests external events into the internal event log."""

    def __init__(self, event_log: Any) -> None:
        """
        Args:
            event_log: ImmutableEventLog instance (constructor-injected).
        """
        self._event_log = event_log

    def ingest(
        self,
        kind: ExternalEventKind,
        source: str,
        payload: dict,
        decision_id: str | None = None,
    ) -> ExternalEvidenceRecord:
        """
        Create an ExternalEvidenceRecord and write an ``external_evidence``
        event to the log.

        Log write is fire-and-forget: exceptions are caught and logged; they
        never propagate to the caller.

        Returns:
            The created ExternalEvidenceRecord.
        """
        record = ExternalEvidenceRecord(
            evidence_id=str(uuid.uuid4()),
            kind=kind,
            source=source,
            payload=payload,
            ingested_at=datetime.now(timezone.utc).isoformat(),
            decision_id=decision_id,
        )

        try:
            self._event_log.append_event(
                trace_id="external_evidence",
                turn_number=0,
                sequence=0,
                event_type="external_evidence",
                payload=record.to_dict(),
                ai_system_id="obexgate",
            )
        except Exception:
            _log.exception("EvidenceIngester: failed to write event to log")

        return record
