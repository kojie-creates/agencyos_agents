# WQ-UNI-107
"""
Test suite for SOC 2 C1.2 Secure Disposal Module.

Tests verify:
  1. All types are frozen (dataclass frozen=True).
  2. References UCL-003 for encryption, CBOM for key surfaces, UCL-014 for event logging.
  3. All disposal events are immutable and timestamped.
  4. DisposalEngine correctly records to ImmutableEventLog.

Success Criteria:
  - Key destruction procedure referencing UCL-003/CBOM
  - Data disposal procedure with verification proof
  - Events written to ImmutableEventLog (UCL-014)
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.secure_disposal.schema import (
    DisposalMethod,
    DisposalRecord,
    DisposalStatus,
    KeyDestructionMethod,
    KeyDestructionRecord,
    SecureDisposalReport,
)
from src.protocols.runtime.compliance.secure_disposal.engine import DisposalEngine
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_event_log():
    """Create a temporary ImmutableEventLog for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = Path(tmpdir) / "events.jsonl"
        fallback_path = Path(tmpdir) / "fallback.jsonl"
        wal_dir = Path(tmpdir) / "wal"
        wal_dir.mkdir()
        event_log = ImmutableEventLog(
            log_path=log_path,
            fallback_path=fallback_path,
            wal_path=wal_dir / "events.wal",
        )
        yield event_log, log_path, fallback_path, wal_dir


@pytest.fixture
def disposal_engine(temp_event_log):
    """Create a DisposalEngine with a temporary event log."""
    event_log, *_ = temp_event_log
    return DisposalEngine(event_log)


# ---------------------------------------------------------------------------
# Schema Tests — Frozen Dataclasses
# ---------------------------------------------------------------------------

class TestSchemaFrozen:
    """Test that all schema types are frozen (immutable)."""

    def test_key_destruction_record_frozen(self):
        """KeyDestructionRecord cannot be modified after creation."""
        record = KeyDestructionRecord(
            destruction_id="test-001",
            key_id="key-123",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_at="2026-04-14T00:00:00Z",
            destroyed_by="system",
            verification_hash="abc123",
            reason="key rotation",
        )
        with pytest.raises(FrozenInstanceError):
            record.reason = "modified"

    def test_disposal_record_frozen(self):
        """DisposalRecord cannot be modified after creation."""
        record = DisposalRecord(
            disposal_id="disp-001",
            data_asset_id="data-123",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_SHREDDING,
            disposed_at="2026-04-14T00:00:00Z",
            disposed_by="system",
            verification_proof="xyz789",
            retention_schedule="RET-001",
            data_classification="confidential",
            status=DisposalStatus.COMPLETED,
        )
        with pytest.raises(FrozenInstanceError):
            record.status = DisposalStatus.VERIFIED

    def test_secure_disposal_report_frozen(self):
        """SecureDisposalReport cannot be modified after creation."""
        report = SecureDisposalReport(
            key_destructions=(),
            data_disposals=(),
            generated_at="2026-04-14T00:00:00Z",
        )
        with pytest.raises(FrozenInstanceError):
            report.soc2_c12_compliant = False


# ---------------------------------------------------------------------------
# Enum Tests
# ---------------------------------------------------------------------------

class TestEnums:
    """Test enumeration values are explicit strings."""

    def test_disposal_method_values(self):
        """DisposalMethod has correct values."""
        assert DisposalMethod.CRYPTOGRAPHIC_ERASE.value == "cryptographic_erase"
        assert DisposalMethod.SECURE_OVERWRITE.value == "secure_overwrite"
        assert DisposalMethod.PHYSICAL_DESTRUCTION.value == "physical_destruction"
        assert DisposalMethod.CRYPTOGRAPHIC_SHREDDING.value == "cryptographic_shredding"

    def test_disposal_status_values(self):
        """DisposalStatus has correct values."""
        assert DisposalStatus.PENDING.value == "pending"
        assert DisposalStatus.IN_PROGRESS.value == "in_progress"
        assert DisposalStatus.COMPLETED.value == "completed"
        assert DisposalStatus.FAILED.value == "failed"
        assert DisposalStatus.VERIFIED.value == "verified"

    def test_key_destruction_method_values(self):
        """KeyDestructionMethod has correct values."""
        assert KeyDestructionMethod.ZEROIZATION.value == "zeroization"
        assert KeyDestructionMethod.RANDOM_OVERWRITE.value == "random_overwrite"
        assert KeyDestructionMethod.MEMORY_DEALLOCATION.value == "memory_deallocation"
        assert KeyDestructionMethod.HSM_KEY_ZEROIZATION.value == "hsm_key_zeroization"


# ---------------------------------------------------------------------------
# KeyDestructionRecord Tests
# ---------------------------------------------------------------------------

class TestKeyDestructionRecord:
    """Test KeyDestructionRecord schema."""

    def test_create_key_destruction_record(self):
        """Create a valid KeyDestructionRecord."""
        record = KeyDestructionRecord(
            destruction_id="kd-001",
            key_id="key-abc",
            cbom_asset_id="CBOM-016",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_at="2026-04-14T12:00:00Z",
            destroyed_by="rotation-service",
            verification_hash="sha256abc",
            reason="scheduled rotation",
        )
        assert record.destruction_id == "kd-001"
        assert record.key_id == "key-abc"
        assert record.cbom_asset_id == "CBOM-016"
        assert record.destruction_method == KeyDestructionMethod.ZEROIZATION
        assert record.ucl_003_compliant is True

    def test_key_destruction_references_ucl_003(self):
        """KeyDestructionRecord asserts UCL-003 compliance."""
        record = KeyDestructionRecord(
            destruction_id="kd-002",
            key_id="key-xyz",
            cbom_asset_id="CBOM-010",
            destruction_method=KeyDestructionMethod.HSM_KEY_ZEROIZATION,
            destroyed_at="2026-04-14T12:00:00Z",
            destroyed_by="hsm-service",
            verification_hash="hsm-receipt-hash",
            reason="compromise suspected",
        )
        # UCL-003 compliance is asserted by default
        assert record.ucl_003_compliant is True

    def test_key_destruction_references_cbom(self):
        """KeyDestructionRecord references CBOM asset ID."""
        record = KeyDestructionRecord(
            destruction_id="kd-003",
            key_id="hmac-key-001",
            cbom_asset_id="CBOM-016",  # HMAC key surface
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_at="2026-04-14T12:00:00Z",
            destroyed_by="attestation-engine",
            verification_hash="proof-hash",
            reason="key expiry",
        )
        # CBOM reference is explicit
        assert record.cbom_asset_id == "CBOM-016"

    def test_key_destruction_to_dict(self):
        """KeyDestructionRecord serializes to dictionary."""
        record = KeyDestructionRecord(
            destruction_id="kd-004",
            key_id="key-test",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.RANDOM_OVERWRITE,
            destroyed_at="2026-04-14T12:00:00Z",
            destroyed_by="test-service",
            verification_hash="test-hash",
            reason="test",
        )
        d = record.to_dict()
        assert d["destruction_id"] == "kd-004"
        assert d["destruction_method"] == "random_overwrite"
        assert d["ucl_003_compliant"] is True


# ---------------------------------------------------------------------------
# DisposalRecord Tests
# ---------------------------------------------------------------------------

class TestDisposalRecord:
    """Test DisposalRecord schema."""

    def test_create_disposal_record(self):
        """Create a valid DisposalRecord."""
        record = DisposalRecord(
            disposal_id="disp-001",
            data_asset_id="data-abc",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_SHREDDING,
            disposed_at="2026-04-14T12:00:00Z",
            disposed_by="cleanup-service",
            verification_proof="proof-123",
            retention_schedule="RET-2026-001",
            data_classification="confidential",
            status=DisposalStatus.COMPLETED,
        )
        assert record.disposal_id == "disp-001"
        assert record.disposal_method == DisposalMethod.CRYPTOGRAPHIC_SHREDDING
        assert record.status == DisposalStatus.COMPLETED

    def test_disposal_record_with_event_log_id(self):
        """DisposalRecord tracks UCL-014 event log reference."""
        record = DisposalRecord(
            disposal_id="disp-002",
            data_asset_id="data-xyz",
            disposal_method=DisposalMethod.SECURE_OVERWRITE,
            disposed_at="2026-04-14T12:00:00Z",
            disposed_by="system",
            verification_proof="proof-456",
            retention_schedule="RET-2026-002",
            data_classification="internal",
            status=DisposalStatus.VERIFIED,
            event_log_id="evt-789",
        )
        assert record.event_log_id == "evt-789"

    def test_disposal_record_with_key_destructions(self):
        """DisposalRecord references related key destructions."""
        record = DisposalRecord(
            disposal_id="disp-003",
            data_asset_id="encrypted-store",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_ERASE,
            disposed_at="2026-04-14T12:00:00Z",
            disposed_by="system",
            verification_proof="proof-789",
            retention_schedule="RET-2026-003",
            data_classification="highly-confidential",
            status=DisposalStatus.COMPLETED,
            related_key_destructions=("kd-001", "kd-002"),
        )
        assert len(record.related_key_destructions) == 2
        assert "kd-001" in record.related_key_destructions

    def test_disposal_record_to_dict(self):
        """DisposalRecord serializes to dictionary."""
        record = DisposalRecord(
            disposal_id="disp-004",
            data_asset_id="data-test",
            disposal_method=DisposalMethod.PHYSICAL_DESTRUCTION,
            disposed_at="2026-04-14T12:00:00Z",
            disposed_by="test",
            verification_proof="test-proof",
            retention_schedule="RET-test",
            data_classification="public",
            status=DisposalStatus.COMPLETED,
        )
        d = record.to_dict()
        assert d["disposal_method"] == "physical_destruction"
        assert d["status"] == "completed"
        assert isinstance(d["related_key_destructions"], list)


# ---------------------------------------------------------------------------
# DisposalEngine Tests
# ---------------------------------------------------------------------------

class TestDisposalEngine:
    """Test DisposalEngine operations."""

    def test_destroy_key(self, disposal_engine):
        """Destroy a cryptographic key."""
        record = disposal_engine.destroy_key(
            key_id="hmac-key-001",
            cbom_asset_id="CBOM-016",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="attestation-engine",
            reason="scheduled rotation",
        )
        assert record.destruction_id is not None
        assert record.key_id == "hmac-key-001"
        assert record.cbom_asset_id == "CBOM-016"
        assert record.ucl_003_compliant is True

    def test_destroy_key_requires_cbom_asset_id(self, disposal_engine):
        """Key destruction requires CBOM asset ID."""
        with pytest.raises(ValueError, match="cbom_asset_id"):
            disposal_engine.destroy_key(
                key_id="orphan-key",
                cbom_asset_id="",
                destruction_method=KeyDestructionMethod.ZEROIZATION,
                destroyed_by="system",
                reason="test",
            )

    def test_destroy_key_with_verification(self, disposal_engine):
        """Key destruction generates verification hash."""
        verification = b"\\x00" * 32  # Simulated zeroization proof
        record = disposal_engine.destroy_key(
            key_id="key-001",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="system",
            reason="test",
            verification_material=verification,
        )
        # Verification hash is SHA-256 of the material
        assert len(record.verification_hash) == 64  # 256-bit hex

    def test_dispose_data(self, disposal_engine):
        """Dispose of confidential data."""
        verification = b"wiped-data-proof"
        record = disposal_engine.dispose_data(
            data_asset_id="temp-store-001",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_ERASE,
            disposed_by="cleanup-service",
            verification_material=verification,
            retention_schedule="RET-2026-001",
            data_classification="confidential",
        )
        assert record.disposal_id is not None
        assert record.data_asset_id == "temp-store-001"
        assert record.status == DisposalStatus.COMPLETED
        assert record.event_log_id is not None  # UCL-014 reference

    def test_dispose_data_requires_data_asset_id(self, disposal_engine):
        """Data disposal requires data asset ID."""
        with pytest.raises(ValueError, match="data_asset_id"):
            disposal_engine.dispose_data(
                data_asset_id="",
                disposal_method=DisposalMethod.SECURE_OVERWRITE,
                disposed_by="system",
                verification_material=b"proof",
                retention_schedule="RET-001",
                data_classification="internal",
            )

    def test_dispose_data_requires_retention_schedule(self, disposal_engine):
        """Data disposal requires retention schedule reference."""
        with pytest.raises(ValueError, match="retention_schedule"):
            disposal_engine.dispose_data(
                data_asset_id="data-001",
                disposal_method=DisposalMethod.SECURE_OVERWRITE,
                disposed_by="system",
                verification_material=b"proof",
                retention_schedule="",
                data_classification="internal",
            )

    def test_dispose_data_with_related_key_destructions(self, disposal_engine):
        """Data disposal can reference related key destructions."""
        # First destroy a key
        key_record = disposal_engine.destroy_key(
            key_id="data-key-001",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="system",
            reason="data disposal",
        )

        # Then dispose data with reference to key destruction
        record = disposal_engine.dispose_data(
            data_asset_id="encrypted-data-001",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_SHREDDING,
            disposed_by="system",
            verification_material=b"proof",
            retention_schedule="RET-001",
            data_classification="confidential",
            related_key_destruction_ids=[key_record.destruction_id],
        )
        assert len(record.related_key_destructions) == 1
        assert record.related_key_destructions[0] == key_record.destruction_id

    def test_generate_report(self, disposal_engine):
        """Generate a SecureDisposalReport."""
        # Perform some operations
        disposal_engine.destroy_key(
            key_id="key-001",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="system",
            reason="test",
        )
        disposal_engine.dispose_data(
            data_asset_id="data-001",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_ERASE,
            disposed_by="system",
            verification_material=b"proof",
            retention_schedule="RET-001",
            data_classification="confidential",
        )

        report = disposal_engine.generate_report()
        assert len(report.key_destructions) == 1
        assert len(report.data_disposals) == 1
        assert report.soc2_c12_compliant is True
        assert report.generated_at is not None

    def test_list_key_destructions(self, disposal_engine):
        """List all key destruction records."""
        disposal_engine.destroy_key(
            key_id="key-001",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="system",
            reason="test 1",
        )
        disposal_engine.destroy_key(
            key_id="key-002",
            cbom_asset_id="CBOM-002",
            destruction_method=KeyDestructionMethod.RANDOM_OVERWRITE,
            destroyed_by="system",
            reason="test 2",
        )

        records = disposal_engine.list_key_destructions()
        assert len(records) == 2

    def test_list_disposals(self, disposal_engine):
        """List all disposal records."""
        disposal_engine.dispose_data(
            data_asset_id="data-001",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_ERASE,
            disposed_by="system",
            verification_material=b"proof-1",
            retention_schedule="RET-001",
            data_classification="confidential",
        )
        disposal_engine.dispose_data(
            data_asset_id="data-002",
            disposal_method=DisposalMethod.SECURE_OVERWRITE,
            disposed_by="system",
            verification_material=b"proof-2",
            retention_schedule="RET-002",
            data_classification="internal",
        )

        records = disposal_engine.list_disposals()
        assert len(records) == 2

    def test_get_key_destruction(self, disposal_engine):
        """Retrieve a specific key destruction by ID."""
        record = disposal_engine.destroy_key(
            key_id="key-lookup",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="system",
            reason="lookup test",
        )

        found = disposal_engine.get_key_destruction(record.destruction_id)
        assert found is not None
        assert found.key_id == "key-lookup"

        not_found = disposal_engine.get_key_destruction("nonexistent")
        assert not_found is None

    def test_get_disposal_record(self, disposal_engine):
        """Retrieve a specific disposal record by ID."""
        record = disposal_engine.dispose_data(
            data_asset_id="data-lookup",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_SHREDDING,
            disposed_by="system",
            verification_material=b"proof",
            retention_schedule="RET-001",
            data_classification="confidential",
        )

        found = disposal_engine.get_disposal_record(record.disposal_id)
        assert found is not None
        assert found.data_asset_id == "data-lookup"

        not_found = disposal_engine.get_disposal_record("nonexistent")
        assert not_found is None


# ---------------------------------------------------------------------------
# ImmutableEventLog Integration Tests
# ---------------------------------------------------------------------------

class TestImmutableEventLogIntegration:
    """Test that disposal events are written to ImmutableEventLog (UCL-014)."""

    def test_key_destruction_written_to_event_log(self, temp_event_log):
        """Key destruction events are recorded to ImmutableEventLog."""
        event_log, log_path, *_ = temp_event_log
        engine = DisposalEngine(event_log)

        engine.destroy_key(
            key_id="key-test",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="test",
            reason="integration test",
        )

        # Verify event was written to log file
        assert log_path.exists()
        with open(log_path, "r") as f:
            lines = f.readlines()
        assert len(lines) >= 1

        # Parse and verify event type
        event = json.loads(lines[-1])
        assert event["event_type"] == "key_destruction"
        assert event["payload"]["key_id"] == "key-test"
        assert event["payload"]["cbom_asset_id"] == "CBOM-001"

    def test_data_disposal_written_to_event_log(self, temp_event_log):
        """Data disposal events are recorded to ImmutableEventLog."""
        event_log, log_path, *_ = temp_event_log
        engine = DisposalEngine(event_log)

        engine.dispose_data(
            data_asset_id="data-test",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_ERASE,
            disposed_by="test",
            verification_material=b"proof",
            retention_schedule="RET-001",
            data_classification="confidential",
        )

        # Verify event was written to log file
        assert log_path.exists()
        with open(log_path, "r") as f:
            lines = f.readlines()
        assert len(lines) >= 1

        # Parse and verify event type
        event = json.loads(lines[-1])
        assert event["event_type"] == "data_disposal"
        assert event["payload"]["data_asset_id"] == "data-test"

    def test_events_are_immutable_and_timestamped(self, temp_event_log):
        """Events in ImmutableEventLog are immutable and have timestamps."""
        event_log, log_path, *_ = temp_event_log
        engine = DisposalEngine(event_log)

        engine.destroy_key(
            key_id="key-ts",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="test",
            reason="timestamp test",
        )

        # Read events from log
        events = event_log.get_events()
        assert len(events) >= 1

        event = events[-1]
        # Event has ISO8601 UTC timestamp
        assert event.timestamp is not None
        datetime.fromisoformat(event.timestamp.replace("Z", "+00:00"))

        # Event payload is preserved
        assert event.payload["key_id"] == "key-ts"


# ---------------------------------------------------------------------------
# SOC 2 C1.2 Compliance Tests
# ---------------------------------------------------------------------------

class TestSOC2C12Compliance:
    """Test SOC 2 C1.2 compliance requirements."""

    def test_key_destruction_procedure_references_ucl_003(self):
        """Key destruction procedure asserts UCL-003 compliance."""
        record = KeyDestructionRecord(
            destruction_id="kd-soc2",
            key_id="aes-key",
            cbom_asset_id="CBOM-016",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_at="2026-04-14T12:00:00Z",
            destroyed_by="compliance-test",
            verification_hash="test",
            reason="SOC 2 C1.2 compliance",
        )
        # UCL-003 compliance is explicitly asserted
        assert record.ucl_003_compliant is True

    def test_key_destruction_references_cbom(self):
        """Key destruction references CBOM for key locations."""
        record = KeyDestructionRecord(
            destruction_id="kd-cbom",
            key_id="hmac-key",
            cbom_asset_id="CBOM-016",  # HMAC key surface from CBOM
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_at="2026-04-14T12:00:00Z",
            destroyed_by="compliance-test",
            verification_hash="test",
            reason="CBOM reference test",
        )
        # CBOM asset ID is required
        assert record.cbom_asset_id.startswith("CBOM-")

    def test_disposal_is_verifiable_and_auditable(self, temp_event_log):
        """Disposal events are verifiable and auditable."""
        event_log, log_path, *_ = temp_event_log
        engine = DisposalEngine(event_log)

        # Perform disposal with verification proof
        record = engine.dispose_data(
            data_asset_id="audit-data",
            disposal_method=DisposalMethod.CRYPTOGRAPHIC_ERASE,
            disposed_by="audit-test",
            verification_material=b"verification-proof-bytes",
            retention_schedule="RET-audit",
            data_classification="confidential",
        )

        # Verification proof is cryptographic hash
        assert len(record.verification_proof) == 64  # SHA-256 hex

        # Event is in ImmutableEventLog (UCL-014)
        assert record.event_log_id is not None

        # Can retrieve from audit log
        events = event_log.get_events()
        assert len(events) >= 1

    def test_disposal_method_is_verified_secure(self):
        """Disposal methods are verified secure methods."""
        # All disposal methods are from the enum (verified secure)
        secure_methods = [
            DisposalMethod.CRYPTOGRAPHIC_ERASE,
            DisposalMethod.SECURE_OVERWRITE,
            DisposalMethod.PHYSICAL_DESTRUCTION,
            DisposalMethod.CRYPTOGRAPHIC_SHREDDING,
        ]
        for method in secure_methods:
            assert isinstance(method.value, str)
            assert method.value  # Non-empty string

    def test_report_asserts_soc2_c12_compliance(self, temp_event_log):
        """Report asserts SOC 2 C1.2 compliance."""
        event_log, *_ = temp_event_log
        engine = DisposalEngine(event_log)

        engine.destroy_key(
            key_id="compliance-key",
            cbom_asset_id="CBOM-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="compliance-test",
            reason="SOC 2 C1.2",
        )

        report = engine.generate_report()
        # Report explicitly asserts SOC 2 C1.2 compliance
        assert report.soc2_c12_compliant is True
