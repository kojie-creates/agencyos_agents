"""
Report Delivery Dispatcher — WQ-UNI-223
======================================
Governed artifact — do not modify without architectural review.

Authority: context/wq/WQ-UNI-223_structural_design.md §4

Responsibility (contract §4.2):
  Orchestrates delivery of an ImmediateReport through the WQ-UNI-201
  transport registry. Delivery semantics are identical to WQ-UNI-201 alerts:
    1. send(report) — hand ImmediateReport to the transport adapter
    2. confirm(handle, timeout_seconds) — wait for transport confirmation
    3. On success: emit report_delivery_confirmed to ImmutableEventLog
    4. On timeout/failure: emit report_delivery_failed, retry per transport's max_attempts
    5. On total exhaustion: emit report_delivery_unconfirmed, trigger WQ-UNI-197 escalation

Key constraints (contract §9.3 stability surfaces):
  * Delivery uses WQ-UNI-201 transport registry — shared, not duplicated.
  * Delivery confirmation semantics identical to WQ-UNI-201 alerts.
  * All-transports-failed for report delivery -> report_delivery_unconfirmed +
    WQ-UNI-197 escalation (fail-closed per Invariant 3).
  * The ImmediateReport dataclass field set is frozen once shipped.
  * deduplication_key computation is stable and cannot be altered.

Module placement (contract §6.1):
  runtime/compliance/invariant/report_delivery_dispatcher.py
  Co-located with OBEXGATE enforcement logic, alert emission, and the
  WQ-UNI-201 transport interface.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
    AlertDeliveryTransport,
    TransportSendHandle,
    TransportConfirmation,
    TransportSendError,
    TransportConfirmError,
    TransportConfirmTimeout,
)
from src.protocols.runtime.compliance.invariant.immediate_report_generator import (
    ImmediateReport,
    DeliveryMetadata,
)
from src.protocols.runtime.compliance.invariant.triggered_report_events import (
    TriggeredReportEventType,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------

#: Maximum dispatcher-level per-transport retry cap (mirrors WQ-UNI-201).
_DISPATCHER_MAX_ATTEMPTS_CAP: int = 5

#: Report delivery confirmation timeout default (seconds).
_DEFAULT_CONFIRM_TIMEOUT_SECONDS: float = 30.0


# ---------------------------------------------------------------------------
# Report delivery request
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReportDeliveryRequest:
    """
    Delivery request passed to dispatch_report() (WQ-UNI-223 §4.1).

    Identical to the WQ-UNI-201 ReportDeliveryRequest concept.
    """

    report: ImmediateReport
    transport_id: str  # which WQ-UNI-201 transport to use
    report_kind: str = "immediate_triggered"  # distinguishes from alert delivery


# ---------------------------------------------------------------------------
# Typed failures
# ---------------------------------------------------------------------------


class ReportDeliveryError(RuntimeError):
    """Base class for report delivery errors."""


class ReportDeliveryUnconfirmedError(ReportDeliveryError):
    """
    Raised when no transport confirms report delivery within the declared SLA.

    Fail-loud: the enforcement path is notified, the failure is logged,
    and the WQ-UNI-197 escalation chain is triggered.

    Carried data:
      report_id: str
      failure_type: str — always "REPORT_DELIVERY_UNCONFIRMED"
      attempts: tuple of delivery attempt records
      first_attempt_at: str — ISO8601 UTC
      last_attempt_at: str — ISO8601 UTC
      detail: str — human-readable diagnostic
    """

    def __init__(
        self,
        report_id: str,
        attempts: Tuple[Dict[str, Any], ...],
        first_attempt_at: str,
        last_attempt_at: str,
        detail: Optional[str] = None,
    ) -> None:
        self.report_id = report_id
        self.failure_type = "REPORT_DELIVERY_UNCONFIRMED"
        self.attempts = attempts
        self.first_attempt_at = first_attempt_at
        self.last_attempt_at = last_attempt_at
        self.detail = detail or f"no transport confirmed delivery for report_id {report_id!r}"
        super().__init__(self.detail)


# ---------------------------------------------------------------------------
# Timestamp / event-id seams
# ---------------------------------------------------------------------------


def _default_now() -> str:
    """Production wall-clock source (ISO8601 UTC)."""
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(timestamp: str) -> datetime:
    """Parse an ISO8601 UTC string; used for latency computation."""
    if timestamp.endswith("Z"):
        timestamp = timestamp[:-1] + "+00:00"
    return datetime.fromisoformat(timestamp)


def _latency_seconds(send_ts: str, confirm_ts: str) -> float:
    """Compute confirm-minus-send latency in seconds."""
    return (_parse_iso(confirm_ts) - _parse_iso(send_ts)).total_seconds()


# ---------------------------------------------------------------------------
# Dispatcher orchestrator (WQ-UNI-223 §4.2)
# ---------------------------------------------------------------------------


def _sorted_eligible_transports(
    transports: List[AlertDeliveryTransport],
    registry_entries: List[Dict[str, Any]],
) -> List[Tuple[AlertDeliveryTransport, Dict[str, Any]]]:
    """
    Pair each adapter with its registry row and return the enabled-only
    subset sorted by priority ascending. Mirrors WQ-UNI-201 dispatch_alert.
    """
    by_id: Dict[str, Dict[str, Any]] = {row["transport_id"]: row for row in registry_entries}
    paired: List[Tuple[AlertDeliveryTransport, Dict[str, Any]]] = []
    for adapter in transports:
        row = by_id.get(adapter.transport_id)
        if row is None:
            continue
        if not adapter.enabled or not row["enabled"]:
            continue
        paired.append((adapter, row))
    paired.sort(key=lambda pair: pair[1]["priority"])
    return paired


async def dispatch_report(
    request: ReportDeliveryRequest,
    transports: List[AlertDeliveryTransport],
    registry_entries: List[Dict[str, Any]],
    event_log: ImmutableEventLog,
    region: str = "US-CA",
    jurisdiction: str = "US-CA",
    trace_id: Optional[str] = None,
    turn_number: int = 0,
    sequence: int = 0,
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
    escalation_trigger_fn: Optional[Callable[..., None]] = None,
) -> TransportConfirmation:
    """
    Orchestrate delivery of an ImmediateReport through the WQ-UNI-201
    transport registry.

    Delivery semantics identical to WQ-UNI-201 dispatch_alert:
      1. send(report) — hand ImmediateReport to the transport adapter
      2. confirm(handle, timeout_seconds) — wait for transport confirmation
      3. On success: emit report_delivery_confirmed to ImmutableEventLog
      4. On timeout/failure: emit report_delivery_failed, retry per max_attempts
      5. On total exhaustion: emit report_delivery_unconfirmed, trigger escalation

    CRITICAL (contract §4.4):
      This function is called as async fire-and-forget from the enforcement
      gate. It must NOT block the alert delivery path.

    Parameters
    ----------
    request:
        The ReportDeliveryRequest containing the ImmediateReport to deliver.
    transports:
        List of AlertDeliveryTransport adapters (WQ-UNI-201 transport registry).
    registry_entries:
        The registry entries for the transports (WQ-UNI-201 format).
    event_log:
        The ImmutableEventLog for audit trail.
    region:
        WQ-UNI-204 jurisdiction region.
    jurisdiction:
        WQ-UNI-204 jurisdiction.
    trace_id:
        Trace ID for the event log entries. Defaults to the report's trace_id.
    turn_number:
        Turn number for the event log entries.
    sequence:
        Sequence number for the event log entries.
    now_fn:
        Optional wall-clock override for testing.
    event_id_fn:
        Optional event-id override for testing.
    escalation_trigger_fn:
        Optional function to trigger WQ-UNI-197 escalation on delivery failure.
        If not provided, delivery failure logs report_delivery_unconfirmed
        but does not trigger secondary escalation.

    Returns
    -------
    TransportConfirmation
        The confirmation from the transport that delivered the report.

    Raises
    ------
    ReportDeliveryUnconfirmedError
        When no transport confirms delivery within the declared SLA.
    """
    _now = now_fn if now_fn is not None else _default_now
    _unused_new_id = event_id_fn if event_id_fn is not None else (lambda: str(uuid.uuid4()))
    del _unused_new_id

    report = request.report

    # Use the report's trace_id if not provided
    if trace_id is None:
        trace_id = f"report-{report.report_id}"

    eligible = _sorted_eligible_transports(transports, registry_entries)
    if not eligible:
        first_ts = _now()
        attempts: Tuple[Dict[str, Any], ...] = ()
        return await _handle_total_failure(
            report=report,
            attempts=attempts,
            first_attempt_at=first_ts,
            last_attempt_at=first_ts,
            event_log=event_log,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            now_fn=_now,
            region=region,
            jurisdiction=jurisdiction,
            escalation_trigger_fn=escalation_trigger_fn,
            detail="no enabled transports registered",
        )

    attempts_all: List[Dict[str, Any]] = []
    first_attempt_at: Optional[str] = None
    last_attempt_at: Optional[str] = None

    for adapter, row in eligible:
        effective_cap = min(int(row["max_attempts"]), _DISPATCHER_MAX_ATTEMPTS_CAP)
        transport_exhausted = False
        for attempt_number in range(1, effective_cap + 1):
            send_ts = _now()
            if first_attempt_at is None:
                first_attempt_at = send_ts
            last_attempt_at = send_ts

            try:
                # Send the report using the transport adapter
                # The adapter's send() method accepts an event-like object;
                # we construct a send-compatible wrapper
                handle = await _send_report(adapter, report, send_ts)
            except TransportSendError as exc:
                event_log.append_event(
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    event_type=TriggeredReportEventType.report_delivery_failed.value,
                    payload={
                        "report_id": report.report_id,
                        "transport_id": adapter.transport_id,
                        "adapter_kind": row["adapter_kind"],
                        "attempt_number": attempt_number,
                        "send_timestamp": send_ts,
                        "outcome": "send_error",
                        "detail": str(exc),
                        "triggered_by_event_id": report.triggered_by_event_id,
                        "event_class": report.triggered_by_event_class,
                        "severity": report.violation_context.severity,
                    },
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id="obexgate",
                )
                attempts_all.append({
                    "transport_id": adapter.transport_id,
                    "adapter_kind": row["adapter_kind"],
                    "attempt_number": attempt_number,
                    "send_timestamp": send_ts,
                    "outcome": "send_error",
                    "confirm_timestamp": None,
                    "detail": str(exc) or "send_error",
                })
                continue

            # send() succeeded — log report_dispatched
            event_log.append_event(
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
                event_type="report_dispatched",  # Not in EventType yet; additive
                payload={
                    "report_id": report.report_id,
                    "transport_id": adapter.transport_id,
                    "adapter_kind": row["adapter_kind"],
                    "attempt_number": attempt_number,
                    "send_timestamp": handle.send_timestamp,
                    "transport_reference": handle.transport_reference,
                    "triggered_by_event_id": report.triggered_by_event_id,
                    "event_class": report.triggered_by_event_class,
                    "severity": report.violation_context.severity,
                },
                region=region,
                jurisdiction=jurisdiction,
                ai_system_id="obexgate",
            )

            # confirm() — per-attempt SLA enforcement
            try:
                confirmation = await _confirm_report(
                    adapter,
                    handle,
                    timeout_seconds=float(row.get("sla_confirm_seconds", _DEFAULT_CONFIRM_TIMEOUT_SECONDS)),
                )
            except TransportConfirmTimeout as exc:
                event_log.append_event(
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    event_type=TriggeredReportEventType.report_delivery_failed.value,
                    payload={
                        "report_id": report.report_id,
                        "transport_id": adapter.transport_id,
                        "adapter_kind": row["adapter_kind"],
                        "attempt_number": attempt_number,
                        "send_timestamp": handle.send_timestamp,
                        "outcome": "confirm_timeout",
                        "detail": str(exc),
                        "triggered_by_event_id": report.triggered_by_event_id,
                        "event_class": report.triggered_by_event_class,
                        "severity": report.violation_context.severity,
                    },
                    region=region,
                    jurisdiction=jurisdiction,
                )
                attempts_all.append({
                    "transport_id": adapter.transport_id,
                    "adapter_kind": row["adapter_kind"],
                    "attempt_number": attempt_number,
                    "send_timestamp": handle.send_timestamp,
                    "outcome": "confirm_timeout",
                    "confirm_timestamp": None,
                    "detail": str(exc) or "confirm_timeout",
                })
                continue
            except TransportConfirmError as exc:
                event_log.append_event(
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    event_type=TriggeredReportEventType.report_delivery_failed.value,
                    payload={
                        "report_id": report.report_id,
                        "transport_id": adapter.transport_id,
                        "adapter_kind": row["adapter_kind"],
                        "attempt_number": attempt_number,
                        "send_timestamp": handle.send_timestamp,
                        "outcome": "confirm_error",
                        "detail": str(exc),
                        "triggered_by_event_id": report.triggered_by_event_id,
                        "event_class": report.triggered_by_event_class,
                        "severity": report.violation_context.severity,
                    },
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id="obexgate",
                )
                attempts_all.append({
                    "transport_id": adapter.transport_id,
                    "adapter_kind": row["adapter_kind"],
                    "attempt_number": attempt_number,
                    "send_timestamp": handle.send_timestamp,
                    "outcome": "confirm_error",
                    "confirm_timestamp": None,
                    "detail": str(exc) or "confirm_error",
                })
                # confirm_error is non-retriable for this transport — advance
                transport_exhausted = True
                break

            # confirm() succeeded — log report_delivery_confirmed
            latency = _latency_seconds(handle.send_timestamp, confirmation.confirm_timestamp)
            event_log.append_event(
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
                event_type=TriggeredReportEventType.report_delivery_confirmed.value,
                payload={
                    "report_id": report.report_id,
                    "transport_id": adapter.transport_id,
                    "confirm_timestamp": confirmation.confirm_timestamp,
                    "latency_ms": latency * 1000,
                    "transport_reference": confirmation.transport_reference,
                    "confirmation_detail": confirmation.confirmation_detail,
                    "triggered_by_event_id": report.triggered_by_event_id,
                    "event_class": report.triggered_by_event_class,
                },
                region=region,
                jurisdiction=jurisdiction,
                ai_system_id="obexgate",
            )
            attempts_all.append({
                "transport_id": adapter.transport_id,
                "adapter_kind": row["adapter_kind"],
                "attempt_number": attempt_number,
                "send_timestamp": handle.send_timestamp,
                "outcome": "confirmed",
                "confirm_timestamp": confirmation.confirm_timestamp,
                "detail": confirmation.confirmation_detail,
            })
            return confirmation

        if transport_exhausted:
            continue

    # No transport confirmed — fail-loud
    return await _handle_total_failure(
        report=report,
        attempts=tuple(attempts_all),
        first_attempt_at=first_attempt_at or _now(),
        last_attempt_at=last_attempt_at or _now(),
        event_log=event_log,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        now_fn=_now,
        region=region,
        jurisdiction=jurisdiction,
        escalation_trigger_fn=escalation_trigger_fn,
        detail=(
            f"all {len(eligible)} eligible transports exhausted "
            f"without a TransportConfirmation"
        ),
    )


# ---------------------------------------------------------------------------
# Transport adapter send/confirm helpers
# ---------------------------------------------------------------------------


async def _send_report(
    adapter: AlertDeliveryTransport,
    report: ImmediateReport,
    send_timestamp: str,
) -> TransportSendHandle:
    """
    Send a report through a transport adapter.

    The adapter's send() method expects an EscalationTriggerEvent. For report
    delivery, we create a minimal send-compatible representation that carries
    the essential report fields.

    The actual send implementation is sync (per WQ-UNI-201 contract §1.2),
    but we wrap it in asyncio.to_thread() to maintain async compatibility.
    """
    import asyncio

    # The adapter's send() method is sync; run it in a thread pool
    def _sync_send() -> TransportSendHandle:
        # Build a send-compatible event representation
        # We use the escalation trigger event structure for compatibility
        # but with report-specific fields
        from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
            EscalationTriggerEvent,
        )

        # Construct a pseudo-EscalationTriggerEvent for the adapter's send() method
        # The adapter uses only event_id, event_class, severity, violation_ref
        # from the event; we provide report-specific values
        event = EscalationTriggerEvent(
            event_id=report.report_id,
            emitted_at=report.generated_at,
            event_class=f"IMMEDIATE_REPORT:{report.triggered_by_event_class}",
            violation_ref=report.violation_context.violation_id,
            control_id=f"REPORT:{report.report_id[:8]}",
            severity=report.violation_context.severity.lower(),
            consequence_owner=report.ownership_chain.owner_id,
            accountable_role=report.ownership_chain.violating_actor_role,
            causal_context={
                "report_id": report.report_id,
                "triggered_by_event_id": report.triggered_by_event_id,
                "triggered_by_event_class": report.triggered_by_event_class,
                "violation_type": report.violation_context.violation_type,
                "raw_payload": report.violation_context.raw_payload,
            },
            resolved_operator_role=report.delivery_metadata.report_recipient_role,
            enforcement_decision_id=report.triggered_by_event_id,
            trace_id=f"report-{report.report_id}",
            turn_number=0,
        )
        return adapter.send(event)

    return await asyncio.to_thread(_sync_send)


async def _confirm_report(
    adapter: AlertDeliveryTransport,
    handle: TransportSendHandle,
    timeout_seconds: float,
) -> TransportConfirmation:
    """
    Wait for transport confirmation of report delivery.

    The adapter's confirm() method is sync; run it in a thread pool.
    """
    import asyncio

    def _sync_confirm() -> TransportConfirmation:
        return adapter.confirm(handle, timeout_seconds=timeout_seconds)

    return await asyncio.to_thread(_sync_confirm)


# ---------------------------------------------------------------------------
# Failure handler
# ---------------------------------------------------------------------------


async def _handle_total_failure(
    report: ImmediateReport,
    attempts: Tuple[Dict[str, Any], ...],
    first_attempt_at: str,
    last_attempt_at: str,
    event_log: ImmutableEventLog,
    trace_id: str,
    turn_number: int,
    sequence: int,
    now_fn: Callable[[], str],
    region: str,
    jurisdiction: str,
    escalation_trigger_fn: Optional[Callable[..., None]],
    detail: str,
) -> TransportConfirmation:
    """
    Emit report_delivery_unconfirmed, trigger escalation, raise.
    """
    event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=TriggeredReportEventType.report_delivery_unconfirmed.value,
        payload={
            "report_id": report.report_id,
            "failure_type": "REPORT_DELIVERY_UNCONFIRMED",
            "attempts": list(attempts),
            "first_attempt_at": first_attempt_at,
            "last_attempt_at": last_attempt_at,
            "detail": detail,
            "triggered_by_event_id": report.triggered_by_event_id,
            "event_class": report.triggered_by_event_class,
            "severity": report.violation_context.severity,
        },
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )

    # Trigger WQ-UNI-197 escalation if callback provided
    if escalation_trigger_fn is not None:
        try:
            escalation_trigger_fn(
                violation_ref=report.violation_context.violation_id,
                control_id=f"REPORT_DELIVERY:{report.report_id[:8]}",
                severity=report.violation_context.severity.lower(),
                consequence_owner=report.ownership_chain.owner_id,
                accountable_role=report.ownership_chain.violating_actor_role,
                causal_context={
                    "primary_event_id": report.triggered_by_event_id,
                    "primary_event_class": report.triggered_by_event_class,
                    "primary_violation_ref": report.violation_context.violation_id,
                    "report_id": report.report_id,
                    "delivery_attempts": attempts,
                },
                enforcement_decision_id=report.triggered_by_event_id,
                trace_id=trace_id,
                turn_number=turn_number,
            )
        except Exception:
            # Escalation failure should not prevent the error from propagating
            pass

    raise ReportDeliveryUnconfirmedError(
        report_id=report.report_id,
        attempts=attempts,
        first_attempt_at=first_attempt_at,
        last_attempt_at=last_attempt_at,
        detail=detail,
    )


# ---------------------------------------------------------------------------
# Submit helper (for async fire-and-forget wiring)
# ---------------------------------------------------------------------------


async def submit_report_for_delivery(
    report: ImmediateReport,
    transports: List[AlertDeliveryTransport],
    registry_entries: List[Dict[str, Any]],
    event_log: ImmutableEventLog,
    region: str = "US-CA",
    jurisdiction: str = "US-CA",
    trace_id: Optional[str] = None,
    turn_number: int = 0,
    escalation_trigger_fn: Optional[Callable[..., None]] = None,
) -> None:
    """
    Submit an ImmediateReport for delivery via the WQ-UNI-201 transport registry.

    This is the async fire-and-forget entry point used by generate_immediate_report()
    when scheduling the delivery task. The enforcement gate uses asyncio.create_task()
    to schedule this without awaiting, ensuring the alert delivery path is never blocked.

    Per WQ-UNI-223 §4.4:
      "Report generation MUST NOT block alert delivery. The enforcement gate
      that fires the EscalationTriggerEvent for WQ-UNI-201 dispatch does NOT
      wait for ImmediateReport generation."

    Parameters
    ----------
    report:
        The ImmediateReport to deliver.
    transports:
        List of AlertDeliveryTransport adapters.
    registry_entries:
        The registry entries for the transports.
    event_log:
        The ImmutableEventLog for audit trail.
    region:
        WQ-UNI-204 jurisdiction region.
    jurisdiction:
        WQ-UNI-204 jurisdiction.
    trace_id:
        Trace ID for the event log entries.
    turn_number:
        Turn number for the event log entries.
    escalation_trigger_fn:
        Optional function to trigger WQ-UNI-197 escalation on delivery failure.
    """
    request = ReportDeliveryRequest(
        report=report,
        transport_id="",  # Dispatcher will select based on priority
        report_kind="immediate_triggered",
    )
    await dispatch_report(
        request=request,
        transports=transports,
        registry_entries=registry_entries,
        event_log=event_log,
        region=region,
        jurisdiction=jurisdiction,
        trace_id=trace_id,
        turn_number=turn_number,
        escalation_trigger_fn=escalation_trigger_fn,
    )


__all__ = [
    "ReportDeliveryRequest",
    "ReportDeliveryError",
    "ReportDeliveryUnconfirmedError",
    "dispatch_report",
    "submit_report_for_delivery",
]
