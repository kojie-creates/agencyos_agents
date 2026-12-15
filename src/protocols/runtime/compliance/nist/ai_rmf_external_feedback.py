"""
WQ-UNI-3462 — NIST AI RMF G5.1 + G5.2 External Feedback + Redress Channel.

Implements channel + complaint registries for NIST AI Risk Management
Framework Govern G5.1 (external feedback / engagement) and G5.2 (complaint,
appeal, and contestation handling).

UCL control: UCL-NIST-G5
EVF instrument: nist-ai-rmf-external-feedback-v1
Regulatory basis: NIST AI RMF (2023), Govern G5.1 + G5.2

Architect design: team/handoffs/WQ-UNI-3462_architect_design.md
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationRecord,
        ControlViolationWriter,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover - import guard
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


UCL_CONTROL = "UCL-NIST-G5"
EVF_INSTRUMENT = "nist-ai-rmf-external-feedback-v1"
REGULATORY_BASIS = "NIST AI RMF (2023), Govern G5.1 + G5.2"


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ChannelType(str, enum.Enum):
    PUBLIC_EMAIL = "public_email"
    WEB_FORM = "web_form"
    REGULATORY_LIAISON = "regulatory_liaison"
    COMMUNITY_OMBUDSMAN = "community_ombudsman"
    IN_APP_FORM = "in_app_form"


class ComplainantType(str, enum.Enum):
    END_USER = "end_user"
    AFFECTED_INDIVIDUAL = "affected_individual"
    ADVOCACY_GROUP = "advocacy_group"
    REGULATOR = "regulator"
    ANONYMOUS = "anonymous"


class ResolutionStatus(str, enum.Enum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    REJECTED = "rejected"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class InvalidTransitionError(ValueError):
    """Raised when a complaint state transition is disallowed."""


class UnknownChannelError(KeyError):
    """Raised when a channel_id is not registered."""


class UnknownComplaintError(KeyError):
    """Raised when a complaint_id is not registered."""


class ChannelInactiveError(ValueError):
    """Raised when recording a complaint against an inactive channel."""


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FeedbackChannel:
    channel_id: str
    system_id: str
    channel_type: ChannelType
    contact_method: str
    sla_response_hours: int
    active: bool
    opened_at: datetime
    owner: str


@dataclass(frozen=True)
class Complaint:
    complaint_id: str
    channel_id: str
    system_id: str
    complainant_type: ComplainantType
    complaint_text: str
    received_at: datetime
    resolution_status: ResolutionStatus
    resolved_at: Optional[datetime]


# ---------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------


_LOCK = threading.RLock()
_CHANNELS: dict[str, FeedbackChannel] = {}
_COMPLAINTS: dict[str, Complaint] = {}


_ALLOWED_TRANSITIONS: dict[ResolutionStatus, frozenset[ResolutionStatus]] = {
    ResolutionStatus.OPEN: frozenset({ResolutionStatus.IN_REVIEW}),
    ResolutionStatus.IN_REVIEW: frozenset(
        {
            ResolutionStatus.RESOLVED,
            ResolutionStatus.ESCALATED,
            ResolutionStatus.REJECTED,
        }
    ),
    ResolutionStatus.ESCALATED: frozenset({ResolutionStatus.RESOLVED}),
    ResolutionStatus.RESOLVED: frozenset(),
    ResolutionStatus.REJECTED: frozenset(),
}


_TERMINAL_RESOLVED_STATES: frozenset[ResolutionStatus] = frozenset(
    {ResolutionStatus.RESOLVED, ResolutionStatus.REJECTED}
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _require_tz_aware(dt: datetime, field_name: str) -> None:
    if dt.tzinfo is None:
        raise ValueError(f"{field_name} must be timezone-aware (UTC)")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _has_active_channel(system_id: str) -> bool:
    for ch in _CHANNELS.values():
        if ch.system_id == system_id and ch.active:
            return True
    return False


def _emit_no_channel_violation(
    *,
    writer: "ControlViolationWriter",
    system_id: str,
    channel_id: str,
    complainant_type: ComplainantType,
    detected_at: str,
) -> None:
    if not _CONTROL_VIOLATION_AVAILABLE:  # pragma: no cover - import guard
        return
    record = ControlViolationRecord(
        control_id=UCL_CONTROL,
        rule_id="nist-rmf-g5-1-no-active-channel",
        actor_id=system_id,
        violation_type="nist_rmf_g5_1_no_feedback_channel",
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis=(
            "role_descriptions.md: Engineering §Owns — implementation; "
            "NIST AI RMF G5.1 external-feedback channel presence enforcement"
        ),
    )
    trace_id = f"nist-g5-1-{uuid.uuid4().hex[:8]}"
    writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )


def _emit_sla_breach_violation(
    *,
    writer: "ControlViolationWriter",
    complaint: Complaint,
    age_hours: float,
    sla_response_hours: int,
    detected_at: str,
) -> "ControlViolationRecord":
    record = ControlViolationRecord(
        control_id=UCL_CONTROL,
        rule_id="nist-rmf-g5-2-sla-breach",
        actor_id=complaint.system_id,
        violation_type="nist_rmf_g5_2_complaint_sla_breach",
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis=(
            "role_descriptions.md: Engineering §Owns — implementation; "
            "NIST AI RMF G5.2 complaint SLA enforcement"
        ),
    )
    trace_id = f"nist-g5-2-{uuid.uuid4().hex[:8]}"
    writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    return record


# ---------------------------------------------------------------------------
# Public APIs
# ---------------------------------------------------------------------------


def register_channel(
    *,
    system_id: str,
    channel_type: ChannelType,
    contact_method: str,
    sla_response_hours: int,
    owner: str,
    active: bool = True,
    opened_at: Optional[datetime] = None,
    channel_id: Optional[str] = None,
) -> FeedbackChannel:
    """Register a feedback channel for a system."""
    if not isinstance(channel_type, ChannelType):
        raise TypeError("channel_type must be a ChannelType")
    if not contact_method or not contact_method.strip():
        raise ValueError("contact_method must be non-empty")
    if sla_response_hours <= 0:
        raise ValueError("sla_response_hours must be > 0")
    if not owner or not owner.strip():
        raise ValueError("owner must be non-empty")
    if not system_id or not system_id.strip():
        raise ValueError("system_id must be non-empty")

    if opened_at is None:
        opened_at = _now_utc()
    else:
        _require_tz_aware(opened_at, "opened_at")

    cid = channel_id or uuid.uuid4().hex

    channel = FeedbackChannel(
        channel_id=cid,
        system_id=system_id,
        channel_type=channel_type,
        contact_method=contact_method,
        sla_response_hours=sla_response_hours,
        active=active,
        opened_at=opened_at,
        owner=owner,
    )

    with _LOCK:
        _CHANNELS[cid] = channel
    return channel


def record_complaint(
    *,
    channel_id: str,
    system_id: str,
    complainant_type: ComplainantType,
    complaint_text: str,
    received_at: Optional[datetime] = None,
    complaint_id: Optional[str] = None,
    violation_writer: Optional["ControlViolationWriter"] = None,
) -> Complaint:
    """Record a new complaint in OPEN status."""
    if not isinstance(complainant_type, ComplainantType):
        raise TypeError("complainant_type must be a ComplainantType")
    if not complaint_text or not complaint_text.strip():
        raise ValueError("complaint_text must be non-empty")
    if not system_id or not system_id.strip():
        raise ValueError("system_id must be non-empty")
    if not channel_id or not channel_id.strip():
        raise ValueError("channel_id must be non-empty")

    if received_at is None:
        received_at = _now_utc()
    else:
        _require_tz_aware(received_at, "received_at")

    pid = complaint_id or uuid.uuid4().hex

    with _LOCK:
        channel = _CHANNELS.get(channel_id)
        if channel is None:
            raise UnknownChannelError(channel_id)
        if not channel.active:
            raise ChannelInactiveError(
                f"channel {channel_id} is inactive"
            )

        has_active = _has_active_channel(system_id)

        complaint = Complaint(
            complaint_id=pid,
            channel_id=channel_id,
            system_id=system_id,
            complainant_type=complainant_type,
            complaint_text=complaint_text,
            received_at=received_at,
            resolution_status=ResolutionStatus.OPEN,
            resolved_at=None,
        )
        _COMPLAINTS[pid] = complaint

    if not has_active and violation_writer is not None:
        _emit_no_channel_violation(
            writer=violation_writer,
            system_id=system_id,
            channel_id=channel_id,
            complainant_type=complainant_type,
            detected_at=received_at.isoformat(),
        )

    return complaint


def transition_status(
    complaint_id: str,
    new_status: ResolutionStatus,
    *,
    now: Optional[datetime] = None,
) -> Complaint:
    """Transition a complaint to a new status per the state machine."""
    if not isinstance(new_status, ResolutionStatus):
        raise TypeError("new_status must be a ResolutionStatus")

    if now is None:
        now = _now_utc()
    else:
        _require_tz_aware(now, "now")

    with _LOCK:
        complaint = _COMPLAINTS.get(complaint_id)
        if complaint is None:
            raise UnknownComplaintError(complaint_id)

        allowed = _ALLOWED_TRANSITIONS[complaint.resolution_status]
        if new_status not in allowed:
            raise InvalidTransitionError(
                f"cannot transition {complaint.resolution_status.value} "
                f"-> {new_status.value}"
            )

        resolved_at = (
            now if new_status in _TERMINAL_RESOLVED_STATES else None
        )
        updated = replace(
            complaint,
            resolution_status=new_status,
            resolved_at=resolved_at,
        )
        _COMPLAINTS[complaint_id] = updated
        return updated


def list_channels(system_id: Optional[str] = None) -> list[FeedbackChannel]:
    """Return registered channels, optionally filtered by system_id."""
    with _LOCK:
        if system_id is None:
            return list(_CHANNELS.values())
        return [c for c in _CHANNELS.values() if c.system_id == system_id]


def list_complaints(system_id: Optional[str] = None) -> list[Complaint]:
    """Return registered complaints, optionally filtered by system_id."""
    with _LOCK:
        if system_id is None:
            return list(_COMPLAINTS.values())
        return [c for c in _COMPLAINTS.values() if c.system_id == system_id]


def scan_sla_breaches(
    *,
    now: Optional[datetime] = None,
    violation_writer: Optional["ControlViolationWriter"] = None,
) -> list["ControlViolationRecord"]:
    """
    Scan all OPEN complaints and emit COMPLAINT_SLA_BREACH violations for
    those past their channel SLA. Returns the list of records emitted (empty
    if ControlViolationWriter unavailable or no writer supplied).
    """
    if not _CONTROL_VIOLATION_AVAILABLE:  # pragma: no cover - import guard
        return []
    if violation_writer is None:
        return []

    if now is None:
        now = _now_utc()
    else:
        _require_tz_aware(now, "now")

    emitted: list[ControlViolationRecord] = []
    with _LOCK:
        for complaint in list(_COMPLAINTS.values()):
            if complaint.resolution_status != ResolutionStatus.OPEN:
                continue
            channel = _CHANNELS.get(complaint.channel_id)
            if channel is None:
                continue
            deadline = complaint.received_at + timedelta(
                hours=channel.sla_response_hours
            )
            if now <= deadline:
                continue
            age = now - complaint.received_at
            age_hours = age.total_seconds() / 3600.0
            record = _emit_sla_breach_violation(
                writer=violation_writer,
                complaint=complaint,
                age_hours=age_hours,
                sla_response_hours=channel.sla_response_hours,
                detected_at=now.isoformat(),
            )
            emitted.append(record)
    return emitted


def reset_registry() -> None:
    """Test-only: clear all channels and complaints."""
    with _LOCK:
        _CHANNELS.clear()
        _COMPLAINTS.clear()


__all__ = [
    "FeedbackChannel",
    "Complaint",
    "ChannelType",
    "ComplainantType",
    "ResolutionStatus",
    "InvalidTransitionError",
    "UnknownChannelError",
    "UnknownComplaintError",
    "ChannelInactiveError",
    "register_channel",
    "record_complaint",
    "transition_status",
    "list_channels",
    "list_complaints",
    "scan_sla_breaches",
    "reset_registry",
    "UCL_CONTROL",
    "EVF_INSTRUMENT",
    "REGULATORY_BASIS",
]
