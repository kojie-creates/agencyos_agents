"""Level 3 tool proxy client (WQ-UNI-3299).

Validates proxy responses against the architect-design contract. Treats any
nonconforming response as InvalidProxyResponse, which the agent maps to
``proxy-invalid-response`` denial.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Protocol


class InvalidProxyResponse(RuntimeError):
    """Raised when a proxy response fails schema validation."""


@dataclass(frozen=True)
class ProxyResponse:
    decision: str  # "permit" | "deny"
    evidence_block_ref: str
    rule_id: str
    reason: Optional[str] = None
    missing_authority_fields: tuple[str, ...] = ()
    remediation_hint: Optional[str] = None
    # WQ-ARCH-04: serialized §11 receipt + enforcement-state token carried on a
    # proxy deny so the custody evidence survives the boundary. Permit responses
    # leave these None (permit semantics unchanged).
    enforcement_state: Optional[str] = None
    receipt: Optional[dict] = None


_REQUIRED_PERMIT_KEYS = {"decision", "evidence_block_ref", "rule_id"}
# WQ-ARCH-04: a real proxy deny MUST carry the receipt + enforcement_state.
# A deny missing them is nonconforming -> InvalidProxyResponse -> the agent
# denies via PROXY_INVALID_RESPONSE (fail-closed; never receipt=None silently).
_REQUIRED_DENY_KEYS = _REQUIRED_PERMIT_KEYS | {"reason", "enforcement_state", "receipt"}


class ProxyTransport(Protocol):
    """Synchronous transport contract — wraps HTTP/IPC/etc."""

    def __call__(
        self, action_class: str, payload_ref: str, context: dict
    ) -> Optional[dict]:
        ...


class ProxyClient:
    """Pass-through client that validates and normalises proxy responses."""

    def __init__(self, transport: ProxyTransport) -> None:
        self._transport = transport
        self._last_contact_ts: Optional[str] = None

    @property
    def last_contact_ts(self) -> Optional[str]:
        return self._last_contact_ts

    def evaluate(
        self, action_class: str, payload_ref: str, context: dict
    ) -> ProxyResponse:
        try:
            raw = self._transport(action_class, payload_ref, context)
        except Exception as exc:  # transport failure = unreachable
            raise InvalidProxyResponse(f"transport error: {exc}") from exc
        if raw is None:
            raise InvalidProxyResponse("transport returned None")
        return _validate(raw, self._mark_contact)

    def _mark_contact(self, ts: str) -> None:
        self._last_contact_ts = ts


def _validate(raw: Any, mark_contact: Callable[[str], None]) -> ProxyResponse:
    if not isinstance(raw, dict):
        raise InvalidProxyResponse(f"response not a dict: {type(raw).__name__}")
    decision = raw.get("decision")
    if decision not in ("permit", "deny"):
        raise InvalidProxyResponse(f"invalid decision: {decision!r}")
    required = _REQUIRED_DENY_KEYS if decision == "deny" else _REQUIRED_PERMIT_KEYS
    missing = required - set(raw.keys())
    if missing:
        raise InvalidProxyResponse(f"missing required keys: {sorted(missing)}")
    if "contact_ts" in raw and isinstance(raw["contact_ts"], str):
        mark_contact(raw["contact_ts"])
    return ProxyResponse(
        decision=decision,
        evidence_block_ref=str(raw["evidence_block_ref"]),
        rule_id=str(raw["rule_id"]),
        reason=raw.get("reason"),
        missing_authority_fields=tuple(raw.get("missing_authority_fields") or ()),
        remediation_hint=raw.get("remediation_hint"),
        enforcement_state=raw.get("enforcement_state"),
        receipt=raw.get("receipt"),
    )
