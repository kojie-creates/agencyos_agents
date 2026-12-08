"""
Stripe Client — WQ-UNI-353
==========================
Thin wrapper around the Stripe SDK for OBEXGATE billing operations.

Hard lines:
  - Observer-tier tenants MUST NOT reach any method on this client.
    The caller (TierMapper or service layer) is responsible for the guard.
  - This client does not read from MeteringService.
  - This client does not enforce tier limits.
  - The Stripe API key is injected, never read from env inside this class.
"""

from __future__ import annotations

from typing import Any


class BillingError(RuntimeError):
    """Raised when a Stripe call fails and cannot be retried safely."""


def _load_stripe() -> Any:
    """Import stripe SDK or raise BillingError if unavailable."""
    try:
        import stripe  # type: ignore[import]
        return stripe
    except ImportError as exc:
        raise BillingError(
            "stripe SDK is not installed; install it with: pip install stripe"
        ) from exc


class StripeClient:
    """
    Thin wrapper around Stripe SDK for OBEXGATE billing operations.

    All Stripe SDK calls are delegated to `stripe_api` (the `stripe` module
    by default). Pass a mock object as `stripe_api` in tests.

    No business logic lives here — tier mapping, FTE caps, and metering
    aggregation are handled by callers.

    Constraints (hard lines):
      - Observer-tier tenants MUST NOT reach any method on this client.
        The caller (TierMapper or service layer) is responsible for the guard.
      - This client does not read from MeteringService — it receives
        pre-computed event_count integers from callers.
      - This client does not enforce tier limits.
    """

    def __init__(
        self,
        api_key: str,
        stripe_api: Any = None,
    ) -> None:
        """
        Parameters
        ----------
        api_key:
            Stripe secret key. Injected, never read from env inside this class.
        stripe_api:
            The stripe module (or a mock). Defaults to the real stripe module.
        """
        if stripe_api is None:
            stripe_api = _load_stripe()
        self._stripe = stripe_api
        self._stripe.api_key = api_key

    def create_subscription(
        self,
        tenant_id: str,
        stripe_customer_id: str,
        stripe_price_id: str,
    ) -> str:
        """
        Create a Stripe subscription for the tenant.

        Returns
        -------
        str
            The Stripe subscription ID (e.g. "sub_xxx").

        Raises
        ------
        BillingError
            On any Stripe SDK exception.
        """
        try:
            result = self._stripe.Subscription.create(
                customer=stripe_customer_id,
                items=[{"price": stripe_price_id}],
                metadata={"tenant_id": tenant_id},
            )
            return result.id
        except BillingError:
            raise
        except Exception as exc:
            raise BillingError(f"Stripe create_subscription failed: {exc}") from exc

    def record_usage(
        self,
        subscription_item_id: str,
        event_count: int,
        idempotency_key: str,
    ) -> None:
        """
        Report metered usage to Stripe for a billing period.

        Raises
        ------
        BillingError
            On any Stripe SDK exception.
        """
        try:
            self._stripe.SubscriptionItem.create_usage_record(
                subscription_item_id,
                quantity=event_count,
                idempotency_key=idempotency_key,
            )
        except BillingError:
            raise
        except Exception as exc:
            raise BillingError(f"Stripe record_usage failed: {exc}") from exc

    def get_invoice(
        self,
        stripe_customer_id: str,
    ) -> dict:
        """
        Retrieve the most recent invoice for the tenant's Stripe customer.

        Returns
        -------
        dict
            Raw Stripe Invoice object as a dict (caller interprets fields).

        Raises
        ------
        BillingError
            On any Stripe SDK exception or if no invoices exist.
        """
        try:
            invoices = self._stripe.Invoice.list(
                customer=stripe_customer_id,
                limit=1,
            )
            if not invoices.data:
                raise BillingError(
                    f"No invoices found for customer {stripe_customer_id!r}"
                )
            return invoices.data[0]
        except BillingError:
            raise
        except Exception as exc:
            raise BillingError(f"Stripe get_invoice failed: {exc}") from exc
