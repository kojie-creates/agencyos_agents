"""
WQ-SEC-001 Phase 1 — Stripe webhook plan-upgrade verification tests.

Run with: pytest tests/dashboard/test_wq_sec_001_stripe_webhook.py -v --no-cov

Tests WQ-SEC-001 P0: checkout.session.completed must not upgrade plan
from metadata alone. Verifies:
  (a) payment_status == "paid" check
  (b) stripe_customer_id binding check
  (c) valid upgrade proceeds
"""

import json
import pytest
import unittest.mock
from io import BytesIO


class TestCheckoutSessionCompletedHarden:
    """Unit tests for checkout.session.completed plan-upgrade guard logic."""

    def _call_webhook_handler(self, fake_event: dict, mock_org):
        """Call _handle_stripe_webhook with a fake event dict."""
        import dashboard.server as ds

        called_set_plan = []
        orig_set_plan = ds.set_plan

        def tracking_set_plan(org_id, tier):
            called_set_plan.append((org_id, tier))
            return orig_set_plan(org_id, tier)

        org_id_from_event = fake_event["data"]["object"].get("metadata", {}).get("org_id", "org_123")

        with unittest.mock.patch("dashboard.server.set_plan", tracking_set_plan):
            with unittest.mock.patch("dashboard.server.load_orgs", return_value={org_id_from_event: mock_org}):
                with unittest.mock.patch("dashboard.server._log"):
                    with unittest.mock.patch("dashboard.server._STRIPE_AVAILABLE", True):
                        import stripe
                        with unittest.mock.patch("stripe.Webhook.construct_event", return_value=fake_event):
                            class FakeHandler:
                                headers = {"Content-Length": str(len(json.dumps(fake_event)))}
                                rfile = BytesIO(json.dumps(fake_event).encode())
                                client_address = ("127.0.0.1", 12345)
                                path = "/api/stripe-webhook"

                                def _serve_error(self, code, data):
                                    pass

                                def send_response(self, code):
                                    pass

                                def send_header(self, k, v):
                                    pass

                                def end_headers(self):
                                    pass

                                def _cors(self):
                                    pass

                                def _write_access_log(self, code):
                                    pass

                                def _serve_json(self, data):
                                    pass

                            ds.Handler._handle_stripe_webhook(FakeHandler())

        return called_set_plan

    def test_unpaid_checkout_does_not_call_set_plan(self):
        """payment_status != 'paid' → early return → set_plan not called."""
        from dashboard.server import Handler

        mock_org = unittest.mock.MagicMock()
        mock_org.stripe_customer_id = "cus_legit"
        mock_org.plan_tier = unittest.mock.MagicMock(value="starter")

        fake_session = {
            "customer": "cus_legit",
            "payment_status": "unpaid",
            "metadata": {"org_id": "org_123", "target_tier": "enterprise"},
        }
        fake_event = {
            "type": "checkout.session.completed",
            "data": {"object": fake_session},
        }

        called = self._call_webhook_handler(fake_event, mock_org)

        assert called == [], f"set_plan was called for unpaid checkout: {called}"

    def test_customer_mismatch_rejects_upgrade(self):
        """Customer mismatch → no plan upgrade despite correct metadata."""
        import dashboard.server as ds

        mock_org = unittest.mock.MagicMock()
        mock_org.stripe_customer_id = "cus_legit"
        mock_org.plan_tier = unittest.mock.MagicMock(value="starter")

        fake_session = {
            "customer": "cus_attacker",
            "payment_status": "paid",
            "metadata": {"org_id": "org_123", "target_tier": "enterprise"},
        }
        fake_event = {
            "type": "checkout.session.completed",
            "data": {"object": fake_session},
        }

        called = self._call_webhook_handler(fake_event, mock_org)

        assert called == [], f"set_plan was called despite customer mismatch: {called}"

    def test_valid_checkout_calls_set_plan(self):
        """Legitimate paid checkout with matching customer → upgrade to target tier."""
        from monitor.schema import PlanTier

        mock_org = unittest.mock.MagicMock()
        mock_org.stripe_customer_id = "cus_legit_456"
        mock_org.plan_tier = unittest.mock.MagicMock(value="starter")

        fake_session = {
            "customer": "cus_legit_456",
            "payment_status": "paid",
            "metadata": {"org_id": "org_456", "target_tier": "pro"},
        }
        fake_event = {
            "type": "checkout.session.completed",
            "data": {"object": fake_session},
        }

        called = self._call_webhook_handler(fake_event, mock_org)

        assert called == [("org_456", PlanTier.PRO)], f"Expected PRO upgrade, got: {called}"

    def test_missing_org_id_metadata_does_not_crash(self):
        """Missing org_id or target_tier in metadata → handler returns early."""
        import dashboard.server as ds

        mock_org = unittest.mock.MagicMock()
        mock_org.stripe_customer_id = "cus_legit"
        mock_org.plan_tier = unittest.mock.MagicMock(value="starter")

        fake_session = {
            "customer": "cus_legit",
            "payment_status": "paid",
            "metadata": {},  # missing both org_id and target_tier
        }
        fake_event = {
            "type": "checkout.session.completed",
            "data": {"object": fake_session},
        }

        called = self._call_webhook_handler(fake_event, mock_org)

        assert called == [], f"set_plan was called with empty metadata: {called}"