# WQ-UNI-334
"""
runtime/compliance/eu_ai_act/art9_eu_database_surface.py -- WQ-UNI-334

EU AI Act Article 9 EU Database Interaction Surface.

Abstract interface for submitting/withdrawing high-risk AI system registrations
to the EU database (Art 20/23). Actual HTTP implementation is deferred pending
IDA commercial decision.

The surface defines the contract that any EU database adapter must implement:
    - submit_registration(): Submit a new registration to the EU database
    - update_registration():  Update an existing registration
    - withdraw_registration(): Withdraw a registration from the EU database

Design constraints:
    - This is an abstract interface only (ABC/Protocol)
    - Concrete HTTP implementation is a separate future ticket
    - All timestamps ISO8601 UTC
    - EU database payload format follows Art 20/23 requirements

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 20, Article 23
    - Art 23: registration in EU database required before placing on market
    - Art 20: information required for registration
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
import uuid


# ---------------------------------------------------------------------------
# EU Database Submission Surface -- Abstract Interface
# ---------------------------------------------------------------------------

class EUDatabaseSubmissionSurface(ABC):
    """
    Abstract base class for EU database submission adapters.

    Defines the contract for submitting, updating, and withdrawing Art 9
    high-risk AI system registrations to/from the EU database.

    Concrete implementations (HTTP adapter, mock adapter, test adapter)
    must implement all abstract methods.

    Note: Actual HTTP implementation is deferred pending IDA commercial
    decision. This surface defines the contract only.
    """

    @abstractmethod
    def submit_registration(
        self,
        payload: dict,
        *,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> "EUDatabaseSubmissionResult":
        """
        Submit a new registration to the EU database.

        Args:
            payload:   Machine-readable EU database registration payload
                      (conforming to EUDatabaseRegistrationPayload schema).
            trace_id:  Causal trace ID for event emission.
            turn_number: Turn number within the trace.
            sequence:  Sequence number within the turn.

        Returns:
            EUDatabaseSubmissionResult indicating success or failure.
        """
        ...

    @abstractmethod
    def update_registration(
        self,
        registration_id: str,
        payload: dict,
        *,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> "EUDatabaseSubmissionResult":
        """
        Update an existing registration in the EU database.

        Args:
            registration_id:  ID of the registration to update.
            payload:         Updated machine-readable payload.
            trace_id:        Causal trace ID for event emission.
            turn_number:     Turn number within the trace.
            sequence:        Sequence number within the turn.

        Returns:
            EUDatabaseSubmissionResult indicating success or failure.
        """
        ...

    @abstractmethod
    def withdraw_registration(
        self,
        registration_id: str,
        reason: str,
        *,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> "EUDatabaseSubmissionResult":
        """
        Withdraw a registration from the EU database.

        Args:
            registration_id:  ID of the registration to withdraw.
            reason:          Human-readable reason for withdrawal.
            trace_id:        Causal trace ID for event emission.
            turn_number:     Turn number within the trace.
            sequence:        Sequence number within the turn.

        Returns:
            EUDatabaseSubmissionResult indicating success or failure.
        """
        ...


# ---------------------------------------------------------------------------
# EU Database Submission Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EUDatabaseSubmissionResult:
    """
    Result of an EU database submission operation.

    Fields:
        success:       True if the operation was successful.
        submission_id: EU database-assigned submission ID on success,
                       or None on failure.
        error_code:    Error code string on failure, None on success.
        error_message: Human-readable error message on failure, None on success.
        submitted_at:  ISO8601 UTC timestamp of the submission attempt.
    """
    success: bool
    submission_id: Optional[str]
    error_code: Optional[str]
    error_message: Optional[str]
    submitted_at: str  # ISO8601 UTC

    @classmethod
    def success_result(
        cls,
        submission_id: str,
        submitted_at: Optional[str] = None,
    ) -> "EUDatabaseSubmissionResult":
        """
        Factory for a successful submission result.

        Args:
            submission_id: EU database-assigned submission ID.
            submitted_at:  ISO8601 UTC timestamp. Defaults to now.

        Returns:
            EUDatabaseSubmissionResult with success=True.
        """
        return cls(
            success=True,
            submission_id=submission_id,
            error_code=None,
            error_message=None,
            submitted_at=submitted_at or datetime.now(timezone.utc).isoformat(),
        )

    @classmethod
    def failure_result(
        cls,
        error_code: str,
        error_message: str,
        submitted_at: Optional[str] = None,
    ) -> "EUDatabaseSubmissionResult":
        """
        Factory for a failed submission result.

        Args:
            error_code:    Error code string.
            error_message: Human-readable error message.
            submitted_at:  ISO8601 UTC timestamp. Defaults to now.

        Returns:
            EUDatabaseSubmissionResult with success=False.
        """
        return cls(
            success=False,
            submission_id=None,
            error_code=error_code,
            error_message=error_message,
            submitted_at=submitted_at or datetime.now(timezone.utc).isoformat(),
        )


# ---------------------------------------------------------------------------
# Stub Implementation -- for testing and development only
# ---------------------------------------------------------------------------

class StubEUDatabaseSubmissionSurface(EUDatabaseSubmissionSurface):
    """
    Stub implementation of EUDatabaseSubmissionSurface.

    This is a non-functional stub for testing and development.
    All methods return success results without performing any actual
    HTTP communication.

    HTTP implementation is deferred pending IDA commercial decision.
    """

    def submit_registration(
        self,
        payload: dict,
        *,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> EUDatabaseSubmissionResult:
        """
        Stub: Return a successful submission result without HTTP call.

        Args:
            payload:   EU database registration payload.
            trace_id:  Causal trace ID (ignored).
            turn_number: Turn number (ignored).
            sequence:  Sequence number (ignored).

        Returns:
            EUDatabaseSubmissionResult with success=True and a stub submission ID.
        """
        stub_submission_id = f"stub-submission-{uuid.uuid4().hex[:12]}"
        return EUDatabaseSubmissionResult.success_result(
            submission_id=stub_submission_id,
        )

    def update_registration(
        self,
        registration_id: str,
        payload: dict,
        *,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> EUDatabaseSubmissionResult:
        """
        Stub: Return a successful update result without HTTP call.

        Args:
            registration_id:  ID of the registration to update.
            payload:         Updated payload (ignored).
            trace_id:        Causal trace ID (ignored).
            turn_number:     Turn number (ignored).
            sequence:        Sequence number (ignored).

        Returns:
            EUDatabaseSubmissionResult with success=True and a stub submission ID.
        """
        stub_submission_id = f"stub-update-{uuid.uuid4().hex[:12]}"
        return EUDatabaseSubmissionResult.success_result(
            submission_id=stub_submission_id,
        )

    def withdraw_registration(
        self,
        registration_id: str,
        reason: str,
        *,
        trace_id: Optional[str] = None,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> EUDatabaseSubmissionResult:
        """
        Stub: Return a successful withdrawal result without HTTP call.

        Args:
            registration_id:  ID of the registration to withdraw.
            reason:          Withdrawal reason (ignored).
            trace_id:        Causal trace ID (ignored).
            turn_number:     Turn number (ignored).
            sequence:        Sequence number (ignored).

        Returns:
            EUDatabaseSubmissionResult with success=True and a stub submission ID.
        """
        stub_submission_id = f"stub-withdrawal-{uuid.uuid4().hex[:12]}"
        return EUDatabaseSubmissionResult.success_result(
            submission_id=stub_submission_id,
        )
