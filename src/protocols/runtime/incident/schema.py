"""
Governance incident schema — WQ-275.

Defines severity levels, escalation actions, and the immutable IncidentRecord
that flows through the incident lifecycle.

Design authority: team/handoff_packets/2026-04-12_wq275_governance_incident_classification.md
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class IncidentSeverity(str, Enum):
    """
    Closed taxonomy of governance incident severity levels.

    low      — informational; no immediate action required.
    medium   — notable deviation; async notification required.
    high     — rule violation with risk exposure; escalation required.
    critical — blocking violation; system must halt or require approval before proceeding.
    """

    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class EscalationAction(str, Enum):
    """
    Required response action for a classified incident.

    notify           — emit a notification; execution continues.
    block            — halt execution until the incident is resolved.
    require_approval — pause execution; resume only after explicit approval is recorded.
    """

    notify = "notify"
    block = "block"
    require_approval = "require_approval"


@dataclass(frozen=True)
class IncidentRecord:
    """
    Immutable record of a single governance incident.

    Fields
    ------
    incident_id      : Unique identifier for this incident (caller-assigned UUID).
    rule_id          : Identifier of the rule that was violated.
    decision_id      : Identifier of the decision context that triggered the violation.
    severity         : Classified severity level.
    escalation_action: Required response action derived from severity and rule mapping.
    detail           : Human-readable description of the violation.
    created_at       : UTC timestamp when the incident was first recorded.
    resolved_at      : UTC timestamp when the incident was resolved; None if open.
    resolution_note  : Free-text explanation of how the incident was resolved; None if open.
    """

    incident_id: str
    rule_id: str
    decision_id: str
    severity: IncidentSeverity
    escalation_action: EscalationAction
    detail: str
    created_at: datetime
    resolved_at: Optional[datetime]
    resolution_note: Optional[str]
