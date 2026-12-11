"""WQ-UNI-3548-CHILD-09b: Witness primitive emission on governed-action finalization.

Promotes the per-decision orchestration event (already trace_id + tenant_id
bearing) to a first-class Witness primitive with hash-chained testimony.
Anchors competitive moat #3 (tamper-evident audit) on the governed-action
flow — complementing the EVF-submit chain (WQ-UNI-3195).

Tetrad authority:
  Deed       — compliance orchestrator decision finalization.
  Witness    — this module (``GovernedActionEmitter.emit``).
  Testimony  — ``GovernedActionTestimony`` immutable record.
  Arbiter    — ``WitnessGovernedActionPersistenceProtocol.verify_chain``.

Failure isolation: emission MUST NOT mask decision finalization. All
exceptions are caught + structured-event-logged
(``witness.governed_action.emit_failed``); the calling orchestrator
continues to return its decision.

See team/handoffs/WQ-UNI-3553_architect_design.md and
team/handoffs/WQ-UNI-3548-CHILD-09b_architect_design.md for full design.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from dataclasses import dataclass
from typing import Any, Protocol

from src.protocols.runtime.witness.evf_emitter import (
    WITNESS_GENESIS_HASH,
    ChainVerificationResult,
)


_log = logging.getLogger("runtime.witness.governed_action_emitter")


# Chain-id prefix for governed actions. One chain per tenant.
GOVERNED_ACTION_CHAIN_PREFIX: str = "governed_action:"


@dataclass(frozen=True)
class GovernedActionTestimony:
    """Immutable record of a finalised governed-action decision.

    Field semantics:

    - ``trace_id``               — canonical decision trace identifier
                                  (matches CausalTraceRecord.trace_id and
                                  orchestration event record.trace_id).
                                  Stored at top of payload so by-trace
                                  lookup is a single jsonb predicate.
    - ``decision_id``            — event_log event_id (mintable post-append);
                                  ``None`` when the emit hook fires before
                                  the event_id is known.
    - ``tenant_id``              — tenant under which the decision was made.
    - ``turn_number``            — execution turn.
    - ``sequence``               — monotonic within turn.
    - ``overall_state``          — aggregated compliance verdict label.
    - ``selected_framework_ids`` — frameworks evaluated for this decision.
    - ``region``                 — region label or ``None``.
    - ``jurisdiction``           — jurisdiction label or ``None``.
    - ``decided_at``             — ISO-8601 UTC timestamp ("Z" suffix).
    - ``prior_chain_hash``       — 64-char hex digest of preceding record's
                                  ``chain_hash``, or ``WITNESS_GENESIS_HASH``
                                  for the first record on the chain.
    """

    trace_id: str
    decision_id: str | None
    tenant_id: str
    turn_number: int
    sequence: int
    overall_state: str
    selected_framework_ids: list[str]
    region: str | None
    jurisdiction: str | None
    decided_at: str
    prior_chain_hash: str


def _testimony_to_dict(t: GovernedActionTestimony) -> dict[str, Any]:
    """Convert testimony to a JSON-serialisable dict.

    ``selected_framework_ids`` serialised as list (already a list at the
    dataclass level; copied here for canonical-bytes determinism).
    """
    return {
        "trace_id": t.trace_id,
        "decision_id": t.decision_id,
        "tenant_id": t.tenant_id,
        "turn_number": t.turn_number,
        "sequence": t.sequence,
        "overall_state": t.overall_state,
        "selected_framework_ids": list(t.selected_framework_ids),
        "region": t.region,
        "jurisdiction": t.jurisdiction,
        "decided_at": t.decided_at,
        "prior_chain_hash": t.prior_chain_hash,
    }


def canonical_bytes(t: GovernedActionTestimony) -> bytes:
    """Canonical JSON encoding for hashing.

    Deterministic across runs: sorted keys, no whitespace, UTF-8.
    """
    return json.dumps(
        _testimony_to_dict(t),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def chain_hash(t: GovernedActionTestimony) -> str:
    """SHA-256 hex digest of ``canonical_bytes(t)``. Seeds the next record."""
    return hashlib.sha256(canonical_bytes(t)).hexdigest()


class WitnessGovernedActionPersistenceProtocol(Protocol):
    """Pluggable persistence adapter for governed-action chains."""

    def get_chain_head(self, chain_id: str) -> tuple[int, str]:
        """Return ``(next_sequence_no, prior_chain_hash)`` for ``chain_id``.

        Empty chain returns ``(1, WITNESS_GENESIS_HASH)``.
        """
        ...

    def append_testimony(
        self,
        *,
        chain_id: str,
        sequence_no: int,
        testimony: GovernedActionTestimony,
        record_chain_hash: str,
    ) -> None:
        """Persist a single testimony record.

        MAY raise on UNIQUE-constraint conflict; MUST NOT silently drop.
        """
        ...

    def get_chain_records(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return raw record payloads sorted by ``sequence_no`` ascending."""
        ...

    def verify_chain(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> ChainVerificationResult:
        """Replay the chain and verify each ``prior_chain_hash`` matches
        the recomputed ``chain_hash`` of the preceding payload."""
        ...

    def find_chain_by_trace(
        self,
        trace_id: str,
    ) -> tuple[str | None, list[dict[str, Any]]]:
        """Return ``(chain_id, records)`` for the chain whose payload
        ``trace_id`` matches. Returns ``(None, [])`` on no match.

        Implementations MAY warn if >1 chain matches (would indicate a
        bug — trace_ids must be unique across tenants in practice)."""
        ...


class InMemoryWitnessGovernedActionPersistence:
    """In-memory, thread-safe persistence. Default for tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # chain_id -> list[(sequence_no, testimony, chain_hash)]
        self._chains: dict[
            str, list[tuple[int, GovernedActionTestimony, str]]
        ] = {}

    def get_chain_head(self, chain_id: str) -> tuple[int, str]:
        with self._lock:
            rows = self._chains.get(chain_id, [])
            if not rows:
                return (1, WITNESS_GENESIS_HASH)
            seq, _testimony, ch = rows[-1]
            return (seq + 1, ch)

    def append_testimony(
        self,
        *,
        chain_id: str,
        sequence_no: int,
        testimony: GovernedActionTestimony,
        record_chain_hash: str,
    ) -> None:
        with self._lock:
            rows = self._chains.setdefault(chain_id, [])
            if rows and rows[-1][0] >= sequence_no:
                raise ValueError(
                    f"sequence_no {sequence_no} not monotonic for {chain_id}"
                )
            rows.append((sequence_no, testimony, record_chain_hash))

    def get_chain_records(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._chains.get(chain_id, []))
        out: list[dict[str, Any]] = []
        for seq, t, ch in rows:
            if since is not None and t.decided_at < since:
                continue
            out.append({
                "sequence_no": seq,
                "chain_hash": ch,
                "prior_chain_hash": t.prior_chain_hash,
                "trace_id": t.trace_id,
                "decision_id": t.decision_id,
                "tenant_id": t.tenant_id,
                "turn_number": t.turn_number,
                "sequence": t.sequence,
                "overall_state": t.overall_state,
                "selected_framework_ids": list(t.selected_framework_ids),
                "region": t.region,
                "jurisdiction": t.jurisdiction,
                "decided_at": t.decided_at,
            })
        return out

    def verify_chain(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> ChainVerificationResult:
        with self._lock:
            rows = list(self._chains.get(chain_id, []))
        if not rows:
            return ChainVerificationResult(
                chain_id=chain_id,
                verified_count=0,
                first_break_index=None,
                break_reason=None,
            )
        prev_hash = WITNESS_GENESIS_HASH
        verified = 0
        expected_seq = 1
        for seq, t, ch in rows:
            if since is not None and t.decided_at < since:
                expected_seq += 1
                prev_hash = ch
                continue
            if seq != expected_seq:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="sequence_gap",
                )
            if t.prior_chain_hash != prev_hash:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="hash_mismatch",
                )
            recomputed = chain_hash(t)
            if recomputed != ch:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason=(
                        "genesis_corrupt" if seq == 1 else "hash_mismatch"
                    ),
                )
            verified += 1
            prev_hash = ch
            expected_seq += 1
        return ChainVerificationResult(
            chain_id=chain_id,
            verified_count=verified,
            first_break_index=None,
            break_reason=None,
        )

    def find_chain_by_trace(
        self,
        trace_id: str,
    ) -> tuple[str | None, list[dict[str, Any]]]:
        with self._lock:
            matching_chain: str | None = None
            for chain_id, rows in self._chains.items():
                for _seq, t, _ch in rows:
                    if t.trace_id == trace_id:
                        if matching_chain is None:
                            matching_chain = chain_id
                        elif matching_chain != chain_id:
                            _log.warning(
                                "find_chain_by_trace.multiple_chains_match",
                                extra={
                                    "trace_id": trace_id,
                                    "chain_a": matching_chain,
                                    "chain_b": chain_id,
                                },
                            )
                        break
            if matching_chain is None:
                return (None, [])
        return (matching_chain, self.get_chain_records(matching_chain))


class GovernedActionEmitter:
    """Builds and appends ``GovernedActionTestimony`` per decision.

    Failure-isolated: all exceptions caught + structured-event-logged.
    Caller (orchestrator) must not propagate.
    """

    def __init__(
        self,
        persistence: WitnessGovernedActionPersistenceProtocol,
    ) -> None:
        self._persistence = persistence
        self._lock = threading.Lock()

    def emit(
        self,
        *,
        trace_id: str,
        tenant_id: str,
        turn_number: int,
        sequence: int,
        overall_state: str,
        selected_framework_ids: list[str],
        region: str | None,
        jurisdiction: str | None,
        decided_at: str,
        decision_id: str | None = None,
    ) -> None:
        """Build testimony, resolve chain head, persist.

        Atomic per call under self._lock to serialise chain-head reads vs
        appends within a single process; cross-process race resolution
        relies on the table-level UNIQUE(chain_id, sequence_no) constraint
        and a single retry on conflict.
        """
        try:
            chain_id = f"{GOVERNED_ACTION_CHAIN_PREFIX}{tenant_id}"
            with self._lock:
                seq_no, prior_hash = self._persistence.get_chain_head(chain_id)
                testimony = GovernedActionTestimony(
                    trace_id=trace_id,
                    decision_id=decision_id,
                    tenant_id=tenant_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    overall_state=overall_state,
                    selected_framework_ids=list(selected_framework_ids),
                    region=region,
                    jurisdiction=jurisdiction,
                    decided_at=decided_at,
                    prior_chain_hash=prior_hash,
                )
                record_hash = chain_hash(testimony)
                self._persistence.append_testimony(
                    chain_id=chain_id,
                    sequence_no=seq_no,
                    testimony=testimony,
                    record_chain_hash=record_hash,
                )
        except Exception as exc:  # noqa: BLE001 — failure isolation
            _log.exception(
                "witness.governed_action.emit_failed",
                extra={
                    "trace_id": trace_id,
                    "tenant_id": tenant_id,
                    "exception_class": type(exc).__name__,
                },
            )
