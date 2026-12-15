"""
Tests for StripePushWorker -- WQ-UNI-3178 (Item 4e)
====================================================
Unit tests for background Stripe usage record push.

Tests cover:
  - stripe_usage_worker() records usage for non-zero events
  - stripe_usage_worker() skips when zero events
  - stripe_usage_worker() computes correct idempotency key
  - stripe_usage_worker() propagates errors for retry
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.billing.stripe_push_worker import stripe_usage_worker
from src.protocols.runtime.metering.metering_models import MeteringExport


@pytest.fixture
def mock_metering_service():
    """Return a MagicMock MeteringService."""
    service = MagicMock()
    export = MeteringExport.create(
        tenant_id="tenant-test",
        period_start="2026-05-01T00:00:00Z",
        period_end="2026-06-01T00:00:00Z",
        event_counts={"enforcement": 10, "admission": 5},
        region="EU",
        jurisdiction="EU",
    )
    service.get_export.return_value = export
    return service


@pytest.fixture
def mock_stripe_client():
    """Return a MagicMock StripeClient."""
    client = MagicMock()
    client.record_usage.return_value = None
    return client


@pytest.fixture
def mock_tier_mapper():
    """Return a MagicMock TierMapper."""
    mapper = MagicMock()
    mapper.total_events.return_value = 15
    return mapper


class TestStripeUsageWorker:
    """Tests for stripe_usage_worker()."""

    def test_records_usage_for_non_zero_events(
        self, mock_metering_service, mock_stripe_client, mock_tier_mapper
    ):
        """stripe_usage_worker() calls StripeClient.record_usage() for non-zero events."""
        result = stripe_usage_worker(
            metering_service=mock_metering_service,
            stripe_client=mock_stripe_client,
            tier_mapper=mock_tier_mapper,
            tenant_id="tenant-test",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
            subscription_item_id="si_abc123",
            pricing_tier="Growth",
        )

        assert result["status"] == "recorded"
        assert result["total_events"] == 15
        assert result["tenant_id"] == "tenant-test"

        # Verify Stripe was called with correct args
        mock_stripe_client.record_usage.assert_called_once_with(
            subscription_item_id="si_abc123",
            event_count=15,
            idempotency_key="usage_tenant-test_2026-05-01T00:00:00Z",
        )

    def test_skips_zero_events(self, mock_stripe_client, mock_tier_mapper):
        """stripe_usage_worker() skips Stripe push when total_events is 0."""
        service = MagicMock()
        export = MeteringExport.create(
            tenant_id="tenant-zero",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
            event_counts={},
            region="EU",
            jurisdiction="EU",
        )
        service.get_export.return_value = export
        mock_tier_mapper.total_events.return_value = 0

        result = stripe_usage_worker(
            metering_service=service,
            stripe_client=mock_stripe_client,
            tier_mapper=mock_tier_mapper,
            tenant_id="tenant-zero",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
            subscription_item_id="si_zero",
            pricing_tier="Starter",
        )

        assert result["status"] == "skipped"
        assert result["total_events"] == 0
        mock_stripe_client.record_usage.assert_not_called()

    def test_idempotency_key_format(self, mock_metering_service, mock_stripe_client, mock_tier_mapper):
        """stripe_usage_worker() uses correct idempotency key format."""
        result = stripe_usage_worker(
            metering_service=mock_metering_service,
            stripe_client=mock_stripe_client,
            tier_mapper=mock_tier_mapper,
            tenant_id="tenant-ikey",
            period_start="2026-06-01T00:00:00Z",
            period_end="2026-07-01T00:00:00Z",
            subscription_item_id="si_ikey",
            pricing_tier="Growth",
        )

        assert result["idempotency_key"] == "usage_tenant-ikey_2026-06-01T00:00:00Z"

    def test_propagates_stripe_error(self, mock_metering_service, mock_stripe_client, mock_tier_mapper):
        """stripe_usage_worker() propagates Stripe errors for JobQueue retry."""
        mock_stripe_client.record_usage.side_effect = RuntimeError("Stripe API error")

        with pytest.raises(RuntimeError, match="Stripe API error"):
            stripe_usage_worker(
                metering_service=mock_metering_service,
                stripe_client=mock_stripe_client,
                tier_mapper=mock_tier_mapper,
                tenant_id="tenant-err",
                period_start="2026-05-01T00:00:00Z",
                period_end="2026-06-01T00:00:00Z",
                subscription_item_id="si_err",
                pricing_tier="Growth",
            )

    def test_reads_export_from_metering_service(
        self, mock_metering_service, mock_stripe_client, mock_tier_mapper
    ):
        """stripe_usage_worker() reads MeteringExport from MeteringService.get_export()."""
        stripe_usage_worker(
            metering_service=mock_metering_service,
            stripe_client=mock_stripe_client,
            tier_mapper=mock_tier_mapper,
            tenant_id="tenant-read",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
            subscription_item_id="si_read",
            pricing_tier="Growth",
        )

        mock_metering_service.get_export.assert_called_once_with(
            tenant_id="tenant-read",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
        )

    def test_computes_total_via_tier_mapper(
        self, mock_metering_service, mock_stripe_client, mock_tier_mapper
    ):
        """stripe_usage_worker() computes total events via TierMapper.total_events()."""
        stripe_usage_worker(
            metering_service=mock_metering_service,
            stripe_client=mock_stripe_client,
            tier_mapper=mock_tier_mapper,
            tenant_id="tenant-total",
            period_start="2026-05-01T00:00:00Z",
            period_end="2026-06-01T00:00:00Z",
            subscription_item_id="si_total",
            pricing_tier="Growth",
        )

        export = mock_metering_service.get_export.return_value
        mock_tier_mapper.total_events.assert_called_once_with(export)
