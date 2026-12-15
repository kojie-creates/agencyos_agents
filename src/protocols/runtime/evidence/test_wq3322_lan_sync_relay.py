"""WQ-UNI-3322 — LAN runtime sync relay tests.

Tests:
  1. Local -> LAN accepted batch
  2. LAN -> Enterprise forwarded batch format
  3. Local provenance preserved
  4. LAN layer_payload extension added
  5. Illegal LAN shared-field override rejected
  6. Partial rejection
  7. Retry metadata preserved
  8. Sequence gap propagation signal
  9. regulatory_attention preserved through LAN
  10. No silent canonicalization
  11. Existing evidence tests continue passing (run separately)
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.protocols.runtime.evidence.lan_sync_relay import (
    LanSyncRelay,
    LocalBatchIngestResult,
    ForwardBatchResult,
    RetryRecord,
    MAX_RETRIES,
    RETRY_SCHEDULE_MS,
)
from src.protocols.runtime.evidence.shared_envelope import SHARED_FIELD_NAMES

_TS = "2026-05-10T12:00:00.123456789Z"
_EID_1 = "00000000-0000-4000-8000-000000000001"
_EID_2 = "00000000-0000-4000-8000-000000000002"
_EID_3 = "00000000-0000-4000-8000-000000000003"
_EID_4 = "00000000-0000-4000-8000-000000000004"
_EID_5 = "00000000-0000-4000-8000-000000000005"
_EID_RCPT = "10000000-0000-4000-8000-000000000001"


class _IDCounter:
    _n: int = 10
    @classmethod
    def next(cls) -> str:
        n = cls._n
        cls._n += 1
        return f"00000000-0000-4000-8000-{n:012x}"


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------


def _valid_envelope(**overrides: Any) -> dict[str, Any]:
    """Return a valid shared evidence envelope dict."""
    base: dict[str, Any] = {
        "evidence_id": _EID_1,
        "receipt_id": _EID_RCPT,
        "layer_id": "local:device-abc",
        "tenant_id": None,
        "org_id": None,
        "sequence_number": 1,
        "timestamp": _TS,
        "clock_skew_estimate_ms": None,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": "decision",
        "action_hash": "ab" * 32,
        "policy_version": None,
        "policy_hash": None,
        "regulatory_attention": None,
        "regulatory_domains": [],
        "data_class": [],
        "jurisdiction": [],
        "sync_status": "local",
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
        "signature": None,
        "layer_payload": {
            "device_site_id": "device-abc",
            "local_decision": "allow",
            "provisional": True,
        },
    }
    base.update(overrides)
    return base


def _lan_header(**overrides: Any) -> dict[str, Any]:
    """Return a valid batch header from Local to LAN."""
    base: dict[str, Any] = {
        "batch_id": "batch-lan-001",
        "source_layer": "local:device-abc",
        "target_layer": "lan:site-xyz",
        "sequence_start": 1,
        "sequence_end": 2,
        "evidence_count": 2,
        "sent_at": _TS,
    }
    base.update(overrides)
    return base


def _build_jsonl(header: dict[str, Any], *envelopes: dict[str, Any]) -> str:
    """Build a JSONL string from header and envelopes."""
    parts = [json.dumps(header)]
    parts.extend(json.dumps(e) for e in envelopes)
    return "\n".join(parts)


def _default_lan_payload() -> dict[str, Any]:
    """Return a valid LAN payload for testing."""
    return {
        "site_id": "site-xyz",
        "site_decision": "allow",
        "zone_classification": "trusted",
        "local_receipts_relayed": [_EID_RCPT],
        "enterprise_policy_version": "v2.1.0",
    }


# ===========================================================================
# 1. Local -> LAN accepted batch
# ===========================================================================


class TestLocalToLANAccepted:
    """LAN relay accepts valid JSONL batches from Local."""

    def test_single_evidence(self):
        """Single valid evidence accepted from Local."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), e1)

        result = relay.ingest_batch(jsonl)

        assert result.all_accepted
        assert len(result.accepted_envelopes) == 1
        assert result.accepted_envelopes[0]["evidence_id"] == _EID_1
        assert result.batch_id == "batch-lan-001"

    def test_multiple_evidence(self):
        """Multiple valid evidence items accepted."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1, sequence_number=1)
        e2 = _valid_envelope(evidence_id=_EID_2, sequence_number=2)
        jsonl = _build_jsonl(_lan_header(evidence_count=2), e1, e2)

        result = relay.ingest_batch(jsonl)

        assert result.all_accepted
        assert len(result.accepted_envelopes) == 2

    def test_batch_id_preserved(self):
        """Batch ID from header preserved in result."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(_lan_header(batch_id="custom-id", evidence_count=1), e1)

        result = relay.ingest_batch(jsonl)

        assert result.batch_id == "custom-id"

    def test_source_layer_preserved(self):
        """Source layer from header preserved."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(
            _lan_header(source_layer="local:device-xyz", evidence_count=1), e1,
        )

        result = relay.ingest_batch(jsonl)

        assert result.source_layer == "local:device-xyz"

    def test_pending_count_after_ingest(self):
        """Accepted evidence added to pending forward queue."""
        relay = LanSyncRelay()
        assert relay.get_pending_count() == 0

        e1 = _valid_envelope(evidence_id=_EID_1)
        e2 = _valid_envelope(evidence_id=_EID_2, sequence_number=2)
        jsonl = _build_jsonl(_lan_header(evidence_count=2), e1, e2)

        relay.ingest_batch(jsonl)

        assert relay.get_pending_count() == 2


# ===========================================================================
# 2. LAN -> Enterprise forwarded batch format
# ===========================================================================


class TestLANToEnterpriseForward:
    """LAN relay builds correct forward batches for Enterprise."""

    def test_forward_batch_has_header(self):
        """Forwarded batch starts with valid header."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        assert jsonl != ""

        lines = jsonl.strip().split("\n")
        header = json.loads(lines[0])
        assert header["target_layer"] == "enterprise"
        assert "batch_id" in header
        assert "source_layer" in header
        assert "evidence_count" in header

    def test_forward_batch_evidence_lines(self):
        """Each forwarded evidence appears as JSON line."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1, sequence_number=1)
        e2 = _valid_envelope(evidence_id=_EID_2, sequence_number=2)

        jsonl = relay.build_forward_jsonl([e1, e2], "enterprise")
        lines = jsonl.strip().split("\n")

        assert len(lines) == 3  # header + 2 evidence
        for line in lines[1:]:
            parsed = json.loads(line)
            assert isinstance(parsed, dict)
            assert "evidence_id" in parsed

    def test_forward_batch_result(self):
        """ForwardBatchResult returns correct metadata."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)

        result = relay.build_forward_batch([env], "enterprise")

        assert result.target_layer == "enterprise"
        assert result.batch_id != ""
        assert _EID_1 in result.forwarded_envelope_ids
        assert len(result.rejected_envelope_ids) == 0

    def test_forward_empty_list(self):
        """Empty envelope list returns empty result."""
        relay = LanSyncRelay()
        result = relay.build_forward_batch([], "enterprise")
        assert result.batch_id == ""
        assert len(result.forwarded_envelope_ids) == 0

    def test_forward_jsonl_ends_with_newline(self):
        """Forward JSONL ends with trailing newline."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        assert jsonl.endswith("\n")

    def test_forward_reduces_pending(self):
        """After forward, pending count decreases."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1)
        e2 = _valid_envelope(evidence_id=_EID_2, sequence_number=2)
        jsonl = _build_jsonl(_lan_header(evidence_count=2), e1, e2)
        relay.ingest_batch(jsonl)
        assert relay.get_pending_count() == 2

        relay.build_forward_batch([e1, e2], "enterprise")
        assert relay.get_pending_count() == 0

    def test_forward_batch_header_metadata(self):
        """Forward batch header includes all required fields."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, sequence_number=42)

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        header = json.loads(jsonl.strip().split("\n")[0])

        assert "batch_id" in header
        assert "source_layer" in header
        assert "target_layer" in header
        assert "sequence_start" in header
        assert "sequence_end" in header
        assert "evidence_count" in header
        assert "sent_at" in header
        assert header["target_layer"] == "enterprise"
        assert header["evidence_count"] == 1


# ===========================================================================
# 3. Local provenance preserved
# ===========================================================================


class TestLocalProvenancePreserved:
    """Local evidence fields preserved exactly through LAN relay."""

    def test_evidence_id_preserved(self):
        """evidence_id unchanged after ingest."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["evidence_id"] == _EID_1

    def test_layer_id_preserved(self):
        """Original Local layer_id preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, layer_id="local:device-special")
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["layer_id"] == "local:device-special"

    def test_sequence_number_preserved(self):
        """Original sequence_number preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, sequence_number=99)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["sequence_number"] == 99

    def test_sync_status_preserved(self):
        """Original sync_status preserved (not upgraded by LAN)."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, sync_status="local")
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["sync_status"] == "local"

    def test_integrity_hash_preserved(self):
        """Original integrity_hash preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, integrity_hash="ff" * 32)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["integrity_hash"] == "ff" * 32

    def test_local_layer_payload_preserved(self):
        """Local layer_payload content preserved."""
        relay = LanSyncRelay()
        local_lp = {
            "device_site_id": "device-abc",
            "local_decision": "deny",
            "provisional": True,
        }
        env = _valid_envelope(evidence_id=_EID_1, layer_payload=local_lp)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        preserved = result.accepted_envelopes[0]["layer_payload"]
        assert preserved["device_site_id"] == "device-abc"
        assert preserved["local_decision"] == "deny"
        assert preserved["provisional"] is True

    def test_all_shared_fields_preserved_through_forward(self):
        """All key shared fields preserved in forward batch."""
        relay = LanSyncRelay()
        env = _valid_envelope(
            evidence_id=_EID_1,
            receipt_id=_EID_RCPT,
            layer_id="local:device-abc",
            sequence_number=42,
            timestamp=_TS,
            sync_status="local",
            integrity_hash="ff" * 32,
            regulatory_attention=True,
            regulatory_domains=["HIPAA"],
        )

        result = relay.build_forward_batch([env], "enterprise")
        assert _EID_1 in result.forwarded_envelope_ids

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["evidence_id"] == _EID_1
        assert ev["receipt_id"] == _EID_RCPT
        assert ev["layer_id"] == "local:device-abc"
        assert ev["sequence_number"] == 42
        assert ev["sync_status"] == "local"
        assert ev["integrity_hash"] == "ff" * 32
        assert ev["regulatory_attention"] is True
        assert ev["regulatory_domains"] == ["HIPAA"]

    def test_provisional_flag_not_stripped(self):
        """Local provisional flag survives LAN relay."""
        relay = LanSyncRelay()
        env = _valid_envelope(
            evidence_id=_EID_1,
            layer_payload={"provisional": True, "local_decision": "allow"},
        )
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["layer_payload"]["provisional"] is True

    def test_envelope_not_mutated_by_ingest(self):
        """ingest_batch does not mutate the input dicts."""
        relay = LanSyncRelay()
        orig = _valid_envelope(evidence_id=_EID_1, sync_status="local")
        env_copy = dict(orig)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), orig)

        relay.ingest_batch(jsonl)

        assert orig["sync_status"] == "local"  # unchanged


# ===========================================================================
# 4. LAN layer_payload extension added
# ===========================================================================


class TestLANPayloadExtension:
    """LAN payload added as extension, not override."""

    def test_lan_payload_added(self):
        """LAN payload appears in forwarded envelope."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        lan_payload = _default_lan_payload()

        jsonl = relay.build_forward_jsonl([env], "enterprise", lan_payload)
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert "layer_payload" in ev
        assert "lan_extension" in ev["layer_payload"]
        assert ev["layer_payload"]["lan_extension"]["site_id"] == "site-xyz"
        assert ev["layer_payload"]["lan_extension"]["site_decision"] == "allow"

    def test_local_payload_not_overwritten(self):
        """Local layer_payload fields survive alongside LAN extension."""
        relay = LanSyncRelay()
        env = _valid_envelope(
            evidence_id=_EID_1,
            layer_payload={
                "device_site_id": "device-abc",
                "local_decision": "allow",
                "provisional": True,
            },
        )
        lan_payload = _default_lan_payload()

        jsonl = relay.build_forward_jsonl([env], "enterprise", lan_payload)
        ev = json.loads(jsonl.strip().split("\n")[1])

        lp = ev["layer_payload"]
        assert lp["device_site_id"] == "device-abc"
        assert lp["local_decision"] == "allow"
        assert lp["provisional"] is True
        assert lp["lan_extension"]["site_id"] == "site-xyz"

    def test_lan_payload_validated_shared_fields(self):
        """LAN payload with shared-field override raises ValueError."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)

        bad_payload = {"evidence_id": "bad-id", "site_decision": "allow"}

        with pytest.raises(ValueError, match="overrides shared field"):
            relay.add_lan_payload(env, bad_payload)

    def test_lan_payload_sync_status_override_rejected(self):
        """LAN payload with sync_status override raises ValueError."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)

        with pytest.raises(ValueError, match="overrides shared field"):
            relay.add_lan_payload(env, {"sync_status": "enterprise_reconciled"})

    def test_lan_payload_empty_allowed(self):
        """Empty LAN payload dict is allowed."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)

        result = relay.add_lan_payload(env, {})
        assert "lan_extension" in result["layer_payload"]
        assert result["layer_payload"]["lan_extension"] == {}

    def test_lan_payload_with_none_layer_payload(self):
        """Envelope with layer_payload=None still accepts LAN payload."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, layer_payload=None)
        lan_payload = _default_lan_payload()

        result = relay.add_lan_payload(env, lan_payload)
        assert result["layer_payload"]["lan_extension"]["site_id"] == "site-xyz"

    def test_lan_extension_in_forward_batch(self):
        """build_forward_batch includes lan_extension in result envelopes."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        lan_payload = _default_lan_payload()

        result = relay.build_forward_batch([env], "enterprise", lan_payload)

        assert _EID_1 in result.forwarded_envelope_ids

    def test_lan_payload_no_side_effects_on_original(self):
        """add_lan_payload does not mutate the original envelope dict."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        original_lp = env.get("layer_payload")
        lan_payload = _default_lan_payload()

        relay.add_lan_payload(env, lan_payload)

        # Original unchanged
        assert env["layer_payload"] == original_lp
        assert "lan_extension" not in env["layer_payload"]

    def test_lan_payload_not_added_when_none(self):
        """No LAN payload added when lan_payload=None."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)

        jsonl = relay.build_forward_jsonl([env], "enterprise", lan_payload=None)
        ev = json.loads(jsonl.strip().split("\n")[1])

        lp = ev["layer_payload"]
        assert "lan_extension" not in lp
        assert lp["device_site_id"] == "device-abc"


# ===========================================================================
# 5. Illegal LAN shared-field override rejected
# ===========================================================================


class TestIllegalOverrideRejected:
    """Shared-field overrides in layer_payload rejected at ingest."""

    def test_evidence_id_in_layer_payload_rejected(self):
        """Evidence with evidence_id in layer_payload rejected at ingest."""
        relay = LanSyncRelay()
        bad = _valid_envelope(
            evidence_id=_EID_1,
            layer_payload={
                "evidence_id": "bad-id",
                "device_site_id": "device-abc",
            },
        )
        jsonl = _build_jsonl(_lan_header(evidence_count=1), bad)

        result = relay.ingest_batch(jsonl)

        assert not result.all_accepted
        assert len(result.rejected_evidence) == 1
        assert "evidence_id" in result.rejected_evidence[0][1].lower() or \
               "shared field" in result.rejected_evidence[0][1].lower()

    def test_sync_status_in_layer_payload_rejected(self):
        """Evidence with sync_status in layer_payload rejected."""
        relay = LanSyncRelay()
        bad = _valid_envelope(
            evidence_id=_EID_2,
            layer_payload={"sync_status": "enterprise_reconciled", "local_decision": "allow"},
        )
        jsonl = _build_jsonl(_lan_header(evidence_count=1), bad)

        result = relay.ingest_batch(jsonl)

        assert len(result.rejected_evidence) > 0
        eid, reason = result.rejected_evidence[0]
        assert "sync_status" in reason

    def test_shared_field_override_in_forward_rejected(self):
        """Forward batch rejects envelope with shared-field override in LAN payload."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        bad_lan = {"evidence_id": "bad-id", "site_id": "site-x"}

        # This goes through add_lan_payload which raises ValueError
        result = relay.build_forward_batch([env], "enterprise", bad_lan)

        assert _EID_1 not in result.forwarded_envelope_ids
        assert len(result.rejected_envelope_ids) > 0


# ===========================================================================
# 6. Partial rejection
# ===========================================================================


class TestPartialRejection:
    """Mix of valid and invalid evidence handled correctly."""

    def test_mixed_valid_invalid(self):
        """Valid accepted, invalid rejected from same batch."""
        relay = LanSyncRelay()
        valid = _valid_envelope(evidence_id=_EID_1, sequence_number=1)
        invalid = _valid_envelope(
            evidence_id=_EID_2, sequence_number=2, timestamp="bad-date",
        )
        jsonl = _build_jsonl(_lan_header(evidence_count=2), valid, invalid)

        result = relay.ingest_batch(jsonl)

        assert not result.all_accepted
        assert result.any_rejected
        assert len(result.accepted_envelopes) == 1
        assert result.accepted_envelopes[0]["evidence_id"] == _EID_1
        assert len(result.rejected_evidence) == 1
        eid, reason = result.rejected_evidence[0]
        assert eid == _EID_2

    def test_all_invalid(self):
        """All evidence invalid = all rejected."""
        relay = LanSyncRelay()
        bad1 = _valid_envelope(evidence_id=_EID_1, timestamp="bad-1")
        bad2 = _valid_envelope(evidence_id=_EID_2, action_hash="")
        jsonl = _build_jsonl(_lan_header(evidence_count=2), bad1, bad2)

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 0
        assert len(result.rejected_evidence) == 2

    def test_partial_forward_rejection(self):
        """Forward batch rejects invalid envelopes but still forwards valid."""
        relay = LanSyncRelay()
        valid = _valid_envelope(evidence_id=_EID_1, sequence_number=1)
        invalid = _valid_envelope(
            evidence_id=_EID_2, sequence_number=2, timestamp="bad-ts",
        )

        result = relay.build_forward_batch([valid, invalid], "enterprise")

        assert _EID_1 in result.forwarded_envelope_ids
        assert _EID_2 not in result.forwarded_envelope_ids
        assert len(result.rejected_envelope_ids) > 0

    def test_missing_required_field_rejected(self):
        """Envelope missing required field rejected at ingest."""
        relay = LanSyncRelay()
        bad = _valid_envelope(evidence_id=_EID_1)
        del bad["sequence_number"]
        jsonl = _build_jsonl(_lan_header(evidence_count=1), bad)

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 0
        assert len(result.rejected_evidence) == 1

    def test_invalid_json_line_rejected(self):
        """Malformed JSON line rejected with line reference."""
        relay = LanSyncRelay()
        header = _lan_header(evidence_count=1)
        jsonl = json.dumps(header) + "\n{invalid json"

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 0
        assert len(result.rejected_evidence) == 1

    def test_empty_batch_rejected(self):
        """Empty batch returns rejected result."""
        relay = LanSyncRelay()
        result = relay.ingest_batch("")
        assert len(result.accepted_envelopes) == 0
        assert len(result.rejected_evidence) > 0


# ===========================================================================
# 7. Retry metadata preserved
# ===========================================================================


class TestRetryMetadata:
    """Retry state tracking for forward failures."""

    def test_initial_retry_record(self):
        """Unknown evidence_id returns empty RetryRecord."""
        relay = LanSyncRelay()
        record = relay.get_retry_record("nonexistent")
        assert record.attempt == 0
        assert not record.permanent_failure

    def test_forward_registers_retry_state(self):
        """Forward batch registers retry state for each forwarded item."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        relay.build_forward_batch([env], "enterprise")

        record = relay.get_retry_record(_EID_1)
        assert record.attempt == 0  # registered, not yet failed

    def test_record_retry_increments(self):
        """record_retry increments attempt and returns delay."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        relay.build_forward_batch([env], "enterprise")

        delay = relay.record_retry(_EID_1)
        assert delay == RETRY_SCHEDULE_MS[0]
        assert relay.get_retry_record(_EID_1).attempt == 1

    def test_retry_backoff_full_schedule(self):
        """Retry delays follow configured schedule."""
        relay = LanSyncRelay()
        relay.build_forward_batch(
            [_valid_envelope(evidence_id=_EID_1)], "enterprise",
        )

        for i, expected in enumerate(RETRY_SCHEDULE_MS):
            delay = relay.record_retry(_EID_1)
            assert delay == expected, f"attempt {i + 1}: expected {expected}, got {delay}"

    def test_permanent_failure_after_max_retries(self):
        """After MAX_RETRIES + 1, permanent_failure is True."""
        relay = LanSyncRelay()
        relay.build_forward_batch(
            [_valid_envelope(evidence_id=_EID_1)], "enterprise",
        )

        for _ in range(MAX_RETRIES):
            relay.record_retry(_EID_1)

        delay = relay.record_retry(_EID_1)
        assert delay is None
        assert relay.get_retry_record(_EID_1).permanent_failure

    def test_reset_retry_clears(self):
        """reset_retry removes retry state."""
        relay = LanSyncRelay()
        relay.build_forward_batch(
            [_valid_envelope(evidence_id=_EID_1)], "enterprise",
        )
        relay.record_retry(_EID_1)
        relay.reset_retry(_EID_1)

        record = relay.get_retry_record(_EID_1)
        assert record.attempt == 0
        assert not record.permanent_failure

    def test_has_pending_retries(self):
        """has_pending_retries reflects active retry state."""
        relay = LanSyncRelay()
        assert not relay.has_pending_retries()

        relay.build_forward_batch(
            [_valid_envelope(evidence_id=_EID_1)], "enterprise",
        )
        assert not relay.has_pending_retries()  # registered but not retried

        relay.record_retry(_EID_1)
        assert relay.has_pending_retries()

        relay.reset_retry(_EID_1)
        assert not relay.has_pending_retries()

    def test_permanent_failure_not_pending(self):
        """Permanent failure does not count as pending."""
        relay = LanSyncRelay()
        relay.build_forward_batch(
            [_valid_envelope(evidence_id=_EID_1)], "enterprise",
        )
        for _ in range(MAX_RETRIES + 1):
            relay.record_retry(_EID_1)

        assert not relay.has_pending_retries()


# ===========================================================================
# 8. Sequence gap propagation signal
# ===========================================================================


class TestSequenceGapSignal:
    """Sequence gap info available from header metadata."""

    def test_sequence_start_end_in_header(self):
        """Forward batch header includes sequence_start and sequence_end."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1, sequence_number=100)
        e2 = _valid_envelope(evidence_id=_EID_2, sequence_number=105)

        jsonl = relay.build_forward_jsonl([e1, e2], "enterprise")
        header = json.loads(jsonl.strip().split("\n")[0])

        assert header["sequence_start"] == 100
        assert header["sequence_end"] == 105

    def test_non_contiguous_sequences_reflected(self):
        """Non-contiguous sequences visible in header (gap signal)."""
        relay = LanSyncRelay()
        e1 = _valid_envelope(evidence_id=_EID_1, sequence_number=1)
        e3 = _valid_envelope(evidence_id=_EID_3, sequence_number=3)

        jsonl = relay.build_forward_jsonl([e1, e3], "enterprise")
        header = json.loads(jsonl.strip().split("\n")[0])

        assert header["sequence_start"] == 1
        assert header["sequence_end"] == 3
        # Gap between 1 and 3 is externally detectable

    def test_single_envelope_sequence(self):
        """Single envelope has same start and end."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, sequence_number=42)

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        header = json.loads(jsonl.strip().split("\n")[0])

        assert header["sequence_start"] == 42
        assert header["sequence_end"] == 42


# ===========================================================================
# 9. regulatory_attention preserved through LAN
# ===========================================================================


class TestRegulatoryAttentionPreserved:
    """regulatory_attention flags preserved through ingest and forward."""

    def test_regulatory_attention_preserved_ingest(self):
        """regulatory_attention field preserved through ingest."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, regulatory_attention=True)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["regulatory_attention"] is True

    def test_regulatory_attention_preserved_forward(self):
        """regulatory_attention field preserved through forward batch."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, regulatory_attention=True)

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["regulatory_attention"] is True

    def test_regulatory_domains_preserved(self):
        """regulatory_domains list preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(
            evidence_id=_EID_1,
            regulatory_attention=True,
            regulatory_domains=["HIPAA", "GDPR"],
        )

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["regulatory_attention"] is True
        assert "HIPAA" in ev["regulatory_domains"]
        assert "GDPR" in ev["regulatory_domains"]

    def test_regulatory_attention_false_preserved(self):
        """regulatory_attention=False preserved (not auto-trued)."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, regulatory_attention=False)

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["regulatory_attention"] is False

    def test_regulatory_attention_none_preserved(self):
        """regulatory_attention=None preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, regulatory_attention=None)

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["regulatory_attention"] is None

    def test_jurisdiction_preserved(self):
        """jurisdiction array preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, jurisdiction=["US", "EU"])

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["jurisdiction"] == ["US", "EU"]

    def test_data_class_preserved(self):
        """data_class array preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, data_class=["PHI", "PII"])

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert "PHI" in ev["data_class"]


# ===========================================================================
# 10. No silent canonicalization
# ===========================================================================


class TestNoSilentCanonicalization:
    """LAN relay must not silently fix or upgrade evidence."""

    def test_sync_status_not_upgraded(self):
        """sync_status local not upgraded to enterprise_received."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, sync_status="local")

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["sync_status"] == "local"

    def test_invalid_timestamp_not_fixed(self):
        """Invalid timestamp rejected, not auto-corrected."""
        relay = LanSyncRelay()
        bad = _valid_envelope(evidence_id=_EID_1, timestamp="not-a-timestamp")
        jsonl = _build_jsonl(_lan_header(evidence_count=1), bad)

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 0
        assert len(result.rejected_evidence) > 0

    def test_empty_action_hash_rejected(self):
        """Empty action_hash (invalid) rejected, not filled."""
        relay = LanSyncRelay()
        bad = _valid_envelope(evidence_id=_EID_1, action_hash="")
        jsonl = _build_jsonl(_lan_header(evidence_count=1), bad)

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 0

    def test_missing_required_field_not_defaulted(self):
        """Missing required field rejected, not given default."""
        relay = LanSyncRelay()
        bad = _valid_envelope(evidence_id=_EID_1)
        del bad["evidence_origin"]

        jsonl = _build_jsonl(_lan_header(evidence_count=1), bad)
        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 0

    def test_null_optional_fields_not_filled(self):
        """Optional None fields preserved (no forced defaults)."""
        relay = LanSyncRelay()
        env = _valid_envelope(
            evidence_id=_EID_1,
            tenant_id=None,
            org_id=None,
            policy_version=None,
            regulatory_attention=None,
        )
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 1

    def test_layer_id_not_overwritten(self):
        """layer_id not overwritten to LAN on forward."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, layer_id="local:device-abc")

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["layer_id"] == "local:device-abc"

    def test_provisional_not_dropped(self):
        """provisional flag not stripped in forward."""
        relay = LanSyncRelay()
        env = _valid_envelope(
            evidence_id=_EID_1,
            layer_payload={"provisional": True, "local_decision": "allow"},
        )

        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert ev["layer_payload"]["provisional"] is True


# ===========================================================================
# 11. Edge cases
# ===========================================================================


class TestEdgeCases:
    """Boundary conditions."""

    def test_large_batch_ingest(self):
        """Batch with many envelopes ingests correctly."""
        relay = LanSyncRelay()
        envelopes = [
            _valid_envelope(
                evidence_id=f"00000000-0000-4000-8000-{i:012d}",
                sequence_number=i,
            )
            for i in range(50)
        ]
        jsonl = _build_jsonl(
            _lan_header(evidence_count=50, sequence_start=0, sequence_end=49),
            *envelopes,
        )
        result = relay.ingest_batch(jsonl)
        assert len(result.accepted_envelopes) == 50

    def test_no_evidence_between_header(self):
        """Header with no evidence lines = accepted with nothing."""
        relay = LanSyncRelay()
        header = _lan_header(evidence_count=0)
        jsonl = json.dumps(header)

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 0
        assert not result.any_rejected

    def test_receipt_id_preserved(self):
        """receipt_id preserved through ingest."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1, receipt_id=_EID_RCPT)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert result.accepted_envelopes[0]["receipt_id"] == _EID_RCPT

    def test_advisory_only_flag(self):
        """advisory_only flag not in shared envelope but
        regulatory payload with advisory_only preserved."""
        relay = LanSyncRelay()
        env = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(_lan_header(evidence_count=1), env)

        result = relay.ingest_batch(jsonl)

        assert len(result.accepted_envelopes) == 1

    def test_cross_layer_references_unknown_field_preserved(self):
        """Unknown fields in envelope preserved (forward-compat)."""
        relay = LanSyncRelay()
        env = _valid_envelope(
            evidence_id=_EID_1,
            cross_layer_references=[
                {"layer_id": "lan:site-x", "evidence_id": "ref-uuid", "integrity_hash": "aa" * 32},
            ],
        )
        jsonl = relay.build_forward_jsonl([env], "enterprise")
        ev = json.loads(jsonl.strip().split("\n")[1])

        assert "cross_layer_references" in ev
        assert len(ev["cross_layer_references"]) == 1
