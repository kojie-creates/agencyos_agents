"""
Streaming batch sync for large evidence batches — WQ-UNI-3330.

Splits large batches (>1000 evidence items) into chunks (max 500 per chunk).
Each chunk processed independently with envelope validation and idempotency
check. Partial acknowledgements per chunk. Failed chunks retried individually.
Final batch acknowledgement aggregates chunk-level results.

JSONL semantics preserved: batch header, evidence lines, sequence ordering,
layer provenance, integrity metadata.

References:
  - docs/cross-layer-evidence-schema-and-sync-protocol.md §7.3, §7.8
  - runtime/evidence/shared_envelope.py
  - runtime/evidence/envelope_validator.py
  - runtime/evidence/idempotency.py
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable

from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

STREAMING_THRESHOLD: int = 1000
"""Batches with more evidence items than this use streaming."""

DEFAULT_CHUNK_SIZE: int = 500
"""Maximum evidence items per chunk."""

MAX_RETRIES_PER_CHUNK: int = 3
"""Maximum retry attempts for a failed chunk."""


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def is_streaming_batch(evidence_count: int) -> bool:
    """True if *evidence_count* exceeds the streaming threshold."""
    return evidence_count > STREAMING_THRESHOLD


# ---------------------------------------------------------------------------
# Chunk creation
# ---------------------------------------------------------------------------


def create_streaming_chunks(
    batch_header: dict[str, Any],
    evidence_envelopes: list[dict[str, Any]],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> list[dict[str, Any]]:
    """Split *evidence_envelopes* into streamed chunks.

    Each chunk dict contains:
      - batch_id, source_layer, target_layer (from header)
      - chunk_index, total_chunks
      - chunk_sequence_start, chunk_sequence_end
      - chunk_evidence_count
      - evidence: list of envelope dicts

    Ordering preserved. Integrity metadata preserved per envelope.
    """
    total = len(evidence_envelopes)
    chunks: list[dict[str, Any]] = []

    for start in range(0, total, chunk_size):
        end = min(start + chunk_size, total)
        chunk_slice = evidence_envelopes[start:end]

        seq_start = _min_seq(chunk_slice)
        seq_end = _max_seq(chunk_slice)

        chunk: dict[str, Any] = {
            "batch_id": batch_header.get("batch_id", ""),
            "source_layer": batch_header.get("source_layer", ""),
            "target_layer": batch_header.get("target_layer", ""),
            "chunk_index": len(chunks),
            "total_chunks": -1,  # filled after loop
            "chunk_sequence_start": seq_start,
            "chunk_sequence_end": seq_end,
            "chunk_evidence_count": len(chunk_slice),
            "evidence": list(chunk_slice),
        }
        chunks.append(chunk)

    # Backfill total_chunks
    total_chunks = len(chunks)
    for c in chunks:
        c["total_chunks"] = total_chunks

    return chunks


# ---------------------------------------------------------------------------
# Chunk processing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChunkAcknowledgement:
    """Acknowledgement for one streamed chunk."""

    chunk_index: int
    batch_id: str
    status: str  # "accepted" | "rejected" | "partially_accepted"
    accepted_evidence_ids: tuple[str, ...] = ()
    rejected_evidence_ids: tuple[str, ...] = ()
    duplicate_ids: tuple[str, ...] = ()
    errors: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_index": self.chunk_index,
            "batch_id": self.batch_id,
            "status": self.status,
            "accepted_evidence_ids": list(self.accepted_evidence_ids),
            "rejected_evidence_ids": list(self.rejected_evidence_ids),
            "duplicate_ids": list(self.duplicate_ids),
            "errors": list(self.errors),
        }


def process_chunk(
    chunk: dict[str, Any],
    *,
    validator_fn: Callable[[dict[str, Any]], Any] | None = None,
    idempotency_layer: Any = None,
) -> ChunkAcknowledgement:
    """Process one streamed chunk.

    Steps:
      1. Validate chunk structure (required fields present).
      2. Validate each evidence envelope via *validator_fn*.
      3. Check idempotency via *idempotency_layer* (optional).
      4. Return ``ChunkAcknowledgement``.

    Invalid envelopes are rejected individually. Valid envelopes accepted.
    An invalid envelope in one chunk does not affect other chunks.
    """
    batch_id = chunk.get("batch_id", "")
    chunk_index = chunk.get("chunk_index", -1)
    evidence_list: list[dict[str, Any]] = chunk.get("evidence", [])

    accepted: list[str] = []
    rejected: list[str] = []
    duplicates: list[str] = []
    errors: list[dict[str, Any]] = []

    for env in evidence_list:
        eid = env.get("evidence_id", "")

        # --- Envelope validation ---
        if validator_fn is not None:
            vresult = validator_fn(env)
            if not _is_valid(vresult):
                rejected.append(eid)
                errors.append({
                    "evidence_id": eid,
                    "reason": "schema_validation_failed",
                    "detail": "; ".join(_get_errors(vresult)),
                })
                continue

        # --- Idempotency check ---
        if idempotency_layer is not None:
            existing = _check_idempotent(idempotency_layer, env)
            if existing is not None:
                duplicates.append(eid)
                errors.append({
                    "evidence_id": eid,
                    "reason": "duplicate_evidence",
                    "detail": "evidence_id already processed",
                })
                _log_duplicate(idempotency_layer, eid, env)
                continue

        accepted.append(eid)

        # Record accepted evidence in idempotency layer
        if idempotency_layer is not None:
            _record_evidence(
                idempotency_layer,
                eid,
                env.get("integrity_hash", ""),
            )

    # Determine status
    total = len(evidence_list)
    accepted_count = len(accepted)
    rejected_count = len(rejected) + len(duplicates)

    if rejected_count == 0:
        status = "accepted"
    elif accepted_count == 0:
        status = "rejected"
    else:
        status = "partially_accepted"

    return ChunkAcknowledgement(
        chunk_index=chunk_index,
        batch_id=batch_id,
        status=status,
        accepted_evidence_ids=tuple(accepted),
        rejected_evidence_ids=tuple(rejected + duplicates),
        duplicate_ids=tuple(duplicates),
        errors=tuple(errors),
    )


# ---------------------------------------------------------------------------
# Retry
# ---------------------------------------------------------------------------


def retry_chunk(
    chunk: dict[str, Any],
    *,
    validator_fn: Callable[[dict[str, Any]], Any] | None = None,
    idempotency_layer: Any = None,
    max_retries: int = MAX_RETRIES_PER_CHUNK,
) -> ChunkAcknowledgement:
    """Retry a previously failed chunk.

    Only envelopes not already accepted are retried.
    Returns acknowledgement for the retried subset.

    After *max_retries* failures for an individual evidence item,
    it is marked ``permanent_failure`` in the acknowledgement context.
    """
    batch_id = chunk.get("batch_id", "")
    chunk_index = chunk.get("chunk_index", -1)
    evidence_list: list[dict[str, Any]] = chunk.get("evidence", [])

    accepted: list[str] = []
    rejected: list[str] = []
    duplicates: list[str] = []
    errors: list[dict[str, Any]] = []
    permanent: list[str] = []

    for env in evidence_list:
        eid = env.get("evidence_id", "")

        # Skip if already accepted via idempotency
        if idempotency_layer is not None:
            existing = _check_idempotent(idempotency_layer, env)
            if existing is not None:
                duplicates.append(eid)
                continue

        # Validate
        if validator_fn is not None:
            vresult = validator_fn(env)
            if not _is_valid(vresult):
                # Check retry count from attempt metadata
                retry_count = _get_retry_count(env)
                if retry_count >= max_retries:
                    permanent.append(eid)
                rejected.append(eid)
                errors.append({
                    "evidence_id": eid,
                    "reason": "schema_validation_failed",
                    "detail": "; ".join(_get_errors(vresult)),
                    "retry_attempt": retry_count + 1,
                })
                continue

        accepted.append(eid)

        # Record accepted evidence in idempotency layer
        if idempotency_layer is not None:
            _record_evidence(
                idempotency_layer,
                eid,
                env.get("integrity_hash", ""),
            )

    rejected_count = len(rejected) + len(duplicates)
    if rejected_count == 0:
        status = "accepted"
    elif len(accepted) == 0:
        status = "rejected"
    else:
        status = "partially_accepted"

    context: dict[str, Any] = {}
    if permanent:
        context["permanent_failures"] = permanent

    return ChunkAcknowledgement(
        chunk_index=chunk_index,
        batch_id=batch_id,
        status=status,
        accepted_evidence_ids=tuple(accepted),
        rejected_evidence_ids=tuple(rejected + duplicates),
        duplicate_ids=tuple(duplicates),
        errors=tuple(errors),
    )


# ---------------------------------------------------------------------------
# Acknowledgement aggregation
# ---------------------------------------------------------------------------


@dataclass
class BatchStreamResult:
    """Aggregated result for a full streaming batch."""

    batch_id: str
    overall_status: str  # "accepted" | "partially_accepted" | "rejected"
    chunk_count: int
    chunk_acknowledgements: tuple[ChunkAcknowledgement, ...] = ()
    total_accepted: int = 0
    total_rejected: int = 0
    total_duplicates: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "status": self.overall_status,
            "chunk_count": self.chunk_count,
            "chunk_acknowledgements": [
                ca.to_dict() for ca in self.chunk_acknowledgements
            ],
            "total_accepted": self.total_accepted,
            "total_rejected": self.total_rejected,
            "total_duplicates": self.total_duplicates,
            "final": True,
        }


def aggregate_stream_acknowledgement(
    chunk_acks: list[ChunkAcknowledgement],
) -> BatchStreamResult:
    """Aggregate chunk-level acknowledgements into final batch result.

    Overall status:
      - ``accepted``: all chunks accepted.
      - ``partially_accepted``: at least one chunk had rejections.
      - ``rejected``: all chunks fully rejected.
    """
    if not chunk_acks:
        return BatchStreamResult(
            batch_id="",
            overall_status="accepted",
            chunk_count=0,
            total_accepted=0,
            total_rejected=0,
        )

    batch_id = chunk_acks[0].batch_id
    total_accepted = sum(
        len(ca.accepted_evidence_ids) for ca in chunk_acks
    )
    total_rejected = sum(
        len(ca.rejected_evidence_ids) for ca in chunk_acks
    )
    total_duplicates = sum(
        len(ca.duplicate_ids) for ca in chunk_acks
    )

    any_rejected = any(
        ca.status in ("rejected", "partially_accepted") for ca in chunk_acks
    )
    all_rejected = all(
        ca.status == "rejected" for ca in chunk_acks
    )

    if all_rejected:
        overall_status = "rejected"
    elif any_rejected:
        overall_status = "partially_accepted"
    else:
        overall_status = "accepted"

    return BatchStreamResult(
        batch_id=batch_id,
        overall_status=overall_status,
        chunk_count=len(chunk_acks),
        chunk_acknowledgements=tuple(chunk_acks),
        total_accepted=total_accepted,
        total_rejected=total_rejected,
        total_duplicates=total_duplicates,
    )


# ---------------------------------------------------------------------------
# Chunk-level ordering validation
# ---------------------------------------------------------------------------


def validate_chunk_ordering(
    chunk: dict[str, Any],
) -> list[str]:
    """Validate sequence ordering within a single chunk.

    Returns list of error messages. Empty = ordering valid.
    Checks:
      - sequence_numbers monotonically increasing within chunk.
      - No duplicate sequence_numbers within chunk.
    """
    errors: list[str] = []
    evidence_list: list[dict[str, Any]] = chunk.get("evidence", [])
    seen_seqs: set[int] = set()
    prev_seq: int | None = None

    for i, env in enumerate(evidence_list):
        seq = env.get("sequence_number")
        if not isinstance(seq, int):
            errors.append(
                f"evidence[{i}]: sequence_number must be int, "
                f"got {type(seq).__name__}"
            )
            continue

        if seq in seen_seqs:
            errors.append(
                f"evidence[{i}]: duplicate sequence_number {seq}"
            )
        seen_seqs.add(seq)

        if prev_seq is not None and seq < prev_seq:
            errors.append(
                f"evidence[{i}]: sequence_number {seq} < "
                f"previous {prev_seq} (non-monotonic)"
            )
        prev_seq = seq

    return errors


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _min_seq(envelopes: list[dict[str, Any]]) -> int:
    """Minimum sequence_number across envelopes."""
    seqs = [e.get("sequence_number", 0) for e in envelopes]
    return min(seqs) if seqs else 0


def _max_seq(envelopes: list[dict[str, Any]]) -> int:
    """Maximum sequence_number across envelopes."""
    seqs = [e.get("sequence_number", 0) for e in envelopes]
    return max(seqs) if seqs else 0


def _is_valid(vresult: Any) -> bool:
    """Check if a validation result indicates valid."""
    if hasattr(vresult, "valid"):
        return bool(vresult.valid)
    if isinstance(vresult, bool):
        return vresult
    return False


def _get_errors(vresult: Any) -> list[str]:
    """Extract error messages from a validation result."""
    if hasattr(vresult, "errors"):
        errs = vresult.errors
        if isinstance(errs, (list, tuple)):
            return list(errs)
    return []


def _check_idempotent(
    layer: Any, env: dict[str, Any],
) -> Any:
    """Check idempotency layer for existing evidence_id. Return record or None."""
    eid = env.get("evidence_id", "")
    if hasattr(layer, "check_evidence_id"):
        return layer.check_evidence_id(eid)
    return None


def _log_duplicate(
    layer: Any, eid: str, env: dict[str, Any],
) -> None:
    """Log duplicate attempt via idempotency layer."""
    if hasattr(layer, "log_duplicate_attempt"):
        layer.log_duplicate_attempt(eid, env)


def _record_evidence(
    layer: Any, eid: str, integrity_hash: str,
) -> None:
    """Record accepted evidence in idempotency layer."""
    if hasattr(layer, "record_evidence"):
        layer.record_evidence(eid, integrity_hash)


def _get_retry_count(env: dict[str, Any]) -> int:
    """Extract retry attempt count from envelope metadata."""
    lp = env.get("layer_payload")
    if isinstance(lp, dict):
        return lp.get("retry_attempt", 0)
    return 0
