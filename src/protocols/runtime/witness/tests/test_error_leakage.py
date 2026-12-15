"""Tests for error leakage hardening — WQ-SEC-002 Unit 4.

Verifies that client-facing error responses do NOT contain raw exception
messages (str(exc), provider exception detail, internal paths).
Server logs preserve full detail; client gets generic messages.
"""

from __future__ import annotations

from unittest.mock import patch, MagicMock
import json

from dashboard.server import Handler


class _FakeOrg:
    org_id = "test_org_001"
    stripe_customer_id = "cus_test123"
    plan_tier = MagicMock(value="growth")
    addons = []


def _make_handler(path, method="GET", headers=None, body=None):
    h = object.__new__(Handler)
    h.rfile = MagicMock()
    h.wfile = MagicMock()
    h.wfile.write = MagicMock()
    h.headers = MagicMock()
    h._headers_dict = {}
    h.headers.get = MagicMock(return_value="sk_test_valid")
    if headers:
        for k, v in headers.items():
            h.headers.get = MagicMock(return_value=v)
    h.path = path
    h.command = method
    h._code = None
    h._error_data = None
    h._json_data = None
    h.requestline = f"{method} {path} HTTP/1.1"
    h.request_version = "HTTP/1.1"
    h.server_version = "TestServer/1.0"
    h.sys_version = "Python/3.14"
    h._serve_error = lambda status, data: setattr(h, '_error_data', data) or None
    h._serve_json = lambda data: setattr(h, '_json_data', data) or None
    return h


class TestErrorLeakageHardening:
    """Stripe/billing errors do not leak provider exception messages."""

    def test_billing_subscription_leaks_no_provider_message(self):
        h = _make_handler("/api/billing/subscription")
        with patch("dashboard.server.get_org_by_api_key", return_value=_FakeOrg()):
            with patch("dashboard.server._log"):
                with patch("stripe.Subscription.list", side_effect=Exception("card_declined")):
                    h._handle_billing_subscription()

        assert h._error_data is not None
        assert "card_declined" not in str(h._error_data)
        assert "stripe_error" in h._error_data.get("error", "")
        assert len(h._error_data["message"]) < 80

    def test_billing_invoices_leaks_no_provider_message(self):
        h = _make_handler("/api/billing/invoices")
        with patch("dashboard.server.get_org_by_api_key", return_value=_FakeOrg()):
            with patch("dashboard.server._log"):
                with patch("stripe.Invoice.list", side_effect=Exception("rate_limit_exceeded")):
                    h._handle_billing_invoices()

        assert h._error_data is not None
        assert "rate_limit_exceeded" not in str(h._error_data)
        assert "stripe_error" in h._error_data.get("error", "")

    def test_billing_addon_leaks_no_provider_message(self):
        body_bytes = json.dumps({"addon_id": "shadow_ai_discovery"}).encode()
        h = _make_handler("/api/billing/addon", method="POST", body=body_bytes)

        def header_get(key, default=None):
            if key == "Content-Length":
                return str(len(body_bytes))
            return "sk_test_valid"

        h.headers.get = MagicMock(side_effect=header_get)
        h.rfile.read = MagicMock(return_value=body_bytes)

        with patch("dashboard.server.get_org_by_api_key", return_value=_FakeOrg()):
            with patch("dashboard.server._log"):
                with patch("stripe.InvoiceItem.create", side_effect=Exception("invalid_request")):
                    h._handle_billing_addon()

        assert h._error_data is not None
        assert "invalid_request" not in str(h._error_data)
        assert "stripe_error" in h._error_data.get("error", "")

    def test_billing_usage_leaks_no_internal_path(self):
        h = _make_handler("/api/billing/usage")
        with patch("dashboard.server.get_org_by_api_key", return_value=_FakeOrg()):
            with patch("dashboard.server._log"):
                with patch("monitor.usage.get_record", side_effect=Exception("/path/to/db.sqlite: permission denied")):
                    h._handle_billing_usage()

        assert h._error_data is not None
        assert "permission" not in str(h._error_data)
        assert "sqlite" not in str(h._error_data)
        assert "usage_error" in h._error_data.get("error", "")

    def test_generic_message_still_logged(self):
        h = _make_handler("/api/billing/subscription")
        with patch("dashboard.server.get_org_by_api_key", return_value=_FakeOrg()):
            with patch("dashboard.server._log") as mock_log:
                with patch("stripe.Subscription.list", side_effect=Exception("card_declined")):
                    h._handle_billing_subscription()

            assert mock_log.exception.called
            # _log.exception logs exc_info automatically — verify it was called
            assert mock_log.exception.call_args is not None
        assert "card_declined" not in str(h._error_data)


class TestStableErrorMessages:
    """Error messages are stable across reloads (no information leakage)."""

    def test_all_stripe_error_messages_identical(self):
        h = _make_handler("/api/billing/subscription")
        messages = []
        for err_msg in ["card_declined", "rate_limit_exceeded", "invalid_api_key", "expired_card"]:
            with patch("dashboard.server.get_org_by_api_key", return_value=_FakeOrg()):
                with patch("dashboard.server._log"):
                    with patch("stripe.Subscription.list", side_effect=Exception(err_msg)):
                        try:
                            h._handle_billing_subscription()
                        except Exception:
                            pass
            if h._error_data:
                messages.append(h._error_data["message"])

        assert len(set(messages)) == 1, f"Expected 1 unique message, got {len(set(messages))}: {messages}"

    def test_no_exception_type_in_response(self):
        h = _make_handler("/api/billing/usage")
        with patch("dashboard.server.get_org_by_api_key", return_value=_FakeOrg()):
            with patch("dashboard.server._log"):
                with patch("monitor.usage.get_record", side_effect=Exception("test")):
                    try:
                        h._handle_billing_usage()
                    except Exception:
                        pass

        if h._error_data:
            msg = str(h._error_data)
            assert "Exception" not in msg
            assert "Error" not in msg or "stripe_error" in h._error_data.get("error", "") or "usage_error" in h._error_data.get("error", "")