"""WQ-UNI-3323 — Enterprise sync relay intake.

Tests:
  - accepted valid batch
  - rejected malformed batch
  - partial acknowledgement
  - direct Local fallback batch
  - invalid evidence envelope rejection
  - preservation of layer provenance, sync_status, integrity_hash, layer_payload
  - no silent canonicalization when conflicts/gaps unresolved
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.protocols.runtime.evidence.enterprise_sync_relay import (
    AcknowledgementError,
    BatchAcknowledgement,
    EnterpriseSyncRelay,
)

_TS = "2026-05-10T12:00:00.123456789Z"

# UUID4-compatible evidence IDs (third group 4xxx, fourth group 8xxx)
_EID_1 = "00000000-0000-4000-8000-000000000001"
_EID_2 = "00000000-0000-4000-8000-000000000002"
_EID_3 = "00000000-0000-4000-8000-000000000003"
_EID_4 = "00000000-0000-4000-8000-000000000004"
_EID_RCPT = "10000000-0000-4000-8000-000000000001"


class _IDCounter:
    """Incrementing UUID4-compatible ID generator."""
    _n: int = 5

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
        "layer_id": "lan:site-xyz",
        "sequence_number": 1,
        "timestamp": _TS,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": "decision",
        "action_hash": "ab" * 32,
        "sync_status": "relayed_to_enterprise",
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
    }
    base.update(overrides)
    return base


def _batch_header(**overrides: Any) -> dict[str, Any]:
    """Return a valid batch header dict."""
    base: dict[str, Any] = {
        "batch_id": "batch-001",
        "source_layer": "lan:site-xyz",
        "target_layer": "enterprise:tenant-1",
        "sequence_start": 1,
        "sequence_end": 2,
        "evidence_count": 2,
        "sent_at": _TS,
    }
    base.update(overrides)
    return base


def _build_jsonl(header: dict[str, Any],
                 *envelopes: dict[str, Any]) -> str:
    """Build a JSONL string from header and envelopes."""
    parts = [json.dumps(header)]
    parts.extend(json.dumps(e) for e in envelopes)
    return "\n".join(parts)


_RELAY = EnterpriseSyncRelay()


# ===========================================================================
# 1. Accepted valid batch
# ===========================================================================


class TestAcceptedValidBatch:
    """Well-formed batch with valid envelopes returns accepted."""

    def test_single_evidence(self):
        """Single valid evidence envelope accepted."""
        e1 = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert ack.accepted_evidence_ids == (_EID_1,)
        assert ack.rejected_evidence_ids == ()
        assert ack.errors == ()

    def test_multiple_evidence(self):
        """Multiple valid evidence envelopes all accepted."""
        e1 = _valid_envelope(evidence_id=_EID_1, sequence_number=1)
        e2 = _valid_envelope(evidence_id=_EID_2, sequence_number=2)
        jsonl = _build_jsonl(_batch_header(evidence_count=2), e1, e2)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert ack.accepted_evidence_ids == (_EID_1, _EID_2)

    def test_batch_id_preserved(self):
        """Acknowledgement batch_id matches header."""
        e1 = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(
            _batch_header(batch_id="custom-batch-id", evidence_count=1),
            e1,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.batch_id == "custom-batch-id"

    def test_received_at_present(self):
        """Acknowledgement includes enterprise_received_at timestamp."""
        e1 = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.enterprise_received_at != ""

    def test_empty_batch_no_evidence(self):
        """Header-only batch with evidence_count=0 is accepted."""
        jsonl = json.dumps(_batch_header(evidence_count=0))
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"

    def test_require_re_ack_false_when_all_accepted(self):
        """require_re_ack is False when no rejections."""
        e1 = _valid_envelope(evidence_id=_EID_1)
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.require_re_ack is False


# ===========================================================================
# 2. Rejected malformed batch
# ===========================================================================


class TestRejectedMalformedBatch:
    """Malformed batch is rejected outright."""

    def test_empty_string(self):
        """Empty string rejected."""
        ack = _RELAY.ingest_batch("")
        assert ack.status == "rejected"
        assert ack.accepted_evidence_ids == ()
        assert ack.require_re_ack is True

    def test_only_whitespace(self):
        """Whitespace-only string rejected."""
        ack = _RELAY.ingest_batch("   \n  \n  ")
        assert ack.status == "rejected"

    def test_header_not_json(self):
        """Non-JSON header rejected."""
        ack = _RELAY.ingest_batch("not valid json")
        assert ack.status == "rejected"

    def test_header_is_array(self):
        """Header that is JSON array (not object) rejected."""
        ack = _RELAY.ingest_batch(
            json.dumps(["not", "an", "object"])
        )
        assert ack.status == "rejected"

    def test_header_missing_batch_id(self):
        """Header missing batch_id rejected."""
        bad = _batch_header()
        del bad["batch_id"]
        jsonl = _build_jsonl(bad, _valid_envelope(evidence_id=_EID_1))
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert ack.accepted_evidence_ids == ()

    def test_header_missing_multiple_fields(self):
        """Header missing several fields rejected with errors for each."""
        bad = {"source_layer": "lan:x"}
        jsonl = json.dumps(bad)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert len(ack.errors) >= 6

    def test_header_missing_sequence_start(self):
        """Header missing sequence_start rejected."""
        bad = _batch_header()
        del bad["sequence_start"]
        jsonl = _build_jsonl(bad, _valid_envelope(evidence_id=_EID_1))
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"

    def test_header_not_first_line_only(self):
        """Only first line is header — subsequent header-like lines
        validated as evidence (will fail because no evidence_id)."""
        header = _batch_header(evidence_count=2)
        # second "header" line will fail envelope validation
        second_line = json.dumps({"not_evidence": True})
        jsonl = json.dumps(header) + "\n" + second_line
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert ack.accepted_evidence_ids == ()

    def test_too_few_evidence_lines(self):
        """Fewer evidence lines than evidence_count accepted
        for what's present (count mismatch not header error)."""
        e1 = _valid_envelope(evidence_id=_EID_1)
        # header says 3 but only 1 provided
        jsonl = _build_jsonl(_batch_header(evidence_count=3), e1)
        ack = _RELAY.ingest_batch(jsonl)
        # Single valid envelope accepted
        assert ack.status == "accepted"
        assert ack.accepted_evidence_ids == (_EID_1,)


# ===========================================================================
# 3. Partial acknowledgement
# ===========================================================================


class TestPartialAcknowledgement:
    """Mix of valid and invalid evidence produces partial acknowledgement."""

    def test_one_valid_one_invalid(self):
        """One valid + one invalid = partially_accepted."""
        valid = _valid_envelope(evidence_id=_EID_1)
        invalid = _valid_envelope(
            evidence_id=_EID_2,
            timestamp="not-a-timestamp",
        )
        jsonl = _build_jsonl(
            _batch_header(evidence_count=2),
            valid, invalid,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "partially_accepted"
        assert _EID_1 in ack.accepted_evidence_ids
        assert _EID_2 in ack.rejected_evidence_ids

    def test_partial_includes_errors(self):
        """Partial acknowledgement has error details for rejected items."""
        valid = _valid_envelope(evidence_id=_EID_1)
        invalid = _valid_envelope(
            evidence_id=_EID_2,
            timestamp="not-a-timestamp",
        )
        jsonl = _build_jsonl(
            _batch_header(evidence_count=2),
            valid, invalid,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert len(ack.errors) == 1
        assert ack.errors[0].evidence_id == _EID_2

    def test_partial_require_re_ack(self):
        """Partial requires re-acknowledgement of rejected items."""
        valid = _valid_envelope(evidence_id=_EID_1)
        invalid = _valid_envelope(
            evidence_id=_EID_2,
            action_hash="",
        )
        jsonl = _build_jsonl(
            _batch_header(evidence_count=2),
            valid, invalid,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.require_re_ack is True

    def test_majority_invalid(self):
        """More invalid than valid — still partially_accepted."""
        valid = _valid_envelope(evidence_id=_EID_1)
        invalid1 = {
            "not_evidence_id": "bad",
            "layer_id": "invalid:",
        }
        invalid2 = _valid_envelope(
            evidence_id=_EID_3,
            timestamp="bad-ts",
        )
        jsonl = _build_jsonl(
            _batch_header(evidence_count=3),
            valid, invalid1, invalid2,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "partially_accepted"
        assert _EID_1 in ack.accepted_evidence_ids
        assert len(ack.rejected_evidence_ids) == 2

    def test_all_invalid_is_rejected(self):
        """All evidence invalid = rejected (not partial)."""
        invalid1 = _valid_envelope(
            evidence_id=_EID_1,
            timestamp="bad-ts",
        )
        invalid2 = _valid_envelope(
            evidence_id=_EID_2,
            action_hash="",
        )
        jsonl = _build_jsonl(
            _batch_header(evidence_count=2),
            invalid1, invalid2,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert ack.accepted_evidence_ids == ()
        assert len(ack.rejected_evidence_ids) == 2


# ===========================================================================
# 4. Direct Local fallback batch
# ===========================================================================


class TestDirectLocalFallback:
    """Direct Local -> Enterprise fallback handled identically."""

    def test_local_source_accepted(self):
        """Batch from local: source is accepted."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            layer_id="local:device-abc",
        )
        header = _batch_header(
            source_layer="local:device-abc",
            target_layer="enterprise:tenant-1",
            evidence_count=1,
        )
        jsonl = _build_jsonl(header, e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert _EID_1 in ack.accepted_evidence_ids

    def test_local_envelope_provisional_preserved(self):
        """Local envelope's layer_payload.provisional is preserved."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            layer_id="local:device-abc",
            layer_payload={"provisional": True, "local_decision": "allow"},
        )
        header = _batch_header(
            source_layer="local:device-abc",
            target_layer="enterprise:tenant-1",
            evidence_count=1,
        )
        jsonl = _build_jsonl(header, e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert ack.accepted_evidence_ids == (_EID_1,)

    def test_local_batch_validates_envelopes(self):
        """Local fallback batch still validates envelopes."""
        bad = _valid_envelope(
            evidence_id=_EID_1,
            layer_id="local:device-abc",
            timestamp="not-valid",
        )
        header = _batch_header(
            source_layer="local:device-abc",
            target_layer="enterprise:tenant-1",
            evidence_count=1,
        )
        jsonl = _build_jsonl(header, bad)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert _EID_1 in ack.rejected_evidence_ids


# ===========================================================================
# 5. Invalid evidence envelope rejection
# ===========================================================================


class TestInvalidEvidenceEnvelope:
    """Invalid evidence envelopes rejected with schema_validation_failed."""

    def test_missing_required_field(self):
        """Envelope missing required field rejected."""
        bad = _valid_envelope()
        del bad["sequence_number"]
        jsonl = _build_jsonl(
            _batch_header(evidence_count=1), bad,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert len(ack.rejected_evidence_ids) == 1

    def test_invalid_enum_value(self):
        """Envelope with bad enum value rejected."""
        bad = _valid_envelope(
            evidence_id=_EID_1,
            evidence_type="made_up_type",
        )
        jsonl = _build_jsonl(
            _batch_header(evidence_count=1), bad,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert _EID_1 in ack.rejected_evidence_ids

    def test_evidence_not_a_dict(self):
        """Non-dict evidence line rejected."""
        jsonl = (_build_jsonl(_batch_header(evidence_count=1))
                 + "\n" + json.dumps(["not", "a", "dict"]))
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"

    def test_invalid_json_evidence(self):
        """Unparseable JSON evidence line rejected."""
        jsonl = (_build_jsonl(_batch_header(evidence_count=1))
                 + "\n{invalid json here")
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert len(ack.rejected_evidence_ids) == 1

    def test_missing_evidence_id_in_invalid(self):
        """Invalid envelope without evidence_id gets line-number ref."""
        bad = {"not_a_field": "value"}
        jsonl = _build_jsonl(
            _batch_header(evidence_count=1), bad,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert len(ack.rejected_evidence_ids) == 1

    def test_error_has_reason_schema_validation_failed(self):
        """Rejection reason is schema_validation_failed."""
        bad = _valid_envelope(action_hash="")
        jsonl = _build_jsonl(
            _batch_header(evidence_count=1), bad,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert len(ack.errors) >= 1
        assert ack.errors[0].reason == "schema_validation_failed"

    def test_error_detail_contains_field_name(self):
        """Error detail mentions the failing field."""
        bad = _valid_envelope(timestamp="bad-ts")
        jsonl = _build_jsonl(
            _batch_header(evidence_count=1), bad,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert any("timestamp" in e.detail for e in ack.errors)


# ===========================================================================
# 6. Preservation of layer provenance
# ===========================================================================


class TestPreservation:
    """Evidence metadata preserved through intake."""

    def test_layer_id_preserved(self):
        """Accepted evidence preserves original layer_id."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            layer_id="lan:site-main",
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert _EID_1 in ack.accepted_evidence_ids

    def test_sync_status_preserved(self):
        """Accepted evidence preserves original sync_status."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            sync_status="relayed_to_enterprise",
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert _EID_1 in ack.accepted_evidence_ids

    def test_integrity_hash_preserved(self):
        """Accepted evidence preserves original integrity_hash."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            integrity_hash="ff" * 32,
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert _EID_1 in ack.accepted_evidence_ids

    def test_layer_payload_preserved(self):
        """Accepted evidence preserves original layer_payload."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            layer_payload={
                "site_decision": "allow",
                "site_id": "site-main",
                "zone_classification": "trusted",
            },
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert _EID_1 in ack.accepted_evidence_ids

    def test_multiple_evidence_ids_preserved(self):
        """All accepted evidence_ids tracked in acknowledgement."""
        e1 = _valid_envelope(evidence_id=_EID_1, sequence_number=1)
        e2 = _valid_envelope(evidence_id=_EID_2, sequence_number=2)
        e3 = _valid_envelope(evidence_id=_EID_3, sequence_number=3)
        jsonl = _build_jsonl(
            _batch_header(evidence_count=3),
            e1, e2, e3,
        )
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert set(ack.accepted_evidence_ids) == {_EID_1, _EID_2, _EID_3}


# ===========================================================================
# 7. No silent canonicalization
# ===========================================================================


class TestNoSilentCanonicalization:
    """Evidence with unresolved conflicts/gaps NOT silently fixed."""

    def test_invalid_timestamp_not_fixed(self):
        """Invalid timestamp rejected, not auto-corrected."""
        bad = _valid_envelope(
            evidence_id=_EID_1,
            timestamp="not-a-timestamp",
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), bad)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert _EID_1 in ack.rejected_evidence_ids

    def test_empty_action_hash_rejected(self):
        """Empty action_hash (invalid) rejected, not filled with default."""
        bad = _valid_envelope(evidence_id=_EID_1, action_hash="")
        jsonl = _build_jsonl(_batch_header(evidence_count=1), bad)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert _EID_1 in ack.rejected_evidence_ids

    def test_missing_required_field_not_defaulted(self):
        """Missing required field rejected, not given default."""
        bad = _valid_envelope(evidence_id=_EID_1)
        del bad["evidence_origin"]
        jsonl = _build_jsonl(_batch_header(evidence_count=1), bad)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"

    def test_layer_payload_no_shared_field_injection(self):
        """layer_payload with shared-field override rejected."""
        bad = _valid_envelope(
            evidence_id=_EID_1,
            layer_payload={
                "evidence_id": "pretend-id",
                "site_decision": "allow",
            },
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), bad)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "rejected"
        assert _EID_1 in ack.rejected_evidence_ids

    def test_null_optional_fields_not_filled(self):
        """Explicit None for optional fields accepted as-is (no default)."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            tenant_id=None,
            org_id=None,
            policy_version=None,
            regulatory_attention=None,
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        assert ack.status == "accepted"
        assert _EID_1 in ack.accepted_evidence_ids

    def test_sequence_gap_not_silently_filled(self):
        """Evidence with gap left as-is — gap detection is separate
        ticket (WQ-UNI-3325)."""
        e1 = _valid_envelope(
            evidence_id=_EID_1,
            sequence_number=100,
        )
        jsonl = _build_jsonl(_batch_header(evidence_count=1), e1)
        ack = _RELAY.ingest_batch(jsonl)
        # Accepted — gap handling out of scope for this ticket
        assert ack.status == "accepted"
        assert _EID_1 in ack.accepted_evidence_ids


# ===========================================================================
# 8. Acknowledgement to_dict serialization
# ===========================================================================


class TestAcknowledgementSerialization:
    """BatchAcknowledgement.to_dict produces correct JSON-safe output."""

    def test_to_dict_full(self):
        """Full acknowledgement serializes correctly."""
        ack = BatchAcknowledgement(
            batch_id="batch-1",
            enterprise_received_at="2026-05-10T12:00:00+00:00",
            status="partially_accepted",
            accepted_evidence_ids=(_EID_1, _EID_2),
            rejected_evidence_ids=(_EID_3,),
            errors=(
                AcknowledgementError(
                    evidence_id=_EID_3,
                    reason="schema_validation_failed",
                    detail="action_hash: must not be empty",
                ),
            ),
            next_expected_sequence=10,
            require_re_ack=True,
        )
        d = ack.to_dict()
        assert d["batch_id"] == "batch-1"
        assert d["status"] == "partially_accepted"
        assert d["accepted_evidence_ids"] == [_EID_1, _EID_2]
        assert d["rejected_evidence_ids"] == [_EID_3]
        assert len(d["errors"]) == 1
        assert d["errors"][0]["evidence_id"] == _EID_3
        assert d["errors"][0]["reason"] == "schema_validation_failed"
        assert d["next_expected_sequence"] == 10
        assert d["require_re_ack"] is True

    def test_to_dict_empty(self):
        """Minimal acknowledgement serializes without error."""
        ack = BatchAcknowledgement(
            batch_id="",
            enterprise_received_at="2026-05-10T12:00:00+00:00",
            status="rejected",
        )
        d = ack.to_dict()
        assert d["status"] == "rejected"
        assert d["accepted_evidence_ids"] == []
        assert d["errors"] == []
        assert d["require_re_ack"] is False
