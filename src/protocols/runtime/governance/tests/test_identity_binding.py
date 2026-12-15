"""
WQ-UNI-081 — Digital Identity & Trust Binding Engine (eIDAS2): Test Suite

Tests for schema, store, and service layers.

Admissibility criteria validated:
    - All actions mapped to verified identities
    - Trust levels explicitly defined and enforced
    - Identity validation aligned to eIDAS2 requirements
"""

from __future__ import annotations

import pytest
from unittest.mock import Mock
from datetime import datetime, timezone

from src.protocols.runtime.governance.identity_schema import (
    IdentityType,
    TrustLevel,
    VerificationState,
    BindingType,
    IdentityBindingRecord,
    IdentityValidationResult,
    IdentityCoverageReport,
    IDENTITY_TYPES,
    TRUST_LEVELS,
    VERIFICATION_STATES,
    BINDING_TYPES,
)
from src.protocols.runtime.governance.identity_store import (
    IdentityStore,
    get_identity_store,
)
from src.protocols.runtime.governance.identity_engine import (
    IdentityBindingEngine,
    get_identity_binding_engine,
    _TRUST_ENFORCEMENT_MATRIX,
)


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------

class TestIdentityType:
    """Test closed taxonomy enum."""

    def test_all_identity_types_defined(self):
        """All identity types are present in closed taxonomy."""
        # WQ-UNI-380: Art 3(19) trust_service_provider added to IDENTITY_TYPES.
        expected_types = {
            "natural_person", "legal_entity", "device",
            "service", "wallet", "organization", "public_authority",
            "trust_service_provider",
        }
        actual_types = {t.value for t in IDENTITY_TYPES}
        assert expected_types == actual_types

    def test_wq_uni_380_art3_trust_service_provider_present(self):
        """WQ-UNI-380: Art 3(19) trust_service_provider identity type present."""
        assert IdentityType.TRUST_SERVICE_PROVIDER.value == "trust_service_provider"
        assert IdentityType.TRUST_SERVICE_PROVIDER in IDENTITY_TYPES

    def test_enum_values_are_strings(self):
        """All enum values are strings for JSON serialization."""
        for identity_type in IDENTITY_TYPES:
            assert isinstance(identity_type.value, str)

    def test_frozen_set_is_immutable(self):
        """IDENTITY_TYPES is immutable."""
        with pytest.raises(AttributeError):
            IDENTITY_TYPES.add("new_type")  # type: ignore


class TestTrustLevel:
    """Test trust level enum."""

    def test_all_trust_levels_defined(self):
        """All trust levels are present."""
        expected_levels = {"loa_low", "loa_substantial", "loa_high", "qualified_trust"}
        actual_levels = {t.value for t in TRUST_LEVELS}
        assert expected_levels == actual_levels

    def test_frozen_set_is_immutable(self):
        """TRUST_LEVELS is immutable."""
        with pytest.raises(AttributeError):
            TRUST_LEVELS.add("loa_medium")  # type: ignore


class TestVerificationState:
    """Test verification state enum."""

    def test_all_verification_states_defined(self):
        """All verification states are present."""
        expected_states = {"unverified", "pending", "verified", "expired", "revoked", "suspended"}
        actual_states = {t.value for t in VERIFICATION_STATES}
        assert expected_states == actual_states

    def test_frozen_set_is_immutable(self):
        """VERIFICATION_STATES is immutable."""
        with pytest.raises(AttributeError):
            VERIFICATION_STATES.add("unknown")  # type: ignore


class TestBindingType:
    """Test binding type enum."""

    def test_all_binding_types_defined(self):
        """All binding types are present."""
        expected_types = {
            "action_binding", "decision_binding", "transaction_binding",
            "access_binding", "signature_binding",
        }
        actual_types = {t.value for t in BINDING_TYPES}
        assert expected_types == actual_types

    def test_frozen_set_is_immutable(self):
        """BINDING_TYPES is immutable."""
        with pytest.raises(AttributeError):
            BINDING_TYPES.add("audit_binding")  # type: ignore


class TestIdentityBindingRecord:
    """Test immutable identity binding record."""

    def test_creation_with_required_fields(self):
        """IdentityBindingRecord can be created with required fields."""
        record = IdentityBindingRecord(
            binding_id="binding_001",
            identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED,
            binding_type=BindingType.ACTION_BINDING,
            action_or_decision={"action": "create_resource"},
            verified_at="2026-04-14T00:00:00Z",
            verified_by="eidas2_wallet",
        )
        assert record.binding_id == "binding_001"
        assert record.identity_type == IdentityType.NATURAL_PERSON
        assert record.trust_level == TrustLevel.LOA_HIGH

    def test_immutability(self):
        """IdentityBindingRecord is frozen."""
        record = IdentityBindingRecord(
            binding_id="binding_001",
            identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED,
            binding_type=BindingType.ACTION_BINDING,
            action_or_decision={},
            verified_at="2026-04-14T00:00:00Z",
            verified_by="verifier",
        )
        with pytest.raises(Exception):
            record.identity_id = "user_002"  # type: ignore

    def test_to_dict_serializes_correctly(self):
        """to_dict() returns JSON-safe dict."""
        record = IdentityBindingRecord(
            binding_id="binding_001",
            identity_id="user_001",
            identity_type=IdentityType.LEGAL_ENTITY,
            trust_level=TrustLevel.QUALIFIED_TRUST,
            verification_state=VerificationState.VERIFIED,
            binding_type=BindingType.SIGNATURE_BINDING,
            action_or_decision={"signature": "qualified"},
            verified_at="2026-04-14T00:00:00Z",
            verified_by="qualified_provider",
            expires_at="2027-04-14T00:00:00Z",
            deterministic_hash="abc123",
            trace_id="trace_001",
        )
        d = record.to_dict()
        assert d["identity_type"] == "legal_entity"
        assert d["trust_level"] == "qualified_trust"
        assert d["expires_at"] == "2027-04-14T00:00:00Z"

    def test_from_dict_deserializes_correctly(self):
        """from_dict() creates IdentityBindingRecord from dict."""
        data = {
            "binding_id": "binding_001",
            "identity_id": "user_001",
            "identity_type": "natural_person",
            "trust_level": "loa_substantial",
            "verification_state": "verified",
            "binding_type": "decision_binding",
            "action_or_decision": {"decision": "approve"},
            "verified_at": "2026-04-14T00:00:00Z",
            "verified_by": "verifier",
            "expires_at": None,
            "deterministic_hash": "",
            "trace_id": "trace_001",
        }
        record = IdentityBindingRecord.from_dict(data)
        assert record.identity_type == IdentityType.NATURAL_PERSON
        assert record.trust_level == TrustLevel.LOA_SUBSTANTIAL


class TestIdentityValidationResult:
    """Test identity validation result."""

    def test_valid_result(self):
        """Valid validation result has empty failure_reasons."""
        result = IdentityValidationResult(
            validation_id="validation_001",
            identity_id="user_001",
            validation_status="valid",
            trust_level_verified=TrustLevel.LOA_HIGH,
            verification_method="eidas2_wallet",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="auditor",
            failure_reasons=[],
        )
        assert result.validation_status == "valid"
        assert len(result.failure_reasons) == 0

    def test_invalid_result(self):
        """Invalid validation result has failure reasons."""
        result = IdentityValidationResult(
            validation_id="validation_001",
            identity_id="user_001",
            validation_status="invalid",
            trust_level_verified=TrustLevel.LOA_LOW,
            verification_method="certificate",
            validated_at="2026-04-14T00:00:00Z",
            validated_by="auditor",
            failure_reasons=["Identity not verified", "Certificate expired"],
        )
        assert result.validation_status == "invalid"
        assert len(result.failure_reasons) == 2


class TestIdentityCoverageReport:
    """Test identity coverage report."""

    def test_report_creation(self):
        """IdentityCoverageReport can be created."""
        report = IdentityCoverageReport(
            report_id="report_001",
            generated_at="2026-04-14T00:00:00Z",
            total_bindings=100,
            verified_bindings=85,
            unverified_bindings=10,
            by_identity_type={"natural_person": 50, "legal_entity": 50},
            by_trust_level={"loa_high": 60, "loa_substantial": 40},
            expired_count=3,
            revoked_count=2,
            compliance_rate=0.85,
        )
        assert report.total_bindings == 100
        assert report.compliance_rate == 0.85


# ---------------------------------------------------------------------------
# Store Tests
# ---------------------------------------------------------------------------

class TestIdentityStore:
    """Test append-only identity store."""

    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create store with temp path."""
        store_path = tmp_path / "identity_bindings.jsonl"
        store = IdentityStore(storage_path=store_path)
        return store, store_path

    def test_append(self, temp_store):
        """IdentityBindingRecord can be appended."""
        store, path = temp_store
        record = IdentityBindingRecord(
            binding_id="binding_001",
            identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED,
            binding_type=BindingType.ACTION_BINDING,
            action_or_decision={},
            verified_at="2026-04-14T00:00:00Z",
            verified_by="verifier",
        )
        store.append(record)
        assert len(store.get_all()) == 1

    def test_get_by_identity_id(self, temp_store):
        """Lookup by identity_id works."""
        store, path = temp_store
        r1 = IdentityBindingRecord(
            binding_id="binding_001", identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        r2 = IdentityBindingRecord(
            binding_id="binding_002", identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON, trust_level=TrustLevel.LOA_SUBSTANTIAL,
            verification_state=VerificationState.VERIFIED, binding_type=BindingType.DECISION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        store.append(r1)
        store.append(r2)

        results = store.get_by_identity_id("user_001")
        assert len(results) == 2

    def test_get_by_trust_level(self, temp_store):
        """Lookup by trust_level works."""
        store, path = temp_store
        r1 = IdentityBindingRecord(
            binding_id="binding_001", identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON, trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        r2 = IdentityBindingRecord(
            binding_id="binding_002", identity_id="user_002",
            identity_type=IdentityType.LEGAL_ENTITY, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        store.append(r1)
        store.append(r2)

        high_trust = store.get_by_trust_level(TrustLevel.LOA_HIGH)
        assert len(high_trust) == 1

    def test_get_by_verification_state(self, temp_store):
        """Lookup by verification_state works."""
        store, path = temp_store
        r1 = IdentityBindingRecord(
            binding_id="binding_001", identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        r2 = IdentityBindingRecord(
            binding_id="binding_002", identity_id="user_002",
            identity_type=IdentityType.LEGAL_ENTITY, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.UNVERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        store.append(r1)
        store.append(r2)

        unverified = store.get_by_verification_state(VerificationState.UNVERIFIED)
        assert len(unverified) == 1

    def test_get_unverified_bindings(self, temp_store):
        """Returns all unverified bindings."""
        store, path = temp_store
        r1 = IdentityBindingRecord(
            binding_id="binding_001", identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.UNVERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        r2 = IdentityBindingRecord(
            binding_id="binding_002", identity_id="user_002",
            identity_type=IdentityType.LEGAL_ENTITY, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        store.append(r1)
        store.append(r2)

        unverified = store.get_unverified_bindings()
        assert len(unverified) == 1

    def test_get_expired_bindings(self, temp_store):
        """Returns all expired bindings."""
        store, path = temp_store
        r1 = IdentityBindingRecord(
            binding_id="binding_001", identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.EXPIRED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
            expires_at="2025-01-01T00:00:00Z",
        )
        store.append(r1)

        expired = store.get_expired_bindings()
        assert len(expired) == 1

    def test_append_none_raises(self, temp_store):
        """Appending None raises ValueError."""
        store, path = temp_store
        with pytest.raises(ValueError, match="cannot be None"):
            store.append(None)  # type: ignore

    def test_generate_coverage_report(self, temp_store):
        """Coverage report generation returns correct statistics."""
        store, path = temp_store
        r1 = IdentityBindingRecord(
            binding_id="binding_001", identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON, trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        r2 = IdentityBindingRecord(
            binding_id="binding_002", identity_id="user_002",
            identity_type=IdentityType.LEGAL_ENTITY, trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.UNVERIFIED, binding_type=BindingType.ACTION_BINDING,
            action_or_decision={}, verified_at="2026-04-14T00:00:00Z", verified_by="verifier",
        )
        store.append(r1)
        store.append(r2)

        report = store.generate_coverage_report()
        assert report.total_bindings == 2
        assert report.verified_bindings == 1
        assert report.unverified_bindings == 1


# ---------------------------------------------------------------------------
# Service Tests
# ---------------------------------------------------------------------------

class TestIdentityBindingEngine:
    """Test identity binding engine service."""

    @pytest.fixture
    def engine(self, tmp_path):
        """Create engine with temp store and mock trace emitter."""
        store_path = tmp_path / "identity_bindings.jsonl"
        store = IdentityStore(storage_path=store_path)
        mock_trace = Mock()
        return IdentityBindingEngine(store=store, trace_emitter=mock_trace), mock_trace, store

    def test_verify_identity_valid(self, engine):
        """verify_identity returns valid result for valid inputs."""
        eng, mock_trace, store = engine
        result = eng.verify_identity(
            identity_id="user_001",
            identity_type=IdentityType.NATURAL_PERSON,
            verification_method="eidas2_wallet",
            trust_level=TrustLevel.LOA_HIGH,
            verified_by="wallet_provider",
        )
        assert result.validation_status == "valid"
        assert len(result.failure_reasons) == 0

    def test_verify_identity_invalid(self, engine):
        """verify_identity returns invalid result for missing inputs."""
        eng, mock_trace, store = engine
        result = eng.verify_identity(
            identity_id="",  # Empty - invalid
            identity_type=IdentityType.NATURAL_PERSON,
            verification_method="eidas2_wallet",
            trust_level=TrustLevel.LOA_HIGH,
            verified_by="wallet_provider",
        )
        assert result.validation_status == "invalid"
        assert len(result.failure_reasons) > 0

    def test_bind_action_to_identity(self, engine):
        """bind_action_to_identity creates IdentityBindingRecord."""
        eng, mock_trace, store = engine
        record = eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "create_resource"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )
        assert record.binding_id is not None
        assert record.identity_id == "user_001"
        assert record.trust_level == TrustLevel.LOA_HIGH

    def test_bind_action_deterministic_hash(self, engine):
        """bind_action_to_identity computes deterministic hash."""
        eng, mock_trace, store = engine
        r1 = eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "test"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )
        r2 = eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "test"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )
        assert r1.deterministic_hash == r2.deterministic_hash

    def test_validate_identity_binding_found(self, engine):
        """validate_identity_binding validates existing binding."""
        eng, mock_trace, store = engine
        record = eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "test"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )

        result = eng.validate_identity_binding(record.binding_id, "auditor")
        assert result.validation_status == "valid"

    def test_validate_identity_binding_not_found(self, engine):
        """validate_identity_binding returns invalid for missing binding."""
        eng, mock_trace, store = engine
        result = eng.validate_identity_binding("nonexistent_binding", "auditor")
        assert result.validation_status == "invalid"
        assert "not found" in result.failure_reasons[0]

    def test_enforce_trust_level_meets_requirement(self, engine):
        """enforce_trust_level returns True when identity meets requirement."""
        eng, mock_trace, store = engine
        eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "test"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )

        result = eng.enforce_trust_level("user_001", TrustLevel.LOA_LOW, "read")
        assert result is True

    def test_enforce_trust_level_does_not_meet_requirement(self, engine):
        """enforce_trust_level returns False when identity doesn't meet requirement."""
        eng, mock_trace, store = engine
        eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "test"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )

        result = eng.enforce_trust_level("user_001", TrustLevel.LOA_HIGH, "financial")
        assert result is False

    def test_enforce_trust_level_no_bindings(self, engine):
        """enforce_trust_level returns False for identity with no bindings."""
        eng, mock_trace, store = engine
        result = eng.enforce_trust_level("unknown_user", TrustLevel.LOA_LOW, "read")
        assert result is False

    def test_get_unverified_actions(self, engine):
        """get_unverified_actions returns unverified actions."""
        eng, mock_trace, store = engine
        eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "unverified_action"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.UNVERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )

        unverified = eng.get_unverified_actions()
        assert len(unverified) == 1

    def test_generate_coverage_report(self, engine):
        """generate_coverage_report returns coverage statistics."""
        eng, mock_trace, store = engine
        eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "test"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )

        report = eng.generate_coverage_report()
        assert report.total_bindings >= 1

    def test_trace_emitted_on_bind(self, engine):
        """bind_action_to_identity emits trace event."""
        eng, mock_trace, store = engine
        eng.bind_action_to_identity(
            identity_id="user_001",
            action={"action": "test"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )
        assert mock_trace.emit.called
        call_args = mock_trace.emit.call_args
        assert call_args[1]["event_type"] == "action_bound_to_identity"


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestIdentityBindingWorkflow:
    """Full workflow integration tests."""

    @pytest.fixture
    def engine(self, tmp_path):
        """Create engine with temp store."""
        store_path = tmp_path / "identity_bindings.jsonl"
        store = IdentityStore(storage_path=store_path)
        return IdentityBindingEngine(store=store, trace_emitter=None)

    def test_full_identity_binding_workflow(self, engine):
        """Full workflow: verify → bind → validate → report."""
        # Verify identity
        verification = engine.verify_identity(
            identity_id="user_workflow",
            identity_type=IdentityType.NATURAL_PERSON,
            verification_method="eidas2_wallet",
            trust_level=TrustLevel.LOA_HIGH,
            verified_by="wallet_provider",
        )
        assert verification.validation_status == "valid"

        # Bind action to identity
        record = engine.bind_action_to_identity(
            identity_id="user_workflow",
            action={"action": "create_document"},
            binding_type=BindingType.DECISION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_HIGH,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )
        assert record.binding_id is not None

        # Validate binding
        result = engine.validate_identity_binding(record.binding_id, "auditor")
        assert result.validation_status == "valid"

        # Generate coverage report
        report = engine.generate_coverage_report()
        assert report.total_bindings >= 1

    def test_trust_enforcement_matrix(self, engine):
        """Trust enforcement matrix is correctly configured."""
        matrix = _TRUST_ENFORCEMENT_MATRIX

        assert matrix[TrustLevel.LOA_LOW]["reverification_hours"] == 24
        assert matrix[TrustLevel.LOA_SUBSTANTIAL]["reverification_hours"] == 168
        assert matrix[TrustLevel.LOA_HIGH]["reverification_hours"] == 720
        assert matrix[TrustLevel.QUALIFIED_TRUST]["reverification_hours"] == 2160

    def test_multiple_identity_types(self, engine):
        """Multiple identity types are correctly tracked."""
        identity_types = [
            IdentityType.NATURAL_PERSON,
            IdentityType.LEGAL_ENTITY,
            IdentityType.DEVICE,
        ]

        for i, identity_type in enumerate(identity_types):
            engine.bind_action_to_identity(
                identity_id=f"identity_{i}",
                action={"action": "test"},
                binding_type=BindingType.ACTION_BINDING,
                bound_by="system",
                identity_type=identity_type,
                trust_level=TrustLevel.LOA_LOW,
                verification_state=VerificationState.VERIFIED,
                verified_at="2026-04-14T00:00:00Z",
            )

        report = engine.generate_coverage_report()
        assert report.by_identity_type["natural_person"] >= 1
        assert report.by_identity_type["legal_entity"] >= 1
        assert report.by_identity_type["device"] >= 1

    def test_unverified_identity_detection(self, engine):
        """Unverified identities are correctly detected."""
        # Bind action with unverified identity
        engine.bind_action_to_identity(
            identity_id="user_unverified",
            action={"action": "suspicious_action"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.UNVERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )

        unverified = engine.get_unverified_actions()
        assert len(unverified) == 1
        assert unverified[0]["identity_id"] == "user_unverified"

    def test_compliance_rate_calculation(self, engine):
        """Compliance rate is correctly calculated."""
        # Add 5 verified bindings
        for i in range(5):
            engine.bind_action_to_identity(
                identity_id=f"user_verified_{i}",
                action={"action": "test"},
                binding_type=BindingType.ACTION_BINDING,
                bound_by="system",
                identity_type=IdentityType.NATURAL_PERSON,
                trust_level=TrustLevel.LOA_LOW,
                verification_state=VerificationState.VERIFIED,
                verified_at="2026-04-14T00:00:00Z",
            )

        # Add 5 unverified bindings
        for i in range(5):
            engine.bind_action_to_identity(
                identity_id=f"user_unverified_{i}",
                action={"action": "test"},
                binding_type=BindingType.ACTION_BINDING,
                bound_by="system",
                identity_type=IdentityType.NATURAL_PERSON,
                trust_level=TrustLevel.LOA_LOW,
                verification_state=VerificationState.UNVERIFIED,
                verified_at="2026-04-14T00:00:00Z",
            )

        report = engine.generate_coverage_report()
        assert report.total_bindings == 10
        assert report.verified_bindings == 5
        assert report.unverified_bindings == 5
        assert report.compliance_rate == 0.5

    def test_binding_persistence(self, engine, tmp_path):
        """Bindings persist to JSONL file."""
        store_path = tmp_path / "identity_bindings.jsonl"

        engine.bind_action_to_identity(
            identity_id="user_persist",
            action={"action": "persistent_action"},
            binding_type=BindingType.ACTION_BINDING,
            bound_by="system",
            identity_type=IdentityType.NATURAL_PERSON,
            trust_level=TrustLevel.LOA_LOW,
            verification_state=VerificationState.VERIFIED,
            verified_at="2026-04-14T00:00:00Z",
        )

        assert store_path.exists()
        with open(store_path, "r") as f:
            lines = f.readlines()
        assert len(lines) >= 1
