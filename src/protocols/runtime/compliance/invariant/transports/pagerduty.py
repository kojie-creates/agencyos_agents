"""
PagerDuty Reference Adapter — WQ-UNI-201
==========================================
Governed artifact — do not modify without architectural review.

Authority: context/governance/alert_delivery_transport_contract.md §2.2

Interface-conformance level implementation of the AlertDeliveryTransport
Protocol for PagerDuty Events API v2. Per contract §2, the concrete HTTP
wiring is deferred; this adapter implements the Protocol surface only.

Hard lines (contract §4.2, §4.3):
  * Does NOT read environment variables directly.
  * Does NOT accept adapter-specific configuration fields outside the
    credential_ref payload.
  * Receives already-resolved credentials from the resolver.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
        AlertDeliveryTransport,
        EscalationTriggerEvent,
        TransportConfig,
        TransportConfirmation,
        TransportDescriptor,
        TransportSendHandle,
    )


class PagerDutyAdapter:
    """
    Reference PagerDuty adapter. Interface-conformance level only.

    Constructed via PagerDutyAdapter.build(config). `config.credentials` is
    the resolved credential material from WQ-UNI-192 (a dict containing
    `routing_key`). Since the resolver is not yet wired, build() is never
    reached with real credentials in the current runtime state; the
    registry loader raises TransportRegistryError at load time instead.
    """

    adapter_kind: str = "pagerduty"

    def __init__(
        self,
        *,
        transport_id: str,
        enabled: bool,
        sla_confirm_seconds: float,
        max_attempts: int,
        credentials: Dict[str, Any],
    ) -> None:
        if not isinstance(transport_id, str) or not transport_id.strip():
            raise ValueError(
                f"PagerDutyAdapter.transport_id must be a non-empty string; got {transport_id!r}"
            )
        if not isinstance(enabled, bool):
            raise ValueError(
                f"PagerDutyAdapter.enabled must be bool; got {type(enabled).__name__}"
            )
        self.transport_id: str = transport_id
        self.enabled: bool = enabled
        self._sla_confirm_seconds: float = float(sla_confirm_seconds)
        self._max_attempts: int = int(max_attempts)
        self._credentials: Dict[str, Any] = dict(credentials)

    @classmethod
    def build(cls, config: "TransportConfig") -> "AlertDeliveryTransport":
        return cls(
            transport_id=config.transport_id,
            enabled=config.enabled,
            sla_confirm_seconds=config.sla_confirm_seconds,
            max_attempts=config.max_attempts,
            credentials=config.credentials,
        )

    def send(self, event: "EscalationTriggerEvent") -> "TransportSendHandle":  # pragma: no cover
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportSendError,
        )
        raise TransportSendError(
            "PagerDutyAdapter.send is interface-only; real transport "
            "wiring is deferred to a follow-up ticket per "
            "alert_delivery_transport_contract.md §2."
        )

    def confirm(  # pragma: no cover
        self,
        handle: "TransportSendHandle",
        *,
        timeout_seconds: float,
    ) -> "TransportConfirmation":
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportConfirmError,
        )
        raise TransportConfirmError(
            "PagerDutyAdapter.confirm is interface-only; real transport "
            "wiring is deferred."
        )

    def describe(self) -> "TransportDescriptor":
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportDescriptor,
        )
        return TransportDescriptor(
            transport_id=self.transport_id,
            adapter_kind=self.adapter_kind,
            sla_confirm_seconds=self._sla_confirm_seconds,
            max_attempts=self._max_attempts,
            backoff_policy="exponential 1s-30s (dispatcher-owned)",
        )


__all__ = ["PagerDutyAdapter"]
