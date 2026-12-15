"""
WQ-UNI-398 — Tests for 42 CFR Part 2 Consent & Core Disclosure Framework.

Coverage targets:
  - CFRPart2ConsentEngine: validate_consent, assess_disclosure_permissibility,
    check_prohibition_status, record_consent, record_disclosure_request,
    cfr_part2_readiness_report, _is_valid_court_order_citation
  - CFRPart2ConsentStore: all public methods
  - All frozen dataclasses: ConsentElementResult, ConsentValidationResult,
    SUDPatientConsent, CFRPart2DisclosureRequest, DisclosurePermissibilityResult,
    CFRPart2ReadinessReport
  - All enums: ConsentStatus, DisclosurePermissibility, ConsentElement
  - Error types: ConsentNotFoundError, DisclosureRequestNotFoundError

Requires >=90% coverage.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

import pytest

from src.protocols.runtime.compliance.cfr_part2_consent import (
    CFRPart2ConsentEngine,
    CFRPart2ConsentStore,
    CFRPart2DisclosureRequest,
    CFRPart2ReadinessReport,
    CFRPart2NoticeGenerator,
    ConsentElement,
    ConsentElementResult,
    ConsentStatus,
    ConsentStatusError,
    ConsentValidationResult,
    DisclosurePermissibility,
    DisclosurePermissibilityResult,
    SUDPatientConsent,
    ConsentNotFoundError,
    DisclosureRequestNotFoundError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_future_date(years: int = 1) -> str:
    dt = datetime.now(timezone.utc).replace(year=datetime.now(timezone.utc).year + years)
    return dt.date().isoformat()


def make_past_date(years: int = 1) -> str:
    dt = datetime.now(timezone.utc).replace(year=datetime.now(timezone.utc).year - years)
    return dt.date().isoformat()


def build_valid_consent(
    consent_id: Optional[str] = None,
    patient_id_hash: Optional[str] = None,
    consent_date: Optional[str] = None,
    duration: Optional[str] = None,
    status: ConsentStatus = ConsentStatus.VALID,
    date_of_birth: str = "1990-01-01",
    restriction: str = "No re-disclosure to third parties",
    witness_name: Optional[str] = "Jane Witness",
    patient_name: str = "John Doe",
) -> SUDPatientConsent:
    """Build a SUDPatientConsent with all §2.31 elements populated."""
    return SUDPatientConsent(
        consent_id=consent_id or str(uuid.uuid4()),
        patient_id_hash=patient_id_hash or "hash_patient_abc123",
        patient_name=patient_name,
        date_of_birth=date_of_birth,
        organization_name="Acme Health Services",
        described_purpose="Coordinated care coordination",
        purpose_limitation="Care coordination only",
        restriction=restriction,
        duration=duration or make_future_date(),
        patient_signature_date=make_utc_now()[:10],
        witness_name=witness_name,
        consent_date=consent_date or make_utc_now()[:10],
        created_at=make_utc_now(),
        status=status,
    )


def build_disclosure_request(
    request_id: Optional[str] = None,
    patient_id_hash: Optional[str] = None,
    disclosure_basis: str = "consent",
    consent_id: Optional[str] = None,
    court_order_citation: Optional[str] = None,
    research_irb_authorization: Optional[str] = None,
    audit_evaluation_authority: Optional[str] = None,
    requesting_organization: str = "Requesting Org LLC",
    purpose: str = "Care coordination",
) -> CFRPart2DisclosureRequest:
    return CFRPart2DisclosureRequest(
        request_id=request_id or str(uuid.uuid4()),
        patient_id_hash=patient_id_hash or "hash_patient_abc123",
        requesting_organization=requesting_organization,
        disclosure_basis=disclosure_basis,
        court_order_citation=court_order_citation,
        research_irb_authorization=research_irb_authorization,
        audit_evaluation_authority=audit_evaluation_authority,
        purpose=purpose,
        requested_at=make_utc_now(),
        consent_id=consent_id,
        trace_id=f"trace_{uuid.uuid4().hex[:8]}",
    )


@pytest.fixture
def store() -> CFRPart2ConsentStore:
    return CFRPart2ConsentStore()


@pytest.fixture
def notice_generator() -> CFRPart2NoticeGenerator:
    return CFRPart2NoticeGenerator()


@pytest.fixture
def engine(store, notice_generator) -> CFRPart2ConsentEngine:
    return CFRPart2ConsentEngine(store=store, notice_generator=notice_generator)


class TestConsentStatusError:
    def test_constructor_and_attributes(self):
        err = ConsentStatusError(consent_id="cid_abc", status=ConsentStatus.REVOKED)
        assert err.consent_id == "cid_abc"
        assert err.status == ConsentStatus.REVOKED
        assert "cid_abc" in str(err)
        assert "revoked" in str(err)


class TestConsentNotFoundError:
    def test_constructor_and_attributes(self):
        err = ConsentNotFoundError("cid_missing")
        assert err.consent_id == "cid_missing"
        assert "cid_missing" in str(err)


class TestDisclosureRequestNotFoundError:
    def test_constructor_and_attributes(self):
        err = DisclosureRequestNotFoundError("req_missing")
        assert err.request_id == "req_missing"
        assert "req_missing" in str(err)


# ---------------------------------------------------------------------------
# ConsentElementResult — field coverage
# ---------------------------------------------------------------------------

class TestConsentElementResult:
    def test_fields(self):
        r = ConsentElementResult(
            element=ConsentElement.PATIENT_NAME,
            present=True,
            errors=(),
        )
        assert r.element == ConsentElement.PATIENT_NAME
        assert r.present is True
        assert r.errors == ()

    def test_errors_tuple(self):
        r = ConsentElementResult(
            element=ConsentElement.DURATION,
            present=False,
            errors=("§2.31 element duration is missing or empty",),
        )
        assert len(r.errors) == 1
        assert "duration" in r.errors[0]


# ---------------------------------------------------------------------------
# ConsentValidationResult — field coverage
# ---------------------------------------------------------------------------

class TestConsentValidationResult:
    def test_valid_result(self):
        consent = build_valid_consent(consent_id="cid_001")
        element_result = ConsentElementResult(
            element=ConsentElement.PATIENT_NAME, present=True, errors=()
        )
        result = ConsentValidationResult(
            consent_id="cid_001",
            status=ConsentStatus.VALID,
            element_results=(element_result,),
            all_elements_present=True,
            is_valid=True,
            summary="Valid",
        )
        assert result.is_valid is True
        assert result.status == ConsentStatus.VALID
        assert result.all_elements_present is True

    def test_incomplete_result(self):
        result = ConsentValidationResult(
            consent_id="cid_002",
            status=ConsentStatus.INCOMPLETE,
            element_results=(),
            all_elements_present=False,
            is_valid=False,
            summary="Incomplete",
        )
        assert result.is_valid is False
        assert result.status == ConsentStatus.INCOMPLETE


# ---------------------------------------------------------------------------
# ConsentStatus enum
# ---------------------------------------------------------------------------

class TestConsentStatus:
    def test_all_values(self):
        assert ConsentStatus.VALID.value == "valid"
        assert ConsentStatus.EXPIRED.value == "expired"
        assert ConsentStatus.REVOKED.value == "revoked"
        assert ConsentStatus.INCOMPLETE.value == "incomplete"


# ---------------------------------------------------------------------------
# DisclosurePermissibility enum
# ---------------------------------------------------------------------------

class TestDisclosurePermissibility:
    def test_all_values(self):
        assert DisclosurePermissibility.PERMITTED_CONSENT.value == "permitted_consent"
        assert DisclosurePermissibility.PERMITTED_EMERGENCY.value == "permitted_emergency"
        assert DisclosurePermissibility.PERMITTED_COURT_ORDER.value == "permitted_court_order"
        assert DisclosurePermissibility.PERMITTED_RESEARCH_IRB.value == "permitted_research_irb"
        assert DisclosurePermissibility.PERMITTED_AUDIT_EVAL.value == "permitted_audit_eval"
        assert DisclosurePermissibility.PROHIBITED.value == "prohibited"


# ---------------------------------------------------------------------------
# ConsentElement enum
# ---------------------------------------------------------------------------

class TestConsentElement:
    def test_all_values(self):
        assert ConsentElement.PATIENT_NAME.value == "patient_name"
        assert ConsentElement.DATE_OF_BIRTH.value == "date_of_birth"
        assert ConsentElement.CONSENT_DATE.value == "consent_date"
        assert ConsentElement.PURPOSE.value == "purpose"
        assert ConsentElement.RESTRICTION.value == "restriction"
        assert ConsentElement.DURATION.value == "duration"
        assert ConsentElement.PATIENT_SIGNATURE.value == "patient_signature"
        assert ConsentElement.WITNESS_SIGNATURE.value == "witness_signature"
        assert ConsentElement.ORGANIZATION_NAME.value == "organization_name"
        assert ConsentElement.DESCRIBED_PURPOSE.value == "described_purpose"


# ---------------------------------------------------------------------------
# SUDPatientConsent — frozen dataclass field coverage
# ---------------------------------------------------------------------------

class TestSUDPatientConsent:
    def test_all_fields(self):
        consent = SUDPatientConsent(
            consent_id="cid_test",
            patient_id_hash="hash_xyz",
            patient_name="John Doe",
            date_of_birth="1990-01-01",
            organization_name="Test Org",
            described_purpose="Treatment",
            purpose_limitation="Limit",
            restriction="Restrict",
            duration="until_revoked",
            patient_signature_date="2026-01-01",
            witness_name="Witness",
            consent_date="2026-01-01",
            created_at="2026-01-01T00:00:00Z",
            status=ConsentStatus.VALID,
        )
        assert consent.consent_id == "cid_test"
        assert consent.patient_id_hash == "hash_xyz"
        assert consent.patient_name == "John Doe"
        assert consent.organization_name == "Test Org"
        assert consent.status == ConsentStatus.VALID
        assert consent.witness_name == "Witness"

    def test_optional_witness_name_none(self):
        consent = SUDPatientConsent(
            consent_id="cid_test2",
            patient_id_hash="hash_xyz2",
            patient_name="Jane Doe",
            date_of_birth="1985-05-15",
            organization_name="Test Org",
            described_purpose="Treatment",
            purpose_limitation="Limit",
            restriction="Restrict",
            duration="until_revoked",
            patient_signature_date="2026-01-01",
            witness_name=None,
            consent_date="2026-01-01",
            created_at="2026-01-01T00:00:00Z",
            status=ConsentStatus.VALID,
        )
        assert consent.witness_name is None


# ---------------------------------------------------------------------------
# CFRPart2DisclosureRequest — frozen dataclass field coverage
# ---------------------------------------------------------------------------

class TestCFRPart2DisclosureRequest:
    def test_all_fields(self):
        req = CFRPart2DisclosureRequest(
            request_id="req_001",
            patient_id_hash="hash_patient",
            requesting_organization="Requesting Org",
            disclosure_basis="court_order",
            court_order_citation="42 CFR §2.64",
            research_irb_authorization=None,
            audit_evaluation_authority=None,
            purpose="Court proceeding",
            requested_at="2026-01-01T00:00:00Z",
            consent_id=None,
            trace_id="trace_abc",
        )
        assert req.request_id == "req_001"
        assert req.disclosure_basis == "court_order"
        assert req.court_order_citation == "42 CFR §2.64"
        assert req.consent_id is None

    def test_consent_basis_with_consent_id(self):
        req = CFRPart2DisclosureRequest(
            request_id="req_002",
            patient_id_hash="hash_patient",
            requesting_organization="Requesting Org",
            disclosure_basis="consent",
            court_order_citation=None,
            research_irb_authorization=None,
            audit_evaluation_authority=None,
            purpose="Care coordination",
            requested_at="2026-01-01T00:00:00Z",
            consent_id="cid_consent_123",
            trace_id="trace_def",
        )
        assert req.disclosure_basis == "consent"
        assert req.consent_id == "cid_consent_123"


# ---------------------------------------------------------------------------
# DisclosurePermissibilityResult — field coverage
# ---------------------------------------------------------------------------

class TestDisclosurePermissibilityResult:
    def test_all_fields(self):
        result = DisclosurePermissibilityResult(
            request_id="req_001",
            permissibility=DisclosurePermissibility.PERMITTED_CONSENT,
            citation="45 CFR §2.12(a)",
            notice_generated=True,
            notice_id="notice_xyz",
            summary="Permitted",
        )
        assert result.notice_generated is True
        assert result.notice_id == "notice_xyz"
        assert result.permissibility == DisclosurePermissibility.PERMITTED_CONSENT

    def test_prohibited_no_notice(self):
        result = DisclosurePermissibilityResult(
            request_id="req_002",
            permissibility=DisclosurePermissibility.PROHIBITED,
            citation="45 CFR §2.11",
            notice_generated=False,
            notice_id=None,
            summary="Prohibited",
        )
        assert result.notice_generated is False
        assert result.notice_id is None


# ---------------------------------------------------------------------------
# CFRPart2ReadinessReport — field coverage
# ---------------------------------------------------------------------------

class TestCFRPart2ReadinessReport:
    def test_all_fields(self):
        report = CFRPart2ReadinessReport(
            evaluated_at="2026-01-01T00:00:00Z",
            active_consent_count=3,
            prohibition_active=False,
            is_ready=True,
            summary="Ready",
        )
        assert report.active_consent_count == 3
        assert report.prohibition_active is False
        assert report.is_ready is True


# ---------------------------------------------------------------------------
# CFRPart2ConsentStore
# ---------------------------------------------------------------------------

class TestCFRPart2ConsentStore:
    def test_save_and_get_consent(self, store):
        consent = build_valid_consent(consent_id="cid_store_001")
        store.save_consent(consent)
        retrieved = store.get_consent("cid_store_001")
        assert retrieved == consent

    def test_get_consent_not_found(self, store):
        with pytest.raises(ConsentNotFoundError) as exc_info:
            store.get_consent("nonexistent")
        assert exc_info.value.consent_id == "nonexistent"

    def test_get_consents_by_patient(self, store):
        p_hash = "hash_patient_xyz"
        c1 = build_valid_consent(consent_id="cid_p1", patient_id_hash=p_hash)
        c2 = build_valid_consent(consent_id="cid_p2", patient_id_hash=p_hash)
        other = build_valid_consent(consent_id="cid_other", patient_id_hash="hash_other")
        store.save_consent(c1)
        store.save_consent(c2)
        store.save_consent(other)

        results = store.get_consents_by_patient(p_hash)
        assert len(results) == 2
        assert {r.consent_id for r in results} == {"cid_p1", "cid_p2"}

    def test_list_active_consents(self, store):
        valid = build_valid_consent(consent_id="cid_valid", status=ConsentStatus.VALID)
        expired = build_valid_consent(consent_id="cid_expired", status=ConsentStatus.EXPIRED)
        revoked = build_valid_consent(consent_id="cid_revoked", status=ConsentStatus.REVOKED)
        store.save_consent(valid)
        store.save_consent(expired)
        store.save_consent(revoked)

        active = store.list_active_consents()
        assert len(active) == 1
        assert active[0].consent_id == "cid_valid"

    def test_save_and_get_disclosure_request(self, store):
        req = build_disclosure_request(request_id="req_store_001")
        store.save_disclosure_request(req)
        retrieved = store.get_disclosure_request("req_store_001")
        assert retrieved == req

    def test_get_disclosure_request_not_found(self, store):
        with pytest.raises(DisclosureRequestNotFoundError) as exc_info:
            store.get_disclosure_request("nonexistent")
        assert exc_info.value.request_id == "nonexistent"

    def test_list_disclosure_requests(self, store):
        r1 = build_disclosure_request(request_id="req_list_1")
        r2 = build_disclosure_request(request_id="req_list_2")
        store.save_disclosure_request(r1)
        store.save_disclosure_request(r2)
        all_requests = store.list_disclosure_requests()
        assert len(all_requests) == 2


# ---------------------------------------------------------------------------
# CFRPart2ConsentEngine — validate_consent
# ---------------------------------------------------------------------------

class TestEngineValidateConsent:
    def test_valid_consent_all_elements_present(self, engine):
        consent = build_valid_consent(consent_id="cid_valid_001")
        result = engine.validate_consent(consent)
        assert result.is_valid is True
        assert result.status == ConsentStatus.VALID
        assert result.all_elements_present is True
        assert len(result.element_results) == len(ConsentElement)

    def test_valid_consent_summary(self, engine):
        consent = build_valid_consent(consent_id="cid_valid_002")
        result = engine.validate_consent(consent)
        assert "VALID" in result.summary

    def test_incomplete_consent_missing_elements(self, engine):
        # Build consent with empty restriction (one element missing)
        consent = build_valid_consent(consent_id="cid_incomplete_001", restriction="")
        result = engine.validate_consent(consent)
        assert result.is_valid is False
        assert result.status == ConsentStatus.INCOMPLETE
        assert result.all_elements_present is False

    def test_expired_consent_status(self, engine):
        consent = build_valid_consent(
            consent_id="cid_expired_001",
            status=ConsentStatus.EXPIRED,
            duration=make_past_date(),
        )
        result = engine.validate_consent(consent)
        assert result.status == ConsentStatus.EXPIRED
        assert result.is_valid is False

    def test_revoked_consent_status(self, engine):
        consent = build_valid_consent(
            consent_id="cid_revoked_001",
            status=ConsentStatus.REVOKED,
        )
        result = engine.validate_consent(consent)
        assert result.status == ConsentStatus.REVOKED
        assert result.is_valid is False

    def test_missing_witness_is_not_incomplete(self, engine):
        # witness_name is Optional, so present should be True when it's None
        consent = build_valid_consent(consent_id="cid_nowitness_001", witness_name=None)
        result = engine.validate_consent(consent)
        # Optional fields pass present check via the field_map
        assert result.all_elements_present is True

    def test_element_results_one_per_element(self, engine):
        consent = build_valid_consent(consent_id="cid_elements_001")
        result = engine.validate_consent(consent)
        element_values = {er.element for er in result.element_results}
        assert element_values == set(ConsentElement)


# ---------------------------------------------------------------------------
# CFRPart2ConsentEngine — assess_disclosure_permissibility
# ---------------------------------------------------------------------------

class TestEngineAssessDisclosurePermissibility:
    def test_permitted_consent_with_valid_consent(self, engine, store):
        consent = build_valid_consent(consent_id="cid_permit_001")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_permit_001",
            disclosure_basis="consent",
            consent_id="cid_permit_001",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PERMITTED_CONSENT
        assert result.citation == "45 CFR §2.12(a)"
        assert result.notice_generated is True
        assert result.notice_id is not None

    def test_permitted_consent_notice_generated(self, engine, store):
        consent = build_valid_consent(consent_id="cid_permit_002")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_permit_002",
            disclosure_basis="consent",
            consent_id="cid_permit_002",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        # Verify notice was generated via notice_generator
        notice = engine._notice_generator.get_notice(result.notice_id)
        assert notice.patient_id_hash == consent.patient_id_hash

    def test_prohibited_consent_invalid(self, engine, store):
        # Consent with INCOMPLETE status (restriction empty to simulate missing element)
        consent = build_valid_consent(
            consent_id="cid_prohibit_001",
            status=ConsentStatus.INCOMPLETE,
            restriction="",
        )
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_prohibit_001",
            disclosure_basis="consent",
            consent_id="cid_prohibit_001",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED
        assert result.citation == "45 CFR §2.11"
        assert result.notice_generated is False
        assert result.notice_id is None

    def test_prohibited_no_valid_consent_on_record(self, engine, store):
        # No consent stored at all; pass an incomplete consent object
        # so validation fails and result is PROHIBITED
        incomplete_consent = build_valid_consent(
            consent_id="cid_orphan_001",
            status=ConsentStatus.INCOMPLETE,
            restriction="",  # empty makes all_elements_present=False
        )
        req = build_disclosure_request(
            request_id="req_orphan_001",
            disclosure_basis="consent",
            consent_id="cid_nonexistent",
        )
        result = engine.assess_disclosure_permissibility(req, incomplete_consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED

    def test_permitted_emergency(self, engine, store):
        consent = build_valid_consent(consent_id="cid_emerg_001")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_emerg_001",
            disclosure_basis="emergency",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PERMITTED_EMERGENCY
        assert result.citation == "45 CFR §2.12(c)"
        assert result.notice_generated is True

    def test_permitted_court_order_valid_citation(self, engine, store):
        consent = build_valid_consent(consent_id="cid_court_001")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_court_001",
            disclosure_basis="court_order",
            court_order_citation="42 CFR §2.64",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PERMITTED_COURT_ORDER
        assert "§2.64" in result.citation
        assert result.notice_generated is True

    def test_permitted_court_order_45_cfr_variant(self, engine, store):
        consent = build_valid_consent(consent_id="cid_court_002")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_court_002",
            disclosure_basis="court_order",
            court_order_citation="45 CFR §2.61",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PERMITTED_COURT_ORDER

    def test_prohibited_court_order_missing_citation(self, engine, store):
        consent = build_valid_consent(consent_id="cid_court_003")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_court_003",
            disclosure_basis="court_order",
            court_order_citation=None,
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED
        assert "citation" in result.summary.lower()

    def test_prohibited_court_order_invalid_citation_format(self, engine, store):
        consent = build_valid_consent(consent_id="cid_court_004")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_court_004",
            disclosure_basis="court_order",
            court_order_citation="Some random text",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED

    def test_prohibited_court_order_out_of_range(self, engine, store):
        consent = build_valid_consent(consent_id="cid_court_005")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_court_005",
            disclosure_basis="court_order",
            court_order_citation="42 CFR §2.68",  # 68 is outside 61-67
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED

    def test_permitted_research_irb_valid(self, engine, store):
        consent = build_valid_consent(consent_id="cid_research_001")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_research_001",
            disclosure_basis="research_irb",
            research_irb_authorization="IRB-2026-001",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PERMITTED_RESEARCH_IRB
        assert result.citation == "45 CFR §2.12(e)"
        assert result.notice_generated is True

    def test_prohibited_research_irb_missing_auth(self, engine, store):
        consent = build_valid_consent(consent_id="cid_research_002")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_research_002",
            disclosure_basis="research_irb",
            research_irb_authorization="",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED

    def test_permitted_audit_eval_valid(self, engine, store):
        consent = build_valid_consent(consent_id="cid_audit_001")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_audit_001",
            disclosure_basis="audit_eval",
            audit_evaluation_authority="HHS Office of Inspector General",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PERMITTED_AUDIT_EVAL
        assert result.citation == "45 CFR §2.12(f)"
        assert result.notice_generated is True

    def test_prohibited_audit_eval_missing_authority(self, engine, store):
        consent = build_valid_consent(consent_id="cid_audit_002")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_audit_002",
            disclosure_basis="audit_eval",
            audit_evaluation_authority=None,
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED

    def test_prohibited_unknown_basis(self, engine, store):
        consent = build_valid_consent(consent_id="cid_unknown_001")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_unknown_001",
            disclosure_basis="unknown_basis",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility == DisclosurePermissibility.PROHIBITED
        assert "unknown_basis" in result.summary


# ---------------------------------------------------------------------------
# CFRPart2ConsentEngine — check_prohibition_status
# ---------------------------------------------------------------------------

class TestEngineCheckProhibitionStatus:
    def test_no_prohibition_with_valid_consent(self, engine, store):
        consent = build_valid_consent(consent_id="cid_noprop_001")
        store.save_consent(consent)
        assert engine.check_prohibition_status("hash_patient_abc123") is True

    def test_prohibition_active_no_consent(self, engine, store):
        # No consents at all
        assert engine.check_prohibition_status("hash_nonexistent") is False

    def test_prohibition_with_only_expired_consent(self, engine, store):
        expired = build_valid_consent(
            consent_id="cid_exp_001",
            patient_id_hash="hash_exp",
            status=ConsentStatus.EXPIRED,
        )
        store.save_consent(expired)
        assert engine.check_prohibition_status("hash_exp") is False


# ---------------------------------------------------------------------------
# CFRPart2ConsentEngine — record_consent
# ---------------------------------------------------------------------------

class TestEngineRecordConsent:
    def test_record_valid_consent(self, engine, store):
        consent = build_valid_consent(consent_id="cid_record_001")
        stored = engine.record_consent(consent)
        assert stored.consent_id == "cid_record_001"
        assert store.get_consent("cid_record_001") == consent

    def test_record_invalid_consent_raises(self, engine, store):
        incomplete = build_valid_consent(
            consent_id="cid_invalid_001",
            status=ConsentStatus.INCOMPLETE,
            restriction="",
        )
        with pytest.raises(ValueError) as exc_info:
            engine.record_consent(incomplete)
        assert "INCOMPLETE" in str(exc_info.value)

    def test_record_expired_consent_raises(self, engine, store):
        expired = build_valid_consent(
            consent_id="cid_expired_rec_001",
            status=ConsentStatus.EXPIRED,
        )
        with pytest.raises(ValueError):
            engine.record_consent(expired)


# ---------------------------------------------------------------------------
# CFRPart2ConsentEngine — record_disclosure_request
# ---------------------------------------------------------------------------

class TestEngineRecordDisclosureRequest:
    def test_record_request(self, engine, store):
        req = build_disclosure_request(request_id="req_record_001")
        stored = engine.record_disclosure_request(req)
        assert stored.request_id == "req_record_001"
        assert store.get_disclosure_request("req_record_001") == req


# ---------------------------------------------------------------------------
# CFRPart2ConsentEngine — cfr_part2_readiness_report
# ---------------------------------------------------------------------------

class TestEngineReadinessReport:
    def test_readiness_no_consents(self, engine, store):
        report = engine.cfr_part2_readiness_report()
        assert report.active_consent_count == 0
        assert report.prohibition_active is True
        assert report.is_ready is True
        assert "no active consents" in report.summary.lower()

    def test_readiness_with_active_consents(self, engine, store):
        c1 = build_valid_consent(consent_id="cid_ready_001")
        c2 = build_valid_consent(consent_id="cid_ready_002")
        engine.record_consent(c1)
        engine.record_consent(c2)
        report = engine.cfr_part2_readiness_report()
        assert report.active_consent_count == 2
        assert report.prohibition_active is False
        assert report.is_ready is True
        assert "Active valid consents: 2" in report.summary


# ---------------------------------------------------------------------------
# _is_valid_court_order_citation — all §2.61–2.67 range
# ---------------------------------------------------------------------------

class TestCourtOrderCitationValidation:
    @pytest.mark.parametrize(
        "citation",
        [
            "42 CFR §2.61",
            "42 CFR §2.62",
            "42 CFR §2.63",
            "42 CFR §2.64",
            "42 CFR §2.65",
            "42 CFR §2.66",
            "42 CFR §2.67",
            "45 CFR §2.61",
            "45 CFR §2.67",
        ],
    )
    def test_valid_citations(self, engine, citation):
        assert engine._is_valid_court_order_citation(citation) is True

    @pytest.mark.parametrize(
        "citation",
        [
            "42 CFR §2.60",  # out of range
            "42 CFR §2.68",  # out of range
            "42 CFR §2.01",  # wrong section
            "Some random text",
            "",
            "§2.61",
            "CFR §2.64",
        ],
    )
    def test_invalid_citations(self, engine, citation):
        assert engine._is_valid_court_order_citation(citation) is False


# ---------------------------------------------------------------------------
# Integration: notice generator called for PERMITTED_*
# ---------------------------------------------------------------------------

class TestNoticeGeneratorIntegration:
    @pytest.mark.parametrize(
        "basis,extra",
        [
            ("consent", {}),
            ("emergency", {}),
            ("court_order", {"court_order_citation": "42 CFR §2.64"}),
            ("research_irb", {"research_irb_authorization": "IRB-001"}),
            ("audit_eval", {"audit_evaluation_authority": "HHS OIG"}),
        ],
    )
    def test_notice_generated_for_all_permitted_bases(
        self, engine, store, basis, extra
    ):
        consent = build_valid_consent(consent_id=f"cid_notice_{basis}")
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id=f"req_notice_{basis}",
            disclosure_basis=basis,
            consent_id="cid_notice_consent" if basis == "consent" else None,
            **extra,
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.permissibility != DisclosurePermissibility.PROHIBITED
        assert result.notice_generated is True
        assert result.notice_id is not None
        # Verify notice actually stored
        notice = engine._notice_generator.get_notice(result.notice_id)
        assert notice.patient_id_hash == req.patient_id_hash

    def test_prohibited_no_notice(self, engine, store):
        consent = build_valid_consent(
            consent_id="cid_noprohibit",
            status=ConsentStatus.INCOMPLETE,
            restriction="",
        )
        store.save_consent(consent)
        req = build_disclosure_request(
            request_id="req_noprohibit",
            disclosure_basis="consent",
            consent_id="cid_noprohibit",
        )
        result = engine.assess_disclosure_permissibility(req, consent)
        assert result.notice_generated is False
        assert result.notice_id is None


# ---------------------------------------------------------------------------
# WQ-UNI-092 coverage: CFRPart2NoticeGenerator direct exercise
# test_cfr_part2_consent.py exercises consent logic but the generator
# public API is exercised only via assess_disclosure_permissibility().
# These tests directly cover the generator's validate/store/raise paths.
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.cfr_part2_redisclosure import (
    CFRPart2NoticeGenerator,
    CFRPart2Notice,
    RedisclosureNoticeType,
    NoticeNotFoundError,
    NoticeAlreadyDeliveredError,
)


class TestCFRPart2NoticeGeneratorValidatePaths:
    """Cover generate_notice whitespace validation branches (lines 226, 228, 230)."""

    def test_whitespace_recipient_name_raises(self):
        gen = CFRPart2NoticeGenerator()
        with pytest.raises(ValueError, match="recipient_name"):
            gen.generate_notice(
                recipient_name="   ",
                recipient_org="Clinic",
                patient_id_hash="hash123",
                notice_type=RedisclosureNoticeType.WRITTEN,
            )

    def test_whitespace_recipient_org_raises(self):
        gen = CFRPart2NoticeGenerator()
        with pytest.raises(ValueError, match="recipient_org"):
            gen.generate_notice(
                recipient_name="Dr. Smith",
                recipient_org="  ",
                patient_id_hash="hash123",
                notice_type=RedisclosureNoticeType.WRITTEN,
            )

    def test_whitespace_patient_id_hash_raises(self):
        gen = CFRPart2NoticeGenerator()
        with pytest.raises(ValueError, match="patient_id_hash"):
            gen.generate_notice(
                recipient_name="Dr. Smith",
                recipient_org="Clinic",
                patient_id_hash="  ",
                notice_type=RedisclosureNoticeType.WRITTEN,
            )


class TestCFRPart2NoticeToDict:
    """Cover CFRPart2Notice.to_dict() (line 150)."""

    def test_to_dict_all_fields(self):
        gen = CFRPart2NoticeGenerator()
        notice = gen.generate_notice(
            recipient_name="Dr. Jane Smith",
            recipient_org="Metro Health Clinic",
            patient_id_hash="abc123hashed",
            notice_type=RedisclosureNoticeType.ELECTRONIC,
            disclosure_date="2026-04-14T00:00:00+00:00",
        )
        d = notice.to_dict()
        assert d["recipient_name"] == "Dr. Jane Smith"
        assert d["recipient_org"] == "Metro Health Clinic"
        assert d["patient_id_hash"] == "abc123hashed"
        assert d["notice_type"] == "electronic"
        assert d["disclosure_date"] == "2026-04-14T00:00:00+00:00"
        assert d["notice_id"] == notice.notice_id
        assert d["notice_text"] is not None
        assert d["delivered_at"] is None


class TestCFRPart2NoticeGeneratorMarkDeliveredInternal:
    """Cover mark_delivered internal lock block (lines 269-288)."""

    def test_mark_delivered_sets_delivered_at(self):
        gen = CFRPart2NoticeGenerator()
        notice = gen.generate_notice(
            recipient_name="Dr. Smith",
            recipient_org="Clinic",
            patient_id_hash="hash",
            notice_type=RedisclosureNoticeType.WRITTEN,
        )
        delivered = gen.mark_delivered(notice.notice_id)
        assert delivered.delivered_at is not None
        assert delivered.notice_id == notice.notice_id

    def test_mark_delivered_unknown_id_raises(self):
        """Line 272: mark_delivered raises NoticeNotFoundError for unknown notice_id."""
        gen = CFRPart2NoticeGenerator()
        with pytest.raises(NoticeNotFoundError) as exc:
            gen.mark_delivered("nonexistent-notice-id")
        assert exc.value.notice_id == "nonexistent-notice-id"

    def test_mark_delivered_idempotent_raises(self):
        """Second call raises NoticeAlreadyDeliveredError."""
        gen = CFRPart2NoticeGenerator()
        notice = gen.generate_notice(
            recipient_name="Dr. Smith",
            recipient_org="Clinic",
            patient_id_hash="hash",
            notice_type=RedisclosureNoticeType.WRITTEN,
        )
        gen.mark_delivered(notice.notice_id)
        with pytest.raises(NoticeAlreadyDeliveredError) as exc:
            gen.mark_delivered(notice.notice_id)
        assert exc.value.notice_id == notice.notice_id


class TestCFRPart2NoticeGeneratorGetNotice:
    """Cover get_notice raise path (line 306)."""

    def test_get_notice_unknown_raises(self):
        gen = CFRPart2NoticeGenerator()
        with pytest.raises(NoticeNotFoundError) as exc:
            gen.get_notice("this-id-does-not-exist")
        assert exc.value.notice_id == "this-id-does-not-exist"

    def test_get_notice_returns_stored_notice(self):
        gen = CFRPart2NoticeGenerator()
        notice = gen.generate_notice(
            recipient_name="Dr. Smith",
            recipient_org="Clinic",
            patient_id_hash="hash",
            notice_type=RedisclosureNoticeType.WRITTEN,
        )
        retrieved = gen.get_notice(notice.notice_id)
        assert retrieved == notice