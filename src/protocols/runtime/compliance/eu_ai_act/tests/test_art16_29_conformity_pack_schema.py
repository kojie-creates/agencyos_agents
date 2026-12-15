# WQ-UNI-245
"""
runtime/compliance/eu_ai_act/tests/test_art16_29_conformity_pack_schema.py -- WQ-UNI-245

Unit tests for EU AI Act Art 16-29 Conformity Pack Schema Definitions.

Tests cover:
    - ConformitySection closed taxonomy
    - Sub-package reference records
    - CE marking attestation validation
    - EU declaration of conformity validation
    - EU database registration payload validation
    - ConformityPackSection validation
    - Art1629ConformityPack root assembly record
    - Typed failure modes

Author: WQ-UNI-245 Engineering
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import (
    ConformitySection,
    TechnicalDocRef,
    RiskMgmtRef,
    DataGovRef,
    TransparencyRef,
    HumanOversightRef,
    AccuracyRef,
    CEMarkingAttestation,
    EUDeclarationOfConformity,
    EUDatabaseRegistrationPayload,
    ConformityPackSection,
    Art1629ConformityPack,
    ExportFormat,
    ConformityPackExportResult,
    ConformityPackError,
    PackAssemblyIncompleteError,
    PackExportError,
    PackNotFoundError,
    CEAttestationError,
    EUDeclarationError,
    EUDatabasePayloadError,
    _ALL_REQUIRED_SECTIONS,
)


# ---------------------------------------------------------------------------
# ConformitySection Tests
# ---------------------------------------------------------------------------

def test_conformity_section_all_values_present():
    """Verify all expected Art 16-29 sections are present in the enum."""
    expected_sections = {
        "technical_documentation",
        "risk_management",
        "data_governance",
        "transparency",
        "human_oversight",
        "accuracy_robustness",
        "ce_marking_attestation",
        "eu_declaration",
        "eu_database_registration",
        "conformity_assessment_ref",
        "post_market_monitoring",
    }
    actual_values = {s.value for s in ConformitySection}
    assert actual_values == expected_sections


def test_all_required_sections_matches_enum():
    """Verify _ALL_REQUIRED_SECTIONS frozenset matches the enum values."""
    assert _ALL_REQUIRED_SECTIONS == frozenset(ConformitySection)


# ---------------------------------------------------------------------------
# TechnicalDocRef Tests
# ---------------------------------------------------------------------------

def test_technical_doc_ref_valid():
    """TechnicalDocRef with valid fields should construct."""
    ref = TechnicalDocRef(
        package_ref="pkg-11-001",
        system_id="sys-001",
        generated_at="2026-04-17T10:00:00Z",
        complete=True,
    )
    assert ref.package_ref == "pkg-11-001"
    assert ref.system_id == "sys-001"
    assert ref.complete is True
    assert ref.article_ref == "Art 11 + Annex IV"


def test_technical_doc_ref_to_dict():
    """TechnicalDocRef.to_dict() should return correct dict."""
    ref = TechnicalDocRef(
        package_ref="pkg-11-001",
        system_id="sys-001",
        generated_at="2026-04-17T10:00:00Z",
        complete=True,
    )
    d = ref.to_dict()
    assert d["package_ref"] == "pkg-11-001"
    assert d["system_id"] == "sys-001"
    assert d["complete"] is True
    assert d["article_ref"] == "Art 11 + Annex IV"


# ---------------------------------------------------------------------------
# RiskMgmtRef Tests
# ---------------------------------------------------------------------------

def test_risk_mgmt_ref_valid():
    """RiskMgmtRef with valid fields should construct."""
    ref = RiskMgmtRef(
        package_ref="pkg-9-001",
        system_id="sys-001",
        generated_at="2026-04-17T10:00:00Z",
        complete=True,
    )
    assert ref.package_ref == "pkg-9-001"
    assert ref.article_ref == "Art 9"


# ---------------------------------------------------------------------------
# DataGovRef Tests
# ---------------------------------------------------------------------------

def test_data_gov_ref_valid():
    """DataGovRef with valid fields should construct."""
    ref = DataGovRef(
        record_ref="rec-10-001",
        system_id="sys-001",
        generated_at="2026-04-17T10:00:00Z",
        complete=True,
    )
    assert ref.record_ref == "rec-10-001"
    assert ref.article_ref == "Art 10"


# ---------------------------------------------------------------------------
# TransparencyRef Tests
# ---------------------------------------------------------------------------

def test_transparency_ref_valid():
    """TransparencyRef with valid fields should construct."""
    ref = TransparencyRef(
        record_ref="rec-13-001",
        system_id="sys-001",
        generated_at="2026-04-17T10:00:00Z",
        complete=True,
    )
    assert ref.record_ref == "rec-13-001"
    assert ref.article_ref == "Art 13"


# ---------------------------------------------------------------------------
# HumanOversightRef Tests
# ---------------------------------------------------------------------------

def test_human_oversight_ref_valid():
    """HumanOversightRef with valid fields should construct."""
    ref = HumanOversightRef(
        surface_ref="surf-14-001",
        system_id="sys-001",
        generated_at="2026-04-17T10:00:00Z",
        complete=True,
    )
    assert ref.surface_ref == "surf-14-001"
    assert ref.article_ref == "Art 14"


# ---------------------------------------------------------------------------
# AccuracyRef Tests
# ---------------------------------------------------------------------------

def test_accuracy_ref_valid():
    """AccuracyRef with valid fields should construct."""
    ref = AccuracyRef(
        record_ref="rec-15-001",
        system_id="sys-001",
        generated_at="2026-04-17T10:00:00Z",
        complete=True,
    )
    assert ref.record_ref == "rec-15-001"
    assert ref.article_ref == "Art 15"


# ---------------------------------------------------------------------------
# CEMarkingAttestation Tests
# ---------------------------------------------------------------------------

def test_ce_marking_attestation_valid_self_declaration():
    """CEMarkingAttestation with self-declaration should construct."""
    att = CEMarkingAttestation(
        attestation_id="att-001",
        system_id="sys-001",
        ce_marking_applied=True,
        marking_method="self-declaration",
        basis="Art 19(1)",
        attested_at="2026-04-17T10:00:00Z",
        attested_by="Engineering",
        conditions_satisfied=("technical_documentation", "risk_management"),
    )
    assert att.attestation_id == "att-001"
    assert att.marking_method == "self-declaration"
    assert att.article_ref == "Art 19"


def test_ce_marking_attestation_valid_notified_body():
    """CEMarkingAttestation with notified_body should construct."""
    att = CEMarkingAttestation(
        attestation_id="att-002",
        system_id="sys-001",
        ce_marking_applied=False,
        marking_method="notified_body",
        basis="Art 19(1)",
        attested_at="2026-04-17T10:00:00Z",
        attested_by="NotifiedBody",
        conditions_satisfied=("technical_documentation",),
    )
    assert att.marking_method == "notified_body"
    assert att.ce_marking_applied is False


def test_CEMarkingAttestation_rejects_empty_attested_by():
    """CEMarkingAttestation should reject empty attested_by."""
    with pytest.raises(CEAttestationError, match="attested_by"):
        CEMarkingAttestation(
            attestation_id="att-001",
            system_id="sys-001",
            ce_marking_applied=True,
            marking_method="self-declaration",
            basis="Art 19(1)",
            attested_at="2026-04-17T00:00:00Z",
            attested_by="",
            conditions_satisfied=("technical_documentation",),
        )


def test_CEMarkingAttestation_rejects_invalid_marking_method():
    """CEMarkingAttestation should reject invalid marking_method."""
    with pytest.raises(CEAttestationError, match="marking_method"):
        CEMarkingAttestation(
            attestation_id="att-001",
            system_id="sys-001",
            ce_marking_applied=True,
            marking_method="invalid",
            basis="Art 19(1)",
            attested_at="2026-04-17T00:00:00Z",
            attested_by="Engineering",
            conditions_satisfied=("technical_documentation",),
        )


def test_CEMarkingAttestation_rejects_empty_conditions_satisfied():
    """CEMarkingAttestation should reject empty conditions_satisfied."""
    with pytest.raises(CEAttestationError, match="conditions_satisfied"):
        CEMarkingAttestation(
            attestation_id="att-001",
            system_id="sys-001",
            ce_marking_applied=True,
            marking_method="self-declaration",
            basis="Art 19(1)",
            attested_at="2026-04-17T00:00:00Z",
            attested_by="Engineering",
            conditions_satisfied=(),
        )


def test_CEMarkingAttestation_to_dict():
    """CEMarkingAttestation.to_dict() should return correct dict."""
    att = CEMarkingAttestation(
        attestation_id="att-001",
        system_id="sys-001",
        ce_marking_applied=True,
        marking_method="self-declaration",
        basis="Art 19(1)",
        attested_at="2026-04-17T10:00:00Z",
        attested_by="Engineering",
        conditions_satisfied=("technical_documentation", "risk_management"),
    )
    d = att.to_dict()
    assert d["attestation_id"] == "att-001"
    assert d["marking_method"] == "self-declaration"
    assert d["conditions_satisfied"] == ["technical_documentation", "risk_management"]


# ---------------------------------------------------------------------------
# EUDeclarationOfConformity Tests
# ---------------------------------------------------------------------------

def test_eu_declaration_valid():
    """EUDeclarationOfConformity with valid fields should construct."""
    decl = EUDeclarationOfConformity(
        declaration_id="decl-001",
        system_id="sys-001",
        provider_name="Provider Co.",
        provider_address="123 Main St, Berlin, Germany",
        system_name="AI System X",
        system_description="High-risk AI system for recruitment",
        serial_number="SN-001",
        conformity_assessment_body=None,
        art9_package_ref="pkg-9-001",
        art11_package_ref="pkg-11-001",
        art13_package_ref="pkg-13-001",
        art14_package_ref="pkg-14-001",
        art15_package_ref="pkg-15-001",
        declared_at="2026-04-17T10:00:00Z",
        valid_until="2027-04-17T10:00:00Z",
    )
    assert decl.declaration_id == "decl-001"
    assert decl.provider_name == "Provider Co."
    assert decl.article_ref == "Art 18"


def test_EUDeclaration_rejects_empty_provider_name():
    """EUDeclarationOfConformity should reject empty provider_name."""
    with pytest.raises(EUDeclarationError, match="provider_name"):
        EUDeclarationOfConformity(
            declaration_id="decl-001",
            system_id="sys-001",
            provider_name="",
            provider_address="123 Main St",
            system_name="AI System X",
            system_description="desc",
            serial_number="SN-001",
            conformity_assessment_body=None,
            art9_package_ref="pkg-9-001",
            art11_package_ref="pkg-11-001",
            art13_package_ref="pkg-13-001",
            art14_package_ref="pkg-14-001",
            art15_package_ref="pkg-15-001",
            declared_at="2026-04-17T10:00:00Z",
            valid_until="2027-04-17T10:00:00Z",
        )


def test_EUDeclaration_rejects_empty_art9_package_ref():
    """EUDeclarationOfConformity should reject empty art9_package_ref."""
    with pytest.raises(EUDeclarationError, match="art9_package_ref"):
        EUDeclarationOfConformity(
            declaration_id="decl-001",
            system_id="sys-001",
            provider_name="Provider Co.",
            provider_address="123 Main St",
            system_name="AI System X",
            system_description="desc",
            serial_number="SN-001",
            conformity_assessment_body=None,
            art9_package_ref="",
            art11_package_ref="pkg-11-001",
            art13_package_ref="pkg-13-001",
            art14_package_ref="pkg-14-001",
            art15_package_ref="pkg-15-001",
            declared_at="2026-04-17T10:00:00Z",
            valid_until="2027-04-17T10:00:00Z",
        )


def test_EUDeclaration_to_dict():
    """EUDeclarationOfConformity.to_dict() should return correct dict."""
    decl = EUDeclarationOfConformity(
        declaration_id="decl-001",
        system_id="sys-001",
        provider_name="Provider Co.",
        provider_address="123 Main St",
        system_name="AI System X",
        system_description="desc",
        serial_number="SN-001",
        conformity_assessment_body=None,
        art9_package_ref="pkg-9-001",
        art11_package_ref="pkg-11-001",
        art13_package_ref="pkg-13-001",
        art14_package_ref="pkg-14-001",
        art15_package_ref="pkg-15-001",
        declared_at="2026-04-17T10:00:00Z",
        valid_until="2027-04-17T10:00:00Z",
    )
    d = decl.to_dict()
    assert d["declaration_id"] == "decl-001"
    assert d["provider_name"] == "Provider Co."
    assert d["art9_package_ref"] == "pkg-9-001"


# ---------------------------------------------------------------------------
# EUDatabaseRegistrationPayload Tests
# ---------------------------------------------------------------------------

def test_eu_database_payload_valid():
    """EUDatabaseRegistrationPayload with valid fields should construct."""
    payload = EUDatabaseRegistrationPayload(
        registration_id="reg-001",
        system_id="sys-001",
        provider_name="Provider Co.",
        provider_country="DE",
        system_name="AI System X",
        system_serial="SN-001",
        annex_iii_category="employment",
        conformity_pack_ref="pack-001",
        art9_package_ref="pkg-9-001",
        art11_package_ref="pkg-11-001",
        art14_surface_ref="surf-14-001",
        registration_date="2026-04-17T10:00:00Z",
        expiry_date="2027-04-17T10:00:00Z",
        status="pending",
    )
    assert payload.registration_id == "reg-001"
    assert payload.provider_country == "DE"
    assert payload.status == "pending"
    assert payload.article_ref == "Art 20/23"


def test_EUDatabaseRegistrationPayload_rejects_invalid_country_code():
    """EUDatabaseRegistrationPayload should reject invalid provider_country."""
    with pytest.raises(EUDatabasePayloadError, match="provider_country"):
        EUDatabaseRegistrationPayload(
            registration_id="reg-001",
            system_id="sys-001",
            provider_name="Provider",
            provider_country="INVALID",
            system_name="Sys",
            system_serial="SN-1",
            annex_iii_category="biometric",
            conformity_pack_ref="pack-1",
            art9_package_ref="pkg-1",
            art11_package_ref="pkg-2",
            art14_surface_ref=None,
            registration_date="2026-04-17T00:00:00Z",
            expiry_date="2027-04-17T00:00:00Z",
            status="pending",
        )


def test_EUDatabaseRegistrationPayload_rejects_invalid_status():
    """EUDatabaseRegistrationPayload should reject invalid status."""
    with pytest.raises(EUDatabasePayloadError, match="status"):
        EUDatabaseRegistrationPayload(
            registration_id="reg-001",
            system_id="sys-001",
            provider_name="Provider",
            provider_country="DE",
            system_name="Sys",
            system_serial="SN-1",
            annex_iii_category="biometric",
            conformity_pack_ref="pack-1",
            art9_package_ref="pkg-1",
            art11_package_ref="pkg-2",
            art14_surface_ref=None,
            registration_date="2026-04-17T00:00:00Z",
            expiry_date="2027-04-17T00:00:00Z",
            status="invalid_status",
        )


def test_EUDatabaseRegistrationPayload_to_dict():
    """EUDatabaseRegistrationPayload.to_dict() should return correct dict."""
    payload = EUDatabaseRegistrationPayload(
        registration_id="reg-001",
        system_id="sys-001",
        provider_name="Provider Co.",
        provider_country="DE",
        system_name="AI System X",
        system_serial="SN-001",
        annex_iii_category="employment",
        conformity_pack_ref="pack-001",
        art9_package_ref="pkg-9-001",
        art11_package_ref="pkg-11-001",
        art14_surface_ref="surf-14-001",
        registration_date="2026-04-17T10:00:00Z",
        expiry_date="2027-04-17T10:00:00Z",
        status="pending",
    )
    d = payload.to_dict()
    assert d["registration_id"] == "reg-001"
    assert d["provider_country"] == "DE"
    assert d["annex_iii_category"] == "employment"


# ---------------------------------------------------------------------------
# ConformityPackSection Tests
# ---------------------------------------------------------------------------

def test_conformity_pack_section_valid():
    """ConformityPackSection with valid fields should construct."""
    section = ConformityPackSection(
        section=ConformitySection.TECHNICAL_DOCUMENTATION,
        status="complete",
        ref_record=None,
        article_ref="Art 11 + Annex IV",
        last_updated="2026-04-17T10:00:00Z",
    )
    assert section.section == ConformitySection.TECHNICAL_DOCUMENTATION
    assert section.status == "complete"


def test_ConformityPackSection_rejects_invalid_status():
    """ConformityPackSection should reject invalid status."""
    with pytest.raises(ConformityPackError, match="status"):
        ConformityPackSection(
            section=ConformitySection.TECHNICAL_DOCUMENTATION,
            status="invalid_status",
            ref_record=None,
            article_ref="Art 11",
            last_updated="2026-04-17T10:00:00Z",
        )


def test_ConformityPackSection_to_dict():
    """ConformityPackSection.to_dict() should return correct dict."""
    section = ConformityPackSection(
        section=ConformitySection.TECHNICAL_DOCUMENTATION,
        status="complete",
        ref_record=None,
        article_ref="Art 11 + Annex IV",
        last_updated="2026-04-17T10:00:00Z",
    )
    d = section.to_dict()
    assert d["section"] == "technical_documentation"
    assert d["status"] == "complete"


# ---------------------------------------------------------------------------
# Art1629ConformityPack Tests
# ---------------------------------------------------------------------------

def test_art1629_conformity_pack_valid():
    """Art1629ConformityPack with valid fields should construct."""
    generated_at = "2026-04-17T10:00:00Z"
    valid_until = "2027-04-17T10:00:00Z"

    pack = Art1629ConformityPack(
        pack_id="pack-001",
        system_id="sys-001",
        provider_name="Provider Co.",
        sections=(
            ConformityPackSection(
                section=ConformitySection.TECHNICAL_DOCUMENTATION,
                status="complete",
                ref_record=None,
                article_ref="Art 11 + Annex IV",
                last_updated=generated_at,
            ),
        ),
        pack_complete=True,
        generated_at=generated_at,
        valid_until=valid_until,
    )
    assert pack.pack_id == "pack-001"
    assert pack.provider_name == "Provider Co."
    assert pack.pack_complete is True
    assert pack.regulatory_framework == "EU AI Act (EU) 2024/1689"


def test_Art1629ConformityPack_rejects_empty_provider_name():
    """Art1629ConformityPack should reject empty provider_name."""
    with pytest.raises(ConformityPackError, match="provider_name"):
        Art1629ConformityPack(
            pack_id="pack-001",
            system_id="sys-001",
            provider_name="",
            sections=(),
            pack_complete=True,
            generated_at="2026-04-17T10:00:00Z",
            valid_until="2027-04-17T10:00:00Z",
        )


def test_Art1629ConformityPack_accepts_inconsistent_pack():
    """Art1629ConformityPack accepts packs - consistency is Generator's responsibility."""
    generated_at = "2026-04-17T10:00:00Z"
    valid_until = "2027-04-17T10:00:00Z"

    # The schema does not validate pack_complete consistency - that is the Generator's
    # responsibility. The Generator should produce packs where pack_complete=True only
    # when all sections are complete or not_applicable.
    pack = Art1629ConformityPack(
        pack_id="pack-001",
        system_id="sys-001",
        provider_name="Provider",
        sections=(
            ConformityPackSection(
                section=ConformitySection.TECHNICAL_DOCUMENTATION,
                status="incomplete",
                ref_record=None,
                article_ref="Art 11",
                last_updated=generated_at,
            ),
        ),
        pack_complete=True,  # Schema accepts this; Generator must set correctly
        generated_at=generated_at,
        valid_until=valid_until,
    )
    assert pack.pack_complete is True  # Schema accepts the value


def test_art1629_conformity_pack_compute_hash():
    """Art1629ConformityPack.compute_hash() should return SHA256 hex."""
    generated_at = "2026-04-17T10:00:00Z"
    valid_until = "2027-04-17T10:00:00Z"

    pack = Art1629ConformityPack(
        pack_id="pack-001",
        system_id="sys-001",
        provider_name="Provider Co.",
        sections=(
            ConformityPackSection(
                section=ConformitySection.TECHNICAL_DOCUMENTATION,
                status="complete",
                ref_record=None,
                article_ref="Art 11 + Annex IV",
                last_updated=generated_at,
            ),
        ),
        pack_complete=True,
        generated_at=generated_at,
        valid_until=valid_until,
    )
    hash_result = pack.compute_hash()
    assert hash_result != ""
    assert len(hash_result) == 64  # SHA256 hex is 64 characters


def test_art1629_conformity_pack_to_dict():
    """Art1629ConformityPack.to_dict() should return correct dict."""
    generated_at = "2026-04-17T10:00:00Z"
    valid_until = "2027-04-17T10:00:00Z"

    pack = Art1629ConformityPack(
        pack_id="pack-001",
        system_id="sys-001",
        provider_name="Provider Co.",
        sections=(
            ConformityPackSection(
                section=ConformitySection.TECHNICAL_DOCUMENTATION,
                status="complete",
                ref_record=None,
                article_ref="Art 11 + Annex IV",
                last_updated=generated_at,
            ),
        ),
        pack_complete=True,
        generated_at=generated_at,
        valid_until=valid_until,
    )
    d = pack.to_dict()
    assert d["pack_id"] == "pack-001"
    assert d["provider_name"] == "Provider Co."
    assert d["pack_complete"] is True
    assert len(d["sections"]) == 1


# ---------------------------------------------------------------------------
# ExportFormat Tests
# ---------------------------------------------------------------------------

def test_export_format_values():
    """ExportFormat should have correct values."""
    assert ExportFormat.JSON.value == "json"
    assert ExportFormat.PDF.value == "pdf"
    assert ExportFormat.ZIP_BUNDLE.value == "zip_bundle"


# ---------------------------------------------------------------------------
# ConformityPackExportResult Tests
# ---------------------------------------------------------------------------

def test_conformity_pack_export_result_valid():
    """ConformityPackExportResult with valid fields should construct."""
    result = ConformityPackExportResult(
        export_id="exp-001",
        pack_id="pack-001",
        format=ExportFormat.JSON,
        file_path="/path/to/export.json",
        file_hash="abc123" * 10 + "ab",  # 64 chars
        file_size_bytes=1024,
        exported_at="2026-04-17T10:00:00Z",
        exported_by="system",
        includes_artifacts=True,
    )
    assert result.export_id == "exp-001"
    assert result.format == ExportFormat.JSON
    assert result.includes_artifacts is True


def test_conformity_pack_export_result_to_dict():
    """ConformityPackExportResult.to_dict() should return correct dict."""
    result = ConformityPackExportResult(
        export_id="exp-001",
        pack_id="pack-001",
        format=ExportFormat.JSON,
        file_path="/path/to/export.json",
        file_hash="abc123" * 10 + "ab",
        file_size_bytes=1024,
        exported_at="2026-04-17T10:00:00Z",
        exported_by="system",
        includes_artifacts=True,
    )
    d = result.to_dict()
    assert d["export_id"] == "exp-001"
    assert d["format"] == "json"


# ---------------------------------------------------------------------------
# Exception Tests
# ---------------------------------------------------------------------------

def test_pack_assembly_incomplete_error_has_missing_sections():
    """PackAssemblyIncompleteError should store missing_sections."""
    error = PackAssemblyIncompleteError(["tech_documentation", "risk_management"])
    assert error.missing_sections == ["tech_documentation", "risk_management"]
    assert "missing sections" in str(error).lower()


def test_pack_not_found_error_contains_pack_id():
    """PackNotFoundError should contain pack_id in message."""
    error = PackNotFoundError("pack-999")
    assert "pack-999" in str(error)


def test_pack_export_error_contains_reason():
    """PackExportError should contain reason in message."""
    error = PackExportError("Export failed: disk full")
    assert "disk full" in str(error)


def test_ce_attestation_error_contains_details():
    """CEAttestationError should contain attestation details."""
    error = CEAttestationError("marking_method must be 'self-declaration' or 'notified_body'")
    assert "marking_method" in str(error)


def test_eu_declaration_error_contains_details():
    """EUDeclarationError should contain declaration details."""
    error = EUDeclarationError("provider_name and provider_address are required")
    assert "provider_name" in str(error)


def test_eu_database_payload_error_contains_details():
    """EUDatabasePayloadError should contain payload details."""
    error = EUDatabasePayloadError("provider_country must be a 2-letter EU member state code")
    assert "provider_country" in str(error)


def test_conformity_pack_error_is_base():
    """ConformityPackError should be the base exception."""
    error = ConformityPackError("base error")
    assert isinstance(error, ValueError)
    assert isinstance(error, Exception)