# WQ-UNI-330
"""
runtime/compliance/eu_ai_act/tests/test_art30_41_submission_envelope.py -- WQ-UNI-330

Unit tests for EU AI Act Art 30-41 Submission Envelope.

Tests cover:
    - NotifiedBodySubmissionType closed taxonomy
    - SubmissionEnvelopeManifest dataclass
    - NotifiedBodySubmissionEnvelope root assembly record
    - SubmissionEnvelopeExportResult
    - Typed failure modes
    - NotifiedBodySubmissionEnvelopeGenerator assembly engine
    - JSON and ZIP bundle export

Author: WQ-UNI-330 Engineering
"""

from __future__ import annotations

import json
import os
import pytest
import tempfile
import zipfile
from datetime import datetime, timezone

from src.protocols.runtime.compliance.eu_ai_act.art30_41_submission_envelope import (
    NotifiedBodySubmissionType,
    SubmissionEnvelopeManifest,
    NotifiedBodySubmissionEnvelope,
    SubmissionEnvelopeExportResult,
    NotifiedBodySubmissionEnvelopeGenerator,
    SubmissionEnvelopeError,
    EnvelopeExportError,
    EnvelopePackIncompleteError,
    SUBMISSION_ENVELOPE_VERSION,
)
from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import (
    Art1629ConformityPack,
    ConformityPackSection,
    ConformitySection,
    CEMarkingAttestation,
    ConformityPackError,
    EUDeclarationOfConformity,
    EUDatabaseRegistrationPayload,
    ExportFormat,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_complete_pack(
    pack_id: str = "pack-001",
    system_id: str = "sys-001",
    provider_name: str = "Test Provider",
    include_ce: bool = True,
    include_eu_decl: bool = True,
    include_db_payload: bool = True,
) -> Art1629ConformityPack:
    """Create a complete Art1629ConformityPack for testing."""
    generated_at = "2026-04-20T10:00:00Z"
    valid_until = "2027-04-20T10:00:00Z"

    sections = []

    # Art 11 technical documentation
    from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import TechnicalDocRef
    sections.append(ConformityPackSection(
        section=ConformitySection.TECHNICAL_DOCUMENTATION,
        status="complete",
        ref_record=TechnicalDocRef(
            package_ref="pkg-11-001",
            system_id=system_id,
            generated_at=generated_at,
            complete=True,
        ),
        article_ref="Art 11 + Annex IV",
        last_updated=generated_at,
    ))

    # Art 9 risk management
    from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import RiskMgmtRef
    sections.append(ConformityPackSection(
        section=ConformitySection.RISK_MANAGEMENT,
        status="complete",
        ref_record=RiskMgmtRef(
            package_ref="pkg-9-001",
            system_id=system_id,
            generated_at=generated_at,
            complete=True,
        ),
        article_ref="Art 9",
        last_updated=generated_at,
    ))

    if include_eu_decl:
        decl = EUDeclarationOfConformity(
            declaration_id="decl-001",
            system_id=system_id,
            provider_name=provider_name,
            provider_address="123 Main St, Berlin, Germany",
            system_name="AI System X",
            system_description="Test system",
            serial_number="SN-001",
            conformity_assessment_body=None,
            art9_package_ref="pkg-9-001",
            art11_package_ref="pkg-11-001",
            art13_package_ref="pkg-13-001",
            art14_package_ref="pkg-14-001",
            art15_package_ref="pkg-15-001",
            declared_at=generated_at,
            valid_until=valid_until,
        )
        sections.append(ConformityPackSection(
            section=ConformitySection.EU_DECLARATION,
            status="complete",
            ref_record=decl,
            article_ref="Art 18",
            last_updated=generated_at,
        ))

    if include_ce:
        ce = CEMarkingAttestation(
            attestation_id="att-001",
            system_id=system_id,
            ce_marking_applied=True,
            marking_method="self-declaration",
            basis="Art 19(1)",
            attested_at=generated_at,
            attested_by="Test Engineering",
            conditions_satisfied=("technical_documentation", "risk_management"),
        )
        sections.append(ConformityPackSection(
            section=ConformitySection.CE_MARKING_ATTESTATION,
            status="complete",
            ref_record=ce,
            article_ref="Art 19",
            last_updated=generated_at,
        ))

    if include_db_payload:
        db_payload = EUDatabaseRegistrationPayload(
            registration_id="reg-001",
            system_id=system_id,
            provider_name=provider_name,
            provider_country="DE",
            system_name="AI System X",
            system_serial="SN-001",
            annex_iii_category="employment",
            conformity_pack_ref=pack_id,
            art9_package_ref="pkg-9-001",
            art11_package_ref="pkg-11-001",
            art14_surface_ref="surf-14-001",
            registration_date="2026-04-20",
            expiry_date="2027-04-20",
            status="pending",
        )
        sections.append(ConformityPackSection(
            section=ConformitySection.EU_DATABASE_REGISTRATION,
            status="complete",
            ref_record=db_payload,
            article_ref="Art 20/23",
            last_updated=generated_at,
        ))

    pack = Art1629ConformityPack(
        pack_id=pack_id,
        system_id=system_id,
        provider_name=provider_name,
        sections=tuple(sections),
        pack_complete=True,
        generated_at=generated_at,
        valid_until=valid_until,
        regulatory_framework="EU AI Act (EU) 2024/1689",
        pack_hash="",
        article_refs=tuple(sorted({s.article_ref for s in sections})),
    )
    # Compute real hash
    pack_hash = pack.compute_hash()
    pack = Art1629ConformityPack(
        pack_id=pack.pack_id,
        system_id=pack.system_id,
        provider_name=pack.provider_name,
        sections=pack.sections,
        pack_complete=pack.pack_complete,
        generated_at=pack.generated_at,
        valid_until=pack.valid_until,
        regulatory_framework=pack.regulatory_framework,
        pack_hash=pack_hash,
        article_refs=pack.article_refs,
    )
    return pack


def _make_generator(tmp_path) -> NotifiedBodySubmissionEnvelopeGenerator:
    """Create a generator with a temp output directory."""
    return NotifiedBodySubmissionEnvelopeGenerator(
        output_dir=str(tmp_path / "envelopes")
    )


# ---------------------------------------------------------------------------
# NotifiedBodySubmissionType Tests
# ---------------------------------------------------------------------------

def test_notified_body_submission_type_values():
    """NotifiedBodySubmissionType should have all expected values."""
    expected = {
        "initial_assessment",
        "periodic_reassessment",
        "substantive_change",
        "voluntary",
    }
    actual = {t.value for t in NotifiedBodySubmissionType}
    assert actual == expected


def test_notified_body_submission_type_is_string_enum():
    """NotifiedBodySubmissionType values should be strings."""
    for t in NotifiedBodySubmissionType:
        assert isinstance(t.value, str)


# ---------------------------------------------------------------------------
# SubmissionEnvelopeManifest Tests
# ---------------------------------------------------------------------------

def test_submission_envelope_manifest_valid():
    """SubmissionEnvelopeManifest with valid fields should construct."""
    manifest = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id="NB-001",
        submission_reference="REF-001",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=("submission_manifest.json", "eu_declaration.json"),
        ce_marking_included=True,
        eu_declaration_included=True,
        db_registration_included=True,
        regulatory_framework="EU AI Act (EU) 2024/1689",
        manifest_hash="",
        article_refs=("Art 18", "Art 19", "Art 20/23"),
    )
    assert manifest.manifest_id == "manifest-001"
    assert manifest.submission_type == NotifiedBodySubmissionType.INITIAL_ASSESSMENT
    assert manifest.provider_country == "DE"
    assert manifest.notified_body_id == "NB-001"
    assert manifest.regulatory_framework == "EU AI Act (EU) 2024/1689"


def test_submission_envelope_manifest_to_dict():
    """SubmissionEnvelopeManifest.to_dict() should return correct dict."""
    manifest = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.PERIODIC_REASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="FR",
        notified_body_id=None,
        submission_reference="REF-002",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=("submission_manifest.json",),
        ce_marking_included=False,
        eu_declaration_included=True,
        db_registration_included=False,
        article_refs=("Art 18",),
    )
    d = manifest.to_dict()
    assert d["manifest_id"] == "manifest-001"
    assert d["submission_type"] == "periodic_reassessment"
    assert d["provider_country"] == "FR"
    assert d["notified_body_id"] is None
    assert d["enclosed_artifacts"] == ["submission_manifest.json"]


def test_submission_envelope_manifest_compute_hash():
    """SubmissionEnvelopeManifest.compute_hash() should return SHA256 hex."""
    manifest = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.VOLUNTARY,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-003",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=(),
        ce_marking_included=False,
        eu_declaration_included=False,
        db_registration_included=False,
        article_refs=(),
    )
    h = manifest.compute_hash()
    assert len(h) == 64  # SHA256 hex = 64 chars
    assert all(c in "0123456789abcdef" for c in h)


def test_submission_envelope_manifest_hash_deterministic():
    """compute_hash() should be deterministic for identical content."""
    m1 = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-001",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=(),
        ce_marking_included=False,
        eu_declaration_included=False,
        db_registration_included=False,
        article_refs=(),
    )
    m2 = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-001",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=(),
        ce_marking_included=False,
        eu_declaration_included=False,
        db_registration_included=False,
        article_refs=(),
    )
    assert m1.compute_hash() == m2.compute_hash()


# ---------------------------------------------------------------------------
# NotifiedBodySubmissionEnvelope Tests
# ---------------------------------------------------------------------------

def test_notified_body_submission_envelope_valid():
    """NotifiedBodySubmissionEnvelope with valid fields should construct."""
    manifest = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-001",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=("submission_manifest.json",),
        ce_marking_included=True,
        eu_declaration_included=True,
        db_registration_included=True,
        article_refs=("Art 18", "Art 19", "Art 20/23"),
    )
    envelope = NotifiedBodySubmissionEnvelope(
        envelope_id="nb-sub-001",
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-001",
        manifest=manifest,
        ce_attestation=None,
        eu_declaration=None,
        eu_db_payload=None,
        conformity_pack_summary={"pack_id": "pack-001"},
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        regulatory_framework="EU AI Act (EU) 2024/1689",
        envelope_hash="",
        article_refs=("Art 18",),
    )
    assert envelope.envelope_id == "nb-sub-001"
    assert envelope.submission_type == NotifiedBodySubmissionType.INITIAL_ASSESSMENT
    assert envelope.provider_name == "Test Provider"
    assert envelope.regulatory_framework == "EU AI Act (EU) 2024/1689"


def test_notified_body_submission_envelope_to_dict():
    """NotifiedBodySubmissionEnvelope.to_dict() should return correct dict."""
    manifest = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.VOLUNTARY,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-001",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=("submission_manifest.json",),
        ce_marking_included=False,
        eu_declaration_included=False,
        db_registration_included=False,
        article_refs=(),
    )
    envelope = NotifiedBodySubmissionEnvelope(
        envelope_id="nb-sub-002",
        submission_type=NotifiedBodySubmissionType.VOLUNTARY,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id="NB-001",
        submission_reference="REF-001",
        manifest=manifest,
        ce_attestation=None,
        eu_declaration=None,
        eu_db_payload=None,
        conformity_pack_summary={},
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        article_refs=(),
    )
    d = envelope.to_dict()
    assert d["envelope_id"] == "nb-sub-002"
    assert d["submission_type"] == "voluntary"
    assert d["notified_body_id"] == "NB-001"
    assert d["manifest"]["manifest_id"] == "manifest-001"


def test_notified_body_submission_envelope_compute_hash():
    """NotifiedBodySubmissionEnvelope.compute_hash() should return SHA256 hex."""
    manifest = SubmissionEnvelopeManifest(
        manifest_id="manifest-001",
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-001",
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        enclosed_artifacts=(),
        ce_marking_included=False,
        eu_declaration_included=False,
        db_registration_included=False,
        article_refs=(),
    )
    envelope = NotifiedBodySubmissionEnvelope(
        envelope_id="nb-sub-001",
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        pack_id="pack-001",
        system_id="sys-001",
        system_name="AI System X",
        provider_name="Test Provider",
        provider_country="DE",
        notified_body_id=None,
        submission_reference="REF-001",
        manifest=manifest,
        ce_attestation=None,
        eu_declaration=None,
        eu_db_payload=None,
        conformity_pack_summary={},
        submitted_at="2026-04-20T10:00:00Z",
        valid_until="2026-05-20T10:00:00Z",
        article_refs=(),
    )
    h = envelope.compute_hash()
    assert len(h) == 64


# ---------------------------------------------------------------------------
# SubmissionEnvelopeExportResult Tests
# ---------------------------------------------------------------------------

def test_submission_envelope_export_result_valid():
    """SubmissionEnvelopeExportResult with valid fields should construct."""
    result = SubmissionEnvelopeExportResult(
        export_id="exp-001",
        envelope_id="nb-sub-001",
        format=ExportFormat.JSON,
        file_path="/tmp/submission.json",
        file_hash="abc123" * 10 + "ab",
        file_size_bytes=2048,
        exported_at="2026-04-20T10:00:00Z",
        exported_by="system",
    )
    assert result.export_id == "exp-001"
    assert result.envelope_id == "nb-sub-001"
    assert result.format == ExportFormat.JSON
    assert result.file_size_bytes == 2048


def test_submission_envelope_export_result_to_dict():
    """SubmissionEnvelopeExportResult.to_dict() should return correct dict."""
    result = SubmissionEnvelopeExportResult(
        export_id="exp-002",
        envelope_id="nb-sub-001",
        format=ExportFormat.ZIP_BUNDLE,
        file_path="/tmp/submission.zip",
        file_hash="def456" * 10 + "ab",
        file_size_bytes=4096,
        exported_at="2026-04-20T11:00:00Z",
        exported_by="user",
    )
    d = result.to_dict()
    assert d["export_id"] == "exp-002"
    assert d["format"] == "zip_bundle"
    assert d["exported_by"] == "user"


# ---------------------------------------------------------------------------
# Exception Tests
# ---------------------------------------------------------------------------

def test_envelope_pack_incomplete_error_stores_missing():
    """EnvelopePackIncompleteError should store missing list."""
    error = EnvelopePackIncompleteError(["CE attestation", "EU declaration"])
    assert error.missing == ["CE attestation", "EU declaration"]
    assert "CE attestation" in str(error)


def test_envelope_export_error_is_base():
    """EnvelopeExportError should be a ConformityPackError."""
    error = EnvelopeExportError("Export failed")
    assert isinstance(error, ConformityPackError)
    assert isinstance(error, Exception)


def test_submission_envelope_error_is_base():
    """SubmissionEnvelopeError should be a ConformityPackError."""
    error = SubmissionEnvelopeError("Base error")
    assert isinstance(error, ConformityPackError)


# ---------------------------------------------------------------------------
# NotifiedBodySubmissionEnvelopeGenerator Tests
# ---------------------------------------------------------------------------

def test_generator_assemble_envelope_success(tmp_path):
    """assemble_envelope() with complete pack should succeed."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
        notified_body_id="NB-001",
    )

    assert envelope.submission_type == NotifiedBodySubmissionType.INITIAL_ASSESSMENT
    assert envelope.pack_id == pack.pack_id
    assert envelope.system_name == "AI System X"
    assert envelope.provider_country == "DE"
    assert envelope.notified_body_id == "NB-001"
    assert envelope.submission_reference == "REF-001"
    assert envelope.envelope_hash != ""
    assert len(envelope.envelope_hash) == 64


def test_generator_assemble_envelope_incomplete_pack_raises(tmp_path):
    """assemble_envelope() with pack_complete=False should raise."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()
    # Override pack_complete to False
    pack = Art1629ConformityPack(
        pack_id=pack.pack_id,
        system_id=pack.system_id,
        provider_name=pack.provider_name,
        sections=pack.sections,
        pack_complete=False,
        generated_at=pack.generated_at,
        valid_until=pack.valid_until,
        regulatory_framework=pack.regulatory_framework,
        pack_hash=pack.pack_hash,
        article_refs=pack.article_refs,
    )

    with pytest.raises(EnvelopePackIncompleteError) as exc_info:
        gen.assemble_envelope(
            pack=pack,
            submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
            submission_reference="REF-001",
            system_name="AI System X",
            provider_country="DE",
        )
    assert "pack_complete=False" in str(exc_info.value)


def test_generator_assemble_envelope_missing_eu_declaration_raises(tmp_path):
    """assemble_envelope() with no EU declaration should raise."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack(include_eu_decl=False)

    with pytest.raises(EnvelopePackIncompleteError) as exc_info:
        gen.assemble_envelope(
            pack=pack,
            submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
            submission_reference="REF-001",
            system_name="AI System X",
            provider_country="DE",
        )
    assert "EU declaration" in str(exc_info.value)


def test_generator_assemble_envelope_missing_ce_raises_non_voluntary(tmp_path):
    """assemble_envelope() without CE attestation for non-voluntary raises."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack(include_ce=False)

    with pytest.raises(EnvelopePackIncompleteError) as exc_info:
        gen.assemble_envelope(
            pack=pack,
            submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
            submission_reference="REF-001",
            system_name="AI System X",
            provider_country="DE",
        )
    assert "CE marking attestation" in str(exc_info.value)


def test_generator_assemble_envelope_voluntary_without_ce_succeeds(tmp_path):
    """assemble_envelope() voluntary type without CE attestation should succeed."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack(include_ce=False)

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.VOLUNTARY,
        submission_reference="REF-VOL-001",
        system_name="AI System X",
        provider_country="FR",
    )

    assert envelope.submission_type == NotifiedBodySubmissionType.VOLUNTARY
    assert envelope.ce_attestation is None
    assert envelope.eu_declaration is not None


def test_generator_assemble_envelope_derives_country_from_db_payload(tmp_path):
    """assemble_envelope() derives provider_country from DB payload if not given."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.PERIODIC_REASSESSMENT,
        submission_reference="REF-002",
        system_name="AI System X",
        provider_country="",  # Empty -- should derive from DB payload
    )

    assert envelope.provider_country == "DE"  # From EUDatabaseRegistrationPayload


def test_generator_assemble_envelope_enclosed_artifacts_correct(tmp_path):
    """assemble_envelope() should correctly list enclosed artifacts."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack(include_db_payload=False)  # No DB payload

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-003",
        system_name="AI System X",
        provider_country="DE",
    )

    artifacts = set(envelope.manifest.enclosed_artifacts)
    assert "submission_manifest.json" in artifacts
    assert "conformity_pack_summary.json" in artifacts
    assert "eu_declaration_of_conformity.json" in artifacts
    assert "ce_marking_attestation.json" in artifacts
    assert "eu_database_registration_payload.json" not in artifacts


def test_generator_assemble_envelope_manifest_hash_set(tmp_path):
    """assemble_envelope() should set manifest_hash on the manifest."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
    )

    assert envelope.manifest.manifest_hash != ""
    assert len(envelope.manifest.manifest_hash) == 64


def test_generator_assemble_envelope_with_ce_and_decl(tmp_path):
    """assemble_envelope() should correctly wire CE attestation and EU declaration."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack(include_ce=True, include_eu_decl=True, include_db_payload=True)

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.SUBSTANTIVE_CHANGE,
        submission_reference="REF-CHANGE-001",
        system_name="AI System Y",
        provider_country="NL",
        notified_body_id="NB-002",
    )

    assert envelope.ce_attestation is not None
    assert envelope.eu_declaration is not None
    assert envelope.eu_db_payload is not None
    assert envelope.notified_body_id == "NB-002"


def test_generator_assemble_envelope_stores_envelope(tmp_path):
    """assemble_envelope() should store the envelope for later retrieval."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
    )

    retrieved = gen.get_envelope(envelope.envelope_id)
    assert retrieved.envelope_id == envelope.envelope_id
    assert retrieved.submission_reference == "REF-001"


def test_generator_assemble_envelope_system_id_override(tmp_path):
    """assemble_envelope() should allow system_id override."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack(system_id="original-sys-id")

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
        system_id="override-sys-id",
    )

    assert envelope.system_id == "override-sys-id"


def test_generator_get_envelope_not_found_raises(tmp_path):
    """get_envelope() with unknown ID should raise."""
    gen = _make_generator(tmp_path)

    with pytest.raises(SubmissionEnvelopeError) as exc_info:
        gen.get_envelope("unknown-envelope")
    assert "unknown-envelope" in str(exc_info.value)


def test_generator_list_envelopes_empty(tmp_path):
    """list_envelopes() with no envelopes should return empty list."""
    gen = _make_generator(tmp_path)
    assert gen.list_envelopes() == []


def test_generator_list_envelopes_by_pack_id(tmp_path):
    """list_envelopes() should filter by pack_id."""
    gen = _make_generator(tmp_path)
    pack1 = _make_complete_pack(pack_id="pack-A")
    pack2 = _make_complete_pack(pack_id="pack-B")

    env1 = gen.assemble_envelope(
        pack=pack1,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-A",
        system_name="System A",
        provider_country="DE",
    )
    env2 = gen.assemble_envelope(
        pack=pack2,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-B",
        system_name="System B",
        provider_country="FR",
    )

    envelopes = gen.list_envelopes(pack_id="pack-A")
    assert len(envelopes) == 1
    assert envelopes[0].pack_id == "pack-A"


def test_generator_list_envelopes_by_submission_type(tmp_path):
    """list_envelopes() should filter by submission_type."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-INIT",
        system_name="System X",
        provider_country="DE",
    )
    gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.VOLUNTARY,
        submission_reference="REF-VOL",
        system_name="System X",
        provider_country="DE",
    )

    envelopes = gen.list_envelopes(submission_type=NotifiedBodySubmissionType.VOLUNTARY)
    assert len(envelopes) == 1
    assert envelopes[0].submission_type == NotifiedBodySubmissionType.VOLUNTARY


def test_generator_export_json(tmp_path):
    """export_envelope() to JSON should produce valid JSON file."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
    )

    result = gen.export_envelope(
        envelope_id=envelope.envelope_id,
        format=ExportFormat.JSON,
        exported_by="test",
    )

    assert result.format == ExportFormat.JSON
    assert result.file_path.endswith(".json")
    assert result.file_hash != ""
    assert len(result.file_hash) == 64
    assert result.exported_by == "test"

    # Verify JSON is valid
    with open(result.file_path) as f:
        data = json.load(f)
    assert data["envelope_id"] == envelope.envelope_id
    assert data["submission_type"] == "initial_assessment"


def test_generator_export_zip(tmp_path):
    """export_envelope() to ZIP should produce valid ZIP with all artifacts."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
    )

    result = gen.export_envelope(
        envelope_id=envelope.envelope_id,
        format=ExportFormat.ZIP_BUNDLE,
        exported_by="test",
    )

    assert result.format == ExportFormat.ZIP_BUNDLE
    assert result.file_path.endswith(".zip")
    assert result.file_hash != ""
    assert len(result.file_hash) == 64

    # Verify ZIP contents
    with zipfile.ZipFile(result.file_path) as zf:
        names = zf.namelist()
        assert "submission_manifest.json" in names
        assert "conformity_pack_summary.json" in names
        assert "eu_declaration_of_conformity.json" in names
        assert "ce_marking_attestation.json" in names
        assert "envelope_metadata.json" in names


def test_generator_export_zip_without_db_payload(tmp_path):
    """ZIP export should omit db_registration file when payload is absent."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack(include_db_payload=False)

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
    )

    result = gen.export_envelope(
        envelope_id=envelope.envelope_id,
        format=ExportFormat.ZIP_BUNDLE,
        exported_by="test",
    )

    with zipfile.ZipFile(result.file_path) as zf:
        names = zf.namelist()
        assert "eu_database_registration_payload.json" not in names
        assert "submission_manifest.json" in names


def test_generator_export_envelope_not_found_raises(tmp_path):
    """export_envelope() with unknown ID should raise."""
    gen = _make_generator(tmp_path)

    with pytest.raises(SubmissionEnvelopeError) as exc_info:
        gen.export_envelope("unknown-env-id", format=ExportFormat.JSON)
    assert "unknown-env-id" in str(exc_info.value)


def test_generator_export_unsupported_format_raises(tmp_path):
    """export_envelope() with PDF format should raise."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
    )

    with pytest.raises(EnvelopeExportError) as exc_info:
        gen.export_envelope(
            envelope_id=envelope.envelope_id,
            format=ExportFormat.PDF,
            exported_by="test",
        )
    assert "Unsupported export format" in str(exc_info.value)


def test_generator_export_idempotent_ids(tmp_path):
    """Each export should produce a unique export_id."""
    gen = _make_generator(tmp_path)
    pack = _make_complete_pack()

    envelope = gen.assemble_envelope(
        pack=pack,
        submission_type=NotifiedBodySubmissionType.INITIAL_ASSESSMENT,
        submission_reference="REF-001",
        system_name="AI System X",
        provider_country="DE",
    )

    result1 = gen.export_envelope(envelope_id=envelope.envelope_id, format=ExportFormat.JSON)
    result2 = gen.export_envelope(envelope_id=envelope.envelope_id, format=ExportFormat.JSON)

    assert result1.export_id != result2.export_id


def test_module_version():
    """SUBMISSION_ENVELOPE_VERSION should be set."""
    import runtime.compliance.eu_ai_act.art30_41_submission_envelope as mod
    assert hasattr(mod, "SUBMISSION_ENVELOPE_VERSION")
    assert mod.SUBMISSION_ENVELOPE_VERSION == "1.0"
