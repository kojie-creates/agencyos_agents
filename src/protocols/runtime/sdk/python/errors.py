"""
runtime/sdk/python/errors.py -- WQ-UNI-221

Typed SDK error classes for the OBEXGATE Python SDK.

Error hierarchy:
    OBEXGATEError               -- base for all SDK errors
    ├── AuthenticationError     -- 401 responses
    │   ├── MissingCredentialsError
    │   ├── InvalidAPIKeyError
    │   ├── InvalidTokenError
    │   └── ExpiredTokenError
    ├── AuthorizationError      -- 403 responses
    │   ├── InsufficientRoleError
    │   └── TierInsufficientError
    ├── NotFoundError           -- 404 responses
    │   └── SubmissionNotFoundError
    ├── ValidationError         -- 400 responses
    ├── RateLimitError          -- 429 responses
    │   └── QuotaExceededError
    ├── TransportError          -- network/connection failures (retryable)
    │   └── RetryExhaustedError -- raised after all retries fail
    ├── ServerError             -- 500 responses
    ├── ExternalServiceError    -- 502 responses
    └── TimeoutError            -- 504 responses
"""

from __future__ import annotations

from typing import Any, Dict, Optional


class OBEXGATEError(Exception):
    """
    Base class for all OBEXGATE SDK errors.

    Fields:
        code        -- API error code (e.g. ERR_UNAUTHORIZED_INVALID_KEY)
        message     -- human-readable description
        retryable   -- whether the caller should retry the request
        status_code -- HTTP status code from the server (None for transport errors)
        raw         -- raw response dict from the API (None for transport errors)
    """

    def __init__(
        self,
        code: str,
        message: str,
        retryable: bool = False,
        status_code: Optional[int] = None,
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.code = code
        self.message = message
        self.retryable = retryable
        self.status_code = status_code
        self.raw = raw or {}
        super().__init__(message)

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}("
            f"code={self.code!r}, "
            f"status_code={self.status_code!r}, "
            f"retryable={self.retryable!r})"
        )


# ---------------------------------------------------------------------------
# Auth errors (401)
# ---------------------------------------------------------------------------

class AuthenticationError(OBEXGATEError):
    """Base for all authentication failures (HTTP 401)."""


class MissingCredentialsError(AuthenticationError):
    """Raised when no credentials are provided."""

    def __init__(self, raw: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_MISSING_CREDENTIALS",
            message="Authentication required. Provide X-API-Key header or Authorization: Bearer token.",
            retryable=False,
            status_code=401,
            raw=raw,
        )


class InvalidAPIKeyError(AuthenticationError):
    """Raised when the API key is invalid or not found."""

    def __init__(self, raw: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_INVALID_KEY",
            message="The provided API key is invalid.",
            retryable=False,
            status_code=401,
            raw=raw,
        )


class InvalidTokenError(AuthenticationError):
    """Raised when the Bearer token signature is invalid or malformed."""

    def __init__(self, raw: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_INVALID_TOKEN",
            message="The provided token is invalid.",
            retryable=False,
            status_code=401,
            raw=raw,
        )


class ExpiredTokenError(AuthenticationError):
    """Raised when the Bearer token has expired."""

    def __init__(self, raw: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            code="ERR_UNAUTHORIZED_EXPIRED_TOKEN",
            message="The provided token has expired.",
            retryable=False,
            status_code=401,
            raw=raw,
        )


# ---------------------------------------------------------------------------
# Authz errors (403)
# ---------------------------------------------------------------------------

class AuthorizationError(OBEXGATEError):
    """Base for all authorization failures (HTTP 403)."""


class InsufficientRoleError(AuthorizationError):
    """Raised when the caller's role is below the operation minimum."""

    def __init__(
        self,
        required_role: str = "",
        actual_roles: Optional[list] = None,
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.required_role = required_role
        self.actual_roles = actual_roles or []
        super().__init__(
            code="ERR_FORBIDDEN_INSUFFICIENT_ROLE",
            message=f"This operation requires '{required_role}' role.",
            retryable=False,
            status_code=403,
            raw=raw,
        )


class TierInsufficientError(AuthorizationError):
    """Raised when the operation is not available for the caller's tier."""

    def __init__(
        self,
        required_tier: str = "",
        actual_tier: str = "",
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.required_tier = required_tier
        self.actual_tier = actual_tier
        super().__init__(
            code="ERR_FORBIDDEN_TIER_INSUFFICIENT",
            message=f"This operation is not available for tier '{actual_tier}'.",
            retryable=False,
            status_code=403,
            raw=raw,
        )


# ---------------------------------------------------------------------------
# Not found errors (404)
# ---------------------------------------------------------------------------

class NotFoundError(OBEXGATEError):
    """Base for resource not found failures (HTTP 404)."""


class SubmissionNotFoundError(NotFoundError):
    """Raised when a submission_id is not found."""

    def __init__(
        self,
        submission_id: str = "",
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.submission_id = submission_id
        super().__init__(
            code="ERR_NOT_FOUND_SUBMISSION",
            message=f"Submission not found: {submission_id}",
            retryable=False,
            status_code=404,
            raw=raw,
        )


# ---------------------------------------------------------------------------
# Validation errors (400)
# ---------------------------------------------------------------------------

class ValidationError(OBEXGATEError):
    """Raised when the request body fails validation (HTTP 400)."""

    def __init__(
        self,
        code: str = "ERR_VALIDATION_MALFORMED_REQUEST",
        message: str = "Request validation failed.",
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            retryable=False,
            status_code=400,
            raw=raw,
        )


# ---------------------------------------------------------------------------
# Rate limit / quota errors (429)
# ---------------------------------------------------------------------------

class RateLimitError(OBEXGATEError):
    """Raised when the rate limit is exceeded (HTTP 429)."""

    def __init__(
        self,
        retry_after_seconds: int = 60,
        limit: int = 0,
        remaining: int = 0,
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.retry_after_seconds = retry_after_seconds
        self.limit = limit
        self.remaining = remaining
        super().__init__(
            code="ERR_RATE_LIMIT_EXCEEDED",
            message=f"Rate limit exceeded. Retry after {retry_after_seconds}s.",
            retryable=True,
            status_code=429,
            raw=raw,
        )


class QuotaExceededError(RateLimitError):
    """Raised when the usage quota is exhausted (HTTP 429)."""

    def __init__(
        self,
        resource_type: str = "",
        limit: int = 0,
        current: int = 0,
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.resource_type = resource_type
        self.quota_limit = limit
        self.quota_current = current
        # Call OBEXGATEError directly to avoid RateLimitError field assignments
        OBEXGATEError.__init__(
            self,
            code="ERR_QUOTA_EXCEEDED",
            message=f"Quota exceeded for '{resource_type}': {current}/{limit}.",
            retryable=True,
            status_code=429,
            raw=raw,
        )


# ---------------------------------------------------------------------------
# Transport errors (network / connection)
# ---------------------------------------------------------------------------

class TransportError(OBEXGATEError):
    """
    Raised when a network or transport-level failure occurs.

    retryable=True by default (transport failures are transient).
    """

    def __init__(
        self,
        message: str = "A transport error occurred.",
        cause: Optional[Exception] = None,
    ) -> None:
        self.cause = cause
        super().__init__(
            code="ERR_TRANSPORT_FAILURE",
            message=message,
            retryable=True,
            status_code=None,
        )


class RetryExhaustedError(TransportError):
    """
    Raised when all retry attempts have been exhausted.

    Wraps the last underlying error that caused the final failure.
    """

    def __init__(
        self,
        attempts: int,
        last_error: Optional[Exception] = None,
    ) -> None:
        self.attempts = attempts
        self.last_error = last_error
        OBEXGATEError.__init__(
            self,
            code="ERR_TRANSPORT_RETRY_EXHAUSTED",
            message=f"All {attempts} retry attempt(s) exhausted.",
            retryable=False,
            status_code=None,
        )


# ---------------------------------------------------------------------------
# Server errors (5xx)
# ---------------------------------------------------------------------------

class ServerError(OBEXGATEError):
    """Raised for unexpected server errors (HTTP 500)."""

    def __init__(
        self,
        message: str = "An unexpected server error occurred.",
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            code="ERR_INTERNAL_UNEXPECTED",
            message=message,
            retryable=False,
            status_code=500,
            raw=raw,
        )


class ExternalServiceError(OBEXGATEError):
    """Raised when an upstream service failure is reported (HTTP 502)."""

    def __init__(
        self,
        message: str = "External service failure.",
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            code="ERR_EXTERNAL_SERVICE_FAILURE",
            message=message,
            retryable=True,
            status_code=502,
            raw=raw,
        )


class TimeoutError(OBEXGATEError):
    """Raised when the server reports an operation timeout (HTTP 504)."""

    def __init__(
        self,
        operation: str = "",
        raw: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.operation = operation
        super().__init__(
            code="ERR_TIMEOUT_OPERATION",
            message=f"Operation timed out: {operation}",
            retryable=True,
            status_code=504,
            raw=raw,
        )


# ---------------------------------------------------------------------------
# Error mapping from API response
# ---------------------------------------------------------------------------

def map_error_response(
    status_code: int,
    body: Dict[str, Any],
) -> OBEXGATEError:
    """
    Map an API error response (status code + body dict) to a typed SDK error.

    Args:
        status_code -- HTTP status code from the server
        body        -- parsed response body dict (should have "code" and "message")

    Returns:
        A typed OBEXGATEError subclass.
    """
    code = body.get("code", "")
    message = body.get("message", "Unknown error")

    # 401
    if status_code == 401:
        if code == "ERR_UNAUTHORIZED_MISSING_CREDENTIALS":
            return MissingCredentialsError(raw=body)
        if code == "ERR_UNAUTHORIZED_INVALID_KEY":
            return InvalidAPIKeyError(raw=body)
        if code == "ERR_UNAUTHORIZED_EXPIRED_TOKEN":
            return ExpiredTokenError(raw=body)
        return InvalidTokenError(raw=body)

    # 403
    if status_code == 403:
        if code == "ERR_FORBIDDEN_TIER_INSUFFICIENT":
            return TierInsufficientError(
                required_tier=body.get("required_tier", ""),
                actual_tier=body.get("actual_tier", ""),
                raw=body,
            )
        return InsufficientRoleError(
            required_role=body.get("required_role", ""),
            actual_roles=body.get("actual_roles", []),
            raw=body,
        )

    # 404
    if status_code == 404:
        return SubmissionNotFoundError(
            submission_id=body.get("submission_id", ""),
            raw=body,
        )

    # 400
    if status_code == 400:
        return ValidationError(code=code, message=message, raw=body)

    # 429
    if status_code == 429:
        if code == "ERR_QUOTA_EXCEEDED":
            return QuotaExceededError(
                resource_type=body.get("resource_type", ""),
                limit=body.get("limit", 0),
                current=body.get("current", 0),
                raw=body,
            )
        return RateLimitError(
            retry_after_seconds=body.get("retry_after_seconds", 60),
            limit=body.get("limit", 0),
            remaining=body.get("remaining", 0),
            raw=body,
        )

    # 500
    if status_code == 500:
        return ServerError(message=message, raw=body)

    # 502
    if status_code == 502:
        return ExternalServiceError(message=message, raw=body)

    # 504
    if status_code == 504:
        return TimeoutError(operation=body.get("operation", ""), raw=body)

    # Fallback
    return OBEXGATEError(
        code=code or "ERR_UNKNOWN",
        message=message,
        retryable=False,
        status_code=status_code,
        raw=body,
    )
