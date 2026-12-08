"""
Metering Models — WQ-UNI-218
============================
Metering event and export dataclasses for the OBEXGATE usage metering framework.

Governing Rule:
  OBEXGATE metering records what the system does, not what the system decides.
  Metering captures event counts per tenant per period for billing surface export.
  Metering does not compute billing amounts, does not enforce tier limits,
  does not store payload content, and does not emit metering data outside the
  defined export surface.

Hard lines:
  - OBEXGATE metering does NOT compute billing amounts — billing is the consumer's computation.
  - OBEXGATE metering does NOT enforce tier limits — WQ-UNI-217 tier enforcement owns limit enforcement.
  - OBEXGATE metering does NOT expose governance payload content to the billing export surface.
  - OBEXGATE metering does NOT use global metering buckets — all metering is tenant-scoped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
import uuid


# ---------------------------------------------------------------------------
# Typed failure constant (WQ-UNI-218 §6)
# ---------------------------------------------------------------------------

METERING_CAPTURE_FAILURE: str = "METERING_CAPTURE_FAILURE"


class MeteringStoreError(RuntimeError):
    """
    Raised when MeteringStore encounters a persistent failure.

    Base: RuntimeError (per MeteringCaptureError precedent).

    WQ-UNI-3178: Separated from MeteringCaptureError because MeteringStore
    failures originate from the persistence layer (PG connection, timeout,
    constraint violation) rather than business-logic capture failures.
    """


class MeteringCaptureError(RuntimeError):
    """
    Raised when metering cannot confirm event capture.

    Base: RuntimeError (per UNCONSTRUCTABLE_* exception precedent in
    consequence_ownership_contract.md).

    Fail-closed: metering that cannot confirm event capture blocks the
    action, does not proceed silently.

    Carried attributes:
        failure_type: always "METERING_CAPTURE_FAILURE"
        tenant_id: tenant that could not be metered
        event_category: category that could not be captured
        capture_error: specific error string
        detail: human-readable detail
    """

    def __init__(
        self,
        failure_type: str,
        tenant_id: str,
        event_category: str,
        capture_error: str,
        detail: str,
    ) -> None:
        """
        Initialize MeteringCaptureError.

        Parameters
        ----------
        failure_type: Always "METERING_CAPTURE_FAILURE".
        tenant_id: Tenant that could not be metered.
        event_category: Category that could not be captured.
        capture_error: Specific error string.
        detail: Human-readable detail.
        """
        self.failure_type = failure_type
        self.tenant_id = tenant_id
        self.event_category = event_category
        self.capture_error = capture_error
        self.detail = detail
        super().__init__(
            f"METERING_CAPTURE_FAILURE: tenant_id={tenant_id!r}, "
            f"event_category={event_category!r}, capture_error={capture_error!r}, "
            f"detail={detail!r}"
        )


# ---------------------------------------------------------------------------
# Metering event types (canonical strings for EventType enum)
# ---------------------------------------------------------------------------

# --- WQ-UNI-218: Usage metering category ---
METERING_ADMISSION = "metering_admission"
METERING_ENFORCEMENT = "metering_enforcement"
METERING_VIOLATION = "metering_violation"
METERING_VERIFICATION = "metering_verification"
METERING_EGRESS = "metering_egress"
METERING_CAPTURE_FAILURE = "metering_capture_failure"

# All metering event types
METERING_EVENT_TYPES = frozenset({
    METERING_ADMISSION,
    METERING_ENFORCEMENT,
    METERING_VIOLATION,
    METERING_VERIFICATION,
    METERING_EGRESS,
    METERING_CAPTURE_FAILURE,
})

# Metering event categories
METERING_CATEGORY_ADMISSION = "admission"
METERING_CATEGORY_ENFORCEMENT = "enforcement"
METERING_CATEGORY_VIOLATION = "violation"
METERING_CATEGORY_VERIFICATION = "verification"
METERING_CATEGORY_EGRESS = "egress"

METERING_CATEGORIES = frozenset({
    METERING_CATEGORY_ADMISSION,
    METERING_CATEGORY_ENFORCEMENT,
    METERING_CATEGORY_VIOLATION,
    METERING_CATEGORY_VERIFICATION,
    METERING_CATEGORY_EGRESS,
})


@dataclass(frozen=True)
class MeteringEvent:
    """
    Metering event record — immutable once written.

    Attributes:
        event_id: uuid4, set at write time.
        tenant_id: required, non-empty — tenant resolution per WQ-UNI-216.
        event_category: one of: admission, enforcement, violation, verification, egress.
        canonical_event_type: from EventType enum (e.g. "metering_enforcement").
        count: incremented count for this event category in the period.
        period_start: ISO8601 UTC — start of billing period.
        period_end: ISO8601 UTC — end of billing period.
        trace_id: causal trace reference, from causal_trace_schema.
        timestamp: ISO8601 UTC, set at write time.
        region: required — per WQ-UNI-204, per-record region binding.
        jurisdiction: required — per WQ-UNI-204, per-record jurisdiction binding.
        workflow_id: present if action originated from a work item.
        enforcement_decision: present for enforcement category: ALLOWED/BLOCKED_HARD/etc.
        control_id: present for violation category: the control that was violated.
    """
    event_id: str
    tenant_id: str
    event_category: str
    canonical_event_type: str
    count: int
    period_start: str
    period_end: str
    trace_id: str
    timestamp: str
    region: str
    jurisdiction: str
    workflow_id: Optional[str] = None
    enforcement_decision: Optional[str] = None
    control_id: Optional[str] = None

    def __post_init__(self) -> None:
        if self.event_category not in METERING_CATEGORIES:
            raise ValueError(
                f"event_category must be one of {sorted(METERING_CATEGORIES)}, "
                f"got {self.event_category!r}"
            )
        if not self.tenant_id:
            raise ValueError("tenant_id is required and must be non-empty")
        if not self.region:
            raise ValueError("region is required and must be non-empty")
        if not self.jurisdiction:
            raise ValueError("jurisdiction is required and must be non-empty")

    @staticmethod
    def create(
        tenant_id: str,
        event_category: str,
        canonical_event_type: str,
        period_start: str,
        period_end: str,
        trace_id: str,
        region: str,
        jurisdiction: str,
        count: int = 1,
        workflow_id: Optional[str] = None,
        enforcement_decision: Optional[str] = None,
        control_id: Optional[str] = None,
    ) -> MeteringEvent:
        """
        Factory to create a new MeteringEvent with auto-generated event_id and timestamp.

        Parameters
        ----------
        tenant_id: Required, non-empty.
        event_category: One of the five metering categories.
        canonical_event_type: The event type string from EventType enum.
        period_start: ISO8601 UTC, start of billing period.
        period_end: ISO8601 UTC, end of billing period.
        trace_id: Causal trace reference.
        region: Required per WQ-UNI-204.
        jurisdiction: Required per WQ-UNI-204.
        count: Event count (default 1).
        workflow_id: Optional work item reference.
        enforcement_decision: Optional enforcement decision (for enforcement category).
        control_id: Optional control ID (for violation category).
        """
        return MeteringEvent(
            event_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            event_category=event_category,
            canonical_event_type=canonical_event_type,
            count=count,
            period_start=period_start,
            period_end=period_end,
            trace_id=trace_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=region,
            jurisdiction=jurisdiction,
            workflow_id=workflow_id,
            enforcement_decision=enforcement_decision,
            control_id=control_id,
        )

    def to_payload(self) -> dict[str, Any]:
        """Return the payload dict for ImmutableEventLog emission."""
        payload: dict[str, Any] = {
            "event_id": self.event_id,
            "tenant_id": self.tenant_id,
            "event_category": self.event_category,
            "canonical_event_type": self.canonical_event_type,
            "count": self.count,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "trace_id": self.trace_id,
            "timestamp": self.timestamp,
            "region": self.region,
            "jurisdiction": self.jurisdiction,
        }
        if self.workflow_id is not None:
            payload["workflow_id"] = self.workflow_id
        if self.enforcement_decision is not None:
            payload["enforcement_decision"] = self.enforcement_decision
        if self.control_id is not None:
            payload["control_id"] = self.control_id
        return payload


@dataclass(frozen=True)
class MeteringExport:
    """
    Billing export record — read-only once emitted.

    Attributes:
        tenant_id: required.
        period_start: ISO8601 UTC.
        period_end: ISO8601 UTC.
        export_timestamp: ISO8601 UTC — when export was generated.
        event_counts: mapping of event_category -> count.
        total_events: sum of all event_counts.
        region: required per WQ-UNI-204.
        jurisdiction: required per WQ-UNI-204.
        metadata: optional: workflow_id breakdown, enforcement_decision breakdown.
    """
    tenant_id: str
    period_start: str
    period_end: str
    export_timestamp: str
    event_counts: dict[str, int]
    total_events: int
    region: str
    jurisdiction: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.tenant_id:
            raise ValueError("tenant_id is required and must be non-empty")
        if not self.region:
            raise ValueError("region is required and must be non-empty")
        if not self.jurisdiction:
            raise ValueError("jurisdiction is required and must be non-empty")

    @staticmethod
    def create(
        tenant_id: str,
        period_start: str,
        period_end: str,
        event_counts: dict[str, int],
        region: str,
        jurisdiction: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> MeteringExport:
        """
        Factory to create a new MeteringExport with auto-generated export_timestamp.

        Parameters
        ----------
        tenant_id: Required.
        period_start: ISO8601 UTC, start of billing period.
        period_end: ISO8601 UTC, end of billing period.
        event_counts: Mapping of event_category -> count.
        region: Required per WQ-UNI-204.
        jurisdiction: Required per WQ-UNI-204.
        metadata: Optional additional metadata.
        """
        total = sum(event_counts.values())
        return MeteringExport(
            tenant_id=tenant_id,
            period_start=period_start,
            period_end=period_end,
            export_timestamp=datetime.now(timezone.utc).isoformat(),
            event_counts=dict(event_counts),
            total_events=total,
            region=region,
            jurisdiction=jurisdiction,
            metadata=dict(metadata) if metadata else {},
        )