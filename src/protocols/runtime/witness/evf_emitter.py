"""WQ-UNI-3195: Witness primitive emission on EVF submit success.

Promotes the WQ-UNI-3038 ``evf_session.created_on_submit`` audit-log
line to a first-class Witness primitive with hash-chained testimony.
Anchors competitive moat #3 (tamper-evident audit) on the customer-
facing flow.

Tetrad authority:
  Deed       — EVF submit handler in ``runtime/evf/rest_api.py``.
  Witness    — this module (``emit_evf_submit_testimony``).
  Testimony  — ``EVFSubmitTestimony`` immutable record.
  Arbiter    — ``WitnessPersistenceProtocol.verify_chain`` (signature
               pinned; not implemented in 3195).

Failure isolation: emission MUST NOT mask submit success. All
exceptions are caught and surfaced as a structured event log
(``witness.evf.submit.emit_failed``); the calling submit handler
continues to return 200 to the customer.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Protocol


_log = logging.getLogger("runtime.witness.evf_emitter")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Genesis hash for a new chain. Literal 64-char zero string (NOT
# SHA-256 of the empty string). Pinned per architect design §4.
WITNESS_GENESIS_HASH: str = "0" * 64

# Chain-id prefix for EVF submits. One chain per customer.
EVF_CHAIN_PREFIX: str = "evf:"

# WQ-UNI-3198: Chain-id prefix for EVF draft saves. Separate chain
# per customer; coexists with submit chain.
EVF_DRAFT_CHAIN_PREFIX: str = "evf_draft:"


# ---------------------------------------------------------------------------
# Testimony record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EVFSubmitTestimony:
    """
    Immutable record of a successful EVF submit.

    Field semantics (per architect design §2):

    - ``session_id``         — runtime-resolved session UUID.
    - ``submission_id``      — submission UUID minted by the validator.
    - ``customer_id``        — opaque per-form UUID (Vercel-minted).
    - ``caller_org_id``      — org_id resolved via X-API-Key (3193);
                              ``None`` only on legacy un-auth paths.
    - ``composite_key``      — (session_reference, assessment_type,
                              session_date_of_intake) triple.
    - ``schema_id``          — EVF schema id used for validation.
    - ``prism_package_id``   — PRISM decision-package id; ``None`` when
                              the PRISM pipeline failed (caught + logged
                              by submit handler) but submit succeeded.
    - ``submitted_at``       — ISO-8601 UTC timestamp ("Z" suffix).
    - ``prior_chain_hash``   — 64-char hex digest of the preceding
                              record's ``chain_hash``, or
                              ``WITNESS_GENESIS_HASH`` for the first
                              record on a chain.
    """

    session_id: str
    submission_id: str
    customer_id: str
    caller_org_id: str | None
    composite_key: tuple[str, str, str]
    schema_id: str
    prism_package_id: str | None
    submitted_at: str
    prior_chain_hash: str


def _testimony_to_dict(t: EVFSubmitTestimony) -> dict[str, Any]:
    """Convert testimony to a JSON-serialisable dict (composite_key as list)."""
    return {
        "session_id": t.session_id,
        "submission_id": t.submission_id,
        "customer_id": t.customer_id,
        "caller_org_id": t.caller_org_id,
        "composite_key": list(t.composite_key),
        "schema_id": t.schema_id,
        "prism_package_id": t.prism_package_id,
        "submitted_at": t.submitted_at,
        "prior_chain_hash": t.prior_chain_hash,
    }


def canonical_bytes(t: EVFSubmitTestimony) -> bytes:
    """
    Canonical JSON encoding for hashing.

    Deterministic across runs: sorted keys, no whitespace, UTF-8.
    """
    return json.dumps(
        _testimony_to_dict(t),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def chain_hash(t: EVFSubmitTestimony) -> str:
    """SHA-256 hex digest of ``canonical_bytes(t)``. Seeds the next record."""
    return hashlib.sha256(canonical_bytes(t)).hexdigest()


# ---------------------------------------------------------------------------
# WQ-UNI-3198: Draft-saved testimony
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EVFDraftSavedTestimony:
    """Immutable record of a successful draft save (WQ-UNI-3198).

    Differences vs ``EVFSubmitTestimony``:
      - No ``submission_id`` (drafts have no submission).
      - No ``prism_package_id`` (PRISM doesn't run on drafts).
      - ``field_value_count`` — coarse signal of draft progress without
        exposing draft contents (PII firewall).
      - ``saved_at`` instead of ``submitted_at``.
    """

    session_id: str
    customer_id: str
    caller_org_id: str | None
    composite_key: tuple[str, str, str]
    schema_id: str
    field_value_count: int
    saved_at: str
    prior_chain_hash: str


def _draft_testimony_to_dict(t: EVFDraftSavedTestimony) -> dict[str, Any]:
    return {
        "session_id": t.session_id,
        "customer_id": t.customer_id,
        "caller_org_id": t.caller_org_id,
        "composite_key": list(t.composite_key),
        "schema_id": t.schema_id,
        "field_value_count": t.field_value_count,
        "saved_at": t.saved_at,
        "prior_chain_hash": t.prior_chain_hash,
    }


def canonical_bytes_for_draft(t: EVFDraftSavedTestimony) -> bytes:
    """Canonical JSON encoding for hashing draft testimony."""
    return json.dumps(
        _draft_testimony_to_dict(t),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def chain_hash_for_draft(t: EVFDraftSavedTestimony) -> str:
    """SHA-256 hex digest of ``canonical_bytes_for_draft(t)``."""
    return hashlib.sha256(canonical_bytes_for_draft(t)).hexdigest()


def _recompute_chain_hash(testimony: Any) -> str:
    """Polymorphic dispatch — pick the right hash function per testimony class.

    Used by ``verify_chain`` implementations to support multiple testimony
    types on a single persistence adapter (WQ-UNI-3198).
    """
    if isinstance(testimony, EVFDraftSavedTestimony):
        return chain_hash_for_draft(testimony)
    return chain_hash(testimony)


# ---------------------------------------------------------------------------
# Persistence protocol
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChainVerificationResult:
    """Result of replaying a Witness chain (Arbiter side)."""

    chain_id: str
    verified_count: int
    first_break_index: int | None  # 1-based sequence_no; None if all OK.
    break_reason: str | None       # 'hash_mismatch'|'sequence_gap'|'genesis_corrupt'|None


class WitnessPersistenceProtocol(Protocol):
    """
    Pluggable Witness persistence adapter.

    Implementations (see ``InMemoryWitnessPersistence``,
    ``SupabaseWitnessPersistence``) handle chain head lookup,
    monotonic ``sequence_no`` allocation, and testimony storage.
    """

    def get_chain_head(self, chain_id: str) -> tuple[int, str]:
        """
        Return ``(next_sequence_no, prior_chain_hash)`` for ``chain_id``.

        Empty chain returns ``(1, WITNESS_GENESIS_HASH)``.
        """
        ...

    def append_testimony(
        self,
        *,
        chain_id: str,
        sequence_no: int,
        testimony: EVFSubmitTestimony,
        record_chain_hash: str,
    ) -> None:
        """
        Persist a single testimony record.

        Implementations MAY raise on UNIQUE-constraint conflict
        (``chain_id``, ``sequence_no``) so the caller can retry with a
        fresh chain head. Implementations MUST NOT silently drop.
        """
        ...

    def verify_chain(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> ChainVerificationResult:
        """
        Replay the chain and verify each ``prior_chain_hash`` matches the
        recomputed ``chain_hash`` of the preceding payload.

        ``since`` is an optional ISO-8601 lower-bound on
        ``submitted_at`` — implementations MAY filter or MAY ignore.
        """
        ...


# ---------------------------------------------------------------------------
# In-memory persistence (default for tests + no-network fallback)
# ---------------------------------------------------------------------------


class InMemoryWitnessPersistence:
    """
    In-memory, thread-safe ``WitnessPersistenceProtocol`` impl. Used by
    tests and as a default when no external adapter is wired. Records
    are kept in process memory; nothing is written to disk.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # chain_id -> list[(sequence_no, testimony, chain_hash)]
        self._chains: dict[str, list[tuple[int, EVFSubmitTestimony, str]]] = {}

    def get_chain_head(self, chain_id: str) -> tuple[int, str]:
        with self._lock:
            entries = self._chains.get(chain_id, ())
            if not entries:
                return (1, WITNESS_GENESIS_HASH)
            last_seq, _, last_hash = entries[-1]
            return (last_seq + 1, last_hash)

    def append_testimony(
        self,
        *,
        chain_id: str,
        sequence_no: int,
        testimony: EVFSubmitTestimony,
        record_chain_hash: str,
    ) -> None:
        with self._lock:
            entries = self._chains.setdefault(chain_id, [])
            if entries and entries[-1][0] >= sequence_no:
                raise ValueError(
                    f"sequence_no {sequence_no} already taken on chain {chain_id!r}"
                )
            entries.append((sequence_no, testimony, record_chain_hash))

    def get_chain_records(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return raw record payloads for ``chain_id`` as the JSON shape used
        by the Arbiter caller surface (WQ-UNI-3197).

        Records are sorted by ``sequence_no`` ascending. ``since`` is an
        ISO-8601 lower-bound on ``submitted_at``; non-matching rows are
        excluded entirely (no chain-continuity bookkeeping happens here —
        callers needing replay must use ``verify_chain``).
        """
        with self._lock:
            entries = list(self._chains.get(chain_id, ()))
        out: list[dict[str, Any]] = []
        for seq, testimony, record_hash in entries:
            ts_field = (
                testimony.saved_at
                if isinstance(testimony, EVFDraftSavedTestimony)
                else testimony.submitted_at
            )
            if since is not None and ts_field < since:
                continue
            base = {
                "sequence_no": seq,
                "chain_hash": record_hash,
                "prior_chain_hash": testimony.prior_chain_hash,
                "composite_key": list(testimony.composite_key),
                "customer_id": testimony.customer_id,
                "caller_org_id": testimony.caller_org_id,
                "session_id": testimony.session_id,
                "schema_id": testimony.schema_id,
            }
            if isinstance(testimony, EVFDraftSavedTestimony):
                base["saved_at"] = testimony.saved_at
                base["field_value_count"] = testimony.field_value_count
            else:
                base["submitted_at"] = testimony.submitted_at
                base["submission_id"] = testimony.submission_id
                base["prism_package_id"] = testimony.prism_package_id
            out.append(base)
        return out

    def verify_chain(
        self,
        chain_id: str,
        *,
        since: str | None = None,
    ) -> ChainVerificationResult:
        with self._lock:
            entries = list(self._chains.get(chain_id, ()))
        if not entries:
            return ChainVerificationResult(
                chain_id=chain_id,
                verified_count=0,
                first_break_index=None,
                break_reason=None,
            )
        prev_hash = WITNESS_GENESIS_HASH
        verified = 0
        for seq, testimony, recorded_hash in entries:
            ts_field = (
                testimony.saved_at
                if isinstance(testimony, EVFDraftSavedTestimony)
                else testimony.submitted_at
            )
            if since is not None and ts_field < since:
                # Skip historical records — but still update prev_hash to
                # the recorded hash so the chain stays continuous.
                prev_hash = recorded_hash
                continue
            if testimony.prior_chain_hash != prev_hash:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="hash_mismatch",
                )
            recomputed = _recompute_chain_hash(testimony)
            if recomputed != recorded_hash:
                return ChainVerificationResult(
                    chain_id=chain_id,
                    verified_count=verified,
                    first_break_index=seq,
                    break_reason="genesis_corrupt"
                    if seq == 1
                    else "hash_mismatch",
                )
            verified += 1
            prev_hash = recorded_hash
        # Sequence-gap detection.
        expected = list(range(1, len(entries) + 1))
        actual = [seq for seq, _, _ in entries]
        if actual != expected:
            return ChainVerificationResult(
                chain_id=chain_id,
                verified_count=verified,
                first_break_index=actual[0]
                if actual[0] != 1
                else next(
                    a for a, e in zip(actual, expected) if a != e
                ),
                break_reason="sequence_gap",
            )
        return ChainVerificationResult(
            chain_id=chain_id,
            verified_count=verified,
            first_break_index=None,
            break_reason=None,
        )


# ---------------------------------------------------------------------------
# Public emitter
# ---------------------------------------------------------------------------


def now_iso8601_z() -> str:
    """Current UTC time as ISO-8601 with milliseconds and ``Z`` suffix."""
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def emit_evf_submit_testimony(
    *,
    persistence: WitnessPersistenceProtocol | None,
    session_id: str,
    submission_id: str,
    customer_id: str,
    caller_org_id: str | None,
    composite_key: tuple[str, str, str],
    schema_id: str,
    prism_package_id: str | None,
    submitted_at: str | None = None,
) -> str | None:
    """
    Emit a Witness primitive for a successful EVF submit.

    Builds the ``EVFSubmitTestimony`` record, computes the chain hash,
    and persists via the provided adapter. Returns the record's
    ``chain_hash`` on success, ``None`` on persistence failure.

    **Failure isolation contract** (mirrors WQ-UNI-3137 persist site):
    this function NEVER raises. All persistence errors are caught and
    surfaced as a structured event log
    (``witness.evf.submit.emit_failed``). The calling submit handler
    continues to return 200 to the customer regardless.

    When ``persistence`` is ``None`` (no adapter wired), the call is a
    no-op and returns ``None`` without logging.
    """
    if persistence is None:
        return None

    chain_id = f"{EVF_CHAIN_PREFIX}{customer_id}"
    submitted_ts = submitted_at or now_iso8601_z()

    try:
        sequence_no, prior_hash = persistence.get_chain_head(chain_id)
        testimony = EVFSubmitTestimony(
            session_id=session_id,
            submission_id=submission_id,
            customer_id=customer_id,
            caller_org_id=caller_org_id,
            composite_key=tuple(composite_key),
            schema_id=schema_id,
            prism_package_id=prism_package_id,
            submitted_at=submitted_ts,
            prior_chain_hash=prior_hash,
        )
        record_hash = chain_hash(testimony)
        persistence.append_testimony(
            chain_id=chain_id,
            sequence_no=sequence_no,
            testimony=testimony,
            record_chain_hash=record_hash,
        )
        _log.info(
            "witness.evf.submit.emitted",
            extra={
                "event_kind": "witness.evf.submit.emitted",
                "chain_id": chain_id,
                "sequence_no": sequence_no,
                "session_id": session_id,
                "chain_hash": record_hash,
            },
        )
        return record_hash
    except BaseException as exc:  # noqa: BLE001 — failure isolation contract
        _log.exception(
            "witness.evf.submit.emit_failed",
            extra={
                "event_kind": "witness.evf.submit.emit_failed",
                "chain_id": chain_id,
                "session_id": session_id,
                "exception_class": type(exc).__name__,
            },
        )
        return None


# ---------------------------------------------------------------------------
# WQ-UNI-3198: Draft-saved emitter
# ---------------------------------------------------------------------------


def emit_evf_draft_testimony(
    *,
    persistence: WitnessPersistenceProtocol | None,
    session_id: str,
    customer_id: str,
    caller_org_id: str | None,
    composite_key: tuple[str, str, str],
    schema_id: str,
    field_value_count: int,
    saved_at: str | None = None,
) -> str | None:
    """Emit a Witness primitive for a successful draft save.

    Mirrors ``emit_evf_submit_testimony`` failure-isolation contract:
    NEVER raises. Persistence errors are caught and surfaced via
    ``witness.evf.draft.emit_failed`` structured log.

    Returns the record's ``chain_hash`` on success, ``None`` on
    persistence failure or when ``persistence`` is ``None`` (no-op).
    """
    if persistence is None:
        return None

    chain_id = f"{EVF_DRAFT_CHAIN_PREFIX}{customer_id}"
    saved_ts = saved_at or now_iso8601_z()

    try:
        sequence_no, prior_hash = persistence.get_chain_head(chain_id)
        testimony = EVFDraftSavedTestimony(
            session_id=session_id,
            customer_id=customer_id,
            caller_org_id=caller_org_id,
            composite_key=tuple(composite_key),
            schema_id=schema_id,
            field_value_count=field_value_count,
            saved_at=saved_ts,
            prior_chain_hash=prior_hash,
        )
        record_hash = chain_hash_for_draft(testimony)
        persistence.append_testimony(
            chain_id=chain_id,
            sequence_no=sequence_no,
            testimony=testimony,
            record_chain_hash=record_hash,
        )
        _log.info(
            "witness.evf.draft.emitted",
            extra={
                "event_kind": "witness.evf.draft.emitted",
                "chain_id": chain_id,
                "sequence_no": sequence_no,
                "session_id": session_id,
                "chain_hash": record_hash,
            },
        )
        return record_hash
    except BaseException as exc:  # noqa: BLE001 — failure isolation contract
        _log.exception(
            "witness.evf.draft.emit_failed",
            extra={
                "event_kind": "witness.evf.draft.emit_failed",
                "chain_id": chain_id,
                "session_id": session_id,
                "exception_class": type(exc).__name__,
            },
        )
        return None
