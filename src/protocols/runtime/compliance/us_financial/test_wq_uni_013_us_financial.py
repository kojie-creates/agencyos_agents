# WQ-UNI-013
"""
WQ-UNI-013 — Tests for US Financial Compliance Mapping.

Covers:
  - Schema types: instantiation, frozen immutability, to_dict serialization.
  - Catalogue completeness: 3+ mappings per framework.
  - map_control(): happy path and missing-key error.
  - generate_report(): correct mappings included, overall_status derivation,
    ISO8601 generated_at, frozen result.
  - overall_status logic: all compliant, mix, non_compliant.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.us_financial.schema import (
    ControlStatus,
    FinancialComplianceReport,
    FinancialControlMapping,
    USFinancialFramework,
)
from src.protocols.runtime.compliance.us_financial.mapper import (
    USFinancialComplianceMapper,
    _derive_overall_status,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mapper() -> USFinancialComplianceMapper:
    return USFinancialComplianceMapper()


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------

class TestUSFinancialFramework:
    def test_all_values_present(self):
        values = {f.value for f in USFinancialFramework}
        assert values == {"CFPB", "FINRA", "SEC_REG_SCI", "SR_11_7"}

    def test_is_str_enum(self):
        assert isinstance(USFinancialFramework.CFPB, str)
        assert USFinancialFramework.CFPB == "CFPB"


class TestControlStatus:
    def test_all_values_present(self):
        values = {s.value for s in ControlStatus}
        assert values == {"compliant", "non_compliant", "partial"}

    def test_is_str_enum(self):
        assert isinstance(ControlStatus.compliant, str)


class TestFinancialControlMapping:
    def test_instantiation(self):
        m = FinancialControlMapping(
            control_id="test_control",
            framework=USFinancialFramework.CFPB,
            requirement_ref="12 CFR 1002",
            description="Test description.",
            status=ControlStatus.compliant,
        )
        assert m.control_id == "test_control"
        assert m.framework == USFinancialFramework.CFPB
        assert m.status == ControlStatus.compliant

    def test_frozen(self):
        m = FinancialControlMapping(
            control_id="test_control",
            framework=USFinancialFramework.FINRA,
            requirement_ref="FINRA Rule 4511",
            description="Test.",
            status=ControlStatus.partial,
        )
        with pytest.raises((AttributeError, TypeError)):
            m.status = ControlStatus.non_compliant  # type: ignore[misc]

    def test_to_dict(self):
        m = FinancialControlMapping(
            control_id="test_control",
            framework=USFinancialFramework.SEC_REG_SCI,
            requirement_ref="17 CFR § 242.1001",
            description="Capacity testing.",
            status=ControlStatus.compliant,
        )
        d = m.to_dict()
        assert d["control_id"] == "test_control"
        assert d["framework"] == "SEC_REG_SCI"
        assert d["status"] == "compliant"
        assert d["requirement_ref"] == "17 CFR § 242.1001"


class TestFinancialComplianceReport:
    def _make_mapping(self, control_id: str, status: ControlStatus) -> FinancialControlMapping:
        return FinancialControlMapping(
            control_id=control_id,
            framework=USFinancialFramework.SR_11_7,
            requirement_ref="SR 11-7",
            description="desc",
            status=status,
        )

    def test_instantiation(self):
        m = self._make_mapping("c1", ControlStatus.compliant)
        report = FinancialComplianceReport(
            mappings=(m,),
            generated_at="2026-04-14T00:00:00+00:00",
            overall_status="compliant",
        )
        assert len(report.mappings) == 1
        assert report.overall_status == "compliant"

    def test_frozen(self):
        m = self._make_mapping("c1", ControlStatus.compliant)
        report = FinancialComplianceReport(
            mappings=(m,),
            generated_at="2026-04-14T00:00:00+00:00",
            overall_status="compliant",
        )
        with pytest.raises((AttributeError, TypeError)):
            report.overall_status = "non_compliant"  # type: ignore[misc]

    def test_to_dict(self):
        m = self._make_mapping("c1", ControlStatus.compliant)
        report = FinancialComplianceReport(
            mappings=(m,),
            generated_at="2026-04-14T00:00:00+00:00",
            overall_status="compliant",
        )
        d = report.to_dict()
        assert "mappings" in d
        assert d["overall_status"] == "compliant"
        assert len(d["mappings"]) == 1


# ---------------------------------------------------------------------------
# Catalogue completeness tests
# ---------------------------------------------------------------------------

class TestCatalogueCompleteness:
    @pytest.mark.parametrize("framework", list(USFinancialFramework))
    def test_at_least_three_mappings_per_framework(
        self, mapper: USFinancialComplianceMapper, framework: USFinancialFramework
    ):
        controls = mapper.list_controls(framework)
        assert len(controls) >= 3, (
            f"{framework.value} has only {len(controls)} catalogue entries; "
            "at least 3 required"
        )

    @pytest.mark.parametrize("framework", list(USFinancialFramework))
    def test_all_mappings_have_non_empty_fields(
        self, mapper: USFinancialComplianceMapper, framework: USFinancialFramework
    ):
        for m in mapper.list_controls(framework):
            assert m.control_id.strip(), f"Empty control_id in {framework.value}"
            assert m.requirement_ref.strip(), f"Empty requirement_ref for {m.control_id}"
            assert m.description.strip(), f"Empty description for {m.control_id}"


# ---------------------------------------------------------------------------
# map_control() tests
# ---------------------------------------------------------------------------

class TestMapControl:
    def test_cfpb_fair_lending_disclosure(self, mapper: USFinancialComplianceMapper):
        m = mapper.map_control("fair_lending_disclosure", USFinancialFramework.CFPB)
        assert m.control_id == "fair_lending_disclosure"
        assert m.framework == USFinancialFramework.CFPB
        assert isinstance(m.status, ControlStatus)

    def test_finra_books_records_retention(self, mapper: USFinancialComplianceMapper):
        m = mapper.map_control("books_records_retention", USFinancialFramework.FINRA)
        assert m.framework == USFinancialFramework.FINRA

    def test_sec_capacity_testing(self, mapper: USFinancialComplianceMapper):
        m = mapper.map_control("capacity_testing", USFinancialFramework.SEC_REG_SCI)
        assert m.framework == USFinancialFramework.SEC_REG_SCI

    def test_sr117_model_validation(self, mapper: USFinancialComplianceMapper):
        m = mapper.map_control("model_validation", USFinancialFramework.SR_11_7)
        assert m.framework == USFinancialFramework.SR_11_7

    def test_unknown_control_raises_key_error(self, mapper: USFinancialComplianceMapper):
        with pytest.raises(KeyError):
            mapper.map_control("nonexistent_control_xyz", USFinancialFramework.CFPB)

    def test_cross_framework_mismatch_raises_key_error(self, mapper: USFinancialComplianceMapper):
        # fair_lending_disclosure belongs to CFPB, not FINRA
        with pytest.raises(KeyError):
            mapper.map_control("fair_lending_disclosure", USFinancialFramework.FINRA)

    def test_returns_frozen_dataclass(self, mapper: USFinancialComplianceMapper):
        m = mapper.map_control("supervisory_procedures", USFinancialFramework.FINRA)
        with pytest.raises((AttributeError, TypeError)):
            m.status = ControlStatus.non_compliant  # type: ignore[misc]


# ---------------------------------------------------------------------------
# generate_report() tests
# ---------------------------------------------------------------------------

class TestGenerateReport:
    def test_single_framework_returns_mappings(self, mapper: USFinancialComplianceMapper):
        report = mapper.generate_report([USFinancialFramework.CFPB])
        assert len(report.mappings) >= 3
        for m in report.mappings:
            assert m.framework == USFinancialFramework.CFPB

    def test_multiple_frameworks_combined(self, mapper: USFinancialComplianceMapper):
        report = mapper.generate_report(
            [USFinancialFramework.CFPB, USFinancialFramework.FINRA]
        )
        frameworks_in_report = {m.framework for m in report.mappings}
        assert USFinancialFramework.CFPB in frameworks_in_report
        assert USFinancialFramework.FINRA in frameworks_in_report

    def test_all_frameworks_generates_report(self, mapper: USFinancialComplianceMapper):
        report = mapper.generate_report(list(USFinancialFramework))
        assert len(report.mappings) >= 12  # 3+ per framework × 4
        d = report.to_dict()
        assert "mappings" in d
        assert "generated_at" in d
        assert "overall_status" in d

    def test_generated_at_is_iso8601(self, mapper: USFinancialComplianceMapper):
        report = mapper.generate_report([USFinancialFramework.SR_11_7])
        # Must parse without error
        parsed = datetime.fromisoformat(report.generated_at)
        assert parsed.tzinfo is not None  # must carry timezone

    def test_report_is_frozen(self, mapper: USFinancialComplianceMapper):
        report = mapper.generate_report([USFinancialFramework.FINRA])
        with pytest.raises((AttributeError, TypeError)):
            report.overall_status = "compliant"  # type: ignore[misc]

    def test_empty_frameworks_returns_compliant_report(self, mapper: USFinancialComplianceMapper):
        report = mapper.generate_report([])
        assert report.overall_status == "compliant"
        assert len(report.mappings) == 0


# ---------------------------------------------------------------------------
# overall_status derivation tests
# ---------------------------------------------------------------------------

class TestDeriveOverallStatus:
    def _m(self, status: ControlStatus) -> FinancialControlMapping:
        return FinancialControlMapping(
            control_id="x",
            framework=USFinancialFramework.CFPB,
            requirement_ref="ref",
            description="desc",
            status=status,
        )

    def test_all_compliant(self):
        mappings = [self._m(ControlStatus.compliant)] * 3
        assert _derive_overall_status(mappings) == "compliant"

    def test_any_non_compliant(self):
        mappings = [
            self._m(ControlStatus.compliant),
            self._m(ControlStatus.non_compliant),
        ]
        assert _derive_overall_status(mappings) == "non_compliant"

    def test_mix_compliant_partial(self):
        mappings = [
            self._m(ControlStatus.compliant),
            self._m(ControlStatus.partial),
        ]
        assert _derive_overall_status(mappings) == "partial"

    def test_all_partial(self):
        mappings = [self._m(ControlStatus.partial)] * 2
        assert _derive_overall_status(mappings) == "partial"

    def test_empty_is_compliant(self):
        assert _derive_overall_status([]) == "compliant"

    def test_non_compliant_overrides_partial(self):
        mappings = [
            self._m(ControlStatus.partial),
            self._m(ControlStatus.non_compliant),
            self._m(ControlStatus.compliant),
        ]
        assert _derive_overall_status(mappings) == "non_compliant"
