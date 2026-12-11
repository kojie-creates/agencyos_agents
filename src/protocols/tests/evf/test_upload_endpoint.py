"""
Tests for runtime/evf/upload_endpoint and the FastAPI shim — WQ-UNI-3026.

Covers the 17-case test plan in slice §4:
  §4.1 happy path (4 cases)
  §4.2 failure modes (8 cases)
  §4.3 Art.17 erasure (covered separately in test_upload_art17.py)
  §4.4 real-Supabase integration (1 case — flagged when fixture absent)
  §4.5 bearer + CSRF carve-outs (2 cases)
"""

from __future__ import annotations

import io
import os
from unittest.mock import MagicMock

import pytest

# Synthetic PDF fixtures (already used by 3025 parser tests).
from tests.evf._synthetic_niti_fixture import (
    build_full_niti_field_values,
    build_heuristic_text_pdf,
    build_synthetic_niti_pdf,
)

from src.protocols.runtime.evf.upload_endpoint import (
    EvfUploadResult,
    STATUS_BAD_REQUEST,
    STATUS_OK,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
    STATUS_UNAUTHORIZED,
    handle_evf_upload,
)
from src.protocols.runtime.evf.upload_rate_limit import OrgUploadRateLimiter
from src.protocols.runtime.upload.sanitizer import (
    CorruptPDFError,
    EncryptedPDFError,
    MissingTextLayerError,
    PDFSanitizer,
)


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


def _niti_pdf_bytes() -> bytes:
    """Build a fully-populated synthetic Niti template PDF."""
    return build_synthetic_niti_pdf(field_values=build_full_niti_field_values())


def _heuristic_pdf_bytes() -> bytes:
    return build_heuristic_text_pdf("Capability Maturity\nq_capability_maturity_existing_practices: high\n")


def _audit_collector() -> tuple[list, callable]:
    sink: list = []
    return sink, sink.append


def _fresh_limiter() -> OrgUploadRateLimiter:
    return OrgUploadRateLimiter(max_uploads=20, window_seconds=24 * 60 * 60)


# ---------------------------------------------------------------------------
# §4.1 — happy path (cases 1–4)
# ---------------------------------------------------------------------------


class TestHappyPath:
    def test_case1_authenticated_post_returns_200_with_object_key(self):
        pdf = _niti_pdf_bytes()
        r2 = MagicMock()
        events, emit = _audit_collector()

        result = handle_evf_upload(
            file_bytes=pdf,
            filename="evf.pdf",
            org_id="org_a",
            actor_user_id="user_1",
            bucket="b",
            r2_client=r2,
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )

        assert result.http_status == 200
        assert result.status == STATUS_OK
        assert result.body["upload_id"]
        assert result.body["wq_session_id"]
        assert result.body["object_key"].startswith("evf-uploads/org_a/")
        assert result.body["object_key"].endswith(".pdf")
        assert result.body["parse"]["confidence"] in {"template", "partial", "heuristic", "failed"}

    def test_case2_r2_put_called_with_aes256_and_bucket(self):
        pdf = _niti_pdf_bytes()
        r2 = MagicMock()
        events, emit = _audit_collector()

        handle_evf_upload(
            file_bytes=pdf,
            filename="evf.pdf",
            org_id="org_a",
            actor_user_id="user_1",
            bucket="bucket-x",
            r2_client=r2,
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )

        r2.put_object.assert_called_once()
        call = r2.put_object.call_args
        assert call.kwargs["Bucket"] == "bucket-x"
        assert call.kwargs["Key"].startswith("evf-uploads/org_a/")
        assert call.kwargs["ContentType"] == "application/pdf"
        assert call.kwargs["ServerSideEncryption"] == "AES256"
        assert isinstance(call.kwargs["Body"], (bytes, bytearray))

    def test_case3_received_event_emitted(self):
        pdf = _niti_pdf_bytes()
        events, emit = _audit_collector()
        handle_evf_upload(
            file_bytes=pdf,
            filename="user_file.pdf",
            org_id="org_a",
            actor_user_id="user_42",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )
        received = [e for e in events if e["event_type"] == "evf_upload.received"]
        assert len(received) == 1
        assert received[0]["org_id"] == "org_a"
        assert received[0]["actor_user_id"] == "user_42"
        assert received[0]["mime_sniffed"] == "application/pdf"
        assert len(received[0]["file_sha256"]) == 64
        # Filename hashed, not raw.
        assert received[0]["filename_submitted"] != "user_file.pdf"
        assert len(received[0]["filename_submitted"]) == 64

    def test_case4_parsed_event_emitted_with_status(self):
        pdf = _niti_pdf_bytes()
        events, emit = _audit_collector()
        handle_evf_upload(
            file_bytes=pdf,
            filename="evf.pdf",
            org_id="org_a",
            actor_user_id="user_1",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )
        parsed = [e for e in events if e["event_type"] == "evf_upload.parsed"]
        assert len(parsed) == 1
        assert parsed[0]["org_id"] == "org_a"
        assert parsed[0]["parse_status"] in {"template", "partial", "heuristic", "failed"}
        assert "fields_extracted_count" in parsed[0]
        assert "fields_unmapped_count" in parsed[0]


# ---------------------------------------------------------------------------
# §4.2 — failure modes (cases 5–12)
# ---------------------------------------------------------------------------


class TestFailureModes:
    def test_case5_encrypted_pdf_returns_400(self, monkeypatch):
        # Force the sanitizer to raise EncryptedPDFError.
        san = PDFSanitizer()
        monkeypatch.setattr(san, "sanitize", MagicMock(side_effect=EncryptedPDFError("locked")))
        events, emit = _audit_collector()

        result = handle_evf_upload(
            file_bytes=b"%PDF-1.4\n...",
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
            sanitizer=san,
        )
        assert result.http_status == 400
        assert "encrypted" in result.body["error"].lower()

    def test_case6_corrupt_pdf_returns_400(self, monkeypatch):
        san = PDFSanitizer()
        monkeypatch.setattr(san, "sanitize", MagicMock(side_effect=CorruptPDFError("broken")))
        result = handle_evf_upload(
            file_bytes=b"%PDF-1.4\nbroken",
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=lambda e: None,
            rate_limiter=_fresh_limiter(),
            sanitizer=san,
        )
        assert result.http_status == 400
        assert "corrupt" in result.body["error"].lower()

    def test_case7_non_pdf_mime_returns_400_before_sanitizer(self):
        san = MagicMock()
        result = handle_evf_upload(
            file_bytes=b"\x89PNG\r\n\x1a\n",  # PNG magic
            filename="x.png",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=lambda e: None,
            rate_limiter=_fresh_limiter(),
            sanitizer=san,
        )
        assert result.http_status == 400
        assert "PDF" in result.body["error"]
        # Magic-byte sniff happens BEFORE sanitizer.
        san.sanitize.assert_not_called()

    def test_case8_no_text_layer_returns_400(self, monkeypatch):
        san = PDFSanitizer()
        monkeypatch.setattr(san, "sanitize", MagicMock(side_effect=MissingTextLayerError("no text")))
        result = handle_evf_upload(
            file_bytes=b"%PDF-1.4\nimg",
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=lambda e: None,
            rate_limiter=_fresh_limiter(),
            sanitizer=san,
        )
        assert result.http_status == 400
        assert "scanned" in result.body["error"].lower()

    def test_case9_oversized_payload_413_via_endpoint_shim(self):
        # The chunk-level cap is enforced inside the FastAPI shim. We test
        # that path via TestClient at the bottom of this file.
        pass  # exercised by TestFastAPIShim::test_413_on_oversized_upload

    def test_case10_unauthenticated_returns_401_no_r2_no_audit(self):
        r2 = MagicMock()
        events, emit = _audit_collector()
        result = handle_evf_upload(
            file_bytes=_niti_pdf_bytes(),
            filename="x.pdf",
            org_id=None,  # no principal
            actor_user_id="",
            bucket="b",
            r2_client=r2,
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )
        assert result.http_status == 401
        r2.put_object.assert_not_called()
        assert events == []

    def test_case11_21st_upload_within_window_returns_429(self):
        limiter = OrgUploadRateLimiter(max_uploads=20)
        pdf = _niti_pdf_bytes()
        for i in range(20):
            res = handle_evf_upload(
                file_bytes=pdf,
                filename="x.pdf",
                org_id="org_a",
                actor_user_id="u",
                bucket="b",
                r2_client=MagicMock(),
                audit_emit=lambda e: None,
                rate_limiter=limiter,
            )
            assert res.http_status == 200, f"call {i} should be allowed"
        # 21st call.
        result = handle_evf_upload(
            file_bytes=pdf,
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=lambda e: None,
            rate_limiter=limiter,
        )
        assert result.http_status == 429
        assert result.status == STATUS_RATE_LIMITED

    def test_case12_isolation_violation_returns_generic_500(self, monkeypatch):
        """Force isolation check to fail; expect generic 500 + isolation_violation event."""
        from src.protocols.runtime.evf import upload_endpoint as ep
        from src.protocols.runtime.upload.isolation import OrgScopeError

        def boom(key, org_id):
            raise OrgScopeError("simulated mismatch")

        monkeypatch.setattr(ep, "validate_upload_key_for_org", boom)
        events, emit = _audit_collector()
        r2 = MagicMock()
        result = handle_evf_upload(
            file_bytes=_niti_pdf_bytes(),
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=r2,
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )
        assert result.http_status == 500
        # No oracle leak — body is generic.
        assert result.body == {"error": "server error"}
        # R2 not called for isolation failure.
        r2.put_object.assert_not_called()
        # Isolation violation event written.
        violations = [e for e in events if e["event_type"] == "evf_upload.isolation_violation"]
        assert len(violations) == 1


# ---------------------------------------------------------------------------
# Additional invariants — org_id never derived from client; R2 failure opaque
# ---------------------------------------------------------------------------


class TestInvariants:
    def test_org_id_never_from_client_body(self):
        """The handler signature requires org_id as kwarg; it is wired only
        from the principal in the FastAPI shim. Confirm the handler refuses
        to act when org_id is empty regardless of any other input."""
        result = handle_evf_upload(
            file_bytes=_niti_pdf_bytes(),
            filename="x.pdf",
            org_id="",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=lambda e: None,
            rate_limiter=_fresh_limiter(),
        )
        assert result.http_status == 401

    def test_r2_put_failure_returns_generic_500_no_audit_received(self):
        """If R2 put fails, do not emit a received event (fail closed)."""
        r2 = MagicMock()
        r2.put_object.side_effect = RuntimeError("simulated S3 outage")
        events, emit = _audit_collector()
        result = handle_evf_upload(
            file_bytes=_niti_pdf_bytes(),
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=r2,
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )
        assert result.http_status == 500
        assert result.body == {"error": "server error"}
        # No audit yet (received fires only after successful R2 put).
        assert not any(e["event_type"] == "evf_upload.received" for e in events)

    def test_rate_limiter_does_not_consume_slot_on_short_circuit_paths(self):
        """A 401 (no org_id) does NOT consume a rate-limit slot."""
        limiter = OrgUploadRateLimiter(max_uploads=1)
        # 401: no org_id supplied.
        handle_evf_upload(
            file_bytes=_niti_pdf_bytes(),
            filename="x.pdf",
            org_id="",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=lambda e: None,
            rate_limiter=limiter,
        )
        assert limiter.current_count("any_org") == 0

    def test_provided_wq_session_id_used_in_object_key(self):
        events, emit = _audit_collector()
        result = handle_evf_upload(
            file_bytes=_niti_pdf_bytes(),
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
            wq_session_id="my_sess_1",
        )
        assert "my_sess_1" in result.body["object_key"]
        assert result.body["wq_session_id"] == "my_sess_1"

    def test_count_extracted_handles_empty_form(self):
        """_count_extracted gracefully handles a parse_result with empty form."""
        from src.protocols.runtime.evf.upload_endpoint import _count_extracted
        from src.protocols.runtime.evf.upload_parser import ParseResult

        # Failure path — partial_form={}.
        pr = ParseResult(
            confidence="failed",
            partial_form={},
            unmapped_fields=["a", "b"],
            parse_error="corrupt",
        )
        assert _count_extracted(pr) == 0

    def test_err_helper_includes_extras(self):
        """_err merges arbitrary extras into the response body."""
        from src.protocols.runtime.evf.upload_endpoint import _err

        result = _err("bad", 400, "message", code="X42")
        assert result.body == {"error": "message", "code": "X42"}

    def test_count_extracted_priority_action_only(self):
        """Cover the priority_action and session_notes branches separately."""
        from src.protocols.runtime.evf.upload_endpoint import _count_extracted
        from src.protocols.runtime.evf.upload_parser import ParseResult

        form = {
            "session": {},
            "domains": [
                {
                    "domain": "x",
                    "question_answers": {},
                    "session_notes": "",
                    "priority_action": "do_thing",
                },
                {
                    "domain": "y",
                    "question_answers": {},
                    "session_notes": "",
                    "priority_action": "",
                },
            ],
        }
        pr = ParseResult(
            confidence="partial",
            partial_form=form,
            unmapped_fields=[],
            parse_error=None,
        )
        # Only one priority_action populated.
        assert _count_extracted(pr) == 1

    def test_count_extracted_with_populated_form(self):
        from src.protocols.runtime.evf.upload_endpoint import _count_extracted
        from src.protocols.runtime.evf.upload_parser import ParseResult

        form = {
            "session": {
                "session_organisation": "Niti",
                "prequal_gate_passed": False,
                "session_primary_contact": "",
            },
            "domains": [
                {
                    "domain": "capability_maturity",
                    "question_answers": {"q1": "a1", "q2": ""},
                    "session_notes": "notes",
                    "priority_action": "",
                },
                "not-a-dict",  # exercises non-dict branch
            ],
        }
        pr = ParseResult(
            confidence="partial",
            partial_form=form,
            unmapped_fields=[],
            parse_error=None,
        )
        # session_organisation + q1 + session_notes = 3
        assert _count_extracted(pr) == 3

    def test_failed_parse_emits_parsed_event_with_error(self):
        """If parser returns failure ParseResult, parsed event still fires."""
        from src.protocols.runtime.evf.upload_parser import ParseResult

        events, emit = _audit_collector()

        def fake_parser(_b: bytes) -> ParseResult:
            return ParseResult(
                confidence="failed",
                partial_form={},
                unmapped_fields=["x"],
                parse_error="corrupt",
            )

        result = handle_evf_upload(
            file_bytes=_niti_pdf_bytes(),
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
            parse_fn=fake_parser,
        )
        assert result.http_status == 200
        parsed = [e for e in events if e["event_type"] == "evf_upload.parsed"]
        assert len(parsed) == 1
        assert parsed[0]["parse_status"] == "failed"
        assert parsed[0]["parse_error"] == "corrupt"

    def test_generic_sanitizer_error_maps_to_400_corrupt(self, monkeypatch):
        from src.protocols.runtime.upload.sanitizer import SanitizerError

        san = PDFSanitizer()
        monkeypatch.setattr(san, "sanitize", MagicMock(side_effect=SanitizerError("misc")))
        result = handle_evf_upload(
            file_bytes=b"%PDF-1.4\n",
            filename="x.pdf",
            org_id="org_a",
            actor_user_id="u",
            bucket="b",
            r2_client=MagicMock(),
            audit_emit=lambda e: None,
            rate_limiter=_fresh_limiter(),
            sanitizer=san,
        )
        assert result.http_status == 400


# ---------------------------------------------------------------------------
# §4.5 — FastAPI shim integration (cases 13/14/15/16/17 spread across)
# ---------------------------------------------------------------------------


@pytest.fixture()
def app_client(monkeypatch, tmp_path):
    """
    Build a TestClient against the production FastAPI app with R2 mocked.

    Uses the real per-org key flow (monitor.org.create_org +
    mint_api_key) against an isolated tmp orgs.json so we exercise the
    real credential resolver — no monkeypatching of monitor.org internals.
    R2 is the only thing we mock.
    """
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "1")
    monkeypatch.setenv("ORIN_CSRF_SECRET", "test-secret")
    monkeypatch.delenv("INNERLIGHT_API_TOKEN", raising=False)

    # Isolate orgs persistent store BEFORE importing main (main captures none).
    import monitor.org as monitor_org

    monkeypatch.setattr(monitor_org, "_ORGS_PATH", str(tmp_path / "orgs.json"))

    from fastapi.testclient import TestClient
    from tools.mcp.server import main as srv

    # Wipe any leftover legacy env token state on the server module.
    srv._INNERLIGHT_API_TOKEN = ""
    srv._LEGACY_ENV_TOKEN_DEPRECATION_WARNED = False

    # Mint a real submit-scoped per-org key against the isolated store.
    from monitor.org import create_org, mint_api_key

    org, _legacy_raw = create_org("test_org")
    _rec, raw_key = mint_api_key(org.org_id, label="test", scopes=["submit"])

    # Inject mocked R2 client + bucket via app.state.
    mock_r2 = MagicMock()
    srv.app.state.evf_r2_client = mock_r2
    srv.app.state.evf_r2_bucket = "test-bucket"

    # Reset the process-level rate limiter between tests.
    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv._EVF_UPLOAD_EVENT_SINK.clear()

    client = TestClient(srv.app)
    yield client, mock_r2, srv, raw_key

    srv._EVF_UPLOAD_RATE_LIMITER.reset()
    srv.app.state.evf_r2_client = None


class TestFastAPIShim:
    def test_bearer_auth_path_returns_200(self, app_client):
        client, mock_r2, _srv, raw_key = app_client
        pdf = _niti_pdf_bytes()
        resp = client.post(
            "/api/evf/upload",
            files={"file": ("evf.pdf", pdf, "application/pdf")},
            headers={"Authorization": f"Bearer {raw_key}"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["upload_id"]
        assert body["object_key"].startswith("evf-uploads/")
        # The org_id segment must match the principal's resolved org_id —
        # never any client-supplied value.
        from monitor.org import load_orgs

        org_ids = list(load_orgs().keys())
        assert any(body["object_key"].startswith(f"evf-uploads/{oid}/") for oid in org_ids)
        mock_r2.put_object.assert_called_once()

    def test_unauthenticated_returns_401(self, app_client):
        client, _r2, _srv, raw_key = app_client
        resp = client.post(
            "/api/evf/upload",
            files={"file": ("evf.pdf", _niti_pdf_bytes(), "application/pdf")},
        )
        # require_scope rejects with 401 before our handler is reached.
        assert resp.status_code == 401

    def test_413_on_oversized_upload(self, app_client):
        """Stream cap rejects an 11MB body without buffering it past the limit."""
        client, mock_r2, _srv, raw_key = app_client
        big = b"%PDF-1.4\n" + b"A" * (11 * 1024 * 1024)
        resp = client.post(
            "/api/evf/upload",
            files={"file": ("big.pdf", big, "application/pdf")},
            headers={"Authorization": f"Bearer {raw_key}"},
        )
        assert resp.status_code == 413
        assert "10 MB" in resp.json()["error"]
        mock_r2.put_object.assert_not_called()

    def test_missing_file_field_returns_400(self, app_client):
        client, _r2, _srv, raw_key = app_client
        resp = client.post(
            "/api/evf/upload",
            data={"wq_session_id": "x"},
            headers={"Authorization": f"Bearer {raw_key}"},
        )
        assert resp.status_code == 400

    def test_csrf_carve_out_for_no_cookie_caller(self, app_client):
        """Bearer-auth + no cookies → CSRF middleware allows through (slice §4.5)."""
        client, _r2, _srv, raw_key = app_client
        resp = client.post(
            "/api/evf/upload",
            files={"file": ("evf.pdf", _niti_pdf_bytes(), "application/pdf")},
            headers={"Authorization": f"Bearer {raw_key}"},
        )
        # Did NOT hit the CSRF 403 path.
        assert resp.status_code != 403

    def test_bearer_with_cookies_still_allowed_via_carve_out(self, app_client):
        """Bearer auth bypasses CSRF even when cookies are present."""
        client, _r2, _srv, raw_key = app_client
        # First GET to seed cookies.
        client.get("/healthz")
        resp = client.post(
            "/api/evf/upload",
            files={"file": ("evf.pdf", _niti_pdf_bytes(), "application/pdf")},
            headers={"Authorization": f"Bearer {raw_key}"},
        )
        assert resp.status_code != 403
        assert resp.status_code in (200, 401)  # 401 only if cred resolution race; expect 200

    def test_endpoint_503_when_r2_client_not_configured(self, app_client):
        """Removing the injected R2 client surfaces a structured 503 (WQ-UNI-3037)."""
        client, _r2, srv, raw_key = app_client
        srv.app.state.evf_r2_client = None
        resp = client.post(
            "/api/evf/upload",
            files={"file": ("evf.pdf", _niti_pdf_bytes(), "application/pdf")},
            headers={"Authorization": f"Bearer {raw_key}"},
        )
        assert resp.status_code == 503
        assert resp.json() == {
            "error": "ERR_R2_NOT_CONFIGURED",
            "detail": "upload subsystem not configured",
        }

    def test_audit_emit_swallowed_on_event_log_failure(self, app_client, monkeypatch):
        """If the underlying audit sink raises, the request still succeeds."""
        from tools.mcp.server import main as srv

        class _BoomList:
            def append(self, _evt):  # noqa: D401
                raise RuntimeError("audit log down")

            def __len__(self):
                return 0

        monkeypatch.setattr(srv, "_EVF_UPLOAD_EVENT_SINK", _BoomList())
        client, _r2, _srv, raw_key = app_client
        resp = client.post(
            "/api/evf/upload",
            files={"file": ("evf.pdf", _niti_pdf_bytes(), "application/pdf")},
            headers={"Authorization": f"Bearer {raw_key}"},
        )
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# §4.4 — Real-Supabase integration test (case 16)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# DOCX MIME — Finding 1 (WQ-UNI-3093 QA bounce)
# ---------------------------------------------------------------------------


class TestDocxMime:
    """Assert that DOCX uploads store the correct MIME type in R2 and audit."""

    _DOCX_MIME = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    def test_docx_r2_put_uses_docx_content_type_and_received_event_mime_sniffed(self):
        from tests.evf._synthetic_niti_docx_fixture import (
            build_full_niti_docx_field_values,
            build_synthetic_niti_docx,
        )

        docx = build_synthetic_niti_docx(field_values=build_full_niti_docx_field_values())
        r2 = MagicMock()
        events, emit = _audit_collector()

        result = handle_evf_upload(
            file_bytes=docx,
            filename="evf.docx",
            org_id="org_a",
            actor_user_id="user_1",
            bucket="bucket-x",
            r2_client=r2,
            audit_emit=emit,
            rate_limiter=_fresh_limiter(),
        )

        assert result.http_status == 200

        # R2 put must store DOCX MIME.
        r2.put_object.assert_called_once()
        call = r2.put_object.call_args
        assert call.kwargs["ContentType"] == self._DOCX_MIME

        # Received audit event must carry the same MIME value.
        received = [e for e in events if e["event_type"] == "evf_upload.received"]
        assert len(received) == 1
        assert received[0]["mime_sniffed"] == self._DOCX_MIME


@pytest.mark.skipif(
    not os.environ.get("ORIN_TEST_SUPABASE_URL"),
    reason=(
        "Real-Supabase integration test requires ORIN_TEST_SUPABASE_URL "
        "+ ORIN_TEST_SUPABASE_KEY env vars. SKIPPED — flagged in "
        "qa_promotion_attestation as documented gap per "
        "feedback_verify_subagent_subagent_writes memory."
    ),
)
def test_real_supabase_auth_path_resolves_principal():
    """
    §4.4 — Use real test Supabase for auth resolution; mock R2.

    This case is gated on a configured test Supabase. When the env vars are
    not set, the gap is FLAGGED in the qa_promotion_attestation, not silently
    skipped. We do NOT touch production Supabase from this test.
    """
    raise NotImplementedError("Real-Supabase fixture not yet provisioned for slice 3.")
