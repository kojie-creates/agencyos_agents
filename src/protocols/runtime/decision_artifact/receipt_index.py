"""WQ-UNI-3349: Trust Receipt Index Query Surface.

In-memory index for querying TrustReceipt records by multiple dimensions:
  decision_id, action_id, action_type, mode, boundary_state, evidence origin,
  coverage state, identity tier, gap status, and time window.

Design:
  - Wraps DecisionArtifactStore or accepts a list of TrustReceipt dicts.
  - Pure query layer: does not mutate stored receipts.
  - Preserves simulation/production distinction.
  - Never silently hides degraded or disputed receipts.

Usage::

    index = ReceiptIndex()
    index.index_receipts(receipt_list)

    # Query
    results = index.query(mode="gate")
    results = index.query(boundary_state="block", producer="production")
    results = index.query(action_type="override_request", time_from="2026-01-01T00:00:00Z")
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


# ---------------------------------------------------------------------------
# Query filters
# ---------------------------------------------------------------------------


@dataclass
class ReceiptQuery:
    """Filter specification for receipt queries.

    All fields are optional. When multiple fields are set, they are combined
    with AND semantics. Empty query returns all receipts.
    """

    # Identity
    decision_id: str | None = None
    action_id: str | None = None
    action_type: str | None = None
    receipt_id: str | None = None
    trace_id: str | None = None

    # Governance mode
    mode: str | None = None          # "observe" | "warn" | "gate"
    boundary_state: str | None = None  # e.g. "block", "approve", "deny"
    coverage_mode: str | None = None   # "full" | "partial" | "degraded"

    # Outcome
    decision_outcome: str | None = None
    outcome_reason: str | None = None  # DecisionOutcomeReason value

    # Production vs simulation
    producer: str | None = None       # "production" or "simulation"

    # Time window (ISO8601)
    time_from: str | None = None
    time_to: str | None = None

    # Claim entitlements
    has_entitlement: str | None = None  # e.g. "evaluated", "enforced", "blocked"

    # Gap / degraded
    has_gap: bool | None = None         # True = outcome_reason present or overdue_observe
    is_degraded: bool | None = None     # True = coverage_mode == "degraded"

    # Provider visibility
    provider_id: str | None = None
    provider_mode: str | None = None    # "active", "degraded", "limited", "removed"


# ---------------------------------------------------------------------------
# Receipt Index
# ---------------------------------------------------------------------------


class ReceiptIndex:
    """In-memory index for dimensional trust receipt queries.

    Maintains a flat list of receipt dicts and provides filtered query.
    """

    def __init__(self) -> None:
        self._receipts: list[dict[str, Any]] = []
        # WQ-UNI-3355: ordered list of CorrectionReceipt instances. Stored
        # separately from trust receipts because the schemas differ; callers
        # register correction receipts via add_correction_receipt().
        self._correction_receipts: list[Any] = []
        # WQ-UNI-3367: ordered list of ValueReceipt instances. Kept separate
        # from trust + correction receipts; lookup by claim_kind preserves
        # issued_at ordering per REQ-4.
        self._value_receipts: list[Any] = []

    def index_receipts(self, receipts: list[dict[str, Any]]) -> None:
        """Replace index contents with a list of trust receipt dicts.

        Each dict should be from TrustReceipt.for_export() or to_dict().
        """
        self._receipts = list(receipts)

    def add_receipt(self, receipt: dict[str, Any]) -> None:
        """Add a single receipt to the index."""
        self._receipts.append(receipt)

    def clear(self) -> None:
        """Remove all receipts from the index."""
        self._receipts.clear()

    @property
    def count(self) -> int:
        """Return number of indexed receipts."""
        return len(self._receipts)

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def query(self, filter: ReceiptQuery | None = None) -> list[dict[str, Any]]:
        """Query the index with optional filters.

        Parameters:
            filter: ReceiptQuery with filter criteria. None or all-default
                    returns all receipts.

        Returns:
            List of matching receipt dicts. Never returns None.
        """
        if filter is None:
            return list(self._receipts)

        # Build predicate chain
        predicates: list[Callable[[dict[str, Any]], bool]] = []

        if filter.decision_id is not None:
            predicates.append(lambda r, v=filter.decision_id: r.get("decision_id") == v)
        if filter.action_id is not None:
            predicates.append(lambda r, v=filter.action_id: r.get("action_id") == v)
        if filter.action_type is not None:
            predicates.append(lambda r, v=filter.action_type: r.get("action_type") == v)
        if filter.receipt_id is not None:
            predicates.append(lambda r, v=filter.receipt_id: r.get("receipt_id") == v)
        if filter.trace_id is not None:
            predicates.append(lambda r, v=filter.trace_id: r.get("trace_id") == v)
        if filter.mode is not None:
            predicates.append(lambda r, v=filter.mode: r.get("mode") == v)
        if filter.boundary_state is not None:
            predicates.append(lambda r, v=filter.boundary_state: r.get("boundary_state") == v)
        if filter.coverage_mode is not None:
            predicates.append(lambda r, v=filter.coverage_mode: r.get("coverage_mode") == v)
        if filter.decision_outcome is not None:
            predicates.append(lambda r, v=filter.decision_outcome: r.get("decision_outcome") == v)
        if filter.outcome_reason is not None:
            predicates.append(lambda r, v=filter.outcome_reason: r.get("outcome_reason") == v)

        if filter.producer is not None:
            if filter.producer == "production":
                predicates.append(lambda r: r.get("production_event") is True and r.get("simulated") is False)
            elif filter.producer == "simulation":
                predicates.append(lambda r: r.get("simulated") is True)
            # "any" = no filter

        if filter.time_from is not None:
            predicates.append(lambda r, v=filter.time_from: _iso_gte(r.get("generated_at", ""), v))
        if filter.time_to is not None:
            predicates.append(lambda r, v=filter.time_to: _iso_lte(r.get("generated_at", ""), v))

        if filter.has_entitlement is not None:
            predicates.append(lambda r, v=filter.has_entitlement: v in (r.get("claim_entitlements") or []))

        if filter.has_gap is True:
            predicates.append(lambda r: r.get("outcome_reason") is not None or r.get("overdue_observe") is True)
        if filter.is_degraded is True:
            predicates.append(lambda r: r.get("coverage_mode") == "degraded")

        if filter.provider_id is not None:
            predicates.append(lambda r, v=filter.provider_id: (r.get("provider_visibility") or {}).get("provider_id") == v)
        if filter.provider_mode is not None:
            predicates.append(lambda r, v=filter.provider_mode: (r.get("provider_visibility") or {}).get("mode") == v)

        if not predicates:
            return list(self._receipts)

        results: list[dict[str, Any]] = []
        for r in self._receipts:
            if all(p(r) for p in predicates):
                results.append(r)
        return results

    # ------------------------------------------------------------------
    # Convenience query methods
    # ------------------------------------------------------------------

    def by_decision(self, decision_id: str) -> list[dict[str, Any]]:
        """Return receipts for a specific decision."""
        return self.query(ReceiptQuery(decision_id=decision_id))

    def by_mode(self, mode: str) -> list[dict[str, Any]]:
        """Return receipts with a specific mode."""
        return self.query(ReceiptQuery(mode=mode))

    def by_boundary_state(self, state: str) -> list[dict[str, Any]]:
        """Return receipts with a specific boundary_state."""
        return self.query(ReceiptQuery(boundary_state=state))

    def by_action_type(self, action_type: str) -> list[dict[str, Any]]:
        """Return receipts for a specific action type."""
        return self.query(ReceiptQuery(action_type=action_type))

    def by_outcome_reason(self, reason: str) -> list[dict[str, Any]]:
        """Return receipts with a specific outcome reason."""
        return self.query(ReceiptQuery(outcome_reason=reason))

    def degraded(self) -> list[dict[str, Any]]:
        """Return receipts with degraded coverage."""
        return self.query(ReceiptQuery(is_degraded=True))

    def with_gaps(self) -> list[dict[str, Any]]:
        """Return receipts with unresolved gaps or overdue observe."""
        return self.query(ReceiptQuery(has_gap=True))

    def production(self) -> list[dict[str, Any]]:
        """Return only production receipts."""
        return self.query(ReceiptQuery(producer="production"))

    def simulations(self) -> list[dict[str, Any]]:
        """Return only simulation receipts."""
        return self.query(ReceiptQuery(producer="simulation"))

    def by_provider(self, provider_id: str) -> list[dict[str, Any]]:
        """Return receipts associated with a specific provider."""
        return self.query(ReceiptQuery(provider_id=provider_id))

    # ------------------------------------------------------------------
    # WQ-UNI-3355: Correction receipt registry
    # ------------------------------------------------------------------

    def add_correction_receipt(self, receipt: Any) -> None:
        """Register a CorrectionReceipt for claim-id lookup.

        Insertion order is preserved; lookup_by_claim_id returns receipts in
        the order they were registered (chronological when callers register
        on issue).
        """
        if receipt is None:
            raise ValueError("receipt must not be None")
        if not getattr(receipt, "corrects_claim_id", None):
            raise ValueError("correction receipt missing corrects_claim_id")
        self._correction_receipts.append(receipt)

    # ------------------------------------------------------------------
    # WQ-UNI-3370: Runtime correction registry
    # ------------------------------------------------------------------

    def add_runtime_correction_receipt(self, receipt: Any) -> None:
        """Register a RuntimeCorrectionReceipt for decision-id lookup.

        Reuses ``_correction_receipts`` so claim-id lookup still finds runtime
        receipts (they inherit ``corrects_claim_id``). REQ-5 immutability is
        enforced via :meth:`delete_runtime_correction_receipt` which raises.
        """
        if receipt is None:
            raise ValueError("receipt must not be None")
        if not getattr(receipt, "corrects_decision_id", None):
            raise ValueError("runtime correction receipt missing corrects_decision_id")
        if not getattr(receipt, "corrects_claim_id", None):
            raise ValueError("runtime correction receipt missing corrects_claim_id")
        self._correction_receipts.append(receipt)

    def lookup_by_decision_id(self, decision_id: str) -> list[Any]:
        """Return runtime correction receipts targeting ``decision_id``.

        Ordered by ``issued_at`` ascending (REQ-4).
        """
        if not decision_id:
            return []
        matches = [
            r for r in self._correction_receipts
            if getattr(r, "corrects_decision_id", None) == decision_id
        ]
        matches.sort(key=lambda r: getattr(r, "issued_at", ""))
        return matches

    def delete_runtime_correction_receipt(self, receipt_id: str) -> None:
        """REQ-5: deletion is forbidden. Always raises ImmutableReceiptError.

        Supersession is performed by appending another RuntimeCorrectionReceipt
        whose ``superseded_by_decision_id`` points back to the new decision.
        """
        from .correction_receipt import ImmutableReceiptError

        raise ImmutableReceiptError(
            f"runtime correction receipt {receipt_id!r} is immutable; "
            "issue a superseding correction instead of deleting"
        )

    def supersession_chain(self, decision_id: str) -> list[Any]:
        """Return all receipts in the supersession chain for ``decision_id``.

        Starts from the earliest receipt targeting the decision and walks the
        ``superseded_by_decision_id`` pointers forward. A receipt with no
        ``superseded_by_decision_id`` terminates the chain.
        """
        chain: list[Any] = []
        seen: set[str] = set()
        current = decision_id
        while current and current not in seen:
            seen.add(current)
            receipts = self.lookup_by_decision_id(current)
            if not receipts:
                break
            chain.extend(receipts)
            next_id = getattr(receipts[-1], "superseded_by_decision_id", None)
            if not next_id:
                break
            current = next_id
        return chain

    def lookup_by_claim_id(self, claim_id: str) -> list[Any]:
        """Return correction receipts targeting the given claim_id.

        Results are returned in insertion order (chronological per REQ-3).
        Returns an empty list when no corrections have been registered for
        the claim.
        """
        if not claim_id:
            return []
        return [
            r for r in self._correction_receipts
            if getattr(r, "corrects_claim_id", None) == claim_id
        ]

    # ------------------------------------------------------------------
    # WQ-UNI-3367: Value receipt registry
    # ------------------------------------------------------------------

    def add_value_receipt(self, receipt: Any) -> None:
        """Register a ValueReceipt for claim-kind lookup.

        Raises ValueError when ``receipt`` is None or lacks ``claim_kind``.
        """
        if receipt is None:
            raise ValueError("receipt must not be None")
        if getattr(receipt, "claim_kind", None) is None:
            raise ValueError("value receipt missing claim_kind")
        self._value_receipts.append(receipt)

    def lookup_by_claim_kind(self, claim_kind: Any) -> list[Any]:
        """Return value receipts matching ``claim_kind``, ordered by issued_at.

        ``claim_kind`` may be the ClaimKind enum or its string value. Receipts
        with an unparsable ``issued_at`` sort last (preserves registration
        order among themselves).
        """
        if claim_kind is None:
            return []
        # Normalize to the enum's `.value` string for comparison.
        target = getattr(claim_kind, "value", claim_kind)
        matched = [
            (idx, r) for idx, r in enumerate(self._value_receipts)
            if getattr(getattr(r, "claim_kind", None), "value", None) == target
        ]

        def _sort_key(item: tuple[int, Any]) -> tuple[int, Any, int]:
            idx, r = item
            ts = getattr(r, "issued_at", "")
            try:
                return (0, _parse_iso(ts), idx)
            except (ValueError, TypeError, AttributeError):
                # Unparsable timestamps fall through to registration order.
                return (1, idx, idx)

        return [r for _, r in sorted(matched, key=_sort_key)]


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------


def _iso_gte(ts: str, threshold: str) -> bool:
    """Return True if ts >= threshold (ISO8601 comparison)."""
    try:
        return _parse_iso(ts) >= _parse_iso(threshold)
    except (ValueError, TypeError):
        return False


def _iso_lte(ts: str, threshold: str) -> bool:
    """Return True if ts <= threshold (ISO8601 comparison)."""
    try:
        return _parse_iso(ts) <= _parse_iso(threshold)
    except (ValueError, TypeError):
        return False


def _parse_iso(ts: str) -> datetime:
    """Parse ISO8601 string, handling 'Z' suffix."""
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))
