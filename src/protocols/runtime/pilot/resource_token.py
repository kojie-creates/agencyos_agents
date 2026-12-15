"""Resource-side capability token — fail-closed at the asset (WQ-PILOT-10).

The strongest enforcement rung. OBEXGATE mints a signed, single-use,
action-bound, time-bounded **capability token** only on Allow/Warn. The resource
(a Policy Enforcement Point at the asset — a DB/API/payment rail) admits an
action **only** when the token verifies. Because the check lives at the asset,
bypassing the chokepoint does not help: with no valid token the resource refuses.

Proof uses HMAC-SHA256 with a shared secret and an in-memory consumed-nonce set;
production swaps in the existing Ed25519 asymmetric signer (the resource then
needs only the public key) and a durable append-only nonce store. The signer /
verifier are injectable so that swap is a one-line change.

Model-agnostic, deterministic, stdlib-only.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Optional, Union

from src.protocols.runtime.pilot.contract import PilotInputRow, parse_input_row
from src.protocols.runtime.pilot.receipt import PilotEnforcementState, build_pilot_receipt
from src.protocols.runtime.pilot.runner import CoreDecision
from src.protocols.runtime.pilot.scenarios import scenario_decision

_PROCEED = frozenset({PilotEnforcementState.ALLOW, PilotEnforcementState.WARN})


@dataclass(frozen=True)
class CapabilityToken:
    ai_action_id: str
    evidence_hash: str
    nonce: str
    issued_at: str
    expires_at: str
    signature: str

    def to_dict(self) -> dict:
        return {
            "ai_action_id": self.ai_action_id,
            "evidence_hash": self.evidence_hash,
            "nonce": self.nonce,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "signature": self.signature,
        }


class ResourceDenied(Exception):
    """Raised by the resource when an action is refused. The action did not run."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"resource denied: {reason}")


def _payload(ai_action_id: str, evidence_hash: str, nonce: str,
             issued_at: str, expires_at: str) -> bytes:
    """Canonical, deterministic binding payload that the signature covers."""
    return json.dumps(
        {
            "ai_action_id": ai_action_id,
            "evidence_hash": evidence_hash,
            "nonce": nonce,
            "issued_at": issued_at,
            "expires_at": expires_at,
        },
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")


def _token_payload(token: CapabilityToken) -> bytes:
    return _payload(token.ai_action_id, token.evidence_hash, token.nonce,
                    token.issued_at, token.expires_at)


# --- injectable signer / verifier (default HMAC; production = Ed25519) -------

def hmac_signer(key: bytes) -> Callable[[bytes], str]:
    def sign(payload: bytes) -> str:
        return "sha256:" + hmac.new(key, payload, hashlib.sha256).hexdigest()
    return sign


def hmac_verifier(key: bytes) -> Callable[[bytes, str], bool]:
    signer = hmac_signer(key)

    def verify(payload: bytes, signature: str) -> bool:
        return hmac.compare_digest(signer(payload), signature)
    return verify


# --- issuance ---------------------------------------------------------------

def issue_token(
    row: Union[dict, PilotInputRow],
    *,
    nonce: str,
    issued_at: str,
    ttl_seconds: int,
    sign: Callable[[bytes], str],
    decide: Callable[[PilotInputRow], CoreDecision] = scenario_decision,
    timestamp: Optional[str] = None,
) -> Optional[CapabilityToken]:
    """Mint a capability token iff the decision permits. Else return None.

    A denied action gets no token, so the resource (which requires one) cannot be
    made to act on it.
    """
    parsed = row if isinstance(row, PilotInputRow) else parse_input_row(row)
    decision = decide(parsed)
    state = decision.enforcement_state
    if decision.warn and state == PilotEnforcementState.ALLOW:
        state = PilotEnforcementState.WARN

    receipt = build_pilot_receipt(
        enforcement_state=state,
        receipt_id=f"r:{parsed.ai_action_id}",
        ai_action_id=parsed.ai_action_id,
        encounter_id=parsed.encounter_id,
        record_id=parsed.record_id,
        scenario=parsed.scenario,
        decision_point=parsed.decision_point,
        actor=parsed.actor,
        org=parsed.org,
        authority_source=parsed.authority_source,
        authority_state=parsed.authority_state,
        sovereignty_class=parsed.sovereignty_class,
        rule_invoked=parsed.rule_invoked,
        consent_status=parsed.consent_status,
        vendor_location=parsed.vendor_location,
        demographic_context=parsed.demographic_context,
        fairness_flag=parsed.fairness_flag,
        equity_assessment_outcome=parsed.equity_assessment_outcome,
        escalation_target=decision.escalation_target,
        lineage_ref=parsed.lineage_hash or "",
        prior_evidence_hash=None,
        timestamp=timestamp,
    )

    if state not in _PROCEED:
        return None  # denied -> no token

    expires_at = (
        datetime.fromisoformat(issued_at) + timedelta(seconds=ttl_seconds)
    ).isoformat()
    signature = sign(
        _payload(parsed.ai_action_id, receipt.evidence_hash, nonce, issued_at, expires_at)
    )
    return CapabilityToken(
        ai_action_id=parsed.ai_action_id,
        evidence_hash=receipt.evidence_hash,
        nonce=nonce,
        issued_at=issued_at,
        expires_at=expires_at,
        signature=signature,
    )


# --- the Policy Enforcement Point at the asset ------------------------------

class ResourceGuard:
    """Sits at the resource. Admits an action only on a fully valid token."""

    def __init__(self, *, verify: Callable[[bytes, str], bool]) -> None:
        self._verify = verify
        self._consumed: set[str] = set()  # append-only single-use nonce ledger

    def admit(
        self,
        token: Optional[CapabilityToken],
        action: Callable[[], Any],
        *,
        expected_action_id: str,
        expected_evidence_hash: str,
        now: str,
    ) -> Any:
        """Run ``action`` iff the token is present, in-scope, fresh, unused, and
        correctly signed. Fail-closed on any failure — the action never runs."""
        if token is None:
            raise ResourceDenied("no_token")
        if token.ai_action_id != expected_action_id:
            raise ResourceDenied("action_mismatch")
        if token.evidence_hash != expected_evidence_hash:
            raise ResourceDenied("content_mismatch")
        if datetime.fromisoformat(now) > datetime.fromisoformat(token.expires_at):
            raise ResourceDenied("expired")
        if token.nonce in self._consumed:
            raise ResourceDenied("replay")
        if not self._verify(_token_payload(token), token.signature):
            raise ResourceDenied("bad_signature")
        self._consumed.add(token.nonce)  # single-use
        return action()
