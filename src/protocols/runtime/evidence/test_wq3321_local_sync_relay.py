"""
WQ-UNI-3321 — Local runtime sync relay tests.

Tests:
  - Normal Local -> LAN sync batch
  - LAN absent -> Enterprise fallback
  - Rejected batch handling
  - Retry state handling (backoff + permanent failure)
  - Invalid envelope rejected/quarantined
  - No canonical auto-promotion
  - JSONL batch format
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.protocols.runtime.evidence.shared_envelope import (
    SharedEvidenceEnvelope,
    SyncStatus,
)
from src.protocols.runtime.evidence.local_sync_relay import (
    LocalSyncRelay,
    MAX_RETRIES,
    RETRY_SCHEDULE_MS,
    RetryRecord,
    SyncBatchResult,
    SyncTarget,
)

# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_TS = "2026-05-10T12:00:00.123456789Z"
_UUID = "00000000-0000-4000-8000-000000000001"


def _make_envelope(
    sequence_number: int = 1,
    sync_status: str = "local",
    layer_id: str = "local:device-abc",
    **overrides: Any,
) -> SharedEvidenceEnvelope:
    """Return a valid baseline envelope for testing."""
    kwargs: dict[str, Any] = {
        "evidence_id": _UUID,
        "receipt_id": "00000000-0000-4000-8000-000000000002",
        "layer_id": layer_id,
        "sequence_number": sequence_number,
        "timestamp": _TS,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": "decision",
        "action_hash": "ab" * 32,
        "sync_status": sync_status,
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
        "layer_payload": {
            "device_site_id": "device-abc",
            "local_decision": "allow",
            "provisional": True,
        },
    }
    kwargs.update(overrides)
    return SharedEvidenceEnvelope(**kwargs)


def _make_envelopes(count: int, start_seq: int = 1) -> list[SharedEvidenceEnvelope]:
    """Return *count* valid envelopes with ascending sequence numbers."""
    return [
        _make_envelope(
            evidence_id=f"00000000-0000-4000-8000-{i:012d}",
            sequence_number=start_seq + i,
        )
        for i in range(count)
    ]


# ===========================================================================
# 1. Normal Local -> LAN sync batch
# ===========================================================================


class TestLocalToLANSync:
    """Evidence syncs to LAN by default."""

    def test_determine_target_defaults_to_lan(self):
        """When LAN is available, target is LAN."""
        relay = LocalSyncRelay(lan_available=True)
        assert relay.determine_target() == SyncTarget.LAN

    def test_sync_batch_to_lan(self):
        """Valid evidence syncs to LAN, accepted IDs returned."""
        relay = LocalSyncRelay(lan_available=True)
        envelopes = _make_envelopes(3)

        result = relay.sync_batch(envelopes)

        assert result.target == SyncTarget.LAN
        assert len(result.accepted_evidence_ids) == 3
        assert len(result.rejected_evidence_ids) == 0
        assert result.batch_id != ""

    def test_sync_updates_retry_state(self):
        """After sync, retry state exists for each evidence item."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        relay.sync_batch([env])

        record = relay.get_retry_record(env.evidence_id)
        assert record.attempt == 0  # not yet retried, just registered

    def test_layer_id_preserved_in_batch(self):
        """Batch header source_layer matches evidence layer_id."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope(layer_id="local:device-xyz")

        jsonl = relay.build_jsonl_batch([env], SyncTarget.LAN)
        header = json.loads(jsonl.split("\n")[0])

        assert header["source_layer"] == "local:device-xyz"
        assert header["target_layer"] == "lan"


# ===========================================================================
# 2. LAN absent -> Enterprise fallback
# ===========================================================================


class TestLANAbsentFallback:
    """When LAN is absent, relay falls back to Enterprise direct."""

    def test_determine_target_fallback_to_enterprise(self):
        """When LAN is absent, target is Enterprise."""
        relay = LocalSyncRelay(lan_available=False)
        assert relay.determine_target() == SyncTarget.ENTERPRISE

    def test_sync_batch_to_enterprise(self):
        """Valid evidence syncs to Enterprise when LAN absent."""
        relay = LocalSyncRelay(lan_available=False)
        envelopes = _make_envelopes(2)

        result = relay.sync_batch(envelopes)

        assert result.target == SyncTarget.ENTERPRISE
        assert len(result.accepted_evidence_ids) == 2

    def test_fallback_batch_header(self):
        """Fallback JSONL header shows enterprise target."""
        relay = LocalSyncRelay(lan_available=False)
        env = _make_envelope()

        jsonl = relay.build_jsonl_batch([env], SyncTarget.ENTERPRISE)
        header = json.loads(jsonl.split("\n")[0])

        assert header["target_layer"] == "enterprise"

    def test_lan_flag_preserved(self):
        """lan_available property accessible after construction."""
        relay = LocalSyncRelay(lan_available=False)
        assert not relay.lan_available


# ===========================================================================
# 3. Rejected batch handling
# ===========================================================================


class TestRejectedBatch:
    """Invalid envelopes are rejected and quarantined."""

    def test_missing_required_field_rejected(self):
        """Evidence missing required field is rejected."""
        relay = LocalSyncRelay(lan_available=True)
        bad_env = _make_envelope(sync_status="")  # empty sync_status invalid
        # Must bypass frozen dataclass for truly bad data by building manually
        # Use a valid envelope but with empty integrity_hash
        bad = _make_envelope(integrity_hash="")

        result = relay.sync_batch([bad])

        assert len(result.accepted_evidence_ids) == 0
        assert len(result.rejected_evidence_ids) == 1
        eid, reason = result.rejected_evidence_ids[0]
        assert eid == bad.evidence_id
        assert "integrity_hash" in reason or "schema_validation_failed" in reason

    def test_mixed_valid_invalid(self):
        """Valid and invalid envelopes split correctly."""
        relay = LocalSyncRelay(lan_available=True)
        valid_env = _make_envelope(
            evidence_id="00000000-0000-4000-8000-000000000010"
        )
        invalid_env = _make_envelope(
            evidence_id="00000000-0000-4000-8000-000000000011",
            timestamp="not-a-timestamp",
        )

        result = relay.sync_batch([valid_env, invalid_env])

        assert valid_env.evidence_id in result.accepted_evidence_ids
        assert invalid_env.evidence_id not in result.accepted_evidence_ids
        rejected_ids = [r[0] for r in result.rejected_evidence_ids]
        assert invalid_env.evidence_id in rejected_ids

    def test_all_invalid_no_batch_id(self):
        """When all envelopes rejected, batch_id is empty."""
        relay = LocalSyncRelay(lan_available=True)
        bad1 = _make_envelope(evidence_id="not-a-uuid")
        bad2 = _make_envelope(
            evidence_id="00000000-0000-4000-8000-000000000020",
            timestamp="bad-date",
        )

        result = relay.sync_batch([bad1, bad2])

        assert result.batch_id == ""
        assert len(result.accepted_evidence_ids) == 0
        assert len(result.rejected_evidence_ids) == 2


# ===========================================================================
# 4. Retry state handling
# ===========================================================================


class TestRetryState:
    """Retry tracking with backoff and permanent failure."""

    def test_initial_retry_record(self):
        """Fresh evidence has zero attempts, no permanent failure."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        record = relay.get_retry_record(env.evidence_id)

        assert record.attempt == 0
        assert not record.permanent_failure
        assert record.last_attempt_ts is None

    def test_retry_increments_attempt(self):
        """Each record_retry increments attempt."""
        relay = LocalSyncRelay(lan_available=True)
        relay.sync_batch([_make_envelope()])

        delay = relay.record_retry(_UUID)
        assert delay == RETRY_SCHEDULE_MS[0]
        assert relay.get_retry_record(_UUID).attempt == 1

    def test_retry_backoff_schedule(self):
        """Retry delays follow the configured schedule."""
        relay = LocalSyncRelay(lan_available=True)
        relay.sync_batch([_make_envelope()])

        for i, expected in enumerate(RETRY_SCHEDULE_MS):
            delay = relay.record_retry(_UUID)
            assert delay == expected, (
                f"Attempt {i + 1}: expected {expected}, got {delay}"
            )

    def test_permanent_failure_after_max_retries(self):
        """After MAX_RETRIES + 1 calls, permanent_failure is True."""
        relay = LocalSyncRelay(lan_available=True)
        relay.sync_batch([_make_envelope()])

        for _ in range(MAX_RETRIES):
            relay.record_retry(_UUID)

        # MAX_RETRIES + 1 → permanent failure
        delay = relay.record_retry(_UUID)
        assert delay is None
        assert relay.get_retry_record(_UUID).permanent_failure

    def test_reset_retry_clears_state(self):
        """reset_retry removes retry state."""
        relay = LocalSyncRelay(lan_available=True)
        relay.sync_batch([_make_envelope()])
        relay.record_retry(_UUID)

        relay.reset_retry(_UUID)

        record = relay.get_retry_record(_UUID)
        assert record.attempt == 0
        assert not record.permanent_failure

    def test_has_pending_retries(self):
        """has_pending_retries reflects active retry state."""
        relay = LocalSyncRelay(lan_available=True)
        assert not relay.has_pending_retries()

        relay.sync_batch([_make_envelope()])
        assert not relay.has_pending_retries()  # registered but not retried

        relay.record_retry(_UUID)
        assert relay.has_pending_retries()

        relay.reset_retry(_UUID)
        assert not relay.has_pending_retries()

    def test_permanent_failure_not_pending(self):
        """Permanent failure does not count as pending retry."""
        relay = LocalSyncRelay(lan_available=True)
        relay.sync_batch([_make_envelope()])
        for _ in range(MAX_RETRIES + 1):
            relay.record_retry(_UUID)

        assert not relay.has_pending_retries()


# ===========================================================================
# 5. Invalid envelope rejected/quarantined
# ===========================================================================


class TestInvalidEnvelopeQuarantine:
    """Invalid envelopes are quarantined, not included in batch."""

    def test_empty_envelopes_list(self):
        """Empty envelope list raises on batch build."""
        relay = LocalSyncRelay(lan_available=True)
        with pytest.raises(ValueError, match="empty envelope"):
            relay.build_jsonl_batch([], SyncTarget.LAN)

    def test_empty_batch_result(self):
        """sync_batch with empty list returns empty result."""
        relay = LocalSyncRelay(lan_available=True)
        result = relay.sync_batch([])
        assert len(result.accepted_evidence_ids) == 0
        assert len(result.rejected_evidence_ids) == 0

    def test_validate_and_split_quarantines_invalid(self):
        """validate_and_split returns invalid in rejected list."""
        relay = LocalSyncRelay(lan_available=True)
        bad = _make_envelope(timestamp="not-a-timestamp")

        valid, rejected = relay.validate_and_split([bad])

        assert len(valid) == 0
        assert len(rejected) == 1
        eid, reason = rejected[0]
        assert eid == bad.evidence_id

    def test_validate_and_split_keeps_valid(self):
        """validate_and_split returns valid envelopes."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        valid, rejected = relay.validate_and_split([env])

        assert len(valid) == 1
        assert valid[0].evidence_id == env.evidence_id
        assert len(rejected) == 0

    def test_quarantine_schema_override(self):
        """Envelope with shared-field override in layer_payload quarantined."""
        relay = LocalSyncRelay(lan_available=True)
        bad = _make_envelope(
            layer_payload={"sync_status": "enterprise_reconciled"},
        )

        valid, rejected = relay.validate_and_split([bad])

        assert len(valid) == 0
        assert len(rejected) == 1
        assert "override" in rejected[0][1] or "layer_payload" in rejected[0][1]


# ===========================================================================
# 6. No canonical auto-promotion
# ===========================================================================


class TestNoCanonicalAutoPromotion:
    """Local evidence must not become canonical by local action alone."""

    def test_relay_never_sets_enterprise_status(self):
        """Relay never produces enterprise_received or enterprise_reconciled status."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        result = relay.sync_batch([env])

        # The relay returns accepted IDs but sync_status lives on the
        # envelope, which is frozen. The relay does not mutate it.
        assert env.sync_status == "local"

    def test_relay_no_enterprise_sync_status_in_result(self):
        """SyncBatchResult does not contain enterprise reconciliation fields."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        result = relay.sync_batch([env])

        # BatchResult has no reconciliation_status or canonical fields
        assert not hasattr(result, "reconciliation_status")
        assert not hasattr(result, "canonical")

    def test_provisional_flag_preserved(self):
        """Local evidence retains provisional=True in layer_payload."""
        env = _make_envelope(
            layer_payload={
                "device_site_id": "device-abc",
                "local_decision": "allow",
                "provisional": True,
            }
        )
        assert env.layer_payload is not None
        assert env.layer_payload.get("provisional") is True

    def test_local_sync_status_not_upgraded(self):
        """Relay does not change sync_status to enterprise_received."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope(sync_status="local")
        original_status = env.sync_status

        relay.sync_batch([env])

        # Envelope is frozen — relay cannot mutate it
        assert env.sync_status == original_status == "local"


# ===========================================================================
# 7. JSONL batch format
# ===========================================================================


class TestJSONLBatchFormat:
    """JSONL batch format: header line + evidence lines."""

    def test_batch_first_line_is_header(self):
        """First JSONL line is the batch header."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        jsonl = relay.build_jsonl_batch([env], SyncTarget.LAN)
        lines = jsonl.strip().split("\n")

        assert len(lines) == 2  # header + 1 evidence
        header = json.loads(lines[0])
        assert "batch_id" in header
        assert "source_layer" in header
        assert "target_layer" in header
        assert "evidence_count" in header
        assert header["evidence_count"] == 1

    def test_evidence_line_is_envelope(self):
        """Second line is a valid evidence envelope dict."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        jsonl = relay.build_jsonl_batch([env], SyncTarget.LAN)
        lines = jsonl.strip().split("\n")

        evidence = json.loads(lines[1])
        assert evidence["evidence_id"] == env.evidence_id
        assert evidence["sequence_number"] == env.sequence_number
        assert evidence["sync_status"] == env.sync_status

    def test_multiple_evidence_lines(self):
        """Each envelope becomes one JSON line."""
        relay = LocalSyncRelay(lan_available=True)
        envelopes = _make_envelopes(5)

        jsonl = relay.build_jsonl_batch(envelopes, SyncTarget.LAN)
        lines = jsonl.strip().split("\n")

        assert len(lines) == 6  # header + 5 evidence
        header = json.loads(lines[0])
        assert header["evidence_count"] == 5
        assert header["sequence_start"] == 1
        assert header["sequence_end"] == 5

    def test_each_line_valid_json(self):
        """Every line in the batch is valid JSON."""
        relay = LocalSyncRelay(lan_available=True)
        envelopes = _make_envelopes(3)

        jsonl = relay.build_jsonl_batch(envelopes, SyncTarget.LAN)

        for line in jsonl.strip().split("\n"):
            parsed = json.loads(line)
            assert isinstance(parsed, dict)

    def test_batch_ends_with_newline(self):
        """JSONL batch ends with a trailing newline."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        jsonl = relay.build_jsonl_batch([env], SyncTarget.LAN)

        assert jsonl.endswith("\n")

    def test_header_contains_batch_metadata(self):
        """Header includes all required metadata fields."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        jsonl = relay.build_jsonl_batch([env], SyncTarget.LAN)
        header = json.loads(jsonl.strip().split("\n")[0])

        assert "batch_id" in header
        assert "source_layer" in header
        assert "target_layer" in header
        assert "sequence_start" in header
        assert "sequence_end" in header
        assert "evidence_count" in header
        assert "sent_at" in header

    def test_evidence_fields_preserved(self):
        """All shared envelope fields preserved in JSONL output."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope(
            tenant_id="tenant-1",
            org_id="org-42",
            clock_skew_estimate_ms=50,
            policy_version="v2.1.0",
            policy_hash="ef" * 32,
            regulatory_attention=True,
            regulatory_domains=["HIPAA"],
            data_class=["PHI"],
            jurisdiction=["US"],
            signature="sig-abc",
        )

        jsonl = relay.build_jsonl_batch([env], SyncTarget.LAN)
        ev_dict = json.loads(jsonl.strip().split("\n")[1])

        assert ev_dict["tenant_id"] == "tenant-1"
        assert ev_dict["org_id"] == "org-42"
        assert ev_dict["policy_version"] == "v2.1.0"
        assert ev_dict["regulatory_attention"] is True
        assert ev_dict["regulatory_domains"] == ["HIPAA"]


# ===========================================================================
# 8. Edge cases
# ===========================================================================


class TestEdgeCases:
    """Boundary conditions and edge cases."""

    def test_single_evidence_batch(self):
        """Single envelope batch works correctly."""
        relay = LocalSyncRelay(lan_available=True)
        env = _make_envelope()

        result = relay.sync_batch([env])

        assert len(result.accepted_evidence_ids) == 1
        assert result.accepted_evidence_ids[0] == env.evidence_id

    def test_large_batch(self):
        """Batch with many envelopes builds correctly."""
        relay = LocalSyncRelay(lan_available=True)
        envelopes = _make_envelopes(100)

        jsonl = relay.build_jsonl_batch(envelopes, SyncTarget.LAN)
        lines = jsonl.strip().split("\n")

        assert len(lines) == 101  # header + 100 evidence

    def test_sequence_tracking(self):
        """Batch tracks sequence_start and sequence_end correctly."""
        relay = LocalSyncRelay(lan_available=True)
        envelopes = _make_envelopes(10, start_seq=100)

        jsonl = relay.build_jsonl_batch(envelopes, SyncTarget.LAN)
        header = json.loads(jsonl.strip().split("\n")[0])

        assert header["sequence_start"] == 100
        assert header["sequence_end"] == 109

    def test_default_retry_record(self):
        """Unknown evidence_id returns empty RetryRecord."""
        relay = LocalSyncRelay(lan_available=True)

        record = relay.get_retry_record("nonexistent-id")

        assert record.attempt == 0
        assert not record.permanent_failure
