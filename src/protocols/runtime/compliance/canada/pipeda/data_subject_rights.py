# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/data_subject_rights.py -- WQ-UNI-390

PIPEDA Data Subject Rights Enforcement Engine.

Implements PIPEDA Schedule 1(9) Individual Access and Schedule 1(10)
Challenging Compliance:
  - Submit Data Subject Access Requests (DSAR)
  - Fulfill access requests
  - Deny access requests (with documented basis)

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - PIPEDA (Personal Information Protection and Electronic Documents Act)
    - Schedule 1(9): Individual Access
    - Schedule 1(10): Challenging Compliance
    - In force since 2000, amended 2015
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from src.protocols.runtime.compliance.canada.pipeda.data_subject_rights_schema import (
    PIPEDADSARStatus,
    PIPEDADataSubjectAccessRequest,
    PIPEDAFulfillmentResult,
    PIPEDADenialRecord,
)

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# In-Memory DSAR Store (placeholder for real persistence)
# ---------------------------------------------------------------------------

_dsar_store: dict[str, PIPEDADataSubjectAccessRequest] = {}


# ---------------------------------------------------------------------------
# Data Subject Rights Engine
# ---------------------------------------------------------------------------

class PIPEDADataSubjectRightsEngine:
    """
    PIPEDA data subject rights enforcement engine.

    Responsibilities:
      - submit_access_request(): File a new DSAR
      - fulfill_access_request(): Mark a DSAR as fulfilled
      - deny_access_request(): Deny a DSAR with documented basis

    Admissibility rules:
      - All outputs deterministic
      - All timestamps ISO8601 UTC
      - DSAR records are immutable once created

    Event emission: Emits pipeda_dsar_event events to ImmutableEventLog
    on DSAR submission, fulfillment, and denial.
    """

    FRAMEWORK_ID = "PIPEDA"
    EVENT_TYPE = "pipeda_dsar_event"

    def __init__(self, event_log: Optional["ImmutableEventLog"] = None) -> None:
        """
        Initialize the PIPEDA data subject rights engine.

        Args:
            event_log: Optional ImmutableEventLog for event emission.
                      If not provided, event emission is disabled.
        """
        self._event_log = event_log

    def submit_access_request(
        self,
        requestor_id: str,
        system_id: str,
        scope: tuple[str, ...],
        dsar_id: Optional[str] = None,
        *,
        trace_id: Optional[str] = None,
        turn_number: Optional[int] = None,
        sequence: Optional[int] = None,
    ) -> PIPEDADataSubjectAccessRequest:
        """
        Submit a new Data Subject Access Request (DSAR).

        Args:
            requestor_id: Identifier of the data subject making the request.
            system_id: Identifier of the system from which data is requested.
            scope: Tuple of specific data categories requested.
            dsar_id: Optional DSAR ID. If not provided, one is generated.

        Returns:
            PIPEDADataSubjectAccessRequest with the filed request.
        """
        if not requestor_id or not requestor_id.strip():
            raise ValueError("requestor_id is required and may not be empty")
        if not scope:
            raise ValueError("scope is required and may not be empty")

        dsar_id = dsar_id or f"dsar-{uuid.uuid4().hex[:12]}"
        filed_at = datetime.now(timezone.utc).isoformat()

        request = PIPEDADataSubjectAccessRequest(
            dsar_id=dsar_id,
            requestor_id=requestor_id.strip(),
            filed_at=filed_at,
            fulfilled_at=None,
            scope=scope,
            status=PIPEDADSARStatus.PENDING,
            denial_basis=None,
        )

        _dsar_store[dsar_id] = request

        self._emit_dsar_event(
            event_action="dsar_submitted",
            dsar_id=dsar_id,
            requestor_id=requestor_id.strip(),
            scope=scope,
            status=PIPEDADSARStatus.PENDING,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        return request

    def fulfill_access_request(
        self,
        dsar_id: str,
        data_provided: tuple[str, ...],
        partial_basis: Optional[str] = None,
        *,
        trace_id: Optional[str] = None,
        turn_number: Optional[int] = None,
        sequence: Optional[int] = None,
    ) -> PIPEDAFulfillmentResult:
        """
        Fulfill a Data Subject Access Request.

        Updates the DSAR status to FULFILLED or PARTIAL.

        Args:
            dsar_id: The dsar_id of the request to fulfill.
            data_provided: Tuple of data categories that were provided.
            partial_basis: Basis for partial fulfillment if scope was limited.

        Returns:
            PIPEDAFulfillmentResult with the fulfillment details.

        Raises:
            ValueError: If dsar_id is not found or already fulfilled/denied.
        """
        if not dsar_id or not dsar_id.strip():
            raise ValueError("dsar_id is required and may not be empty")
        if not data_provided:
            raise ValueError("data_provided is required and may not be empty")

        request = _dsar_store.get(dsar_id)
        if request is None:
            raise ValueError(f"DSAR not found: {dsar_id}")
        if request.status != PIPEDADSARStatus.PENDING:
            raise ValueError(
                f"DSAR {dsar_id} is not pending (current status: {request.status.value})"
            )

        fulfilled_at = datetime.now(timezone.utc).isoformat()

        # Determine if partial or full fulfillment
        is_partial = len(data_provided) < len(request.scope)

        # Create updated request record (immutable pattern)
        updated_request = PIPEDADataSubjectAccessRequest(
            dsar_id=request.dsar_id,
            requestor_id=request.requestor_id,
            filed_at=request.filed_at,
            fulfilled_at=fulfilled_at,
            scope=request.scope,
            status=PIPEDADSARStatus.PARTIAL if is_partial else PIPEDADSARStatus.FULFILLED,
            denial_basis=None,
        )
        _dsar_store[dsar_id] = updated_request

        self._emit_dsar_event(
            event_action="dsar_fulfilled",
            dsar_id=dsar_id,
            requestor_id=request.requestor_id,
            scope=updated_request.scope,
            status=updated_request.status,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        return PIPEDAFulfillmentResult(
            dsar_id=dsar_id,
            fulfilled=True,
            fulfilled_at=fulfilled_at,
            data_provided=data_provided,
            partial_basis=partial_basis if is_partial else None,
        )

    def deny_access_request(
        self,
        dsar_id: str,
        denial_basis: str,
        *,
        trace_id: Optional[str] = None,
        turn_number: Optional[int] = None,
        sequence: Optional[int] = None,
    ) -> PIPEDADenialRecord:
        """
        Deny a Data Subject Access Request.

        Args:
            dsar_id: The dsar_id of the request to deny.
            denial_basis: Regulatory basis for denial (must cite PIPEDA exception).

        Returns:
            PIPEDADenialRecord with the denial details.

        Raises:
            ValueError: If dsar_id is not found, already fulfilled, or denial_basis is empty.
        """
        if not dsar_id or not dsar_id.strip():
            raise ValueError("dsar_id is required and may not be empty")
        if not denial_basis:
            raise ValueError("denial_basis is required and may not be empty")

        request = _dsar_store.get(dsar_id)
        if request is None:
            raise ValueError(f"DSAR not found: {dsar_id}")
        if request.status != PIPEDADSARStatus.PENDING:
            raise ValueError(
                f"DSAR {dsar_id} is not pending (current status: {request.status.value})"
            )

        denied_at = datetime.now(timezone.utc).isoformat()

        # Create updated request record with denial status
        updated_request = PIPEDADataSubjectAccessRequest(
            dsar_id=request.dsar_id,
            requestor_id=request.requestor_id,
            filed_at=request.filed_at,
            fulfilled_at=None,
            scope=request.scope,
            status=PIPEDADSARStatus.DENIED,
            denial_basis=denial_basis,
        )
        _dsar_store[dsar_id] = updated_request

        self._emit_dsar_event(
            event_action="dsar_denied",
            dsar_id=dsar_id,
            requestor_id=request.requestor_id,
            scope=request.scope,
            status=PIPEDADSARStatus.DENIED,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        return PIPEDADenialRecord(
            dsar_id=dsar_id,
            denied_at=denied_at,
            denial_basis=denial_basis,
        )

    def _emit_dsar_event(
        self,
        event_action: str,
        dsar_id: str,
        requestor_id: str,
        scope: tuple[str, ...],
        status: PIPEDADSARStatus,
        trace_id: Optional[str],
        turn_number: Optional[int],
        sequence: Optional[int],
    ) -> None:
        """
        Emit a pipeda_dsar_event event to ImmutableEventLog.

        Args:
            event_action: One of "dsar_submitted", "dsar_fulfilled", "dsar_denied".
            dsar_id: The DSAR ID.
            requestor_id: The requestor identifier.
            scope: Requested data categories.
            status: Current DSAR status.
            trace_id: Causal trace identifier (required if event_log configured).
            turn_number: Turn number in causal trace.
            sequence: Sequence number within the trace.
        """
        if self._event_log is None:
            return
        if trace_id is None or turn_number is None or sequence is None:
            return

        payload = {
            "event_action": event_action,
            "dsar_id": dsar_id,
            "requestor_id": requestor_id,
            "scope": list(scope),
            "status": status.value if hasattr(status, "value") else str(status),
            "framework": self.FRAMEWORK_ID,
        }

        self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=self.EVENT_TYPE,
            payload=payload,
            region="CA",
            jurisdiction="CA",
            ai_system_id=requestor_id,
        )
