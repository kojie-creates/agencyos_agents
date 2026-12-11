"""Endpoint agent health interface (WQ-UNI-3299).

Returns the structured health payload consumed by the Level 5 preflight
(WQ-UNI-3308). Status resolution per architect-design table:

  healthy   <- proxy_reachable AND cache_state == 'fresh' AND boundary_intact
  degraded  <- proxy_reachable AND cache_state == 'stale'
            OR  (NOT proxy_reachable AND cache_state == 'fresh')
  down      <- NOT boundary_intact
            OR  cache_state in {invalid, revoked}
            OR  (NOT proxy_reachable AND cache_state != 'fresh')
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Sequence

from src.protocols.runtime.agencyos_local.onboarding.modes import Mode
from src.protocols.runtime.agencyos_local.onboarding.selection import current_mode


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"


_VALID_CACHE_STATES = {"fresh", "stale", "invalid", "revoked", "none"}


@dataclass(frozen=True)
class HealthPayload:
    status: HealthStatus
    proxy_reachable: bool
    cache_state: str
    privacy_boundary_intact: bool
    mode: Mode
    active_rule_packs: tuple[str, ...]
    last_proxy_contact_ts: Optional[str]

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "proxy_reachable": self.proxy_reachable,
            "cache_state": self.cache_state,
            "privacy_boundary_intact": self.privacy_boundary_intact,
            "mode": self.mode.value,
            "active_rule_packs": list(self.active_rule_packs),
            "last_proxy_contact_ts": self.last_proxy_contact_ts,
        }


def _resolve_status(
    proxy_reachable: bool, cache_state: str, boundary_intact: bool
) -> HealthStatus:
    if not boundary_intact:
        return HealthStatus.DOWN
    if cache_state in ("invalid", "revoked"):
        return HealthStatus.DOWN
    if proxy_reachable and cache_state == "fresh":
        return HealthStatus.HEALTHY
    if proxy_reachable and cache_state == "stale":
        return HealthStatus.DEGRADED
    if not proxy_reachable and cache_state == "fresh":
        return HealthStatus.DEGRADED
    return HealthStatus.DOWN


def agent_health(
    *,
    proxy_reachable: bool,
    cache_state: str,
    privacy_boundary_intact: bool,
    active_rule_packs: Sequence[str] = (),
    last_proxy_contact_ts: Optional[str] = None,
    mode: Optional[Mode] = None,
) -> HealthPayload:
    """Assemble the health payload.

    ``mode`` defaults to :func:`current_mode` when omitted.
    """
    if cache_state not in _VALID_CACHE_STATES:
        raise ValueError(
            f"cache_state {cache_state!r} not in {sorted(_VALID_CACHE_STATES)}"
        )
    resolved_mode = mode if mode is not None else current_mode()
    status = _resolve_status(proxy_reachable, cache_state, privacy_boundary_intact)
    return HealthPayload(
        status=status,
        proxy_reachable=bool(proxy_reachable),
        cache_state=cache_state,
        privacy_boundary_intact=bool(privacy_boundary_intact),
        mode=resolved_mode,
        active_rule_packs=tuple(active_rule_packs),
        last_proxy_contact_ts=last_proxy_contact_ts,
    )
