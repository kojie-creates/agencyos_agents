"""
WQ-UNI-091 — HIPAA Individual Disclosure Accounting Interface.

Implements an individual disclosure accounting interface satisfying HIPAA
45 CFR §164.528. Covered entities must provide individuals with an accounting
of disclosures of their PHI made in the prior six years.

Depends on: WQ-UNI-012 (US Health Compliance Layer — closed)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in outputs.
  4. Each PHIDisclosureRecord carries a unique disclosure_id and ISO8601
     disclosed_at timestamp — no record is accepted without both.
  5. Records are filtered to the individual_id of the requesting individual —
     no other individual's records are ever included in an accounting report.
  6. Period filtering is inclusive on both ends (period_start <= disclosed_at
     <= period_end).
  7. HIPAA §164.528 requires a 6-year retention lookback — callers must not
     prune records within the 6-year window. The engine does not enforce
     deletion but will never exclude in-window records from accounting.
  8. All generated reports carry a generated_at ISO8601 UTC timestamp.

§164.528 Retention Requirement:
  Covered entities must retain documentation of disclosures for 6 years from
  the date of the disclosure or the date the document was last in effect,
  whichever is later. This engine records all disclosures and supports
  6-year lookback queries. Callers are responsible for not deleting records
  within the 6-year retention window.

Integration:
  - Designed for use alongside ImmutableEventLog (UCL-014/UCL-015).
  - HIPAA-AI framework reference: framework_id="HIPAA-AI" (WQ-UNI-003).
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, TYPE_CHECKING

# WQ-UNI-431: ControlViolationWriter integration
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

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine


# ---------------------------------------------------------------------------
# Disclosure type registry
# ---------------------------------------------------------------------------

class DisclosureType(str, enum.Enum):
    """
    Enumeration of PHI disclosure types under 45 CFR §164.528.

    TREATMENT       — Disclosure for treatment purposes (§164.502(a)(1)(ii)).
    PAYMENT         — Disclosure for payment purposes.
    OPERATIONS      — Disclosure for health care operations.
    LAW_ENFORCEMENT — Disclosure to law enforcement (§164.512(f)).
    PUBLIC_HEALTH   — Disclosure for public health activities (§164.512(b)).
    RESEARCH        — Disclosure for research (§164.512(i)).
    JUDICIAL        — Disclosure for judicial/administrative proceedings
                      (§164.512(e)).
    OTHER           — Any other disclosure type not covered above.

    Note: Disclosures for treatment, payment, and operations to the
    individual are generally not required to be included in the accounting
    (§164.528(a)(1)(i)), but this engine records all types for completeness;
    callers may filter as needed for the specific accounting context.
    """

    TREATMENT = "treatment"
    PAYMENT = "payment"
    OPERATIONS = "operations"
    LAW_ENFORCEMENT = "law_enforcement"
    PUBLIC_HEALTH = "public_health"
    RESEARCH = "research"
    JUDICIAL = "judicial"
    OTHER = "other"


# ---------------------------------------------------------------------------
# Core record types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PHIDisclosureRecord:
    """
    Immutable record of a single PHI disclosure event.

    HIPAA §164.528 requires covered entities to retain documentation of
    disclosures for 6 years. Each record captures the who, what, when,
    why, and regulatory basis of the disclosure.

    Fields:
        disclosure_id:    Unique identifier for this disclosure event (uuid4).
        individual_id:    Opaque identifier of the individual whose PHI was
                          disclosed. No PHI stored — identifier only.
        recipient:        Name or description of the entity that received the PHI.
        disclosure_type:  DisclosureType classifying the nature of the disclosure.
        phi_description:  Description of the PHI disclosed (not the PHI itself).
        disclosed_at:     ISO8601 UTC timestamp of when the disclosure occurred.
        purpose:          Plain-text purpose of the disclosure.
        regulatory_basis: The regulatory basis authorising the disclosure
                          (e.g. "45 CFR §164.512(f) — law enforcement").
    """

    disclosure_id: str
    individual_id: str
    recipient: str
    disclosure_type: DisclosureType
    phi_description: str
    disclosed_at: str
    purpose: str
    regulatory_basis: str

    def to_dict(self) -> dict:
        return {
            "disclosure_id": self.disclosure_id,
            "individual_id": self.individual_id,
            "recipient": self.recipient,
            "disclosure_type": self.disclosure_type.value,
            "phi_description": self.phi_description,
            "disclosed_at": self.disclosed_at,
            "purpose": self.purpose,
            "regulatory_basis": self.regulatory_basis,
        }


@dataclass(frozen=True)
class DisclosureAccountingReport:
    """
    Immutable report of PHI disclosures for a specific individual and period.

    Generated in response to an individual's request under 45 CFR §164.528.
    Contains all disclosure records for the individual within the requested
    period (up to 6 years per §164.528(b)(1)).

    Fields:
        individual_id:  Opaque identifier of the requesting individual.
        records:        List of PHIDisclosureRecord within the requested period.
        period_start:   ISO8601 UTC start of the accounting period (inclusive).
        period_end:     ISO8601 UTC end of the accounting period (inclusive).
        generated_at:   ISO8601 UTC timestamp when this report was generated.
    """

    individual_id: str
    records: list[PHIDisclosureRecord]
    period_start: str
    period_end: str
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "individual_id": self.individual_id,
            "records": [r.to_dict() for r in self.records],
            "period_start": self.period_start,
            "period_end": self.period_end,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class DisclosureRecordError(ValueError):
    """
    Raised when a PHIDisclosureRecord fails validation.

    Attributes:
        field:   The field that failed validation.
        reason:  Human-readable explanation.
    """

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        self.reason = reason
        super().__init__(f"Invalid PHIDisclosureRecord field '{field}': {reason}")


class AccountingPeriodError(ValueError):
    """
    Raised when an accounting period is invalid (e.g. end before start, or
    period exceeds the 6-year HIPAA §164.528 lookback limit).
    """


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

_SIX_YEAR_DAYS = 365 * 6 + 1  # 6 years including one leap year


def _validate_record(record: PHIDisclosureRecord) -> None:
    """
    Validate a PHIDisclosureRecord before it is stored.

    Raises:
        DisclosureRecordError if any required field is empty or malformed.
    """
    if not record.disclosure_id or not record.disclosure_id.strip():
        raise DisclosureRecordError("disclosure_id", "must not be empty")
    if not record.individual_id or not record.individual_id.strip():
        raise DisclosureRecordError("individual_id", "must not be empty")
    if not record.recipient or not record.recipient.strip():
        raise DisclosureRecordError("recipient", "must not be empty")
    if not record.phi_description or not record.phi_description.strip():
        raise DisclosureRecordError("phi_description", "must not be empty")
    if not record.disclosed_at or not record.disclosed_at.strip():
        raise DisclosureRecordError("disclosed_at", "must not be empty")
    if not record.purpose or not record.purpose.strip():
        raise DisclosureRecordError("purpose", "must not be empty")
    if not record.regulatory_basis or not record.regulatory_basis.strip():
        raise DisclosureRecordError("regulatory_basis", "must not be empty")
    # Validate ISO8601 parse
    try:
        datetime.fromisoformat(record.disclosed_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DisclosureRecordError(
            "disclosed_at", f"must be a valid ISO8601 datetime: {exc}"
        ) from exc


def _parse_iso(ts: str) -> datetime:
    """Parse an ISO8601 string to a timezone-aware datetime."""
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class HIPAADisclosureAccountingEngine:
    """
    Records and retrieves PHI disclosure accounting data per 45 CFR §164.528.

    Covered entities must provide individuals with an accounting of disclosures
    of their PHI upon request. This engine supports:
      - Recording individual PHI disclosure events.
      - Generating an accounting report for a given individual and time period.
      - Listing all disclosures for a given individual.

    HIPAA §164.528 Retention Requirement:
        Covered entities must retain documentation of disclosures for 6 years
        from the date of the disclosure or the date the document was last in
        effect, whichever is later. Callers must NOT purge records within the
        6-year retention window. The engine does not enforce deletion policy
        but will never exclude in-window records from a valid accounting query.

    Thread safety:
        All public methods are thread-safe via an internal lock.

    Storage:
        In-memory only. No persistence layer — matching the ComplianceStore
        pattern established by WQ-UNI-090.

    Integration:
        Designed to complement ImmutableEventLog (UCL-014/UCL-015). Callers
        may cross-reference disclosure_id values with audit log entries.
    """

    def __init__(self, control_writer: Optional["ControlViolationWriter"] = None, incident_engine: Optional["IncidentResponseEngine"] = None) -> None:
        self._lock = threading.Lock()
        self._records: List[PHIDisclosureRecord] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        individual_id: str,
        violation_type: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for disclosure accounting violations (WQ-UNI-431)."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id="UCL-041",
            rule_id="hipaa-disclosure-accounting-gap",
            actor_id=individual_id,
            violation_type=violation_type,
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis="role_descriptions.md: Engineering owns HIPAA disclosure accounting implementation; UCL-041 fires when disclosure record is not created within the required period",
        )
        trace_id = f"hipaa-disclosure-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)

    def record_disclosure(self, record: PHIDisclosureRecord) -> str:
        """
        Validate and store a PHI disclosure record.

        Args:
            record: A fully-specified PHIDisclosureRecord.

        Returns:
            The disclosure_id of the stored record.

        Raises:
            DisclosureRecordError: If any required field is empty or malformed.
        """
        _validate_record(record)
        with self._lock:
            self._records.append(record)
        return record.disclosure_id

    def get_accounting(
        self,
        individual_id: str,
        period_start: str,
        period_end: str,
    ) -> DisclosureAccountingReport:
        """
        Generate an accounting of PHI disclosures for an individual.

        Returns all disclosure records for the given individual_id where
        disclosed_at falls within [period_start, period_end] inclusive.

        HIPAA §164.528(b)(1) limits the accounting lookback to 6 years. This
        engine enforces that the requested period does not exceed 6 years.

        Args:
            individual_id:  Opaque identifier of the requesting individual.
            period_start:   ISO8601 UTC start of the accounting period (inclusive).
            period_end:     ISO8601 UTC end of the accounting period (inclusive).

        Returns:
            A DisclosureAccountingReport for the individual and period.

        Raises:
            AccountingPeriodError: If period_end < period_start, or the period
                                   exceeds the 6-year §164.528 lookback limit.
            ValueError: If period_start or period_end cannot be parsed as ISO8601.
        """
        start_dt = _parse_iso(period_start)
        end_dt = _parse_iso(period_end)

        if end_dt < start_dt:
            raise AccountingPeriodError(
                f"period_end ({period_end}) must not be before period_start ({period_start})"
            )

        period_days = (end_dt - start_dt).days
        if period_days > _SIX_YEAR_DAYS:
            raise AccountingPeriodError(
                f"Requested accounting period ({period_days} days) exceeds the "
                f"HIPAA §164.528 maximum 6-year lookback ({_SIX_YEAR_DAYS} days)"
            )

        with self._lock:
            matching = [
                r for r in self._records
                if r.individual_id == individual_id
                and start_dt <= _parse_iso(r.disclosed_at) <= end_dt
            ]

        return DisclosureAccountingReport(
            individual_id=individual_id,
            records=list(matching),
            period_start=period_start,
            period_end=period_end,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def list_disclosures(self, individual_id: str) -> list[PHIDisclosureRecord]:
        """
        Return all PHI disclosure records for the given individual.

        Returns records in insertion order. Does not apply period filtering.
        Useful for administrative audits and full history retrieval.

        Args:
            individual_id: Opaque identifier of the individual.

        Returns:
            List of PHIDisclosureRecord for the individual. Empty list if none.
        """
        with self._lock:
            return [r for r in self._records if r.individual_id == individual_id]
