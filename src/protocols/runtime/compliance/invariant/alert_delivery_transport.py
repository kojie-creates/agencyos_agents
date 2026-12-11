"""
Alert Delivery Transport — WQ-UNI-201
======================================
Governed artifact — do not modify without architectural review.

Authority: context/governance/alert_delivery_transport_contract.md

Responsibility (contract §0 governing rule):
  OBEXGATE hands an `EscalationTriggerEvent` to a registered delivery
  transport adapter, records proof of handoff, and either receives a
  transport confirmation within a declared SLA or raises the typed
  failure `ALERT_DELIVERY_UNCONFIRMED` — which itself emits to the
  ImmutableEventLog and triggers the WQ-UNI-197 escalation chain.
  OBEXGATE does NOT implement transports, does NOT own transport
  credentials, does NOT interpret transport-specific payloads, and does
  NOT equate delivery confirmation with human acknowledgement.

This module provides:
  - AlertDeliveryTransport              (runtime_checkable Protocol; §1.2)
  - TransportSendHandle                 (frozen dataclass; §1.3)
  - TransportConfirmation               (frozen dataclass; §1.3)
  - TransportDescriptor                 (frozen dataclass; §1.3)
  - TransportConfig                     (frozen dataclass; resolved registry row)
  - AlertDeliveryAttempt                (frozen dataclass; §3.3)
  - AlertDeliveryUnconfirmedError       (typed failure; §3.2)
  - ALERT_DELIVERY_UNCONFIRMED          (failure constant; §3.1)
  - TransportSendError / TransportConfirmError / TransportConfirmTimeout
                                        (adapter-side typed errors)
  - TransportRegistryError              (loader failure)
  - load_alert_transport_registry()     (file-based, load-at-module-import, §1.6)
  - build_transports_from_registry()    (registry row -> adapter instances, §1.6)
  - dispatch_alert()                    (orchestrator; §1.5 + §3)
  - record_transport_state_change()     (audited enable/disable mutation; §6)

Hard constraints (handoff packet constraints_hard):
  * Does NOT modify enforcement_gate.py — additive dispatcher module.
  * Does NOT introduce a parallel role resolver — reuses
    runtime/admissibility/role_resolver.py for mutation_actor validation.
  * Does NOT implement a credential store — delegates to the
    wq_uni_192:// resolver shim (fail-closed until WQ-UNI-192 ships).
  * Does NOT embed credentials in the registry — loader rejects
    credential_ref not beginning with "wq_uni_192://".
  * Does NOT accept an adapter lacking confirm() — Protocol isinstance
    check fails closed.
  * Does NOT silently disable a transport — every enable/disable flip
    emits with mutation_actor + non-speculative mutation_basis.
  * Does NOT recurse secondary-escalation deeper than 1 level — on
    secondary failure, log alert_delivery_unconfirmed_unrecoverable and
    re-raise the original error.
  * Does NOT collapse delivery confirmation with human acknowledgement
    — never emit "escalation_trigger_acknowledged".
  * Does NOT mutate any dataclass after construction — all frozen.
  * Does NOT validate operator_role against role_descriptions.md
    (preserves WQ-UNI-197 §2.1 boundary).

Replay-determinism:
  dispatch_alert() accepts optional now_fn / event_id_fn injection seams
  matching the role_to_human_escalation.emit_escalation_trigger pattern.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Mapping,
    Optional,
    Protocol,
    Tuple,
    runtime_checkable,
)

import yaml

from src.protocols.runtime.admissibility.role_resolver import validate_role
from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
    EscalationTriggerEvent,
    emit_escalation_trigger,
)
from src.protocols.runtime.compliance.invariant.transports import (
    UnknownAdapterKind,
    get_adapter_factory,
    supported_adapter_kinds,
)
from src.protocols.runtime.compliance.invariant.transports.credential_resolver import (
    CREDENTIAL_SCHEME,
    CredentialResolverError,
    resolve_credential_reference,
)
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------

#: Failure constant (contract §3.1). Naming mirrors UNRESOLVABLE_OPERATOR_ROLE.
ALERT_DELIVERY_UNCONFIRMED: str = "ALERT_DELIVERY_UNCONFIRMED"

#: Canonical registry file path (contract §1.6). File-based, customer-owned,
#: loaded once at module import. Matches role_to_human_escalation.py default-
#: path discipline (parents[3] from this file to reach the Orin/ root).
#: WQ-UNI-299 reclassification: moved from runtime_state/customer_bindings/
#: to config/customer_bindings/.
_DEFAULT_REGISTRY_PATH: Path = (
    Path(__file__).resolve().parents[3]
    / "config"
    / "customer_bindings"
    / "alert_transport_registry.yaml"
)

#: Top-level yaml key (contract §1.6).
_REGISTRY_TOP_KEY: str = "alert_transport_registry"

#: Required per-entry fields (contract §1.6).
_REQUIRED_ENTRY_FIELDS: Tuple[str, ...] = (
    "transport_id",
    "adapter_kind",
    "enabled",
    "sla_confirm_seconds",
    "max_attempts",
    "priority",
    "basis",
    "credential_ref",
)

#: Inline-credential substrings rejected at load time (contract §4.2).
_INLINE_CREDENTIAL_SUBSTRINGS: Tuple[str, ...] = (
    "password=",
    "token=",
    "api_key=",
    "Bearer ",
    "secret=",
)

#: Adapter-specific fields that MUST NOT appear directly in the registry
#: entry — they are resolved via credential_ref (contract §4.2).
_FORBIDDEN_ADAPTER_SPECIFIC_FIELDS: Tuple[str, ...] = (
    "webhook_url",
    "bearer_token",
    "routing_key",
    "api_key",
)

#: Speculative-language patterns (contract §1.6, inherited from WQ-UNI-197 §2.1).
_SPECULATIVE_PATTERNS: Tuple[str, ...] = (
    "derived from",
    "inferred",
    "assumed",
    "likely",
    "presumed",
    "probably",
    "default owner",
    "fallback",
    "submitter",
)

#: Maximum dispatcher-level per-transport retry cap (contract §1.5).
_DISPATCHER_MAX_ATTEMPTS_CAP: int = 5

#: Recursion depth bound for secondary escalation (contract §3.4).
_SECONDARY_ESCALATION_DEPTH_BOUND: int = 1


class _RegionBindingEventLogProxy:
    """
    Thin proxy around an ImmutableEventLog that injects region + jurisdiction
    into every append_event call.

    Used when dispatch_alert() delegates secondary escalation emission to
    runtime.compliance.invariant.role_to_human_escalation.emit_escalation_trigger,
    which does not itself carry the WQ-UNI-204 jurisdiction-boundary binding on
    its signature. This keeps role_to_human_escalation.py untouched (governed
    artifact) while preserving the fail-closed append_event contract.
    """

    def __init__(
        self,
        inner: ImmutableEventLog,
        *,
        region: str,
        jurisdiction: str,
    ) -> None:
        self._inner = inner
        self._region = region
        self._jurisdiction = jurisdiction

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: Optional[str] = None,
        jurisdiction: Optional[str] = None,
        event_id: Optional[str] = None,
        ai_system_id: str = "OBEXGATE",
    ) -> str:
        return self._inner.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=event_type,
            payload=payload,
            region=region if region else self._region,
            jurisdiction=jurisdiction if jurisdiction else self._jurisdiction,
            event_id=event_id,
            ai_system_id=ai_system_id,
        )

    def get_events(self, *args: Any, **kwargs: Any) -> Any:
        return self._inner.get_events(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        # Pass-through for any other ImmutableEventLog attribute not explicitly
        # intercepted above.
        return getattr(self._inner, name)


def _is_speculative(value: str) -> bool:
    """Return True when `value` contains any speculative-language marker."""
    if not value:
        return True
    lowered = value.lower()
    return any(pattern in lowered for pattern in _SPECULATIVE_PATTERNS)


# ---------------------------------------------------------------------------
# Typed failures
# ---------------------------------------------------------------------------


class TransportSendError(RuntimeError):
    """
    Raised by an adapter's send() when the transport-side send fails
    synchronously (4xx/5xx, network error, etc.).

    The dispatcher catches this per attempt and retries up to the
    adapter's cap (contract §1.5).
    """


class TransportConfirmError(RuntimeError):
    """
    Raised by an adapter's confirm() when the transport-side confirmation
    fails non-retriably (e.g. transport explicitly reported delivery
    failure). The dispatcher treats this as terminal for that transport
    and moves on to the next eligible transport (contract §1.5).
    """


class TransportConfirmTimeout(RuntimeError):
    """
    Raised by an adapter's confirm() when the transport does not return a
    confirmation within the declared SLA. The dispatcher treats this as
    a confirm_timeout attempt and retries up to the adapter's cap
    (contract §1.5).
    """


class TransportRegistryError(RuntimeError):
    """
    Raised at registry-file load time when the file is missing, malformed,
    or contains invalid entries. Fail-closed per
    system_design_invariants.md Invariant 3.
    """


class AlertDeliveryUnconfirmedError(RuntimeError):
    """
    Raised when OBEXGATE cannot obtain delivery confirmation from any
    eligible transport within the declared SLA for an
    EscalationTriggerEvent.

    Represents a governance-plane dispatch failure: the escalation trigger
    was correctly constructed and the transport layer was correctly
    invoked, but no transport returned a TransportConfirmation within its
    SLA. Fail-loud: the enforcement path that invoked emission is
    notified, the failure is logged, and the WQ-UNI-197 escalation chain
    is triggered with the failure itself as a new event class.

    Carried data (contract §3.2):
      failure_type:       "ALERT_DELIVERY_UNCONFIRMED"
      event_id:           str   — the EscalationTriggerEvent.event_id
      event_class:        str   — the original event_class
      violation_ref:      str   — violation_id
      severity:           str   — severity of the original trigger
      attempts:           tuple[AlertDeliveryAttempt, ...]
      first_attempt_at:   str   — ISO8601 UTC
      last_attempt_at:    str   — ISO8601 UTC
      detail:             str   — human-readable diagnostic
    """

    def __init__(
        self,
        *,
        event_id: str,
        event_class: str,
        violation_ref: str,
        severity: str,
        attempts: Tuple["AlertDeliveryAttempt", ...],
        first_attempt_at: str,
        last_attempt_at: str,
        detail: Optional[str] = None,
    ) -> None:
        self.failure_type: str = ALERT_DELIVERY_UNCONFIRMED
        self.event_id: str = event_id
        self.event_class: str = event_class
        self.violation_ref: str = violation_ref
        self.severity: str = severity
        self.attempts: Tuple[AlertDeliveryAttempt, ...] = tuple(attempts)
        self.first_attempt_at: str = first_attempt_at
        self.last_attempt_at: str = last_attempt_at
        self.detail: str = (
            detail
            if detail is not None
            else (
                f"no transport confirmed delivery for event_id {event_id!r} "
                f"(event_class {event_class!r}); {len(self.attempts)} attempts"
            )
        )
        super().__init__(self.detail)


# ---------------------------------------------------------------------------
# Protocol + companion dataclasses (contract §1.2, §1.3)
# ---------------------------------------------------------------------------


def _require_non_empty_str(name: str, value: Any) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string; got {value!r}")


@dataclass(frozen=True)
class TransportSendHandle:
    """
    Return value of AlertDeliveryTransport.send(). Carries send-proof
    timestamp distinct from OBEXGATE's emission wall-clock (contract §1.3).
    """

    transport_id: str
    event_id: str
    send_timestamp: str          # ISO8601 UTC — transport handoff wall-clock
    transport_reference: str     # opaque; transport-specific

    def __post_init__(self) -> None:
        _require_non_empty_str("TransportSendHandle.transport_id", self.transport_id)
        _require_non_empty_str("TransportSendHandle.event_id", self.event_id)
        _require_non_empty_str(
            "TransportSendHandle.send_timestamp", self.send_timestamp
        )
        _require_non_empty_str(
            "TransportSendHandle.transport_reference", self.transport_reference
        )


@dataclass(frozen=True)
class TransportConfirmation:
    """
    Return value of AlertDeliveryTransport.confirm(). Carries confirm
    timestamp distinct from send_timestamp (contract §1.3, §1.4).
    """

    transport_id: str
    event_id: str
    confirm_timestamp: str       # ISO8601 UTC
    transport_reference: str
    confirmation_detail: str

    def __post_init__(self) -> None:
        _require_non_empty_str(
            "TransportConfirmation.transport_id", self.transport_id
        )
        _require_non_empty_str("TransportConfirmation.event_id", self.event_id)
        _require_non_empty_str(
            "TransportConfirmation.confirm_timestamp", self.confirm_timestamp
        )
        _require_non_empty_str(
            "TransportConfirmation.transport_reference", self.transport_reference
        )
        _require_non_empty_str(
            "TransportConfirmation.confirmation_detail", self.confirmation_detail
        )


@dataclass(frozen=True)
class TransportDescriptor:
    """
    Return value of AlertDeliveryTransport.describe(). Audit-safe
    descriptor; MUST NOT include credential material (contract §1.3).
    """

    transport_id: str
    adapter_kind: str
    sla_confirm_seconds: float
    max_attempts: int
    backoff_policy: str

    def __post_init__(self) -> None:
        _require_non_empty_str(
            "TransportDescriptor.transport_id", self.transport_id
        )
        _require_non_empty_str(
            "TransportDescriptor.adapter_kind", self.adapter_kind
        )
        _require_non_empty_str(
            "TransportDescriptor.backoff_policy", self.backoff_policy
        )
        if (
            not isinstance(self.sla_confirm_seconds, (int, float))
            or isinstance(self.sla_confirm_seconds, bool)
            or float(self.sla_confirm_seconds) <= 0.0
        ):
            raise ValueError(
                f"TransportDescriptor.sla_confirm_seconds must be a positive "
                f"number; got {self.sla_confirm_seconds!r}"
            )
        if (
            not isinstance(self.max_attempts, int)
            or isinstance(self.max_attempts, bool)
            or self.max_attempts <= 0
        ):
            raise ValueError(
                f"TransportDescriptor.max_attempts must be a positive int; "
                f"got {self.max_attempts!r}"
            )


@dataclass(frozen=True)
class AlertDeliveryAttempt:
    """
    Single per-transport per-attempt record. Aggregated into a tuple and
    carried on AlertDeliveryUnconfirmedError.attempts (contract §3.3).
    """

    transport_id: str
    adapter_kind: str
    attempt_number: int          # 1-based within that transport
    send_timestamp: str          # ISO8601 UTC
    outcome: str                 # "confirmed" | "send_error" | "confirm_timeout" | "confirm_error"
    confirm_timestamp: Optional[str]  # populated only when outcome == "confirmed"
    detail: str

    _VALID_OUTCOMES: Tuple[str, ...] = field(
        default=("confirmed", "send_error", "confirm_timeout", "confirm_error"),
        init=False,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        _require_non_empty_str(
            "AlertDeliveryAttempt.transport_id", self.transport_id
        )
        _require_non_empty_str(
            "AlertDeliveryAttempt.adapter_kind", self.adapter_kind
        )
        _require_non_empty_str(
            "AlertDeliveryAttempt.send_timestamp", self.send_timestamp
        )
        _require_non_empty_str("AlertDeliveryAttempt.detail", self.detail)
        if (
            not isinstance(self.attempt_number, int)
            or isinstance(self.attempt_number, bool)
            or self.attempt_number < 1
        ):
            raise ValueError(
                f"AlertDeliveryAttempt.attempt_number must be a positive int; "
                f"got {self.attempt_number!r}"
            )
        if self.outcome not in self._VALID_OUTCOMES:
            raise ValueError(
                f"AlertDeliveryAttempt.outcome must be one of "
                f"{self._VALID_OUTCOMES!r}; got {self.outcome!r}"
            )
        if self.outcome == "confirmed":
            _require_non_empty_str(
                "AlertDeliveryAttempt.confirm_timestamp (outcome=confirmed)",
                self.confirm_timestamp,
            )
        else:
            if self.confirm_timestamp is not None:
                raise ValueError(
                    f"AlertDeliveryAttempt.confirm_timestamp must be None when "
                    f"outcome={self.outcome!r}; got {self.confirm_timestamp!r}"
                )


@dataclass(frozen=True)
class TransportConfig:
    """
    Resolved registry row passed to adapter factories (contract §2.4).
    Constructed by the registry loader after validating the yaml entry and
    resolving credentials via the wq_uni_192:// resolver.
    """

    transport_id: str
    adapter_kind: str
    enabled: bool
    sla_confirm_seconds: float
    max_attempts: int
    priority: int
    basis: str
    credential_ref: str
    credentials: Dict[str, Any]

    def __post_init__(self) -> None:
        _require_non_empty_str("TransportConfig.transport_id", self.transport_id)
        _require_non_empty_str("TransportConfig.adapter_kind", self.adapter_kind)
        _require_non_empty_str("TransportConfig.basis", self.basis)
        _require_non_empty_str(
            "TransportConfig.credential_ref", self.credential_ref
        )
        if not isinstance(self.enabled, bool):
            raise ValueError(
                f"TransportConfig.enabled must be bool; got {type(self.enabled).__name__}"
            )
        if (
            not isinstance(self.sla_confirm_seconds, (int, float))
            or isinstance(self.sla_confirm_seconds, bool)
            or float(self.sla_confirm_seconds) < 1.0
        ):
            raise ValueError(
                f"TransportConfig.sla_confirm_seconds must be >= 1.0; "
                f"got {self.sla_confirm_seconds!r}"
            )
        if (
            not isinstance(self.max_attempts, int)
            or isinstance(self.max_attempts, bool)
            or self.max_attempts < 1
        ):
            raise ValueError(
                f"TransportConfig.max_attempts must be a positive int; "
                f"got {self.max_attempts!r}"
            )
        if (
            not isinstance(self.priority, int)
            or isinstance(self.priority, bool)
            or self.priority < 1
        ):
            raise ValueError(
                f"TransportConfig.priority must be a positive int; "
                f"got {self.priority!r}"
            )
        if not isinstance(self.credentials, dict):
            raise ValueError(
                f"TransportConfig.credentials must be dict; "
                f"got {type(self.credentials).__name__}"
            )


@runtime_checkable
class AlertDeliveryTransport(Protocol):
    """
    Pluggable delivery-transport protocol. Implementations MUST be
    constructed with credentials sourced via WQ-UNI-192; OBEXGATE never
    embeds secrets.

    All methods are synchronous from OBEXGATE's perspective (contract §1.2).
    """

    transport_id: str
    enabled: bool

    def send(self, event: EscalationTriggerEvent) -> TransportSendHandle: ...

    def confirm(
        self, handle: TransportSendHandle, *, timeout_seconds: float
    ) -> TransportConfirmation: ...

    def describe(self) -> TransportDescriptor: ...


# ---------------------------------------------------------------------------
# Registry loader (contract §1.6)
# ---------------------------------------------------------------------------


def _validate_registry_entry(entry: Any, *, index: int) -> Dict[str, Any]:
    """
    Validate a single registry entry, returning a normalized dict of the
    permitted fields. Raises TransportRegistryError on any violation.
    """
    if not isinstance(entry, Mapping):
        raise TransportRegistryError(
            f"alert_transport_registry[{index}] must be a mapping; "
            f"got {type(entry).__name__}"
        )

    # Reject adapter-specific fields present at the entry level (§4.2).
    for forbidden in _FORBIDDEN_ADAPTER_SPECIFIC_FIELDS:
        if forbidden in entry:
            raise TransportRegistryError(
                f"alert_transport_registry[{index}] includes adapter-specific "
                f"field {forbidden!r}. Per contract §4.2, adapter configuration "
                f"outside the credential_ref is rejected."
            )

    for required in _REQUIRED_ENTRY_FIELDS:
        if required not in entry:
            raise TransportRegistryError(
                f"alert_transport_registry[{index}] missing required field "
                f"{required!r} (contract §1.6)."
            )

    transport_id = entry.get("transport_id")
    adapter_kind = entry.get("adapter_kind")
    enabled = entry.get("enabled")
    sla_confirm_seconds = entry.get("sla_confirm_seconds")
    max_attempts = entry.get("max_attempts")
    priority = entry.get("priority")
    basis = entry.get("basis")
    credential_ref = entry.get("credential_ref")

    if not isinstance(transport_id, str) or not transport_id.strip():
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].transport_id must be a "
            f"non-empty string; got {transport_id!r}"
        )
    if not isinstance(adapter_kind, str) or not adapter_kind.strip():
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].adapter_kind must be a "
            f"non-empty string; got {adapter_kind!r}"
        )
    if adapter_kind not in supported_adapter_kinds():
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].adapter_kind "
            f"{adapter_kind!r} is not a supported kind. Supported: "
            f"{sorted(supported_adapter_kinds())!r} (contract §1.6)."
        )
    if not isinstance(enabled, bool):
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].enabled must be explicit bool; "
            f"got {enabled!r}"
        )
    if (
        not isinstance(sla_confirm_seconds, (int, float))
        or isinstance(sla_confirm_seconds, bool)
        or float(sla_confirm_seconds) < 1.0
    ):
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].sla_confirm_seconds must "
            f"be a number >= 1.0; got {sla_confirm_seconds!r}"
        )
    if (
        not isinstance(max_attempts, int)
        or isinstance(max_attempts, bool)
        or max_attempts < 1
    ):
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].max_attempts must be a "
            f"positive int; got {max_attempts!r}"
        )
    if (
        not isinstance(priority, int)
        or isinstance(priority, bool)
        or priority < 1
    ):
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].priority must be a positive "
            f"int; got {priority!r}"
        )
    if not isinstance(basis, str) or not basis.strip():
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].basis must be a non-empty "
            f"string (contract §1.6); got {basis!r}"
        )
    if _is_speculative(basis):
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].basis contains speculative "
            f"language (contract §1.6, inherited from WQ-UNI-197 §2.1): {basis!r}"
        )
    if not isinstance(credential_ref, str) or not credential_ref.strip():
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].credential_ref must be a "
            f"non-empty string; got {credential_ref!r}"
        )
    # Inline-credential substring guard BEFORE scheme check — inline secrets
    # are a stronger violation than scheme mismatch.
    for marker in _INLINE_CREDENTIAL_SUBSTRINGS:
        if marker in credential_ref:
            raise TransportRegistryError(
                f"alert_transport_registry[{index}].credential_ref appears "
                f"to embed credential material (contains {marker!r}). Per "
                f"contract §4.2, inline credentials are rejected."
            )
    if not credential_ref.startswith(CREDENTIAL_SCHEME):
        raise TransportRegistryError(
            f"alert_transport_registry[{index}].credential_ref must begin "
            f"with the {CREDENTIAL_SCHEME!r} scheme (contract §4.1); "
            f"got {credential_ref!r}"
        )

    return {
        "transport_id": transport_id,
        "adapter_kind": adapter_kind,
        "enabled": enabled,
        "sla_confirm_seconds": float(sla_confirm_seconds),
        "max_attempts": int(max_attempts),
        "priority": int(priority),
        "basis": basis,
        "credential_ref": credential_ref,
    }


def load_alert_transport_registry(
    path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """
    Load the alert transport registry from yaml per contract §1.6.

    Returns a list of validated-but-unresolved entries. Credentials are
    NOT resolved here; call build_transports_from_registry() to resolve
    credentials and construct adapter instances.

    Fail-closed behaviours (contract §1.6):
      - Missing file                       -> TransportRegistryError
      - Malformed yaml                     -> TransportRegistryError
      - Missing top-level key              -> TransportRegistryError
      - Invalid / speculative entries      -> TransportRegistryError
      - Duplicate transport_id entries     -> TransportRegistryError
      - credential_ref not wq_uni_192://   -> TransportRegistryError
      - Adapter-specific fields inlined    -> TransportRegistryError

    Uses yaml.safe_load (handoff constraints_soft).
    """
    target = path if path is not None else _DEFAULT_REGISTRY_PATH

    if not target.exists():
        raise TransportRegistryError(
            f"Alert transport registry file not found at {target!s}. "
            f"Per contract §1.6, this file is required at module import "
            f"(fail-closed per Invariant 3)."
        )

    try:
        with open(target, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise TransportRegistryError(
            f"Malformed yaml in alert transport registry file "
            f"{target!s}: {exc}"
        ) from exc

    if data is None:
        # Wholly empty file — permitted template state (matches the
        # role_to_human_escalation.load_operator_role_bindings discipline).
        return []

    if not isinstance(data, Mapping):
        raise TransportRegistryError(
            f"Alert transport registry file {target!s} must contain a "
            f"mapping at the top level; got {type(data).__name__}"
        )

    # WQ-UNI-299: schema_version is required at top level; reject unknown versions.
    _SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.0"})
    schema_version = data.get("schema_version")
    if schema_version is None:
        raise TransportRegistryError(
            f"Alert transport registry file {target!s} missing required "
            f"top-level key 'schema_version' (WQ-UNI-299)."
        )
    if schema_version not in _SUPPORTED_SCHEMA_VERSIONS:
        raise TransportRegistryError(
            f"Alert transport registry file {target!s} has unsupported "
            f"schema_version={schema_version!r}; supported: "
            f"{sorted(_SUPPORTED_SCHEMA_VERSIONS)} (WQ-UNI-299)."
        )

    entries_raw = data.get(_REGISTRY_TOP_KEY)
    if entries_raw is None:
        raise TransportRegistryError(
            f"Alert transport registry file {target!s} missing required "
            f"top-level key {_REGISTRY_TOP_KEY!r} (contract §1.6)."
        )
    if entries_raw == []:
        return []
    if not isinstance(entries_raw, list):
        raise TransportRegistryError(
            f"{_REGISTRY_TOP_KEY} must be a list; "
            f"got {type(entries_raw).__name__}"
        )

    normalized: List[Dict[str, Any]] = []
    seen_transport_ids: set = set()
    for idx, entry in enumerate(entries_raw):
        row = _validate_registry_entry(entry, index=idx)
        if row["transport_id"] in seen_transport_ids:
            raise TransportRegistryError(
                f"Duplicate transport_id {row['transport_id']!r} at "
                f"alert_transport_registry[{idx}] (contract §1.6)."
            )
        seen_transport_ids.add(row["transport_id"])
        normalized.append(row)

    return normalized


def build_transports_from_registry(
    entries: List[Dict[str, Any]],
) -> List[AlertDeliveryTransport]:
    """
    Resolve credentials for each entry via the wq_uni_192:// resolver and
    build adapter instances via the adapter factory map.

    Raises TransportRegistryError on any per-row failure so the caller
    can fail closed at module import (contract §1.6).
    """
    transports: List[AlertDeliveryTransport] = []
    for row in entries:
        try:
            credentials = resolve_credential_reference(row["credential_ref"])
        except CredentialResolverError as exc:
            raise TransportRegistryError(
                f"Credential resolution failed for transport_id "
                f"{row['transport_id']!r} (credential_ref "
                f"{row['credential_ref']!r}): {exc}"
            ) from exc

        try:
            factory = get_adapter_factory(row["adapter_kind"])
        except UnknownAdapterKind as exc:
            raise TransportRegistryError(
                f"Adapter factory lookup failed for transport_id "
                f"{row['transport_id']!r}: {exc}"
            ) from exc

        config = TransportConfig(
            transport_id=row["transport_id"],
            adapter_kind=row["adapter_kind"],
            enabled=row["enabled"],
            sla_confirm_seconds=row["sla_confirm_seconds"],
            max_attempts=row["max_attempts"],
            priority=row["priority"],
            basis=row["basis"],
            credential_ref=row["credential_ref"],
            credentials=credentials,
        )
        adapter = factory(config)

        # Protocol conformance check — fail-closed if an adapter lacks
        # required attributes / methods (contract §1.4).
        if not isinstance(adapter, AlertDeliveryTransport):
            raise TransportRegistryError(
                f"Adapter built for transport_id {row['transport_id']!r} "
                f"(adapter_kind {row['adapter_kind']!r}) does not conform to "
                f"AlertDeliveryTransport Protocol (contract §1.4)."
            )

        transports.append(adapter)

    return transports


# ---------------------------------------------------------------------------
# Default timestamp / event-id seams (match role_to_human_escalation.py)
# ---------------------------------------------------------------------------


def _default_now() -> str:
    """Production wall-clock source (ISO8601 UTC)."""
    return datetime.now(timezone.utc).isoformat()


def _default_event_id() -> str:
    """Production event-id source (UUID4 string)."""
    return str(uuid.uuid4())


def _parse_iso(timestamp: str) -> datetime:
    """Parse an ISO8601 UTC string; used for latency computation."""
    # datetime.fromisoformat handles offset-aware strings in 3.11+; for broader
    # portability normalise trailing "Z" to "+00:00".
    if timestamp.endswith("Z"):
        timestamp = timestamp[:-1] + "+00:00"
    return datetime.fromisoformat(timestamp)


def _latency_seconds(send_ts: str, confirm_ts: str) -> float:
    """Compute confirm-minus-send latency in seconds."""
    return (_parse_iso(confirm_ts) - _parse_iso(send_ts)).total_seconds()


# ---------------------------------------------------------------------------
# Dispatcher helper (pure; testable)
# ---------------------------------------------------------------------------


def _sorted_eligible_transports(
    transports: List[AlertDeliveryTransport],
    entries: List[Dict[str, Any]],
) -> List[Tuple[AlertDeliveryTransport, Dict[str, Any]]]:
    """
    Pair each adapter with its registry row and return the enabled-only
    subset sorted by priority ascending. Disabled transports are skipped
    (contract §1.6 — priority governs order; enabled governs eligibility).
    """
    by_id: Dict[str, Dict[str, Any]] = {row["transport_id"]: row for row in entries}
    paired: List[Tuple[AlertDeliveryTransport, Dict[str, Any]]] = []
    for adapter in transports:
        row = by_id.get(adapter.transport_id)
        if row is None:
            continue
        if not adapter.enabled or not row["enabled"]:
            continue
        paired.append((adapter, row))
    paired.sort(key=lambda pair: pair[1]["priority"])
    return paired


# ---------------------------------------------------------------------------
# Dispatcher orchestrator (contract §1.5 + §3)
# ---------------------------------------------------------------------------


def dispatch_alert(
    *,
    event: EscalationTriggerEvent,
    transports: List[AlertDeliveryTransport],
    registry_entries: List[Dict[str, Any]],
    event_log: ImmutableEventLog,
    region: str = "US-CA",
    jurisdiction: str = "US-CA",
    secondary_escalation_args: Optional[Dict[str, Any]] = None,
    sequence: int = 0,
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
    _depth: int = 0,
    ai_system_id: str = "OBEXGATE",
) -> TransportConfirmation:
    """
    Orchestrate delivery of `event` through the registered transports.

    Walks `transports` in priority order (ascending). For each enabled
    transport, attempts up to min(adapter.max_attempts, _DISPATCHER_MAX_ATTEMPTS_CAP)
    sends. On successful confirmation, emits alert_dispatched +
    alert_confirmed and returns. On transport exhaustion, advances to the
    next transport; on full exhaustion, emits alert_delivery_unconfirmed,
    triggers the secondary WQ-UNI-197 escalation chain (contract §3.4),
    and raises AlertDeliveryUnconfirmedError.

    Replay-determinism seams:
      now_fn      : optional () -> ISO8601 timestamp str. Defaults to
                    datetime.now(UTC).isoformat().
      event_id_fn : optional () -> str. Reserved for subordinate event
                    IDs in future wirings; currently unused in payload
                    composition (payload uses event.event_id and adapter-
                    supplied transport_reference).

    Recursion bound:
      Secondary-escalation recursion is bounded at depth 1 (contract §3.4).
      On deeper recursion the dispatcher logs
      alert_delivery_unconfirmed_unrecoverable and re-raises the original
      AlertDeliveryUnconfirmedError. No tertiary escalation.
    """
    _now = now_fn if now_fn is not None else _default_now
    # event_id_fn is reserved for future sub-event ID minting; referenced
    # here to satisfy the declared signature without affecting payloads.
    _unused_new_id = event_id_fn if event_id_fn is not None else _default_event_id
    del _unused_new_id

    if not isinstance(region, str) or not region.strip():
        raise ValueError(
            f"dispatch_alert: region must be a non-empty string per "
            f"WQ-UNI-204 jurisdiction boundary; got {region!r}"
        )
    if not isinstance(jurisdiction, str) or not jurisdiction.strip():
        raise ValueError(
            f"dispatch_alert: jurisdiction must be a non-empty string per "
            f"WQ-UNI-204 jurisdiction boundary; got {jurisdiction!r}"
        )

    eligible = _sorted_eligible_transports(transports, registry_entries)
    if not eligible:
        # No enabled transports at all — still a delivery failure. Go
        # straight to the unconfirmed path.
        first_ts = _now()
        attempts: Tuple[AlertDeliveryAttempt, ...] = ()
        return _handle_total_failure(
            event=event,
            attempts=attempts,
            first_attempt_at=first_ts,
            last_attempt_at=first_ts,
            event_log=event_log,
            secondary_escalation_args=secondary_escalation_args,
            sequence=sequence,
            now_fn=_now,
            event_id_fn=event_id_fn,
            depth=_depth,
            region=region,
            jurisdiction=jurisdiction,
            detail="no enabled transports registered",
            ai_system_id=ai_system_id,
        )

    attempts_all: List[AlertDeliveryAttempt] = []
    first_attempt_at: Optional[str] = None
    last_attempt_at: Optional[str] = None

    for adapter, row in eligible:
        effective_cap = min(int(row["max_attempts"]), _DISPATCHER_MAX_ATTEMPTS_CAP)
        transport_exhausted = False
        for attempt_number in range(1, effective_cap + 1):
            send_ts = _now()
            if first_attempt_at is None:
                first_attempt_at = send_ts
            last_attempt_at = send_ts

            try:
                handle = adapter.send(event)
            except TransportSendError as exc:
                event_log.append_event(
                    trace_id=event.trace_id,
                    turn_number=event.turn_number,
                    sequence=sequence,
                    event_type=EventType.alert_delivery_failed.value,
                    payload={
                        "event_id": event.event_id,
                        "transport_id": adapter.transport_id,
                        "adapter_kind": row["adapter_kind"],
                        "attempt_number": attempt_number,
                        "send_timestamp": send_ts,
                        "outcome": "send_error",
                        "detail": str(exc),
                        "event_class": event.event_class,
                        "severity": event.severity,
                        "violation_ref": event.violation_ref,
                    },
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id=ai_system_id,
                )
                attempts_all.append(
                    AlertDeliveryAttempt(
                        transport_id=adapter.transport_id,
                        adapter_kind=row["adapter_kind"],
                        attempt_number=attempt_number,
                        send_timestamp=send_ts,
                        outcome="send_error",
                        confirm_timestamp=None,
                        detail=str(exc) or "send_error",
                    )
                )
                continue

            # send() succeeded — log alert_dispatched with handle's
            # send_timestamp (transport-side wall-clock, per §1.3 / §7
            # resolution of WQ-UNI-197 §10 follow-up 1).
            event_log.append_event(
                trace_id=event.trace_id,
                turn_number=event.turn_number,
                sequence=sequence,
                event_type=EventType.alert_dispatched.value,
                payload={
                    "event_id": event.event_id,
                    "transport_id": adapter.transport_id,
                    "adapter_kind": row["adapter_kind"],
                    "attempt_number": attempt_number,
                    "send_timestamp": handle.send_timestamp,
                    "transport_reference": handle.transport_reference,
                    "event_class": event.event_class,
                    "severity": event.severity,
                    "violation_ref": event.violation_ref,
                },
                region=region,
                jurisdiction=jurisdiction,
                ai_system_id=ai_system_id,
            )

            # confirm() — per-attempt SLA enforcement (§1.5).
            try:
                confirmation = adapter.confirm(
                    handle, timeout_seconds=float(row["sla_confirm_seconds"])
                )
            except TransportConfirmTimeout as exc:
                event_log.append_event(
                    trace_id=event.trace_id,
                    turn_number=event.turn_number,
                    sequence=sequence,
                    event_type=EventType.alert_delivery_failed.value,
                    payload={
                        "event_id": event.event_id,
                        "transport_id": adapter.transport_id,
                        "adapter_kind": row["adapter_kind"],
                        "attempt_number": attempt_number,
                        "send_timestamp": handle.send_timestamp,
                        "outcome": "confirm_timeout",
                        "detail": str(exc),
                        "event_class": event.event_class,
                        "severity": event.severity,
                        "violation_ref": event.violation_ref,
                    },
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id=ai_system_id,
                )
                attempts_all.append(
                    AlertDeliveryAttempt(
                        transport_id=adapter.transport_id,
                        adapter_kind=row["adapter_kind"],
                        attempt_number=attempt_number,
                        send_timestamp=handle.send_timestamp,
                        outcome="confirm_timeout",
                        confirm_timestamp=None,
                        detail=str(exc) or "confirm_timeout",
                    )
                )
                continue
            except TransportConfirmError as exc:
                event_log.append_event(
                    trace_id=event.trace_id,
                    turn_number=event.turn_number,
                    sequence=sequence,
                    event_type=EventType.alert_delivery_failed.value,
                    payload={
                        "event_id": event.event_id,
                        "transport_id": adapter.transport_id,
                        "adapter_kind": row["adapter_kind"],
                        "attempt_number": attempt_number,
                        "send_timestamp": handle.send_timestamp,
                        "outcome": "confirm_error",
                        "detail": str(exc),
                        "event_class": event.event_class,
                        "severity": event.severity,
                        "violation_ref": event.violation_ref,
                    },
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id=ai_system_id,
                )
                attempts_all.append(
                    AlertDeliveryAttempt(
                        transport_id=adapter.transport_id,
                        adapter_kind=row["adapter_kind"],
                        attempt_number=attempt_number,
                        send_timestamp=handle.send_timestamp,
                        outcome="confirm_error",
                        confirm_timestamp=None,
                        detail=str(exc) or "confirm_error",
                    )
                )
                # confirm_error is non-retriable for this transport (§1.5) —
                # advance to the next eligible transport.
                transport_exhausted = True
                break

            # confirm() succeeded — log alert_confirmed and return.
            latency = _latency_seconds(
                handle.send_timestamp, confirmation.confirm_timestamp
            )
            event_log.append_event(
                trace_id=event.trace_id,
                turn_number=event.turn_number,
                sequence=sequence,
                event_type=EventType.alert_confirmed.value,
                payload={
                    "event_id": event.event_id,
                    "transport_id": adapter.transport_id,
                    "adapter_kind": row["adapter_kind"],
                    "attempt_number": attempt_number,
                    "send_timestamp": handle.send_timestamp,
                    "confirm_timestamp": confirmation.confirm_timestamp,
                    "latency_seconds": latency,
                    "transport_reference": confirmation.transport_reference,
                    "confirmation_detail": confirmation.confirmation_detail,
                    "event_class": event.event_class,
                    "severity": event.severity,
                    "violation_ref": event.violation_ref,
                },
                region=region,
                jurisdiction=jurisdiction,
                ai_system_id=ai_system_id,
            )
            attempts_all.append(
                AlertDeliveryAttempt(
                    transport_id=adapter.transport_id,
                    adapter_kind=row["adapter_kind"],
                    attempt_number=attempt_number,
                    send_timestamp=handle.send_timestamp,
                    outcome="confirmed",
                    confirm_timestamp=confirmation.confirm_timestamp,
                    detail=confirmation.confirmation_detail,
                )
            )
            return confirmation

        # retry-cap exhausted for this adapter (or confirm_error broke the
        # loop) — move on to the next transport.
        if transport_exhausted:
            continue

    # No transport confirmed. Fail-loud (contract §3.5).
    return _handle_total_failure(
        event=event,
        attempts=tuple(attempts_all),
        first_attempt_at=first_attempt_at or _now(),
        last_attempt_at=last_attempt_at or _now(),
        event_log=event_log,
        secondary_escalation_args=secondary_escalation_args,
        sequence=sequence,
        now_fn=_now,
        event_id_fn=event_id_fn,
        depth=_depth,
        region=region,
        jurisdiction=jurisdiction,
        detail=(
            f"all {len(eligible)} eligible transports exhausted "
            f"without a TransportConfirmation"
        ),
        ai_system_id=ai_system_id,
    )


def _handle_total_failure(
    *,
    event: EscalationTriggerEvent,
    attempts: Tuple[AlertDeliveryAttempt, ...],
    first_attempt_at: str,
    last_attempt_at: str,
    event_log: ImmutableEventLog,
    secondary_escalation_args: Optional[Dict[str, Any]],
    sequence: int,
    now_fn: Callable[[], str],
    event_id_fn: Optional[Callable[[], str]],
    depth: int,
    region: str,
    jurisdiction: str,
    detail: str,
    ai_system_id: str = "OBEXGATE",
) -> TransportConfirmation:
    """
    Emit alert_delivery_unconfirmed, trigger the secondary WQ-UNI-197
    escalation chain per §3.4, and raise AlertDeliveryUnconfirmedError.
    Never returns — the return-type annotation exists so dispatch_alert's
    type remains consistent. If secondary escalation also fails, logs
    alert_delivery_unconfirmed_unrecoverable and re-raises the original
    error.
    """
    unconfirmed = AlertDeliveryUnconfirmedError(
        event_id=event.event_id,
        event_class=event.event_class,
        violation_ref=event.violation_ref,
        severity=event.severity,
        attempts=attempts,
        first_attempt_at=first_attempt_at,
        last_attempt_at=last_attempt_at,
        detail=detail,
    )

    # Serialize attempts for the log payload (dataclass -> dict).
    serialized_attempts = [
        {
            "transport_id": a.transport_id,
            "adapter_kind": a.adapter_kind,
            "attempt_number": a.attempt_number,
            "send_timestamp": a.send_timestamp,
            "outcome": a.outcome,
            "confirm_timestamp": a.confirm_timestamp,
            "detail": a.detail,
        }
        for a in attempts
    ]

    event_log.append_event(
        trace_id=event.trace_id,
        turn_number=event.turn_number,
        sequence=sequence,
        event_type=EventType.alert_delivery_unconfirmed.value,
        payload={
            "failure_type": unconfirmed.failure_type,
            "event_id": unconfirmed.event_id,
            "event_class": unconfirmed.event_class,
            "severity": unconfirmed.severity,
            "violation_ref": unconfirmed.violation_ref,
            "attempts": serialized_attempts,
            "first_attempt_at": unconfirmed.first_attempt_at,
            "last_attempt_at": unconfirmed.last_attempt_at,
            "detail": unconfirmed.detail,
        },
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
    )

    # §3.4 — feed the failure itself into the WQ-UNI-197 escalation chain.
    if depth >= _SECONDARY_ESCALATION_DEPTH_BOUND:
        # Already at bound — do NOT recurse. Log unrecoverable and re-raise
        # the ORIGINAL error (contract §3.4).
        event_log.append_event(
            trace_id=event.trace_id,
            turn_number=event.turn_number,
            sequence=sequence,
            event_type=EventType.system_log.value,
            payload={
                "reason": "alert_delivery_unconfirmed_unrecoverable",
                "failure_type": unconfirmed.failure_type,
                "event_id": unconfirmed.event_id,
                "event_class": unconfirmed.event_class,
                "severity": unconfirmed.severity,
                "violation_ref": unconfirmed.violation_ref,
                "detail": (
                    f"secondary escalation recursion bound reached "
                    f"(depth={depth}); re-raising original "
                    f"AlertDeliveryUnconfirmedError without further recursion."
                ),
                "timestamp": now_fn(),
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id=ai_system_id,
        )
        raise unconfirmed

    if secondary_escalation_args is None:
        # No secondary escalation context provided — log unrecoverable,
        # raise original. This preserves fail-loud behaviour even when the
        # caller has declined to wire the secondary chain.
        event_log.append_event(
            trace_id=event.trace_id,
            turn_number=event.turn_number,
            sequence=sequence,
            event_type=EventType.system_log.value,
            payload={
                "reason": "alert_delivery_unconfirmed_unrecoverable",
                "failure_type": unconfirmed.failure_type,
                "event_id": unconfirmed.event_id,
                "event_class": unconfirmed.event_class,
                "severity": unconfirmed.severity,
                "violation_ref": unconfirmed.violation_ref,
                "detail": (
                    "no secondary_escalation_args provided; WQ-UNI-197 "
                    "secondary chain not invoked."
                ),
                "timestamp": now_fn(),
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id=ai_system_id,
        )
        raise unconfirmed

    # §3.4 secondary escalation: event_class = f"ALERT_DELIVERY_UNCONFIRMED:{severity}"
    secondary_event_class_prefix = "ALERT_DELIVERY_UNCONFIRMED"
    secondary_control_id = secondary_event_class_prefix  # kept as pseudo-UCL id
    secondary_severity = event.severity
    try:
        # Wrap the event_log so that emit_escalation_trigger's internal
        # append_event calls carry the WQ-UNI-204 jurisdiction binding without
        # requiring a signature change to the governed role_to_human_escalation
        # module.
        bound_event_log = _RegionBindingEventLogProxy(
            event_log, region=region, jurisdiction=jurisdiction
        )
        emit_escalation_trigger(
            violation_ref=event.violation_ref,
            control_id=secondary_control_id,
            severity=secondary_severity,
            consequence_owner=secondary_escalation_args["consequence_owner"],
            accountable_role=secondary_escalation_args["accountable_role"],
            causal_context=secondary_escalation_args.get(
                "causal_context",
                {
                    "primary_event_id": event.event_id,
                    "primary_event_class": event.event_class,
                    "primary_violation_ref": event.violation_ref,
                    "primary_attempts": serialized_attempts,
                },
            ),
            enforcement_decision_id=event.enforcement_decision_id,
            trace_id=event.trace_id,
            turn_number=event.turn_number,
            event_log=bound_event_log,
            sequence=sequence,
            now_fn=now_fn,
            event_id_fn=event_id_fn,
            region=region,
            jurisdiction=jurisdiction,
        )
    except Exception as secondary_exc:
        # Secondary chain failed — log unrecoverable and raise the ORIGINAL
        # error (contract §3.4). No tertiary escalation.
        event_log.append_event(
            trace_id=event.trace_id,
            turn_number=event.turn_number,
            sequence=sequence,
            event_type=EventType.system_log.value,
            payload={
                "reason": "alert_delivery_unconfirmed_unrecoverable",
                "failure_type": unconfirmed.failure_type,
                "event_id": unconfirmed.event_id,
                "event_class": unconfirmed.event_class,
                "severity": unconfirmed.severity,
                "violation_ref": unconfirmed.violation_ref,
                "secondary_failure_type": type(secondary_exc).__name__,
                "secondary_failure_detail": str(secondary_exc),
                "detail": (
                    "secondary WQ-UNI-197 escalation emission failed; "
                    "re-raising original AlertDeliveryUnconfirmedError "
                    "without further recursion (contract §3.4)."
                ),
                "timestamp": now_fn(),
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id=ai_system_id,
        )
        raise unconfirmed from secondary_exc

    # Secondary escalation succeeded at §3.4 emission — the PRIMARY
    # failure still propagates (contract §3.5 fail-loud).
    raise unconfirmed


# ---------------------------------------------------------------------------
# Transport enable/disable audit (contract §6)
# ---------------------------------------------------------------------------


def record_transport_state_change(
    *,
    transport: AlertDeliveryTransport,
    new_state: bool,
    mutation_actor: str,
    mutation_basis: str,
    event_log: ImmutableEventLog,
    trace_id: str,
    turn_number: int,
    region: str = "US-CA",
    jurisdiction: str = "US-CA",
    sequence: int = 0,
    now_fn: Optional[Callable[[], str]] = None,
    ai_system_id: str = "OBEXGATE",
) -> None:
    """
    Flip `transport.enabled` and emit the paired audit event (contract §1.2, §6).

    Fail-closed rules:
      - mutation_actor MUST be a valid role per role_resolver.validate_role.
      - mutation_basis MUST be non-empty and non-speculative.
      - No-op flips (new_state == prior_state) are REJECTED — callers who
        want to re-assert the current state explicitly should not call
        this function (every invocation emits).
    """
    _now = now_fn if now_fn is not None else _default_now

    if not isinstance(region, str) or not region.strip():
        raise ValueError(
            f"record_transport_state_change: region must be a non-empty "
            f"string per WQ-UNI-204; got {region!r}"
        )
    if not isinstance(jurisdiction, str) or not jurisdiction.strip():
        raise ValueError(
            f"record_transport_state_change: jurisdiction must be a "
            f"non-empty string per WQ-UNI-204; got {jurisdiction!r}"
        )
    if not isinstance(new_state, bool):
        raise ValueError(
            f"new_state must be bool; got {type(new_state).__name__}"
        )
    if not validate_role(mutation_actor):
        raise ValueError(
            f"mutation_actor {mutation_actor!r} is not a valid role per "
            f"knowledge/wiki/raw/role_descriptions.md (WQ-UNI-179)."
        )
    if not isinstance(mutation_basis, str) or not mutation_basis.strip():
        raise ValueError(
            f"mutation_basis must be a non-empty string; got {mutation_basis!r}"
        )
    if _is_speculative(mutation_basis):
        raise ValueError(
            f"mutation_basis contains speculative language "
            f"(contract §6.1 inherits WQ-UNI-197 §2.1): {mutation_basis!r}"
        )

    prior_state = bool(transport.enabled)
    if prior_state == new_state:
        raise ValueError(
            f"record_transport_state_change: new_state matches prior_state "
            f"({prior_state!r}) for transport_id {transport.transport_id!r}; "
            f"no-op flips are rejected (contract §1.2 — no silent disable)."
        )

    descriptor = transport.describe()
    timestamp = _now()

    # Flip the adapter's enabled flag. Per handoff constraints, dataclasses
    # are frozen but the Protocol's `enabled` attribute is a mutable adapter-
    # side instance attribute, not a dataclass field. This is the single
    # sanctioned mutation surface.
    transport.enabled = new_state

    event_type = (
        EventType.alert_transport_enabled.value
        if new_state
        else EventType.alert_transport_disabled.value
    )
    event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=event_type,
        payload={
            "transport_id": transport.transport_id,
            "adapter_kind": descriptor.adapter_kind,
            "mutation_actor": mutation_actor,
            "mutation_basis": mutation_basis,
            "prior_state": "enabled" if prior_state else "disabled",
            "new_state": "enabled" if new_state else "disabled",
            "timestamp": timestamp,
        },
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
    )


# ---------------------------------------------------------------------------
# Module-import registry load (contract §1.6 — fail-closed)
# ---------------------------------------------------------------------------

# Loaded once at module import. A missing or malformed registry file raises
# TransportRegistryError at import time, per contract §1.6. Adapter
# construction (build_transports_from_registry) is NOT performed at
# import-time because credential resolution is currently fail-closed; the
# registry's row-level validation (including wq_uni_192:// scheme and
# speculative-basis filters) fires at import regardless.
_REGISTRY_ENTRIES: List[Dict[str, Any]] = load_alert_transport_registry()


def get_registry_entries() -> List[Dict[str, Any]]:
    """Return a copy of the module-level loaded registry entries."""
    return [dict(row) for row in _REGISTRY_ENTRIES]


# ---------------------------------------------------------------------------
# Public exports
# ---------------------------------------------------------------------------

__all__ = [
    "ALERT_DELIVERY_UNCONFIRMED",
    "AlertDeliveryTransport",
    "AlertDeliveryAttempt",
    "AlertDeliveryUnconfirmedError",
    "TransportSendHandle",
    "TransportConfirmation",
    "TransportDescriptor",
    "TransportConfig",
    "TransportSendError",
    "TransportConfirmError",
    "TransportConfirmTimeout",
    "TransportRegistryError",
    "load_alert_transport_registry",
    "build_transports_from_registry",
    "dispatch_alert",
    "record_transport_state_change",
    "get_registry_entries",
]
