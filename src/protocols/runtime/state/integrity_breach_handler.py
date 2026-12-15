"""
WQ-UNI-191 — Integrity Breach Handler
======================================
Fail-closed behavior when event log integrity is compromised.

Per WQ-UNI-191 §7.3:
  1. Immediate: Stop accepting new writes to the event log
  2. Emit: Create an EVENT_LOG_INTEGRITY_BREACH event to fallback path
  3. Alert: Notify governance plane of integrity breach
  4. Block: All operations requiring event log access are rejected
  5. Preserve: Do not attempt automatic repair; preserve evidence

Authority: team/handoff_packets/2026-04-15_wq_uni_191_architect_handoff.md
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Event type constant for breach events
EVENT_LOG_INTEGRITY_BREACH = "event_log_integrity_breach"


@dataclass(frozen=True)
class IntegrityBreachRecord:
    """
    Immutable record of an integrity breach event.

    Attributes:
        breach_id:       Unique identifier for this breach.
        detected_at:     ISO8601 timestamp of breach detection.
        failed_sequences: List of sequence numbers where verification failed.
        failure_details: Mapping of sequence number to list of failure reasons.
        entries_verified: Total entries verified at time of detection.
        breach_type:     Classification of the breach detected.
    """

    breach_id: str
    detected_at: str
    failed_sequences: List[int]
    failure_details: Dict[int, List[str]]
    entries_verified: int
    breach_type: str  # "insertion" | "deletion" | "modification" | "signature_failure" | "chain_break"


class EventLogIntegrityError(Exception):
    """
    Raised when cryptographic verification of the event log fails.

    Per WQ-UNI-191 §7.1:
      This is a FATAL error indicating potential tampering or corruption.
      The system MUST enter fail-closed state until investigation completes.

    Attributes:
        failed_sequences: List of sequence numbers where verification failed.
        failure_details:  Mapping of sequence number to list of failure reasons.
        breach_type:      The type of breach detected.
    """

    def __init__(
        self,
        message: str,
        failed_sequences: List[int],
        failure_details: Dict[int, List[str]],
        breach_type: str = "chain_break",
    ) -> None:
        super().__init__(message)
        self.failed_sequences = failed_sequences
        self.failure_details = failure_details
        self.breach_type = breach_type


class IntegrityBreachHandler:
    """
    Manages fail-closed state when an event log integrity breach is detected.

    Thread-safe singleton. Once breached, the handler blocks all write operations
    until explicitly reset by a Runtime Truth Keeper investigation.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._breached: bool = False
        self._breach_record: Optional[IntegrityBreachRecord] = None
        self._emit_fn: Optional[callable] = None  # (event_name, fields) -> None

    def set_emit_fn(self, emit_fn: callable) -> None:
        """Inject an emission callable for breach events."""
        self._emit_fn = emit_fn

    def set_breached(
        self,
        breach_id: str,
        failed_sequences: List[int],
        failure_details: Dict[int, List[str]],
        entries_verified: int,
        breach_type: str,
    ) -> None:
        """
        Enter fail-closed state — called when verification detects a breach.

        Once breached:
          - is_breached() returns True
          - all write operations are rejected
          - breach event is emitted to fallback path
        """
        with self._lock:
            if self._breached:
                # Already breached — only update if this is a new breach
                return

            self._breached = True
            self._breach_record = IntegrityBreachRecord(
                breach_id=breach_id,
                detected_at=datetime.now(tz=timezone.utc).isoformat(),
                failed_sequences=failed_sequences,
                failure_details=failure_details,
                entries_verified=entries_verified,
                breach_type=breach_type,
            )

        # Emit breach event outside the lock
        self._emit_breach_event()

        logger.error(
            "EVENT_LOG_INTEGRITY_BREACH detected: breach_id=%s type=%s "
            "failed_sequences=%s. System entering fail-closed state.",
            breach_id,
            breach_type,
            failed_sequences,
        )

    def is_breached(self) -> bool:
        """Return True if the event log is in fail-closed integrity-breach state."""
        with self._lock:
            return self._breached

    def get_breach_record(self) -> Optional[IntegrityBreachRecord]:
        """Return the breach record if the system is breached, else None."""
        with self._lock:
            return self._breach_record

    def reset(self, acknowledged_by: str) -> None:
        """
        Reset breach state after investigation is complete.

        Args:
            acknowledged_by: Role/actor acknowledging the breach resolution.

        This must only be called after Runtime Truth Keeper investigation
        confirms the breach has been resolved. Emits a breach_resolved event.
        """
        with self._lock:
            if not self._breached:
                return

            logger.warning(
                "Integrity breach state reset by %s. "
                "This should only occur after RTK investigation confirms resolution.",
                acknowledged_by,
            )
            self._breached = False
            self._breach_record = None

        # Emit resolution event
        self._emit_resolution_event(acknowledged_by)

    def _emit_breach_event(self) -> None:
        """Emit a breach event to the fallback logging path."""
        if self._emit_fn is None:
            return

        record = self._breach_record
        if record is None:
            return

        try:
            self._emit_fn(
                EVENT_LOG_INTEGRITY_BREACH,
                {
                    "breach_id": record.breach_id,
                    "detected_at": record.detected_at,
                    "failed_sequences": record.failed_sequences,
                    "failure_details": record.failure_details,
                    "entries_verified": record.entries_verified,
                    "breach_type": record.breach_type,
                },
            )
        except Exception as exc:
            logger.error("Failed to emit breach event: %s", exc)

    def _emit_resolution_event(self, acknowledged_by: str) -> None:
        """Emit a breach_resolved event after fail-closed state is lifted."""
        if self._emit_fn is None:
            return

        try:
            self._emit_fn(
                "event_log_integrity_resolved",
                {
                    "resolved_at": datetime.now(tz=timezone.utc).isoformat(),
                    "acknowledged_by": acknowledged_by,
                },
            )
        except Exception as exc:
            logger.error("Failed to emit breach resolution event: %s", exc)


# Module-level singleton
_handler: Optional[IntegrityBreachHandler] = None
_handler_lock = threading.Lock()


def get_breach_handler() -> IntegrityBreachHandler:
    """Return (or lazily create) the module-level IntegrityBreachHandler singleton."""
    global _handler
    if _handler is None:
        with _handler_lock:
            if _handler is None:
                _handler = IntegrityBreachHandler()
    return _handler


def is_integrity_breached() -> bool:
    """Return True if the event log is in fail-closed breach state."""
    return get_breach_handler().is_breached()


def raise_integrity_error(
    message: str,
    failed_sequences: List[int],
    failure_details: Dict[int, List[str]],
    breach_type: str = "chain_break",
) -> None:
    """
    Raise EventLogIntegrityError and enter fail-closed breach state.

    This combines the error raising and breach state entry in one call
    to ensure they always happen together atomically.
    """
    breach_id = f"breach-{len(failed_sequences)}-{failed_sequences[0] if failed_sequences else 0}"
    handler = get_breach_handler()
    handler.set_breached(
        breach_id=breach_id,
        failed_sequences=failed_sequences,
        failure_details=failure_details,
        entries_verified=0,  # Set by caller if known
        breach_type=breach_type,
    )
    raise EventLogIntegrityError(
        message=message,
        failed_sequences=failed_sequences,
        failure_details=failure_details,
        breach_type=breach_type,
    )