"""
Tests — WQ-UNI-353 Stripe Billing Integration
==============================================
Full mock coverage for stripe_client.py and tier_mapper.py.
No live Stripe API calls are made in this suite.
"""

from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.billing.stripe_client import BillingError, StripeClient
from src.protocols.runtime.billing.tier_mapper import (
    SYSTEM_LIMITS,
    TierMapper,
)
from src.protocols.runtime.compliance.invariant.tier_enforcement import SubscriptionLevel
from src.protocols.runtime.metering.metering_models import MeteringExport


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_stripe_mock() -> MagicMock:
    """Return a fresh MagicMock representing the stripe module."""
    return MagicMock()


def make_client(stripe_mock: MagicMock | None = None) -> StripeClient:
    if stripe_mock is None:
        stripe_mock = make_stripe_mock()
    return StripeClient(api_key="sk_test_x", stripe_api=stripe_mock)


def make_mapper(extra_map: dict | None = None) -> TierMapper:
    price_map = {
        "Starter": "price_Starter",
        "Growth": "price_Growth",
        "Mid-market": "price_Mid_market",
        "Enterprise": "price_Enterprise",
        "Regulated": "price_Regulated",
    }
    if extra_map:
        price_map.update(extra_map)
    return TierMapper(stripe_price_id_map=price_map)


def make_export(event_counts: dict) -> MeteringExport:
    return MeteringExport.create(
        tenant_id="tenant-abc",
        period_start="2026-04-01T00:00:00Z",
        period_end="2026-04-30T23:59:59Z",
        event_counts=event_counts,
        region="eu-west-1",
        jurisdiction="UK",
    )


# ---------------------------------------------------------------------------
# StripeClient tests
# ---------------------------------------------------------------------------

class TestCreateSubscription:
    def test_create_subscription_success(self):
        stripe_mock = make_stripe_mock()
        stripe_mock.Subscription.create.return_value = MagicMock(id="sub_test123")
        client = make_client(stripe_mock)
        result = client.create_subscription(
            tenant_id="tenant-abc",
            stripe_customer_id="cus_abc",
            stripe_price_id="price_tier1",
        )
        assert result == "sub_test123"
        stripe_mock.Subscription.create.assert_called_once_with(
            customer="cus_abc",
            items=[{"price": "price_tier1"}],
            metadata={"tenant_id": "tenant-abc"},
        )

    def test_create_subscription_stripe_error(self):
        stripe_mock = make_stripe_mock()
        stripe_mock.Subscription.create.side_effect = RuntimeError("card declined")
        client = make_client(stripe_mock)
        with pytest.raises(BillingError, match="create_subscription"):
            client.create_subscription(
                tenant_id="tenant-abc",
                stripe_customer_id="cus_abc",
                stripe_price_id="price_tier1",
            )


class TestRecordUsage:
    def test_record_usage_success(self):
        stripe_mock = make_stripe_mock()
        client = make_client(stripe_mock)
        client.record_usage(
            subscription_item_id="si_abc",
            event_count=42,
            idempotency_key="tenant-abc:2026-04-01",
        )
        stripe_mock.SubscriptionItem.create_usage_record.assert_called_once_with(
            "si_abc",
            quantity=42,
            idempotency_key="tenant-abc:2026-04-01",
        )

    def test_record_usage_stripe_error(self):
        stripe_mock = make_stripe_mock()
        stripe_mock.SubscriptionItem.create_usage_record.side_effect = RuntimeError("network error")
        client = make_client(stripe_mock)
        with pytest.raises(BillingError, match="record_usage"):
            client.record_usage(
                subscription_item_id="si_abc",
                event_count=10,
                idempotency_key="tenant-abc:2026-04-01",
            )


class TestGetInvoice:
    def test_get_invoice_success(self):
        stripe_mock = make_stripe_mock()
        invoice_dict = {"id": "in_abc", "amount_due": 5000}
        stripe_mock.Invoice.list.return_value = MagicMock(data=[invoice_dict])
        client = make_client(stripe_mock)
        result = client.get_invoice(stripe_customer_id="cus_abc")
        assert result == invoice_dict
        stripe_mock.Invoice.list.assert_called_once_with(customer="cus_abc", limit=1)

    def test_get_invoice_empty_raises(self):
        stripe_mock = make_stripe_mock()
        stripe_mock.Invoice.list.return_value = MagicMock(data=[])
        client = make_client(stripe_mock)
        with pytest.raises(BillingError, match="No invoices found"):
            client.get_invoice(stripe_customer_id="cus_abc")

    def test_get_invoice_stripe_error(self):
        stripe_mock = make_stripe_mock()
        stripe_mock.Invoice.list.side_effect = RuntimeError("timeout")
        client = make_client(stripe_mock)
        with pytest.raises(BillingError, match="get_invoice"):
            client.get_invoice(stripe_customer_id="cus_abc")


class TestStripeImportUnavailable:
    def test_stripe_import_unavailable_raises_billing_error(self, monkeypatch):
        # Remove stripe from sys.modules and make import fail
        original = sys.modules.pop("stripe", None)
        # Install a broken finder that prevents import
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "stripe":
                raise ImportError("No module named 'stripe'")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        try:
            with pytest.raises(BillingError, match="stripe SDK is not installed"):
                StripeClient(api_key="sk_test_x")
        finally:
            if original is not None:
                sys.modules["stripe"] = original


# ---------------------------------------------------------------------------
# TierMapper tests
# ---------------------------------------------------------------------------

class TestTierMapperResolveTier:
    def test_tier_mapper_resolve_all_tiers(self):
        mapper = make_mapper()
        assert mapper.resolve_tier("observer") == SubscriptionLevel.FREE
        assert mapper.resolve_tier("Starter") == SubscriptionLevel.STARTER
        assert mapper.resolve_tier("Growth") == SubscriptionLevel.PROFESSIONAL
        assert mapper.resolve_tier("Mid-market") == SubscriptionLevel.ENTERPRISE
        assert mapper.resolve_tier("Enterprise") == SubscriptionLevel.ENTERPRISE
        assert mapper.resolve_tier("Regulated") == SubscriptionLevel.ENTERPRISE

    def test_tier_mapper_unrecognised_tier_raises(self):
        mapper = make_mapper()
        with pytest.raises(ValueError, match="Unrecognised pricing tier"):
            mapper.resolve_tier("premium_plus")


class TestTierMapperIsBillable:
    def test_tier_mapper_observer_not_billable(self):
        mapper = make_mapper()
        assert mapper.is_billable("observer") is False

    def test_tier_mapper_all_others_billable(self):
        mapper = make_mapper()
        for tier in ("Starter", "Growth", "Mid-market", "Enterprise", "Regulated"):
            assert mapper.is_billable(tier) is True

    def test_is_billable_unrecognised_tier_raises(self):
        mapper = make_mapper()
        with pytest.raises(ValueError):
            mapper.is_billable("unknown_tier")


class TestTierMapperCaps:
    def test_tier_mapper_system_caps(self):
        mapper = make_mapper()
        assert mapper.system_cap("observer") == SYSTEM_LIMITS["observer"]
        assert mapper.system_cap("Starter") == SYSTEM_LIMITS["Starter"]
        assert mapper.system_cap("Growth") == SYSTEM_LIMITS["Growth"]
        assert mapper.system_cap("Mid-market") == SYSTEM_LIMITS["Mid-market"]
        assert mapper.system_cap("Enterprise") == SYSTEM_LIMITS["Enterprise"]
        assert mapper.system_cap("Regulated") == SYSTEM_LIMITS["Regulated"]

    def test_system_cap_unrecognised_raises(self):
        mapper = make_mapper()
        with pytest.raises(ValueError):
            mapper.system_cap("bad_tier")


class TestTierMapperStripePriceId:
    def test_get_price_id_returns_correct_ids(self):
        mapper = make_mapper()
        assert mapper.stripe_price_id("Starter") == "price_Starter"
        assert mapper.stripe_price_id("Growth") == "price_Growth"
        assert mapper.stripe_price_id("Mid-market") == "price_Mid_market"
        assert mapper.stripe_price_id("Enterprise") == "price_Enterprise"
        assert mapper.stripe_price_id("Regulated") == "price_Regulated"

    def test_tier_mapper_stripe_price_id_observer_raises(self):
        mapper = make_mapper()
        with pytest.raises(ValueError, match="Observer tier is free"):
            mapper.stripe_price_id("observer")

    def test_tier_mapper_stripe_price_id_missing_raises(self):
        # Mapper with empty price map — billable tier missing from map
        mapper = TierMapper(stripe_price_id_map={})
        with pytest.raises(KeyError):
            mapper.stripe_price_id("Starter")

    def test_stripe_price_id_unrecognised_raises(self):
        mapper = make_mapper()
        with pytest.raises(ValueError):
            mapper.stripe_price_id("not_a_tier")


class TestTotalEvents:
    def test_total_events_sums_all_categories(self):
        export = make_export({
            "admission": 10,
            "enforcement": 5,
            "violation": 3,
            "verification": 7,
            "egress": 2,
        })
        mapper = make_mapper()
        assert mapper.total_events(export) == 27

    def test_total_events_empty_export(self):
        # MeteringExport.create with empty dict — total_events field will be 0
        export = MeteringExport(
            tenant_id="tenant-abc",
            period_start="2026-04-01T00:00:00Z",
            period_end="2026-04-30T23:59:59Z",
            export_timestamp="2026-04-30T23:59:59Z",
            event_counts={},
            total_events=0,
            region="eu-west-1",
            jurisdiction="UK",
        )
        mapper = make_mapper()
        assert mapper.total_events(export) == 0
