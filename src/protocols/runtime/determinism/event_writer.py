"""
Determinism event writer — WQ-261.

Writes determinism_check_passed or determinism_violation events to an injected
ImmutableEventLog. Suppresses all exceptions (same discipline as hook_dispatcher.py).

WQ-UNI-185: Uses @must_emit decorator for marking emission surfaces.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from src.protocols.runtime.compliance.audit_markers import must_emit

if TYPE_CHECKING:
    from ..state.immutable_event_log import ImmutableEventLog

logger = logging.getLogger(__name__)

_TRACE_ID_DETERMINISM = "determinism"
_TURN_NUMBER_DEFAULT = 0
_SEQUENCE_DEFAULT = 0


class DeterminismEventWriter:
    """
    Writes determinism audit events to an ImmutableEventLog.

    Receives the event log via constructor injection. Never constructs one itself.
    All exceptions are caught internally and logged via logging.warning; never re-raised.
    """

    def __init__(self, event_log: "ImmutableEventLog") -> None:
        self._event_log = event_log

    @must_emit("determinism_check_passed")
    def write_check_passed(
        self,
        *,
        step_id: str,
        input_hash: str,
        run_id: str,
        output_hash: str,
    ) -> None:
        """
        Write a determinism_check_passed event.

        Payload fields: step_id, input_hash, run_id, output_hash, checked_at
        """
        try:
            payload = {
                "step_id": step_id,
                "input_hash": input_hash,
                "run_id": run_id,
                "output_hash": output_hash,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
            self._event_log.append_event(
                trace_id=_TRACE_ID_DETERMINISM,
                turn_number=_TURN_NUMBER_DEFAULT,
                sequence=_SEQUENCE_DEFAULT,
                event_type="determinism_check_passed",
                payload=payload,
                region="global",
                jurisdiction="internal",
                ai_system_id="obexgate",
            )
        except Exception as exc:
            logger.warning("DeterminismEventWriter.write_check_passed failed: %s", exc)

    @must_emit("determinism_violation")
    def write_violation(
        self,
        *,
        step_id: str,
        input_hash: str,
        run_ids: list[str],
        observed_output_hashes: list[str],
    ) -> None:
        """
        Write a determinism_violation event.

        Payload fields: step_id, input_hash, run_ids, observed_output_hashes, detected_at
        """
        try:
            payload = {
                "step_id": step_id,
                "input_hash": input_hash,
                "run_ids": list(run_ids),
                "observed_output_hashes": list(observed_output_hashes),
                "detected_at": datetime.now(timezone.utc).isoformat(),
            }
            self._event_log.append_event(
                trace_id=_TRACE_ID_DETERMINISM,
                turn_number=_TURN_NUMBER_DEFAULT,
                sequence=_SEQUENCE_DEFAULT,
                event_type="determinism_violation",
                payload=payload,
                region="global",
                jurisdiction="internal",
                ai_system_id="obexgate",
            )
        except Exception as exc:
            logger.warning("DeterminismEventWriter.write_violation failed: %s", exc)
