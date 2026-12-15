"""
Tests for WQ-UNI-164: OBEXGATE Exception Authorization API Surface
====================================================================
Success criteria covered:
  1. authorize success — valid T2/T3 + eligible control returns AttestationRecord-shaped response
  2. authorize rejected (T1 control) — ExceptionNotEligibleError → 403
  3. authorize rejected (STRUCTURAL resolution type) — ExceptionNotEligibleError → 403
  4. active listing — returns only non-expired exceptions
  5. resolve — resets escalation counter for violation_id
  6. auth required — unauthenticated requests to all three endpoints return 401
  7. authorize with exhausted escalation state — ExceptionExhaustedError → 409
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.compliance.invariant.exception_registry import (
    ExceptionRegistry,
    ExceptionNotEligibleError,
    ExceptionExhaustedError,
    JustificationType,
    ExceptionEscalationState,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _future_iso(hours: int = 48) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def _past_iso(hours: int = 1) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


def _remediation_fields() -> dict:
    return {
        "target_condition_id": "cond-001",
        "responsible_actor": "eng-actor-1",
        "expected_resolution_time": _future_iso(72),
    }


def _consequence_owner() -> str:
    return "engineering"


def _accountable_role() -> str:
    return "engineering"


def _ownership_basis() -> str:
    return "Policy authority over remediation execution"


def _make_registry() -> ExceptionRegistry:
    return ExceptionRegistry()


# T2 control registered in the UCL criticality registry (Key Rotation Policy)
_T2_CONTROL = "UCL-003"
# T1 control registered in the UCL criticality registry (Content Integrity Hashing)
_T1_CONTROL = "UCL-001"


# ---------------------------------------------------------------------------
# Success Criterion 1: authorize_exception succeeds for valid T2 control
# ---------------------------------------------------------------------------

class TestAuthorizeSuccess(unittest.TestCase):

    def test_authorize_exception_returns_attestation_record(self):
        registry = _make_registry()
        record = registry.authorize_exception(
            violation_id="viol-001",
            control_id=_T2_CONTROL,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="OperatorAuthority",
            expires_at=_future_iso(),
            scope="org:org-001",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert record.exception_id, "exception_id must be non-empty"
        assert record.violation_id == "viol-001"
        assert record.control_id == _T2_CONTROL
        assert record.authorized_by == "Architect"
        assert record.authority_basis == "OperatorAuthority"
        assert record.expires_at is not None
        assert record.granted_at is not None

    def test_authorize_exception_escalation_state_nominal_on_first(self):
        registry = _make_registry()
        registry.authorize_exception(
            violation_id="viol-002",
            control_id=_T2_CONTROL,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="OperatorAuthority",
            expires_at=_future_iso(),
            scope="org:org-001",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        state = registry.get_escalation_state(_T2_CONTROL, "viol-002")
        assert state == ExceptionEscalationState.NOMINAL


# ---------------------------------------------------------------------------
# Success Criterion 2: T1 control rejected
# ---------------------------------------------------------------------------

class TestAuthorizeRejectedT1(unittest.TestCase):

    def test_t1_control_raises_not_eligible(self):
        registry = _make_registry()
        with self.assertRaises(ExceptionNotEligibleError) as ctx:
            registry.authorize_exception(
                violation_id="viol-t1",
                control_id=_T1_CONTROL,
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="OperatorAuthority",
                expires_at=_future_iso(),
                scope="org:org-001",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )
        assert "Tier 1" in str(ctx.exception) or "T1" in str(ctx.exception) or "never-exceptionable" in str(ctx.exception)


# ---------------------------------------------------------------------------
# Success Criterion 3: STRUCTURAL resolution type rejected
# ---------------------------------------------------------------------------

class TestAuthorizeRejectedStructural(unittest.TestCase):

    def test_structural_resolution_raises_not_eligible(self):
        registry = _make_registry()
        with self.assertRaises(ExceptionNotEligibleError) as ctx:
            registry.authorize_exception(
                violation_id="viol-struct",
                control_id=_T2_CONTROL,
                resolution_type=ResolutionType.STRUCTURAL,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="OperatorAuthority",
                expires_at=_future_iso(),
                scope="org:org-001",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )
        assert "STRUCTURAL" in str(ctx.exception)


# ---------------------------------------------------------------------------
# Success Criterion 4: active listing — only non-expired exceptions returned
# ---------------------------------------------------------------------------

class TestActiveListing(unittest.TestCase):

    def test_get_active_exception_returns_non_expired(self):
        registry = _make_registry()
        registry.authorize_exception(
            violation_id="viol-active",
            control_id=_T2_CONTROL,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="OperatorAuthority",
            expires_at=_future_iso(48),
            scope="org:org-001",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        current_time = datetime.now(timezone.utc).isoformat()
        record = registry.get_active_exception("viol-active", current_time)
        assert record is not None
        assert record.violation_id == "viol-active"

    def test_get_active_exception_returns_none_for_expired(self):
        registry = _make_registry()
        # Manually inject an expired record by patching authorize to set past expires_at
        # Use a registry with modified record directly
        registry.authorize_exception(
            violation_id="viol-expired",
            control_id=_T2_CONTROL,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="OperatorAuthority",
            expires_at=_future_iso(48),
            scope="org:org-001",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        # Ask with a far-future current_time so the exception appears expired
        far_future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        record = registry.get_active_exception("viol-expired", far_future)
        assert record is None

    def test_no_active_exception_for_unknown_violation(self):
        registry = _make_registry()
        current_time = datetime.now(timezone.utc).isoformat()
        record = registry.get_active_exception("unknown-viol", current_time)
        assert record is None


# ---------------------------------------------------------------------------
# Success Criterion 5: resolve resets escalation counter
# ---------------------------------------------------------------------------

class TestResolve(unittest.TestCase):

    def test_record_resolution_resets_escalation_counter(self):
        registry = _make_registry()
        # Authorize enough times to hit ELEVATED
        for i in range(3):
            registry.authorize_exception(
                violation_id="viol-reset",
                control_id=_T2_CONTROL,
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="OperatorAuthority",
                expires_at=_future_iso(48),
                scope="org:org-001",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )
        state_before = registry.get_escalation_state(_T2_CONTROL, "viol-reset")
        assert state_before == ExceptionEscalationState.ELEVATED

        registry.record_resolution("viol-reset")
        state_after = registry.get_escalation_state(_T2_CONTROL, "viol-reset")
        assert state_after == ExceptionEscalationState.NOMINAL

    def test_record_resolution_does_not_affect_other_violations(self):
        registry = _make_registry()
        for i in range(3):
            registry.authorize_exception(
                violation_id="viol-other",
                control_id=_T2_CONTROL,
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="OperatorAuthority",
                expires_at=_future_iso(48),
                scope="org:org-001",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )
        registry.record_resolution("viol-unrelated")  # resolving a different violation
        state = registry.get_escalation_state(_T2_CONTROL, "viol-other")
        assert state == ExceptionEscalationState.ELEVATED


# ---------------------------------------------------------------------------
# Success Criterion 6: auth required — endpoint handlers return 401 without session
# ---------------------------------------------------------------------------

class TestAuthRequired(unittest.TestCase):
    """Verify all three endpoints return 401 when _authenticate_session returns None."""

    def _make_handler_instance(self, method: str, path: str, body: bytes = b"{}"):
        """Build a Handler instance with mocked socket I/O."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "dashboard_server",
            PROJECT_ROOT / "dashboard" / "server.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        Handler = mod.Handler

        raw_request = (
            f"{method} {path} HTTP/1.1\r\n"
            f"Host: localhost\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"\r\n"
        ).encode() + body

        response_buf = io.BytesIO()

        class FakeSocket:
            def makefile(self, mode, bufsize=None):
                if "r" in mode:
                    return io.BufferedReader(io.BytesIO(raw_request))
                return response_buf

            def sendall(self, data):
                response_buf.write(data)

            def shutdown(self, *a):
                pass

            def close(self):
                pass

            def getsockname(self):
                return ("127.0.0.1", 7070)

            def getpeername(self):
                return ("127.0.0.1", 12345)

        handler = Handler.__new__(Handler)
        handler.server = MagicMock()
        handler.client_address = ("127.0.0.1", 12345)
        handler.connection = FakeSocket()
        handler.rfile = io.BytesIO(body)
        handler.wfile = response_buf
        handler._headers_buffer = []

        # Manually drive request parsing
        handler.raw_requestline = f"{method} {path} HTTP/1.1\r\n".encode()
        handler.request_version = "HTTP/1.1"
        handler.command = method
        handler.path = path
        handler.headers = MagicMock()
        handler.headers.get = lambda key, default="": {
            "Content-Length": str(len(body)),
            "Origin": "",
        }.get(key, default)

        # Capture send_response/send_header/end_headers calls
        sent_status = []
        sent_headers = {}
        written_body = io.BytesIO()

        def _send_response(code, message=None):
            sent_status.append(code)

        def _send_header(k, v):
            sent_headers[k] = v

        def _end_headers():
            pass

        handler.send_response = _send_response
        handler.send_header = _send_header
        handler.end_headers = _end_headers
        handler.wfile = written_body

        return handler, sent_status, written_body, mod

    def _run_post(self, path: str, body: dict):
        body_bytes = json.dumps(body).encode()
        handler, sent_status, wfile, mod = self._make_handler_instance("POST", path, body_bytes)
        # Patch _authenticate_session to return None (unauthenticated)
        with patch.object(type(handler), "_authenticate_session", return_value=None):
            with patch.object(type(handler), "_cors"):
                handler.do_POST()
        return sent_status, wfile

    def _run_get(self, path: str):
        handler, sent_status, wfile, mod = self._make_handler_instance("GET", path, b"")
        with patch.object(type(handler), "_authenticate_session", return_value=None):
            with patch.object(type(handler), "_cors"):
                handler.do_GET()
        return sent_status, wfile

    def test_authorize_requires_auth(self):
        sent_status, _ = self._run_post("/api/exceptions/authorize", {})
        assert 401 in sent_status, f"Expected 401, got {sent_status}"

    def test_active_requires_auth(self):
        sent_status, _ = self._run_get("/api/exceptions/active")
        assert 401 in sent_status, f"Expected 401, got {sent_status}"

    def test_resolve_requires_auth(self):
        sent_status, _ = self._run_post("/api/exceptions/resolve", {"violation_id": "v1"})
        assert 401 in sent_status, f"Expected 401, got {sent_status}"


# ---------------------------------------------------------------------------
# Success Criterion 7: exhausted escalation state raises ExceptionExhaustedError
# ---------------------------------------------------------------------------

class TestEscalationExhausted(unittest.TestCase):

    def test_exhausted_raises_on_further_authorize(self):
        registry = _make_registry()
        for i in range(5):
            registry.authorize_exception(
                violation_id="viol-exhaust",
                control_id=_T2_CONTROL,
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="OperatorAuthority",
                expires_at=_future_iso(48),
                scope="org:org-001",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )
        state = registry.get_escalation_state(_T2_CONTROL, "viol-exhaust")
        assert state == ExceptionEscalationState.EXHAUSTED

        with self.assertRaises(ExceptionExhaustedError):
            registry.authorize_exception(
                violation_id="viol-exhaust",
                control_id=_T2_CONTROL,
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="OperatorAuthority",
                expires_at=_future_iso(48),
                scope="org:org-001",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )


if __name__ == "__main__":
    unittest.main()
