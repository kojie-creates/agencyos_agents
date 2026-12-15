# coding: utf-8
"""
WQ-UNI-410 — LGPD Article 33: Cross-Border Transfer.

Implements LGPD Article 33 cross-border transfer obligations — when a
cross-border transfer of personal data occurs without a valid legal basis
(adequacy decision, SCCs, BCRs, or consent).

Article 33 restricts transfers to countries without adequate protection
unless specific legal bases are established.

Control: UCL-020
Violation type: lgpd_art33_cross_border_violation
Trigger: when cross-border transfer occurs without valid legal basis
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

# Import control violation writer — same guard as art13_transparency.py
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Valid legal bases for cross-border transfer per LGPD Art. 33
# ---------------------------------------------------------------------------

VALID_LEGAL_BASES: frozenset[str] = frozenset({
    "adequate",   # Adequacy decision by ANPD
    "sccs",       # Standard Contractual Clauses
    "bcrs",       # Binding Corporate Rules
    "consent",    # Explicit consent of data subject
})

#: WQ-UNI-204 permitted legal bases for cross-border transfer
PERMITTED_BASES = VALID_LEGAL_BASES


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class CrossBorderTransferError(ValueError):
    """
    Raised when a cross-border transfer validation fails.
    """


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CrossBorderTransferRequest:
    """
    Immutable cross-border transfer request record.

    Fields:
        transfer_id               — Unique identifier; UUID4 string
        origin_jurisdiction       — Source jurisdiction of the data
        destination_jurisdiction  — Destination country/jurisdiction
        legal_basis              — Legal basis for the transfer
        data_subject_id          — Data subject whose data is transferred
        data_categories          — Categories of personal data transferred
        transfer_volume          — Approximate volume of records transferred
        trace_id                 — Runtime trace identifier for audit binding
        initiated_at             — ISO8601 UTC when transfer was initiated
    """
    transfer_id: str
    origin_jurisdiction: str
    destination_jurisdiction: str
    legal_basis: str
    data_subject_id: str
    data_categories: tuple[str, ...]
    transfer_volume: int
    trace_id: str
    initiated_at: str

    def to_dict(self) -> dict:
        return {
            "transfer_id": self.transfer_id,
            "origin_jurisdiction": self.origin_jurisdiction,
            "destination_jurisdiction": self.destination_jurisdiction,
            "legal_basis": self.legal_basis,
            "data_subject_id": self.data_subject_id,
            "data_categories": list(self.data_categories),
            "transfer_volume": self.transfer_volume,
            "trace_id": self.trace_id,
            "initiated_at": self.initiated_at,
        }


@dataclass(frozen=True)
class CrossBorderTransferRecord:
    """
    Immutable cross-border transfer validation record.

    Fields:
        transfer_id               — Reference to the transfer request
        destination_jurisdiction  — Destination country/jurisdiction
        legal_basis              — Legal basis claimed for the transfer
        valid_basis              — True if legal_basis is permitted
        violation_emitted        — True if a control violation was emitted
        trace_id                 — Runtime trace identifier
        validated_at             — ISO8601 UTC when validation occurred
    """
    transfer_id: str
    destination_jurisdiction: str
    legal_basis: str
    valid_basis: bool
    violation_emitted: bool
    trace_id: str
    validated_at: str

    def to_dict(self) -> dict:
        return {
            "transfer_id": self.transfer_id,
            "destination_jurisdiction": self.destination_jurisdiction,
            "legal_basis": self.legal_basis,
            "valid_basis": self.valid_basis,
            "violation_emitted": self.violation_emitted,
            "trace_id": self.trace_id,
            "validated_at": self.validated_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class CrossBorderTransferEngine:
    """
    LGPD Art. 33 Cross-Border Transfer validation engine.

    Responsibilities:
      - validate_transfer(): Validate that a cross-border transfer has a
        permitted legal basis. Emits a control violation when no valid
        legal basis is present.

    Thread-safe. All state is held in the instance; no external persistence.

    Control traceability:
      - control_id: UCL-020
      - violation_type: lgpd_art33_cross_border_violation
      - rule_id: lgpd-art33-no-legal-basis
    """

    CONTROL_ID = "UCL-020"
    VIOLATION_TYPE = "lgpd_art33_cross_border_violation"
    RULE_ID = "lgpd-art33-no-legal-basis"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None

    def _emit_violation(
        self,
        transfer_id: str,
        destination_jurisdiction: str,
        detected_at: str,
    ) -> None:
        """
        Emit a ControlViolationRecord when transfer lacks valid legal basis.

        Args:
            transfer_id               — The transfer that violated requirements
            destination_jurisdiction — Destination country/jurisdiction
            detected_at              — ISO8601 UTC timestamp
        """
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id=self.RULE_ID,
            actor_id=destination_jurisdiction,
            violation_type=self.VIOLATION_TYPE,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="WQ-UNI-410: LGPD Art. 33 cross-border violation — Engineering owns downstream remediation",
        )
        trace_id = f"art33-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def validate_transfer(
        self,
        transfer_id: str,
        destination_jurisdiction: str,
        legal_basis: str,
        data_subject_id: str,
        data_categories: tuple[str, ...],
        transfer_volume: int,
        trace_id: str,
    ) -> CrossBorderTransferRecord:
        """
        Validate a cross-border transfer against LGPD Art. 33 requirements.

        If legal_basis is one of ("adequate", "sccs", "bcrs", "consent"),
        the transfer is compliant and no violation is emitted.

        Otherwise, a control violation is emitted and the record reflects
        the invalid basis.

        Args:
            transfer_id               — Unique identifier for this transfer
            destination_jurisdiction  — Destination country/jurisdiction
            legal_basis             — Claimed legal basis for the transfer
            data_subject_id         — Data subject whose data is transferred
            data_categories         — Categories of personal data transferred
            transfer_volume         — Approximate volume of records transferred
            trace_id                — Runtime trace identifier

        Returns:
            CrossBorderTransferRecord with validation result
        """
        with self._lock:
            validated_at = datetime.now(timezone.utc).isoformat()

            if legal_basis in VALID_LEGAL_BASES:
                # Compliant path — valid legal basis, no violation
                return CrossBorderTransferRecord(
                    transfer_id=transfer_id,
                    destination_jurisdiction=destination_jurisdiction,
                    legal_basis=legal_basis,
                    valid_basis=True,
                    violation_emitted=False,
                    trace_id=trace_id,
                    validated_at=validated_at,
                )
            else:
                # Violation path — no valid legal basis
                self._emit_violation(transfer_id, destination_jurisdiction, validated_at)

                return CrossBorderTransferRecord(
                    transfer_id=transfer_id,
                    destination_jurisdiction=destination_jurisdiction,
                    legal_basis=legal_basis,
                    valid_basis=False,
                    violation_emitted=True,
                    trace_id=trace_id,
                    validated_at=validated_at,
                )
