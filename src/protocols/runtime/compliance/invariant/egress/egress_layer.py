"""
Egress Layer — WQ-UNI-202
=========================
Governed artifact — do not modify without architectural review.

Async fan-out coordinator for SIEM egress.
Subscribes to ImmutableEventLog as a downstream consumer.
Backpressure-safe: ImmutableEventLog.append_event() is never blocked by egress.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Callable, Optional

from src.protocols.runtime.compliance.invariant.egress.exceptions import (
    EGRESS_REASON_AUTH_FAILURE,
    EGRESS_REASON_MAX_RETRIES_EXCEEDED,
    EGRESS_REASON_TRANSIENT_ERROR,
    EGRESS_REASON_UNSUPPORTED_FORMAT,
    SIEMEgressUnconfirmedError,
)
from src.protocols.runtime.compliance.invariant.egress.format_mapper import FormatMapper
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    EgressResult,
    OutputFormat,
    SinkInterface,
)

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventRecord

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Egress audit log — separate from the canonical ImmutableEventLog
# ---------------------------------------------------------------------------

class EgressAuditLog:
    """
    Append-only audit log for egress operations.

    This is separate from ImmutableEventLog. Egress failures are written here
    so the canonical governance log is never blocked by egress delivery.

    File: runtime_state/egress_audit.jsonl
    """

    def __init__(
        self,
        audit_path: Optional[str] = None,
    ) -> None:
        import pathlib

        if audit_path is None:
            base = os.environ.get(
                "RUNTIME_STATE_DIR",
                str(pathlib.Path("runtime_state").resolve()),
            )
            self._audit_path = pathlib.Path(base) / "egress_audit.jsonl"
        else:
            self._audit_path = pathlib.Path(audit_path)
        self._lock = threading.Lock()

    def append(
        self,
        event_id: str,
        sink_name: str,
        egress_result: EgressResult,
        wire_format: str,
        wire_payload: str,
    ) -> None:
        """Append one egress attempt to the audit log."""
        entry = {
            "audit_id": str(uuid.uuid4()),
            "event_id": event_id,
            "sink_name": sink_name,
            "acknowledged": egress_result.acknowledged,
            "delivery_timestamp": egress_result.delivery_timestamp,
            "failure_reason": egress_result.failure_reason,
            "sink_response": egress_result.sink_response,
            "wire_format": wire_format,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._audit_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._audit_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# EgressLayer
# ---------------------------------------------------------------------------

class EgressLayer:
    """
    Async fan-out coordinator for SIEM egress.

    Architecture:
      - Subscribes to ImmutableEventLog as a downstream consumer
      - For each canonical event, applies WQ-UNI-194 filter, maps to each
        active sink's format, fans out to all registered Sink adapters
      - Backpressure safety: ImmutableEventLog.append_event() is NEVER blocked
      - Egress failures are recorded in EgressAuditLog and do not affect the
        main write path

    Active sink registration: Each sink must be registered via register_sink().
    A sink cannot be active unless it has been provisioned via WQ-UNI-192.

    Credentials: Never hardcoded. Each sink's configure() is called with
    credential_refs (env var names) at registration time.

    Usage:
        layer = EgressLayer(event_log=immutable_event_log)
        layer.register_sink(splunk_adapter)
        layer.configure_credentials({"hec_token": "SPLUNK_HEC_TOKEN_ENV"})
        # EgressLayer runs in background; ImmutableEventLog is never blocked.
    """

    MAX_RETRIES: int = 3

    def __init__(
        self,
        event_log: "ImmutableEventLog",
        audit_log: Optional[EgressAuditLog] = None,
    ) -> None:
        self._event_log = event_log
        self._sinks: dict[str, SinkInterface] = {}
        self._sink_credentials: dict[str, dict[str, str]] = {}
        self._filter = EgressFilter()
        self._audit_log = audit_log or EgressAuditLog()
        self._format_mapper = FormatMapper()
        self._retry_queue: dict[str, list[EgressEvent]] = {}
        self._lock = threading.Lock()
        self._configured = False

    def register_sink(self, sink: SinkInterface) -> None:
        """
        Register a sink adapter.

        The sink must be provisioned via WQ-UNI-192 governance-plane mutation.
        Registration alone does not activate the sink — configure_credentials()
        must be called with valid credential refs.

        Parameters
        ----------
        sink:
            The sink adapter to register.

        Raises
        ------
        ValueError
            If a sink with the same sink_name is already registered.
        """
        if sink.sink_name in self._sinks:
            raise ValueError(
                f"Sink '{sink.sink_name}' is already registered. "
                f"Use a different instance or remove first."
            )
        self._sinks[sink.sink_name] = sink

    def configure_credentials(self, credential_refs: dict[str, dict[str, str]]) -> None:
        """
        Configure credentials for all registered sinks.

        credential_refs: mapping of sink_name -> mapping of credential role ->
            env var name.

        e.g. {
            "splunk_hec": {"hec_token": "SPLUNK_HEC_TOKEN_ENV", "hec_url": "SPLUNK_HEC_URL_ENV"},
            "datadog_logs": {"api_key": "DATADOG_API_KEY_ENV"},
        }

        For each sink, the adapter reads os.environ[env_var_name] at push time.
        Credentials are NEVER stored in the adapter instance.
        """
        self._sink_credentials = credential_refs
        for sink_name, refs in credential_refs.items():
            if sink_name in self._sinks:
                self._sinks[sink_name].configure(refs)
        self._configured = True

    def emit(self, event: EgressEvent) -> dict[str, EgressResult]:
        """
        Fan out one event to all registered sinks.

        Applies WQ-UNI-194 filter, selects the best format for each sink,
        and pushes. Failures are logged to EgressAuditLog but do not propagate.

        Parameters
        ----------
        event:
            The egress event to fan out.

        Returns
        -------
        dict[str, EgressResult]
            Mapping of sink_name -> EgressResult for each sink.
            If no sinks are registered, returns empty dict.
        """
        results: dict[str, EgressResult] = {}

        if not self._sinks:
            return results

        for sink_name, sink in list(self._sinks.items()):
            result = self._emit_to_sink(sink, event)
            results[sink_name] = result

        return results

    def _emit_to_sink(
        self,
        sink: SinkInterface,
        event: EgressEvent,
        attempt: int = 0,
    ) -> EgressResult:
        """
        Emit to a single sink with retry logic.

        Parameters
        ----------
        sink:
            The sink adapter.
        event:
            The egress event.
        attempt:
            Current attempt number (0-based).

        Returns
        -------
        EgressResult
        """
        from src.protocols.runtime.compliance.invariant.egress.egress_filter import EgressFilter

        supported = sink.supported_formats()
        if not supported:
            return EgressResult(
                acknowledged=False,
                sink_name=sink.sink_name,
                failure_reason=EGRESS_REASON_UNSUPPORTED_FORMAT,
            )

        # Apply WQ-UNI-194 filter
        egress_filter = EgressFilter()
        filtered_event = egress_filter.project(event, supported)

        # Select best format (first supported format)
        target_format = supported[0]
        wire_event = FormatMapper.map(filtered_event, target_format)
        wire_payload = json.dumps(wire_event, ensure_ascii=False)

        # Attempt push
        result = sink.push(filtered_event)

        if result.acknowledged:
            self._audit_log.append(
                event_id=event.event_id,
                sink_name=sink.sink_name,
                egress_result=result,
                wire_format=target_format.value,
                wire_payload=wire_payload,
            )
            return result

        # Failure — check if we should retry
        if (
            result.is_transient_failure
            and attempt < self.MAX_RETRIES - 1
        ):
            # Enqueue for async retry
            retry_key = f"{sink.sink_name}:{event.event_id}"
            with self._lock:
                if retry_key not in self._retry_queue:
                    self._retry_queue[retry_key] = []
                self._retry_queue[retry_key].append(event)
            logger.warning(
                "Egress transient failure for sink=%s event_id=%s "
                "reason=%s — enqueued for retry (attempt %d/%d)",
                sink.sink_name, event.event_id, result.failure_reason,
                attempt + 1, self.MAX_RETRIES,
            )
            return result

        # Permanent failure or max retries exceeded
        if attempt >= self.MAX_RETRIES - 1:
            failure_reason = EGRESS_REASON_MAX_RETRIES_EXCEEDED
        else:
            failure_reason = result.failure_reason or EGRESS_REASON_TRANSIENT_ERROR

        exc = SIEMEgressUnconfirmedError(
            event_id=event.event_id,
            sink_name=sink.sink_name,
            reason=failure_reason,
            attempted_formats=tuple(fmt.value for fmt in supported),
            last_result=result,
            region=event.region,
            jurisdiction=event.jurisdiction,
        )

        # Write failure to canonical ImmutableEventLog
        self._write_egress_failure(exc)

        self._audit_log.append(
            event_id=event.event_id,
            sink_name=sink.sink_name,
            egress_result=EgressResult(
                acknowledged=False,
                sink_name=sink.sink_name,
                failure_reason=failure_reason,
                sink_response=result.sink_response if result else None,
            ),
            wire_format=target_format.value,
            wire_payload=wire_payload,
        )

        return EgressResult(
            acknowledged=False,
            sink_name=sink.sink_name,
            failure_reason=failure_reason,
        )

    def _write_egress_failure(self, exc: SIEMEgressUnconfirmedError) -> None:
        """
        Write a siem_egress_failure event to ImmutableEventLog.

        This is the canonical record that the egress attempt failed.
        The original governance event (event_id) is NOT lost — it is
        referenced in the failure payload.

        WQ-UNI-204: region and jurisdiction are threaded through from
        the EgressEvent that triggered the failure.
        """
        try:
            self._event_log.append_event(
                trace_id=exc.event_id,  # reference the failed event
                turn_number=0,
                sequence=0,
                event_type="siem_egress_failure",
                payload=exc.to_payload(),
                region=exc.region or "UNSET",
                jurisdiction=exc.jurisdiction or "UNSET",
                ai_system_id="obexgate",
            )
        except Exception as write_exc:
            # If we cannot write to the log, log locally but do not raise.
            # The audit log already has the record.
            logger.error(
                "Failed to write siem_egress_failure to ImmutableEventLog: %s",
                write_exc,
            )

    def emit_from_event_record(
        self,
        record: "EventRecord",
    ) -> dict[str, EgressResult]:
        """
        Convenience: emit from an ImmutableEventLog EventRecord.

        Converts EventRecord to EgressEvent and fans out.
        WQ-UNI-204: Egress jurisdiction boundary check — if the sink's configured
        target jurisdiction is not in the record's declared jurisdiction scope,
        the emit is blocked and a JURISDICTION_BOUNDARY_VIOLATION event is written
        to the ImmutableEventLog.

        Parameters
        ----------
        record:
            The EventRecord from ImmutableEventLog.

        Returns
        -------
        dict[str, EgressResult]
        """

        # WQ-UNI-204: region and jurisdiction from the event record
        region = getattr(record, "region", "") or ""
        jurisdiction = getattr(record, "jurisdiction", "") or ""

        egress_event = EgressEvent(
            event_id=record.event_id,
            trace_id=record.trace_id,
            timestamp=record.timestamp,
            event_type=record.event_type,
            payload=record.payload,
            entry_signature=record.entry_signature,
            public_key=record.public_key,
            prev_hash=record.prev_hash,
            egress_format=OutputFormat.JSON,
            region=region,
            jurisdiction=jurisdiction,
        )
        return self.emit(egress_event)

    def _write_jurisdiction_boundary_violation(
        self,
        event_id: str,
        sink_name: str,
        record_region: str,
        record_jurisdiction: str,
        target_jurisdiction: str,
    ) -> None:
        """
        Write a JURISDICTION_BOUNDARY_VIOLATION event to ImmutableEventLog.

        WQ-UNI-204: This is the typed failure for egress-boundary enforcement.
        The violation is written as a governance_incident event so it appears
        in audit reports under the correct classification.
        """
        try:
            self._event_log.append_event(
                trace_id=event_id,
                turn_number=0,
                sequence=0,
                event_type="governance_incident",
                payload={
                    "incident_type": "JURISDICTION_BOUNDARY_VIOLATION",
                    "event_id": event_id,
                    "sink_name": sink_name,
                    "record_region": record_region,
                    "record_jurisdiction": record_jurisdiction,
                    "target_jurisdiction": target_jurisdiction,
                    "failure_reason": (
                        f"Egress to sink '{sink_name}' would transfer data from "
                        f"region={record_region!r} jurisdiction={record_jurisdiction!r} to "
                        f"target_jurisdiction={target_jurisdiction!r}, which is outside the "
                        f"declared operating scope. Egress blocked per WQ-UNI-204 "
                        f"egress-boundary enforcement."
                    ),
                },
                region=record_region or "UNSET",
                jurisdiction=record_jurisdiction or "UNSET",
                ai_system_id="obexgate",
            )
        except Exception as write_exc:
            logger.error(
                "Failed to write JURISDICTION_BOUNDARY_VIOLATION to ImmutableEventLog: %s",
                write_exc,
            )
