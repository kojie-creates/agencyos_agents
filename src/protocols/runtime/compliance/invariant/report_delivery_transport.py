"""
Report Delivery Transport Adapter — WQ-UNI-223
==============================================
Governed artifact — do not modify without architectural review.

Authority: context/wq/WQ-UNI-223_structural_design.md §4.1

Responsibility (contract §4.1):
  Triggered reports use the SAME transport registry as WQ-UNI-201 alerts.
  This module provides the ReportDeliveryTransport as a type alias of
  AlertDeliveryTransport for the reports use case.

Module placement (contract §6.1):
  Co-located with OBEXGATE enforcement logic, alert emission, and the
  WQ-UNI-201 transport interface.

The ReportDeliveryTransport is identical to AlertDeliveryTransport — the
aliasing makes the type distinct for routing purposes while sharing the
same transport infrastructure.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
        AlertDeliveryTransport,
        TransportSendHandle,
        TransportConfirmation,
        TransportDescriptor,
    )


def __getattr__(name: str):
    if name == "ReportDeliveryTransport":
        # Lazily resolve the alias to avoid circular import at module scope.
        # alert_delivery_transport.py imports from transports/__init__.py,
        # which imports this module. At runtime the Protocol class is already
        # defined in alert_delivery_transport.py before the alias assignment
        # executes, so we resolve it here rather than at module level.
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            AlertDeliveryTransport,
        )
        return AlertDeliveryTransport
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


#: ReportDeliveryTransport is an alias of AlertDeliveryTransport for reports.
#: The same transport adapters are used for both alerts and triggered reports,
#: differentiated by the report_kind field in ReportDeliveryRequest.
#: This is a type alias rather than a new Protocol to ensure identical behavior.
# NOTE: resolved lazily via __getattr__ to break the import cycle.


__all__ = [
    "ReportDeliveryTransport",
]
