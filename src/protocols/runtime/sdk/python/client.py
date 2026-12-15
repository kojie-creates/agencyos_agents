"""
runtime/sdk/python/client.py -- WQ-UNI-221

Main OBEXGATE Python SDK client.

OBEXGATEClient wraps the Public API (WQ-UNI-220) with:
- Typed request/response models
- API key or Bearer token authentication
- Retry logic with exponential backoff (via Transport)
- Error mapping to typed SDK errors (via errors module)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.protocols.runtime.sdk.python.models import (
    ArtifactResponse,
    AuditLogResponse,
    StatusResponse,
    SubmissionRequest,
    SubmissionResponse,
    TokenRequest,
    TokenResponse,
    ViolationsResponse,
)
from src.protocols.runtime.sdk.python.transport import RetryConfig, Transport, _HttpAdapter


# ---------------------------------------------------------------------------
# Client configuration
# ---------------------------------------------------------------------------

@dataclass
class OBEXGATEClientConfig:
    """
    Configuration for OBEXGATEClient.

    Fields:
        base_url        -- API base URL (e.g. "https://api.obexgate.example.com")
        api_key         -- API key (sk_live_* or sk_test_*); mutually exclusive with bearer_token
        bearer_token    -- JWT Bearer token; mutually exclusive with api_key
        retry_config    -- retry/backoff settings (defaults to 3 attempts, exponential backoff)
        timeout_seconds -- per-request timeout in seconds (default 30)
        api_version     -- URL version prefix (default "v1")
    """
    base_url: str
    api_key: Optional[str] = None
    bearer_token: Optional[str] = None
    retry_config: RetryConfig = field(default_factory=RetryConfig)
    timeout_seconds: float = 30.0
    api_version: str = "v1"


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

class OBEXGATEClient:
    """
    OBEXGATE Public API client.

    Usage:
        config = OBEXGATEClientConfig(
            base_url="https://api.obexgate.example.com",
            api_key="sk_live_abc123...",
        )
        client = OBEXGATEClient(config)
        response = client.submit(SubmissionRequest(...))

    All methods raise typed OBEXGATEError subclasses on failure.
    """

    def __init__(
        self,
        config: OBEXGATEClientConfig,
        *,
        http_adapter: Optional[_HttpAdapter] = None,
    ) -> None:
        self._config = config
        self._transport = Transport(
            base_url=config.base_url,
            api_key=config.api_key,
            bearer_token=config.bearer_token,
            retry_config=config.retry_config,
            timeout_seconds=config.timeout_seconds,
            http_adapter=http_adapter,
        )
        self._version_prefix = f"/{config.api_version}"

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def get_token(self, request: TokenRequest) -> TokenResponse:
        """
        POST /v1/auth/token

        Exchange email + credential for a short-lived JWT bearer token.

        Args:
            request -- TokenRequest with email and credential

        Returns:
            TokenResponse with token and expires_at

        Raises:
            AuthenticationError -- if credentials are invalid
            OBEXGATEError       -- on any other failure
        """
        raw = self._transport.request(
            method="POST",
            path=f"{self._version_prefix}/auth/token",
            body=request.to_dict(),
        )
        return TokenResponse.from_dict(raw)

    # ------------------------------------------------------------------
    # Submissions
    # ------------------------------------------------------------------

    def submit(self, request: SubmissionRequest) -> SubmissionResponse:
        """
        POST /v1/submissions

        Submit a candidate for governance admission evaluation.

        Args:
            request -- SubmissionRequest with system_id, schema_id, field_values

        Returns:
            SubmissionResponse with submission_id, trace_id, status, submitted_at

        Raises:
            ValidationError     -- if required fields are missing
            AuthenticationError -- if credentials are invalid
            AuthorizationError  -- if role or tier is insufficient
            RateLimitError      -- if rate limit is exceeded (retryable)
            OBEXGATEError       -- on any other failure
        """
        raw = self._transport.request(
            method="POST",
            path=f"{self._version_prefix}/submissions",
            body=request.to_dict(),
        )
        return SubmissionResponse.from_dict(raw)

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def get_status(self, submission_id: str) -> StatusResponse:
        """
        GET /v1/submissions/{submission_id}/status

        Query the enforcement status of a previously submitted candidate.

        Args:
            submission_id -- the UUID returned by submit()

        Returns:
            StatusResponse with status, enforcement_decision, violations_summary

        Raises:
            SubmissionNotFoundError -- if submission_id does not exist
            AuthenticationError     -- if credentials are invalid
            AuthorizationError      -- if role or tier is insufficient
            OBEXGATEError           -- on any other failure
        """
        raw = self._transport.request(
            method="GET",
            path=f"{self._version_prefix}/submissions/{submission_id}/status",
        )
        return StatusResponse.from_dict(raw)

    # ------------------------------------------------------------------
    # Violations
    # ------------------------------------------------------------------

    def get_violations(
        self,
        submission_id: str,
        *,
        type: Optional[str] = None,
        severity: Optional[str] = None,
    ) -> ViolationsResponse:
        """
        GET /v1/submissions/{submission_id}/violations

        Retrieve control violations for a submission. Requires auditor role.

        Args:
            submission_id -- the UUID of the submission
            type          -- filter by violation type: "ucl" | "sod" | "art14" | "all"
            severity      -- filter by severity: "critical" | "major" | "minor" | "all"

        Returns:
            ViolationsResponse with violations list and total_count

        Raises:
            SubmissionNotFoundError -- if submission_id does not exist
            InsufficientRoleError   -- if caller lacks auditor role
            OBEXGATEError           -- on any other failure
        """
        query = {}
        if type is not None:
            query["type"] = type
        if severity is not None:
            query["severity"] = severity

        raw = self._transport.request(
            method="GET",
            path=f"{self._version_prefix}/submissions/{submission_id}/violations",
            query=query or None,
        )
        return ViolationsResponse.from_dict(raw)

    # ------------------------------------------------------------------
    # Artifacts
    # ------------------------------------------------------------------

    def export_artifact(
        self,
        artifact_type: str,
        *,
        submission_id: Optional[str] = None,
        format: str = "json",
    ) -> ArtifactResponse:
        """
        GET /v1/artifacts/export

        Export a compliance artifact. Requires auditor role.

        Args:
            artifact_type   -- "audit_trail" | "evidence_package" | "compliance_report"
            submission_id   -- required for "evidence_package"
            format          -- "json" | "pdf" (default "json")

        Returns:
            ArtifactResponse with artifact_id, artifact_type, format, content

        Raises:
            ValidationError       -- if artifact_type is invalid or submission_id missing
            InsufficientRoleError -- if caller lacks auditor role
            OBEXGATEError         -- on any other failure
        """
        query: dict = {"type": artifact_type, "format": format}
        if submission_id is not None:
            query["submission_id"] = submission_id

        raw = self._transport.request(
            method="GET",
            path=f"{self._version_prefix}/artifacts/export",
            query={k: str(v) for k, v in query.items()},
        )
        return ArtifactResponse.from_dict(raw)

    # ------------------------------------------------------------------
    # Audit log
    # ------------------------------------------------------------------

    def get_audit_log(
        self,
        *,
        trace_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        event_type: Optional[str] = None,
    ) -> AuditLogResponse:
        """
        GET /v1/audit-log

        Query the immutable audit log. Requires auditor role.

        Args:
            trace_id    -- filter by trace ID
            start_date  -- ISO8601 UTC lower bound (inclusive)
            end_date    -- ISO8601 UTC upper bound (inclusive)
            event_type  -- filter by EventType value

        Returns:
            AuditLogResponse with events list, total_count, has_more

        Raises:
            InsufficientRoleError -- if caller lacks auditor role
            OBEXGATEError         -- on any other failure
        """
        query: dict = {}
        if trace_id is not None:
            query["trace_id"] = trace_id
        if start_date is not None:
            query["start_date"] = start_date
        if end_date is not None:
            query["end_date"] = end_date
        if event_type is not None:
            query["event_type"] = event_type

        raw = self._transport.request(
            method="GET",
            path=f"{self._version_prefix}/audit-log",
            query=query or None,
        )
        return AuditLogResponse.from_dict(raw)
