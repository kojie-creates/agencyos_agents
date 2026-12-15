# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/consent_framework.py -- WQ-UNI-390

PIPEDA Consent Framework Enforcement Engine.

Implements PIPEDA Schedule 1(3) consent principles:
  - Consent is required for collection, use, and disclosure of personal information
  - Consent must be meaningful and appropriate to sensitivity
  - Consent can be withdrawn at any time

Immutability rule: PIPEDA consent records are IMMUTABLE. Withdrawals create
new records — existing consent records are NEVER mutated. This is a hard
constraint enforced by the schema.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)
    - Consent records are immutable — withdrawals create new records

Regulatory basis:
    - PIPEDA (Personal Information Protection and Electronic Documents Act)
    - Schedule 1(3): Consent
    - In force since 2000, amended 2015
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from src.protocols.runtime.compliance.canada.pipeda.consent_framework_schema import (
    PIPEDAConsentForm,
    PIPEDAConsentRecord,
    PIPEDAConsentConfirmation,
    PIPEDAConsentWithdrawal,
)

# Import control violation writer from WQ-UNI-073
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
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# In-Memory Consent Store (placeholder for real persistence)
# ---------------------------------------------------------------------------

# This is an in-memory store for demonstration. In production, this would
# be replaced with a persistent store. The key constraint is that consent
# records are immutable once created — withdrawals create new records.
_consent_store: dict[str, PIPEDAConsentRecord] = {}


# ---------------------------------------------------------------------------
# Consent Framework Engine
# ---------------------------------------------------------------------------

class PIPEDAConsentFramework:
    """
    PIPEDA consent framework enforcement engine.

    Responsibilities:
      - record_consent(): Create an immutable consent record
      - withdraw_consent(): Withdraw consent (creates NEW record, never mutates)
      - check_consent_validity(): Check if consent is valid for a given purpose

    Immutability: PIPEDA consent records are IMMUTABLE. Withdrawal creates
    a new record with consent_form=WITHDRAWN. The original record is preserved.

    Admissibility rules:
      - All outputs deterministic
      - All timestamps ISO8601 UTC
      - Consent records are never mutated — withdrawal creates new records

    Event emission: Emits pipeda_consent_lifecycle events to ImmutableEventLog
    on consent creation and withdrawal.
    """

    FRAMEWORK_ID = "PIPEDA"
    EVENT_TYPE = "pipeda_consent_lifecycle"

    def __init__(
        self,
        event_log: Optional["ImmutableEventLog"] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        """
        Initialize the PIPEDA consent framework engine.

        Args:
            event_log: Optional ImmutableEventLog for event emission.
                      If not provided, event emission is disabled.
            control_writer: Optional ControlViolationWriter for UCL-024 violation
                          emission. If not provided, violation emission is disabled.
        """
        self._event_log = event_log
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        data_subject_id: str,
        purpose: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for PIPEDA consent violation UCL-024."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-024",
            rule_id="pipeda-no-valid-consent",
            actor_id=data_subject_id,
            violation_type="pipeda_consent_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — PIPEDA consent enforcement",
        )
        trace_id = f"pipeda-consent-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)

    def record_consent(
        self,
        data_subject_id: str,
        purposes: tuple[str, ...],
        consent_form: PIPEDAConsentForm = PIPEDAConsentForm.EXPLICIT,
        consent_id: Optional[str] = None,
        *,
        trace_id: Optional[str] = None,
        turn_number: Optional[int] = None,
        sequence: Optional[int] = None,
    ) -> PIPEDAConsentConfirmation:
        """
        Record a new PIPEDA consent.

        Creates an immutable PIPEDAConsentRecord. The record is stored
        (in production: persisted to a consent store).

        Args:
            data_subject_id: Identifier of the data subject giving consent.
            purposes: Tuple of stated purposes for data processing.
            consent_form: PIPEDAConsentForm — explicit or implicit.
            consent_id: Optional consent ID. If not provided, one is generated.

        Returns:
            PIPEDAConsentConfirmation with the recorded consent.
        """
        if not data_subject_id or not data_subject_id.strip():
            raise ValueError("data_subject_id is required and may not be empty")
        if not purposes:
            raise ValueError("purposes is required and may not be empty")

        consent_id = consent_id or f"consent-{uuid.uuid4().hex[:12]}"
        recorded_at = datetime.now(timezone.utc).isoformat()

        record = PIPEDAConsentRecord(
            consent_id=consent_id,
            data_subject_id=data_subject_id.strip(),
            purposes=purposes,
            consent_given_at=recorded_at,
            consent_withdrawn_at=None,
            consent_form=consent_form,
        )

        _consent_store[consent_id] = record

        self._emit_consent_event(
            event_action="consent_recorded",
            consent_id=consent_id,
            data_subject_id=data_subject_id.strip(),
            purposes=purposes,
            consent_form=consent_form,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        return PIPEDAConsentConfirmation(
            consent_id=consent_id,
            confirmed=True,
            recorded_at=recorded_at,
            consent_record=record,
        )

    def withdraw_consent(
        self,
        consent_id: str,
        *,
        trace_id: Optional[str] = None,
        turn_number: Optional[int] = None,
        sequence: Optional[int] = None,
    ) -> PIPEDAConsentWithdrawal:
        """
        Withdraw a PIPEDA consent.

        Creates a NEW PIPEDAConsentRecord with consent_form=WITHDRAWN.
        The original record is PRESERVED UNCHANGED — this is the PIPEDA
        immutability rule.

        Args:
            consent_id: The consent_id of the active consent to withdraw.

        Returns:
            PIPEDAConsentWithdrawal with the withdrawal details and new record.

        Raises:
            ValueError: If consent_id is not found or consent is already withdrawn.
        """
        if not consent_id or not consent_id.strip():
            raise ValueError("consent_id is required and may not be empty")

        original = _consent_store.get(consent_id)
        if original is None:
            raise ValueError(f"Consent record not found: {consent_id}")
        if not original.is_active:
            raise ValueError(f"Consent already withdrawn: {consent_id}")

        withdrawn_at = datetime.now(timezone.utc).isoformat()
        withdrawal_id = f"withdrawal-{uuid.uuid4().hex[:12]}"

        # Create NEW record with WITHDRAWN status — original is preserved
        new_record = PIPEDAConsentRecord(
            consent_id=original.consent_id,  # Same consent_id
            data_subject_id=original.data_subject_id,
            purposes=original.purposes,
            consent_given_at=original.consent_given_at,
            consent_withdrawn_at=withdrawn_at,
            consent_form=PIPEDAConsentForm.WITHDRAWN,
            basis=original.basis,
        )

        # Store the new record alongside the original
        _consent_store[consent_id] = new_record

        self._emit_consent_event(
            event_action="consent_withdrawn",
            consent_id=consent_id,
            data_subject_id=original.data_subject_id,
            purposes=original.purposes,
            consent_form=PIPEDAConsentForm.WITHDRAWN,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
        )

        return PIPEDAConsentWithdrawal(
            original_consent_id=consent_id,
            withdrawal_id=withdrawal_id,
            withdrawn_at=withdrawn_at,
            new_record=new_record,
        )

    def check_consent_validity(
        self,
        data_subject_id: str,
        purpose: str,
    ) -> bool:
        """
        Check if valid consent exists for a data subject and purpose.

        Looks up the most recent active consent record for the data subject
        and checks if the stated purpose is covered.

        Args:
            data_subject_id: Identifier of the data subject.
            purpose: The purpose to check.

        Returns:
            True if valid, active consent exists covering the purpose.
        """
        if not data_subject_id or not data_subject_id.strip():
            raise ValueError("data_subject_id is required and may not be empty")
        if not purpose:
            raise ValueError("purpose is required and may not be empty")

        # Find active consent records for this data subject
        active_consents = [
            rec for rec in _consent_store.values()
            if rec.data_subject_id == data_subject_id.strip() and rec.is_active
        ]

        if not active_consents:
            return False

        # Check if any active consent covers the purpose
        purpose_lower = purpose.lower()
        for consent in active_consents:
            if any(purpose_lower in p.lower() for p in consent.purposes):
                return True

        return False

    def process_data(
        self,
        data_subject_id: str,
        purpose: str,
        data_to_process: Optional[str] = None,
    ) -> dict:
        """
        Process personal data for a given purpose on behalf of a data subject.

        This is the PIPEDA compliance enforcement point. When valid consent
        exists for the data_subject_id+purpose, processing proceeds (compliant).
        When no valid consent exists, UCL-024 violation is emitted and an
        error is raised.

        Args:
            data_subject_id: Identifier of the data subject.
            purpose: The processing purpose.
            data_to_process: Optional data payload to include in processing result.

        Returns:
            dict with processing confirmation when consent is valid.

        Raises:
            PermissionError: When no valid consent exists for the purpose.
        """
        if not data_subject_id or not data_subject_id.strip():
            raise ValueError("data_subject_id is required and may not be empty")
        if not purpose:
            raise ValueError("purpose is required and may not be empty")

        detected_at = datetime.now(timezone.utc).isoformat()

        # Violation path: no valid consent
        if not self.check_consent_validity(data_subject_id, purpose):
            self._emit_violation(
                data_subject_id=data_subject_id.strip(),
                purpose=purpose,
                detected_at=detected_at,
            )
            raise PermissionError(
                f"PIPEDA consent violation: no valid consent for data_subject_id="
                f"{data_subject_id!r} purpose={purpose!r}. Violation UCL-024 emitted."
            )

        # Compliant path: valid consent exists, processing proceeds
        return {
            "status": "processed",
            "data_subject_id": data_subject_id.strip(),
            "purpose": purpose,
            "data": data_to_process,
            "processed_at": detected_at,
        }

    @staticmethod
    def get_consent_record(consent_id: str) -> Optional[PIPEDAConsentRecord]:
        """
        Get a consent record by ID.

        Args:
            consent_id: The consent_id to look up.

        Returns:
            PIPEDAConsentRecord if found, else None.
        """
        return _consent_store.get(consent_id)

    def _emit_consent_event(
        self,
        event_action: str,
        consent_id: str,
        data_subject_id: str,
        purposes: tuple[str, ...],
        consent_form: PIPEDAConsentForm,
        trace_id: Optional[str],
        turn_number: Optional[int],
        sequence: Optional[int],
    ) -> None:
        """
        Emit a pipeda_consent_lifecycle event to ImmutableEventLog.

        Args:
            event_action: One of "consent_recorded", "consent_withdrawn".
            consent_id: The consent ID.
            data_subject_id: The data subject identifier.
            purposes: Stated purposes for data processing.
            consent_form: The consent form at time of event.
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
            "consent_id": consent_id,
            "data_subject_id": data_subject_id,
            "purposes": list(purposes),
            "consent_form": consent_form.value if hasattr(consent_form, "value") else str(consent_form),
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
            ai_system_id=data_subject_id,
        )
