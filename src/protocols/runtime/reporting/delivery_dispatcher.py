"""
Delivery Dispatcher — WQ-UNI-222
================================
Governed artifact — do not modify without architectural review.

Calls dispatch_alert() for email/webhook delivery; stores api_pull reports
at an org_id-scoped path. Customer retrieves via GET.

All delivery passes through dispatch_alert() from alert_delivery_transport.py
as specified. No new transport adapters are introduced.

Authority: WQ-UNI-222 §3
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
        AlertDeliveryTransport,
        TransportConfirmation,
        AlertDeliveryAttempt,
    )
from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
    EscalationTriggerEvent,
)
from src.protocols.runtime.reporting.schemas import (
    DeliveryMechanism,
    ReportDeliveryConfig,
    ReportMetadata,
    TenantReportScope,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# Lazily resolved at runtime to avoid circular import.
# dispatch_alert is only called inside dispatch_report() at runtime,
# after all modules have finished loading.
def _get_dispatch_alert():
    from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
        dispatch_alert as _dispatch,
    )
    return _dispatch


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Default retry_count and retry_interval_seconds (WQ-UNI-222 §9 constraint 7)
_DEFAULT_RETRY_COUNT: int = 2
_DEFAULT_RETRY_INTERVAL_SECONDS: int = 300

# api_pull storage root (WQ-UNI-222 §9 constraint 7 soft)
_API_PULL_ROOT: Path = Path(__file__).resolve().parents[3] / "runtime_state" / "reports"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class DeliveryError(RuntimeError):
    """Raised when delivery fails after all retries exhausted."""


class ApiPullStorageError(RuntimeError):
    """Raised when api_pull storage write fails."""


# ---------------------------------------------------------------------------
# DeliveryDispatcher
# ---------------------------------------------------------------------------

class DeliveryDispatcher:
    """
    Orchestrates report delivery across all three mechanisms.

    Delivery path per WQ-UNI-222 §3:
      - email / webhook: calls dispatch_alert() from alert_delivery_transport.py
      - api_pull: writes report to org_id-scoped path; customer retrieves via GET

    Retry logic: up to retry_count attempts with retry_interval_seconds between.

    All events are tenant-isolated. No cross-tenant delivery.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        transports: List[AlertDeliveryTransport],
        registry_entries: List[Dict[str, Any]],
    ) -> None:
        self._event_log = event_log
        self._transports = transports
        self._registry_entries = registry_entries

    def _build_escalation_event(
        self,
        report_id: str,
        org_id: str,
        report_type: str,
        trace_id: str,
        turn_number: int,
        window_start: str,
        window_end: str,
        redacted_payload: Dict[str, Any],
    ) -> EscalationTriggerEvent:
        """
        Build a synthetic EscalationTriggerEvent for dispatch_alert().

        Note: dispatch_alert() is designed for WQ-UNI-197 escalation triggers.
        We wrap the report delivery in this interface since it already carries
        the full transport confirmation semantics we need (email/webhook).

        For api_pull, we bypass this entirely (no transport needed).
        """
        # Construct a governance-plane escalation event for the dispatch
        # event_class = "scheduled_report_DELIVERY"
        return EscalationTriggerEvent(
            event_id=report_id,
            event_class=f"scheduled_report_DELIVERY:{report_type}",
            violation_ref=f"report:{report_id}",
            severity="LOW",  # Scheduled reports are low severity by default
            control_id="UCL-REPORTING",
            consequence_owner="reporting_system",
            accountable_role="compliance_reporter",
            enforcement_decision_id=report_id,
            causal_context={
                "report_type": report_type,
                "window_start": window_start,
                "window_end": window_end,
                "org_id": org_id,
                "payload": redacted_payload,
            },
            trace_id=trace_id,
            turn_number=turn_number,
        )

    def dispatch_report(
        self,
        report_type: str,
        report_id: str,
        redacted_payload: Dict[str, Any],
        delivery: ReportDeliveryConfig,
        scope: TenantReportScope,
        trace_id: str,
        turn_number: int,
        window_start: str,
        window_end: str,
        now_fn=None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Dispatch a report via the configured delivery mechanism.

        Parameters
        ----------
        report_type:
            One of the four report type strings.
        report_id:
            Unique report identifier.
        redacted_payload:
            The already-redacted report payload (after RedactionPipeline).
        delivery:
            The delivery configuration.
        scope:
            TenantReportScope for region/jurisdiction.
        trace_id:
            Trace ID for the event log.
        turn_number:
            Turn number for the event log.
        window_start:
            ISO8601 window start (used for api_pull path).
        window_end:
            ISO8601 window end (used for api_pull path).
        now_fn:
            Optional () -> str timestamp seam for deterministic testing.

        Returns
        -------
        Tuple[bool, Optional[str]]
            (success, error_detail). success=True on confirmed delivery or
            successful api_pull storage. error_detail is None on success.
        """
        if now_fn is None:
            now_fn = lambda: datetime.now(timezone.utc).isoformat()

        mechanism = DeliveryMechanism(delivery.mechanism)

        if mechanism == DeliveryMechanism.API_PULL:
            return self._dispatch_api_pull(
                report_id=report_id,
                org_id=scope.org_id,
                report_type=report_type,
                redacted_payload=redacted_payload,
                window_start=window_start,
                window_end=window_end,
            )

        # email / webhook — use dispatch_alert()
        escalation_event = self._build_escalation_event(
            report_id=report_id,
            org_id=scope.org_id,
            report_type=report_type,
            trace_id=trace_id,
            turn_number=turn_number,
            window_start=window_start,
            window_end=window_end,
            redacted_payload=redacted_payload,
        )

        # Find the matching transport
        transport = None
        for t in self._transports:
            if t.transport_id == delivery.transport_id:
                transport = t
                break

        if transport is None:
            return False, f"transport_id {delivery.transport_id!r} not found"

        # Retry loop
        attempts: List["AlertDeliveryAttempt"] = []
        last_error: Optional[str] = None
        dispatch_alert = _get_dispatch_alert()

        for attempt in range(1, delivery.retry_count + 1):
            try:
                confirmation: TransportConfirmation = dispatch_alert(
                    event=escalation_event,
                    transports=[transport],
                    registry_entries=[next(
                        row for row in self._registry_entries
                        if row["transport_id"] == delivery.transport_id
                    )],
                    event_log=self._event_log,
                    region=scope.region,
                    jurisdiction=scope.jurisdiction,
                    sequence=0,
                    now_fn=now_fn,
                    event_id_fn=lambda: str(uuid.uuid4()),
                )
                return True, None
            except Exception as exc:
                last_error = str(exc)
                attempts.append(
                    AlertDeliveryAttempt(
                        transport_id=delivery.transport_id or "unknown",
                        adapter_kind=getattr(transport, "adapter_kind", "unknown"),
                        attempt_number=attempt,
                        send_timestamp=now_fn(),
                        outcome="send_error",
                        confirm_timestamp=None,
                        detail=last_error,
                    )
                )
                if attempt < delivery.retry_count:
                    time.sleep(delivery.retry_interval_seconds)

        return False, last_error

    def _dispatch_api_pull(
        self,
        report_id: str,
        org_id: str,
        report_type: str,
        redacted_payload: Dict[str, Any],
        window_start: str,
        window_end: str,
    ) -> Tuple[bool, Optional[str]]:
        """
        Store a report for api_pull retrieval.

        Storage path: runtime_state/reports/{org_id}/{report_type}/{window}.json

        Customer retrieves via GET at that path.
        """
        # Normalize window strings to filenames
        window_str = window_start[:10] + "_" + window_end[:10]  # e.g. "2026-04-01_2026-04-07"

        storage_dir = _API_PULL_ROOT / org_id / report_type
        try:
            storage_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return False, f"Failed to create storage directory: {exc}"

        storage_path = storage_dir / f"{window_str}.json"

        try:
            with open(storage_path, "w", encoding="utf-8") as fh:
                json.dump(redacted_payload, fh, indent=2, ensure_ascii=True)
        except OSError as exc:
            return False, f"Failed to write report: {exc}"

        return True, None
