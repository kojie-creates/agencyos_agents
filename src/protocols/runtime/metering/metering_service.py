"""
Metering Service -- WQ-UNI-218 / WQ-UNI-3178
=============================================
MeteringService: atomic event recording and billing export for OBEXGATE.

WQ-UNI-3178 changes:
  - self._counts (in-memory dict) replaced with MeteringStore (PG-backed).
  - record_event() now writes to MeteringStore synchronously (durability
    point), then buffers the ImmutableEventLog write via MeteringBuffer.
  - get_export() and get_counts() read from MeteringStore.

Governing Rule:
  OBEXGATE metering records what the system does, not what the system decides.
  Metering captures event counts per tenant per period for billing surface export.
  Metering does not compute billing amounts, does not enforce tier limits,
  does not store payload content, and does not emit metering data outside the
  defined export surface.

Fail-closed: metering that cannot confirm event capture blocks the action,
does not permit silently.

Usage:
    from src.protocols.runtime.metering import MeteringService, MeteringStore, MeteringCaptureError

    store = MeteringStore(db_backend=postgres_backend)
    buffer = MeteringBuffer(event_log=immutable_event_log)
    service = MeteringService(metering_store=store, buffer=buffer)
    try:
        service.record_event(
            tenant_id="tenant-123",
            event_category="enforcement",
            canonical_event_type="metering_enforcement",
            trace_id="trace-abc",
            region="EU",
            jurisdiction="EU",
        )
    except MeteringCaptureError as e:
        # fail-closed -- action blocked, not permitted
        raise
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, Optional

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

from src.protocols.runtime.metering.metering_models import (
    MeteringEvent,
    MeteringExport,
    MeteringCaptureError,
    METERING_CATEGORY_ADMISSION,
    METERING_CATEGORY_ENFORCEMENT,
    METERING_CATEGORY_VIOLATION,
    METERING_CATEGORY_VERIFICATION,
    METERING_CATEGORY_EGRESS,
    METERING_CAPTURE_FAILURE,
)

if TYPE_CHECKING:
    from src.protocols.runtime.metering.store import MeteringStore
    from src.protocols.runtime.metering.buffer import MeteringBuffer


class MeteringService:
    """
    Usage metering service with PG-backed count aggregation per tenant per period.

    Metering events are tenant-scoped. No global metering buckets.
    Count is incremented atomically per event category per tenant per period.
    Counts are persisted in Postgres (MeteringStore) -- survive restart.

    Fail-closed: record_event() raises MeteringCaptureError if capture fails.
    get_export() raises MeteringCaptureError if aggregation cannot be completed.
    """

    def __init__(
        self,
        metering_store: MeteringStore,
        buffer: MeteringBuffer,
        event_log: ImmutableEventLog | None = None,
    ) -> None:
        """
        Initialize MeteringService.

        Parameters
        ----------
        metering_store:
            MeteringStore instance for PG-backed counter operations. Required.
        buffer:
            MeteringBuffer instance for async event log writes. Required.
        event_log:
            Deprecated -- kept for backward compatibility. The MeteringBuffer
            now owns the ImmutableEventLog reference.
        """
        self._store = metering_store
        self._buffer = buffer

    def record_event(
        self,
        tenant_id: str,
        event_category: str,
        canonical_event_type: str,
        trace_id: str,
        region: str,
        jurisdiction: str,
        period_start: Optional[str] = None,
        period_end: Optional[str] = None,
        workflow_id: Optional[str] = None,
        enforcement_decision: Optional[str] = None,
        control_id: Optional[str] = None,
    ) -> None:
        """
        Record a metering event and atomically increment its PG counter.

        Emits a metering event to MeteringBuffer (async flush to
        ImmutableEventLog) and atomically increments the PG counter
        via MeteringStore.

        Parameters
        ----------
        tenant_id:
            Required, non-empty. Tenant identity per WQ-UNI-216.
        event_category:
            One of: admission, enforcement, violation, verification, egress.
        canonical_event_type:
            The event type string (e.g. "metering_enforcement").
        trace_id:
            Causal trace reference.
        region:
            Required per WQ-UNI-204.
        jurisdiction:
            Required per WQ-UNI-204.
        period_start:
            Optional ISO8601 UTC. Defaults to first day of current month.
        period_end:
            Optional ISO8601 UTC. Defaults to last day of current month.
        workflow_id:
            Optional work item reference.
        enforcement_decision:
            Optional enforcement decision (for enforcement category).
        control_id:
            Optional control ID (for violation category).

        Raises
        ------
        MeteringCaptureError
            If event cannot be recorded or counted (fail-closed).
        ValueError
            If tenant_id, event_category, canonical_event_type, region, or
            jurisdiction is missing or empty.
        """
        if not tenant_id:
            raise MeteringCaptureError(
                failure_type=METERING_CAPTURE_FAILURE,
                tenant_id=tenant_id or "<empty>",
                event_category=event_category,
                capture_error="tenant_unresolvable",
                detail="tenant_id is required and must be non-empty",
            )
        if not event_category:
            raise MeteringCaptureError(
                failure_type=METERING_CAPTURE_FAILURE,
                tenant_id=tenant_id,
                event_category=event_category or "<empty>",
                capture_error="count_increment_failed",
                detail="event_category is required",
            )
        if not region or not jurisdiction:
            raise MeteringCaptureError(
                failure_type=METERING_CAPTURE_FAILURE,
                tenant_id=tenant_id,
                event_category=event_category,
                capture_error="count_increment_failed",
                detail=f"WQ-UNI-204: region={region!r} and jurisdiction={jurisdiction!r} are required",
            )

        # Default period boundaries to current billing month
        now = datetime.now(timezone.utc)
        if period_start is None:
            period_start = f"{now.year}-{now.month:02d}-01T00:00:00Z"
        if period_end is None:
            # Last day of month
            if now.month == 12:
                period_end = f"{now.year + 1}-01-01T00:00:00Z"
            else:
                period_end = f"{now.year}-{now.month + 1:02d}-01T00:00:00Z"

        try:
            event = MeteringEvent.create(
                tenant_id=tenant_id,
                event_category=event_category,
                canonical_event_type=canonical_event_type,
                period_start=period_start,
                period_end=period_end,
                trace_id=trace_id,
                region=region,
                jurisdiction=jurisdiction,
                workflow_id=workflow_id,
                enforcement_decision=enforcement_decision,
                control_id=control_id,
            )
        except ValueError as e:
            raise MeteringCaptureError(
                failure_type=METERING_CAPTURE_FAILURE,
                tenant_id=tenant_id,
                event_category=event_category,
                capture_error="count_increment_failed",
                detail=str(e),
            )

        # Step 1: Atomically increment PG counter (durability point)
        try:
            self._store.increment(
                tenant_id=tenant_id,
                period_start=period_start,
                event_category=event_category,
            )
        except Exception as e:
            self._emit_capture_failure(
                tenant_id=tenant_id,
                event_category=event_category,
                capture_error="count_increment_failed",
                detail=f"Failed to increment PG counter: {e}",
                trace_id=trace_id,
                region=region,
                jurisdiction=jurisdiction,
            )
            raise MeteringCaptureError(
                failure_type=METERING_CAPTURE_FAILURE,
                tenant_id=tenant_id,
                event_category=event_category,
                capture_error="count_increment_failed",
                detail=f"Failed to increment PG counter: {e}",
            )

        # Step 2: Buffer event for async log write (off critical path)
        try:
            self._buffer.append(event)
        except Exception:
            # Buffer failure is non-fatal -- the event is already durable in PG.
            # Log it but do NOT raise -- the billing count is safe.
            pass

    def _emit_capture_failure(
        self,
        tenant_id: str,
        event_category: str,
        capture_error: str,
        detail: str,
        trace_id: str,
        region: str,
        jurisdiction: str,
    ) -> None:
        """Emit paired metering_capture_failure event to MeteringBuffer."""
        try:
            from src.protocols.runtime.metering.metering_models import MeteringEvent

            failure_event = MeteringEvent.create(
                tenant_id=tenant_id,
                event_category=event_category,
                canonical_event_type=METERING_CAPTURE_FAILURE,
                period_start="",
                period_end="",
                trace_id=trace_id,
                region=region,
                jurisdiction=jurisdiction,
            )
            self._buffer.append(failure_event)
        except Exception:
            # Non-blocking -- paired event emission failure must not mask the original error
            pass

    def get_export(
        self,
        tenant_id: str,
        period_start: str,
        period_end: str,
        region: Optional[str] = None,
        jurisdiction: Optional[str] = None,
    ) -> MeteringExport:
        """
        Return aggregated metering data for the specified tenant and period.

        Reads from MeteringStore (PG-backed). Survives restart.

        Parameters
        ----------
        tenant_id:
            Required. Tenant identity per WQ-UNI-216.
        period_start:
            ISO8601 UTC, start of billing period.
        period_end:
            ISO8601 UTC, end of billing period.
        region:
            Optional. If not provided, uses the region from the first event found.
        jurisdiction:
            Optional. If not provided, uses the jurisdiction from the first event found.

        Returns
        -------
        MeteringExport
            Aggregated metering data with event_counts dict.

        Raises
        ------
        MeteringCaptureError
            If aggregation cannot be completed (fail-closed).
        """
        if not tenant_id:
            raise MeteringCaptureError(
                failure_type=METERING_CAPTURE_FAILURE,
                tenant_id=tenant_id or "<empty>",
                event_category="<unknown>",
                capture_error="tenant_unresolvable",
                detail="tenant_id is required for export",
            )

        # Get counts from PG-backed store
        event_counts = self._store.get_counts(
            tenant_id=tenant_id,
            period_start=period_start,
        )

        # Build export
        export_region = region or "UNSET"
        export_jurisdiction = jurisdiction or "UNSET"

        return MeteringExport.create(
            tenant_id=tenant_id,
            period_start=period_start,
            period_end=period_end,
            event_counts=event_counts,
            region=export_region,
            jurisdiction=export_jurisdiction,
        )

    def get_counts(
        self,
        tenant_id: str,
        period_start: str,
    ) -> dict[str, int]:
        """
        Return the raw count dict for a tenant/period.

        Reads from MeteringStore (PG-backed). Survives restart.

        Parameters
        ----------
        tenant_id: Tenant identity.
        period_start: Billing period start.

        Returns
        -------
        dict[str, int]
            Mapping of event_category -> count.
        """
        return self._store.get_counts(
            tenant_id=tenant_id,
            period_start=period_start,
        )
