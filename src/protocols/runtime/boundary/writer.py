"""
Boundary enforcement writer — WQ-268 / WQ-UNI-279.

Writes boundary_check events to the ImmutableEventLog.
All exceptions are caught and logged (fire-and-forget).

WQ-UNI-279: adds bind_vendor_attestation() and emit_vendor_drift_events()
to bind vendor crypto attestation records to a boundary contract and surface
supply-chain crypto drift as runtime signals.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import List, Optional

from src.protocols.runtime.boundary.schema import BoundaryCheckRecord, BoundaryVerdict
from src.protocols.runtime.boundary.vendor_crypto_attestation import (
    VendorAttestationRegistry,
    VendorCryptoDriftEvent,
)
from src.protocols.runtime.compliance.audit_markers import must_emit
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

_log = logging.getLogger(__name__)

_EVENT_TYPE = "boundary_check"


class BoundaryEnforcementWriter:
    """
    Writes BoundaryCheckRecord events to an ImmutableEventLog.

    Constructor injection: caller supplies the event log instance.
    All write failures are caught and logged — never re-raised.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        vendor_registry: Optional[VendorAttestationRegistry] = None,
    ) -> None:
        self._event_log = event_log
        self._vendor_registry = vendor_registry

    @must_emit("boundary_check")
    def write(self, record: BoundaryCheckRecord) -> None:
        """
        Persist a BoundaryCheckRecord as a boundary_check event.

        Fire-and-forget: exceptions are caught and logged.

        Args:
            record: BoundaryCheckRecord to persist.
        """
        try:
            payload = {
                "decision_id": record.decision_id,
                "boundary_type": record.boundary_type,
                "verdict": record.verdict.value,
                "detail": record.detail,
                "checked_at": record.checked_at.isoformat(),
            }
            self._event_log.append_event(
                trace_id=record.decision_id,
                turn_number=0,
                sequence=0,
                event_type=_EVENT_TYPE,
                payload=payload,
                region="global",
                jurisdiction="internal",
                ai_system_id="obexgate",
            )
        except Exception:
            _log.exception(
                "BoundaryEnforcementWriter: failed to write boundary_check for decision_id=%r",
                record.decision_id,
            )

    def record_check(
        self,
        decision_id: str,
        boundary_type: str,
        verdict: BoundaryVerdict,
        detail: str | None = None,
        checked_at: datetime | None = None,
    ) -> BoundaryCheckRecord:
        """
        Convenience method: build a BoundaryCheckRecord and write it.

        Returns the record for caller use (e.g. tagging or trace enrichment).
        Timestamp defaults to UTC now if not provided.
        """
        if checked_at is None:
            checked_at = datetime.now(timezone.utc)
        rec = BoundaryCheckRecord(
            decision_id=decision_id,
            boundary_type=boundary_type,
            verdict=verdict,
            detail=detail,
            checked_at=checked_at,
        )
        self.write(rec)
        return rec

    # ------------------------------------------------------------------
    # WQ-UNI-279: Vendor crypto attestation binding
    # ------------------------------------------------------------------

    def bind_vendor_attestation(self, boundary_id: str, vendor_id: str) -> None:
        """
        Bind a vendor's cryptographic attestation record to this boundary contract.

        Delegates to the VendorAttestationRegistry supplied at construction time.

        Parameters
        ----------
        boundary_id:
            Identifier of the boundary contract. Must be a non-empty string.
        vendor_id:
            Vendor identifier to bind. Must be registered in the vendor registry.

        Raises
        ------
        RuntimeError
            If no VendorAttestationRegistry was supplied at construction time.
        ValueError
            Propagated from VendorAttestationRegistry when boundary_id is empty
            or vendor_id is not registered.
        """
        if self._vendor_registry is None:
            raise RuntimeError(
                "bind_vendor_attestation: BoundaryEnforcementWriter was constructed "
                "without a VendorAttestationRegistry. Supply one at construction time."
            )
        self._vendor_registry.bind_vendor_attestation(boundary_id, vendor_id)

    def emit_vendor_drift_events(
        self, boundary_id: Optional[str] = None
    ) -> List[VendorCryptoDriftEvent]:
        """
        Return VendorCryptoDriftEvent instances for vendors with crypto drift.

        If boundary_id is provided, only vendors bound to that boundary are
        evaluated. If None, all registered vendors are evaluated.

        Returns
        -------
        list[VendorCryptoDriftEvent]
            Empty list when no drift is detected or no registry is configured.
        """
        if self._vendor_registry is None:
            return []
        return self._vendor_registry.emit_vendor_drift_events(boundary_id=boundary_id)
