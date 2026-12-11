# WQ-UNI-014
"""
Tests for Global Standards Mapping (WQ-UNI-014).

Coverage:
  - Schema enum completeness and string values
  - StandardControlMapping frozen dataclass construction and to_dict()
  - GlobalStandardsReport frozen dataclass construction and to_dict()
  - GlobalStandardsMapper.map_control() — happy path and KeyError
  - GlobalStandardsMapper.generate_report() — single standard, multiple
    standards, and empty standard list
  - GlobalStandardsMapper.list_standards() and list_controls()
  - Minimum 3 mappings per standard in the built-in catalogue
  - generated_at is a valid ISO8601 UTC timestamp
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.global_standards.schema import (
    ControlStatus,
    GlobalStandard,
    GlobalStandardsReport,
    StandardControlMapping,
)
from src.protocols.runtime.compliance.global_standards.mapper import GlobalStandardsMapper


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ISO8601_UTC_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"  # date + time
    r"(\.\d+)?"                                 # optional fractional seconds
    r"(\+00:00|Z)$"                             # UTC offset
)


def _is_utc_iso8601(value: str) -> bool:
    return bool(ISO8601_UTC_RE.match(value))


# ---------------------------------------------------------------------------
# Schema — enumerations
# ---------------------------------------------------------------------------

class TestGlobalStandardEnum:
    def test_all_four_standards_present(self):
        values = {s.value for s in GlobalStandard}
        assert values == {"ISO_27001", "SOC_2", "HITRUST_CSF", "ISO_42001"}

    def test_is_str_subclass(self):
        for s in GlobalStandard:
            assert isinstance(s, str)


class TestControlStatusEnum:
    def test_all_four_statuses_present(self):
        values = {s.value for s in ControlStatus}
        assert values == {"compliant", "non_compliant", "partial", "not_applicable"}

    def test_is_str_subclass(self):
        for s in ControlStatus:
            assert isinstance(s, str)


# ---------------------------------------------------------------------------
# Schema — StandardControlMapping
# ---------------------------------------------------------------------------

class TestStandardControlMapping:
    def _make(self, **overrides) -> StandardControlMapping:
        defaults = dict(
            control_id="test_control",
            standard=GlobalStandard.ISO_27001,
            clause_ref="A.12.1.1",
            description="Test description",
            status=ControlStatus.compliant,
        )
        defaults.update(overrides)
        return StandardControlMapping(**defaults)

    def test_construction(self):
        m = self._make()
        assert m.control_id == "test_control"
        assert m.standard == GlobalStandard.ISO_27001
        assert m.clause_ref == "A.12.1.1"
        assert m.description == "Test description"
        assert m.status == ControlStatus.compliant

    def test_frozen(self):
        m = self._make()
        with pytest.raises((AttributeError, TypeError)):
            m.control_id = "mutated"  # type: ignore[misc]

    def test_to_dict_keys(self):
        m = self._make()
        d = m.to_dict()
        assert set(d.keys()) == {
            "control_id", "standard", "clause_ref", "description", "status"
        }

    def test_to_dict_values_are_strings(self):
        m = self._make()
        d = m.to_dict()
        for k, v in d.items():
            assert isinstance(v, str), f"Key {k!r} has non-string value {v!r}"

    def test_to_dict_standard_value(self):
        m = self._make(standard=GlobalStandard.SOC_2)
        assert m.to_dict()["standard"] == "SOC_2"

    def test_to_dict_status_value(self):
        m = self._make(status=ControlStatus.partial)
        assert m.to_dict()["status"] == "partial"


# ---------------------------------------------------------------------------
# Schema — GlobalStandardsReport
# ---------------------------------------------------------------------------

class TestGlobalStandardsReport:
    def _make_mapping(self) -> StandardControlMapping:
        return StandardControlMapping(
            control_id="logical_access",
            standard=GlobalStandard.SOC_2,
            clause_ref="CC6.1",
            description="Logical access controls",
            status=ControlStatus.compliant,
        )

    def test_construction(self):
        m = self._make_mapping()
        ts = datetime.now(timezone.utc).isoformat()
        report = GlobalStandardsReport(mappings=(m,), generated_at=ts)
        assert len(report.mappings) == 1
        assert report.generated_at == ts

    def test_frozen(self):
        m = self._make_mapping()
        ts = datetime.now(timezone.utc).isoformat()
        report = GlobalStandardsReport(mappings=(m,), generated_at=ts)
        with pytest.raises((AttributeError, TypeError)):
            report.generated_at = "mutated"  # type: ignore[misc]

    def test_to_dict_structure(self):
        m = self._make_mapping()
        ts = datetime.now(timezone.utc).isoformat()
        report = GlobalStandardsReport(mappings=(m,), generated_at=ts)
        d = report.to_dict()
        assert "mappings" in d
        assert "generated_at" in d
        assert isinstance(d["mappings"], list)
        assert len(d["mappings"]) == 1
        assert d["mappings"][0]["control_id"] == "logical_access"

    def test_empty_mappings(self):
        ts = datetime.now(timezone.utc).isoformat()
        report = GlobalStandardsReport(mappings=(), generated_at=ts)
        assert report.to_dict()["mappings"] == []


# ---------------------------------------------------------------------------
# Mapper — map_control
# ---------------------------------------------------------------------------

class TestMapControl:
    def setup_method(self):
        self.mapper = GlobalStandardsMapper()

    def test_iso_27001_change_management(self):
        m = self.mapper.map_control("change_management", GlobalStandard.ISO_27001)
        assert m.control_id == "change_management"
        assert m.standard == GlobalStandard.ISO_27001
        assert m.clause_ref == "A.12.1.1"
        assert m.status == ControlStatus.compliant

    def test_iso_27001_secure_development(self):
        m = self.mapper.map_control("secure_development", GlobalStandard.ISO_27001)
        assert m.clause_ref == "A.14.2.1"

    def test_iso_27001_regulatory_compliance(self):
        m = self.mapper.map_control("regulatory_compliance", GlobalStandard.ISO_27001)
        assert m.clause_ref == "A.18.1.1"

    def test_soc2_logical_access(self):
        m = self.mapper.map_control("logical_access", GlobalStandard.SOC_2)
        assert m.clause_ref == "CC6.1"
        assert m.status == ControlStatus.compliant

    def test_soc2_system_monitoring(self):
        m = self.mapper.map_control("system_monitoring", GlobalStandard.SOC_2)
        assert m.clause_ref == "CC7.2"

    def test_soc2_availability_sla(self):
        m = self.mapper.map_control("availability_sla", GlobalStandard.SOC_2)
        assert m.clause_ref == "A1.1"
        assert m.status == ControlStatus.partial

    def test_hitrust_audit_logging(self):
        m = self.mapper.map_control("audit_logging", GlobalStandard.HITRUST_CSF)
        assert m.clause_ref == "09.ab"

    def test_hitrust_change_control(self):
        m = self.mapper.map_control("change_control", GlobalStandard.HITRUST_CSF)
        assert m.clause_ref == "10.b"

    def test_hitrust_information_security_policy(self):
        m = self.mapper.map_control(
            "information_security_policy", GlobalStandard.HITRUST_CSF
        )
        assert m.clause_ref == "07.a"

    def test_iso_42001_risk_assessment(self):
        m = self.mapper.map_control("risk_assessment", GlobalStandard.ISO_42001)
        assert m.clause_ref == "6.1"

    def test_iso_42001_ai_lifecycle(self):
        m = self.mapper.map_control("ai_lifecycle", GlobalStandard.ISO_42001)
        assert m.clause_ref == "8.4"

    def test_iso_42001_performance_evaluation(self):
        m = self.mapper.map_control("performance_evaluation", GlobalStandard.ISO_42001)
        assert m.clause_ref == "9.1"

    def test_unknown_control_raises_key_error(self):
        with pytest.raises(KeyError):
            self.mapper.map_control("nonexistent_control", GlobalStandard.ISO_27001)

    def test_wrong_standard_raises_key_error(self):
        # "logical_access" exists for SOC_2 but not ISO_27001
        with pytest.raises(KeyError):
            self.mapper.map_control("logical_access", GlobalStandard.ISO_27001)

    def test_returns_standard_control_mapping_type(self):
        m = self.mapper.map_control("risk_assessment", GlobalStandard.ISO_42001)
        assert isinstance(m, StandardControlMapping)


# ---------------------------------------------------------------------------
# Mapper — generate_report
# ---------------------------------------------------------------------------

class TestGenerateReport:
    def setup_method(self):
        self.mapper = GlobalStandardsMapper()

    def test_single_standard_iso_27001(self):
        report = self.mapper.generate_report([GlobalStandard.ISO_27001])
        standards_in_report = {m.standard for m in report.mappings}
        assert standards_in_report == {GlobalStandard.ISO_27001}

    def test_single_standard_minimum_three_mappings(self):
        for std in GlobalStandard:
            report = self.mapper.generate_report([std])
            assert len(report.mappings) >= 3, (
                f"Standard {std.value} has fewer than 3 mappings in report"
            )

    def test_multiple_standards(self):
        report = self.mapper.generate_report(
            [GlobalStandard.SOC_2, GlobalStandard.HITRUST_CSF]
        )
        standards_in_report = {m.standard for m in report.mappings}
        assert standards_in_report == {GlobalStandard.SOC_2, GlobalStandard.HITRUST_CSF}

    def test_all_standards(self):
        report = self.mapper.generate_report(list(GlobalStandard))
        assert len(report.mappings) >= 12  # at least 3 per standard × 4 standards

    def test_empty_standards_list(self):
        report = self.mapper.generate_report([])
        assert len(report.mappings) == 0

    def test_generated_at_is_utc_iso8601(self):
        report = self.mapper.generate_report([GlobalStandard.ISO_27001])
        assert _is_utc_iso8601(report.generated_at), (
            f"generated_at {report.generated_at!r} is not UTC ISO8601"
        )

    def test_returns_global_standards_report_type(self):
        report = self.mapper.generate_report([GlobalStandard.SOC_2])
        assert isinstance(report, GlobalStandardsReport)

    def test_report_is_frozen(self):
        report = self.mapper.generate_report([GlobalStandard.ISO_27001])
        with pytest.raises((AttributeError, TypeError)):
            report.generated_at = "mutated"  # type: ignore[misc]

    def test_report_to_dict(self):
        report = self.mapper.generate_report([GlobalStandard.ISO_27001])
        d = report.to_dict()
        assert "mappings" in d
        assert "generated_at" in d
        assert isinstance(d["mappings"], list)


# ---------------------------------------------------------------------------
# Mapper — introspection helpers
# ---------------------------------------------------------------------------

class TestIntrospection:
    def setup_method(self):
        self.mapper = GlobalStandardsMapper()

    def test_list_standards_covers_all_four(self):
        standards = self.mapper.list_standards()
        assert set(standards) == set(GlobalStandard)

    def test_list_controls_iso_27001(self):
        controls = self.mapper.list_controls(GlobalStandard.ISO_27001)
        assert len(controls) >= 3
        assert "change_management" in controls
        assert "secure_development" in controls
        assert "regulatory_compliance" in controls

    def test_list_controls_soc2(self):
        controls = self.mapper.list_controls(GlobalStandard.SOC_2)
        assert len(controls) >= 3

    def test_list_controls_hitrust(self):
        controls = self.mapper.list_controls(GlobalStandard.HITRUST_CSF)
        assert len(controls) >= 3

    def test_list_controls_iso_42001(self):
        controls = self.mapper.list_controls(GlobalStandard.ISO_42001)
        assert len(controls) >= 3
        assert "ai_lifecycle" in controls
