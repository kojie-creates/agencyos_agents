# coding: utf-8
"""
runtime/compliance/new_zealand/npb_module.py -- WQ-UNI-3080

Notifiable Privacy Breach (NPB) Compliance Surface.

Implements the Notifiable Privacy Breach scheme under Part 7 Subpart 3 of the
Privacy Act 2020 (NZ):

  - Registration of notifiable privacy breaches
  - Query of breach notification status
  - Open breaches listing
  - 72-hour Privacy Commissioner notification window enforcement
  - Affected individual notification obligations
  - Violation emission via ControlViolationWriter

Key obligations under Part 7 Subpart 3:
  - An agency must notify the Privacy Commissioner as soon as practicable
    after becoming aware of a notifiable privacy breach, but no later than
    72 hours (Privacy Act 2020, s 120).
  - The agency must also notify affected individuals if the breach is likely
    to cause serious harm (s 121).
  - A notifiable privacy breach is a breach of an IPP that has caused serious
    harm or is likely to do so (s 113).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple

# ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# NZ Regulatory Framework Enum
# ---------------------------------------------------------------------------


class NewZealandRegulatoryFramework(str, Enum):
    """
    Enumeration of New Zealand regulatory frameworks covered by this layer.

    Values:
        PRIVACY_ACT — Privacy Act 2020: IPPs + NPB scheme
        HRA         — Health Information Privacy Code (future)
    """
    PRIVACY_ACT = "PRIVACY_ACT"
    HRA = "HRA"


# ---------------------------------------------------------------------------
# NZ Failure Types
# ---------------------------------------------------------------------------

#: Tuple of all New Zealand-specific failure modes
NEW_ZEALAND_FAILURE_TYPES: tuple[str, ...] = (
    "NZ_NPB_NOTIFICATION_MISSING",
    "NZ_NPB_NOTIFICATION_LATE",
    "NZ_NPB_AFFECTED_INDIVIDUALS_NOT_NOTIFIED",
    "NZ_NPB_BREACH_NOT_REGISTERED",
)


# ---------------------------------------------------------------------------
# Valid NPB statuses
# ---------------------------------------------------------------------------

_VALID_NPB_STATUSES = frozenset({
    "assessing",
    "notification_due",
    "pc_notified",
    "individuals_notified",
    "closed",
})


# ---------------------------------------------------------------------------
# NPB Module Exceptions
# ---------------------------------------------------------------------------


class NPBComplianceError(Exception):
    """Raised when NPB compliance check fails."""
    failure_mode: str = "NZ_NPB_NOTIFICATION_MISSING"


class NPBNotificationLate(NPBComplianceError):
    """Raised when NPB notification exceeds the 72-hour Privacy Commissioner window."""
    failure_mode: str = "NZ_NPB_NOTIFICATION_LATE"


# ---------------------------------------------------------------------------
# NPB Breach Record Schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NPBBreachRecord:
    """
    Notifiable Privacy Breach (NPB) notification record.

    Per Part 7 Subpart 3 of the Privacy Act 2020 (NZ), an agency must
    notify the Privacy Commissioner as soon as practicable after becoming
    aware of a notifiable privacy breach, and no later than 72 hours.

    If the breach is likely to cause serious harm, affected individuals
    must also be notified.

    Fields:
        notification_id:                  Unique notification identifier
        entity_id:                        Agency that experienced the breach
        breach_description:               Description of the privacy breach
        data_categories_affected:         Categories of personal information affected
        affected_individuals_estimate:    Estimated number of affected individuals
        affected_individuals_notified:    Whether affected individuals have been notified
        individuals_notified_date:        ISO8601 UTC date of individual notification (if done)
        notification_date:                ISO8601 UTC date of notification to Privacy Commissioner
        pc_notification_ref:              Privacy Commissioner notification reference (if notified)
        serious_harm_likely:              Whether the breach is likely to cause serious harm
        status:                           "assessing" | "notification_due" | "pc_notified" |
                                          "individuals_notified" | "closed"
    """
    notification_id: str
    entity_id: str
    breach_description: str
    data_categories_affected: Tuple[str, ...]
    affected_individuals_estimate: int
    affected_individuals_notified: bool = False
    individuals_notified_date: str = ""
    notification_date: str = ""
    pc_notification_ref: str = ""
    serious_harm_likely: bool = True
    status: str = "assessing"

    def __post_init__(self) -> None:
        """Validate field invariants."""
        if self.status not in _VALID_NPB_STATUSES:
            raise ValueError(
                f"status must be one of {_VALID_NPB_STATUSES}, got '{self.status}'"
            )

        if self.affected_individuals_estimate < 0:
            raise ValueError(
                f"affected_individuals_estimate must be >= 0, "
                f"got {self.affected_individuals_estimate}"
            )

        if self.affected_individuals_notified and not self.individuals_notified_date:
            raise ValueError(
                "individuals_notified_date must be provided when "
                "affected_individuals_notified is True"
            )


# ---------------------------------------------------------------------------
# 72-hour Notification Window Helper
# ---------------------------------------------------------------------------


def is_within_npb_notification_window(notification_date_iso: str) -> bool:
    """
    Check whether a notification date is within the mandatory 72-hour Privacy
    Commissioner notification window from the current time.

    Per Privacy Act 2020 s 120, notification must occur as soon as practicable
    and no later than 72 hours after becoming aware of the breach.

    Args:
        notification_date_iso: ISO8601 UTC date of notification

    Returns:
        True if notification is within the 72-hour window from now.

    Raises:
        ValueError: If notification_date_iso is not a valid ISO8601 string.
    """
    try:
        notification_dt = datetime.fromisoformat(notification_date_iso)
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"notification_date must be a valid ISO8601 string, "
            f"got '{notification_date_iso}'"
        ) from exc

    if notification_dt.tzinfo is None:
        notification_dt = notification_dt.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    deadline = notification_dt + timedelta(hours=72)
    return now <= deadline


# ---------------------------------------------------------------------------
# ControlViolationWriter integration
# ---------------------------------------------------------------------------

_npb_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None  # IncidentResponseEngine singleton


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_npb_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for NPB compliance gaps."""
    if not _npb_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040c",
        rule_id="nz-npb-compliance-gap",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis=(
            "role_descriptions.md: Engineering owns NPB compliance implementation; "
            "UCL-040c fires when NZ NPB notification is missing or past the "
            "72-hour Privacy Commissioner window"
        ),
    )
    trace_id = f"nz-npb-violation-{uuid.uuid4().hex[:8]}"
    _npb_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_npb_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for NPB violations."""
    global _npb_control_writer
    _npb_control_writer = control_writer


# ---------------------------------------------------------------------------
# In-Memory Notification Store
# ---------------------------------------------------------------------------

_npb_notifications: Dict[str, NPBBreachRecord] = {}


# ---------------------------------------------------------------------------
# NPB Assessment Engine
# ---------------------------------------------------------------------------


class NPBAssessmentEngine:
    """
    Notifiable Privacy Breach assessment engine.

    Provides methods for assessing, registering, and querying NPB
    notifications under Part 7 Subpart 3 of the NZ Privacy Act 2020.

    Usage::

        engine = NPBAssessmentEngine()
        engine.register_breach(record)
        status = engine.query_breach("nz-npb-001")
        open_breaches = engine.get_open_breaches()
        compliant = engine.check_compliance("entity-001")
        within = engine.check_notification_window("nz-npb-001")
    """

    def register_breach(self, breach: NPBBreachRecord) -> None:
        """
        Register a notifiable privacy breach notification.

        Args:
            breach: Fully constructed NPBBreachRecord

        Raises:
            NPBComplianceError: If breach registration fails validation
        """
        register_npb_breach(breach)

    def query_breach(self, notification_id: str) -> Optional[NPBBreachRecord]:
        """
        Query a specific NPB notification.

        Args:
            notification_id: Unique notification identifier

        Returns:
            NPBBreachRecord if found, None otherwise.
        """
        return _npb_notifications.get(notification_id)

    def get_open_breaches(self) -> List[NPBBreachRecord]:
        """
        Get all open (assessing or notification_due) breaches.

        Returns:
            List of NPBBreachRecord with status "assessing" or "notification_due"
        """
        return get_open_npb_breaches()

    def check_notification_window(self, notification_id: str) -> bool:
        """
        Check whether a breach notification is within the 72-hour window.

        Args:
            notification_id: Unique notification identifier

        Returns:
            True if within the 72-hour window, False if late.

        Raises:
            NPBComplianceError: If notification_id is not found
        """
        return check_npb_notification_window(notification_id)

    def check_compliance(self, entity_id: str) -> bool:
        """
        Evaluate NPB compliance posture for an entity.

        Args:
            entity_id: Entity identifier

        Returns:
            True if compliant, False if violation emitted.
        """
        return check_npb_compliance(entity_id)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def register_npb_breach(
    breach: NPBBreachRecord,
) -> None:
    """
    Register a notifiable privacy breach notification.

    Stores the breach record and emits an event to the ImmutableEventLog.

    Args:
        breach: Fully constructed NPBBreachRecord

    Raises:
        NPBComplianceError: If breach registration fails validation
    """
    _npb_notifications[breach.notification_id] = breach

    _emit_npb_registration_event(breach)


def query_npb_status(notification_id: str) -> str:
    """
    Query the status of a notifiable privacy breach.

    Args:
        notification_id: Unique notification identifier

    Returns:
        Status string if found, "not_found" otherwise.
    """
    record = _npb_notifications.get(notification_id)
    if record is None:
        return "not_found"
    return record.status


def get_open_npb_breaches() -> List[NPBBreachRecord]:
    """
    Get all open (assessing or notification_due) breaches.

    Returns:
        List of NPBBreachRecord with status "assessing" or "notification_due"
    """
    open_statuses = frozenset({"assessing", "notification_due"})
    return [
        record for record in _npb_notifications.values()
        if record.status in open_statuses
    ]


def check_npb_notification_window(notification_id: str) -> bool:
    """
    Check whether a breach notification is within the 72-hour Privacy
    Commissioner notification window.

    Args:
        notification_id: Unique notification identifier

    Returns:
        True if within the 72-hour window, False if late.

    Raises:
        NPBComplianceError: If notification_id is not found
    """
    record = _npb_notifications.get(notification_id)
    if record is None:
        raise NPBComplianceError(
            f"NPB notification {notification_id} not found"
        )

    if not record.notification_date:
        raise NPBComplianceError(
            f"NPB notification {notification_id} has no notification_date set"
        )

    try:
        within_window = is_within_npb_notification_window(record.notification_date)
    except ValueError as exc:
        raise NPBComplianceError(
            f"Invalid notification_date for {notification_id}: {exc}"
        ) from exc

    detected_at = datetime.now(timezone.utc).isoformat()

    if not within_window:
        _emit_npb_violation(
            entity_id=record.entity_id,
            violation_type="NZ_NPB_NOTIFICATION_LATE",
            detected_at=detected_at,
        )
        return False

    return True


def check_npb_compliance(entity_id: str) -> bool:
    """
    Evaluate NPB compliance posture for an entity.

    Checks that all eligible privacy breaches for the entity have been
    notified and are within the 72-hour notification window. Also checks
    that affected individuals have been notified if serious harm is likely.

    Args:
        entity_id: Entity identifier

    Returns:
        True if compliant, False if violation emitted.
    """
    detected_at = datetime.now(timezone.utc).isoformat()

    # Check for any breaches related to this entity
    entity_breaches = [
        b for b in _npb_notifications.values()
        if b.entity_id == entity_id
    ]

    if not entity_breaches:
        return True

    # Check if any breach is still in "assessing" status (not yet notified)
    unassessed = [b for b in entity_breaches if b.status == "assessing"]
    if unassessed:
        _emit_npb_violation(
            entity_id=entity_id,
            violation_type="NZ_NPB_NOTIFICATION_MISSING",
            detected_at=detected_at,
        )
        return False

    # Check if any breach with serious harm likely has not notified individuals
    individuals_not_notified = [
        b for b in entity_breaches
        if b.serious_harm_likely
        and not b.affected_individuals_notified
        and b.status != "assessing"
    ]
    if individuals_not_notified:
        _emit_npb_violation(
            entity_id=entity_id,
            violation_type="NZ_NPB_AFFECTED_INDIVIDUALS_NOT_NOTIFIED",
            detected_at=detected_at,
        )
        return False

    # Check notification window for all notified breaches
    for breach in entity_breaches:
        if not breach.notification_date:
            _emit_npb_violation(
                entity_id=entity_id,
                violation_type="NZ_NPB_NOTIFICATION_MISSING",
                detected_at=detected_at,
            )
            return False

        try:
            within = is_within_npb_notification_window(breach.notification_date)
        except ValueError:
            within = False

        if not within and breach.status in ("notification_due", "pc_notified", "individuals_notified"):
            _emit_npb_violation(
                entity_id=entity_id,
                violation_type="NZ_NPB_NOTIFICATION_LATE",
                detected_at=detected_at,
            )
            return False

    return True


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_npb_registration_event(breach: NPBBreachRecord) -> str:
    """Emit nz_npb_breach_registered to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "nz_npb_breach_registered"
    payload = {
        "notification_id": breach.notification_id,
        "entity_id": breach.entity_id,
        "status": breach.status,
        "notification_date": breach.notification_date,
        "affected_individuals_estimate": breach.affected_individuals_estimate,
        "serious_harm_likely": breach.serious_harm_likely,
        "affected_individuals_notified": breach.affected_individuals_notified,
    }

    return event_log.append_event(
        trace_id="",
        turn_number=0,
        sequence=0,
        event_type=event_type,
        payload=payload,
        region="NZ",
        jurisdiction="NZ",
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
