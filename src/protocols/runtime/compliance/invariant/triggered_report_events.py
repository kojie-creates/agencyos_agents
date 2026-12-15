"""
Triggered Report Lifecycle Event Types — WQ-UNI-223
===================================================
Governed artifact — do not modify without architectural review.

Authority: context/wq/WQ-UNI-223_structural_design.md §4.3

Four new EventType values added to the ImmutableEventLog canonical registry
for triggered report lifecycle tracking:

  report_immediately_triggered:
    Emitted when a triggered report is generated from an escalation event.
    Payload: report_id, event_id, event_class, severity, triggered_at,
             generation_duration_ms

  report_delivery_confirmed:
    Emitted when report delivery is confirmed by the transport.
    Payload: report_id, transport_id, confirm_timestamp, latency_ms

  report_delivery_failed:
    Emitted when a report delivery attempt fails.
    Payload: report_id, transport_id, attempt_number, outcome, detail

  report_delivery_unconfirmed:
    Emitted when all transport attempts for report delivery are exhausted.
    Payload: report_id, failure_type, attempts
"""

from __future__ import annotations

import enum
from typing import Optional


def _is_severity_based_tier(event_class: str) -> Optional[str]:
    """
    If event_class matches 'control_id:severity' derived format,
    return 'tier1' for 'critical', 'tier2' for 'high', else None.
    """
    if ':' not in event_class:
        return None
    parts = event_class.rsplit(':', 1)
    if len(parts) != 2:
        return None
    severity = parts[1].lower()
    if severity == 'critical':
        return 'tier1'
    if severity == 'high':
        return 'tier2'
    return None


class TriggeredReportEventType(str, enum.Enum):
    """
    EventType values for triggered report lifecycle events (WQ-UNI-223 §4.3).

    These are additive to the five alert events from WQ-UNI-201 §5.
    Classified under "action" category per the governing rule in §4.
    """

    # --- WQ-UNI-223: triggered report lifecycle events ---
    report_immediately_triggered = "report_immediately_triggered"
    report_delivery_confirmed = "report_delivery_confirmed"
    report_delivery_failed = "report_delivery_failed"
    report_delivery_unconfirmed = "report_delivery_unconfirmed"

    @classmethod
    def category(cls, event_type: str) -> str:
        """
        Return the WQ-371 category name for a given event_type string.

        All WQ-UNI-223 report lifecycle events are "action" category per
        the governing rule in §4 (governance-emission actions that do not
        fit decision/override/system_event categories).
        """
        _action = {
            cls.report_immediately_triggered.value,
            cls.report_delivery_confirmed.value,
            cls.report_delivery_failed.value,
            cls.report_delivery_unconfirmed.value,
        }
        if event_type in _action:
            return "action"
        return "unknown"


# ---------------------------------------------------------------------------
# Tier-1 and Tier-2 trigger event classes (WQ-UNI-223 §2)
# ---------------------------------------------------------------------------

#: Tier-1 trigger events — always produce an immediate triggered report.
TIER1_TRIGGERS: frozenset[str] = frozenset({
    "TIER1_VIOLATION_DETECTED",
    "ADVERSARIAL_INPUT_DETECTED",
    "AUTHORITY_BOUNDARY_VIOLATION",
    "COMMIT_BOUND_BYPASS",
    "INVARIANT_BREAK_DETECTED",
    "ALERT_DELIVERY_UNCONFIRMED",
})

#: Tier-2 trigger events — produce immediate triggered report as part of
#: escalation chain.
TIER2_TRIGGERS: frozenset[str] = frozenset({
    "ESCALATION_TIER2_TRIGGERED",
    "OPERATOR_ROLE_UNRESOLVABLE",
    "GOVERNANCE_DECISION_OVERRIDE",
})

#: All trigger events (union of Tier-1 and Tier-2).
ALL_TRIGGERS: frozenset[str] = TIER1_TRIGGERS | TIER2_TRIGGERS


def is_triggered_report_event(event_class: str) -> bool:
    """
    Return True if the given event_class should trigger an immediate report.

    Per WQ-UNI-223 §2.3 triggering rule:
      IF event.event_class IN TIER1_TRIGGERS OR event.event_class IN TIER2_TRIGGERS:
          dispatch_immediate_report(event)

    Also handles the 'control_id:severity' derived format (e.g., 'UCL-003:critical').
    """
    return event_class in ALL_TRIGGERS or _is_severity_based_tier(event_class) is not None


def is_tier1_event(event_class: str) -> bool:
    """Return True if this is a Tier-1 trigger event (CRITICAL severity)."""
    return event_class in TIER1_TRIGGERS or _is_severity_based_tier(event_class) == 'tier1'


def is_tier2_event(event_class: str) -> bool:
    """Return True if this is a Tier-2 trigger event (HIGH severity)."""
    return event_class in TIER2_TRIGGERS or _is_severity_based_tier(event_class) == 'tier2'


__all__ = [
    "TriggeredReportEventType",
    "TIER1_TRIGGERS",
    "TIER2_TRIGGERS",
    "ALL_TRIGGERS",
    "is_triggered_report_event",
    "is_tier1_event",
    "is_tier2_event",
]
