"""
Tests for GDPR Art 20 Data Portability Enforcement Engine — WQ-UNI-401.

Covers:
  1. PortabilityRequest schema (8 states, lifecycle transitions)
  2. Art 20(3) exclusion filter algorithm
  3. JSON and XML export formats with field mapping parity
  4. PortabilityAttestation with HMAC-SHA256
  5. Consent/contract gating before data access
  6. SHA-256 digest verification between generation and delivery
"""

import hashlib
import hmac
import json
import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Optional

import pytest

from src.protocols.runtime.compliance.gdpr.art20.schema import (
    ControllerIdentity,
    DataCategory,
    DataScope,
    DeliveryMethod,
    DeliveryRecord,
    ExclusionRecord,
    ExclusionSummary,
    ExclusionType,
    ExportFormat,
    LegalBasisVerification,
    LifecycleTransition,
    PortabilityAttestation,
    PortabilityRequest,
    PortabilityRequestSchema,
    ProcessingBasis,
    RequestStatus,
    VerificationMethod,
    VerificationRecord,
)
from src.protocols.runtime.compliance.gdpr.art20.state_machine import (
    PortabilityRequestLifecycle,
    InvalidStateTransitionError,
)
from src.protocols.runtime.compliance.gdpr.art20.exclusion_filter import (
    apply_art20_3_exclusions,
    OtherSubjectDataExclusionError,
)
from src.protocols.runtime.compliance.gdpr.art20.export_formats import (
    generate_json_export,
    generate_xml_export,
    verify_field_mapping_parity,
    compute_export_digest,
    verify_digest,
)
from src.protocols.runtime.compliance.gdpr.art20.attestation import (
    PortabilityAttestationBuilder,
    HMACVerificationError,
)
from src.protocols.runtime.compliance.gdpr.art20.engine import (
    Art20Engine,
    ConsentContractGatingError,
    DigestMismatchError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def subject_id():
    return "subject_abc123"


@pytest.fixture
def controller_identity():
    return ControllerIdentity(
        name="Acme Corp",
        contact="privacy@acme.example",
        registration_number="REG-001",
    )


@pytest.fixture
def base_portability_request(subject_id, controller_identity):
    return PortabilityRequest(
        request_id=uuid.uuid4(),
        subject_id=subject_id,
        request_timestamp=datetime.now(timezone.utc),
        verification_method=VerificationMethod.AUTHENTICATED_SESSION,
        processing_basis=ProcessingBasis.CONSENT,
        data_categories=["profile", "preferences", "activity_log"],
        excluded_categories=[],
        export_format=ExportFormat.JSON,
        export_digest="",
        delivery_timestamp=None,
        delivery_method=None,
        delivery_recipient=None,
        status=RequestStatus.INITIATED,
        lifecycle_trace=[],
        controller_identity=controller_identity,
        consent_record_ref="consent_abc",
        contract_record_ref=None,
    )


@pytest.fixture
def sample_data_records(subject_id):
    """Sample data records for export."""
    return [
        {
            "record_id": "rec_001",
            "owner_subject_id": subject_id,
            "category": "profile",
            "fields": {"name": "Alice", "email": "alice@example.com"},
            "processing_basis": "consent",
            "legal_basis_reference": None,
            "processing_method": "automated",
            "filing_system": "digital",
        },
        {
            "record_id": "rec_002",
            "owner_subject_id": subject_id,
            "category": "preferences",
            "fields": {"theme": "dark", "notifications": True},
            "processing_basis": "consent",
            "legal_basis_reference": None,
            "processing_method": "automated",
            "filing_system": "digital",
        },
        {
            "record_id": "rec_003",
            "owner_subject_id": "other_subject",
            "category": "profile",
            "fields": {"name": "Bob", "email": "bob@example.com"},
            "processing_basis": "consent",
            "legal_basis_reference": None,
            "processing_method": "automated",
            "filing_system": "digital",
        },
        {
            "record_id": "rec_004",
            "owner_subject_id": subject_id,
            "category": "activity_log",
            "fields": {"last_login": "2026-04-19", "actions": 42},
            "processing_basis": "contract",
            "legal_basis_reference": None,
            "processing_method": "automated",
            "filing_system": "digital",
        },
        {
            "record_id": "rec_005",
            "owner_subject_id": subject_id,
            "category": "legal_records",
            "fields": {"dispute_id": "LEGAL-001"},
            "processing_basis": "legal_obligation",
            "legal_basis_reference": "CourtOrder-2026-001",
            "processing_method": "automated",
            "filing_system": "digital",
        },
        {
            "record_id": "rec_006",
            "owner_subject_id": subject_id,
            "category": "authority_records",
            "fields": {"auth_ref": "AUTH-001"},
            "processing_basis": "official_authority",
            "legal_basis_reference": "AuthorityDirective-2026-001",
            "processing_method": "automated",
            "filing_system": "digital",
        },
    ]


@pytest.fixture
def attestation_key():
    """HMAC signing key for attestation."""
    return "test-attestation-secret-key-32-bytes!"


# ---------------------------------------------------------------------------
# Test: PortabilityRequest Schema
# ---------------------------------------------------------------------------

class TestPortabilityRequestSchema:
    """Schema structures for Art 20 portability requests."""

    def test_processing_basis_enum_values(self):
        assert ProcessingBasis.CONSENT.value == "consent"
        assert ProcessingBasis.CONTRACT.value == "contract"
        assert ProcessingBasis.LEGAL_OBLIGATION.value == "legal_obligation"
        assert ProcessingBasis.OFFICIAL_AUTHORITY.value == "official_authority"

    def test_request_status_enum_values(self):
        assert RequestStatus.INITIATED.value == "initiated"
        assert RequestStatus.IDENTITY_VERIFIED.value == "identity_verified"
        assert RequestStatus.EXTRACTING.value == "extracting"
        assert RequestStatus.FILTERING.value == "filtering"
        assert RequestStatus.CONVERTING.value == "converting"
        assert RequestStatus.DELIVERING.value == "delivering"
        assert RequestStatus.COMPLETED.value == "completed"
        assert RequestStatus.FAILED.value == "failed"

    def test_verification_method_enum_values(self):
        assert VerificationMethod.AUTHENTICATED_SESSION.value == "authenticated_session"
        assert VerificationMethod.VERIFIED_WRITTEN.value == "verified_written"
        assert VerificationMethod.EIDAS_QUALIFIED.value == "eidas_qualified"

    def test_export_format_enum_values(self):
        assert ExportFormat.JSON.value == "json"
        assert ExportFormat.XML.value == "xml"

    def test_exclusion_type_enum_values(self):
        assert ExclusionType.OTHER_SUBJECT_DATA.value == "other_subject_data"
        assert ExclusionType.LEGAL_OBLIGATION.value == "legal_obligation"
        assert ExclusionType.OFFICIAL_AUTHORITY.value == "official_authority"
        assert ExclusionType.NON_AUTOMATED.value == "non_automated"

    def test_portability_request_creation(self, base_portability_request):
        req = base_portability_request
        assert req.subject_id == "subject_abc123"
        assert req.status == RequestStatus.INITIATED
        assert req.processing_basis == ProcessingBasis.CONSENT
        assert req.verification_method == VerificationMethod.AUTHENTICATED_SESSION
        assert req.data_categories == ["profile", "preferences", "activity_log"]

    def test_portability_request_to_dict(self, base_portability_request):
        req = base_portability_request
        d = req.to_dict()
        assert d["subject_id"] == "subject_abc123"
        assert d["status"] == "initiated"
        assert d["processing_basis"] == "consent"

    def test_lifecycle_transition_to_dict(self):
        transition = LifecycleTransition(
            from_state=RequestStatus.INITIATED,
            to_state=RequestStatus.IDENTITY_VERIFIED,
            timestamp=datetime.now(timezone.utc),
            triggered_by="identity_verifier",
            event_id=uuid.uuid4(),
            metadata={"method": "authenticated_session"},
        )
        d = transition.to_dict()
        assert d["from_state"] == "initiated"
        assert d["to_state"] == "identity_verified"
        assert d["triggered_by"] == "identity_verifier"

    def test_exclusion_record_to_dict(self):
        record = ExclusionRecord(
            request_id=uuid.uuid4(),
            record_id="rec_001",
            field_or_tag="profile",
            exclusion_type=ExclusionType.OTHER_SUBJECT_DATA,
            legal_basis="Art 20(3)(a)",
            obligation_reference=None,
            attribution_rule="owner_subject_id != subject_id",
            excluded_at=datetime.now(timezone.utc),
            excluded_by="exclusion_filter",
        )
        d = record.to_dict()
        assert d["exclusion_type"] == "other_subject_data"
        assert d["legal_basis"] == "Art 20(3)(a)"
        assert d["record_id"] == "rec_001"

    def test_delivery_record_to_dict(self):
        record = DeliveryRecord(
            request_id=uuid.uuid4(),
            delivery_timestamp=datetime.now(timezone.utc),
            delivery_method=DeliveryMethod.DIRECT_TO_SUBJECT,
            delivery_recipient="subject_abc123@example.com",
            export_format=ExportFormat.JSON,
            digest_verified=True,
        )
        d = record.to_dict()
        assert d["delivery_method"] == "direct_to_subject"
        assert d["digest_verified"] is True

    def test_data_scope_to_dict(self):
        scope = DataScope(
            categories_included=["profile", "preferences"],
            categories_excluded=[
                ExclusionSummary(
                    exclusion_type="other_subject_data",
                    legal_basis="Art 20(3)(a)",
                    count=3,
                )
            ],
            total_records_included=2,
            total_records_excluded=3,
        )
        d = scope.to_dict()
        assert d["total_records_included"] == 2
        assert d["total_records_excluded"] == 3
        assert len(d["categories_excluded"]) == 1

    def test_legal_basis_verification_to_dict(self):
        verification = LegalBasisVerification(
            art20_1_conditions_met=True,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
            automated_processing_confirmed=True,
            verification_performed_at=datetime.now(timezone.utc),
        )
        d = verification.to_dict()
        assert d["art20_1_conditions_met"] is True
        assert d["consent_record_ref"] == "consent_abc"

    def test_portability_attestation_schema(self):
        attestation = PortabilityAttestation(
            attestation_id=uuid.uuid4(),
            request_id=uuid.uuid4(),
            subject_pseudonym="subject_abc",
            data_scope=DataScope(
                categories_included=["profile"],
                categories_excluded=[],
                total_records_included=1,
                total_records_excluded=0,
            ),
            legal_basis_verification=LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref="consent_abc",
                contract_record_ref=None,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            ),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=ControllerIdentity(
                name="Acme Corp",
                contact="privacy@acme.example",
            ),
            attestation_timestamp=datetime.now(timezone.utc),
            signature="sig_abc",
            embedded_in="json_export",
        )
        d = attestation.to_dict()
        assert d["schema_version"] == "1.0"
        assert d["export_format"] == "json"
        assert d["signature"] == "sig_abc"


# ---------------------------------------------------------------------------
# Test: State Machine
# ---------------------------------------------------------------------------

class TestPortabilityRequestLifecycle:
    """8-state request lifecycle state machine."""

    def test_initial_state_is_initiated(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        assert sm.status == RequestStatus.INITIATED

    def test_valid_transition_initiated_to_identity_verified(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        assert sm.status == RequestStatus.IDENTITY_VERIFIED
        assert sm.is_identity_verified is True

    def test_valid_transition_identity_verified_to_extracting(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        assert sm.status == RequestStatus.EXTRACTING

    def test_valid_transition_extracting_to_filtering(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        assert sm.status == RequestStatus.FILTERING

    def test_valid_transition_filtering_to_converting(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        assert sm.status == RequestStatus.CONVERTING

    def test_valid_transition_converting_to_delivering(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        sm.start_delivery()
        assert sm.status == RequestStatus.DELIVERING

    def test_valid_transition_delivering_to_completed(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        sm.start_delivery()
        sm.complete_delivery(delivery_digest="abc123")
        assert sm.status == RequestStatus.COMPLETED
        assert sm.export_digest == "abc123"

    def test_valid_transition_delivering_to_failed(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        sm.start_delivery()
        sm.fail_delivery(reason="delivery_failed")
        assert sm.status == RequestStatus.FAILED
        assert sm.failure_reason == "delivery_failed"

    def test_invalid_transition_initiated_to_extracting_raises(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        with pytest.raises(InvalidStateTransitionError):
            sm.start_extraction()  # Can't skip identity_verified

    def test_invalid_transition_completed_to_initiated_raises(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        # Navigate to completed
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        sm.start_delivery()
        sm.complete_delivery(delivery_digest="abc123")

        with pytest.raises(InvalidStateTransitionError):
            sm.verify_identity()  # Can't go back

    def test_lifecycle_trace_records_all_transitions(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        sm.start_delivery()
        sm.complete_delivery(delivery_digest="abc123")

        trace = sm.lifecycle_trace
        assert len(trace) == 6  # initiated->identity_verified, identity_verified->extracting, etc.
        assert trace[0].from_state == RequestStatus.INITIATED
        assert trace[0].to_state == RequestStatus.IDENTITY_VERIFIED
        assert trace[-1].from_state == RequestStatus.DELIVERING
        assert trace[-1].to_state == RequestStatus.COMPLETED

    def test_failure_transition_from_filtering(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.fail_exclusion(reason="exclusion_logic_error")
        assert sm.status == RequestStatus.FAILED
        assert sm.failure_reason == "exclusion_logic_error"

    def test_failure_transition_from_converting(self, subject_id, controller_identity):
        sm = PortabilityRequestLifecycle(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            controller_identity=controller_identity,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            consent_record_ref="consent_abc",
            contract_record_ref=None,
        )
        sm.verify_identity()
        sm.start_extraction()
        sm.start_filtering()
        sm.start_conversion()
        sm.fail_conversion(reason="format_error")
        assert sm.status == RequestStatus.FAILED
        assert sm.failure_reason == "format_error"


# ---------------------------------------------------------------------------
# Test: Exclusion Filter Algorithm
# ---------------------------------------------------------------------------

class TestArt203ExclusionFilter:
    """Art 20(3) exclusion decision table implementation."""

    def test_other_subject_data_excluded(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        # rec_003 belongs to other_subject, should be excluded
        assert "rec_003" not in [r["record_id"] for r in included]
        assert "rec_001" in [r["record_id"] for r in included]
        assert "rec_002" in [r["record_id"] for r in included]
        assert "rec_004" in [r["record_id"] for r in included]

    def test_legal_obligation_excluded(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        # rec_005 has legal_obligation basis, should be excluded (Art 20(3)(b))
        assert "rec_005" not in [r["record_id"] for r in included]
        legal_obligation_exclusions = [
            e for e in exclusion_log if e.exclusion_type == ExclusionType.LEGAL_OBLIGATION
        ]
        assert len(legal_obligation_exclusions) == 1
        assert legal_obligation_exclusions[0].obligation_reference == "CourtOrder-2026-001"

    def test_official_authority_excluded(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        # rec_006 has official_authority basis, should be excluded (Art 20(3)(b))
        assert "rec_006" not in [r["record_id"] for r in included]
        official_authority_exclusions = [
            e for e in exclusion_log if e.exclusion_type == ExclusionType.OFFICIAL_AUTHORITY
        ]
        assert len(official_authority_exclusions) == 1

    def test_exclusion_log_has_all_filtered_records(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        # 3 records excluded: rec_003 (other_subject), rec_005 (legal_obligation), rec_006 (official_authority)
        assert len(exclusion_log) == 3
        assert len(included) == 3

    def test_exclusion_log_never_contains_content(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        # Other subject data: only count logged, never content
        other_subject_exclusions = [
            e for e in exclusion_log if e.exclusion_type == ExclusionType.OTHER_SUBJECT_DATA
        ]
        assert len(other_subject_exclusions) == 1
        # field_or_tag should be the category, NOT the actual content
        assert other_subject_exclusions[0].field_or_tag == "profile"
        # No content values should appear in exclusion record
        assert "Bob" not in str(other_subject_exclusions[0].to_dict())
        assert "bob@example.com" not in str(other_subject_exclusions[0].to_dict())

    def test_exclusion_log_legal_basis_art_20_3_a(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        other_subject_exclusions = [
            e for e in exclusion_log if e.exclusion_type == ExclusionType.OTHER_SUBJECT_DATA
        ]
        assert other_subject_exclusions[0].legal_basis == "Art 20(3)(a)"

    def test_exclusion_log_legal_basis_art_20_3_b(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        legal_basis_b_exclusions = [
            e for e in exclusion_log if e.legal_basis == "Art 20(3)(b)"
        ]
        assert len(legal_basis_b_exclusions) == 2  # legal_obligation + official_authority

    def test_deterministic_same_input_same_output(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included1, exclusion_log1 = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )
        included2, exclusion_log2 = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        included_ids1 = sorted([r["record_id"] for r in included1])
        included_ids2 = sorted([r["record_id"] for r in included2])
        assert included_ids1 == included_ids2
        assert len(exclusion_log1) == len(exclusion_log2)

    def test_empty_data_records_returns_empty(self, subject_id):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=[],
        )
        assert included == []
        assert exclusion_log == []

    def test_exclusion_record_attribution_rule(self, subject_id, sample_data_records):
        request_id = uuid.uuid4()
        included, exclusion_log = apply_art20_3_exclusions(
            request_id=request_id,
            subject_id=subject_id,
            raw_data_records=sample_data_records,
        )

        other_subject_exclusions = [
            e for e in exclusion_log if e.exclusion_type == ExclusionType.OTHER_SUBJECT_DATA
        ]
        assert "owner_subject_id != subject_id" in other_subject_exclusions[0].attribution_rule


# ---------------------------------------------------------------------------
# Test: Export Formats (JSON and XML)
# ---------------------------------------------------------------------------

class TestExportFormats:
    """JSON primary and XML secondary export with field mapping parity."""

    def test_generate_json_export_structure(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = [
            {"record_id": "rec_001", "category": "profile", "fields": {"name": "Alice"}},
        ]
        exclusion_log = []

        json_export = generate_json_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        parsed = json.loads(json_export)
        assert parsed["$schema"] == "https://schema.innerlight.ai/gdpr/art20/v1.json"
        assert parsed["schema_version"] == "1.0"
        assert "export_metadata" in parsed
        assert "legal_basis_verification" in parsed
        assert "data_categories" in parsed
        assert "exclusion_log" in parsed
        assert "export_digest" in parsed
        assert "attestation" in parsed

    def test_generate_json_export_metadata_fields(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = [
            {"record_id": "rec_001", "category": "profile", "fields": {"name": "Alice"}},
        ]
        exclusion_log = []

        json_export = generate_json_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        parsed = json.loads(json_export)
        meta = parsed["export_metadata"]
        assert meta["request_id"] == str(request.request_id)
        assert meta["subject_pseudonym"] == request.subject_id
        assert meta["controller_identity"]["name"] == "Acme Corp"
        assert meta["controller_identity"]["contact"] == "privacy@acme.example"
        assert "export_timestamp" in meta

    def test_generate_json_export_legal_basis_verification(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = []

        json_export = generate_json_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        parsed = json.loads(json_export)
        lbv = parsed["legal_basis_verification"]
        assert lbv["basis"] == "consent"
        assert lbv["consent_record_ref"] == "consent_abc"
        assert lbv["automated_processing_confirmed"] is True

    def test_generate_json_export_data_categories(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = [
            {"record_id": "rec_001", "category": "profile", "fields": {"name": "Alice"}},
            {"record_id": "rec_002", "category": "preferences", "fields": {"theme": "dark"}},
        ]
        exclusion_log = []

        json_export = generate_json_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        parsed = json.loads(json_export)
        cats = parsed["data_categories"]
        assert len(cats) == 2
        assert cats[0]["category_name"] == "profile"
        assert cats[1]["category_name"] == "preferences"

    def test_generate_json_export_exclusion_log(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = [
            ExclusionRecord(
                request_id=request.request_id,
                record_id="rec_003",
                field_or_tag="profile",
                exclusion_type=ExclusionType.OTHER_SUBJECT_DATA,
                legal_basis="Art 20(3)(a)",
                obligation_reference=None,
                attribution_rule="owner_subject_id != subject_id",
                excluded_at=datetime.now(timezone.utc),
                excluded_by="exclusion_filter",
            )
        ]

        json_export = generate_json_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        parsed = json.loads(json_export)
        log = parsed["exclusion_log"]
        assert len(log) == 1
        assert log[0]["exclusion_type"] == "other_subject_data"
        assert log[0]["excluded_record_count"] == 1
        assert log[0]["legal_basis"] == "Art 20(3)(a)"

    def test_generate_xml_export_valid_xml(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = [
            {"record_id": "rec_001", "category": "profile", "fields": {"name": "Alice"}},
        ]
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        # Should be valid XML parseable by standard library
        root = ET.fromstring(xml_export)
        assert root.tag == "{https://schema.innerlight.ai/gdpr/art20/v1}GDPRArt20Export"

    def test_generate_xml_export_xml_declaration(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        assert xml_export.startswith('<?xml version="1.0" encoding="UTF-8"?>')

    def test_xml_export_request_id_mapping(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        root = ET.fromstring(xml_export)
        ns = {"ns": "https://schema.innerlight.ai/gdpr/art20/v1"}
        request_id_elem = root.find(".//ns:ExportMetadata/ns:RequestId", ns)
        assert request_id_elem is not None
        assert request_id_elem.text == str(request.request_id)

    def test_xml_export_subject_pseudonym_mapping(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        root = ET.fromstring(xml_export)
        ns = {"ns": "https://schema.innerlight.ai/gdpr/art20/v1"}
        pseudonym_elem = root.find(".//ns:ExportMetadata/ns:SubjectPseudonym", ns)
        assert pseudonym_elem is not None
        assert pseudonym_elem.text == request.subject_id

    def test_xml_export_legal_basis_mapping(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        root = ET.fromstring(xml_export)
        ns = {"ns": "https://schema.innerlight.ai/gdpr/art20/v1"}
        basis_elem = root.find(".//ns:LegalBasis/ns:Type", ns)
        assert basis_elem is not None
        assert basis_elem.text == "consent"

    def test_xml_export_data_categories_mapping(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = [
            {"record_id": "rec_001", "category": "profile", "fields": {"name": "Alice"}},
            {"record_id": "rec_002", "category": "preferences", "fields": {"theme": "dark"}},
        ]
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        root = ET.fromstring(xml_export)
        ns = {"ns": "https://schema.innerlight.ai/gdpr/art20/v1"}
        categories = root.findall(".//ns:DataCategories/ns:Category", ns)
        assert len(categories) == 2
        # Check @name attribute
        assert categories[0].attrib["name"] == "profile"
        assert categories[1].attrib["name"] == "preferences"

    def test_xml_export_exclusion_log_mapping(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = [
            ExclusionRecord(
                request_id=request.request_id,
                record_id="rec_003",
                field_or_tag="profile",
                exclusion_type=ExclusionType.OTHER_SUBJECT_DATA,
                legal_basis="Art 20(3)(a)",
                obligation_reference=None,
                attribution_rule="owner_subject_id != subject_id",
                excluded_at=datetime.now(timezone.utc),
                excluded_by="exclusion_filter",
            )
        ]

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        root = ET.fromstring(xml_export)
        ns = {"ns": "https://schema.innerlight.ai/gdpr/art20/v1"}
        exclusions = root.findall(".//ns:ExclusionLog/ns:Exclusion", ns)
        assert len(exclusions) == 1
        assert exclusions[0].attrib["type"] == "other_subject_data"
        record_count = root.find(".//ns:ExclusionLog/ns:Exclusion/ns:RecordCount", ns)
        assert record_count is not None
        assert record_count.text == "1"

    def test_xml_export_export_digest_mapping(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        root = ET.fromstring(xml_export)
        ns = {"ns": "https://schema.innerlight.ai/gdpr/art20/v1"}
        digest_elem = root.find(".//ns:ExportDigest", ns)
        assert digest_elem is not None
        assert digest_elem.text == "sha256_abc123"

    def test_xml_export_attestation_signature_mapping(self, base_portability_request, controller_identity):
        request = base_portability_request
        included_data = []
        exclusion_log = []

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        root = ET.fromstring(xml_export)
        ns = {"ns": "https://schema.innerlight.ai/gdpr/art20/v1"}
        sig_elem = root.find(".//ns:Attestation/ns:Signature", ns)
        assert sig_elem is not None
        assert sig_elem.text == "hmac_sig_abc"

    def test_field_mapping_parity_verification(self, base_portability_request, controller_identity):
        """Automated test verifies JSON and XML have identical data."""
        request = base_portability_request
        included_data = [
            {"record_id": "rec_001", "category": "profile", "fields": {"name": "Alice", "email": "alice@example.com"}},
            {"record_id": "rec_002", "category": "preferences", "fields": {"theme": "dark"}},
        ]
        exclusion_log = [
            ExclusionRecord(
                request_id=request.request_id,
                record_id="rec_003",
                field_or_tag="profile",
                exclusion_type=ExclusionType.OTHER_SUBJECT_DATA,
                legal_basis="Art 20(3)(a)",
                obligation_reference=None,
                attribution_rule="owner_subject_id != subject_id",
                excluded_at=datetime.now(timezone.utc),
                excluded_by="exclusion_filter",
            )
        ]

        json_export = generate_json_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )
        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        # This verifies the field mapping table is correctly implemented
        result = verify_field_mapping_parity(json_export, xml_export, request.request_id)
        assert result is True

    def test_field_mapping_parity_fails_on_mismatch(self, base_portability_request, controller_identity):
        """If JSON and XML have different structural data, parity check fails."""
        request = base_portability_request
        included_data = [
            {"record_id": "rec_001", "category": "profile", "fields": {"name": "Alice"}},
        ]
        exclusion_log = []

        json_export = generate_json_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        # Modify the JSON to have a different subject_pseudonym (which parity check verifies)
        modified_json = json_export.replace(
            f'"subject_pseudonym": "{request.subject_id}"',
            '"subject_pseudonym": "tampered_subject"'
        )

        xml_export = generate_xml_export(
            request=request,
            included_data=included_data,
            exclusion_log=exclusion_log,
            controller_identity=controller_identity,
            export_digest="sha256_abc123",
            signature="hmac_sig_abc",
        )

        result = verify_field_mapping_parity(modified_json, xml_export, request.request_id)
        assert result is False


# ---------------------------------------------------------------------------
# Test: Digest Computation and Verification
# ---------------------------------------------------------------------------

class TestExportDigest:
    """SHA-256 digest must match between generation and delivery."""

    def test_compute_export_digest(self):
        content = b'{"test": "data"}'
        digest = compute_export_digest(content)
        # Should be SHA-256 hex
        assert len(digest) == 64
        assert all(c in "0123456789abcdef" for c in digest)

    def test_compute_export_digest_deterministic(self):
        content = b'{"test": "data"}'
        digest1 = compute_export_digest(content)
        digest2 = compute_export_digest(content)
        assert digest1 == digest2

    def test_verify_digest_success(self):
        content = b'{"test": "data"}'
        digest = compute_export_digest(content)
        assert verify_digest(content, digest) is True

    def test_verify_digest_failure_tampered_content(self):
        content = b'{"test": "data"}'
        digest = compute_export_digest(content)
        tampered = b'{"test": "tampered"}'
        assert verify_digest(tampered, digest) is False

    def test_digest_hex_format(self):
        content = b'test'
        digest = compute_export_digest(content)
        # Should be valid hex
        int(digest, 16)


# ---------------------------------------------------------------------------
# Test: Portability Attestation (HMAC-SHA256)
# ---------------------------------------------------------------------------

class TestPortabilityAttestation:
    """HMAC-SHA256 attestation embedded in export metadata."""

    def test_attestation_builder_creates_valid_attestation(self, base_portability_request, attestation_key):
        request = base_portability_request
        builder = PortabilityAttestationBuilder(attestation_key=attestation_key)

        attestation = builder.build(
            request_id=request.request_id,
            subject_pseudonym=request.subject_id,
            data_scope=DataScope(
                categories_included=["profile", "preferences"],
                categories_excluded=[
                    ExclusionSummary(
                        exclusion_type="other_subject_data",
                        legal_basis="Art 20(3)(a)",
                        count=1,
                    )
                ],
                total_records_included=2,
                total_records_excluded=1,
            ),
            legal_basis_verification=LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref="consent_abc",
                contract_record_ref=None,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            ),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="sha256_abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=request.controller_identity,
        )

        assert attestation.attestation_id is not None
        assert attestation.request_id == request.request_id
        assert attestation.signature is not None
        assert len(attestation.signature) > 0

    def test_attestation_signature_is_base64(self, base_portability_request, attestation_key):
        request = base_portability_request
        builder = PortabilityAttestationBuilder(attestation_key=attestation_key)

        attestation = builder.build(
            request_id=request.request_id,
            subject_pseudonym=request.subject_id,
            data_scope=DataScope(
                categories_included=["profile"],
                categories_excluded=[],
                total_records_included=1,
                total_records_excluded=0,
            ),
            legal_basis_verification=LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref="consent_abc",
                contract_record_ref=None,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            ),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="sha256_abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=request.controller_identity,
        )

        # Should be valid base64
        import base64
        try:
            base64.b64decode(attestation.signature)
        except Exception:
            pytest.fail("Signature is not valid base64")

    def test_attestation_verify_success(self, base_portability_request, attestation_key):
        request = base_portability_request
        builder = PortabilityAttestationBuilder(attestation_key=attestation_key)

        attestation = builder.build(
            request_id=request.request_id,
            subject_pseudonym=request.subject_id,
            data_scope=DataScope(
                categories_included=["profile"],
                categories_excluded=[],
                total_records_included=1,
                total_records_excluded=0,
            ),
            legal_basis_verification=LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref="consent_abc",
                contract_record_ref=None,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            ),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="sha256_abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=request.controller_identity,
        )

        # Verify should succeed with same key
        assert builder.verify(attestation) is True

    def test_attestation_verify_failure_wrong_key(self, base_portability_request, attestation_key):
        request = base_portability_request
        builder = PortabilityAttestationBuilder(attestation_key=attestation_key)

        attestation = builder.build(
            request_id=request.request_id,
            subject_pseudonym=request.subject_id,
            data_scope=DataScope(
                categories_included=["profile"],
                categories_excluded=[],
                total_records_included=1,
                total_records_excluded=0,
            ),
            legal_basis_verification=LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref="consent_abc",
                contract_record_ref=None,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            ),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="sha256_abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=request.controller_identity,
        )

        # Verify should fail with different key
        wrong_key_builder = PortabilityAttestationBuilder(attestation_key="wrong-key")
        assert wrong_key_builder.verify(attestation) is False

    def test_attestation_tampered_data_fails_verification(self, base_portability_request, attestation_key):
        request = base_portability_request
        builder = PortabilityAttestationBuilder(attestation_key=attestation_key)

        attestation = builder.build(
            request_id=request.request_id,
            subject_pseudonym=request.subject_id,
            data_scope=DataScope(
                categories_included=["profile"],
                categories_excluded=[],
                total_records_included=1,
                total_records_excluded=0,
            ),
            legal_basis_verification=LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref="consent_abc",
                contract_record_ref=None,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            ),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="sha256_abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=request.controller_identity,
        )

        # Tamper with the attestation
        from src.protocols.runtime.compliance.gdpr.art20.schema import PortabilityAttestation
        tampered = PortabilityAttestation(
            attestation_id=attestation.attestation_id,
            request_id=attestation.request_id,
            subject_pseudonym="tampered_subject",
            data_scope=attestation.data_scope,
            legal_basis_verification=attestation.legal_basis_verification,
            export_format=attestation.export_format,
            schema_version=attestation.schema_version,
            export_digest=attestation.export_digest,
            verification_method=attestation.verification_method,
            controller_identity=attestation.controller_identity,
            attestation_timestamp=attestation.attestation_timestamp,
            signature=attestation.signature,
            embedded_in=attestation.embedded_in,
        )

        assert builder.verify(tampered) is False

    def test_attestation_immutability(self, base_portability_request, attestation_key):
        request = base_portability_request
        builder = PortabilityAttestationBuilder(attestation_key=attestation_key)

        attestation = builder.build(
            request_id=request.request_id,
            subject_pseudonym=request.subject_id,
            data_scope=DataScope(
                categories_included=["profile"],
                categories_excluded=[],
                total_records_included=1,
                total_records_excluded=0,
            ),
            legal_basis_verification=LegalBasisVerification(
                art20_1_conditions_met=True,
                consent_record_ref="consent_abc",
                contract_record_ref=None,
                automated_processing_confirmed=True,
                verification_performed_at=datetime.now(timezone.utc),
            ),
            export_format=ExportFormat.JSON,
            schema_version="1.0",
            export_digest="sha256_abc123",
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            controller_identity=request.controller_identity,
        )

        # Attestation should be frozen (immutable)
        with pytest.raises(AttributeError):
            attestation.signature = "tampered"


# ---------------------------------------------------------------------------
# Test: Consent/Contract Gating
# ---------------------------------------------------------------------------

class TestConsentContractGating:
    """Consent or contract basis required before data access (Art 20(3)(b) exclusion)."""

    def test_legal_obligation_basis_gated(self, subject_id, controller_identity):
        """Legal obligation processing basis is Art 20(3)(b) exclusion - should be gated."""
        request = PortabilityRequest(
            request_id=uuid.uuid4(),
            subject_id=subject_id,
            request_timestamp=datetime.now(timezone.utc),
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            processing_basis=ProcessingBasis.LEGAL_OBLIGATION,
            data_categories=["legal_records"],
            excluded_categories=[],
            export_format=ExportFormat.JSON,
            export_digest="",
            delivery_timestamp=None,
            delivery_method=None,
            delivery_recipient=None,
            status=RequestStatus.INITIATED,
            lifecycle_trace=[],
            controller_identity=controller_identity,
            consent_record_ref=None,
            contract_record_ref=None,
        )

        engine = Art20Engine()
        with pytest.raises(ConsentContractGatingError) as exc_info:
            engine.submit_request(
                subject_id=subject_id,
                processing_basis=ProcessingBasis.LEGAL_OBLIGATION,
                verification_method=VerificationMethod.AUTHENTICATED_SESSION,
                data_categories=["legal_records"],
                consent_record_ref=None,
                contract_record_ref=None,
                controller_identity=controller_identity,
            )
        assert "Art 20(3)(b)" in str(exc_info.value)

    def test_official_authority_basis_gated(self, subject_id, controller_identity):
        """Official authority processing basis is Art 20(3)(b) exclusion - should be gated."""
        engine = Art20Engine()
        with pytest.raises(ConsentContractGatingError) as exc_info:
            engine.submit_request(
                subject_id=subject_id,
                processing_basis=ProcessingBasis.OFFICIAL_AUTHORITY,
                verification_method=VerificationMethod.AUTHENTICATED_SESSION,
                data_categories=["authority_records"],
                consent_record_ref=None,
                contract_record_ref=None,
                controller_identity=controller_identity,
            )
        assert "Art 20(3)(b)" in str(exc_info.value)

    def test_consent_basis_allowed(self, subject_id, controller_identity):
        """Consent basis should be allowed through gating."""
        engine = Art20Engine()
        result = engine.submit_request(
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["profile"],
            consent_record_ref="consent_abc",
            contract_record_ref=None,
            controller_identity=controller_identity,
        )
        assert result.portability_request is not None
        assert result.portability_request.processing_basis == ProcessingBasis.CONSENT

    def test_contract_basis_allowed(self, subject_id, controller_identity):
        """Contract basis should be allowed through gating."""
        engine = Art20Engine()
        result = engine.submit_request(
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONTRACT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["account_data"],
            consent_record_ref=None,
            contract_record_ref="contract_abc",
            controller_identity=controller_identity,
        )
        assert result.portability_request is not None
        assert result.portability_request.processing_basis == ProcessingBasis.CONTRACT

    def test_consent_without_consent_record_ref_raises(self, subject_id, controller_identity):
        """Consent basis requires consent_record_ref."""
        engine = Art20Engine()
        with pytest.raises(ConsentContractGatingError):
            engine.submit_request(
                subject_id=subject_id,
                processing_basis=ProcessingBasis.CONSENT,
                verification_method=VerificationMethod.AUTHENTICATED_SESSION,
                data_categories=["profile"],
                consent_record_ref=None,
                contract_record_ref=None,
                controller_identity=controller_identity,
            )

    def test_contract_without_contract_record_ref_raises(self, subject_id, controller_identity):
        """Contract basis requires contract_record_ref."""
        engine = Art20Engine()
        with pytest.raises(ConsentContractGatingError):
            engine.submit_request(
                subject_id=subject_id,
                processing_basis=ProcessingBasis.CONTRACT,
                verification_method=VerificationMethod.AUTHENTICATED_SESSION,
                data_categories=["account_data"],
                consent_record_ref=None,
                contract_record_ref=None,
                controller_identity=controller_identity,
            )


# ---------------------------------------------------------------------------
# Test: Art20Engine Integration
# ---------------------------------------------------------------------------

class TestArt20Engine:
    """Full Art 20 engine integration tests."""

    def test_full_portability_workflow(self, subject_id, controller_identity, sample_data_records, attestation_key):
        """Test complete portability request through all 8 states."""
        engine = Art20Engine(attestation_key=attestation_key)

        # Step 1: Submit request (consent basis)
        result = engine.submit_request(
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["profile", "preferences", "activity_log", "legal_records", "authority_records"],
            consent_record_ref="consent_abc",
            contract_record_ref=None,
            controller_identity=controller_identity,
        )
        assert result.portability_request is not None
        assert result.portability_request.status == RequestStatus.INITIATED
        request_id = result.portability_request.request_id

        # Step 2: Verify identity -> IDENTITY_VERIFIED
        result = engine.verify_identity(request_id)
        assert result.portability_request.status == RequestStatus.IDENTITY_VERIFIED

        # Step 3: Extract data -> EXTRACTING
        result = engine.extract_data(request_id, sample_data_records)
        assert result.portability_request.status == RequestStatus.EXTRACTING

        # Step 4: Apply exclusions -> FILTERING
        result = engine.apply_exclusions(request_id)
        assert result.portability_request.status == RequestStatus.FILTERING
        assert result.exclusion_log is not None
        assert len(result.exclusion_log) == 3  # other_subject, legal_obligation, official_authority

        # Step 5: Convert to formats -> CONVERTING
        result = engine.convert_formats(request_id)
        assert result.portability_request.status == RequestStatus.CONVERTING
        assert result.json_export is not None
        assert result.xml_export is not None
        assert result.parity_verified is True
        assert result.generation_digest is not None

        # Step 6: Deliver -> DELIVERING
        result = engine.start_delivery(
            request_id,
            delivery_method=DeliveryMethod.DIRECT_TO_SUBJECT,
            delivery_recipient="subject@example.com",
        )
        assert result.portability_request.status == RequestStatus.DELIVERING

        # Step 7: Confirm delivery -> COMPLETED
        result = engine.confirm_delivery(request_id)
        assert result.portability_request.status == RequestStatus.COMPLETED
        assert result.delivery_record is not None
        assert result.delivery_record.digest_verified is True
        assert result.portability_attestation is not None

    def test_digest_mismatch_triggers_failure(self, subject_id, controller_identity, sample_data_records, attestation_key):
        """If digest doesn't match between generation and delivery, triggers failure."""
        engine = Art20Engine(attestation_key=attestation_key)

        # Run to CONVERTING state
        result = engine.submit_request(
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["profile"],
            consent_record_ref="consent_abc",
            contract_record_ref=None,
            controller_identity=controller_identity,
        )
        request_id = result.portability_request.request_id

        engine.verify_identity(request_id)
        engine.extract_data(request_id, sample_data_records)
        engine.apply_exclusions(request_id)
        result = engine.convert_formats(request_id)
        engine.start_delivery(
            request_id,
            delivery_method=DeliveryMethod.DIRECT_TO_SUBJECT,
            delivery_recipient="subject@example.com",
        )

        # Simulate tampering with the stored export (which would change its digest)
        engine._exports[str(request_id)] = '{"tampered": "data"}'

        with pytest.raises(DigestMismatchError):
            engine.confirm_delivery(request_id)

    def test_engine_stores_requests(self, subject_id, controller_identity):
        """Engine should store portability requests."""
        engine = Art20Engine()
        result = engine.submit_request(
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["profile"],
            consent_record_ref="consent_abc",
            contract_record_ref=None,
            controller_identity=controller_identity,
        )
        stored = engine.get_request(result.portability_request.request_id)
        assert stored is not None
        assert stored.request_id == result.portability_request.request_id

    def test_engine_lists_requests(self, subject_id, controller_identity):
        """Engine should list all managed requests."""
        engine = Art20Engine()
        result1 = engine.submit_request(
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONSENT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["profile"],
            consent_record_ref="consent_abc",
            contract_record_ref=None,
            controller_identity=controller_identity,
        )
        result2 = engine.submit_request(
            subject_id=subject_id,
            processing_basis=ProcessingBasis.CONTRACT,
            verification_method=VerificationMethod.AUTHENTICATED_SESSION,
            data_categories=["account_data"],
            consent_record_ref=None,
            contract_record_ref="contract_xyz",
            controller_identity=controller_identity,
        )
        requests = engine.list_requests()
        assert len(requests) == 2

    def test_instrument_id_and_version(self):
        """Engine exposes EVF instrument ID and version."""
        engine = Art20Engine()
        assert engine.instrument_id == "gdpr-art20-v1"
        assert engine.instrument_version == "1.0"


# ---------------------------------------------------------------------------
# Test: EVF v2 10-Domain Schema Compliance
# ---------------------------------------------------------------------------

class TestArt20SchemaEVFCompliance:
    """Art 20 schema maps to EVF v2 10-domain structure."""

    def test_schema_has_correct_instrument_id(self):
        schema = PortabilityRequestSchema()
        assert schema.SCHEMA_ID == "gdpr-art20-v1"

    def test_schema_version(self):
        schema = PortabilityRequestSchema()
        assert schema.VERSION == "1.0.0"

    def test_domain_mapping(self):
        """Art 20 maps to 4 EVF v2 domains as specified."""
        schema = PortabilityRequestSchema()
        domains = schema.get_evf_domains()
        assert "data_subject_rights" in domains
        assert "export" in domains
        assert "interoperability" in domains
        assert "audit" in domains

    def test_enforcement_points(self):
        """All 6 enforcement points are defined."""
        schema = PortabilityRequestSchema()
        eps = schema.get_enforcement_points()
        assert "portability_request_intake" in eps
        assert "data_extraction" in eps
        assert "exclusion_filter" in eps
        assert "format_conversion" in eps
        assert "delivery" in eps
        assert "attestation" in eps
