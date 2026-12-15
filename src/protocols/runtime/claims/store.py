"""WQ-UNI-3352 REQ-1: claim_store — registry of tracked public claims.

A registered ``Claim`` is the minimal envelope the drift monitor (3352)
and expiry sweeper (3358) need: an identifier, a kind, an evidence
locator that can be resolved to a current runtime value, the value the
claim asserts, and the timestamp of the last verification.

This module intentionally stops at the smallest surface that satisfies
REQ-1 and unblocks 3358. Richer claim lifecycle (revisions, status,
surfaces) is deferred to the broader cluster work — see
``cluster_4b_claim_honesty_unified_architect_design.md`` §4.1.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterator, Optional


class ValidationError(ValueError):
    """Raised when a Claim fails registration validation."""


class UnknownClaimError(KeyError):
    """Raised when a referenced claim_id is not in the store."""


@dataclass
class Claim:
    """Minimal claim envelope for drift + expiry workflows."""

    claim_id: str
    claim_kind: str
    last_verified_at: datetime
    evidence_locator: Any
    asserted_runtime_value: Any = None

    def __post_init__(self) -> None:
        if not self.claim_id:
            raise ValidationError("claim_id must be non-empty")
        if not self.claim_kind:
            raise ValidationError("claim_kind must be non-empty")
        if self.evidence_locator is None:
            raise ValidationError("evidence_locator must be provided")
        if not isinstance(self.last_verified_at, datetime):
            raise ValidationError("last_verified_at must be a datetime")


class ClaimStore:
    """Thread-safe in-memory registry of tracked public claims."""

    def __init__(self) -> None:
        self._claims: dict[str, Claim] = {}
        self._lock = threading.Lock()

    def register_claim(
        self,
        claim_id: str,
        claim_kind: str,
        evidence_locator: Any,
        asserted_runtime_value: Any = None,
        last_verified_at: Optional[datetime] = None,
    ) -> Claim:
        """Register a new claim. Returns the stored ``Claim`` instance.

        ``evidence_locator`` is required (REQ-1); passing ``None`` raises
        :class:`ValidationError`.
        """
        if evidence_locator is None:
            raise ValidationError("evidence_locator must be provided")
        verified = last_verified_at or datetime.now(timezone.utc)
        claim = Claim(
            claim_id=claim_id,
            claim_kind=claim_kind,
            last_verified_at=verified,
            evidence_locator=evidence_locator,
            asserted_runtime_value=asserted_runtime_value,
        )
        with self._lock:
            if claim_id in self._claims:
                raise ValidationError(f"claim_id already registered: {claim_id!r}")
            self._claims[claim_id] = claim
        return claim

    def get(self, claim_id: str) -> Claim:
        with self._lock:
            try:
                return self._claims[claim_id]
            except KeyError as exc:
                raise UnknownClaimError(claim_id) from exc

    def mark_verified(self, claim_id: str, when: datetime) -> None:
        with self._lock:
            if claim_id not in self._claims:
                raise UnknownClaimError(claim_id)
            self._claims[claim_id].last_verified_at = when

    def __contains__(self, claim_id: str) -> bool:
        with self._lock:
            return claim_id in self._claims

    def __iter__(self) -> Iterator[Claim]:
        with self._lock:
            return iter(list(self._claims.values()))

    def __len__(self) -> int:
        with self._lock:
            return len(self._claims)


# Module-level default store (analogous to other runtime registries).
claim_store = ClaimStore()


# ---------------------------------------------------------------------------
# WQ-UNI-3351 REQ-4 acceptance-gate bridge.
#
# The vocabulary drift detector keeps its own acceptance store
# (``runtime.claims.vocab_drift.VocabAcceptanceStore``) because its row
# shape (term + canonical_form_new + accepted_by) is unrelated to the
# claim envelope above. We re-export the access points here so callers
# treat the claims package as one acceptance-and-claim surface.
# ---------------------------------------------------------------------------

from src.protocols.runtime.claims.vocab_drift import (  # noqa: E402 (intentional late import)
    MissingAcceptanceError,
    VocabAcceptance,
    VocabAcceptanceStore,
    acceptance_store as vocab_acceptance_store,
)

__all__ = [
    "Claim",
    "ClaimStore",
    "UnknownClaimError",
    "ValidationError",
    "claim_store",
    "MissingAcceptanceError",
    "VocabAcceptance",
    "VocabAcceptanceStore",
    "vocab_acceptance_store",
]
