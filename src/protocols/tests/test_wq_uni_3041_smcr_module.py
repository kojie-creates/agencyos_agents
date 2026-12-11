"""
WQ-UNI-3041 — UK SMCR Senior Manager Designation Metadata Surface Tests.

Covers:
  1. SMF function code validation (valid + invalid codes)
  2. SMF designation registration
  3. SMF designation amendment
  4. SMF designation cessation
  5. Temporal filtering (active vs historical designations)
  6. Query surface integration
  7. Witness event emission
  8. Org isolation via designated_by_org_id
  9. Prescribed responsibility mapping CRUD
 10. Schema validation (frozen dataclass, invariants)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.uk.smcr_module import (
    SMCRComplianceError,
    SMCRDesignationInvalid,
    SMCRDesignationDateError,
    SMCRDesignationMissing,
    register_smf_designation,
    amend_smf_designation,
    cease_smf_designation,
    get_smf_designation,
    get_active_designations,
    get_designations_for_system,
    query_smcr_surface,
    get_valid_smf_codes,
    add_prescribed_responsibility_mapping,
    get_prescribed_responsibilities,
    _clear_store,
    _VALID_SMF_CODES,
)
from src.protocols.runtime.compliance.uk.schema import (
    SMFDesignationRecord,
    SMFDesignationAmendmentRecord,
    PrescribedResponsibilityMapping,
    SMCRQueryResult,
    UKRegulatoryFramework,
    UK_REGULATORY_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_store():
    """Clear the in-memory store before each test."""
    _clear_store()
    yield
    _clear_store()


@pytest.fixture
def sample_designation_kwargs() -> dict:
    return {
        "system_id": "sys-001",
        "smf_holder_name": "Alice Smith",
        "fca_frn": "FRN123456",
        "smf_function_code": "SMF24",
        "prescribed_responsibility": "Overall responsibility for operations",
        "effective_from": "2026-01-01T00:00:00+00:00",
        "designated_by_org_id": "org-alpha",
    }


# ---------------------------------------------------------------------------
# SMF Function Code Validation
# ---------------------------------------------------------------------------


class TestValidSMFCodes:
    def test_get_valid_smf_codes_returns_frozenset(self):
        codes = get_valid_smf_codes()
        assert isinstance(codes, frozenset)

    def test_all_expected_codes_present(self):
        codes = get_valid_smf_codes()
        expected = {
            "SMF1", "SMF2", "SMF3", "SMF4", "SMF5", "SMF6", "SMF7", "SMF8",
            "SMF9", "SMF10", "SMF11", "SMF12", "SMF13", "SMF14", "SMF15",
            "SMF16", "SMF17", "SMF18",
            "SMF24",
            "SMF7a", "SMF21",
        }
        assert codes == expected

    def test_count(self):
        assert len(_VALID_SMF_CODES) == 21


# ---------------------------------------------------------------------------
# SMF Designation Registration
# ---------------------------------------------------------------------------


class TestRegisterSMFDesignation:
    def test_register_basic(self, sample_designation_kwargs):
        record = register_smf_designation(**sample_designation_kwargs)
        assert isinstance(record, SMFDesignationRecord)
        assert record.system_id == "sys-001"
        assert record.smf_holder_name == "Alice Smith"
        assert record.designation_status == "active"
        assert record.effective_to is None
        assert record.last_amended_at is None
        assert record.designation_id.startswith("smf_des_")

    def test_register_with_effective_to(self, sample_designation_kwargs):
        kwargs = dict(sample_designation_kwargs)
        kwargs["effective_to"] = "2026-12-31T00:00:00+00:00"
        record = register_smf_designation(**kwargs)
        assert record.effective_to == "2026-12-31T00:00:00+00:00"
        assert record.designation_status == "active"

    def test_register_invalid_smf_code(self, sample_designation_kwargs):
        kwargs = dict(sample_designation_kwargs)
        kwargs["smf_function_code"] = "SMF99"
        with pytest.raises(SMCRDesignationInvalid):
            register_smf_designation(**kwargs)

    def test_register_date_range_invalid(self, sample_designation_kwargs):
        kwargs = dict(sample_designation_kwargs)
        kwargs["effective_from"] = "2026-06-01T00:00:00+00:00"
        kwargs["effective_to"] = "2026-01-01T00:00:00+00:00"
        with pytest.raises(SMCRDesignationDateError):
            register_smf_designation(**kwargs)

    def test_register_sor_reference(self, sample_designation_kwargs):
        kwargs = dict(sample_designation_kwargs)
        kwargs["sor_reference"] = "SOR-2026-001"
        record = register_smf_designation(**kwargs)
        assert record.sor_reference == "SOR-2026-001"

    def test_register_multiple_designations(self, sample_designation_kwargs):
        record1 = register_smf_designation(**sample_designation_kwargs)
        kwargs2 = dict(sample_designation_kwargs)
        kwargs2["smf_function_code"] = "SMF16"
        kwargs2["smf_holder_name"] = "Bob Jones"
        kwargs2["prescribed_responsibility"] = "MLRO responsibilities"
        record2 = register_smf_designation(**kwargs2)
        assert record1.designation_id != record2.designation_id
        designations = get_designations_for_system("sys-001")
        assert len(designations) == 2


# ---------------------------------------------------------------------------
# SMF Designation Amendment
# ---------------------------------------------------------------------------


class TestAmendSMFDesignation:
    def test_amend_basic(self, sample_designation_kwargs):
        record = register_smf_designation(**sample_designation_kwargs)
        amendment = amend_smf_designation(
            designation_id=record.designation_id,
            previous_value="Alice Smith",
            new_value="Alice Smith (updated)",
            amended_by_org_id="org-alpha",
        )
        assert isinstance(amendment, SMFDesignationAmendmentRecord)
        assert amendment.designation_id == record.designation_id
        assert amendment.previous_value == "Alice Smith"
        assert amendment.new_value == "Alice Smith (updated)"
        assert amendment.amendment_id.startswith("smf_amd_")

    def test_amend_with_witness_backfill(self, sample_designation_kwargs):
        record = register_smf_designation(**sample_designation_kwargs)
        amendment = amend_smf_designation(
            designation_id=record.designation_id,
            previous_value="PR1",
            new_value="PR2",
            amended_by_org_id="org-alpha",
            trace_id="trace-001",
            turn_number=1,
            sequence=1,
            region="UK",
            jurisdiction="UK",
        )
        # witness_event_id should be populated if event log was available
        assert amendment is not None


# ---------------------------------------------------------------------------
# SMF Designation Cessation
# ---------------------------------------------------------------------------


class TestCeaseSMFDesignation:
    def test_cease_active_designation(self, sample_designation_kwargs):
        record = register_smf_designation(**sample_designation_kwargs)
        result = cease_smf_designation(
            designation_id=record.designation_id,
            effective_to="2026-06-01T00:00:00+00:00",
            ceased_by_org_id="org-alpha",
        )
        assert result is True

        # Verify the designation is now ceased
        ceased = get_smf_designation(record.designation_id)
        assert ceased is not None
        assert ceased.designation_status == "ceased"
        assert ceased.effective_to == "2026-06-01T00:00:00+00:00"

    def test_cease_nonexistent_designation(self):
        result = cease_smf_designation(
            designation_id="nonexistent",
            effective_to="2026-06-01T00:00:00+00:00",
        )
        assert result is False

    def test_cease_already_ceased(self, sample_designation_kwargs):
        record = register_smf_designation(**sample_designation_kwargs)
        cease_smf_designation(
            designation_id=record.designation_id,
            effective_to="2026-06-01T00:00:00+00:00",
        )
        # Ceasing again should return False (already ceased)
        result = cease_smf_designation(
            designation_id=record.designation_id,
            effective_to="2026-07-01T00:00:00+00:00",
        )
        assert result is False


# ---------------------------------------------------------------------------
# Temporal Filtering (Active vs Historical)
# ---------------------------------------------------------------------------


class TestTemporalFiltering:
    def test_active_designations_empty_when_none(self):
        active = get_active_designations("sys-none")
        assert active == ()

    def test_active_designations_returns_only_active(self, sample_designation_kwargs):
        reg1 = register_smf_designation(**sample_designation_kwargs)
        kwargs2 = dict(sample_designation_kwargs)
        kwargs2["smf_function_code"] = "SMF16"
        kwargs2["smf_holder_name"] = "Bob Jones"
        reg2 = register_smf_designation(**kwargs2)

        # Cease the first one
        cease_smf_designation(
            designation_id=reg1.designation_id,
            effective_to="2026-03-01T00:00:00+00:00",
        )

        active = get_active_designations("sys-001")
        assert len(active) == 1
        assert active[0].designation_id == reg2.designation_id
        assert active[0].designation_status == "active"

    def test_all_designations_includes_ceased(self, sample_designation_kwargs):
        reg1 = register_smf_designation(**sample_designation_kwargs)
        kwargs2 = dict(sample_designation_kwargs)
        kwargs2["smf_function_code"] = "SMF16"
        reg2 = register_smf_designation(**kwargs2)

        cease_smf_designation(
            designation_id=reg1.designation_id,
            effective_to="2026-03-01T00:00:00+00:00",
        )

        all_desigs = get_designations_for_system("sys-001")
        assert len(all_desigs) == 2


# ---------------------------------------------------------------------------
# Query Surface
# ---------------------------------------------------------------------------


class TestQuerySMCRSurface:
    def test_query_empty_system(self):
        result = query_smcr_surface("sys-empty")
        assert isinstance(result, SMCRQueryResult)
        assert result.system_id == "sys-empty"
        assert result.designations == ()
        assert result.active_designations == ()
        assert result.mapped_responsibilities == ()

    def test_query_with_designations(self, sample_designation_kwargs):
        register_smf_designation(**sample_designation_kwargs)
        result = query_smcr_surface("sys-001")
        assert len(result.designations) == 1
        assert len(result.active_designations) == 1

    def test_query_with_responsibilities(self, sample_designation_kwargs):
        register_smf_designation(**sample_designation_kwargs)
        pr = add_prescribed_responsibility_mapping(
            pr_code="PR1",
            description="Overall responsibility for operations",
            governed_system_ref="sys-001",
            smf_function_code="SMF24",
        )
        result = query_smcr_surface(
            "sys-001",
            mapped_responsibilities=(pr,),
        )
        assert len(result.mapped_responsibilities) == 1
        assert result.mapped_responsibilities[0].pr_code == "PR1"


# ---------------------------------------------------------------------------
# Org Isolation
# ---------------------------------------------------------------------------


class TestOrgIsolation:
    def test_designation_carries_org_id(self, sample_designation_kwargs):
        kwargs = dict(sample_designation_kwargs)
        kwargs["designated_by_org_id"] = "org-alpha"
        record = register_smf_designation(**kwargs)
        assert record.designated_by_org_id == "org-alpha"

    def test_multiple_orgs_independent(self, sample_designation_kwargs):
        kwargs_a = dict(sample_designation_kwargs)
        kwargs_a["designated_by_org_id"] = "org-alpha"
        kwargs_a["system_id"] = "sys-alpha"
        register_smf_designation(**kwargs_a)

        kwargs_b = dict(sample_designation_kwargs)
        kwargs_b["designated_by_org_id"] = "org-beta"
        kwargs_b["system_id"] = "sys-beta"
        register_smf_designation(**kwargs_b)

        # Querying one system should not return the other's data
        alpha_desigs = get_designations_for_system("sys-alpha")
        beta_desigs = get_designations_for_system("sys-beta")
        assert len(alpha_desigs) == 1
        assert len(beta_desigs) == 1
        assert alpha_desigs[0].designated_by_org_id == "org-alpha"
        assert beta_desigs[0].designated_by_org_id == "org-beta"


# ---------------------------------------------------------------------------
# Prescribed Responsibility Mapping
# ---------------------------------------------------------------------------


class TestPrescribedResponsibilityMapping:
    def test_add_and_query(self):
        mapping = add_prescribed_responsibility_mapping(
            pr_code="PR1",
            description="Overall responsibility for operations",
            governed_system_ref="sys-001",
            smf_function_code="SMF24",
        )
        assert isinstance(mapping, PrescribedResponsibilityMapping)
        assert mapping.pr_code == "PR1"

        mappings = get_prescribed_responsibilities("sys-001")
        assert len(mappings) == 1
        assert mappings[0].description == "Overall responsibility for operations"

    def test_query_empty(self):
        mappings = get_prescribed_responsibilities("sys-none")
        assert mappings == ()

    def test_multiple_mappings(self):
        add_prescribed_responsibility_mapping("PR1", "Operations", "sys-001", "SMF24")
        add_prescribed_responsibility_mapping("PR2", "Risk management", "sys-001", "SMF6")
        mappings = get_prescribed_responsibilities("sys-001")
        assert len(mappings) == 2


# ---------------------------------------------------------------------------
# Schema Invariants
# ---------------------------------------------------------------------------


class TestSchemaInvariants:
    def test_smf_designation_frozen(self):
        record = SMFDesignationRecord(
            designation_id="d1",
            system_id="s1",
            smf_holder_name="Alice",
            fca_frn="FRN123",
            smf_function_code="SMF1",
            prescribed_responsibility="PR1",
            effective_from="2026-01-01T00:00:00+00:00",
            effective_to=None,
            sor_reference=None,
            designation_status="active",
            designated_by_org_id="org1",
            designated_at="2026-01-01T00:00:00+00:00",
            last_amended_at=None,
        )
        with pytest.raises((AttributeError, TypeError)):
            record.designation_status = "ceased"

    def test_invalid_designation_status(self):
        with pytest.raises(ValueError, match="designation_status"):
            SMFDesignationRecord(
                designation_id="d1",
                system_id="s1",
                smf_holder_name="Alice",
                fca_frn="FRN123",
                smf_function_code="SMF1",
                prescribed_responsibility="PR1",
                effective_from="2026-01-01T00:00:00+00:00",
                effective_to=None,
                sor_reference=None,
                designation_status="invalid_status",
                designated_by_org_id="org1",
                designated_at="2026-01-01T00:00:00+00:00",
                last_amended_at=None,
            )

    def test_designation_date_validation(self):
        with pytest.raises(ValueError, match="effective_to"):
            SMFDesignationRecord(
                designation_id="d1",
                system_id="s1",
                smf_holder_name="Alice",
                fca_frn="FRN123",
                smf_function_code="SMF1",
                prescribed_responsibility="PR1",
                effective_from="2026-06-01T00:00:00+00:00",
                effective_to="2026-01-01T00:00:00+00:00",
                sor_reference=None,
                designation_status="active",
                designated_by_org_id="org1",
                designated_at="2026-01-01T00:00:00+00:00",
                last_amended_at=None,
            )

    def test_amendment_frozen(self):
        record = SMFDesignationAmendmentRecord(
            amendment_id="a1",
            designation_id="d1",
            previous_value="old",
            new_value="new",
            amended_by_org_id="org1",
            amended_at="2026-01-01T00:00:00+00:00",
            witness_event_id=None,
        )
        with pytest.raises((AttributeError, TypeError)):
            record.amendment_id = "changed"

    def test_prescribed_responsibility_frozen(self):
        record = PrescribedResponsibilityMapping(
            pr_code="PR1",
            description="Test",
            governed_system_ref="sys-001",
            smf_function_code="SMF1",
        )
        with pytest.raises((AttributeError, TypeError)):
            record.pr_code = "PR2"

    def test_smcr_query_result_frozen(self):
        result = SMCRQueryResult(
            system_id="s1",
            designations=(),
            active_designations=(),
            mapped_responsibilities=(),
            queried_at="2026-01-01T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            result.system_id = "changed"


# ---------------------------------------------------------------------------
# Witness Event Emission (smoke)
# ---------------------------------------------------------------------------


class TestWitnessEmission:
    @pytest.fixture(autouse=True)
    def _setup_event_log(self, request):
        """Create a temporary event log path for tests that need it."""
        import os
        from pathlib import Path

        # Save original env var if set
        original_root = os.environ.get("INNERLIGHT_ROOT", "")
        tmp_root = "/tmp/test_smcr_witness"
        os.environ["INNERLIGHT_ROOT"] = tmp_root
        Path(tmp_root).mkdir(parents=True, exist_ok=True)

        def cleanup():
            import shutil
            os.environ.pop("INNERLIGHT_ROOT", None)
            if original_root:
                os.environ["INNERLIGHT_ROOT"] = original_root
            if Path(tmp_root).exists():
                shutil.rmtree(tmp_root)

        request.addfinalizer(cleanup)

    def test_designated_event_emission(self, sample_designation_kwargs):
        """register_smf_designation should emit a uk_smcr_smf_designated event.
        The event log path is set up so _get_event_log() returns a valid log.
        """
        kwargs = dict(sample_designation_kwargs)
        kwargs["trace_id"] = "wq-uni-3041-test"
        kwargs["turn_number"] = 1
        kwargs["sequence"] = 1
        kwargs["region"] = "UK"
        kwargs["jurisdiction"] = "UK"
        record = register_smf_designation(**kwargs)
        assert record.designation_id is not None

    def test_amended_event_emission(self, sample_designation_kwargs):
        kwargs = dict(sample_designation_kwargs)
        kwargs["trace_id"] = "wq-uni-3041-test"
        kwargs["turn_number"] = 1
        kwargs["sequence"] = 1
        kwargs["region"] = "UK"
        kwargs["jurisdiction"] = "UK"
        record = register_smf_designation(**kwargs)
        amendment = amend_smf_designation(
            designation_id=record.designation_id,
            previous_value="Alice Smith",
            new_value="Alice Smith (updated)",
            amended_by_org_id="org-alpha",
            trace_id="wq-uni-3041-test",
            turn_number=1,
            sequence=2,
            region="UK",
            jurisdiction="UK",
        )
        assert amendment is not None

    def test_ceased_event_emission(self, sample_designation_kwargs):
        kwargs = dict(sample_designation_kwargs)
        kwargs["trace_id"] = "wq-uni-3041-test"
        kwargs["turn_number"] = 1
        kwargs["sequence"] = 1
        kwargs["region"] = "UK"
        kwargs["jurisdiction"] = "UK"
        record = register_smf_designation(**kwargs)
        ceased = cease_smf_designation(
            designation_id=record.designation_id,
            effective_to="2026-06-01T00:00:00+00:00",
            ceased_by_org_id="org-alpha",
            trace_id="wq-uni-3041-test",
            turn_number=1,
            sequence=2,
            region="UK",
            jurisdiction="UK",
        )
        assert ceased is True


# ---------------------------------------------------------------------------
# Failure Types in UK_REGULATORY_FAILURE_TYPES
# ---------------------------------------------------------------------------


class TestFailureTypes:
    def test_smcr_failure_types_present(self):
        assert "UK_SMCR_DESIGNATION_MISSING" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_DESIGNATION_INVALID" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_DESIGNATION_DATE_ERROR" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_HANDOVER_GAP" in UK_REGULATORY_FAILURE_TYPES
        assert "UK_SMCR_PRESCRIBED_RESPONSIBILITY_GAP" in UK_REGULATORY_FAILURE_TYPES

    def test_smcr_failure_types_count(self):
        smcr_types = [t for t in UK_REGULATORY_FAILURE_TYPES if t.startswith("UK_SMCR")]
        assert len(smcr_types) == 5


# ---------------------------------------------------------------------------
# UKRegulatoryFramework enum
# ---------------------------------------------------------------------------


class TestUKRegulatoryFramework:
    def test_smcr_enum_present(self):
        assert hasattr(UKRegulatoryFramework, "UK_SMCR")
        assert UKRegulatoryFramework.UK_SMCR.value == "UK_SMCR"

    def test_smcr_is_distinct(self):
        assert UKRegulatoryFramework.UK_SMCR != UKRegulatoryFramework.FCA
        assert UKRegulatoryFramework.UK_SMCR != UKRegulatoryFramework.PRA
