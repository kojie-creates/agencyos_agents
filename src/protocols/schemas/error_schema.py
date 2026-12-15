"""
Standardized Error Schema — WQ-353.

Frozen dataclass defining the canonical error contract for all API endpoints.
Error codes are namespaced by domain (e.g., ERR_VALIDATION, ERR_NOT_FOUND).
retryable=True means the caller MAY retry the operation after addressing the error.
retryable=False means the error is deterministic and retrying will not help.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class ErrorDomain(str, Enum):
    """Namespaces for error codes, aligned to functional domains."""
    VALIDATION   = "ERR_VALIDATION"
    NOT_FOUND    = "ERR_NOT_FOUND"
    UNAUTHORIZED = "ERR_UNAUTHORIZED"
    FORBIDDEN    = "ERR_FORBIDDEN"
    CONFLICT     = "ERR_CONFLICT"
    INTERNAL     = "ERR_INTERNAL"
    EXTERNAL     = "ERR_EXTERNAL"    # external service failures
    TIMEOUT      = "ERR_TIMEOUT"
    RATE_LIMIT   = "ERR_RATE_LIMIT"


@dataclass(frozen=True)
class ErrorSchema:
    """
    Canonical error contract for all InnerLight API endpoints.

    Fields:
        code:       Error code string within the domain namespace.
                    Format: ``ERR_<DOMAIN>_<SHORT_NAME>`` (e.g., ERR_VALIDATION_MISSING_FIELD).
        message:    Human-readable description of what went wrong and, when
                    possible, how to resolve it.
        retryable:  True if the caller may legitimately retry after addressing
                    the error condition. False if the error is deterministic and
                    retrying will not change the outcome.

    Serialization:
        ``to_dict()`` returns a JSON-safe plain dict suitable for API responses.
        Nested enums are serialized to their string values.

    Consistency rules:
        - Every API endpoint MUST return an ``ErrorSchema`` (or list of them) on error.
        - Endpoints MUST NOT return ad-hoc error dicts (e.g., {"error": "msg"}).
        - HTTP status codes map to ErrorDomain but are NOT the error code itself.
        - Errors MUST be retryable=False when the condition is deterministic
          (e.g., validation failures, not-found, unauthorized).
        - Errors MAY be retryable=True when the condition is transient
          (e.g., network timeouts, external service outages, rate limit cool-off).
    """

    code: str
    message: str
    retryable: bool

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }


# ---------------------------------------------------------------------------
# Standard error factory helpers
# ---------------------------------------------------------------------------

def validation_error(detail: str, code: str = "ERR_VALIDATION_MALFORMED_REQUEST") -> ErrorSchema:
    return ErrorSchema(code=code, message=detail, retryable=False)


def not_found_error(resource: str, identifier: str | None = None) -> ErrorSchema:
    msg = f"{resource} not found"
    if identifier:
        msg += f": {identifier}"
    return ErrorSchema(code="ERR_NOT_FOUND_RESOURCE", message=msg, retryable=False)


def internal_error(detail: str = "An unexpected error occurred") -> ErrorSchema:
    return ErrorSchema(code="ERR_INTERNAL_UNEXPECTED", message=detail, retryable=False)


def external_error(detail: str, retryable: bool = True) -> ErrorSchema:
    return ErrorSchema(code="ERR_EXTERNAL_SERVICE_FAILURE", message=detail, retryable=retryable)


def timeout_error(operation: str) -> ErrorSchema:
    return ErrorSchema(
        code="ERR_TIMEOUT_OPERATION",
        message=f"Operation timed out: {operation}",
        retryable=True,
    )


def rate_limit_error(retry_after_seconds: int | None = None) -> ErrorSchema:
    msg = "Rate limit exceeded"
    if retry_after_seconds:
        msg += f". Retry after {retry_after_seconds}s"
    return ErrorSchema(code="ERR_RATE_LIMIT_EXCEEDED", message=msg, retryable=True)
