"""
StripePushWorker -- WQ-UNI-3178 (Item 6)
=========================================
Background worker for async Stripe usage record push.

Called by JobQueue at period-end. Reads persisted metering_counts,
computes total events via TierMapper, and pushes to Stripe via
StripeClient.record_usage() with idempotency key.

Design:
  - stripe_usage_worker() is the function registered with JobQueue.
  - It reads MeteringExport from the persisted metering_counts (not
    in-memory), so it survives process restart.
  - The idempotency_key ensures Stripe does not double-count on retry.
  - On failure, the JobQueue retries with exponential backoff.
  - On all retries exhausted, job status is set to FAILED and manual
    intervention is required.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.metering.metering_service import MeteringService
    from src.protocols.runtime.billing.tier_mapper import TierMapper
    from src.protocols.runtime.billing.stripe_client import StripeClient

logger = logging.getLogger(__name__)


def stripe_usage_worker(
    metering_service: MeteringService,
    stripe_client: StripeClient,
    tier_mapper: TierMapper,
    tenant_id: str,
    period_start: str,
    period_end: str,
    subscription_item_id: str,
    pricing_tier: str,
) -> dict:
    """
    Push metered usage for a tenant to Stripe.

    Designed to run as a JobQueue background job. Retries on failure
    via JobQueue's exponential backoff.

    Parameters
    ----------
    metering_service:
        MeteringService instance for reading persisted counts.
    stripe_client:
        StripeClient instance for Stripe API calls.
    tier_mapper:
        TierMapper instance for computing total events.
    tenant_id:
        Tenant identity.
    period_start:
        ISO8601 UTC, start of billing period.
    period_end:
        ISO8601 UTC, end of billing period.
    subscription_item_id:
        Stripe subscription item ID for usage recording.
    pricing_tier:
        The tenant's pricing tier (e.g. "Starter", "Growth").

    Returns
    -------
    dict
        Result with keys: tenant_id, status, total_events, idempotency_key.

    Raises
    ------
    Exception
        Propagated to JobQueue for retry logic.
    """
    idempotency_key = f"usage_{tenant_id}_{period_start}"

    # Step 1: Read MeteringExport from persisted counts
    export = metering_service.get_export(
        tenant_id=tenant_id,
        period_start=period_start,
        period_end=period_end,
    )

    # Step 2: Compute total events via TierMapper
    total_events = tier_mapper.total_events(export)

    # Step 3: Skip if zero events (avoid empty Stripe usage records)
    if total_events == 0:
        logger.info(
            "No usage events for tenant %s period %s-%s; skipping Stripe push",
            tenant_id,
            period_start,
            period_end,
        )
        return {
            "tenant_id": tenant_id,
            "status": "skipped",
            "total_events": 0,
            "idempotency_key": idempotency_key,
        }

    # Step 4: Push to Stripe with idempotency key
    stripe_client.record_usage(
        subscription_item_id=subscription_item_id,
        event_count=total_events,
        idempotency_key=idempotency_key,
    )

    logger.info(
        "Stripe usage recorded for tenant %s: %d events (idempotency=%s)",
        tenant_id,
        total_events,
        idempotency_key,
    )

    return {
        "tenant_id": tenant_id,
        "status": "recorded",
        "total_events": total_events,
        "idempotency_key": idempotency_key,
    }
