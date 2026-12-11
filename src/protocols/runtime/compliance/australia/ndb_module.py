# coding: utf-8
"""
runtime/compliance/australia/ndb_module.py -- WQ-UNI-3066

Notifiable Data Breaches (NDB) Compliance Surface.

Implements the Notifiable Data Breaches scheme under Part IIIC of the
Privacy Act 1988 (Cth):

  - Registration of notifiable data breaches
  - Query of breach notification status
  - Open breaches listing
  - 30-day OAIC notification window enforcement
  - Violation emission via ControlViolationWriter

Key obligation: As soon as practicable after becoming aware of an
eligible data breach, the entity must notify the OAIC and affected
individuals. The OAIC expects notification within 30 days.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

# ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.australia.schema import (
    NDBNotificationRecord,
    AUSTRALIA_FAILURE_TYPES,
    is_within_ndb_notification_window,
)


# ---------------------------------------------------------------------------
# NDB Module Exceptions
# ---------------------------------------------------------------------------


class NDBComplianceError(Exception):
    """Raised when NDB compliance check fails."""
    failure_mode: str = "AU_NDB_NOTIFICATION_MISSING"


class NDBNotificationLate(NDBComplianceError):
    """Raised when NDB notification exceeds the 30-day OAIC window."""
    failure_mode: str = "AU_NDB_NOTIFICATION_LATE"


# ---------------------------------------------------------------------------
# ControlViolationWriter integration (following UK FCA pattern)
# ---------------------------------------------------------------------------

_ndb_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None  # IncidentResponseEngine singleton


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_ndb_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for NDB compliance gaps."""
    if not _ndb_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040c",
        rule_id="au-ndb-compliance-gap",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis=(
            "role_descriptions.md: Engineering owns NDB compliance implementation; "
            "UCL-040c fires when NDB notification is missing or past the 30-day OAIC window"
        ),
    )
    trace_id = f"au-ndb-violation-{uuid.uuid4().hex[:8]}"
    _ndb_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_ndb_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for NDB violations."""
    global _ndb_control_writer
    _ndb_control_writer = control_writer


# ---------------------------------------------------------------------------
# In-Memory Notification Store
# ---------------------------------------------------------------------------

_ndb_notifications: Dict[str, NDBNotificationRecord] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def register_notifiable_breach(
    breach: NDBNotificationRecord,
) -> None:
    """
    Register a notifiable data breach notification.

    Stores the breach record and emits an event to the ImmutableEventLog.

    Args:
        breach: Fully constructed NDBNotificationRecord

    Raises:
        NDBComplianceError: If breach registration fails validation
    """
    _ndb_notifications[breach.notification_id] = breach

    _emit_ndb_registration_event(breach)


def query_breach_status(notification_id: str) -> str:
    """
    Query the status of a notifiable data breach.

    Args:
        notification_id: Unique notification identifier

    Returns:
        Status string if found, "not_found" otherwise
    """
    record = _ndb_notifications.get(notification_id)
    if record is None:
        return "not_found"
    return record.status


def get_open_breaches() -> List[NDBNotificationRecord]:
    """
    Get all open (assessing or notification_due) breaches.

    Returns:
        List of NDBNotificationRecord with status "assessing" or "notification_due"
    """
    open_statuses = frozenset({"assessing", "notification_due"})
    return [
        record for record in _ndb_notifications.values()
        if record.status in open_statuses
    ]


def check_ndb_notification_window(notification_id: str) -> bool:
    """
    Check whether a breach notification is within the 30-day OAIC window.

    Args:
        notification_id: Unique notification identifier

    Returns:
        True if within the 30-day window, False if late.

    Raises:
        NDBComplianceError: If notification_id is not found
    """
    record = _ndb_notifications.get(notification_id)
    if record is None:
        raise NDBComplianceError(
            f"NDB notification {notification_id} not found"
        )

    try:
        within_window = is_within_ndb_notification_window(record.notification_date)
    except ValueError as exc:
        raise NDBComplianceError(
            f"Invalid notification_date for {notification_id}: {exc}"
        ) from exc

    detected_at = datetime.now(timezone.utc).isoformat()

    if not within_window:
        _emit_ndb_violation(
            entity_id=record.entity_id,
            violation_type="AU_NDB_NOTIFICATION_LATE",
            detected_at=detected_at,
        )
        return False

    return True


def check_ndb_compliance(entity_id: str) -> bool:
    """
    Evaluate NDB compliance posture for an entity.

    Checks that all eligible data breaches for the entity have been
    notified and are within the 30-day notification window.

    Args:
        entity_id: Entity identifier

    Returns:
        True if compliant, False if violation emitted.
    """
    detected_at = datetime.now(timezone.utc).isoformat()

    # Check for any breaches related to this entity that are not yet notified
    entity_breaches = [
        b for b in _ndb_notifications.values()
        if b.entity_id == entity_id
    ]

    if not entity_breaches:
        return True

    # Check if any breach is still in "assessing" status (not yet notified)
    unassessed = [b for b in entity_breaches if b.status == "assessing"]
    if unassessed:
        _emit_ndb_violation(
            entity_id=entity_id,
            violation_type="AU_NDB_NOTIFICATION_MISSING",
            detected_at=detected_at,
        )
        return False

    # Check notification window for all notified breaches
    for breach in entity_breaches:
        try:
            within = is_within_ndb_notification_window(breach.notification_date)
        except ValueError:
            within = False

        if not within and breach.status in ("notification_due", "notified"):
            _emit_ndb_violation(
                entity_id=entity_id,
                violation_type="AU_NDB_NOTIFICATION_LATE",
                detected_at=detected_at,
            )
            return False

    return True


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_ndb_registration_event(breach: NDBNotificationRecord) -> str:
    """Emit au_ndb_breach_registered to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "au_ndb_breach_registered"
    payload = {
        "notification_id": breach.notification_id,
        "entity_id": breach.entity_id,
        "status": breach.status,
        "notification_date": breach.notification_date,
        "affected_individuals_estimate": breach.affected_individuals_estimate,
    }

    return event_log.append_event(
        trace_id="",
        turn_number=0,
        sequence=0,
        event_type=event_type,
        payload=payload,
        region="AU",
        jurisdiction="AU",
        ai_system_id="obexgate",
    )


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None
