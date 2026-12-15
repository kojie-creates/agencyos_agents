"""
GDPR Art 20 State Machine — WQ-UNI-401.

8-state PortabilityRequestLifecycle state machine:
  INITIATED → IDENTITY_VERIFIED → EXTRACTING → FILTERING → CONVERTING → DELIVERING → COMPLETED/FAILED

State transition rules:
  - INITIATED: identity verification required before any data access
  - IDENTITY_VERIFIED: data extraction can begin
  - EXTRACTING: exclusion filtering can begin
  - FILTERING: format conversion can begin
  - CONVERTING: delivery can begin
  - DELIVERING: completion or failure
  - COMPLETED: terminal success state
  - FAILED: terminal failure state

Regulatory basis: GDPR Art 20(1)-(3)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.gdpr.art20.schema import (
    ControllerIdentity,
    DeliveryRecord,
    LifecycleTransition,
    PortabilityAttestation,
    ProcessingBasis,
    RequestStatus,
    VerificationMethod,
)


class InvalidStateTransitionError(ValueError):
    """Raised when an invalid state transition is attempted."""
    pass


# ---------------------------------------------------------------------------
# Lifecycle State Machine
# ---------------------------------------------------------------------------

class PortabilityRequestLifecycle:
    """
    GDPR Art 20 portability request lifecycle state machine.

    Thread-safe: all internal state protected by instance-local attributes.

    State flow::

        INITIATED
            │
            ├─[identity verification failure]─> FAILED
            │
            └─[identity verified OK]─> IDENTITY_VERIFIED
                                          │
                                          └─[extract all Art 20-eligible data]─> EXTRACTING ──> FILTERING
                                                                                             │
                                                                 ┌────────────────────────────┘
                                                                 ▼
                                                            FILTERING
                                                                 │
                                                ┌────────────────────┴────────────────────┐
                                                ▼                                         ▼
                                          CONVERTING                                   FAILED
                                                │                              (exclusion logic error)
                                                │
                                ┌───────────────┴───────────────┐
                                ▼                               ▼
                          JSON_READY                         XML_READY
                                │                               │
                                └───────────────┬───────────────┘
                                                ▼
                                           DELIVERING
                                                │
                                ┌───────────────┴───────────────┐
                                ▼                               ▼
                          COMPLETED                           FAILED
                       (delivery confirmed)              (delivery failure)

    Usage::

        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id="subject_abc",
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=ControllerIdentity(name="Acme Corp", contact="privacy@acme.example"),
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        sm.start_delivery()
        sm.complete_delivery(delivery_digest="sha256_abc")
    """

    # Valid transitions: from_state -> set of allowed to_states
    VALID_TRANSITIONS: dict[RequestStatus, set[RequestStatus]] = {
        RequestStatus.INITIATED: {RequestStatus.IDENTITY_VERIFIED, RequestStatus.FAILED},
        RequestStatus.IDENTITY_VERIFIED: {RequestStatus.EXTRACTING, RequestStatus.FAILED},
        RequestStatus.EXTRACTING: {RequestStatus.FILTERING, RequestStatus.FAILED},
        RequestStatus.FILTERING: {RequestStatus.CONVERTING, RequestStatus.FAILED},
        RequestStatus.CONVERTING: {RequestStatus.DELIVERING, RequestStatus.FAILED},
        RequestStatus.DELIVERING: {RequestStatus.COMPLETED, RequestStatus.FAILED},
        RequestStatus.COMPLETED: set(),  # terminal
        RequestStatus.FAILED: set(),       # terminal
    }

    def __init__(
        self,
        request_id: uuid.UUID,
        subject_id: str,
        processing_basis: ProcessingBasis,
        controller_identity: ControllerIdentity,
        verification_method: VerificationMethod,
        consent_record_ref: Optional[str] = None,
        contract_record_ref: Optional[str] = None,
    ) -> None:
        """
        Initialize the lifecycle state machine.

        Parameters
        ----------
        request_id: Unique identifier for this portability request.
        subject_id: Pseudonymized subject identifier.
        processing_basis: Consent or contract basis.
        controller_identity: Controller information for export.
        verification_method: How subject identity will/was verified.
        consent_record_ref: Consent record reference (required if consent basis).
        contract_record_ref: Contract record reference (required if contract basis).
        """
        self._request_id = request_id
        self._subject_id = subject_id
        self._processing_basis = processing_basis
        self._controller_identity = controller_identity
        self._verification_method = verification_method
        self._consent_record_ref = consent_record_ref
        self._contract_record_ref = contract_record_ref

        self._status = RequestStatus.INITIATED
        self._lifecycle_trace: list[LifecycleTransition] = []
        self._is_identity_verified = False
        self._failure_reason: Optional[str] = None
        self._export_digest: Optional[str] = None
        self._verification_record: Optional[dict] = None

    # ---- Properties ----

    @property
    def status(self) -> RequestStatus:
        """Current lifecycle status."""
        return self._status

    @property
    def request_id(self) -> uuid.UUID:
        """Request identifier."""
        return self._request_id

    @property
    def subject_id(self) -> str:
        """Subject identifier."""
        return self._subject_id

    @property
    def processing_basis(self) -> ProcessingBasis:
        """Processing basis."""
        return self._processing_basis

    @property
    def controller_identity(self) -> ControllerIdentity:
        """Controller identity."""
        return self._controller_identity

    @property
    def verification_method(self) -> VerificationMethod:
        """Verification method."""
        return self._verification_method

    @property
    def consent_record_ref(self) -> Optional[str]:
        """Consent record reference."""
        return self._consent_record_ref

    @property
    def contract_record_ref(self) -> Optional[str]:
        """Contract record reference."""
        return self._contract_record_ref

    @property
    def lifecycle_trace(self) -> list[LifecycleTransition]:
        """All lifecycle transitions recorded so far."""
        return list(self._lifecycle_trace)

    @property
    def is_identity_verified(self) -> bool:
        """True if identity has been verified."""
        return self._is_identity_verified

    @property
    def failure_reason(self) -> Optional[str]:
        """Failure reason if status is FAILED."""
        return self._failure_reason

    @property
    def export_digest(self) -> Optional[str]:
        """Export digest set on completion."""
        return self._export_digest

    @property
    def verification_record(self) -> Optional[dict]:
        """Verification record set after identity verification."""
        return self._verification_record

    # ---- State Transition Helpers ----

    def _can_transition_to(self, target: RequestStatus) -> bool:
        """Check if transition to target state is valid."""
        return target in self.VALID_TRANSITIONS.get(self._status, set())

    def _record_transition(
        self,
        from_state: RequestStatus,
        to_state: RequestStatus,
        triggered_by: str,
        metadata: Optional[dict] = None,
    ) -> None:
        """Record a lifecycle transition."""
        transition = LifecycleTransition(
            from_state=from_state,
            to_state=to_state,
            timestamp=datetime.now(timezone.utc),
            triggered_by=triggered_by,
            event_id=uuid.uuid4(),
            metadata=metadata or {},
        )
        self._lifecycle_trace.append(transition)

    def _transition_to(self, new_status: RequestStatus, triggered_by: str, metadata: Optional[dict] = None) -> None:
        """Execute a state transition with validation."""
        if not self._can_transition_to(new_status):
            raise InvalidStateTransitionError(
                f"Cannot transition from {self._status.value} to {new_status.value}. "
                f"Valid transitions from {self._status.value}: "
                f"{[s.value for s in self.VALID_TRANSITIONS.get(self._status, set())]}"
            )
        self._record_transition(self._status, new_status, triggered_by, metadata)
        self._status = new_status

    # ---- Transition Methods ----

    def verify_identity(self) -> None:
        """
        Transition from INITIATED to IDENTITY_VERIFIED.

        Called after subject identity has been successfully verified.

        Raises
        ------
        InvalidStateTransitionError
            If not in INITIATED state.
        """
        if self._status != RequestStatus.INITIATED:
            raise InvalidStateTransitionError(
                f"Cannot verify identity when status is {self._status.value}"
            )
        self._is_identity_verified = True
        self._verification_record = {
            "verification_id": str(uuid.uuid4()),
            "request_id": str(self._request_id),
            "method": self._verification_method.value,
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "subject_pseudonym": self._subject_id,
        }
        self._transition_to(RequestStatus.IDENTITY_VERIFIED, "identity_verifier")

    def start_extraction(self) -> None:
        """
        Transition from IDENTITY_VERIFIED to EXTRACTING.

        Raises
        ------
        InvalidStateTransitionError
            If not in IDENTITY_VERIFIED state.
        """
        self._transition_to(RequestStatus.EXTRACTING, "data_extractor")

    def start_filtering(self) -> None:
        """
        Transition from EXTRACTING to FILTERING.

        Raises
        ------
        InvalidStateTransitionError
            If not in EXTRACTING state.
        """
        self._transition_to(RequestStatus.FILTERING, "exclusion_filter")

    def start_conversion(self) -> None:
        """
        Transition from FILTERING to CONVERTING.

        Raises
        ------
        InvalidStateTransitionError
            If not in FILTERING state.
        """
        self._transition_to(RequestStatus.CONVERTING, "format_converter")

    def start_delivery(self) -> None:
        """
        Transition from CONVERTING to DELIVERING.

        Raises
        ------
        InvalidStateTransitionError
            If not in CONVERTING state.
        """
        self._transition_to(RequestStatus.DELIVERING, "delivery_handler")

    def complete_delivery(self, delivery_digest: str) -> None:
        """
        Transition from DELIVERING to COMPLETED.

        Parameters
        ----------
        delivery_digest: SHA-256 digest of the delivered export.

        Raises
        ------
        InvalidStateTransitionError
            If not in DELIVERING state.
        """
        self._export_digest = delivery_digest
        self._transition_to(
            RequestStatus.COMPLETED,
            "delivery_handler",
            metadata={"delivery_digest": delivery_digest},
        )

    def fail_delivery(self, reason: str) -> None:
        """
        Transition from DELIVERING to FAILED.

        Parameters
        ----------
        reason: Human-readable failure reason.

        Raises
        ------
        InvalidStateTransitionError
            If not in DELIVERING state.
        """
        self._failure_reason = reason
        self._transition_to(
            RequestStatus.FAILED,
            "delivery_handler",
            metadata={"reason": reason},
        )

    def fail_identity_verification(self, reason: str) -> None:
        """
        Transition from INITIATED to FAILED due to identity verification failure.

        Parameters
        ----------
        reason: Human-readable failure reason.

        Raises
        ------
        InvalidStateTransitionError
            If not in INITIATED state.
        """
        self._failure_reason = reason
        self._transition_to(
            RequestStatus.FAILED,
            "identity_verifier",
            metadata={"reason": reason},
        )

    def fail_exclusion(self, reason: str) -> None:
        """
        Transition from FILTERING to FAILED due to exclusion logic error.

        Parameters
        ----------
        reason: Human-readable failure reason.

        Raises
        ------
        InvalidStateTransitionError
            If not in FILTERING state.
        """
        self._failure_reason = reason
        self._transition_to(
            RequestStatus.FAILED,
            "exclusion_filter",
            metadata={"reason": reason},
        )

    def fail_conversion(self, reason: str) -> None:
        """
        Transition from CONVERTING to FAILED due to format conversion error.

        Parameters
        ----------
        reason: Human-readable failure reason.

        Raises
        ------
        InvalidStateTransitionError
            If not in CONVERTING state.
        """
        self._failure_reason = reason
        self._transition_to(
            RequestStatus.FAILED,
            "format_converter",
            metadata={"reason": reason},
        )

    def fail_extraction(self, reason: str) -> None:
        """
        Transition from EXTRACTING to FAILED due to data extraction error.

        Parameters
        ----------
        reason: Human-readable failure reason.

        Raises
        ------
        InvalidStateTransitionError
            If not in EXTRACTING state.
        """
        self._failure_reason = reason
        self._transition_to(
            RequestStatus.FAILED,
            "data_extractor",
            metadata={"reason": reason},
        )
