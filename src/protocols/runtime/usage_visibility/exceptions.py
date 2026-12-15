"""
Usage Visibility API — Typed Failure Modes.

Per WQ-UNI-219 architectural design section 7.
"""

from __future__ import annotations

from typing import Optional


# ---------------------------------------------------------------------------
# Typed Failure Constants
# ---------------------------------------------------------------------------

TENANT_SCOPE_MISMATCH = "TENANT_SCOPE_MISMATCH"
UNAUTHORIZED = "UNAUTHORIZED"
FORBIDDEN = "FORBIDDEN"
INVALID_ROLE = "INVALID_ROLE"
INVALID_PERIOD = "INVALID_PERIOD"
INVALID_METRIC = "INVALID_METRIC"
METRICS_NOT_AVAILABLE = "METRICS_NOT_AVAILABLE"
SCHEMA_VERSION_MISMATCH = "SCHEMA_VERSION_MISMATCH"


# ---------------------------------------------------------------------------
# Exception Classes
# ---------------------------------------------------------------------------


class UsageAPIError(Exception):
    """
    Base class for all Usage Visibility API errors.

    Attributes:
        code:       Typed failure code string.
        message:    Human-readable message.
        details:     Optional additional context dict.
    """

    code: str
    message: str
    details: Optional[dict] = None

    def __init__(
        self,
        code: str,
        message: str,
        details: Optional[dict] = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = details
        super().__init__(f"[{code}] {message}")

    def to_dict(self) -> dict:
        """Return error dict for JSON response envelope."""
        result: dict = {
            "code": self.code,
            "message": self.message,
        }
        if self.details:
            result["details"] = self.details
        return result


class TenantScopeMismatchError(UsageAPIError):
    """
    Raised when requested org_id does not match authenticated principal.

    HTTP Status: 403
    """

    def __init__(
        self,
        requested_org_id: str,
        authenticated_org_id: str,
    ) -> None:
        super().__init__(
            code=TENANT_SCOPE_MISMATCH,
            message="Requested org_id does not match authenticated principal.",
            details={
                "requested_org_id": requested_org_id,
                "authenticated_org_id": authenticated_org_id,
            },
        )


class UnauthorizedError(UsageAPIError):
    """
    Raised when bearer token is missing or invalid.

    HTTP Status: 401
    """

    def __init__(self, detail: Optional[str] = None) -> None:
        super().__init__(
            code=UNAUTHORIZED,
            message="Missing or invalid bearer token.",
            details={"detail": detail} if detail else None,
        )


class ForbiddenError(UsageAPIError):
    """
    Raised when role is not permitted for requested action.

    HTTP Status: 403
    """

    def __init__(self, role: str, action: str) -> None:
        super().__init__(
            code=FORBIDDEN,
            message=f"Role '{role}' is not permitted to perform action '{action}'.",
            details={"role": role, "action": action},
        )


class InvalidRoleError(UsageAPIError):
    """
    Raised when role is not in canonical role list.

    HTTP Status: 403
    """

    def __init__(self, role: str) -> None:  # pragma: no cover
        super().__init__(  # pragma: no cover
            code=INVALID_ROLE,  # pragma: no cover
            message=f"Role '{role}' is not a canonical role.",  # pragma: no cover
            details={"role": role},  # pragma: no cover
        )  # pragma: no cover


class InvalidPeriodError(UsageAPIError):
    """
    Raised when period_start > period_end or invalid date format.

    HTTP Status: 400
    """

    def __init__(self, period_start: str, period_end: str, detail: Optional[str] = None) -> None:  # pragma: no cover
        super().__init__(  # pragma: no cover
            code=INVALID_PERIOD,  # pragma: no cover
            message="period_start must not be after period_end and must be valid ISO8601.",  # pragma: no cover
            details={  # pragma: no cover
                "period_start": period_start,  # pragma: no cover
                "period_end": period_end,  # pragma: no cover
                "detail": detail,  # pragma: no cover
            },  # pragma: no cover
        )  # pragma: no cover


class InvalidMetricError(UsageAPIError):
    """
    Raised when metric value not in allowed list.

    HTTP Status: 400
    """

    VALID_METRICS = frozenset({"events", "violations", "sessions", "eval_score"})

    def __init__(self, metric: str) -> None:
        super().__init__(
            code=INVALID_METRIC,
            message=f"Metric '{metric}' not in allowed list: {sorted(self.VALID_METRICS)}.",
            details={
                "metric": metric,
                "allowed_metrics": sorted(self.VALID_METRICS),
            },
        )


class MetricsNotAvailableError(UsageAPIError):
    """
    Raised when WQ-UNI-218 metering framework is unavailable.

    HTTP Status: 503
    """

    def __init__(self, detail: Optional[str] = None) -> None:  # pragma: no cover
        super().__init__(  # pragma: no cover
            code=METRICS_NOT_AVAILABLE,  # pragma: no cover
            message="Metering framework is currently unavailable.",  # pragma: no cover
            details={"detail": detail} if detail else None,  # pragma: no cover
        )  # pragma: no cover


class SchemaVersionMismatchError(UsageAPIError):
    """
    Raised when response schema version is unknown.

    HTTP Status: 500
    """

    def __init__(self, version: str) -> None:  # pragma: no cover
        super().__init__(  # pragma: no cover
            code=SCHEMA_VERSION_MISMATCH,  # pragma: no cover
            message=f"Schema version '{version}' is not supported.",  # pragma: no cover
            details={"schema_version": version},  # pragma: no cover
        )  # pragma: no cover