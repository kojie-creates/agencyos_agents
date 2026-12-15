"""
Report Event Emitter — WQ-UNI-222
================================
Governed artifact — do not modify without architectural review.

Writes all three audit events to ImmutableEventLog per WQ-UNI-191:
  - report_scheduled
  - report_generated
  - report_delivered | report_delivery_failed

Authority: WQ-UNI-222 §6
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Event type constants (extends EventType registry)
# ---------------------------------------------------------------------------

_EVENT_TYPE_SCHEDULED = "report_scheduled"
_EVENT_TYPE_GENERATED = "report_generated"
_EVENT_TYPE_DELIVERED = "report_delivered"
_EVENT_TYPE_DELIVERY_FAILED = "report_delivery_failed"


def _compute_content_hash(payload: Dict[str, Any]) -> str:
    """
    Compute SHA-256 hex of a report payload dict.

    Used for the report_generated event's content_hash field which preserves
    auditability while the actual PII-redacted content is what ships in delivery.
    """
    canonical = hashlib.sha256(
        str(sorted(payload.items())).encode("utf-8")
    ).hexdigest()
    return canonical


# ---------------------------------------------------------------------------
# ReportEventEmitter
# ---------------------------------------------------------------------------

class ReportEventEmitter:
    """
    Writes scheduled-report audit events to ImmutableEventLog.

    Coordinates the three-event audit sequence per WQ-UNI-191:
      1. report_scheduled  — when the scheduler fires
      2. report_generated — after aggregation and redaction
      3. report_delivered | report_delivery_failed — after delivery attempt

    All events carry region + jurisdiction binding per WQ-UNI-204.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        trace_id: str,
        turn_number: int,
    ) -> None:
        self._event_log = event_log
        self._trace_id = trace_id
        self._turn_number = turn_number
        self._sequence: int = 0

    def _next_seq(self) -> int:
        seq = self._sequence
        self._sequence += 1
        return seq

    def emit_report_scheduled(
        self,
        *,
        report_id: str,
        org_id: str,
        region: str,
        jurisdiction: str,
        report_type: str,
        cadence_dict: Dict[str, Any],
        delivery_dict: Dict[str, Any],
        scheduled_for: str,
    ) -> str:
        """
        Emit report_scheduled event (first event in the audit sequence).

        Returns the event_id.
        """
        return self._event_log.append_event(
            trace_id=self._trace_id,
            turn_number=self._turn_number,
            sequence=self._next_seq(),
            event_type=_EVENT_TYPE_SCHEDULED,
            payload={
                "report_id": report_id,
                "org_id": org_id,
                "region": region,
                "jurisdiction": jurisdiction,
                "report_type": report_type,
                "cadence": cadence_dict,
                "delivery": delivery_dict,
                "scheduled_for": scheduled_for,
                "trace_id": self._trace_id,
                "turn_number": self._turn_number,
                "sequence": self._sequence - 1,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )

    def emit_report_generated(
        self,
        *,
        report_id: str,
        org_id: str,
        region: str,
        jurisdiction: str,
        report_type: str,
        window_start: str,
        window_end: str,
        generation_time_ms: int,
        raw_payload: Dict[str, Any],
    ) -> str:
        """
        Emit report_generated event (second event in the audit sequence).

        Uses the pre-redaction raw_payload for the content_hash to preserve
        auditability while protecting PII in delivery.

        Returns the event_id.
        """
        content_hash = _compute_content_hash(raw_payload)

        return self._event_log.append_event(
            trace_id=self._trace_id,
            turn_number=self._turn_number,
            sequence=self._next_seq(),
            event_type=_EVENT_TYPE_GENERATED,
            payload={
                "report_id": report_id,
                "org_id": org_id,
                "region": region,
                "jurisdiction": jurisdiction,
                "report_type": report_type,
                "window_start": window_start,
                "window_end": window_end,
                "generation_time_ms": generation_time_ms,
                "content_hash": content_hash,
                "trace_id": self._trace_id,
                "turn_number": self._turn_number,
                "sequence": self._sequence - 1,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )

    def emit_report_delivered(
        self,
        *,
        report_id: str,
        org_id: str,
        region: str,
        jurisdiction: str,
        report_type: str,
        delivery_mechanism: str,
        attempt_count: int,
        delivered_at: str,
        error_detail: Optional[str] = None,
        failed: bool = False,
    ) -> str:
        """
        Emit report_delivered or report_delivery_failed event (third event).

        Returns the event_id.
        """
        event_type = _EVENT_TYPE_DELIVERY_FAILED if failed else _EVENT_TYPE_DELIVERED

        return self._event_log.append_event(
            trace_id=self._trace_id,
            turn_number=self._turn_number,
            sequence=self._next_seq(),
            event_type=event_type,
            payload={
                "report_id": report_id,
                "org_id": org_id,
                "region": region,
                "jurisdiction": jurisdiction,
                "report_type": report_type,
                "delivery_mechanism": delivery_mechanism,
                "attempt_count": attempt_count,
                "delivered_at": delivered_at,
                "error_detail": error_detail,
                "trace_id": self._trace_id,
                "turn_number": self._turn_number,
                "sequence": self._sequence - 1,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )


# ---------------------------------------------------------------------------
# WQ-UNI-224: Executive Summary Event Emitter
# ---------------------------------------------------------------------------

class ExecutiveSummaryEventEmitter:
    """
    Writes executive summary audit events to ImmutableEventLog.

    Coordinates the five-event audit sequence per WQ-UNI-224 §8:
      1. executive_summary_scheduled    — when generation is scheduled
      2. executive_summary_generated     — after content is formatted
      3. executive_summary_delivered     — after successful delivery
      4. executive_summary_delivery_failed — after all retries exhausted
      5. executive_summary_render_fallback — PDF failed, HTML substituted

    All events carry region + jurisdiction binding per WQ-UNI-204.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        trace_id: str,
        turn_number: int,
    ) -> None:
        self._event_log = event_log
        self._trace_id = trace_id
        self._turn_number = turn_number
        self._sequence: int = 0

    def _next_seq(self) -> int:
        seq = self._sequence
        self._sequence += 1
        return seq

    def emit_executive_summary_scheduled(
        self,
        *,
        report_id: str,
        org_id: str,
        region: str,
        jurisdiction: str,
        mode: str,  # "piggyback" | "standalone"
        cadence_dict: Dict[str, Any],
        delivery_dict: Dict[str, Any],
        scheduled_for: str,
    ) -> str:
        """
        Emit executive_summary_scheduled event.

        Returns the event_id.
        """
        return self._event_log.append_event(
            trace_id=self._trace_id,
            turn_number=self._turn_number,
            sequence=self._next_seq(),
            event_type="executive_summary_scheduled",
            payload={
                "report_id": report_id,
                "org_id": org_id,
                "region": region,
                "jurisdiction": jurisdiction,
                "mode": mode,
                "cadence": cadence_dict,
                "delivery": delivery_dict,
                "scheduled_for": scheduled_for,
                "trace_id": self._trace_id,
                "turn_number": self._turn_number,
                "sequence": self._sequence - 1,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )

    def emit_executive_summary_generated(
        self,
        *,
        report_id: str,
        org_id: str,
        region: str,
        jurisdiction: str,
        mode: str,
        window_start: str,
        window_end: str,
        posture_score: str,
        risk_trend: str,
        top_violation_count: int,
        regulatory_coverage_percent: int,
        generation_time_ms: int,
        content_hash: str,
    ) -> str:
        """
        Emit executive_summary_generated event.

        Returns the event_id.
        """
        return self._event_log.append_event(
            trace_id=self._trace_id,
            turn_number=self._turn_number,
            sequence=self._next_seq(),
            event_type="executive_summary_generated",
            payload={
                "report_id": report_id,
                "org_id": org_id,
                "region": region,
                "jurisdiction": jurisdiction,
                "mode": mode,
                "window_start": window_start,
                "window_end": window_end,
                "posture_score": posture_score,
                "risk_trend": risk_trend,
                "top_violation_count": top_violation_count,
                "regulatory_coverage_percent": regulatory_coverage_percent,
                "generation_time_ms": generation_time_ms,
                "content_hash": content_hash,
                "trace_id": self._trace_id,
                "turn_number": self._turn_number,
                "sequence": self._sequence - 1,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )

    def emit_executive_summary_delivered(
        self,
        *,
        report_id: str,
        org_id: str,
        region: str,
        jurisdiction: str,
        delivery_mechanism: str,
        delivered_at: str,
        attempt_count: int,
        failed: bool = False,
    ) -> str:
        """
        Emit executive_summary_delivered or executive_summary_delivery_failed event.

        Returns the event_id.
        """
        event_type = (
            "executive_summary_delivery_failed"
            if failed
            else "executive_summary_delivered"
        )

        return self._event_log.append_event(
            trace_id=self._trace_id,
            turn_number=self._turn_number,
            sequence=self._next_seq(),
            event_type=event_type,
            payload={
                "report_id": report_id,
                "org_id": org_id,
                "region": region,
                "jurisdiction": jurisdiction,
                "delivery_mechanism": delivery_mechanism,
                "delivered_at": delivered_at,
                "attempt_count": attempt_count,
                "trace_id": self._trace_id,
                "turn_number": self._turn_number,
                "sequence": self._sequence - 1,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )

    def emit_executive_summary_render_fallback(
        self,
        *,
        report_id: str,
        org_id: str,
        render_error: str,
        delivered_format: str,  # "html"
    ) -> str:
        """
        Emit executive_summary_render_fallback event (PDF failed, HTML substituted).

        Returns the event_id.
        """
        return self._event_log.append_event(
            trace_id=self._trace_id,
            turn_number=self._turn_number,
            sequence=self._next_seq(),
            event_type="executive_summary_render_fallback",
            payload={
                "report_id": report_id,
                "org_id": org_id,
                "render_error": render_error,
                "delivered_format": delivered_format,
                "trace_id": self._trace_id,
                "turn_number": self._turn_number,
                "sequence": self._sequence - 1,
            },
            region="",  # render fallback events don't require region/jurisdiction
            jurisdiction="",
        )
