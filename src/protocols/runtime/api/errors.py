"""
runtime/api/errors.py -- WQ-UNI-220

Typed failure classes for the Public API.
All failures inherit from ErrorSchema.to_dict() semantics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from context.schemas.error_schema import ErrorSchema


# ---------------------------------------------------------------------------
# API Error base
# ---------------------------------------------------------------------------

class APIError(Exception):
    """
    Base class for all API failures.

    Wraps ErrorSchema semantics with HTTP status code.
    """

    def __init__(
        self,
        code: str,
        message: str,
        retryable: bool,
        status_code: int,
        **extra: Any,
    ) -> None:
        self.code = code
        self.message = message
        self.retryable = retryable
        self.status_code = status_code
        self.extra = extra
        super().__init__(message)

    def to_schema(self) -> ErrorSchema:
        return ErrorSchema(code=self.code, message=self.message, retryable=self.retryable)

    def to_dict(self) -> dict[str, Any]:
        result = self.to_schema().to_dict()
        result.update(self.extra)
        return result


# ---------------------------------------------------------------------------
# Auth errors (401)
# ---------------------------------------------------------------------------

class MissingAPIKeyError(APIError):
    """Raised when X-API-Key header is absent and no Bearer token provided."""

    def __init__(self) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_MISSING_CREDENTIALS",
            message="Authentication required. Provide X-API-Key header or Authorization: Bearer token.",
            retryable=False,
            status_code=401,
        )


class InvalidAPIKeyError(APIError):
    """Raised when X-API-Key does not match any tenant key."""

    def __init__(self) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_INVALID_KEY",
            message="The provided API key is invalid.",
            retryable=False,
            status_code=401,
        )


class InvalidTokenError(APIError):
    """Raised when Bearer token signature is invalid or structure is malformed."""

    def __init__(self) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_INVALID_TOKEN",
            message="The provided token is invalid.",
            retryable=False,
            status_code=401,
        )


class ExpiredTokenError(APIError):
    """Raised when Bearer token has expired."""

    def __init__(self) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_EXPIRED_TOKEN",
            message="The provided token has expired.",
            retryable=False,
            status_code=401,
        )


# ---------------------------------------------------------------------------
# Authz errors (403)
# ---------------------------------------------------------------------------

class InsufficientRoleError(APIError):
    """Raised when caller role is below the operation minimum role."""

    def __init__(
        self,
        required_role: str,
        actual_roles: tuple[str, ...],
    ) -> None:
        super().__init__(
            code="ERR_FORBIDDEN_INSUFFICIENT_ROLE",
            message=f"This operation requires '{required_role}' role.",
            retryable=False,
            status_code=403,
            required_role=required_role,
            actual_roles=list(actual_roles),
        )


class EnforcementDeniedError(APIError):
    """Raised when the OBEXGATE enforcement gate denies a governed action.

    WQ-ARCH-05: surfaced when ``inline_gate.enforce`` raises ``ActionDenied``
    before the route handler runs. Carries the enforcement_state and a receipt
    reference (receipt_id / evidence_hash) so the caller can reconstruct the
    governance decision from the response alone. Mirrors InsufficientRoleError
    (403) shape.
    """

    def __init__(
        self,
        enforcement_state: Optional[str],
        reason: str,
        receipt_id: Optional[str] = None,
        evidence_hash: Optional[str] = None,
    ) -> None:
        super().__init__(
            code="ERR_ENFORCEMENT_DENIED",
            message=f"Action denied by enforcement gate: {enforcement_state or reason}",
            retryable=False,
            status_code=403,
            enforcement_state=enforcement_state,
            reason=reason,
            receipt_id=receipt_id,
            evidence_hash=evidence_hash,
        )


class TierInsufficientError(APIError):
    """Raised when operation is not available for caller's tier."""

    def __init__(
        self,
        required_tier: str,
        actual_tier: str,
    ) -> None:
        super().__init__(
            code="ERR_FORBIDDEN_TIER_INSUFFICIENT",
            message=f"This operation is not available for tier '{actual_tier}'.",
            retryable=False,
            status_code=403,
            required_tier=required_tier,
            actual_tier=actual_tier,
        )


# ---------------------------------------------------------------------------
# Not found errors (404)
# ---------------------------------------------------------------------------

class SubmissionNotFoundError(APIError):
    """Raised when submission_id not found in enforcement gate state."""

    def __init__(self, submission_id: str) -> None:
        super().__init__(
            code="ERR_NOT_FOUND_SUBMISSION",
            message=f"Submission not found: {submission_id}",
            retryable=False,
            status_code=404,
            submission_id=submission_id,
        )


# ---------------------------------------------------------------------------
# Rate limit errors (429)
# ---------------------------------------------------------------------------

class RateLimitExceededError(APIError):
    """Raised when RateLimiter.check() raises RateLimitViolation."""

    def __init__(
        self,
        retry_after_seconds: int,
        limit: int,
        remaining: int,
    ) -> None:
        super().__init__(
            code="ERR_RATE_LIMIT_EXCEEDED",
            message=f"Rate limit exceeded. Retry after {retry_after_seconds}s.",
            retryable=True,
            status_code=429,
            retry_after_seconds=retry_after_seconds,
            limit=limit,
            remaining=remaining,
        )


class QuotaExceededError(APIError):
    """Raised when QuotaEnforcer.check() raises QuotaExceededError."""

    def __init__(
        self,
        resource_type: str,
        limit: int,
        current: int,
    ) -> None:
        super().__init__(
            code="ERR_QUOTA_EXCEEDED",
            message=f"Quota exceeded for '{resource_type}': {current}/{limit}.",
            retryable=True,
            status_code=429,
            resource_type=resource_type,
            limit=limit,
            current=current,
        )


# ---------------------------------------------------------------------------
# Internal errors (500)
# ---------------------------------------------------------------------------

class InternalError(APIError):
    """Raised for unexpected server errors."""

    def __init__(self, detail: str = "An unexpected error occurred") -> None:
        super().__init__(
            code="ERR_INTERNAL_UNEXPECTED",
            message=detail,
            retryable=False,
            status_code=500,
        )


class ExternalError(APIError):
    """Raised when upstream service fails."""

    def __init__(self, detail: str = "External service failure") -> None:
        super().__init__(
            code="ERR_EXTERNAL_SERVICE_FAILURE",
            message=detail,
            retryable=True,
            status_code=502,
        )


class TimeoutError(APIError):
    """Raised when operation times out."""

    def __init__(self, operation: str) -> None:
        super().__init__(
            code="ERR_TIMEOUT_OPERATION",
            message=f"Operation timed out: {operation}",
            retryable=True,
            status_code=504,
        )


# ---------------------------------------------------------------------------
# Validation errors (400)
# ---------------------------------------------------------------------------

class ValidationError(APIError):
    """Raised for request validation failures."""

    def __init__(
        self,
        code: str = "ERR_VALIDATION_MALFORMED_REQUEST",
        message: str = "Request validation failed.",
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            retryable=False,
            status_code=400,
        )


# ---------------------------------------------------------------------------
# Error mapping helper
# ---------------------------------------------------------------------------

def map_exception_to_response(exc: Exception) -> tuple[ErrorSchema, int]:
    """
    Map any exception to an (ErrorSchema, http_status_code) tuple.

    Unknown exceptions are wrapped as InternalError.
    """
    if isinstance(exc, APIError):
        return exc.to_schema(), exc.status_code
    return ErrorSchema(
        code="ERR_INTERNAL_UNEXPECTED",
        message="An unexpected error occurred",
        retryable=False,
    ), 500