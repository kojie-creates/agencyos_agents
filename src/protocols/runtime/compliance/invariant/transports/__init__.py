"""
Alert Delivery Transport Adapter Registry — WQ-UNI-201
========================================================
Governed artifact — do not modify without architectural review.

Authority: context/governance/alert_delivery_transport_contract.md §2.4

This sub-package holds the three reference adapter implementations
referenced by alert_delivery_transport.py. Per contract §1.1:

    "Concrete adapters are NOT governance-plane code. They live under a
     sibling path — `runtime/compliance/invariant/transports/` — as
     additive modules. The interface is governance; the adapters are
     plumbing."

Public surface:
  _ADAPTER_FACTORIES — the adapter_kind -> factory mapping used by the
                       transport registry loader to build
                       AlertDeliveryTransport instances.
  get_adapter_factory(adapter_kind) — lookup helper that raises
                       UnknownAdapterKind on miss (§1.6).

Hard lines:
  * Factories MUST NOT read secrets from environment variables directly
    (contract §2.4). They receive already-resolved credentials from the
    WQ-UNI-192 resolver via the TransportConfig object.
  * Unknown adapter_kind fails-closed (contract §1.6).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Dict

from src.protocols.runtime.compliance.invariant.transports.opsgenie import OpsgenieAdapter
from src.protocols.runtime.compliance.invariant.transports.pagerduty import PagerDutyAdapter
from src.protocols.runtime.compliance.invariant.transports.webhook import WebhookAdapter

# WQ-UNI-223: ReportDeliveryTransport is an alias of AlertDeliveryTransport
# for the reports use case. The same transport adapters are used for both
# alerts and triggered reports, differentiated by report_kind in the request.
# Resolved lazily here to avoid the circular import that would occur if we
# imported report_delivery_transport at module scope (that module imports
# alert_delivery_transport via transports/__init__).

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
        AlertDeliveryTransport,
        TransportConfig,
    )


def __getattr__(name: str):
    if name == "ReportDeliveryTransport":
        # Lazy resolution to break the circular import chain:
        # alert_delivery_transport imports from this module,
        # which previously imported from report_delivery_transport,
        # which imported from alert_delivery_transport.
        from src.protocols.runtime.compliance.invariant.report_delivery_transport import (
            ReportDeliveryTransport,
        )
        return ReportDeliveryTransport
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class UnknownAdapterKind(ValueError):
    """
    Raised when the registry loader encounters an adapter_kind not present
    in the factory map (contract §1.6).
    """


# Adapter-kind -> factory mapping (contract §2.4).
# Callable[[TransportConfig], AlertDeliveryTransport]
_ADAPTER_FACTORIES: Dict[str, Callable[["TransportConfig"], "AlertDeliveryTransport"]] = {
    "webhook": WebhookAdapter.build,
    "pagerduty": PagerDutyAdapter.build,
    "opsgenie": OpsgenieAdapter.build,
}


def get_adapter_factory(
    adapter_kind: str,
) -> Callable[["TransportConfig"], "AlertDeliveryTransport"]:
    """
    Look up the factory for `adapter_kind`. Raises UnknownAdapterKind if
    the kind is not registered (contract §1.6).
    """
    if not isinstance(adapter_kind, str) or not adapter_kind.strip():
        raise UnknownAdapterKind(
            f"adapter_kind must be a non-empty string; got {adapter_kind!r}"
        )
    try:
        return _ADAPTER_FACTORIES[adapter_kind]
    except KeyError as exc:
        raise UnknownAdapterKind(
            f"Unknown adapter_kind {adapter_kind!r}. Supported: "
            f"{sorted(_ADAPTER_FACTORIES)!r}. Per "
            f"alert_delivery_transport_contract.md §1.6, unknown "
            f"adapter_kind is a load failure."
        ) from exc


def supported_adapter_kinds() -> frozenset:
    """Return the set of supported adapter_kind strings."""
    return frozenset(_ADAPTER_FACTORIES.keys())


def build_transport(config: "TransportConfig") -> "AlertDeliveryTransport":
    """
    Build a single transport adapter from a TransportConfig.

    Convenience wrapper around get_adapter_factory() for single-config use.
    Raises UnknownAdapterKind on unknown adapter_kind.
    """
    factory = get_adapter_factory(config.adapter_kind)
    return factory(config)


__all__ = [
    "UnknownAdapterKind",
    "WebhookAdapter",
    "PagerDutyAdapter",
    "OpsgenieAdapter",
    "ReportDeliveryTransport",
    "get_adapter_factory",
    "supported_adapter_kinds",
    "build_transport",
    "_ADAPTER_FACTORIES",
]
