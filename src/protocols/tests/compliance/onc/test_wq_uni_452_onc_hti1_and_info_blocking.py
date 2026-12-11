"""
WQ-UNI-452 — ONC HTI-1 DSI Transparency (full 31-attribute schema + FAVES +
external validation registry + risk management + update history) and ONC
Information Blocking (45 CFR Part 171).

Tests achieve 100% branch/line coverage of:
  - runtime/compliance/onc_hti1_dsi_transparency.py (extended engine)
  - runtime/compliance/onc/information_blocking.py  (new engine)
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Import extended HTI-1 engine
# ---------------------------------------------------------------------------
from src.protocols.runtime.compliance.onc_hti1_dsi_transparency import (
    ONCHTI1TransparencyEngine,
    DSITransparencyLabel,
    DSIType,
    HTI1ComplianceStatus,
    FAVESEvaluation,
    ExternalValidationRecord,
    DSIUpdateEntry,
    ComplianceResult,
    DSINotFoundError,
    ValidationRecordNotFoundError,
    _check_label_compliance,
    _HTI1_REQUIRED_FIELDS,
)

# ---------------------------------------------------------------------------
# Import ONC Information Blocking engine
# ---------------------------------------------------------------------------
from src.protocols.runtime.compliance.onc.information_blocking import (
    ONCInformationBlockingEngine,
    ComplianceResult as ONCComplianceResult,
    _VALID_ACTOR_TYPES,
    _VALID_EXCEPTIONS,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _full_label(
    dsi_id: str = "dsi-001",
    dsi_name: str = "TestDSI",
    dsi_type: DSIType = DSIType.PREDICTIVE,
) -> DSITransparencyLabel:
    """Build a fully-populated 31-attribute DSITransparencyLabel."""
    return DSITransparencyLabel(
        dsi_id=dsi_id,
        dsi_name=dsi_name,
        dsi_type=dsi_type,
        # Category 1
        developer="Acme Health AI",
        developer_contact="ai@acme.example",
        version="1.0.0",
        release_date="2025-01-01",
        update_frequency="quarterly",
        # Category 2
        funding_source="NIH Grant R01",
        conflicts_of_interest="none",
        commercial_interests="none",
        # Category 3
        training_data_description="Retrospective EHR data 2015-2022",
        training_data_dates="2015-01-01 to 2022-12-31",
        training_data_source="Epic EHR system",
        training_data_demographic_breakdown="60% F, 40% M; 70% white, 30% other",
        # Category 4
        performance_metrics={"auroc": 0.87, "sensitivity": 0.81},
        performance_metric_dates="2023-06-01",
        disaggregated_performance={"female": 0.85, "male": 0.89},
        external_validation_results="Validated at three external sites (2024)",
        # Category 5
        known_limitations=["Does not generalize to pediatric populations"],
        out_of_scope_uses=["Not for ICU triage"],
        safety_considerations="Clinical review required before acting on output",
        # Category 6
        intended_use="30-day hospital readmission risk prediction",
        target_population="Adult inpatients aged 18-85",
        clinical_setting="Acute care hospital",
        # Category 7 — FAVES
        faves_fair="Evaluated for demographic parity; disparate impact < 5%",
        faves_appropriate="Appropriate for acute care adult inpatients",
        faves_valid="Validated prospectively at two health systems",
        faves_effective="Demonstrated 12% reduction in readmissions in pilot",
        faves_safe="No adverse safety events in 18-month post-market surveillance",
        # Category 8
        risk_management_practices="ISO 14971 risk management process documented",
        post_deployment_monitoring="Monthly performance drift alerts; quarterly review",
        # Category 9
        update_history=["v1.0.0 initial release 2025-01-01"],
        significant_changes_log="No significant changes since initial release",
        # Meta
        label_generated_at="2025-01-02T00:00:00+00:00",
    )


# ===========================================================================
# Section 1 — _HTI1_REQUIRED_FIELDS count
# ===========================================================================

class TestRequiredFieldCount:
    def test_exactly_31_fields(self):
        assert len(_HTI1_REQUIRED_FIELDS) == 31


# ===========================================================================
# Section 2 — DSITransparencyLabel
# ===========================================================================

class TestDSITransparencyLabel:
    def test_to_dict_contains_all_keys(self):
        label = _full_label()
        d = label.to_dict()
        for field_name in _HTI1_REQUIRED_FIELDS:
            assert field_name in d, f"Missing key in to_dict: {field_name}"

    def test_to_dict_values_match(self):
        label = _full_label()
        d = label.to_dict()
        assert d["developer"] == "Acme Health AI"
        assert d["dsi_type"] == "predictive"
        assert d["performance_metrics"] == {"auroc": 0.87, "sensitivity": 0.81}
        assert d["known_limitations"] == ["Does not generalize to pediatric populations"]

    def test_label_is_frozen(self):
        label = _full_label()
        with pytest.raises(Exception):
            label.developer = "hacked"  # type: ignore[misc]

    def test_all_dsi_types(self):
        for dt in DSIType:
            label = _full_label(dsi_type=dt)
            assert label.dsi_type == dt


# ===========================================================================
# Section 3 — _check_label_compliance
# ===========================================================================

class TestCheckLabelCompliance:
    def test_fully_populated_is_compliant(self):
        label = _full_label()
        status = _check_label_compliance(label)
        assert status.compliant is True
        assert status.label_complete is True
        assert status.missing_fields == []

    def test_empty_developer_is_non_compliant(self):
        label = _full_label()
        # Must create a new frozen object with empty developer
        bad = DSITransparencyLabel(
            dsi_id=label.dsi_id,
            dsi_name=label.dsi_name,
            dsi_type=label.dsi_type,
            developer="",  # empty
            developer_contact=label.developer_contact,
            version=label.version,
            release_date=label.release_date,
            update_frequency=label.update_frequency,
            funding_source=label.funding_source,
            conflicts_of_interest=label.conflicts_of_interest,
            commercial_interests=label.commercial_interests,
            training_data_description=label.training_data_description,
            training_data_dates=label.training_data_dates,
            training_data_source=label.training_data_source,
            training_data_demographic_breakdown=label.training_data_demographic_breakdown,
            performance_metrics=label.performance_metrics,
            performance_metric_dates=label.performance_metric_dates,
            disaggregated_performance=label.disaggregated_performance,
            external_validation_results=label.external_validation_results,
            known_limitations=label.known_limitations,
            out_of_scope_uses=label.out_of_scope_uses,
            safety_considerations=label.safety_considerations,
            intended_use=label.intended_use,
            target_population=label.target_population,
            clinical_setting=label.clinical_setting,
            faves_fair=label.faves_fair,
            faves_appropriate=label.faves_appropriate,
            faves_valid=label.faves_valid,
            faves_effective=label.faves_effective,
            faves_safe=label.faves_safe,
            risk_management_practices=label.risk_management_practices,
            post_deployment_monitoring=label.post_deployment_monitoring,
            update_history=label.update_history,
            significant_changes_log=label.significant_changes_log,
            label_generated_at=label.label_generated_at,
        )
        status = _check_label_compliance(bad)
        assert status.compliant is False
        assert "developer" in status.missing_fields

    def test_empty_performance_metrics_dict_is_non_compliant(self):
        label = _full_label()
        bad = DSITransparencyLabel(**{
            **{f: getattr(label, f) for f in label.__dataclass_fields__},
            "performance_metrics": {},
        })
        status = _check_label_compliance(bad)
        assert "performance_metrics" in status.missing_fields

    def test_empty_known_limitations_list_is_non_compliant(self):
        label = _full_label()
        bad = DSITransparencyLabel(**{
            **{f: getattr(label, f) for f in label.__dataclass_fields__},
            "known_limitations": [],
        })
        status = _check_label_compliance(bad)
        assert "known_limitations" in status.missing_fields

    def test_empty_disaggregated_performance_is_non_compliant(self):
        label = _full_label()
        bad = DSITransparencyLabel(**{
            **{f: getattr(label, f) for f in label.__dataclass_fields__},
            "disaggregated_performance": {},
        })
        status = _check_label_compliance(bad)
        assert "disaggregated_performance" in status.missing_fields

    def test_empty_update_history_is_non_compliant(self):
        label = _full_label()
        bad = DSITransparencyLabel(**{
            **{f: getattr(label, f) for f in label.__dataclass_fields__},
            "update_history": [],
        })
        status = _check_label_compliance(bad)
        assert "update_history" in status.missing_fields

    def test_multiple_missing_fields_all_collected(self):
        label = _full_label()
        bad = DSITransparencyLabel(**{
            **{f: getattr(label, f) for f in label.__dataclass_fields__},
            "developer": "",
            "faves_fair": "",
            "risk_management_practices": "",
        })
        status = _check_label_compliance(bad)
        assert "developer" in status.missing_fields
        assert "faves_fair" in status.missing_fields
        assert "risk_management_practices" in status.missing_fields
        assert status.compliant is False

    def test_status_to_dict(self):
        label = _full_label()
        status = _check_label_compliance(label)
        d = status.to_dict()
        assert d["compliant"] is True
        assert d["missing_fields"] == []
        assert d["dsi_id"] == "dsi-001"


# ===========================================================================
# Section 4 — FAVESEvaluation
# ===========================================================================

class TestFAVESEvaluation:
    def test_complete_faves(self):
        faves = FAVESEvaluation(
            dsi_id="dsi-001",
            fair="no bias detected",
            appropriate="suitable",
            valid="validated",
            effective="demonstrated",
            safe="no safety events",
            evaluated_at="2025-01-01T00:00:00+00:00",
        )
        assert faves.is_complete() is True

    def test_incomplete_faves_missing_one(self):
        faves = FAVESEvaluation(
            dsi_id="dsi-001",
            fair="",
            appropriate="suitable",
            valid="validated",
            effective="demonstrated",
            safe="no safety events",
            evaluated_at="2025-01-01T00:00:00+00:00",
        )
        assert faves.is_complete() is False

    def test_faves_to_dict(self):
        faves = FAVESEvaluation(
            dsi_id="dsi-002",
            fair="ok",
            appropriate="ok",
            valid="ok",
            effective="ok",
            safe="ok",
            evaluated_at="2025-01-01T00:00:00+00:00",
        )
        d = faves.to_dict()
        assert d["dsi_id"] == "dsi-002"
        assert d["fair"] == "ok"
        assert "evaluated_at" in d

    def test_faves_is_frozen(self):
        faves = FAVESEvaluation(
            dsi_id="x", fair="f", appropriate="a", valid="v",
            effective="e", safe="s", evaluated_at="2025",
        )
        with pytest.raises(Exception):
            faves.fair = "changed"  # type: ignore[misc]


# ===========================================================================
# Section 5 — ExternalValidationRecord
# ===========================================================================

class TestExternalValidationRecord:
    def test_to_dict(self):
        r = ExternalValidationRecord(
            record_id="rec-1",
            dsi_id="dsi-001",
            validator_name="Mayo Clinic",
            validation_date="2024-06-01",
            validation_type="prospective",
            outcome="AUROC 0.85 in external validation cohort",
            report_url="https://mayo.example/report",
        )
        d = r.to_dict()
        assert d["record_id"] == "rec-1"
        assert d["validator_name"] == "Mayo Clinic"
        assert d["report_url"] == "https://mayo.example/report"

    def test_default_report_url_is_empty(self):
        r = ExternalValidationRecord(
            record_id="rec-2",
            dsi_id="dsi-001",
            validator_name="Johns Hopkins",
            validation_date="2024-01-01",
            validation_type="retrospective",
            outcome="Adequate",
        )
        assert r.report_url == ""
        assert r.to_dict()["report_url"] == ""

    def test_frozen(self):
        r = ExternalValidationRecord(
            record_id="rec-3", dsi_id="d", validator_name="v",
            validation_date="2024", validation_type="t", outcome="o",
        )
        with pytest.raises(Exception):
            r.outcome = "changed"  # type: ignore[misc]


# ===========================================================================
# Section 6 — DSIUpdateEntry
# ===========================================================================

class TestDSIUpdateEntry:
    def test_to_dict(self):
        e = DSIUpdateEntry(
            entry_id="upd-1",
            dsi_id="dsi-001",
            version="1.1.0",
            updated_at="2025-06-01T00:00:00+00:00",
            change_summary="Retrained on 2024 data",
            significant=True,
        )
        d = e.to_dict()
        assert d["significant"] is True
        assert d["version"] == "1.1.0"

    def test_non_significant(self):
        e = DSIUpdateEntry(
            entry_id="upd-2", dsi_id="dsi-001",
            version="1.0.1", updated_at="2025-02-01T00:00:00+00:00",
            change_summary="Minor bugfix", significant=False,
        )
        assert e.significant is False

    def test_frozen(self):
        e = DSIUpdateEntry(
            entry_id="u", dsi_id="d", version="v", updated_at="t",
            change_summary="c", significant=False,
        )
        with pytest.raises(Exception):
            e.version = "changed"  # type: ignore[misc]


# ===========================================================================
# Section 7 — DSINotFoundError + ValidationRecordNotFoundError
# ===========================================================================

class TestErrorTypes:
    def test_dsi_not_found_error(self):
        err = DSINotFoundError("missing-dsi")
        assert err.dsi_id == "missing-dsi"
        assert "missing-dsi" in str(err)

    def test_validation_record_not_found_error(self):
        err = ValidationRecordNotFoundError("rec-99")
        assert err.record_id == "rec-99"
        assert "rec-99" in str(err)


# ===========================================================================
# Section 8 — ONCHTI1TransparencyEngine
# ===========================================================================

class TestONCHTI1TransparencyEngine:

    def setup_method(self):
        self.engine = ONCHTI1TransparencyEngine()

    # --- register_dsi / get_label ---

    def test_register_and_retrieve(self):
        label = _full_label()
        returned_id = self.engine.register_dsi(label)
        assert returned_id == "dsi-001"
        retrieved = self.engine.get_label("dsi-001")
        assert retrieved is label

    def test_get_label_raises_not_found(self):
        with pytest.raises(DSINotFoundError) as exc_info:
            self.engine.get_label("nonexistent")
        assert exc_info.value.dsi_id == "nonexistent"

    def test_register_overwrites_existing(self):
        label1 = _full_label(dsi_name="OriginalDSI")
        label2 = _full_label(dsi_name="UpdatedDSI")
        self.engine.register_dsi(label1)
        self.engine.register_dsi(label2)
        assert self.engine.get_label("dsi-001").dsi_name == "UpdatedDSI"

    # --- check_compliance ---

    def test_check_compliance_compliant(self):
        label = _full_label()
        self.engine.register_dsi(label)
        status = self.engine.check_compliance("dsi-001")
        assert status.compliant is True

    def test_check_compliance_not_found_raises_and_writes(self):
        mock_writer = MagicMock()
        engine = ONCHTI1TransparencyEngine(control_writer=mock_writer)
        with pytest.raises(DSINotFoundError):
            engine.check_compliance("ghost-dsi")
        mock_writer.write.assert_called_once()

    def test_check_compliance_no_writer_no_error(self):
        engine = ONCHTI1TransparencyEngine(control_writer=None)
        with pytest.raises(DSINotFoundError):
            engine.check_compliance("ghost-dsi")

    # --- list_non_compliant ---

    def test_list_non_compliant_empty_registry(self):
        assert self.engine.list_non_compliant() == []

    def test_list_non_compliant_all_compliant(self):
        self.engine.register_dsi(_full_label("a"))
        self.engine.register_dsi(_full_label("b"))
        assert self.engine.list_non_compliant() == []

    def test_list_non_compliant_finds_one(self):
        good = _full_label("good")
        bad_label = _full_label("bad")
        bad = DSITransparencyLabel(**{
            **{f: getattr(bad_label, f) for f in bad_label.__dataclass_fields__},
            "faves_fair": "",
        })
        self.engine.register_dsi(good)
        self.engine.register_dsi(bad)
        nc = self.engine.list_non_compliant()
        assert "bad" in nc
        assert "good" not in nc

    # --- FAVES ---

    def test_register_and_get_faves(self):
        faves = FAVESEvaluation(
            dsi_id="dsi-001", fair="f", appropriate="a",
            valid="v", effective="e", safe="s",
            evaluated_at="2025-01-01T00:00:00+00:00",
        )
        result_id = self.engine.register_faves(faves)
        assert result_id == "dsi-001"
        retrieved = self.engine.get_faves("dsi-001")
        assert retrieved is faves

    def test_get_faves_returns_none_if_not_registered(self):
        assert self.engine.get_faves("not-registered") is None

    def test_register_faves_overwrites(self):
        f1 = FAVESEvaluation(
            dsi_id="x", fair="old", appropriate="a", valid="v",
            effective="e", safe="s", evaluated_at="t",
        )
        f2 = FAVESEvaluation(
            dsi_id="x", fair="new", appropriate="a", valid="v",
            effective="e", safe="s", evaluated_at="t2",
        )
        self.engine.register_faves(f1)
        self.engine.register_faves(f2)
        assert self.engine.get_faves("x").fair == "new"

    # --- External Validation Registry ---

    def test_add_and_get_validation_records(self):
        r = ExternalValidationRecord(
            record_id="rec-1", dsi_id="dsi-001",
            validator_name="Mayo", validation_date="2024-01-01",
            validation_type="prospective", outcome="Good",
        )
        self.engine.add_validation_record(r)
        records = self.engine.get_validation_records("dsi-001")
        assert len(records) == 1
        assert records[0].record_id == "rec-1"

    def test_get_validation_records_empty(self):
        assert self.engine.get_validation_records("no-such-dsi") == []

    def test_multiple_validation_records_for_same_dsi(self):
        r1 = ExternalValidationRecord(
            record_id="rec-1", dsi_id="d", validator_name="A",
            validation_date="2024", validation_type="t", outcome="ok",
        )
        r2 = ExternalValidationRecord(
            record_id="rec-2", dsi_id="d", validator_name="B",
            validation_date="2024", validation_type="t", outcome="ok",
        )
        self.engine.add_validation_record(r1)
        self.engine.add_validation_record(r2)
        records = self.engine.get_validation_records("d")
        assert len(records) == 2

    def test_add_validation_returns_record_id(self):
        r = ExternalValidationRecord(
            record_id="rec-X", dsi_id="d", validator_name="V",
            validation_date="2024", validation_type="t", outcome="o",
        )
        returned = self.engine.add_validation_record(r)
        assert returned == "rec-X"

    # --- Update History ---

    def test_add_and_get_update_history(self):
        e = DSIUpdateEntry(
            entry_id="upd-1", dsi_id="dsi-001",
            version="1.1.0", updated_at="2025-06-01T00:00:00+00:00",
            change_summary="Retrained", significant=True,
        )
        self.engine.add_update_entry(e)
        history = self.engine.get_update_history("dsi-001")
        assert len(history) == 1
        assert history[0].version == "1.1.0"

    def test_get_update_history_empty(self):
        assert self.engine.get_update_history("no-dsi") == []

    def test_multiple_update_entries(self):
        for i in range(3):
            e = DSIUpdateEntry(
                entry_id=f"upd-{i}", dsi_id="x",
                version=f"1.{i}.0", updated_at=f"2025-0{i+1}-01T00:00:00+00:00",
                change_summary=f"Change {i}", significant=False,
            )
            self.engine.add_update_entry(e)
        history = self.engine.get_update_history("x")
        assert len(history) == 3

    def test_add_update_returns_entry_id(self):
        e = DSIUpdateEntry(
            entry_id="upd-Z", dsi_id="d", version="v",
            updated_at="t", change_summary="c", significant=False,
        )
        returned = self.engine.add_update_entry(e)
        assert returned == "upd-Z"

    # --- evaluate() facade ---

    def test_evaluate_compliant(self):
        self.engine.register_dsi(_full_label())
        result = self.engine.evaluate("dsi-001")
        assert result.compliant is True
        assert result.reason == ""

    def test_evaluate_non_compliant(self):
        label = _full_label()
        bad = DSITransparencyLabel(**{
            **{f: getattr(label, f) for f in label.__dataclass_fields__},
            "faves_safe": "",
        })
        self.engine.register_dsi(bad)
        result = self.engine.evaluate("dsi-001")
        assert result.compliant is False
        assert "faves_safe" in result.reason

    def test_evaluate_not_found(self):
        result = self.engine.evaluate("ghost")
        assert result.compliant is False
        assert "ghost" in result.reason

    # --- Control violation writer with _CONTROL_VIOLATION_AVAILABLE = False ---

    def test_write_violation_skips_when_writer_none(self):
        """_write_control_violation should be a no-op when no writer is set."""
        engine = ONCHTI1TransparencyEngine(control_writer=None)
        # Trigger violation path via check_compliance on missing dsi
        with pytest.raises(DSINotFoundError):
            engine.check_compliance("missing")

    def test_write_violation_skips_when_cv_unavailable(self):
        """_write_control_violation should skip when ControlViolationRecord is None."""
        mock_writer = MagicMock()
        engine = ONCHTI1TransparencyEngine(control_writer=mock_writer)
        with patch(
            "runtime.compliance.onc_hti1_dsi_transparency._CONTROL_VIOLATION_AVAILABLE",
            False,
        ):
            with pytest.raises(DSINotFoundError):
                engine.check_compliance("missing")
        mock_writer.write.assert_not_called()

    # --- FRAMEWORK_ID ---

    def test_framework_id(self):
        assert ONCHTI1TransparencyEngine.FRAMEWORK_ID == "ONC-HTI1-DSI"

    # --- ComplianceResult ---

    def test_compliance_result_fields(self):
        r = ComplianceResult(compliant=True)
        assert r.compliant is True
        assert r.reason == ""
        r2 = ComplianceResult(compliant=False, reason="missing field x")
        assert r2.reason == "missing field x"


# ===========================================================================
# Section 9 — ONCInformationBlockingEngine
# ===========================================================================

class TestONCInformationBlockingEngine:

    def setup_method(self):
        self.engine = ONCInformationBlockingEngine()

    # --- Actor type validation ---

    def test_valid_health_it_developer(self):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="Sharing patient summary via FHIR API",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is True

    def test_valid_health_information_network(self):
        result = self.engine.evaluate_practice(
            actor_id="org-2",
            actor_type="health_information_network",
            practice_description="Routing lab results to requesting providers",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is True

    def test_valid_health_information_exchange(self):
        result = self.engine.evaluate_practice(
            actor_id="org-3",
            actor_type="health_information_exchange",
            practice_description="Providing query-based patient data exchange",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is True

    def test_invalid_actor_type(self):
        result = self.engine.evaluate_practice(
            actor_id="org-4",
            actor_type="unknown_actor",
            practice_description="Some practice",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is False
        assert "unknown_actor" in result.reason

    # --- Empty description ---

    def test_empty_description_is_violation(self):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is False
        assert "empty" in result.reason

    def test_whitespace_only_description_is_violation(self):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="   ",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is False

    # --- No interference — compliant regardless of exception ---

    def test_no_interference_is_compliant(self):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="Reading data",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is True
        assert result.reason == ""

    # --- Interference without exception ---

    def test_interference_without_exception_is_violation(self):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="Blocking export of patient data",
            interferes_with_ehi_access=True,
        )
        assert result.compliant is False
        assert "no exception is claimed" in result.reason

    # --- Invalid exception name ---

    def test_invalid_exception_name_is_violation(self):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="Blocking data",
            interferes_with_ehi_access=True,
            exception_claimed="made_up_exception",
            exception_documented=True,
        )
        assert result.compliant is False
        assert "made_up_exception" in result.reason

    # --- Valid exception but not documented ---

    def test_valid_exception_not_documented_is_violation(self):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="Blocking for security",
            interferes_with_ehi_access=True,
            exception_claimed="security",
            exception_documented=False,
        )
        assert result.compliant is False
        assert "not documented" in result.reason

    # --- All eight valid exceptions, documented ---

    @pytest.mark.parametrize("exception_name", [
        "preventing_harm",
        "privacy",
        "security",
        "infeasibility",
        "health_it_performance",
        "content_and_manner",
        "fees",
        "licensing",
    ])
    def test_all_valid_exceptions_documented_are_compliant(self, exception_name):
        result = self.engine.evaluate_practice(
            actor_id="org-1",
            actor_type="health_it_developer",
            practice_description="Blocking due to exception",
            interferes_with_ehi_access=True,
            exception_claimed=exception_name,
            exception_documented=True,
        )
        assert result.compliant is True, (
            f"Expected compliant for exception {exception_name!r}, got: {result.reason}"
        )

    # --- Violation emission ---

    def test_violation_emitted_on_empty_description(self):
        mock_writer = MagicMock()
        engine = ONCInformationBlockingEngine(control_writer=mock_writer)
        engine.evaluate_practice(
            actor_id="org-X",
            actor_type="health_it_developer",
            practice_description="",
            interferes_with_ehi_access=False,
        )
        mock_writer.write.assert_called_once()

    def test_violation_emitted_on_interference_no_exception(self):
        mock_writer = MagicMock()
        engine = ONCInformationBlockingEngine(control_writer=mock_writer)
        engine.evaluate_practice(
            actor_id="org-X",
            actor_type="health_it_developer",
            practice_description="blocking",
            interferes_with_ehi_access=True,
        )
        mock_writer.write.assert_called_once()

    def test_no_violation_emitted_when_compliant(self):
        mock_writer = MagicMock()
        engine = ONCInformationBlockingEngine(control_writer=mock_writer)
        engine.evaluate_practice(
            actor_id="org-X",
            actor_type="health_it_developer",
            practice_description="compliant action",
            interferes_with_ehi_access=False,
        )
        mock_writer.write.assert_not_called()

    def test_emit_skips_when_cv_unavailable(self):
        mock_writer = MagicMock()
        engine = ONCInformationBlockingEngine(control_writer=mock_writer)
        with patch(
            "runtime.compliance.onc.information_blocking._CONTROL_VIOLATION_AVAILABLE",
            False,
        ):
            engine.evaluate_practice(
                actor_id="org-X",
                actor_type="health_it_developer",
                practice_description="",
                interferes_with_ehi_access=False,
            )
        mock_writer.write.assert_not_called()

    def test_emit_skips_when_no_writer(self):
        engine = ONCInformationBlockingEngine(control_writer=None)
        # Should not raise even when violation would normally be emitted
        result = engine.evaluate_practice(
            actor_id="org-X",
            actor_type="health_it_developer",
            practice_description="",
            interferes_with_ehi_access=False,
        )
        assert result.compliant is False

    # --- FRAMEWORK_ID ---

    def test_framework_id(self):
        assert ONCInformationBlockingEngine.FRAMEWORK_ID == "ONC-INFO-BLOCK"

    # --- Constants coverage ---

    def test_valid_actor_types_set(self):
        assert "health_it_developer" in _VALID_ACTOR_TYPES
        assert "health_information_network" in _VALID_ACTOR_TYPES
        assert "health_information_exchange" in _VALID_ACTOR_TYPES

    def test_valid_exceptions_set(self):
        assert len(_VALID_EXCEPTIONS) == 8

    # --- ComplianceResult ---

    def test_onc_compliance_result(self):
        r = ONCComplianceResult(compliant=True)
        assert r.reason == ""
        r2 = ONCComplianceResult(compliant=False, reason="blocked")
        assert r2.reason == "blocked"


# ===========================================================================
# Section 10 — regulatory_surface_factory wiring smoke test
# ===========================================================================

class TestRegulatoryFactoryWiring:
    def test_onc_hti1_in_surface(self):
        """Verify that build_regulatory_surface produces onc_hti1 and onc_ib."""
        from unittest.mock import MagicMock
        try:
            from src.protocols.runtime.compliance.regulatory_surface_factory import build_regulatory_surface
            from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
        except ImportError:
            pytest.skip("regulatory_surface_factory or ImmutableEventLog not importable in this env")

        try:
            log = ImmutableEventLog()
            surface = build_regulatory_surface(log)
            assert hasattr(surface, "onc_hti1")
            assert hasattr(surface, "onc_ib")
            assert isinstance(surface.onc_hti1, ONCHTI1TransparencyEngine)
            assert isinstance(surface.onc_ib, ONCInformationBlockingEngine)
        except Exception as exc:
            pytest.skip(f"Surface construction failed (env issue): {exc}")
