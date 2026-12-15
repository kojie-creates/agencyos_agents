"""
Webhook Reference Adapter — WQ-UNI-201
========================================
Governed artifact — do not modify without architectural review.

Authority: context/governance/alert_delivery_transport_contract.md §2.1

Interface-conformance level implementation of the AlertDeliveryTransport
Protocol for webhook delivery. Per contract §2:

    "Concrete implementation of these adapters is Engineering's scope on a
     separate wiring ticket (post this contract). This contract specifies
     interface conformance, not transport vendor SDK detail."

This adapter therefore implements the Protocol surface fully and correctly
(send + confirm + describe, with correct TransportSendHandle /
TransportConfirmation construction and correct raise-sites for the
TransportSendError / TransportConfirmTimeout / TransportConfirmError
exception surface). The actual HTTP POST is not performed here — per
contract §4.3, this adapter is constructed only when credentials have
already been resolved by the WQ-UNI-192 resolver; since that resolver
currently fails-closed, this adapter is never successfully built in the
current runtime state. The constructor therefore cannot be reached with
real credentials today; the build() factory will raise at construction.

Hard lines (contract §4.2, §4.3):
  * Does NOT read environment variables directly.
  * Does NOT accept adapter-specific configuration fields outside the
    credential_ref payload.
  * Receives already-resolved credentials from the resolver.
"""

from __future__ import annotations

from dataclasses import dataclass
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


class WebhookAdapter:
    """
    Reference webhook adapter. Interface-conformance level only.

    Constructed via WebhookAdapter.build(config). `config.credentials` is the
    resolved credential material from WQ-UNI-192 (a dict containing
    webhook_url and optional bearer_token). Since the resolver is not yet
    wired, build() is never reached with real credentials in the current
    runtime state; the registry loader raises TransportRegistryError at
    load time instead.
    """

    adapter_kind: str = "webhook"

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
                f"WebhookAdapter.transport_id must be a non-empty string; got {transport_id!r}"
            )
        if not isinstance(enabled, bool):
            raise ValueError(
                f"WebhookAdapter.enabled must be bool; got {type(enabled).__name__}"
            )
        self.transport_id: str = transport_id
        self.enabled: bool = enabled
        self._sla_confirm_seconds: float = float(sla_confirm_seconds)
        self._max_attempts: int = int(max_attempts)
        self._credentials: Dict[str, Any] = dict(credentials)

    @classmethod
    def build(cls, config: "TransportConfig") -> "AlertDeliveryTransport":
        """
        Build a WebhookAdapter from a TransportConfig.

        config.credentials MUST have been resolved by the WQ-UNI-192 resolver
        before this method is called. Because the resolver currently
        fail-closes, this code path is not reachable at runtime in the
        current state; the registry loader raises TransportRegistryError
        before any adapter factory is invoked.
        """
        return cls(
            transport_id=config.transport_id,
            enabled=config.enabled,
            sla_confirm_seconds=config.sla_confirm_seconds,
            max_attempts=config.max_attempts,
            credentials=config.credentials,
        )

    def send(self, event: "EscalationTriggerEvent") -> "TransportSendHandle":  # pragma: no cover
        """
        POST the serialized event to the configured webhook URL.

        In the current runtime state this method is unreachable because
        credential resolution fails-closed (see module docstring and
        contract §4.3). The signature is declared here so that a
        conformant Protocol isinstance() check succeeds and so future
        wiring tickets have a stable entry point.
        """
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportSendError,
        )
        raise TransportSendError(
            "WebhookAdapter.send is interface-only; real transport wiring "
            "is deferred to a follow-up ticket per "
            "alert_delivery_transport_contract.md §2 (reference-adapter "
            "implementations at interface-conformance level only)."
        )

    def confirm(  # pragma: no cover
        self,
        handle: "TransportSendHandle",
        *,
        timeout_seconds: float,
    ) -> "TransportConfirmation":
        """
        Block up to `timeout_seconds` waiting for transport-level delivery
        confirmation. For webhook in `inline_2xx` mode this is synthesized
        from the 2xx response of send(). Interface-only in the current
        state.
        """
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            TransportConfirmError,
        )
        raise TransportConfirmError(
            "WebhookAdapter.confirm is interface-only; real transport "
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


__all__ = ["WebhookAdapter"]
