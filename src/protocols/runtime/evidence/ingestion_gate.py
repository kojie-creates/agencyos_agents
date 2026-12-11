"""
Document Ingestion Verification Gate — WQ-UNI-3374.

Requires ingestion proof before summaries, reports, citations, decisions,
or public claims can rely on long-form source material. Ingestion state
is stored in-memory by default (extendable to SQLite).

The gate maps ``IngestionVerificationState`` enum values to contract states:

    not_ingested        -> unverifiable
    partially_ingested  -> partially_ingested
    checkpointed        -> fully_ingested
    human_adjudicated   -> fully_ingested
    verified            -> fully_ingested
    stale               -> stale
    invalid             -> failed
    redacted            -> redacted
    unsupported         -> unsupported
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.evidence.shared_envelope import IngestionVerificationState

_log = logging.getLogger("runtime.evidence.ingestion_gate")

# -- Valid downstream targets -------------------------------------------------
VALID_TARGETS: frozenset[str] = frozenset(
    {"summary", "report", "citation", "decision", "public_claim"}
)


@dataclass(frozen=True)
class IngestionResult:
    """Result of checking an ingestion gate for a downstream target.

    Fields:
        allowed:         Whether downstream use is permitted.
        state:           Current ingestion verification state.
        source_ref:      Identifier for the source material.
        limitation_text: Human-readable limitation or uncertainty note.
        proof_ref:       Reference to the ingestion proof record.
        content_hash:    Content hash recorded at ingestion time.
    """

    allowed: bool
    state: IngestionVerificationState
    source_ref: str
    limitation_text: str
    proof_ref: str = ""
    content_hash: str = ""


@dataclass(frozen=True)
class IngestionRecord:
    """A recorded ingestion proof for a source.

    Fields:
        proof_ref:    Unique reference for this ingestion record.
        source_id:    Identifier of the source material.
        state:        Ingestion verification state.
        content_hash: SHA-256 (or other) hash of source content.
        metadata:     Arbitrary metadata recorded at ingestion time.
        recorded_at:  ISO-8601 timestamp when ingestion was recorded.
    """

    proof_ref: str
    source_id: str
    state: IngestionVerificationState
    content_hash: str
    metadata: dict[str, Any] = field(default_factory=dict)
    recorded_at: str = ""


# -- Contract-state mapping ---------------------------------------------------

_FULLY_INGESTED_STATES: frozenset[IngestionVerificationState] = frozenset(
    {
        IngestionVerificationState.checkpointed,
        IngestionVerificationState.human_adjudicated,
        IngestionVerificationState.verified,
    }
)


def _to_contract_state(
    state: IngestionVerificationState,
) -> str:
    """Map an ``IngestionVerificationState`` enum value to a contract state name."""
    if state in _FULLY_INGESTED_STATES:
        return "fully_ingested"
    if state == IngestionVerificationState.not_ingested:
        return "unverifiable"
    return state.value


# -- Ingestion Gate -----------------------------------------------------------


class IngestionGate:
    """Gate that requires ingestion proof before source-dependent output.

    Provides:
      - ``check()``:  evaluate whether a downstream target can use a source.
      - ``record_ingestion()``:  record that a source has been ingested.
      - ``get_ingestion_state()``:  retrieve current state for a source.
      - ``get_proof()``:  retrieve the full ingestion record for audit.
    """

    def __init__(self) -> None:
        # In-memory store: source_id -> IngestionRecord
        self._store: dict[str, IngestionRecord] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def check(self, source_id: str, target: str) -> IngestionResult:
        """Check whether *source_id* may be used for *target*.

        Args:
            source_id: Identifier for the source material.
            target:    One of "summary", "report", "citation", "decision",
                      "public_claim".

        Returns:
            An ``IngestionResult`` with the gate decision.
        """
        if target not in VALID_TARGETS:
            _log.warning(
                "Unknown downstream target %r; valid: %s",
                target,
                sorted(VALID_TARGETS),
            )
            return IngestionResult(
                allowed=False,
                state=IngestionVerificationState.not_ingested,
                source_ref=source_id,
                limitation_text=f"Unknown downstream target: {target}",
            )

        record = self._store.get(source_id)

        # -- REQ-3374-003: Missing proof fails closed ------------------------
        if record is None:
            return IngestionResult(
                allowed=False,
                state=IngestionVerificationState.not_ingested,
                source_ref=source_id,
                limitation_text="No ingestion proof found for source",
            )

        state = record.state
        contract_state = _to_contract_state(state)

        # -- Blocked states --------------------------------------------------
        if state == IngestionVerificationState.invalid:
            return IngestionResult(
                allowed=False,
                state=state,
                source_ref=source_id,
                limitation_text="Source ingestion failed (invalid/corrupt)",
                proof_ref=record.proof_ref,
                content_hash=record.content_hash,
            )

        if state == IngestionVerificationState.stale:
            return IngestionResult(
                allowed=False,
                state=state,
                source_ref=source_id,
                limitation_text="Ingestion proof is stale; refresh required",
                proof_ref=record.proof_ref,
                content_hash=record.content_hash,
            )

        if state == IngestionVerificationState.not_ingested:
            return IngestionResult(
                allowed=False,
                state=state,
                source_ref=source_id,
                limitation_text="Source not ingested; cannot use downstream",
                proof_ref=record.proof_ref,
                content_hash=record.content_hash,
            )

        if state == IngestionVerificationState.unsupported:
            return IngestionResult(
                allowed=False,
                state=state,
                source_ref=source_id,
                limitation_text=(
                    "Source type unsupported; requires manual verified "
                    "evidence packet"
                ),
                proof_ref=record.proof_ref,
                content_hash=record.content_hash,
            )

        # -- Allowed-with-limitation states ----------------------------------
        if state == IngestionVerificationState.partially_ingested:
            return IngestionResult(
                allowed=True,
                state=state,
                source_ref=source_id,
                limitation_text=(
                    f"Source partially ingested ({contract_state}); "
                    "allow only bounded claims tied to ingested portions"
                ),
                proof_ref=record.proof_ref,
                content_hash=record.content_hash,
            )

        if state == IngestionVerificationState.redacted:
            return IngestionResult(
                allowed=True,
                state=state,
                source_ref=source_id,
                limitation_text=(
                    "Source contains redacted content; "
                    "claims must note limitation"
                ),
                proof_ref=record.proof_ref,
                content_hash=record.content_hash,
            )

        # -- Fully ingested (checkpointed, human_adjudicated, verified) ------
        return IngestionResult(
            allowed=True,
            state=state,
            source_ref=source_id,
            limitation_text="",
            proof_ref=record.proof_ref,
            content_hash=record.content_hash,
        )

    def record_ingestion(
        self,
        source_id: str,
        state: IngestionVerificationState,
        content_hash: str,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Record an ingestion proof for *source_id*.

        Args:
            source_id:    Identifier for the source material.
            state:        Ingestion verification state.
            content_hash: Hash of source content (e.g. SHA-256).
            metadata:     Optional metadata (provenance, parser info, etc.).

        Returns:
            The ``proof_ref`` for the created ingestion record.
        """
        proof_ref = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        record = IngestionRecord(
            proof_ref=proof_ref,
            source_id=source_id,
            state=state,
            content_hash=content_hash,
            metadata=metadata or {},
            recorded_at=now,
        )

        self._store[source_id] = record
        _log.info(
            "Recorded ingestion for %s: state=%s proof_ref=%s",
            source_id,
            state.value,
            proof_ref,
        )
        return proof_ref

    def get_ingestion_state(
        self,
        source_id: str,
    ) -> IngestionVerificationState | None:
        """Return the current ingestion state for *source_id*.

        Returns ``None`` if no ingestion record exists.
        """
        record = self._store.get(source_id)
        return record.state if record is not None else None

    def get_proof(self, source_id: str) -> IngestionRecord | None:
        """Return the full ingestion record for *source_id* (for audit).

        Returns ``None`` if no ingestion record exists.
        """
        return self._store.get(source_id)

    def list_sources(self) -> list[IngestionRecord]:
        """Return all recorded ingestion records (for inspection)."""
        return list(self._store.values())
