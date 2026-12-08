"""
runtime/operator_surface/exceptions.py -- WQ-UNI-208

EU AI Act Article 14 Human Oversight Surface — Custom Exception Types.

Authority: WQ-UNI-208 engineering handoff packet (2026-04-16)
"""

from __future__ import annotations


class OperatorSurfaceError(Exception):
    """Base exception for operator surface errors."""
    error_code: str = "OPERATOR_SURFACE_ERROR"


class OperatorRoleUnresolvableError(OperatorSurfaceError):
    """Raised when operator_role does not resolve via validate_role() (WQ-UNI-179)."""
    error_code: str = "OPERATOR_ROLE_UNRESOLVABLE"


class Tier1OverrideRejection(OperatorSurfaceError):
    """
    Raised when an override targets a Tier-1 control (never-exceptionable per WQ-UNI-184).

    Error code mirrors ExceptionNotEligibleError.TIER_1_EXCEPTION_FORBIDDEN.
    """
    error_code: str = "TIER_1_EXCEPTION_FORBIDDEN"

    def __init__(
        self,
        message: str,
        error_code: str | None = None,
        *,
        decision_id: str | None = None,
        control_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code or self.error_code
        self.decision_id = decision_id
        self.control_id = control_id


class MissingJustificationError(OperatorSurfaceError):
    """Raised when an override or halt action does not supply a non-empty justification."""
    error_code: str = "MISSING_JUSTIFICATION"


class MissingConsequenceOwnerError(OperatorSurfaceError):
    """Raised when consequence_owner is empty or does not resolve via validate_role()."""
    error_code: str = "MISSING_CONSEQUENCE_OWNER"


class SystemHaltedError(OperatorSurfaceError):
    """
    Raised when a trace_id is in halted state and cannot accept further actions.

    Fail-closed: the system remains halted until an explicit ResumeAction with
    a valid resume_token is issued.
    """
    error_code: str = "SYSTEM_HALTED"


class AlreadyHaltedError(OperatorSurfaceError):
    """Raised when attempting to halt a trace_id that is already in halted state."""
    error_code: str = "ALREADY_HALTED"


class NotHaltedError(OperatorSurfaceError):
    """Raised when attempting to resume a trace_id that is not in halted state."""
    error_code: str = "NOT_HALTED"


class InvalidResumeTokenError(OperatorSurfaceError):
    """Raised when the provided resume_token does not match the stored token."""
    error_code: str = "INVALID_RESUME_TOKEN"


class Art14SurfaceNotApplicableError(OperatorSurfaceError):
    """
    Raised when an Art-14 surface action targets a control that is not Annex III high-risk.

    Per the WQ-UNI-208 architect handoff, the operator surface is only relevant
    for Annex III high-risk AI systems.
    """
    error_code: str = "ART14_NOT_APPLICABLE"


class HandoverValidationError(OperatorSurfaceError):
    """
    Raised when handover validation fails:
      - to_role is empty or not a valid role in role_descriptions.md
      - full_state_snapshot is empty (implicit state transfer not permitted)
    """
    error_code: str = "HANDOVER_VALIDATION_ERROR"


class DecisionNotFoundError(OperatorSurfaceError):
    """Raised when the specified decision_id does not correspond to a known enforcement decision."""
    error_code: str = "DECISION_NOT_FOUND"
