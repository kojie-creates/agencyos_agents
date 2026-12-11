"""
WQ-UNI-3320 — Shared evidence envelope validation.

Validates:
  - Valid envelope passes all checks
  - Missing required fields detected
  - Invalid enum values rejected
  - Invalid timestamp format rejected
  - Bad (empty/missing) integrity hash rejected
  - Illegal shared-field override through layer_payload detected
  - Explicit unknown/missing states preserved
"""

from __future__ import annotations

from typing import Any

import pytest

from src.protocols.runtime.evidence.shared_envelope import (
    EvidenceOrigin,
    EvidenceType,
    ReferenceTimeSource,
    SHARED_FIELD_NAMES,
    SyncStatus,
)
from src.protocols.runtime.evidence.envelope_validator import validate_envelope


# ---------------------------------------------------------------------------
# Factory — build a valid baseline envelope dict
# ---------------------------------------------------------------------------

_TS = "2026-05-10T12:00:00.123456789Z"
_UUID = "00000000-0000-4000-8000-000000000001"


def _make_envelope(**overrides: Any) -> dict[str, Any]:
    """Return a valid shared evidence envelope dict."""
    base: dict[str, Any] = {
        "evidence_id": _UUID,
        "receipt_id": "00000000-0000-4000-8000-000000000002",
        "layer_id": "local:device-abc",
        "sequence_number": 1,
        "timestamp": _TS,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": "decision",
        "action_hash": "ab" * 32,  # 64 hex chars
        "sync_status": "local",
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
    }
    base.update(overrides)
    return base


# ===========================================================================
# 1. Valid envelope
# ===========================================================================


class TestValidEnvelope:
    """A well-formed envelope must pass with zero errors."""

    def test_minimal_valid(self):
        """Minimal envelope with only required fields."""
        result = validate_envelope(_make_envelope())
        assert result.valid
        assert result.errors == ()

    def test_full_valid(self):
        """Envelope with all optional fields populated."""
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
            layer_payload={"local_decision": "allow"},
        )
        result = validate_envelope(env)
        assert result.valid
        assert result.errors == ()

    def test_empty_previous_hash_valid(self):
        """Empty previous_evidence_hash (first in chain) is valid."""
        result = validate_envelope(_make_envelope(previous_evidence_hash=""))
        assert result.valid

    def test_null_optional_fields_valid(self):
        """Explicit None for optional fields is valid."""
        env = _make_envelope(
            tenant_id=None,
            org_id=None,
            clock_skew_estimate_ms=None,
            policy_version=None,
            policy_hash=None,
            regulatory_attention=None,
            regulatory_domains=[],
            data_class=None,
            jurisdiction=None,
            signature=None,
            layer_payload=None,
        )
        result = validate_envelope(env)
        assert result.valid
        assert result.errors == ()

    def test_all_enum_values_accept(self):
        """Every value in each enum is accepted."""
        for ts in ReferenceTimeSource:
            result = validate_envelope(
                _make_envelope(reference_time_source=ts.value)
            )
            assert result.valid, f"reference_time_source={ts.value!r}: {result.errors}"

        for origin in EvidenceOrigin:
            result = validate_envelope(
                _make_envelope(evidence_origin=origin.value)
            )
            assert result.valid, f"evidence_origin={origin.value!r}: {result.errors}"

        for et in EvidenceType:
            result = validate_envelope(
                _make_envelope(evidence_type=et.value)
            )
            assert result.valid, f"evidence_type={et.value!r}: {result.errors}"

        for ss in SyncStatus:
            result = validate_envelope(
                _make_envelope(sync_status=ss.value)
            )
            assert result.valid, f"sync_status={ss.value!r}: {result.errors}"


# ===========================================================================
# 2. Missing required fields
# ===========================================================================


class TestMissingRequiredFields:
    """Each required field, when missing, must produce an error."""

    @pytest.mark.parametrize(
        "field",
        [
            "evidence_id",
            "receipt_id",
            "layer_id",
            "sequence_number",
            "timestamp",
            "reference_time_source",
            "evidence_origin",
            "evidence_type",
            "action_hash",
            "sync_status",
            "integrity_hash",
        ],
    )
    def test_missing_field(self, field):
        """Deleting a required field produces a validation error."""
        env = _make_envelope()
        del env[field]
        result = validate_envelope(env)
        assert not result.valid
        assert any(
            e.startswith(field) for e in result.errors
        ), f"Expected error for {field!r}, got: {result.errors}"

    def test_multiple_missing_fields(self):
        """Multiple missing fields produce multiple errors."""
        env = _make_envelope()
        for f in ("evidence_id", "layer_id", "timestamp", "action_hash"):
            del env[f]
        result = validate_envelope(env)
        assert not result.valid
        assert len(result.errors) >= 4


# ===========================================================================
# 3. Invalid enum values
# ===========================================================================


class TestInvalidEnum:
    """Invalid enum string values must be rejected."""

    @pytest.mark.parametrize(
        "field,bad_value",
        [
            ("reference_time_source", "coconut_time"),
            ("evidence_origin", "alien_provenance"),
            ("evidence_type", "unicorn_sighting"),
            ("sync_status", "quantum_entangled"),
        ],
    )
    def test_invalid_enum_value(self, field, bad_value):
        """An unrecognized enum string must be flagged."""
        result = validate_envelope(_make_envelope(**{field: bad_value}))
        assert not result.valid
        assert any(field in e for e in result.errors)

    def test_enum_non_string_type(self):
        """Non-string type for enum field must be rejected."""
        result = validate_envelope(_make_envelope(reference_time_source=42))
        assert not result.valid


# ===========================================================================
# 4. Invalid timestamp
# ===========================================================================


class TestInvalidTimestamp:
    """Timestamps must be RFC 3339 with optional nanosecond fraction."""

    @pytest.mark.parametrize(
        "bad_ts",
        [
            "2026-01-01",                    # date only
            "12:00:00Z",                     # time only
            "2026-01-01T12:00:00",           # no timezone
            "2026-01-01T12:00:00.abcZ",      # non-numeric fractional
            "not-a-timestamp",
            "",
            "2026-13-01T12:00:00Z",          # month 13
            "2026-01-01T25:00:00Z",          # hour 25
        ],
    )
    def test_bad_timestamp(self, bad_ts):
        """Invalid timestamp formats flagged, not silently canonicalized."""
        result = validate_envelope(_make_envelope(timestamp=bad_ts))
        assert not result.valid
        assert any("timestamp" in e for e in result.errors)

    def test_missing_timestamp(self):
        """Timestamp must not be silently defaulted."""
        env = _make_envelope()
        del env["timestamp"]
        result = validate_envelope(env)
        assert not result.valid

    def test_non_string_timestamp(self):
        """Non-string timestamp must be rejected."""
        result = validate_envelope(_make_envelope(timestamp=123456))
        assert not result.valid


# ===========================================================================
# 5. Bad integrity hash
# ===========================================================================


class TestBadIntegrityHash:
    """integrity_hash must be non-empty string."""

    def test_empty_integrity_hash(self):
        """Empty string for integrity_hash is invalid."""
        result = validate_envelope(_make_envelope(integrity_hash=""))
        assert not result.valid

    def test_missing_integrity_hash(self):
        """Missing integrity_hash key is invalid."""
        env = _make_envelope()
        del env["integrity_hash"]
        result = validate_envelope(env)
        assert not result.valid

    def test_non_string_integrity_hash(self):
        """Non-string integrity hash is invalid."""
        result = validate_envelope(_make_envelope(integrity_hash=None))
        assert not result.valid

    def test_empty_action_hash(self):
        """Empty action_hash is invalid."""
        result = validate_envelope(_make_envelope(action_hash=""))
        assert not result.valid


# ===========================================================================
# 6. Illegal shared-field override through layer_payload
# ===========================================================================


class TestLayerPayloadOverrides:
    """layer_payload must not override shared envelope fields."""

    @pytest.mark.parametrize(
        "shared_field",
        sorted(SHARED_FIELD_NAMES - {"layer_payload"}),
    )
    def test_override_each_shared_field(self, shared_field):
        """Each shared field name flagged as override in layer_payload."""
        env = _make_envelope(
            layer_payload={shared_field: "sneaky"},
        )
        result = validate_envelope(env)
        assert not result.valid
        assert any("layer_payload" in e for e in result.errors)
        assert any(shared_field in e for e in result.errors)

    def test_multiple_overrides(self):
        """Multiple overrides produce single error with all field names."""
        env = _make_envelope(
            layer_payload={
                "evidence_id": "fake",
                "timestamp": "fake",
                "sync_status": "fake",
            },
        )
        result = validate_envelope(env)
        assert not result.valid
        # One error line mentioning all three
        override_errors = [e for e in result.errors if "override" in e]
        assert len(override_errors) >= 1
        assert "evidence_id" in override_errors[0]
        assert "timestamp" in override_errors[0]
        assert "sync_status" in override_errors[0]

    def test_non_dict_layer_payload(self):
        """Non-dict layer_payload must be rejected."""
        result = validate_envelope(_make_envelope(layer_payload="not-a-dict"))
        assert not result.valid


# ===========================================================================
# 7. Explicit unknown / missing states preserved
# ===========================================================================


class TestUnknownMissingStates:
    """
    Validate does not canonicalize unknown or missing states.

    Explicit None for optional fields, empty lists, and missing keys
    are reported as-is — never silently defaulted.
    """

    def test_null_regulatory_attention(self):
        """Explicit None for regulatory_attention is not coerced to False."""
        result = validate_envelope(
            _make_envelope(regulatory_attention=None)
        )
        # None for bool-optional field is valid
        assert result.valid
        assert result.errors == ()

    def test_missing_regulatory_attention(self):
        """Missing regulatory_attention key is valid."""
        env = _make_envelope()
        env.pop("regulatory_attention", None)
        result = validate_envelope(env)
        assert result.valid

    def test_missing_optional_fields_no_errors(self):
        """All optional fields can be absent without errors."""
        env = _make_envelope()
        for f in (
            "tenant_id",
            "org_id",
            "clock_skew_estimate_ms",
            "policy_version",
            "policy_hash",
            "regulatory_attention",
            "regulatory_domains",
            "data_class",
            "jurisdiction",
            "signature",
            "layer_payload",
        ):
            env.pop(f, None)
        result = validate_envelope(env)
        assert result.valid

    def test_empty_regulatory_domains_preserved(self):
        """Empty regulatory_domains list is valid (no domain flagged)."""
        result = validate_envelope(
            _make_envelope(regulatory_attention=False, regulatory_domains=[])
        )
        assert result.valid

    def test_unknown_optional_field_no_error(self):
        """Unknown optional field does not cause validation error."""
        env = _make_envelope(
            layer_payload={"some_new_future_field": "future_value"}
        )
        result = validate_envelope(env)
        assert result.valid

    # --- WQ-UNI-3332: EvidenceOrigin.unknown and .disputed ---

    def test_unknown_origin_valid(self):
        """EvidenceOrigin.unknown is a valid origin value."""
        result = validate_envelope(
            _make_envelope(evidence_origin="unknown")
        )
        assert result.valid
        assert result.errors == ()

    def test_disputed_origin_valid(self):
        """EvidenceOrigin.disputed is a valid origin value."""
        result = validate_envelope(
            _make_envelope(evidence_origin="disputed")
        )
        assert result.valid
        assert result.errors == ()

    def test_create_envelope_defaults_unknown(self):
        """create_envelope defaults evidence_origin to 'unknown' when origin is None."""
        from src.protocols.runtime.evidence.shared_envelope import create_envelope

        env = create_envelope(
            evidence_id=_UUID,
            receipt_id=_UUID,
            layer_id="local:device-abc",
            sequence_number=1,
            timestamp=_TS,
            evidence_origin=None,
        )
        assert env.evidence_origin == "unknown"

    def test_create_envelope_preserves_explicit_origin(self):
        """create_envelope preserves explicitly provided origin."""
        from src.protocols.runtime.evidence.shared_envelope import create_envelope

        env = create_envelope(
            evidence_id=_UUID,
            receipt_id=_UUID,
            layer_id="local:device-abc",
            sequence_number=1,
            timestamp=_TS,
            evidence_origin="system_observed",
        )
        assert env.evidence_origin == "system_observed"

    def test_direct_construction_defaults_unknown(self):
        """SharedEvidenceEnvelope() without evidence_origin defaults to 'unknown'."""
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id=_UUID,
            receipt_id=_UUID,
            layer_id="local:device-abc",
            sequence_number=1,
            timestamp=_TS,
        )
        assert env.evidence_origin == "unknown"

    def test_create_envelope_accepts_disputed(self):
        """create_envelope accepts disputed origin."""
        from src.protocols.runtime.evidence.shared_envelope import create_envelope

        env = create_envelope(
            evidence_id=_UUID,
            receipt_id=_UUID,
            layer_id="enterprise:tenant-1",
            sequence_number=5,
            timestamp=_TS,
            evidence_origin="disputed",
        )
        assert env.evidence_origin == "disputed"


# ===========================================================================
# 8. Additional edge cases
# ===========================================================================


class TestEdgeCases:
    """Boundary conditions and edge cases."""

    def test_invalid_layer_id_format(self):
        """layer_id must match layer:<id> pattern."""
        for bad in (
            "not-a-layer-id",
            "unknown:device",
            "local:",
            "lan:",
            "enterprise:",
        ):
            result = validate_envelope(_make_envelope(layer_id=bad))
            assert not result.valid, f"Expected fail for layer_id={bad!r}"

    def test_negative_sequence_number(self):
        """Negative sequence number rejected."""
        result = validate_envelope(_make_envelope(sequence_number=-1))
        assert not result.valid

    def test_sequence_number_uint64_overflow(self):
        """Sequence number exceeding uint64 max range rejected."""
        result = validate_envelope(
            _make_envelope(sequence_number=2**64)
        )
        assert not result.valid

    def test_bool_sequence_number(self):
        """Boolean passed as sequence number rejected."""
        result = validate_envelope(_make_envelope(sequence_number=False))
        assert not result.valid

    def test_invalid_evidence_id(self):
        """Non-UUID evidence_id flagged."""
        result = validate_envelope(_make_envelope(evidence_id="not-a-uuid"))
        assert not result.valid
        assert any("evidence_id" in e for e in result.errors)

    def test_non_uuid4_version(self):
        """UUID but not version 4 flagged."""
        result = validate_envelope(
            _make_envelope(evidence_id="00000000-0000-1000-8000-000000000001")
        )
        assert not result.valid
        assert any("UUID4" in e for e in result.errors)

    def test_non_string_action_hash(self):
        """Non-string action_hash flagged."""
        result = validate_envelope(_make_envelope(action_hash=123))
        assert not result.valid

    def test_whitespace_only_strings(self):
        """Whitespace-only is non-empty but not valid in most contexts."""
        result = validate_envelope(_make_envelope(action_hash="   "))
        assert result.valid  # non-empty string is good enough for schema
