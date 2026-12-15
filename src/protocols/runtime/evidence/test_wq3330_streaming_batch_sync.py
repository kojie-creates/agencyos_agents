"""
WQ-UNI-3330 — Streaming batch sync for large evidence batches.

Tests:
  - Large batch streaming (>1000 items)
  - Chunk creation (boundary values, empty, single-chunk)
  - Successful full-stream acknowledgement
  - Partial failure (some valid, some invalid)
  - Retry failed segment
  - Duplicate chunk handling
  - Ordering preservation
  - Invalid envelope in one chunk does not silently drop others
  - Idempotency metadata preserved
  - JSON-serializable streamed acknowledgement
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.protocols.runtime.evidence.envelope_validator import validate_envelope
from src.protocols.runtime.evidence.idempotency import EnterpriseIdempotencyLayer
from src.protocols.runtime.evidence.streaming_batch_sync import (
    DEFAULT_CHUNK_SIZE,
    MAX_RETRIES_PER_CHUNK,
    STREAMING_THRESHOLD,
    ChunkAcknowledgement,
    aggregate_stream_acknowledgement,
    create_streaming_chunks,
    is_streaming_batch,
    process_chunk,
    retry_chunk,
    validate_chunk_ordering,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TS = "2026-05-10T12:00:00.123456789Z"
_EID_PREFIX = "00000000-0000-4000-8000-"
_RECEIPT_PREFIX = "00000000-0000-4000-8000-"


def _make_envelope(
    seq: int = 1,
    eid: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Return a valid evidence envelope dict.

    evidence_id from *eid* or auto-generated from *seq*.
    Auto-generated IDs use 12-char hex suffix, safe up to seq=999999999999.
    """
    base: dict[str, Any] = {
        "evidence_id": eid or f"{_EID_PREFIX}{seq:012d}",
        "receipt_id": f"{_RECEIPT_PREFIX}{1000000 + seq:012d}",
        "layer_id": "local:device-abc",
        "sequence_number": seq,
        "timestamp": _TS,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": "decision",
        "action_hash": "ab" * 32,
        "sync_status": "local",
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
    }
    base.update(overrides)
    return base


def _make_batch_header(**overrides: Any) -> dict[str, Any]:
    """Return a valid batch header dict."""
    header: dict[str, Any] = {
        "batch_id": "batch-3330-001",
        "source_layer": "local:device-abc",
        "target_layer": "lan:site-xyz",
        "sequence_start": 1,
        "sequence_end": 100,
        "evidence_count": 100,
        "sent_at": _TS,
    }
    header.update(overrides)
    return header


# ===========================================================================
# 1. Streaming threshold detection
# ===========================================================================


class TestIsStreamingBatch:
    def test_below_threshold(self):
        """Batch with <=1000 items does not require streaming."""
        assert not is_streaming_batch(STREAMING_THRESHOLD)
        assert not is_streaming_batch(0)
        assert not is_streaming_batch(999)
        assert not is_streaming_batch(1000)

    def test_at_threshold(self):
        """Exactly 1000 items is at threshold, not above."""
        assert not is_streaming_batch(1000)

    def test_above_threshold(self):
        """Batch with >1000 items requires streaming."""
        assert is_streaming_batch(1001)
        assert is_streaming_batch(2000)
        assert is_streaming_batch(100000)


# ===========================================================================
# 2. Chunk creation
# ===========================================================================


class TestCreateStreamingChunks:
    def test_empty_evidence(self):
        """Empty evidence list produces no chunks."""
        header = _make_batch_header()
        chunks = create_streaming_chunks(header, [])
        assert chunks == []

    def test_single_chunk_below_chunk_size(self):
        """Fewer items than chunk_size produces one chunk."""
        header = _make_batch_header()
        envelopes = [_make_envelope(seq=i) for i in range(1, 101)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert len(chunks) == 1
        assert chunks[0]["chunk_index"] == 0
        assert chunks[0]["total_chunks"] == 1
        assert chunks[0]["chunk_evidence_count"] == 100
        assert chunks[0]["batch_id"] == "batch-3330-001"

    def test_exact_chunk_size(self):
        """Exactly chunk_size items produces one chunk."""
        header = _make_batch_header()
        envelopes = [_make_envelope(seq=i) for i in range(1, 501)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert len(chunks) == 1
        assert chunks[0]["chunk_evidence_count"] == 500

    def test_multi_chunk(self):
        """More than chunk_size items splits into multiple chunks."""
        header = _make_batch_header()
        envelopes = [_make_envelope(seq=i) for i in range(1, 1201)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert len(chunks) == 3
        assert chunks[0]["chunk_evidence_count"] == 500
        assert chunks[1]["chunk_evidence_count"] == 500
        assert chunks[2]["chunk_evidence_count"] == 200
        assert chunks[0]["chunk_index"] == 0
        assert chunks[1]["chunk_index"] == 1
        assert chunks[2]["chunk_index"] == 2
        assert chunks[2]["total_chunks"] == 3

    def test_sequence_bounds(self):
        """Chunk sequence_start and sequence_end reflect envelope range."""
        header = _make_batch_header()
        envelopes = [_make_envelope(seq=i) for i in range(1, 1201)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert chunks[0]["chunk_sequence_start"] == 1
        assert chunks[0]["chunk_sequence_end"] == 500
        assert chunks[1]["chunk_sequence_start"] == 501
        assert chunks[1]["chunk_sequence_end"] == 1000
        assert chunks[2]["chunk_sequence_start"] == 1001
        assert chunks[2]["chunk_sequence_end"] == 1200

    def test_envelope_order_preserved(self):
        """Envelope ordering within each chunk matches input."""
        header = _make_batch_header()
        envelopes = [_make_envelope(seq=i) for i in range(1, 601)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        # First chunk: seq 1-500
        for i, env in enumerate(chunks[0]["evidence"]):
            assert env["sequence_number"] == i + 1
        # Second chunk: seq 501-600
        for i, env in enumerate(chunks[1]["evidence"]):
            assert env["sequence_number"] == i + 501

    def test_batch_header_fields_preserved(self):
        """Batch header fields propagate to each chunk."""
        header = _make_batch_header(
            batch_id="custom-batch",
            source_layer="lan:site-alpha",
            target_layer="enterprise:tenant-1",
        )
        envelopes = [_make_envelope(seq=i) for i in range(1, 1501)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert len(chunks) == 3
        for c in chunks:
            assert c["batch_id"] == "custom-batch"
            assert c["source_layer"] == "lan:site-alpha"
            assert c["target_layer"] == "enterprise:tenant-1"

    def test_custom_chunk_size(self):
        """Custom chunk_size is respected."""
        header = _make_batch_header()
        envelopes = [_make_envelope(seq=i) for i in range(1, 101)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=30)
        assert len(chunks) == 4  # 30 + 30 + 30 + 10
        assert chunks[0]["chunk_evidence_count"] == 30
        assert chunks[1]["chunk_evidence_count"] == 30
        assert chunks[2]["chunk_evidence_count"] == 30
        assert chunks[3]["chunk_evidence_count"] == 10
        assert all(c["total_chunks"] == 4 for c in chunks)


# ===========================================================================
# 3. Successful full-stream acknowledgement
# ===========================================================================


class TestFullStreamAcknowledgement:
    def test_all_valid_single_chunk(self):
        """All envelopes valid in a single chunk returns accepted."""
        chunk = {
            "batch_id": "batch-test",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [_make_envelope(seq=1), _make_envelope(seq=2)],
        }
        ack = process_chunk(chunk, validator_fn=validate_envelope)
        assert ack.status == "accepted"
        assert len(ack.accepted_evidence_ids) == 2
        assert len(ack.rejected_evidence_ids) == 0
        assert ack.chunk_index == 0
        assert ack.batch_id == "batch-test"

    def test_all_valid_multi_chunk(self):
        """All envelopes valid across multiple chunks, all accepted."""
        header = _make_batch_header(batch_id="batch-multi")
        envelopes = [_make_envelope(seq=i) for i in range(1, 1251)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)

        acks = []
        for c in chunks:
            ack = process_chunk(c, validator_fn=validate_envelope)
            acks.append(ack)
            assert ack.status == "accepted"

        result = aggregate_stream_acknowledgement(acks)
        assert result.overall_status == "accepted"
        assert result.total_accepted == 1250
        assert result.total_rejected == 0
        assert result.chunk_count == 3

    def test_aggregate_empty(self):
        """Empty ack list produces zero-count accepted result."""
        result = aggregate_stream_acknowledgement([])
        assert result.overall_status == "accepted"
        assert result.total_accepted == 0
        assert result.chunk_count == 0


# ===========================================================================
# 4. Partial failure
# ===========================================================================


class TestPartialFailure:
    def test_some_valid_some_invalid(self):
        """Chunk with mix of valid and invalid produces partially_accepted."""
        chunk = {
            "batch_id": "batch-partial",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1),
                _make_envelope(seq=2, evidence_id="not-a-uuid"),
                _make_envelope(seq=3),
            ],
        }
        ack = process_chunk(chunk, validator_fn=validate_envelope)
        assert ack.status == "partially_accepted"
        assert len(ack.accepted_evidence_ids) == 2  # seq 1, 3
        assert len(ack.rejected_evidence_ids) >= 1  # seq 2

    def test_all_invalid(self):
        """All envelopes invalid produces rejected."""
        chunk = {
            "batch_id": "batch-reject",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, evidence_id="bad"),
                _make_envelope(seq=2, evidence_id="also-bad"),
            ],
        }
        ack = process_chunk(chunk, validator_fn=validate_envelope)
        assert ack.status == "rejected"
        assert len(ack.accepted_evidence_ids) == 0
        assert len(ack.rejected_evidence_ids) == 2

    def test_invalid_envelope_in_one_chunk_does_not_affect_others(self):
        """Invalid envelope in chunk 0 does not cause chunk 1 rejection."""
        header = _make_batch_header(batch_id="batch-isolation")
        envelopes = [_make_envelope(seq=i) for i in range(1, 1201)]
        # Inject invalid envelope at seq 50 (in chunk 0)
        envelopes[49] = _make_envelope(seq=50, evidence_id="invalid-uuid-format")
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)

        acks = []
        for c in chunks:
            ack = process_chunk(c, validator_fn=validate_envelope)
            acks.append(ack)

        # Chunk 0: partially_accepted (499 valid + 1 invalid)
        assert acks[0].status == "partially_accepted"
        assert len(acks[0].accepted_evidence_ids) == 499
        assert len(acks[0].rejected_evidence_ids) == 1

        # Chunks 1 and 2: fully accepted
        assert acks[1].status == "accepted"
        assert acks[2].status == "accepted"

        result = aggregate_stream_acknowledgement(acks)
        assert result.overall_status == "partially_accepted"
        assert result.total_accepted == 1199
        assert result.total_rejected == 1


# ===========================================================================
# 5. Retry failed segment
# ===========================================================================


class TestRetryFailedSegment:
    def test_retry_fixed_envelope(self):
        """Retry after fixing envelope succeeds."""
        chunk = {
            "batch_id": "batch-retry",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, evidence_id="still-bad"),
                _make_envelope(seq=2),
            ],
        }
        # First attempt: partial failure
        ack1 = process_chunk(chunk, validator_fn=validate_envelope)
        assert ack1.status == "partially_accepted"

        # Fix the broken envelope and retry the failed evidence only
        fixed_chunk = {
            "batch_id": "batch-retry",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1),  # now valid
            ],
        }
        ack2 = retry_chunk(fixed_chunk, validator_fn=validate_envelope)
        assert ack2.status == "accepted"
        assert len(ack2.accepted_evidence_ids) == 1

    def test_retry_exhaustion(self):
        """Evidence that fails max_retries is marked permanent_failure."""
        chunk = {
            "batch_id": "batch-exhaust",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, evidence_id="always-bad",
                               layer_payload={"retry_attempt": MAX_RETRIES_PER_CHUNK}),
            ],
        }
        ack = retry_chunk(chunk, validator_fn=validate_envelope)
        assert ack.status == "rejected"
        assert len(ack.rejected_evidence_ids) == 1
        # Check error details include retry_attempt
        error_details = [e for e in ack.errors if e.get("retry_attempt") is not None]
        assert len(error_details) >= 1

    def test_retry_all_pass_second_attempt(self):
        """Retry with fixed envelopes returns accepted."""
        chunk = {
            "batch_id": "batch-retry2",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, evidence_id="uuid-bad-1"),
                _make_envelope(seq=2, evidence_id="uuid-bad-2"),
                _make_envelope(seq=3, evidence_id="uuid-bad-3"),
            ],
        }
        ack1 = process_chunk(chunk, validator_fn=validate_envelope)
        assert ack1.status == "rejected"

        # All fixed now
        fixed_chunk = {
            "batch_id": "batch-retry2",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1),
                _make_envelope(seq=2),
                _make_envelope(seq=3),
            ],
        }
        ack2 = retry_chunk(fixed_chunk, validator_fn=validate_envelope)
        assert ack2.status == "accepted"


# ===========================================================================
# 6. Duplicate chunk handling
# ===========================================================================


class TestDuplicateChunk:
    def test_duplicate_chunk_via_idempotency(self):
        """Same chunk processed twice — second pass detects duplicates."""
        idempotency = EnterpriseIdempotencyLayer()
        chunk = {
            "batch_id": "batch-dedup",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, eid="10000000-0000-4000-8000-000000000001"),
                _make_envelope(seq=2, eid="10000000-0000-4000-8000-000000000002"),
            ],
        }
        # First pass: accepted, record idempotency
        ack1 = process_chunk(
            chunk, validator_fn=validate_envelope, idempotency_layer=idempotency,
        )
        assert ack1.status == "accepted"
        assert len(ack1.accepted_evidence_ids) == 2

        # Second pass (simulating re-delivery): idempotency catches duplicates
        ack2 = process_chunk(
            chunk, validator_fn=validate_envelope, idempotency_layer=idempotency,
        )
        assert ack2.status == "rejected"
        assert len(ack2.duplicate_ids) == 2
        assert len(ack2.accepted_evidence_ids) == 0

    def test_mixed_duplicate_and_new(self):
        """Chunk with some duplicate and some new evidence."""
        idempotency = EnterpriseIdempotencyLayer()
        # Record first evidence_id
        idempotency.record_evidence("20000000-0000-4000-8000-000000000001", "cd" * 32)

        chunk = {
            "batch_id": "batch-mix",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, eid="20000000-0000-4000-8000-000000000001"),
                _make_envelope(seq=2, eid="20000000-0000-4000-8000-000000000002"),
            ],
        }
        ack = process_chunk(
            chunk, validator_fn=validate_envelope, idempotency_layer=idempotency,
        )
        assert ack.status == "partially_accepted"
        assert "20000000-0000-4000-8000-000000000001" in ack.duplicate_ids
        assert ack.accepted_evidence_ids == ("20000000-0000-4000-8000-000000000002",)

    def test_retry_with_idempotency_skips_known(self):
        """Retry with idempotency skips already-known evidence."""
        idempotency = EnterpriseIdempotencyLayer()
        idempotency.record_evidence("30000000-0000-4000-8000-000000000001", "cd" * 32)

        chunk = {
            "batch_id": "batch-retry-idem",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, eid="30000000-0000-4000-8000-000000000001"),
                _make_envelope(seq=2, eid="30000000-0000-4000-8000-000000000002"),
            ],
        }
        ack = retry_chunk(
            chunk, validator_fn=validate_envelope, idempotency_layer=idempotency,
        )
        # known is skipped as duplicate, new is accepted
        assert ack.status == "partially_accepted"
        assert "30000000-0000-4000-8000-000000000001" in ack.duplicate_ids
        assert ack.accepted_evidence_ids == ("30000000-0000-4000-8000-000000000002",)


# ===========================================================================
# 7. Ordering preservation
# ===========================================================================


class TestOrderingPreservation:
    def test_chunk_ordering_valid(self):
        """Monotonically increasing sequence numbers pass validation."""
        chunk = {
            "batch_id": "batch-order",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1),
                _make_envelope(seq=2),
                _make_envelope(seq=3),
                _make_envelope(seq=4),
                _make_envelope(seq=5),
            ],
        }
        errors = validate_chunk_ordering(chunk)
        assert errors == []

    def test_chunk_ordering_non_monotonic(self):
        """Non-monotonic sequence numbers produce ordering error."""
        chunk = {
            "batch_id": "batch-order",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1),
                _make_envelope(seq=3),
                _make_envelope(seq=2),
            ],
        }
        errors = validate_chunk_ordering(chunk)
        assert len(errors) >= 1
        assert "non-monotonic" in errors[0]

    def test_chunk_ordering_duplicate_sequence(self):
        """Duplicate sequence numbers within chunk produce error."""
        chunk = {
            "batch_id": "batch-order",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1),
                _make_envelope(seq=2),
                _make_envelope(seq=2),
            ],
        }
        errors = validate_chunk_ordering(chunk)
        assert any("duplicate sequence_number" in e for e in errors)

    def test_across_chunks_ordering_preserved(self):
        """Envelopes across chunks maintain input ordering."""
        header = _make_batch_header()
        envelopes = [_make_envelope(seq=i) for i in range(1, 1251)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)

        # Confirm sequence boundaries and ordering within each chunk
        expected_start = 1
        for c in chunks:
            assert c["chunk_sequence_start"] == expected_start
            for i, env in enumerate(c["evidence"]):
                assert env["sequence_number"] == expected_start + i
            expected_start += len(c["evidence"])

    def test_non_int_sequence_handled(self):
        """Non-integer sequence_number produces validation error."""
        env = _make_envelope(seq=1)
        env["sequence_number"] = "one"
        chunk = {
            "batch_id": "batch-order",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [env],
        }
        errors = validate_chunk_ordering(chunk)
        assert len(errors) >= 1
        assert "sequence_number must be int" in errors[0]


# ===========================================================================
# 8. Invalid envelope isolation
# ===========================================================================


class TestInvalidEnvelopeIsolation:
    def test_invalid_envelope_in_one_chunk_preserves_other_chunks(self):
        """One chunk with invalid envelopes does not affect other chunks."""
        header = _make_batch_header(batch_id="batch-isolation-2")
        # Chunk 0: 3 valid envelopes
        e0 = [_make_envelope(seq=i) for i in range(1, 4)]
        # Chunk 1: mix of valid and invalid
        e1 = [
            _make_envelope(seq=4),
            _make_envelope(seq=5, evidence_id="bad-uuid-format"),
            _make_envelope(seq=6),
            _make_envelope(seq=7, evidence_id="also-bad-uuid"),
            _make_envelope(seq=8),
        ]
        envelopes = e0 + e1
        # chunk_size=3 keeps e0 (3 items) pure in chunk 0
        chunks = create_streaming_chunks(header, envelopes, chunk_size=3)

        acks = []
        for c in chunks:
            ack = process_chunk(c, validator_fn=validate_envelope)
            acks.append(ack)

        assert acks[0].status == "accepted"  # 3 valid, no invalid envelopes
        assert len(acks[0].accepted_evidence_ids) == 3
        assert len(acks[0].rejected_evidence_ids) == 0

        # Remaining chunks have invalid envelopes but their processing
        # does not affect chunks[0] nor each other
        any_partial = any(
            a.status == "partially_accepted" for a in acks[1:]
        )
        assert any_partial, "At least one later chunk should have partial failure"

    def test_no_silent_drop_of_valid_after_invalid_in_same_chunk(self):
        """Valid envelopes after invalid ones in same chunk are still accepted."""
        chunk = {
            "batch_id": "batch-no-silent-drop",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, evidence_id="bad"),
                _make_envelope(seq=2),
                _make_envelope(seq=3),
            ],
        }
        ack = process_chunk(chunk, validator_fn=validate_envelope)
        assert ack.status == "partially_accepted"
        assert len(ack.accepted_evidence_ids) == 2  # seq 2, 3
        assert len(ack.rejected_evidence_ids) == 1  # seq 1


# ===========================================================================
# 9. Idempotency metadata preserved
# ===========================================================================


class TestIdempotencyMetadataPreserved:
    def test_idempotency_keys_injected(self):
        """Idempotency check keys (evidence_id) present in ack metadata."""
        idempotency = EnterpriseIdempotencyLayer()
        idempotency.record_evidence("40000000-0000-4000-8000-000000000001", "cd" * 32)

        chunk = {
            "batch_id": "batch-idem-meta",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, eid="40000000-0000-4000-8000-000000000001"),
                _make_envelope(seq=2, eid="40000000-0000-4000-8000-000000000002"),
            ],
        }
        ack = process_chunk(
            chunk, validator_fn=validate_envelope, idempotency_layer=idempotency,
        )
        assert "40000000-0000-4000-8000-000000000001" in ack.duplicate_ids
        assert ack.accepted_evidence_ids == ("40000000-0000-4000-8000-000000000002",)

    def test_idempotency_audit_log_updated(self):
        """Idempotency audit log records duplicate attempts."""
        idempotency = EnterpriseIdempotencyLayer()
        idempotency.record_evidence("50000000-0000-4000-8000-000000000001", "cd" * 32)

        chunk = {
            "batch_id": "batch-audit",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                _make_envelope(seq=1, eid="50000000-0000-4000-8000-000000000001"),
            ],
        }
        process_chunk(
            chunk, validator_fn=validate_envelope, idempotency_layer=idempotency,
        )
        audit = idempotency.get_audit_log()
        assert len(audit) == 1
        assert audit[0]["evidence_id"] == "50000000-0000-4000-8000-000000000001"


# ===========================================================================
# 10. JSON-serializable streamed acknowledgement
# ===========================================================================


class TestJsonSerializableAcknowledgement:
    def test_chunk_ack_to_dict(self):
        """ChunkAcknowledgement.to_dict() returns JSON-safe dict."""
        ack = ChunkAcknowledgement(
            chunk_index=0,
            batch_id="batch-json",
            status="partially_accepted",
            accepted_evidence_ids=("evid-001", "evid-002"),
            rejected_evidence_ids=("evid-003",),
            errors=(
                {"evidence_id": "evid-003", "reason": "schema_validation_failed",
                 "detail": "evidence_id: not a valid UUID"},
            ),
        )
        d = ack.to_dict()
        assert isinstance(d, dict)
        assert d["chunk_index"] == 0
        assert d["status"] == "partially_accepted"
        assert len(d["accepted_evidence_ids"]) == 2
        assert len(d["errors"]) == 1
        # Verify serializable
        json.dumps(d)

    def test_batch_stream_result_to_dict(self):
        """BatchStreamResult.to_dict() returns JSON-safe final ack."""
        acks = [
            ChunkAcknowledgement(
                chunk_index=0, batch_id="batch-final",
                status="accepted",
                accepted_evidence_ids=("evid-001", "evid-002"),
            ),
            ChunkAcknowledgement(
                chunk_index=1, batch_id="batch-final",
                status="partially_accepted",
                accepted_evidence_ids=("evid-003",),
                rejected_evidence_ids=("evid-004",),
                errors=(
                    {"evidence_id": "evid-004",
                     "reason": "schema_validation_failed",
                     "detail": "bad uuid"},
                ),
            ),
        ]
        result = aggregate_stream_acknowledgement(acks)
        d = result.to_dict()
        assert isinstance(d, dict)
        assert d["final"] is True
        assert d["status"] == "partially_accepted"
        assert d["total_accepted"] == 3
        assert d["total_rejected"] == 1
        assert len(d["chunk_acknowledgements"]) == 2
        # Verify serializable
        json.dumps(d)

    def test_empty_result_serializable(self):
        """Empty BatchStreamResult is JSON-serializable."""
        result = aggregate_stream_acknowledgement([])
        d = result.to_dict()
        json.dumps(d)
        assert d["status"] == "accepted"
        assert d["total_accepted"] == 0

    def test_all_rejected_result_serializable(self):
        """All-rejected result serializes correctly."""
        acks = [
            ChunkAcknowledgement(
                chunk_index=0, batch_id="batch-rejected",
                status="rejected",
                rejected_evidence_ids=("evid-001",),
                errors=({"evidence_id": "evid-001",
                         "reason": "schema_validation_failed",
                         "detail": "invalid"}),
            ),
        ]
        result = aggregate_stream_acknowledgement(acks)
        d = result.to_dict()
        assert d["status"] == "rejected"
        assert d["total_rejected"] == 1
        json.dumps(d)


# ===========================================================================
# 11. Large batch integration scenarios
# ===========================================================================


class TestLargeBatchIntegration:
    def test_2000_item_batch_streaming(self):
        """2000-item batch creates 4 chunks, all valid."""
        header = _make_batch_header(
            batch_id="batch-large-2000",
            evidence_count=2000,
            sequence_start=1,
            sequence_end=2000,
        )
        envelopes = [_make_envelope(seq=i) for i in range(1, 2001)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert len(chunks) == 4

        acks = [process_chunk(c, validator_fn=validate_envelope) for c in chunks]
        assert all(a.status == "accepted" for a in acks)

        result = aggregate_stream_acknowledgement(acks)
        assert result.overall_status == "accepted"
        assert result.total_accepted == 2000
        assert result.chunk_count == 4

    def test_2001_item_batch_one_invalid(self):
        """2001-item batch with one invalid envelope produces partial ack."""
        header = _make_batch_header(
            batch_id="batch-large-partial",
            evidence_count=2001,
            sequence_start=1,
            sequence_end=2001,
        )
        envelopes = [_make_envelope(seq=i) for i in range(1, 2002)]
        # Corrupt seq 1500 (in chunk 2)
        envelopes[1499] = _make_envelope(seq=1500, evidence_id="corrupted-uuid")

        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert len(chunks) == 5  # 500 + 500 + 500 + 500 + 1

        acks = [process_chunk(c, validator_fn=validate_envelope) for c in chunks]

        # Chunks 0, 1, 3, 4: accepted
        assert acks[0].status == "accepted"
        assert acks[1].status == "accepted"
        assert acks[3].status == "accepted"
        assert acks[4].status == "accepted"

        # Chunk 2: partially_accepted (499 valid + 1 invalid)
        assert acks[2].status == "partially_accepted"
        assert len(acks[2].accepted_evidence_ids) == 499
        assert len(acks[2].rejected_evidence_ids) == 1

        result = aggregate_stream_acknowledgement(acks)
        assert result.overall_status == "partially_accepted"
        assert result.total_accepted == 2000
        assert result.total_rejected == 1

    def test_ordering_across_large_batch(self):
        """Sequence ordering maintained across all chunks in large batch."""
        header = _make_batch_header(batch_id="batch-order-large")
        envelopes = [_make_envelope(seq=i) for i in range(1, 3001)]
        chunks = create_streaming_chunks(header, envelopes, chunk_size=500)
        assert len(chunks) == 6

        for c in chunks:
            errors = validate_chunk_ordering(c)
            assert errors == [], f"Chunk {c['chunk_index']} ordering error: {errors}"

        # Verify cross-chunk sequence continuity
        prev_end = 0
        for c in chunks:
            assert c["chunk_sequence_start"] == prev_end + 1
            prev_end = c["chunk_sequence_end"]
        assert prev_end == 3000

    def test_no_validator_passes_all(self):
        """Without validator_fn, all envelopes accepted."""
        chunk = {
            "batch_id": "batch-no-validator",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                {"evidence_id": "anything", "sequence_number": 1},
                {"evidence_id": "anything-2", "sequence_number": 2},
            ],
        }
        ack = process_chunk(chunk)
        assert ack.status == "accepted"
        assert len(ack.accepted_evidence_ids) == 2

    def test_no_validator_no_idempotency(self):
        """Without validator and idempotency, everything is accepted."""
        chunk = {
            "batch_id": "batch-bare",
            "chunk_index": 0,
            "total_chunks": 1,
            "evidence": [
                {"evidence_id": "raw-1", "sequence_number": 1},
                {"evidence_id": "raw-2", "sequence_number": 2},
            ],
        }
        ack = process_chunk(chunk)
        assert ack.status == "accepted"
        assert len(ack.accepted_evidence_ids) == 2
