"""
WQ-UNI-511 — Hook registry for billing events.

4 hook points: on_invoice_finalized, on_subscription_activated,
on_customer_churn, on_evf_fee_collected.

All hooks default to no-op. Registered in BillingOrchestrator.
"""

from __future__ import annotations

from typing import Any, Callable

# Hook type signatures
HookInvoice = Callable[["Any", str], None]           # (invoice, customer_id) → None
HookSubscription = Callable[["Any", str], None]       # (subscription, customer_id) → None
HookChurn = Callable[[str, str, int], None]            # (customer_id, churn_reason, billing_periods_active) → None
HookEvfFee = Callable[[str, float, str], None]         # (assessment_id, fee_amount, customer_id) → None


class BillingHooks:
    """Registry for billing event callbacks. All default no-op."""

    def __init__(self) -> None:
        self.on_invoice_finalized: HookInvoice = _noop_invoice
        self.on_subscription_activated: HookSubscription = _noop_subscription
        self.on_customer_churn: HookChurn = _noop_churn
        self.on_evf_fee_collected: HookEvfFee = _noop_evf_fee


def _noop_invoice(invoice: Any, customer_id: str) -> None:
    pass


def _noop_subscription(subscription: Any, customer_id: str) -> None:
    pass


def _noop_churn(customer_id: str, churn_reason: str, billing_periods_active: int) -> None:
    pass


def _noop_evf_fee(assessment_id: str, fee_amount: float, customer_id: str) -> None:
    pass
