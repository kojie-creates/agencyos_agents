"""
Ontario Bill 194 — IPC Commissioner Oversight Surface.

WQ-UNI-2968

Net-new module (no upstream wrapper).
Control ID: BILL194-IPC-OVERSIGHT
PENDING_PROCLAMATION: False
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.canada.ontario.bill_194.schema import OntarioApplicabilityContext

PENDING_PROCLAMATION: bool = False

CONTROL_ID = "BILL194-IPC-OVERSIGHT"


@dataclass(frozen=True)
class ComplianceResult:
    """Result of an IPC oversight evaluation."""

    compliant: bool
    reason: str = ""


@dataclass(frozen=True)
class IPCOrderRecord:
    """
    Record of an IPC order issued to an institution.

    Fields:
        order_id             — Unique identifier for the IPC order.
        issued_at            — ISO8601 UTC when the order was issued.
        deadline             — ISO8601 UTC compliance deadline.
        subject_institution  — Institution to which the order was directed.
    """

    order_id: str
    issued_at: str
    deadline: str
    subject_institution: str


@dataclass(frozen=True)
class AuditReadinessRecord:
    """
    Audit readiness state for an institution.

    Fields:
        institution_id       — Unique identifier for the institution.
        audit_log_available  — True if audit logs are available to the IPC.
        records_accessible   — True if records are accessible for IPC review.
    """

    institution_id: str
    audit_log_available: bool
    records_accessible: bool


class IPCOversightSurface:
    """
    Bill 194 IPC Commissioner Oversight evaluation surface.

    Covers two oversight dimensions:
      1. Audit readiness — institutions must maintain audit logs and accessible records.
      2. Order compliance — institutions must comply with IPC orders by their deadlines.

    Args:
        control_writer — optional ControlViolationWriter for emitting violations.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def evaluate_audit_readiness(
        self,
        institution_id: str,
        audit_log_available: bool,
        records_accessible: bool,
        context: OntarioApplicabilityContext,
    ) -> ComplianceResult:
        """
        Evaluate whether the institution is audit-ready for IPC oversight.

        Compliant when both audit_log_available and records_accessible are True.
        Violation when either is False.
        """
        if not audit_log_available and not records_accessible:
            reason = (
                f"BILL194-IPC-OVERSIGHT: Institution '{institution_id}' is not audit-ready — "
                f"audit log unavailable and records inaccessible."
            )
            self._emit_violation(institution_id, reason, "audit-readiness-fail")
            return ComplianceResult(compliant=False, reason=reason)

        if not audit_log_available:
            reason = (
                f"BILL194-IPC-OVERSIGHT: Institution '{institution_id}' is not audit-ready — "
                f"audit log unavailable."
            )
            self._emit_violation(institution_id, reason, "audit-log-unavailable")
            return ComplianceResult(compliant=False, reason=reason)

        if not records_accessible:
            reason = (
                f"BILL194-IPC-OVERSIGHT: Institution '{institution_id}' is not audit-ready — "
                f"records inaccessible."
            )
            self._emit_violation(institution_id, reason, "records-inaccessible")
            return ComplianceResult(compliant=False, reason=reason)

        return ComplianceResult(compliant=True, reason="")

    def evaluate_order_compliance(
        self,
        institution_id: str,
        order_id: str,
        order_complied: bool,
        context: OntarioApplicabilityContext,
    ) -> ComplianceResult:
        """
        Evaluate whether the institution has complied with an IPC order.

        Compliant when order_complied=True.
        Violation when order_complied=False.
        """
        if order_complied:
            return ComplianceResult(compliant=True, reason="")

        reason = (
            f"BILL194-IPC-OVERSIGHT: Institution '{institution_id}' has not complied "
            f"with IPC order '{order_id}'."
        )
        self._emit_violation(institution_id, reason, f"order-non-compliance-{order_id}")
        return ComplianceResult(compliant=False, reason=reason)

    def _emit_violation(
        self,
        institution_id: str,
        reason: str,
        rule_suffix: str,
    ) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        import uuid
        from datetime import datetime, timezone

        record = ControlViolationRecord(
            control_id=CONTROL_ID,
            rule_id=f"bill194-ipc-oversight-{rule_suffix}",
            actor_id=institution_id,
            violation_type="bill194_ipc_oversight_violation",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "Ontario Bill 194: Institutions are subject to IPC oversight and must "
                "maintain audit readiness and comply with IPC orders."
            ),
        )
        trace_id = f"bill194-ipc-oversight-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)
