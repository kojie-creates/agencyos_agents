"""
Tier Mapper — WQ-UNI-353 (updated 2026-05-02)
==============================================
Maps OBEXGATE pricing tier names to SubscriptionLevel and Stripe artefacts.

5-tier USD pricing replaces previous 4-tier GBP/FTE structure.
See memory/project_obexgate_pricing_architecture.md for canonical pricing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.protocols.runtime.compliance.invariant.tier_enforcement import SubscriptionLevel
from src.protocols.runtime.billing.stripe_client import BillingError

if TYPE_CHECKING:
    from src.protocols.runtime.metering.metering_models import MeteringExport


# ---------------------------------------------------------------------------
# Pricing constants — 5-tier USD structure (2026-05-02)
# ---------------------------------------------------------------------------

VALID_TIERS = frozenset({
    "observer", "Starter", "Growth", "Mid-market", "Enterprise", "Regulated",
})

# System count caps per tier (governed AI/agent systems, not FTE)
SYSTEM_LIMITS: dict[str, int | None] = {
    "observer": 0,
    "Starter": 2,
    "Growth": 5,
    "Mid-market": 10,
    "Enterprise": 20,
    "Regulated": None,  # multi-domain, multi-region — no hard cap
}

_TIER_TO_SUBSCRIPTION_LEVEL: dict[str, SubscriptionLevel] = {
    "observer": SubscriptionLevel.FREE,
    "Starter": SubscriptionLevel.STARTER,
    "Growth": SubscriptionLevel.PROFESSIONAL,
    "Mid-market": SubscriptionLevel.ENTERPRISE,
    "Enterprise": SubscriptionLevel.ENTERPRISE,
    "Regulated": SubscriptionLevel.ENTERPRISE,
}


class TierMapper:
    """
    Maps OBEXGATE pricing tier names to SubscriptionLevel and Stripe artefacts.

    This class holds no mutable state — all methods are pure lookups or
    deterministic derivations. It does NOT call Stripe directly.

    5-tier USD pricing (Starter/Growth/Mid-market/Enterprise/Regulated).
    Observer tier is free and not billable.

    Design constraints:
      - Observer tier returns is_billable=False. Caller must not pass observer
        tenants to StripeClient.
      - Tier resolution is additive: each tier is a superset of the previous.
      - stripe_price_id() requires a price_id_map injected at construction;
        this class does not read environment variables.
    """

    def __init__(
        self,
        stripe_price_id_map: dict[str, str],
    ) -> None:
        """
        Parameters
        ----------
        stripe_price_id_map:
            Mapping of pricing_tier -> Stripe price ID.
            Example: {"Starter": "price_abc123", "Growth": "price_def456", ...}
            Observer must NOT appear in this map (observer is free).
        """
        self._price_id_map = stripe_price_id_map

    def _validate_tier(self, pricing_tier: str) -> None:
        if pricing_tier not in VALID_TIERS:
            raise ValueError(
                f"Unrecognised pricing tier: {pricing_tier!r}. "
                f"Valid tiers: {sorted(VALID_TIERS)}"
            )

    def resolve_tier(self, pricing_tier: str) -> SubscriptionLevel:
        """
        Map a pricing tier name to the runtime SubscriptionLevel.

        Returns
        -------
        SubscriptionLevel
            One of FREE / STARTER / PROFESSIONAL / ENTERPRISE.

        Raises
        ------
        ValueError
            If pricing_tier is not a recognised tier name.
        """
        self._validate_tier(pricing_tier)
        return _TIER_TO_SUBSCRIPTION_LEVEL[pricing_tier]

    def system_cap(self, pricing_tier: str) -> int | None:
        """
        Return the max system count for the given tier, or None if uncapped.

        Raises
        ------
        ValueError
            If pricing_tier is unrecognised.
        """
        self._validate_tier(pricing_tier)
        return SYSTEM_LIMITS[pricing_tier]

    def is_billable(self, pricing_tier: str) -> bool:
        """
        Return True if this tier requires a Stripe subscription.

        Observer returns False. All other tiers return True.

        Raises
        ------
        ValueError
            If pricing_tier is unrecognised.
        """
        self._validate_tier(pricing_tier)
        return pricing_tier != "observer"

    def stripe_price_id(self, pricing_tier: str) -> str:
        """
        Return the Stripe price ID for a billable tier.

        Raises
        ------
        ValueError
            If pricing_tier is observer (not billable) or unrecognised.
        KeyError
            If pricing_tier is billable but not present in stripe_price_id_map.
        """
        self._validate_tier(pricing_tier)
        if pricing_tier == "observer":
            raise ValueError("Observer tier is free — no Stripe price ID exists.")
        return self._price_id_map[pricing_tier]

    def total_events(self, metering_export: "MeteringExport") -> int:
        """
        Sum all event category counts from a MeteringExport.

        This is the single value passed to StripeClient.record_usage().

        Parameters
        ----------
        metering_export:
            A MeteringExport instance from MeteringService.get_export().

        Returns
        -------
        int
            Sum of all values in metering_export.event_counts.
        """
        return sum(metering_export.event_counts.values())
