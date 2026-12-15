"""Witness event emission for L1 Substrate Integrity Gate.

Follows same pattern as prism_connector._emit_prism_report_generated:
appends JSONL to runtime_state/witness_events.jsonl, never raises.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.protocols.runtime.substrate.schema import IntegrityReport

_WITNESS_LOG = logging.getLogger("runtime.substrate.witness")

_WITNESS_EVENTS_PATH: Path = (
    Path(__file__).resolve().parents[3] / "runtime_state" / "witness_events.jsonl"
)


def emit_substrate_integrity_event(report: IntegrityReport) -> str | None:
    """Append a substrate_integrity.v1 Witness event to witness_events.jsonl.

    Returns the event_id if emission succeeded, None on failure.
    Never raises — a write failure is logged but must not block the caller.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    event = {
        "event_id": event_id,
        "event_type": "substrate_integrity.v1",
        "verdict": report.verdict.value,
        "blocked_at": report.blocked_at,
        "manifest": {
            "source_channel": report.manifest.source_channel,
            "source_id": report.manifest.source_id,
            "checksum_sha256": report.manifest.checksum_sha256,
        },
        "evaluated_at": report.evaluated_at,
        "emitted_at": now,
        "schema_version": "substrate_integrity.v1",
        "emitted_by": "runtime.substrate.witness",
    }
    try:
        _WITNESS_EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_WITNESS_EVENTS_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event_id
    except Exception as exc:
        _WITNESS_LOG.error(
            "[substrate-integrity] witness log write failed (%s)", exc,
        )
        return None
