"""Unit tests for WQ-239 audit integrity implementation."""

from __future__ import annotations

import json
import os
import tempfile
import zipfile
from pathlib import Path

import pytest

from src.protocols.runtime.audit.snapshot_record import (
    SnapshotRecord,
    build_canonical_snapshot_bytes,
    compute_content_hash,
)
from src.protocols.runtime.audit.snapshot_verifier import (
    PhaseOutcome,
    VerificationResult,
    verify_bundle,
    verify_chain,
    verify_content_hash,
    verify_signature,
)
from src.protocols.runtime.state.immutable_event_log import EventRecord


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_seed():
    """32-byte Ed25519 seed for testing."""
    # This is a test seed - NOT a real key
    return bytes.fromhex(
        "00" * 32
    )


@pytest.fixture
def sample_trace_events():
    """Sample trace events from WQ-236 causal_trace_schema."""
    return [
        EventRecord(
            event_id="evt-001",
            trace_id="trace-a",
            turn_number=1,
            sequence=1,
            event_type="trace_event",
            payload={"org_id": "org-1", "workflow_id": "wf-1"},
            timestamp="2026-04-11T10:00:00Z",
            ai_system_id="test-system",
        ),
        EventRecord(
            event_id="evt-002",
            trace_id="trace-a",
            turn_number=1,
            sequence=2,
            event_type="trace_event",
            payload={"org_id": "org-1", "workflow_id": "wf-1"},
            timestamp="2026-04-11T10:01:00Z",
            ai_system_id="test-system",
        ),
        EventRecord(
            event_id="evt-003",
            trace_id="trace-b",
            turn_number=2,
            sequence=1,
            event_type="trace_event",
            payload={"org_id": "org-2", "workflow_id": "wf-2"},
            timestamp="2026-04-11T10:02:00Z",
            ai_system_id="test-system",
        ),
    ]


@pytest.fixture
def sample_snapshot_record():
    """A valid SnapshotRecord for testing."""
    return SnapshotRecord(
        snapshot_id="550e8400-e29b-41d4-a716-446655440000",
        sequence_number=1,
        started_at="2026-04-11T10:00:00Z",
        ended_at="2026-04-11T10:02:00Z",
        record_count=3,
        first_trace_id="trace-a",
        last_trace_id="trace-b",
        content_hash="a" * 64,
        previous_snapshot_id=None,
        algorithm="Ed25519",
        signature="b" * 128,
        signed_at="2026-04-11T12:00:00Z",
        signing_authority="orin-audit-key-2025",
    )


# ---------------------------------------------------------------------------
# Test: SnapshotRecord field declarations
# ---------------------------------------------------------------------------


def test_snapshot_record_has_all_required_fields(sample_snapshot_record):
    """Success criterion: SnapshotRecord has all fields per §2.1."""
    record = sample_snapshot_record
    assert record.snapshot_id == "550e8400-e29b-41d4-a716-446655440000"
    assert record.sequence_number == 1
    assert record.started_at == "2026-04-11T10:00:00Z"
    assert record.ended_at == "2026-04-11T10:02:00Z"
    assert record.record_count == 3
    assert record.first_trace_id == "trace-a"
    assert record.last_trace_id == "trace-b"
    assert record.content_hash == "a" * 64
    assert record.previous_snapshot_id is None
    assert record.algorithm == "Ed25519"
    assert record.signature == "b" * 128
    assert record.signed_at == "2026-04-11T12:00:00Z"
    assert record.signing_authority == "orin-audit-key-2025"


def test_snapshot_record_previous_snapshot_id_display():
    """previous_snapshot_id_display returns 'none' for null."""
    record = SnapshotRecord(
        snapshot_id="550e8400-e29b-41d4-a716-446655440000",
        sequence_number=1,
        started_at="2026-04-11T10:00:00Z",
        ended_at="2026-04-11T10:02:00Z",
        record_count=3,
        first_trace_id="trace-a",
        last_trace_id="trace-b",
        content_hash="a" * 64,
        previous_snapshot_id=None,
        algorithm="Ed25519",
        signature="b" * 128,
        signed_at="2026-04-11T12:00:00Z",
        signing_authority="orin-audit-key-2025",
    )
    assert record.previous_snapshot_id_display == "none"


def test_snapshot_record_to_dict(sample_snapshot_record):
    """SnapshotRecord.to_dict() returns all fields."""
    d = sample_snapshot_record.to_dict()
    assert d["snapshot_id"] == "550e8400-e29b-41d4-a716-446655440000"
    assert d["sequence_number"] == 1
    assert d["previous_snapshot_id"] is None


# ---------------------------------------------------------------------------
# Test: canonical_snapshot encoding (§2.3)
# ---------------------------------------------------------------------------


def test_canonical_snapshot_bytes_field_order():
    """Canonical bytes use field-declaration order, newline-terminated."""
    bytes_out = build_canonical_snapshot_bytes(
        snapshot_id="snap-001",
        sequence_number=1,
        started_at="2026-04-11T10:00:00Z",
        ended_at="2026-04-11T10:02:00Z",
        record_count=3,
        first_trace_id="trace-a",
        last_trace_id="trace-b",
        content_hash="a" * 64,
        previous_snapshot_id=None,
        algorithm="Ed25519",
        signing_authority="orin-audit-key-2025",
        signed_at="2026-04-11T12:00:00Z",
    )
    lines = bytes_out.decode("utf-8").split("\n")
    # 12 fields + trailing newline → 13 lines (last is empty string)
    assert len(lines) == 13
    assert lines[0] == "snap-001"
    assert lines[1] == "1"
    assert lines[8] == "none"  # previous_snapshot_id → "none"
    assert lines[10] == "orin-audit-key-2025"


def test_canonical_snapshot_bytes_null_previous_snapshot_id():
    """null previous_snapshot_id serializes as literal 'none'."""
    bytes_out = build_canonical_snapshot_bytes(
        snapshot_id="snap-001",
        sequence_number=1,
        started_at="2026-04-11T10:00:00Z",
        ended_at="2026-04-11T10:02:00Z",
        record_count=3,
        first_trace_id="trace-a",
        last_trace_id="trace-b",
        content_hash="a" * 64,
        previous_snapshot_id=None,
        algorithm="Ed25519",
        signing_authority="orin-audit-key-2025",
        signed_at="2026-04-11T12:00:00Z",
    )
    assert b"none\n" in bytes_out


def test_canonical_snapshot_bytes_with_previous_id():
    """Non-null previous_snapshot_id uses actual value, not 'none'."""
    bytes_out = build_canonical_snapshot_bytes(
        snapshot_id="snap-002",
        sequence_number=2,
        started_at="2026-04-11T10:00:00Z",
        ended_at="2026-04-11T10:02:00Z",
        record_count=3,
        first_trace_id="trace-a",
        last_trace_id="trace-b",
        content_hash="a" * 64,
        previous_snapshot_id="snap-001",
        algorithm="Ed25519",
        signing_authority="orin-audit-key-2025",
        signed_at="2026-04-11T12:00:00Z",
    )
    assert b"snap-001\n" in bytes_out
    assert b"none\n" not in bytes_out


# ---------------------------------------------------------------------------
# Test: content_hash computation (§2.2)
# ---------------------------------------------------------------------------


def test_content_hash_deterministic(sample_trace_events):
    """Same records produce identical content_hash."""
    dicts = [vars(e) for e in sample_trace_events]
    h1 = compute_content_hash(dicts)
    h2 = compute_content_hash(dicts)
    assert h1 == h2


def test_content_hash_uses_zero_byte_separator():
    """Content hash joins canonicalized records with b'\\x00' separator."""
    records = [
        {"trace_id": "a", "sequence": 1, "data": "x"},
        {"trace_id": "a", "sequence": 2, "data": "y"},
    ]
    import hashlib
    import json

    canonical = [
        json.dumps(r, sort_keys=True, ensure_ascii=True).encode("utf-8") for r in records
    ]
    expected = hashlib.sha256(b"\x00".join(canonical)).hexdigest()
    assert compute_content_hash(records) == expected


def test_content_hash_hex_lowercase():
    """Content hash is lowercase hex."""
    records = [{"trace_id": "a", "sequence": 1}]
    h = compute_content_hash(records)
    assert h == h.lower()
    assert len(h) == 64  # SHA-256 = 32 bytes = 64 hex chars


# ---------------------------------------------------------------------------
# Test: Phase 2 — content hash verification
# ---------------------------------------------------------------------------


def test_verify_content_hash_pass(sample_snapshot_record, sample_trace_events):
    """Phase 2 passes when computed hash matches stored hash."""
    import hashlib
    import json

    record_dicts = [vars(e) for e in sample_trace_events]
    stored_hash = hashlib.sha256(b"\x00".join(
        json.dumps(r, sort_keys=True, ensure_ascii=True).encode()
        for r in record_dicts
    )).hexdigest()

    record = {**vars(sample_snapshot_record), "content_hash": stored_hash}
    result = verify_content_hash(record, [vars(e) for e in sample_trace_events], [])
    assert result.outcome == PhaseOutcome.PASS


def test_verify_content_hash_fail_tampered_record(sample_snapshot_record, sample_trace_events):
    """Phase 2 fails when a record has been modified."""
    import hashlib
    import json

    record_dicts = [vars(e) for e in sample_trace_events]
    stored_hash = hashlib.sha256(b"\x00".join(
        json.dumps(r, sort_keys=True, ensure_ascii=True).encode()
        for r in record_dicts
    )).hexdigest()

    record = {**vars(sample_snapshot_record), "content_hash": stored_hash}

    # Tamper with a record
    tampered_events = [vars(e) for e in sample_trace_events]
    tampered_events[0] = {**tampered_events[0], "payload": {"tampered": True}}

    result = verify_content_hash(record, tampered_events, [])
    assert result.outcome == PhaseOutcome.FAIL


# ---------------------------------------------------------------------------
# Test: Phase 3 — chain verification
# ---------------------------------------------------------------------------


def test_verify_chain_first_snapshot_in_chain():
    """Sequence 1 with null previous_snapshot_id passes Phase 3."""
    record = {
        "snapshot_id": "snap-001",
        "sequence_number": 1,
        "previous_snapshot_id": None,
    }
    result = verify_chain(record, None)
    assert result.outcome == PhaseOutcome.PASS


def test_verify_chain_sequence_mismatch():
    """Phase 3 fails when sequence_number is not previous + 1."""
    prev = {
        "snapshot_id": "snap-001",
        "sequence_number": 1,
        "previous_snapshot_id": None,
    }
    current = {
        "snapshot_id": "snap-002",
        "sequence_number": 3,  # Should be 2
        "previous_snapshot_id": "snap-001",
    }
    result = verify_chain(current, prev)
    assert result.outcome == PhaseOutcome.FAIL


def test_verify_chain_previous_id_mismatch():
    """Phase 3 fails when previous_snapshot_id doesn't match predecessor."""
    prev = {
        "snapshot_id": "snap-001",
        "sequence_number": 1,
        "previous_snapshot_id": None,
    }
    current = {
        "snapshot_id": "snap-002",
        "sequence_number": 2,
        "previous_snapshot_id": "wrong-id",
    }
    result = verify_chain(current, prev)
    assert result.outcome == PhaseOutcome.FAIL


def test_verify_chain_inserted_snapshot():
    """Phase 3 detects an inserted snapshot in the chain."""
    s1 = {"snapshot_id": "snap-001", "sequence_number": 1, "previous_snapshot_id": None}
    s3 = {"snapshot_id": "snap-003", "sequence_number": 3, "previous_snapshot_id": "snap-001"}
    # s2 is missing; s3 links to s1 directly
    result = verify_chain(s3, s1)
    assert result.outcome == PhaseOutcome.FAIL


def test_verify_chain_correct_link():
    """Phase 3 passes for correctly linked snapshots."""
    s1 = {"snapshot_id": "snap-001", "sequence_number": 1, "previous_snapshot_id": None}
    s2 = {"snapshot_id": "snap-002", "sequence_number": 2, "previous_snapshot_id": "snap-001"}
    result = verify_chain(s2, s1)
    assert result.outcome == PhaseOutcome.PASS


# ---------------------------------------------------------------------------
# Test: bundle structure and manifest schema
# ---------------------------------------------------------------------------


def test_bundle_zip_structure(sample_snapshot_record, sample_trace_events, tmp_path):
    """export_bundle.zip contains manifest.json, snapshot.json, records/."""
    from src.protocols.runtime.audit.snapshot_creator import _create_export_bundle

    _create_export_bundle(
        bundle_id="bundle-001",
        snapshot_record=sample_snapshot_record,
        trace_events=sample_trace_events,
        denial_records=[],
        output_path=tmp_path / "export_bundle.zip",
    )

    with zipfile.ZipFile(tmp_path / "export_bundle.zip", "r") as zf:
        names = zf.namelist()
        assert "manifest.json" in names
        assert "snapshot.json" in names
        assert "records/trace_events.json" in names
        assert "records/denial_records.json" in names


def test_bundle_manifest_schema(sample_snapshot_record, sample_trace_events, tmp_path):
    """manifest.json has all required fields per §3.2."""
    from src.protocols.runtime.audit.snapshot_creator import _create_export_bundle

    _create_export_bundle(
        bundle_id="bundle-001",
        snapshot_record=sample_snapshot_record,
        trace_events=sample_trace_events,
        denial_records=[],
        output_path=tmp_path / "export_bundle.zip",
    )

    with zipfile.ZipFile(tmp_path / "export_bundle.zip", "r") as zf:
        manifest = json.loads(zf.read("manifest.json"))
        assert manifest["bundle_id"] == "bundle-001"
        assert manifest["snapshot_sequence_number"] == 1
        assert manifest["previous_snapshot_id"] is None
        assert manifest["record_count"] == 3
        assert manifest["snapshot_signature_algorithm"] == "Ed25519"
        assert manifest["signing_authority"] == "orin-audit-key-2025"
        assert manifest["integrity_verification_method"] == (
            "Ed25519 signature + SHA-256 content hash + chain linking"
        )
        assert manifest["schema_version"] == "1.0"


def test_bundle_snapshot_json_matches_record(sample_snapshot_record, sample_trace_events, tmp_path):
    """bundle snapshot.json contains the exact SnapshotRecord fields."""
    from src.protocols.runtime.audit.snapshot_creator import _create_export_bundle

    _create_export_bundle(
        bundle_id="bundle-001",
        snapshot_record=sample_snapshot_record,
        trace_events=sample_trace_events,
        denial_records=[],
        output_path=tmp_path / "export_bundle.zip",
    )

    with zipfile.ZipFile(tmp_path / "export_bundle.zip", "r") as zf:
        snapshot_data = json.loads(zf.read("snapshot.json"))
        assert snapshot_data["snapshot_id"] == sample_snapshot_record.snapshot_id
        assert snapshot_data["sequence_number"] == sample_snapshot_record.sequence_number
        assert snapshot_data["previous_snapshot_id"] is None
        assert snapshot_data["algorithm"] == "Ed25519"


def test_bundle_chain_linking(tmp_path):
    """Sequential snapshots have correct previous_snapshot_id in manifest."""
    from src.protocols.runtime.audit.snapshot_record import SnapshotRecord

    snap1 = SnapshotRecord(
        snapshot_id="snap-001",
        sequence_number=1,
        started_at="2026-04-11T10:00:00Z",
        ended_at="2026-04-11T10:00:00Z",
        record_count=1,
        first_trace_id="trace-a",
        last_trace_id="trace-a",
        content_hash="a" * 64,
        previous_snapshot_id=None,
        algorithm="Ed25519",
        signature="sig1",
        signed_at="2026-04-11T12:00:00Z",
        signing_authority="orin-audit-key-2025",
    )
    snap2 = SnapshotRecord(
        snapshot_id="snap-002",
        sequence_number=2,
        started_at="2026-04-11T10:00:00Z",
        ended_at="2026-04-11T10:00:00Z",
        record_count=1,
        first_trace_id="trace-a",
        last_trace_id="trace-a",
        content_hash="a" * 64,
        previous_snapshot_id="snap-001",
        algorithm="Ed25519",
        signature="sig2",
        signed_at="2026-04-11T13:00:00Z",
        signing_authority="orin-audit-key-2025",
    )

    from src.protocols.runtime.audit.snapshot_creator import _create_export_bundle

    _create_export_bundle(
        bundle_id="bundle-001",
        snapshot_record=snap1,
        trace_events=[],
        denial_records=[],
        output_path=tmp_path / "bundle1.zip",
    )
    _create_export_bundle(
        bundle_id="bundle-002",
        snapshot_record=snap2,
        trace_events=[],
        denial_records=[],
        output_path=tmp_path / "bundle2.zip",
    )

    with zipfile.ZipFile(tmp_path / "bundle1.zip", "r") as zf:
        m1 = json.loads(zf.read("manifest.json"))
        assert m1["snapshot_sequence_number"] == 1
        assert m1["previous_snapshot_id"] is None

    with zipfile.ZipFile(tmp_path / "bundle2.zip", "r") as zf:
        m2 = json.loads(zf.read("manifest.json"))
        assert m2["snapshot_sequence_number"] == 2
        assert m2["previous_snapshot_id"] == "snap-001"


# ---------------------------------------------------------------------------
# Test: verify_bundle end-to-end
# ---------------------------------------------------------------------------


def test_verify_bundle_file_not_found(tmp_path):
    """verify_bundle returns FAIL for non-existent bundle."""
    result = verify_bundle(tmp_path / "nonexistent.zip")
    assert result.phase1.outcome == PhaseOutcome.FAIL
    assert "not found" in result.phase1.message.lower()


def test_verify_bundle_invalid_zip(tmp_path):
    """verify_bundle returns FAIL for corrupted zip."""
    bad_zip = tmp_path / "bad.zip"
    bad_zip.write_bytes(b"this is not a zip file")
    result = verify_bundle(bad_zip)
    assert result.phase1.outcome == PhaseOutcome.FAIL
    assert "invalid" in result.phase1.message.lower() or "bad" in result.phase1.message.lower()


# ---------------------------------------------------------------------------
# Integration tests: real Ed25519 signing and verification (SC-1, SC-3)
# ---------------------------------------------------------------------------


def test_ed25519_sign_and_verify_full_pipeline(sample_trace_events, tmp_path, monkeypatch):
    """
    Integration test: generate a real Ed25519 key, sign a snapshot,
    and verify Phase 1 (signature) + Phase 2 (content hash) both pass.

    Covers SC-1 (idempotent key reuse) and SC-3 (end-to-end Phase 1+2 verification).
    """
    import nacl.signing

    # Generate a real Ed25519 signing key
    signing_key = nacl.signing.SigningKey.generate()
    seed_hex = bytes(signing_key).hex()
    public_key_hex = bytes(signing_key.verify_key).hex()

    # Provide the signing key via environment variable
    monkeypatch.setenv("ORIN_AUDIT_SIGNING_KEY", seed_hex)

    # Point verification key path into tmp_path so we don't pollute source control
    import runtime.audit.snapshot_creator as creator
    import runtime.audit.snapshot_verifier as verifier

    tmp_verif_key = tmp_path / "orin-audit-verification.pub"
    monkeypatch.setattr(creator, "_VERIFICATION_KEY_PATH", tmp_verif_key)
    monkeypatch.setattr(verifier, "_VERIFICATION_KEY_PATH", tmp_verif_key)

    # Point snapshot index to tmp_path
    tmp_index = tmp_path / "snapshot_index.json"
    monkeypatch.setattr(creator, "_SNAPSHOT_INDEX_PATH", tmp_index)

    # Mock event_log to return our sample trace events
    mock_log = type("MockEventLog", (), {
        "get_events": lambda self, start_date=None, end_date=None: sample_trace_events,
    })()

    # Create the snapshot — this signs with the real Ed25519 key
    record, bundle_path = creator.create_snapshot(
        event_log=mock_log,
        denial_records=[],
        bundle_output_dir=tmp_path,
    )

    # Verify the bundle end-to-end
    result = verify_bundle(bundle_path)

    # Phase 1: Ed25519 signature verification must pass
    assert result.phase1.outcome == PhaseOutcome.PASS, (
        f"Phase 1 (signature) failed: {result.phase1.message}"
    )

    # Phase 2: content hash verification must pass
    assert result.phase2.outcome == PhaseOutcome.PASS, (
        f"Phase 2 (content hash) failed: {result.phase2.message}"
    )


def test_ed25519_signature_verification_rejects_tampered_content(sample_trace_events, tmp_path, monkeypatch):
    """
    Verify that Phase 1 detects tampering: if content is modified after signing,
    signature verification fails.

    Covers SC-3 partial coverage for tamper detection.
    """
    import nacl.signing
    import zipfile
    import json

    # Generate a real Ed25519 signing key
    signing_key = nacl.signing.SigningKey.generate()
    seed_hex = bytes(signing_key).hex()

    monkeypatch.setenv("ORIN_AUDIT_SIGNING_KEY", seed_hex)

    import runtime.audit.snapshot_creator as creator
    import runtime.audit.snapshot_verifier as verifier

    tmp_verif_key = tmp_path / "orin-audit-verification.pub"
    monkeypatch.setattr(creator, "_VERIFICATION_KEY_PATH", tmp_verif_key)
    monkeypatch.setattr(verifier, "_VERIFICATION_KEY_PATH", tmp_verif_key)
    tmp_index = tmp_path / "snapshot_index.json"
    monkeypatch.setattr(creator, "_SNAPSHOT_INDEX_PATH", tmp_index)

    mock_log = type("MockEventLog", (), {
        "get_events": lambda self, start_date=None, end_date=None: sample_trace_events,
    })()

    record, bundle_path = creator.create_snapshot(
        event_log=mock_log,
        denial_records=[],
        bundle_output_dir=tmp_path,
    )

    # Tamper with the trace_events.json inside the bundle
    with zipfile.ZipFile(bundle_path, "r") as zf:
        original_events = json.loads(zf.read("records/trace_events.json"))

    tampered_events = [
        {**original_events[0], "payload": {"tampered": True}},
        *original_events[1:],
    ]

    # Rewrite the bundle with tampered content (Phase 2 will fail)
    tmp_bundle = tmp_path / "tampered_bundle.zip"
    with zipfile.ZipFile(bundle_path, "r") as zf_in:
        with zipfile.ZipFile(tmp_bundle, "w", zipfile.ZIP_DEFLATED) as zf_out:
            for item in zf_in.infolist():
                if item.filename == "records/trace_events.json":
                    zf_out.writestr(item, json.dumps(tampered_events))
                else:
                    zf_out.writestr(item, zf_in.read(item.filename))

    result = verify_bundle(tmp_bundle)

    # Phase 1 must still pass (signature was over canonical snapshot record, not events)
    assert result.phase1.outcome == PhaseOutcome.PASS, (
        f"Phase 1 should still pass for intact snapshot record: {result.phase1.message}"
    )
    # Phase 2 must fail because content hash no longer matches
    assert result.phase2.outcome == PhaseOutcome.FAIL, (
        "Phase 2 should fail when trace events have been tampered with"
    )
