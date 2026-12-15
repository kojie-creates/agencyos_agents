"""WQ-UNI-3358 — Expiry sweeper.

Walks a claim store, emits ``ClaimExpiredEvent`` rows when a claim's age
exceeds its per-kind ``window_days``, and emits ``ClaimEscalatedEvent`` rows
when an already-expired claim has remained past its ``grace_period_days``
without re-verification.

Both event kinds carry the ``policy_version`` used during the sweep so the
event ledger remains diffable across policy revisions (REQ-5).

Idempotency (REQ-3): a claim that is already in the ``expired`` state and
whose ``last_verified_at`` has not advanced since the last emitted expiry
event will NOT re-emit. Escalation events fire at most once per
(claim_id, target_severity) tuple.

The claim store contract is intentionally minimal — downstream tickets
(3355 et al.) can satisfy it with their concrete store.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable, List, Optional, Protocol

from .expiry_policy import (
    SEVERITY_ORDER,
    ExpiryPolicyStore,
    UnknownClaimKindError,
)


# ---------------------------------------------------------------------------
# Minimal claim contract (downstream stores must expose at least this surface)
# ---------------------------------------------------------------------------


@dataclass
class Claim:
    claim_id: str
    claim_kind: str
    last_verified_at: datetime
    status: str = "asserted"  # one of: asserted | published | expired | ...


class ClaimStore(Protocol):
    def iter_active_claims(self) -> Iterable[Claim]: ...


# ---------------------------------------------------------------------------
# Event records (REQ-3, REQ-4, REQ-5)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClaimExpiredEvent:
    claim_id: str
    claim_kind: str
    severity: str
    policy_version: str
    detected_at: datetime
    last_verified_at: datetime


@dataclass(frozen=True)
class ClaimEscalatedEvent:
    claim_id: str
    claim_kind: str
    prior_severity: str
    new_severity: str
    policy_version: str
    detected_at: datetime
    last_verified_at: datetime


# ---------------------------------------------------------------------------
# Severity helper
# ---------------------------------------------------------------------------


def _escalate(severity: str, notches: int) -> str:
    """Bump severity by ``notches``, capped at 'critical'."""
    try:
        idx = SEVERITY_ORDER.index(severity)
    except ValueError as exc:  # pragma: no cover - defensive; policy validator blocks this
        raise ValueError(f"unknown severity {severity!r}") from exc
    new_idx = min(idx + max(notches, 0), len(SEVERITY_ORDER) - 1)
    return SEVERITY_ORDER[new_idx]


# ---------------------------------------------------------------------------
# Sweeper
# ---------------------------------------------------------------------------


@dataclass
class _Emitted:
    """Per-claim memo of last emission, used for idempotency."""
    expired_at_verified: Optional[datetime] = None
    escalated_severities: set = field(default_factory=set)


class ExpirySweeper:
    """Drives one sweep pass over the claim store.

    ``clock`` is injectable for fake-clock tests (REQ-3).
    Unknown claim kinds are skipped (sweeper does not assert policy coverage);
    callers wanting strict mode can pass ``strict_unknown=True``.
    """

    def __init__(
        self,
        store: ClaimStore,
        policy: ExpiryPolicyStore,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        *,
        strict_unknown: bool = False,
    ) -> None:
        self._store = store
        self._policy = policy
        self._clock = clock
        self._strict_unknown = strict_unknown
        self._memo: dict[str, _Emitted] = {}

    def sweep(self) -> List[object]:
        """Run one sweep; return list of emitted events (expired + escalated)."""
        now = self._clock()
        emitted: List[object] = []

        for claim in self._store.iter_active_claims():
            try:
                window = self._policy.window_for(claim.claim_kind)
            except UnknownClaimKindError:
                if self._strict_unknown:
                    raise
                continue

            age = now - claim.last_verified_at
            if age <= timedelta(days=window):
                # Reset memo if claim was re-verified after a prior expiry.
                memo = self._memo.get(claim.claim_id)
                if memo and memo.expired_at_verified is not None \
                        and claim.last_verified_at > memo.expired_at_verified:
                    self._memo.pop(claim.claim_id, None)
                continue

            memo = self._memo.setdefault(claim.claim_id, _Emitted())

            # Idempotent expiry emission (REQ-3).
            already_emitted = (
                memo.expired_at_verified is not None
                and memo.expired_at_verified == claim.last_verified_at
            )
            base_severity = self._policy.severity_for(claim.claim_kind)
            if not already_emitted:
                emitted.append(ClaimExpiredEvent(
                    claim_id=claim.claim_id,
                    claim_kind=claim.claim_kind,
                    severity=base_severity,
                    policy_version=self._policy.version,
                    detected_at=now,
                    last_verified_at=claim.last_verified_at,
                ))
                memo.expired_at_verified = claim.last_verified_at

            # Escalation (REQ-4): expired AND past grace -> bump severity.
            grace = self._policy.grace_for(claim.claim_kind)
            if age > timedelta(days=window + grace):
                step = self._policy.escalation_step_for(claim.claim_kind)
                new_severity = _escalate(base_severity, step)
                if new_severity != base_severity and new_severity not in memo.escalated_severities:
                    emitted.append(ClaimEscalatedEvent(
                        claim_id=claim.claim_id,
                        claim_kind=claim.claim_kind,
                        prior_severity=base_severity,
                        new_severity=new_severity,
                        policy_version=self._policy.version,
                        detected_at=now,
                        last_verified_at=claim.last_verified_at,
                    ))
                    memo.escalated_severities.add(new_severity)

        return emitted
