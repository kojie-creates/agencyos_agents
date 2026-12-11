"""Fail-closed denial schema (WQ-UNI-3299).

Eight canonical denial reasons. Every denial returned by the endpoint
agent conforms to this schema.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from src.protocols.runtime.agencyos_local.onboarding.modes import Mode


class DenialReason(str, Enum):
    PROXY_UNREACHABLE = "proxy-unreachable"
    PROXY_DENIED = "proxy-denied"
    PROXY_INVALID_RESPONSE = "proxy-invalid-response"
    OFFLINE_WITH_FRESH_CACHE = "offline-with-fresh-cache"
    STALE_CACHE = "stale-cache"
    POLICY_INVALID = "policy-invalid"
    POLICY_REVOKED = "policy-revoked"
    PRIVACY_BOUNDARY_VIOLATION = "privacy-boundary-violation"


@dataclass(frozen=True)
class Denial:
    decision: str
    reason: DenialReason
    missing_authority_fields: tuple[str, ...]
    remediation_hint: str
    rule_id: Optional[str]
    evidence_digest: Optional[str]
    mode: Mode
    # WQ-ARCH-04: serialized §11 receipt + enforcement-state token, populated
    # only on a proxy deny (a real verdict). Degraded-state / invalid-response
    # denials have no verdict and leave these None.
    enforcement_state: Optional[str] = None
    receipt: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "decision": self.decision,
            "reason": self.reason.value,
            "missing_authority_fields": list(self.missing_authority_fields),
            "remediation_hint": self.remediation_hint,
            "rule_id": self.rule_id,
            "evidence_digest": self.evidence_digest,
            "mode": self.mode.value,
            "enforcement_state": self.enforcement_state,
            "receipt": self.receipt,
        }


def build_denial(
    reason: DenialReason,
    *,
    mode: Mode,
    remediation_hint: str,
    missing_authority_fields: tuple[str, ...] = (),
    rule_id: Optional[str] = None,
    evidence_digest: Optional[str] = None,
    enforcement_state: Optional[str] = None,
    receipt: Optional[dict] = None,
) -> Denial:
    """Construct a Denial with `decision='deny'` and a bounded reason."""
    if not isinstance(reason, DenialReason):
        raise TypeError(f"reason must be a DenialReason, got {type(reason).__name__}")
    return Denial(
        decision="deny",
        reason=reason,
        missing_authority_fields=tuple(missing_authority_fields),
        remediation_hint=remediation_hint,
        rule_id=rule_id,
        evidence_digest=evidence_digest,
        mode=mode,
        enforcement_state=enforcement_state,
        receipt=receipt,
    )
