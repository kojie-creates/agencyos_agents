"""
WQ-UNI-3070 — Tests for EU AI Act Articles 42-49 Conformity Standards Engine.

Tests cover:
    - ConformityAssessment schema validation
    - NotifiedBodyDesignation schema validation
    - CertificateOfCompliance schema validation
    - assess_conformity with conform / non_conform / partial results
    - designate_body happy path
    - issue_certificate / revoke_certificate lifecycle
    - get_active_certificates filtering
    - generate_conformity_report aggregation
    - Unknown body / unknown cert error paths
    - ControlViolationWriter integration (non_conform, revocation)
    - ControlViolationWriter=None no-op path
    - ImportError fallback for ControlViolationRecord
    - 100% branch coverage of engine and schema modules

Author: WQ-UNI-3070 Engineering
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.eu_ai_act.art42_49_conformity_schema import (
    CertificateOfCompliance,
    ConformityAssessment,
    NotifiedBodyDesignation,
)
from src.protocols.runtime.compliance.eu_ai_act.art42_49_conformity import ART4249ConformityEngine


# =====================================================================
# Schema Tests — ConformityAssessment
# =====================================================================


def test_conformity_assessment_valid():
    """ConformityAssessment with valid fields should construct."""
    ca = ConformityAssessment(
        assessment_id="ca-001",
        system_id="sys-001",
        standards_applied=["EN 12345", "EN 67890"],
        assessment_date="2026-04-27T10:00:00Z",
        result="conform",
        assessor_body="Notified Body A",
    )
    assert ca.assessment_id == "ca-001"
    assert ca.result == "conform"
    assert ca.standards_applied == ["EN 12345", "EN 67890"]
    assert ca.valid_until is None


def test_conformity_assessment_valid_with_valid_until():
    """ConformityAssessment with valid_until set should construct."""
    ca = ConformityAssessment(
        assessment_id="ca-002",
        system_id="sys-001",
        standards_applied=["EN 12345"],
        assessment_date="2026-04-27T10:00:00Z",
        result="partial",
        assessor_body="Notified Body A",
        valid_until="2027-04-27T10:00:00Z",
    )
    assert ca.valid_until == "2027-04-27T10:00:00Z"


def test_conformity_assessment_rejects_invalid_result():
    """ConformityAssessment should reject invalid result."""
    with pytest.raises(ValueError, match="Invalid assessment result"):
        ConformityAssessment(
            assessment_id="ca-001",
            system_id="sys-001",
            standards_applied=[],
            assessment_date="2026-04-27T10:00:00Z",
            result="invalid",
            assessor_body="Body A",
        )


def test_conformity_assessment_rejects_empty_result():
    """ConformityAssessment should reject empty result."""
    with pytest.raises(ValueError, match="Invalid assessment result"):
        ConformityAssessment(
            assessment_id="ca-001",
            system_id="sys-001",
            standards_applied=[],
            assessment_date="2026-04-27T10:00:00Z",
            result="",
            assessor_body="Body A",
        )


def test_conformity_assessment_frozen():
    """ConformityAssessment should be immutable."""
    ca = ConformityAssessment(
        assessment_id="ca-001",
        system_id="sys-001",
        standards_applied=["EN 12345"],
        assessment_date="2026-04-27T10:00:00Z",
        result="conform",
        assessor_body="Body A",
    )
    with pytest.raises(AttributeError):
        ca.result = "non_conform"  # type: ignore


# =====================================================================
# Schema Tests — NotifiedBodyDesignation
# =====================================================================


def test_notified_body_designation_valid():
    """NotifiedBodyDesignation with valid fields should construct."""
    nb = NotifiedBodyDesignation(
        body_id="nb-001",
        name="EU Notified Body Corp",
        designation_scope="High-risk AI systems — Annex III",
        designated_by="National Notifying Authority",
        designated_date="2026-04-27T10:00:00Z",
        status="active",
    )
    assert nb.body_id == "nb-001"
    assert nb.name == "EU Notified Body Corp"
    assert nb.status == "active"


def test_notified_body_designation_rejects_invalid_status():
    """NotifiedBodyDesignation should reject invalid status."""
    with pytest.raises(ValueError, match="Invalid body status"):
        NotifiedBodyDesignation(
            body_id="nb-001",
            name="Body",
            designation_scope="Scope",
            designated_by="Authority",
            designated_date="2026-04-27T10:00:00Z",
            status="unknown",
        )


def test_notified_body_designation_suspended():
    """NotifiedBodyDesignation with status='suspended' should construct."""
    nb = NotifiedBodyDesignation(
        body_id="nb-002",
        name="Suspended Body",
        designation_scope="Scope",
        designated_by="Authority",
        designated_date="2026-04-27T10:00:00Z",
        status="suspended",
    )
    assert nb.status == "suspended"


def test_notified_body_designation_withdrawn():
    """NotifiedBodyDesignation with status='withdrawn' should construct."""
    nb = NotifiedBodyDesignation(
        body_id="nb-003",
        name="Withdrawn Body",
        designation_scope="Scope",
        designated_by="Authority",
        designated_date="2026-04-27T10:00:00Z",
        status="withdrawn",
    )
    assert nb.status == "withdrawn"


def test_notified_body_designation_frozen():
    """NotifiedBodyDesignation should be immutable."""
    nb = NotifiedBodyDesignation(
        body_id="nb-001",
        name="Body",
        designation_scope="Scope",
        designated_by="Authority",
        designated_date="2026-04-27T10:00:00Z",
        status="active",
    )
    with pytest.raises(AttributeError):
        nb.status = "withdrawn"  # type: ignore


# =====================================================================
# Schema Tests — CertificateOfCompliance
# =====================================================================


def test_certificate_of_compliance_valid():
    """CertificateOfCompliance with valid fields should construct."""
    cert = CertificateOfCompliance(
        cert_id="cert-001",
        system_id="sys-001",
        body_id="nb-001",
        issued_at="2026-04-27T10:00:00Z",
        expires_at="2031-04-27T10:00:00Z",
        standards_refs=["EN 12345"],
    )
    assert cert.cert_id == "cert-001"
    assert cert.status == "active"


def test_certificate_of_compliance_rejects_invalid_status():
    """CertificateOfCompliance should reject invalid status."""
    with pytest.raises(ValueError, match="Invalid certificate status"):
        CertificateOfCompliance(
            cert_id="cert-001",
            system_id="sys-001",
            body_id="nb-001",
            issued_at="2026-04-27T10:00:00Z",
            expires_at="2031-04-27T10:00:00Z",
            standards_refs=["EN 12345"],
            status="unknown",
        )


def test_certificate_of_compliance_expired():
    """CertificateOfCompliance with status='expired' should construct."""
    cert = CertificateOfCompliance(
        cert_id="cert-002",
        system_id="sys-001",
        body_id="nb-001",
        issued_at="2021-04-27T10:00:00Z",
        expires_at="2026-04-27T10:00:00Z",
        standards_refs=["EN 12345"],
        status="expired",
    )
    assert cert.status == "expired"


def test_certificate_of_compliance_revoked():
    """CertificateOfCompliance with status='revoked' should construct."""
    cert = CertificateOfCompliance(
        cert_id="cert-003",
        system_id="sys-001",
        body_id="nb-001",
        issued_at="2026-04-27T10:00:00Z",
        expires_at="2031-04-27T10:00:00Z",
        standards_refs=["EN 12345"],
        status="revoked",
    )
    assert cert.status == "revoked"


def test_certificate_of_compliance_frozen():
    """CertificateOfCompliance should be immutable."""
    cert = CertificateOfCompliance(
        cert_id="cert-001",
        system_id="sys-001",
        body_id="nb-001",
        issued_at="2026-04-27T10:00:00Z",
        expires_at="2031-04-27T10:00:00Z",
        standards_refs=["EN 12345"],
    )
    with pytest.raises(AttributeError):
        cert.status = "revoked"  # type: ignore


# =====================================================================
# Engine Fixtures
# =====================================================================


@pytest.fixture
def mock_event_log():
    """Return a MagicMock ImmutableEventLog."""
    return MagicMock()


@pytest.fixture
def mock_writer():
    """Return a MagicMock ControlViolationWriter."""
    return MagicMock()


@pytest.fixture
def engine(mock_event_log):
    """Return an ART4249ConformityEngine without control_writer."""
    return ART4249ConformityEngine(
        event_log=mock_event_log,
        provider_name="Test Provider",
        system_id="sys-001",
        region="EU",
        jurisdiction="EU",
        control_writer=None,
    )


@pytest.fixture
def engine_with_writer(mock_event_log, mock_writer):
    """Return an ART4249ConformityEngine with a control_writer."""
    return ART4249ConformityEngine(
        event_log=mock_event_log,
        provider_name="Test Provider",
        system_id="sys-001",
        region="EU",
        jurisdiction="EU",
        control_writer=mock_writer,
    )


# =====================================================================
# Engine Tests — assess_conformity
# =====================================================================


def test_assess_conformity_conform(engine):
    """assess_conformity with 3+ standards should yield result='conform'."""
    ca = engine.assess_conformity(
        standards_applied=["EN 12345", "EN 67890", "EN 11111"],
        assessor_body="Notified Body A",
        trace_id="trace-001",
    )
    assert ca.result == "conform"
    assert ca.system_id == "sys-001"
    assert ca.assessor_body == "Notified Body A"
    assert len(ca.standards_applied) == 3


def test_assess_conformity_non_conform(engine):
    """assess_conformity with empty standards should yield result='non_conform'."""
    ca = engine.assess_conformity(
        standards_applied=[],
        assessor_body="Notified Body A",
        trace_id="trace-002",
    )
    assert ca.result == "non_conform"


def test_assess_conformity_partial(engine):
    """assess_conformity with 1-2 standards should yield result='partial'."""
    ca = engine.assess_conformity(
        standards_applied=["EN 12345"],
        assessor_body="Notified Body A",
        trace_id="trace-003",
    )
    assert ca.result == "partial"

    ca2 = engine.assess_conformity(
        standards_applied=["EN 12345", "EN 67890"],
        assessor_body="Notified Body A",
        trace_id="trace-004",
    )
    assert ca2.result == "partial"


def test_assess_conformity_non_conform_triggers_violation(engine_with_writer, mock_writer):
    """assess_conformity non_conform should emit a control violation."""
    ca = engine_with_writer.assess_conformity(
        standards_applied=[],
        assessor_body="Notified Body A",
        trace_id="trace-violation",
    )
    assert ca.result == "non_conform"
    mock_writer.write.assert_called_once()
    _, kwargs = mock_writer.write.call_args
    assert kwargs["violation"].violation_type == "conformity_assessment_non_conform"


def test_assess_conformity_conform_no_violation(engine_with_writer, mock_writer):
    """assess_conformity conform should NOT emit a control violation."""
    ca = engine_with_writer.assess_conformity(
        standards_applied=["EN 12345", "EN 67890", "EN 11111"],
        assessor_body="Notified Body A",
        trace_id="trace-no-violation",
    )
    assert ca.result == "conform"
    mock_writer.write.assert_not_called()


def test_assess_conformity_partial_no_violation(engine_with_writer, mock_writer):
    """assess_conformity partial should NOT emit a control violation."""
    ca = engine_with_writer.assess_conformity(
        standards_applied=["EN 12345"],
        assessor_body="Notified Body A",
        trace_id="trace-partial",
    )
    assert ca.result == "partial"
    mock_writer.write.assert_not_called()


# =====================================================================
# Engine Tests — designate_body
# =====================================================================


def test_designate_body(engine):
    """designate_body should return a NotifiedBodyDesignation with active status."""
    nb = engine.designate_body(
        name="EU Notified Body Corp",
        scope="High-risk AI systems — Annex III",
        designated_by="National Notifying Authority",
        trace_id="trace-designate",
    )
    assert nb.name == "EU Notified Body Corp"
    assert nb.designation_scope == "High-risk AI systems — Annex III"
    assert nb.designated_by == "National Notifying Authority"
    assert nb.status == "active"
    assert nb.body_id.startswith("nb-")


def test_designate_body_stores_reference(engine):
    """designate_body should make the body referenceable by body_id."""
    nb = engine.designate_body(
        name="Test Body",
        scope="Scope",
        designated_by="Authority",
        trace_id="trace-ref",
    )
    # Verify body is stored by issuing a cert referencing it
    cert = engine.issue_certificate(
        body_id=nb.body_id,
        standards_refs=["EN 12345"],
        trace_id="trace-cert",
    )
    assert cert.body_id == nb.body_id


# =====================================================================
# Engine Tests — issue_certificate / revoke_certificate
# =====================================================================


def test_issue_certificate(engine):
    """issue_certificate should return an active CertificateOfCompliance."""
    nb = engine.designate_body(
        name="Body",
        scope="Scope",
        designated_by="Authority",
        trace_id="trace-designate",
    )
    cert = engine.issue_certificate(
        body_id=nb.body_id,
        standards_refs=["EN 12345", "EN 67890"],
        trace_id="trace-issue",
    )
    assert cert.status == "active"
    assert cert.cert_id.startswith("cert-")
    assert cert.standards_refs == ["EN 12345", "EN 67890"]
    assert cert.body_id == nb.body_id
    assert cert.system_id == "sys-001"


def test_issue_certificate_unknown_body(engine):
    """issue_certificate should raise ValueError for unknown body_id."""
    with pytest.raises(ValueError, match="Unknown notified body"):
        engine.issue_certificate(
            body_id="nb-nonexistent",
            standards_refs=["EN 12345"],
            trace_id="trace-unknown-body",
        )


def test_revoke_certificate(engine):
    """revoke_certificate should return a revoked CertificateOfCompliance."""
    nb = engine.designate_body(
        name="Body",
        scope="Scope",
        designated_by="Authority",
        trace_id="trace-designate",
    )
    cert = engine.issue_certificate(
        body_id=nb.body_id,
        standards_refs=["EN 12345"],
        trace_id="trace-issue",
    )
    revoked = engine.revoke_certificate(
        cert_id=cert.cert_id,
        trace_id="trace-revoke",
    )
    assert revoked.status == "revoked"
    assert revoked.cert_id == cert.cert_id
    # Original fields preserved
    assert revoked.body_id == nb.body_id
    assert revoked.system_id == "sys-001"


def test_revoke_certificate_unknown_cert(engine):
    """revoke_certificate should raise ValueError for unknown cert_id."""
    with pytest.raises(ValueError, match="Unknown certificate"):
        engine.revoke_certificate(
            cert_id="cert-nonexistent",
            trace_id="trace-unknown-cert",
        )


def test_revoke_certificate_triggers_violation(engine_with_writer, mock_writer):
    """revoke_certificate should emit a control violation."""
    nb = engine_with_writer.designate_body(
        name="Body",
        scope="Scope",
        designated_by="Authority",
        trace_id="trace-designate",
    )
    cert = engine_with_writer.issue_certificate(
        body_id=nb.body_id,
        standards_refs=["EN 12345"],
        trace_id="trace-issue",
    )
    mock_writer.reset_mock()
    revoked = engine_with_writer.revoke_certificate(
        cert_id=cert.cert_id,
        trace_id="trace-revoke-violation",
    )
    assert revoked.status == "revoked"
    mock_writer.write.assert_called_once()
    _, kwargs = mock_writer.write.call_args
    assert kwargs["violation"].violation_type == "certificate_revoked"


# =====================================================================
# Engine Tests — get_active_certificates
# =====================================================================


def test_get_active_certificates_empty(engine):
    """get_active_certificates should return empty list when no certs."""
    assert engine.get_active_certificates() == []


def test_get_active_certificates_filters_revoked(engine):
    """get_active_certificates should exclude revoked certificates."""
    nb = engine.designate_body(
        name="Body",
        scope="Scope",
        designated_by="Authority",
        trace_id="trace-designate",
    )
    cert = engine.issue_certificate(
        body_id=nb.body_id,
        standards_refs=["EN 12345"],
        trace_id="trace-issue",
    )
    assert len(engine.get_active_certificates()) == 1

    engine.revoke_certificate(cert_id=cert.cert_id, trace_id="trace-revoke")
    assert engine.get_active_certificates() == []


# =====================================================================
# Engine Tests — generate_conformity_report
# =====================================================================


def test_generate_conformity_report_empty(engine):
    """generate_conformity_report should return zeros when empty."""
    report = engine.generate_conformity_report(trace_id="trace-report")
    assert report["total_assessments"] == 0
    assert report["conform_assessments"] == 0
    assert report["non_conform_assessments"] == 0
    assert report["partial_assessments"] == 0
    assert report["total_bodies"] == 0
    assert report["active_bodies"] == 0
    assert report["total_certificates"] == 0
    assert report["active_certificates"] == 0
    assert report["trace_id"] == "trace-report"
    assert report["provider_name"] == "Test Provider"
    assert report["system_id"] == "sys-001"


def test_generate_conformity_report_with_data(engine):
    """generate_conformity_report should aggregate correctly."""
    engine.assess_conformity(
        standards_applied=["EN 1", "EN 2", "EN 3"],
        assessor_body="Body A",
        trace_id="trace-1",
    )
    engine.assess_conformity(
        standards_applied=[],
        assessor_body="Body A",
        trace_id="trace-2",
    )
    engine.assess_conformity(
        standards_applied=["EN 1"],
        assessor_body="Body A",
        trace_id="trace-3",
    )
    nb = engine.designate_body(
        name="Body",
        scope="Scope",
        designated_by="Authority",
        trace_id="trace-4",
    )
    engine.issue_certificate(
        body_id=nb.body_id,
        standards_refs=["EN 12345"],
        trace_id="trace-5",
    )

    report = engine.generate_conformity_report(trace_id="trace-report")
    assert report["total_assessments"] == 3
    assert report["conform_assessments"] == 1
    assert report["non_conform_assessments"] == 1
    assert report["partial_assessments"] == 1
    assert report["total_bodies"] == 1
    assert report["active_bodies"] == 1
    assert report["total_certificates"] == 1
    assert report["active_certificates"] == 1


# =====================================================================
# Engine Tests — control_writer=None no-op
# =====================================================================


def test_control_writer_none_non_conform(engine):
    """engine with control_writer=None should not error on non_conform."""
    ca = engine.assess_conformity(
        standards_applied=[],
        assessor_body="Body A",
        trace_id="trace-no-writer",
    )
    assert ca.result == "non_conform"


def test_control_writer_none_revoke(engine):
    """engine with control_writer=None should not error on revoke."""
    nb = engine.designate_body(
        name="Body",
        scope="Scope",
        designated_by="Authority",
        trace_id="trace-designate",
    )
    cert = engine.issue_certificate(
        body_id=nb.body_id,
        standards_refs=["EN 12345"],
        trace_id="trace-issue",
    )
    revoked = engine.revoke_certificate(
        cert_id=cert.cert_id,
        trace_id="trace-revoke",
    )
    assert revoked.status == "revoked"


# =====================================================================
# Engine Tests — default params
# =====================================================================


def test_engine_default_region_and_jurisdiction(mock_event_log):
    """Engine defaults should be EU and EU."""
    engine = ART4249ConformityEngine(
        event_log=mock_event_log,
        provider_name="P",
        system_id="S",
    )
    assert engine._region == "EU"
    assert engine._jurisdiction == "EU"


# =====================================================================
# Engine Tests — _emit_control_violation ImportError fallback
# =====================================================================


def test_emit_violation_import_error(mock_event_log, mock_writer):
    """_emit_control_violation should silently handle ImportError."""
    engine = ART4249ConformityEngine(
        event_log=mock_event_log,
        provider_name="P",
        system_id="S",
        control_writer=mock_writer,
    )
    import sys
    with patch.dict(
        sys.modules,
        {"runtime.compliance.control_violation_writer": None},
    ):
        # Should not raise — ImportError is caught inside _emit_control_violation
        engine.assess_conformity(
            standards_applied=[],
            assessor_body="Body",
            trace_id="trace-import-error",
        )
    # writer.write should NOT be called because ImportError prevents construction
    mock_writer.write.assert_not_called()


# =====================================================================
# Schema Tests — edge coverage for status constants
# =====================================================================


def test_valid_assessment_results_coverage():
    """Cover all valid assessment results in schema."""
    for r in ("conform", "non_conform", "partial"):
        ca = ConformityAssessment(
            assessment_id="ca-cov",
            system_id="sys-001",
            standards_applied=[],
            assessment_date="2026-04-27T10:00:00Z",
            result=r,
            assessor_body="Body A",
        )
        assert ca.result == r


def test_valid_body_statuses_coverage():
    """Cover all valid body statuses in schema."""
    for s in ("active", "suspended", "withdrawn"):
        nb = NotifiedBodyDesignation(
            body_id="nb-cov",
            name="Body",
            designation_scope="Scope",
            designated_by="Authority",
            designated_date="2026-04-27T10:00:00Z",
            status=s,
        )
        assert nb.status == s


def test_valid_cert_statuses_coverage():
    """Cover all valid certificate statuses in schema."""
    for s in ("active", "expired", "revoked"):
        cert = CertificateOfCompliance(
            cert_id="cert-cov",
            system_id="sys-001",
            body_id="nb-001",
            issued_at="2026-04-27T10:00:00Z",
            expires_at="2031-04-27T10:00:00Z",
            standards_refs=[],
            status=s,
        )
        assert cert.status == s


# =====================================================================
# Module Import Test
# =====================================================================


def test_module_loads():
    """Verify the engine module loads without ImportError."""
    from src.protocols.runtime.compliance.eu_ai_act import art42_49_conformity  # noqa: F811

    assert art42_49_conformity.ART4249ConformityEngine is not None
