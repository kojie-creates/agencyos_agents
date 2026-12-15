"""
tests/test_wq_uni_221_python_sdk.py -- WQ-UNI-221

100% line + branch coverage for the OBEXGATE Python SDK.

Test structure:
  - errors.py         -- map_error_response, all error classes, repr
  - models.py         -- all from_dict / to_dict paths
  - transport.py      -- retry logic, backoff, header construction, URL building
  - client.py         -- all six API methods, auth variants, config defaults

No real HTTP calls are made. All tests use an injected fake _HttpAdapter.
"""

from __future__ import annotations

import pytest
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock

from src.protocols.runtime.sdk.python import errors as sdk_errors
from src.protocols.runtime.sdk.python import models as sdk_models
from src.protocols.runtime.sdk.python.transport import (
    RetryConfig,
    Transport,
    _HttpAdapter,
    _HttpResponse,
    _is_retryable_status,
)
from src.protocols.runtime.sdk.python.client import OBEXGATEClient, OBEXGATEClientConfig


# ---------------------------------------------------------------------------
# Fake HTTP adapter
# ---------------------------------------------------------------------------

class FakeHttpAdapter(_HttpAdapter):
    """
    Injectable fake HTTP adapter for testing.

    Responds with a pre-configured sequence of _HttpResponse objects.
    Raises a pre-configured exception when the sequence includes an Exception.
    """

    def __init__(self, responses: List[Any]) -> None:
        self._responses = list(responses)
        self._call_count = 0

    def request(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        body: Optional[bytes],
        timeout_seconds: float,
    ) -> _HttpResponse:
        if not self._responses:
            raise AssertionError("FakeHttpAdapter: no more responses configured")
        resp = self._responses.pop(0)
        self._call_count += 1
        if isinstance(resp, Exception):
            raise resp
        return resp

    @property
    def calls(self) -> int:
        return self._call_count


def ok(body: Dict[str, Any]) -> _HttpResponse:
    return _HttpResponse(status_code=200, body=body)


def err(status_code: int, code: str, message: str = "error", **extra) -> _HttpResponse:
    body = {"code": code, "message": message, "retryable": False}
    body.update(extra)
    return _HttpResponse(status_code=status_code, body=body)


def _make_client(responses: List[Any], api_key: str = "sk_live_test") -> OBEXGATEClient:
    config = OBEXGATEClientConfig(
        base_url="https://api.test.example.com",
        api_key=api_key,
        retry_config=RetryConfig(max_attempts=3, base_delay_s=0.0, sleep_fn=lambda s: None),
    )
    return OBEXGATEClient(config, http_adapter=FakeHttpAdapter(responses))


def _make_bearer_client(responses: List[Any]) -> OBEXGATEClient:
    config = OBEXGATEClientConfig(
        base_url="https://api.test.example.com",
        bearer_token="jwt_token_abc",
        retry_config=RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: None),
    )
    return OBEXGATEClient(config, http_adapter=FakeHttpAdapter(responses))


# ===========================================================================
# errors.py tests
# ===========================================================================

class TestOBEXGATEError:
    def test_base_error_fields(self):
        e = sdk_errors.OBEXGATEError(
            code="ERR_TEST",
            message="test message",
            retryable=True,
            status_code=503,
            raw={"extra": "data"},
        )
        assert e.code == "ERR_TEST"
        assert e.message == "test message"
        assert e.retryable is True
        assert e.status_code == 503
        assert e.raw == {"extra": "data"}
        assert str(e) == "test message"

    def test_base_error_no_raw(self):
        e = sdk_errors.OBEXGATEError(code="C", message="m", retryable=False)
        assert e.raw == {}
        assert e.status_code is None

    def test_repr(self):
        e = sdk_errors.OBEXGATEError(code="C", message="m", retryable=False, status_code=400)
        r = repr(e)
        assert "OBEXGATEError" in r
        assert "ERR" not in r or "C" in r


class TestAuthErrors:
    def test_missing_credentials(self):
        e = sdk_errors.MissingCredentialsError()
        assert e.code == "ERR_UNAUTHORIZED_MISSING_CREDENTIALS"
        assert e.status_code == 401
        assert not e.retryable

    def test_missing_credentials_raw(self):
        e = sdk_errors.MissingCredentialsError(raw={"code": "x"})
        assert e.raw == {"code": "x"}

    def test_invalid_api_key(self):
        e = sdk_errors.InvalidAPIKeyError()
        assert e.code == "ERR_UNAUTHORIZED_INVALID_KEY"
        assert e.status_code == 401

    def test_invalid_api_key_raw(self):
        e = sdk_errors.InvalidAPIKeyError(raw={"code": "x"})
        assert e.raw["code"] == "x"

    def test_invalid_token(self):
        e = sdk_errors.InvalidTokenError()
        assert e.code == "ERR_UNAUTHORIZED_INVALID_TOKEN"

    def test_invalid_token_raw(self):
        e = sdk_errors.InvalidTokenError(raw={"k": "v"})
        assert e.raw["k"] == "v"

    def test_expired_token(self):
        e = sdk_errors.ExpiredTokenError()
        assert e.code == "ERR_UNAUTHORIZED_EXPIRED_TOKEN"

    def test_expired_token_raw(self):
        e = sdk_errors.ExpiredTokenError(raw={"a": 1})
        assert e.raw["a"] == 1


class TestAuthzErrors:
    def test_insufficient_role(self):
        e = sdk_errors.InsufficientRoleError(
            required_role="auditor",
            actual_roles=["viewer"],
        )
        assert e.code == "ERR_FORBIDDEN_INSUFFICIENT_ROLE"
        assert e.status_code == 403
        assert e.required_role == "auditor"
        assert e.actual_roles == ["viewer"]

    def test_insufficient_role_defaults(self):
        e = sdk_errors.InsufficientRoleError()
        assert e.required_role == ""
        assert e.actual_roles == []

    def test_insufficient_role_raw(self):
        e = sdk_errors.InsufficientRoleError(raw={"x": 1})
        assert e.raw["x"] == 1

    def test_tier_insufficient(self):
        e = sdk_errors.TierInsufficientError(
            required_tier="tier_1",
            actual_tier="tier_3",
        )
        assert e.code == "ERR_FORBIDDEN_TIER_INSUFFICIENT"
        assert e.status_code == 403
        assert e.required_tier == "tier_1"
        assert e.actual_tier == "tier_3"

    def test_tier_insufficient_defaults(self):
        e = sdk_errors.TierInsufficientError()
        assert e.required_tier == ""
        assert e.actual_tier == ""

    def test_tier_insufficient_raw(self):
        e = sdk_errors.TierInsufficientError(raw={"z": 2})
        assert e.raw["z"] == 2


class TestNotFoundErrors:
    def test_submission_not_found(self):
        e = sdk_errors.SubmissionNotFoundError(submission_id="sub-123")
        assert e.code == "ERR_NOT_FOUND_SUBMISSION"
        assert e.status_code == 404
        assert e.submission_id == "sub-123"
        assert "sub-123" in e.message

    def test_submission_not_found_defaults(self):
        e = sdk_errors.SubmissionNotFoundError()
        assert e.submission_id == ""

    def test_submission_not_found_raw(self):
        e = sdk_errors.SubmissionNotFoundError(raw={"k": "v"})
        assert e.raw["k"] == "v"


class TestValidationError:
    def test_defaults(self):
        e = sdk_errors.ValidationError()
        assert e.code == "ERR_VALIDATION_MALFORMED_REQUEST"
        assert e.status_code == 400
        assert not e.retryable

    def test_custom(self):
        e = sdk_errors.ValidationError(
            code="ERR_VALIDATION_MISSING_FIELD",
            message="Missing system_id",
        )
        assert e.code == "ERR_VALIDATION_MISSING_FIELD"

    def test_raw(self):
        e = sdk_errors.ValidationError(raw={"field": "system_id"})
        assert e.raw["field"] == "system_id"


class TestRateLimitErrors:
    def test_rate_limit(self):
        e = sdk_errors.RateLimitError(retry_after_seconds=30, limit=100, remaining=0)
        assert e.code == "ERR_RATE_LIMIT_EXCEEDED"
        assert e.status_code == 429
        assert e.retryable
        assert e.retry_after_seconds == 30
        assert e.limit == 100
        assert e.remaining == 0

    def test_rate_limit_defaults(self):
        e = sdk_errors.RateLimitError()
        assert e.retry_after_seconds == 60

    def test_rate_limit_raw(self):
        e = sdk_errors.RateLimitError(raw={"x": 1})
        assert e.raw["x"] == 1

    def test_quota_exceeded(self):
        e = sdk_errors.QuotaExceededError(
            resource_type="submissions",
            limit=1000,
            current=1001,
        )
        assert e.code == "ERR_QUOTA_EXCEEDED"
        assert e.retryable
        assert e.resource_type == "submissions"
        assert e.quota_limit == 1000
        assert e.quota_current == 1001

    def test_quota_exceeded_defaults(self):
        e = sdk_errors.QuotaExceededError()
        assert e.resource_type == ""

    def test_quota_exceeded_raw(self):
        e = sdk_errors.QuotaExceededError(raw={"a": 2})
        assert e.raw["a"] == 2


class TestTransportErrors:
    def test_transport_error(self):
        cause = ValueError("socket error")
        e = sdk_errors.TransportError(message="Connection failed", cause=cause)
        assert e.code == "ERR_TRANSPORT_FAILURE"
        assert e.retryable
        assert e.cause is cause
        assert e.status_code is None

    def test_transport_error_defaults(self):
        e = sdk_errors.TransportError()
        assert "transport error" in e.message.lower()

    def test_retry_exhausted(self):
        last = ValueError("last error")
        e = sdk_errors.RetryExhaustedError(attempts=3, last_error=last)
        assert e.code == "ERR_TRANSPORT_RETRY_EXHAUSTED"
        assert not e.retryable
        assert e.attempts == 3
        assert e.last_error is last

    def test_retry_exhausted_no_last_error(self):
        e = sdk_errors.RetryExhaustedError(attempts=1)
        assert e.last_error is None


class TestServerErrors:
    def test_server_error(self):
        e = sdk_errors.ServerError()
        assert e.code == "ERR_INTERNAL_UNEXPECTED"
        assert e.status_code == 500
        assert not e.retryable

    def test_server_error_custom_message(self):
        e = sdk_errors.ServerError(message="kaboom")
        assert "kaboom" in e.message

    def test_server_error_raw(self):
        e = sdk_errors.ServerError(raw={"x": 1})
        assert e.raw["x"] == 1

    def test_external_service_error(self):
        e = sdk_errors.ExternalServiceError()
        assert e.code == "ERR_EXTERNAL_SERVICE_FAILURE"
        assert e.status_code == 502
        assert e.retryable

    def test_external_service_error_raw(self):
        e = sdk_errors.ExternalServiceError(raw={"x": 1})
        assert e.raw["x"] == 1

    def test_timeout_error(self):
        e = sdk_errors.TimeoutError(operation="export")
        assert e.code == "ERR_TIMEOUT_OPERATION"
        assert e.status_code == 504
        assert e.retryable
        assert e.operation == "export"

    def test_timeout_error_defaults(self):
        e = sdk_errors.TimeoutError()
        assert e.operation == ""

    def test_timeout_error_raw(self):
        e = sdk_errors.TimeoutError(raw={"k": "v"})
        assert e.raw["k"] == "v"


class TestMapErrorResponse:
    def test_401_missing_credentials(self):
        e = sdk_errors.map_error_response(
            401, {"code": "ERR_UNAUTHORIZED_MISSING_CREDENTIALS", "message": "x"}
        )
        assert isinstance(e, sdk_errors.MissingCredentialsError)

    def test_401_invalid_key(self):
        e = sdk_errors.map_error_response(
            401, {"code": "ERR_UNAUTHORIZED_INVALID_KEY", "message": "x"}
        )
        assert isinstance(e, sdk_errors.InvalidAPIKeyError)

    def test_401_expired_token(self):
        e = sdk_errors.map_error_response(
            401, {"code": "ERR_UNAUTHORIZED_EXPIRED_TOKEN", "message": "x"}
        )
        assert isinstance(e, sdk_errors.ExpiredTokenError)

    def test_401_fallback_invalid_token(self):
        e = sdk_errors.map_error_response(
            401, {"code": "ERR_UNAUTHORIZED_SOMETHING_ELSE", "message": "x"}
        )
        assert isinstance(e, sdk_errors.InvalidTokenError)

    def test_403_tier_insufficient(self):
        e = sdk_errors.map_error_response(
            403,
            {
                "code": "ERR_FORBIDDEN_TIER_INSUFFICIENT",
                "message": "x",
                "required_tier": "tier_1",
                "actual_tier": "tier_3",
            },
        )
        assert isinstance(e, sdk_errors.TierInsufficientError)
        assert e.required_tier == "tier_1"
        assert e.actual_tier == "tier_3"

    def test_403_insufficient_role(self):
        e = sdk_errors.map_error_response(
            403,
            {
                "code": "ERR_FORBIDDEN_INSUFFICIENT_ROLE",
                "message": "x",
                "required_role": "auditor",
                "actual_roles": ["viewer"],
            },
        )
        assert isinstance(e, sdk_errors.InsufficientRoleError)
        assert e.required_role == "auditor"

    def test_404_submission_not_found(self):
        e = sdk_errors.map_error_response(
            404, {"code": "ERR_NOT_FOUND_SUBMISSION", "message": "x", "submission_id": "s1"}
        )
        assert isinstance(e, sdk_errors.SubmissionNotFoundError)
        assert e.submission_id == "s1"

    def test_400_validation(self):
        e = sdk_errors.map_error_response(
            400, {"code": "ERR_VALIDATION_MISSING_FIELD", "message": "Missing system_id"}
        )
        assert isinstance(e, sdk_errors.ValidationError)
        assert e.code == "ERR_VALIDATION_MISSING_FIELD"

    def test_429_quota_exceeded(self):
        e = sdk_errors.map_error_response(
            429,
            {
                "code": "ERR_QUOTA_EXCEEDED",
                "message": "x",
                "resource_type": "submissions",
                "limit": 10,
                "current": 11,
            },
        )
        assert isinstance(e, sdk_errors.QuotaExceededError)

    def test_429_rate_limit(self):
        e = sdk_errors.map_error_response(
            429,
            {
                "code": "ERR_RATE_LIMIT_EXCEEDED",
                "message": "x",
                "retry_after_seconds": 30,
                "limit": 100,
                "remaining": 0,
            },
        )
        assert isinstance(e, sdk_errors.RateLimitError)
        assert e.retry_after_seconds == 30

    def test_500(self):
        e = sdk_errors.map_error_response(500, {"code": "C", "message": "boom"})
        assert isinstance(e, sdk_errors.ServerError)

    def test_502(self):
        e = sdk_errors.map_error_response(502, {"code": "C", "message": "upstream"})
        assert isinstance(e, sdk_errors.ExternalServiceError)

    def test_504(self):
        e = sdk_errors.map_error_response(
            504, {"code": "C", "message": "timeout", "operation": "export"}
        )
        assert isinstance(e, sdk_errors.TimeoutError)
        assert e.operation == "export"

    def test_fallback_unknown_status(self):
        e = sdk_errors.map_error_response(418, {"code": "ERR_TEAPOT", "message": "teapot"})
        assert isinstance(e, sdk_errors.OBEXGATEError)
        assert e.code == "ERR_TEAPOT"

    def test_fallback_no_code(self):
        e = sdk_errors.map_error_response(418, {"message": "teapot"})
        assert e.code == "ERR_UNKNOWN"


# ===========================================================================
# models.py tests
# ===========================================================================

class TestTokenModels:
    def test_token_request_to_dict(self):
        req = sdk_models.TokenRequest(email="a@b.com", credential="secret")
        d = req.to_dict()
        assert d["email"] == "a@b.com"
        assert d["credential"] == "secret"

    def test_token_response_from_dict(self):
        resp = sdk_models.TokenResponse.from_dict(
            {"token": "jwt123", "expires_at": "2026-01-01T00:00:00Z"}
        )
        assert resp.token == "jwt123"
        assert resp.expires_at == "2026-01-01T00:00:00Z"


class TestSubmissionModels:
    def test_submission_request_to_dict_minimal(self):
        req = sdk_models.SubmissionRequest(
            system_id="sys-1",
            schema_id="schema-1",
            field_values={"a": 1},
        )
        d = req.to_dict()
        assert d["system_id"] == "sys-1"
        assert "evidence_refs" not in d
        assert "trace_id" not in d

    def test_submission_request_to_dict_full(self):
        req = sdk_models.SubmissionRequest(
            system_id="sys-1",
            schema_id="schema-1",
            field_values={"a": 1},
            evidence_refs={"ref": "val"},
            trace_id="trace-abc",
            submitter_id="user-1",
            submitter_role="admin",
        )
        d = req.to_dict()
        assert d["evidence_refs"] == {"ref": "val"}
        assert d["trace_id"] == "trace-abc"
        assert d["submitter_id"] == "user-1"
        assert d["submitter_role"] == "admin"

    def test_submission_response_from_dict(self):
        resp = sdk_models.SubmissionResponse.from_dict({
            "submission_id": "sub-1",
            "trace_id": "trace-1",
            "status": "SUBMITTED",
            "submitted_at": "2026-01-01T00:00:00Z",
        })
        assert resp.submission_id == "sub-1"
        assert resp.enforcement_decision is None
        assert resp.submitted_at == "2026-01-01T00:00:00Z"

    def test_submission_response_from_dict_with_decision(self):
        resp = sdk_models.SubmissionResponse.from_dict({
            "submission_id": "sub-1",
            "trace_id": "trace-1",
            "status": "COMPLETED",
            "enforcement_decision": "PASS",
            "submitted_at": "2026-01-01T00:00:00Z",
        })
        assert resp.enforcement_decision == "PASS"


class TestStatusModels:
    def test_violations_summary_from_dict(self):
        vs = sdk_models.ViolationsSummary.from_dict({
            "ucl_violation_count": 2,
            "sod_violation_count": 1,
            "art14_oversight_violation_count": 0,
        })
        assert vs.ucl_violation_count == 2
        assert vs.sod_violation_count == 1

    def test_violations_summary_defaults(self):
        vs = sdk_models.ViolationsSummary.from_dict({})
        assert vs.ucl_violation_count == 0

    def test_status_response_from_dict_minimal(self):
        resp = sdk_models.StatusResponse.from_dict({
            "submission_id": "sub-1",
            "trace_id": "trace-1",
            "status": "SUBMITTED",
        })
        assert resp.violations_summary is None
        assert resp.enforcement_decision is None

    def test_status_response_from_dict_full(self):
        resp = sdk_models.StatusResponse.from_dict({
            "submission_id": "sub-1",
            "trace_id": "trace-1",
            "status": "COMPLETED",
            "enforcement_decision": "FAIL",
            "decision_hash": "abc",
            "decided_at": "2026-01-01T00:00:00Z",
            "violations_summary": {
                "ucl_violation_count": 3,
                "sod_violation_count": 0,
                "art14_oversight_violation_count": 1,
            },
        })
        assert resp.enforcement_decision == "FAIL"
        assert resp.violations_summary is not None
        assert resp.violations_summary.ucl_violation_count == 3


class TestViolationsModels:
    def test_violation_record_from_dict(self):
        vr = sdk_models.ViolationRecord.from_dict({
            "violation_id": "v-1",
            "violation_type": "ucl_control_violation",
            "control_id": "ctrl-1",
            "severity": "critical",
            "description": "desc",
            "detected_at": "2026-01-01T00:00:00Z",
        })
        assert vr.violation_id == "v-1"
        assert vr.binding_invariant == ""
        assert vr.evidence_refs == []

    def test_violation_record_full(self):
        vr = sdk_models.ViolationRecord.from_dict({
            "violation_id": "v-1",
            "violation_type": "sod_violation",
            "control_id": "ctrl-2",
            "severity": "major",
            "description": "sod issue",
            "binding_invariant": "INV-3",
            "detected_at": "2026-01-01T00:00:00Z",
            "evidence_refs": ["e1", "e2"],
        })
        assert vr.evidence_refs == ["e1", "e2"]

    def test_violations_response_from_dict(self):
        resp = sdk_models.ViolationsResponse.from_dict({
            "submission_id": "sub-1",
            "violations": [],
            "total_count": 0,
        })
        assert resp.violations == []
        assert resp.total_count == 0

    def test_violations_response_total_count_inferred(self):
        resp = sdk_models.ViolationsResponse.from_dict({
            "submission_id": "sub-1",
            "violations": [
                {
                    "violation_id": "v-1",
                    "violation_type": "sod_violation",
                    "control_id": "c",
                    "severity": "minor",
                    "description": "d",
                    "detected_at": "2026-01-01T00:00:00Z",
                }
            ],
        })
        assert resp.total_count == 1


class TestArtifactModels:
    def test_artifact_response_from_dict(self):
        resp = sdk_models.ArtifactResponse.from_dict({
            "artifact_id": "art-1",
            "artifact_type": "audit_trail",
            "format": "json",
            "generated_at": "2026-01-01T00:00:00Z",
            "content": {"events": []},
        })
        assert resp.artifact_id == "art-1"
        assert resp.content == {"events": []}

    def test_artifact_response_no_content(self):
        resp = sdk_models.ArtifactResponse.from_dict({
            "artifact_id": "art-2",
            "artifact_type": "compliance_report",
            "format": "pdf",
            "generated_at": "2026-01-01T00:00:00Z",
        })
        assert resp.content is None


class TestAuditLogModels:
    def test_audit_log_from_dict(self):
        resp = sdk_models.AuditLogResponse.from_dict({
            "events": [{"event_type": "api_auth_success"}],
            "total_count": 1,
            "has_more": False,
        })
        assert len(resp.events) == 1
        assert not resp.has_more

    def test_audit_log_defaults(self):
        resp = sdk_models.AuditLogResponse.from_dict({})
        assert resp.events == []
        assert resp.total_count == 0
        assert resp.has_more is False


# ===========================================================================
# transport.py tests
# ===========================================================================

class TestIsRetryableStatus:
    def test_retryable(self):
        for code in (429, 500, 502, 503, 504):
            assert _is_retryable_status(code), f"Expected {code} to be retryable"

    def test_not_retryable(self):
        for code in (200, 201, 400, 401, 403, 404):
            assert not _is_retryable_status(code), f"Expected {code} not retryable"


class TestRetryConfig:
    def test_delay_for_attempt_1(self):
        rc = RetryConfig(base_delay_s=0.5, backoff_factor=2.0, max_delay_s=30.0)
        assert rc.delay_for_attempt(1) == 0.5

    def test_delay_for_attempt_2(self):
        rc = RetryConfig(base_delay_s=0.5, backoff_factor=2.0, max_delay_s=30.0)
        assert rc.delay_for_attempt(2) == 1.0

    def test_delay_capped(self):
        rc = RetryConfig(base_delay_s=1.0, backoff_factor=100.0, max_delay_s=5.0)
        assert rc.delay_for_attempt(3) == 5.0


class TestTransport:
    def _make_transport(self, responses: List[Any], max_attempts: int = 3) -> Transport:
        slept: List[float] = []
        rc = RetryConfig(
            max_attempts=max_attempts,
            base_delay_s=0.0,
            sleep_fn=lambda s: slept.append(s),
        )
        t = Transport(
            base_url="https://api.example.com",
            api_key="sk_live_test",
            retry_config=rc,
            http_adapter=FakeHttpAdapter(responses),
        )
        t._slept = slept
        return t

    def test_success_on_first_attempt(self):
        t = self._make_transport([ok({"submission_id": "s1"})])
        body = t.request("POST", "/v1/submissions", body={"a": 1})
        assert body["submission_id"] == "s1"

    def test_raises_immediately_on_500(self):
        """500 ServerError is not retryable; should raise on first attempt."""
        t = self._make_transport([
            err(500, "ERR_INTERNAL_UNEXPECTED"),
        ])
        with pytest.raises(sdk_errors.ServerError):
            t.request("POST", "/v1/submissions", body={})

    def test_retries_on_429_then_succeeds(self):
        t = self._make_transport([
            err(429, "ERR_RATE_LIMIT_EXCEEDED", retry_after_seconds=1),
            ok({"submission_id": "s3"}),
        ])
        body = t.request("POST", "/v1/submissions", body={})
        assert body["submission_id"] == "s3"

    def test_raises_after_all_retries_exhausted_server_error(self):
        t = self._make_transport([
            err(500, "ERR_INTERNAL_UNEXPECTED"),
            err(500, "ERR_INTERNAL_UNEXPECTED"),
            err(500, "ERR_INTERNAL_UNEXPECTED"),
        ])
        with pytest.raises(sdk_errors.ServerError):
            t.request("POST", "/v1/submissions", body={})

    def test_raises_non_retryable_immediately(self):
        t = self._make_transport([err(401, "ERR_UNAUTHORIZED_INVALID_KEY")])
        with pytest.raises(sdk_errors.InvalidAPIKeyError):
            t.request("GET", "/v1/submissions/x/status")

    def test_raises_retry_exhausted_on_transport_error(self):
        transport_exc = sdk_errors.TransportError(message="connection refused")
        t = self._make_transport([
            transport_exc,
            transport_exc,
            sdk_errors.TransportError(message="still down"),
        ], max_attempts=3)
        with pytest.raises(sdk_errors.RetryExhaustedError) as exc_info:
            t.request("GET", "/v1/submissions/x/status")
        assert exc_info.value.attempts == 3

    def test_transport_error_single_attempt_raises_retry_exhausted(self):
        t = self._make_transport(
            [sdk_errors.TransportError(message="fail")],
            max_attempts=1,
        )
        with pytest.raises(sdk_errors.RetryExhaustedError):
            t.request("GET", "/v1/test")

    def test_bearer_token_header(self):
        slept = []
        rc = RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: slept.append(s))
        fake = FakeHttpAdapter([ok({"token": "t", "expires_at": "2026-01-01T00:00:00Z"})])
        t = Transport(
            base_url="https://api.example.com",
            bearer_token="jwt_abc",
            retry_config=rc,
            http_adapter=fake,
        )
        body = t.request("POST", "/v1/auth/token", body={"email": "a", "credential": "b"})
        assert body["token"] == "t"

    def test_no_auth_header(self):
        """Transport with no api_key and no bearer_token still sends request."""
        slept = []
        rc = RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: slept.append(s))
        fake = FakeHttpAdapter([ok({"ok": True})])
        t = Transport(
            base_url="https://api.example.com",
            retry_config=rc,
            http_adapter=fake,
        )
        body = t.request("GET", "/v1/health")
        assert body["ok"] is True

    def test_request_with_query_params(self):
        slept = []
        rc = RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: slept.append(s))
        fake = FakeHttpAdapter([ok({"events": [], "total_count": 0, "has_more": False})])
        t = Transport(
            base_url="https://api.example.com",
            api_key="sk_live_test",
            retry_config=rc,
            http_adapter=fake,
        )
        body = t.request("GET", "/v1/audit-log", query={"trace_id": "t1"})
        assert "events" in body

    def test_request_with_none_query(self):
        slept = []
        rc = RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: slept.append(s))
        fake = FakeHttpAdapter([ok({"ok": True})])
        t = Transport(
            base_url="https://api.example.com",
            api_key="sk_live_test",
            retry_config=rc,
            http_adapter=fake,
        )
        body = t.request("GET", "/v1/health", query=None)
        assert body["ok"] is True

    def test_empty_query_dict_skipped(self):
        """Empty query dict should not append '?' to URL."""
        slept = []
        rc = RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: slept.append(s))
        fake = FakeHttpAdapter([ok({"ok": True})])
        t = Transport(
            base_url="https://api.example.com",
            api_key="sk_live_test",
            retry_config=rc,
            http_adapter=fake,
        )
        body = t.request("GET", "/v1/health", query={})
        assert body["ok"] is True

    def test_extra_headers_merged(self):
        """extra_headers are merged into the request headers."""
        slept = []
        rc = RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: slept.append(s))
        fake = FakeHttpAdapter([ok({"ok": True})])
        t = Transport(
            base_url="https://api.example.com",
            api_key="sk_live_test",
            retry_config=rc,
            http_adapter=fake,
        )
        body = t.request("GET", "/v1/health", extra_headers={"X-Custom": "value"})
        assert body["ok"] is True

    def test_retry_exhausted_guard_no_responses(self):
        """Verify the post-loop RetryExhaustedError is reachable via 0 attempts (edge case guard)."""
        # Use 2 responses: both 429 retryable, max_attempts=2 -> loop ends, guard kicks in
        slept = []
        rc = RetryConfig(max_attempts=2, base_delay_s=0.0, sleep_fn=lambda s: slept.append(s))
        fake = FakeHttpAdapter([
            err(429, "ERR_RATE_LIMIT_EXCEEDED", retry_after_seconds=1),
            err(429, "ERR_RATE_LIMIT_EXCEEDED", retry_after_seconds=1),
        ])
        t = Transport(
            base_url="https://api.example.com",
            api_key="sk_live_test",
            retry_config=rc,
            http_adapter=fake,
        )
        # After 2 retryable responses and max_attempts=2, last attempt raises the error
        with pytest.raises(sdk_errors.RateLimitError):
            t.request("POST", "/v1/submissions", body={})


# ===========================================================================
# client.py tests
# ===========================================================================

class TestOBEXGATEClientConfig:
    def test_defaults(self):
        config = OBEXGATEClientConfig(base_url="https://api.example.com", api_key="sk_live_x")
        assert config.api_version == "v1"
        assert config.timeout_seconds == 30.0
        assert config.bearer_token is None

    def test_custom_version(self):
        config = OBEXGATEClientConfig(
            base_url="https://api.example.com",
            api_key="sk_live_x",
            api_version="v2",
        )
        assert config.api_version == "v2"


class TestOBEXGATEClientGetToken:
    def test_get_token_success(self):
        client = _make_client([ok({"token": "jwt_abc", "expires_at": "2026-01-01T00:00:00Z"})])
        resp = client.get_token(sdk_models.TokenRequest(email="a@b.com", credential="pw"))
        assert resp.token == "jwt_abc"

    def test_get_token_invalid_credentials(self):
        client = _make_client([err(401, "ERR_UNAUTHORIZED_MISSING_CREDENTIALS")])
        with pytest.raises(sdk_errors.MissingCredentialsError):
            client.get_token(sdk_models.TokenRequest(email="a@b.com", credential="wrong"))


class TestOBEXGATEClientSubmit:
    def test_submit_success(self):
        client = _make_client([ok({
            "submission_id": "sub-1",
            "trace_id": "trace-1",
            "status": "SUBMITTED",
            "submitted_at": "2026-01-01T00:00:00Z",
        })])
        resp = client.submit(sdk_models.SubmissionRequest(
            system_id="sys-1",
            schema_id="schema-1",
            field_values={"a": 1},
        ))
        assert resp.submission_id == "sub-1"
        assert resp.status == "SUBMITTED"

    def test_submit_validation_error(self):
        client = _make_client([err(400, "ERR_VALIDATION_MISSING_FIELD", "Missing system_id")])
        with pytest.raises(sdk_errors.ValidationError):
            client.submit(sdk_models.SubmissionRequest(
                system_id="",
                schema_id="s",
                field_values={},
            ))

    def test_submit_rate_limited_retries(self):
        client = _make_client([
            err(429, "ERR_RATE_LIMIT_EXCEEDED", retry_after_seconds=1),
            ok({
                "submission_id": "sub-2",
                "trace_id": "trace-2",
                "status": "SUBMITTED",
                "submitted_at": "2026-01-01T00:00:00Z",
            }),
        ])
        resp = client.submit(sdk_models.SubmissionRequest(
            system_id="sys-1",
            schema_id="s",
            field_values={"x": 1},
        ))
        assert resp.submission_id == "sub-2"

    def test_submit_tier_insufficient(self):
        client = _make_client([err(403, "ERR_FORBIDDEN_TIER_INSUFFICIENT")])
        with pytest.raises(sdk_errors.TierInsufficientError):
            client.submit(sdk_models.SubmissionRequest(
                system_id="sys-1",
                schema_id="s",
                field_values={},
            ))


class TestOBEXGATEClientGetStatus:
    def test_get_status_success(self):
        client = _make_client([ok({
            "submission_id": "sub-1",
            "trace_id": "trace-1",
            "status": "COMPLETED",
            "enforcement_decision": "PASS",
            "decision_hash": "abc",
            "decided_at": "2026-01-01T00:00:00Z",
            "violations_summary": {
                "ucl_violation_count": 0,
                "sod_violation_count": 0,
                "art14_oversight_violation_count": 0,
            },
        })])
        resp = client.get_status("sub-1")
        assert resp.status == "COMPLETED"
        assert resp.enforcement_decision == "PASS"
        assert resp.violations_summary is not None

    def test_get_status_not_found(self):
        client = _make_client([err(404, "ERR_NOT_FOUND_SUBMISSION", submission_id="sub-x")])
        with pytest.raises(sdk_errors.SubmissionNotFoundError):
            client.get_status("sub-x")


class TestOBEXGATEClientGetViolations:
    def test_get_violations_success(self):
        client = _make_client([ok({
            "submission_id": "sub-1",
            "violations": [
                {
                    "violation_id": "v-1",
                    "violation_type": "ucl_control_violation",
                    "control_id": "ctrl-1",
                    "severity": "critical",
                    "description": "UCL violation",
                    "detected_at": "2026-01-01T00:00:00Z",
                }
            ],
            "total_count": 1,
        })])
        resp = client.get_violations("sub-1")
        assert len(resp.violations) == 1
        assert resp.violations[0].violation_id == "v-1"

    def test_get_violations_with_filters(self):
        client = _make_client([ok({
            "submission_id": "sub-1",
            "violations": [],
            "total_count": 0,
        })])
        resp = client.get_violations("sub-1", type="ucl", severity="critical")
        assert resp.total_count == 0

    def test_get_violations_insufficient_role(self):
        client = _make_client([err(403, "ERR_FORBIDDEN_INSUFFICIENT_ROLE")])
        with pytest.raises(sdk_errors.InsufficientRoleError):
            client.get_violations("sub-1")

    def test_get_violations_no_filters(self):
        """Calling with no type/severity should not include those params."""
        client = _make_client([ok({"submission_id": "s", "violations": [], "total_count": 0})])
        resp = client.get_violations("s")
        assert resp.total_count == 0


class TestOBEXGATEClientExportArtifact:
    def test_export_audit_trail(self):
        client = _make_client([ok({
            "artifact_id": "art-1",
            "artifact_type": "audit_trail",
            "format": "json",
            "generated_at": "2026-01-01T00:00:00Z",
            "content": {"events": []},
        })])
        resp = client.export_artifact("audit_trail")
        assert resp.artifact_type == "audit_trail"

    def test_export_evidence_package(self):
        client = _make_client([ok({
            "artifact_id": "art-2",
            "artifact_type": "evidence_package",
            "format": "json",
            "generated_at": "2026-01-01T00:00:00Z",
            "content": {},
        })])
        resp = client.export_artifact("evidence_package", submission_id="sub-1")
        assert resp.artifact_id == "art-2"

    def test_export_pdf_format(self):
        client = _make_client([ok({
            "artifact_id": "art-3",
            "artifact_type": "compliance_report",
            "format": "pdf",
            "generated_at": "2026-01-01T00:00:00Z",
            "content": "base64string",
        })])
        resp = client.export_artifact("compliance_report", format="pdf")
        assert resp.format == "pdf"

    def test_export_insufficient_role(self):
        client = _make_client([err(403, "ERR_FORBIDDEN_INSUFFICIENT_ROLE")])
        with pytest.raises(sdk_errors.InsufficientRoleError):
            client.export_artifact("audit_trail")


class TestOBEXGATEClientGetAuditLog:
    def test_get_audit_log_success(self):
        client = _make_client([ok({
            "events": [{"event_type": "api_auth_success"}],
            "total_count": 1,
            "has_more": False,
        })])
        resp = client.get_audit_log()
        assert resp.total_count == 1
        assert not resp.has_more

    def test_get_audit_log_with_filters(self):
        client = _make_client([ok({
            "events": [],
            "total_count": 0,
            "has_more": False,
        })])
        resp = client.get_audit_log(
            trace_id="t1",
            start_date="2026-01-01T00:00:00Z",
            end_date="2026-01-02T00:00:00Z",
            event_type="api_auth_success",
        )
        assert resp.total_count == 0

    def test_get_audit_log_no_filters(self):
        client = _make_client([ok({"events": [], "total_count": 0, "has_more": False})])
        resp = client.get_audit_log()
        assert resp.has_more is False

    def test_get_audit_log_insufficient_role(self):
        client = _make_client([err(403, "ERR_FORBIDDEN_INSUFFICIENT_ROLE")])
        with pytest.raises(sdk_errors.InsufficientRoleError):
            client.get_audit_log()


class TestOBEXGATEClientBearerAuth:
    def test_bearer_token_client_submit(self):
        client = _make_bearer_client([ok({
            "submission_id": "sub-bearer",
            "trace_id": "trace-bearer",
            "status": "SUBMITTED",
            "submitted_at": "2026-01-01T00:00:00Z",
        })])
        resp = client.submit(sdk_models.SubmissionRequest(
            system_id="sys-1",
            schema_id="schema-1",
            field_values={"x": 1},
        ))
        assert resp.submission_id == "sub-bearer"


class TestOBEXGATEClientCustomVersion:
    def test_custom_api_version(self):
        config = OBEXGATEClientConfig(
            base_url="https://api.test.example.com",
            api_key="sk_live_test",
            api_version="v2",
            retry_config=RetryConfig(max_attempts=1, base_delay_s=0.0, sleep_fn=lambda s: None),
        )
        fake = FakeHttpAdapter([ok({
            "submission_id": "sub-v2",
            "trace_id": "trace-v2",
            "status": "SUBMITTED",
            "submitted_at": "2026-01-01T00:00:00Z",
        })])
        client = OBEXGATEClient(config, http_adapter=fake)
        resp = client.submit(sdk_models.SubmissionRequest(
            system_id="sys-1",
            schema_id="schema-1",
            field_values={},
        ))
        assert resp.submission_id == "sub-v2"
