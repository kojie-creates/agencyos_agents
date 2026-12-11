"""
Tests for WQ-UNI-093 — ONC HTI-1 AI/ML DSI Transparency Labeling.

Covers:
  - DSIType enum values
  - DSITransparencyLabel frozen dataclass construction and to_dict()
  - HTI1ComplianceStatus frozen dataclass construction and to_dict()
  - ONCHTI1TransparencyEngine.register_dsi()
  - ONCHTI1TransparencyEngine.get_label()
  - ONCHTI1TransparencyEngine.check_compliance() — compliant and non-compliant cases
  - ONCHTI1TransparencyEngine.list_non_compliant()
  - DSINotFoundError on unknown dsi_id
  - Re-registration (version update) overwrites prior label
  - Thread-safety smoke test
  - All required HTI-1 fields individually flagged when missing
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.onc_hti1_dsi_transparency import (
    DSINotFoundError,
    DSITransparencyLabel,
    DSIType,
    HTI1ComplianceStatus,
    ONCHTI1TransparencyEngine,
    _HTI1_REQUIRED_FIELDS,
    _check_label_compliance,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_label(
    dsi_id: str | None = None,
    dsi_name: str = "Test DSI",
    dsi_type: DSIType = DSIType.PREDICTIVE,
    developer: str = "Acme Health AI",
    funding_source: str = "NIH Grant R01AI123456",
    training_data_description: str = "De-identified EHR data from 2015-2022.",
    performance_metrics: dict | None = None,
    known_limitations: list | None = None,
    intended_use: str = "Risk stratification for sepsis in ICU adults.",
    version: str = "1.0.0",
    label_generated_at: str | None = None,
) -> DSITransparencyLabel:
    if dsi_id is None:
        dsi_id = str(uuid.uuid4())
    if performance_metrics is None:
        performance_metrics = {"auroc": 0.87, "sensitivity": 0.82, "specificity": 0.90}
    if known_limitations is None:
        known_limitations = ["Not validated in pediatric populations.", "Trained on US hospital data only."]
    if label_generated_at is None:
        label_generated_at = datetime.now(timezone.utc).isoformat()
    return DSITransparencyLabel(
        dsi_id=dsi_id,
        dsi_name=dsi_name,
        dsi_type=dsi_type,
        developer=developer,
        developer_contact="contact@acmeai.com",
        release_date="2024-01-01",
        update_frequency="quarterly",
        conflicts_of_interest="None declared.",
        commercial_interests="None.",
        funding_source=funding_source,
        training_data_description=training_data_description,
        training_data_dates="2015-2022",
        training_data_source="US academic medical centres",
        training_data_demographic_breakdown="Adult ICU patients, 18+",
        performance_metrics=performance_metrics,
        performance_metric_dates="2022",
        disaggregated_performance="Not disaggregated.",
        external_validation_results="Pending.",
        known_limitations=known_limitations,
        out_of_scope_uses="Paediatric populations.",
        safety_considerations="Not for autonomous decision-making.",
        intended_use=intended_use,
        target_population="Adult ICU patients",
        clinical_setting="ICU",
        faves_fair=True,
        faves_appropriate=True,
        faves_valid=True,
        faves_effective=True,
        faves_safe=True,
        risk_management_practices="Continuous monitoring protocol in place.",
        post_deployment_monitoring="Quarterly model drift review.",
        update_history=["v1.0.0 initial release"],
        significant_changes_log=["Initial deployment"],
        version=version,
        label_generated_at=label_generated_at,
    )


def _make_engine() -> ONCHTI1TransparencyEngine:
    return ONCHTI1TransparencyEngine()


# ---------------------------------------------------------------------------
# DSIType
# ---------------------------------------------------------------------------

class TestDSIType:
    def test_enum_values(self):
        assert DSIType.EVIDENCE_BASED.value == "evidence_based"
        assert DSIType.PREDICTIVE.value == "predictive"
        assert DSIType.WORKFLOW.value == "workflow"

    def test_all_three_members(self):
        members = {m.value for m in DSIType}
        assert members == {"evidence_based", "predictive", "workflow"}

    def test_is_str_subclass(self):
        assert isinstance(DSIType.PREDICTIVE, str)


# ---------------------------------------------------------------------------
# DSITransparencyLabel
# ---------------------------------------------------------------------------

class TestDSITransparencyLabel:
    def test_construction(self):
        label = _make_label(dsi_id="dsi-001")
        assert label.dsi_id == "dsi-001"
        assert label.dsi_type == DSIType.PREDICTIVE
        assert isinstance(label.performance_metrics, dict)
        assert isinstance(label.known_limitations, list)

    def test_frozen(self):
        label = _make_label()
        with pytest.raises((AttributeError, TypeError)):
            label.dsi_id = "mutated"  # type: ignore[misc]

    def test_to_dict_keys(self):
        label = _make_label(dsi_id="dsi-002")
        d = label.to_dict()
        expected_keys = {
            "dsi_id", "dsi_name", "dsi_type", "developer", "developer_contact",
            "release_date", "update_frequency", "conflicts_of_interest",
            "commercial_interests", "funding_source", "training_data_description",
            "training_data_dates", "training_data_source",
            "training_data_demographic_breakdown", "performance_metrics",
            "performance_metric_dates", "disaggregated_performance",
            "external_validation_results", "known_limitations", "out_of_scope_uses",
            "safety_considerations", "intended_use", "target_population",
            "clinical_setting", "faves_fair", "faves_appropriate", "faves_valid",
            "faves_effective", "faves_safe", "risk_management_practices",
            "post_deployment_monitoring", "update_history", "significant_changes_log",
            "version", "label_generated_at",
        }
        assert set(d.keys()) == expected_keys

    def test_to_dict_dsi_type_is_string(self):
        label = _make_label(dsi_type=DSIType.EVIDENCE_BASED)
        d = label.to_dict()
        assert d["dsi_type"] == "evidence_based"
        assert isinstance(d["dsi_type"], str)

    def test_to_dict_known_limitations_is_list(self):
        label = _make_label(known_limitations=["Limitation A"])
        d = label.to_dict()
        assert isinstance(d["known_limitations"], list)


# ---------------------------------------------------------------------------
# HTI1ComplianceStatus
# ---------------------------------------------------------------------------

class TestHTI1ComplianceStatus:
    def test_construction_compliant(self):
        status = HTI1ComplianceStatus(
            dsi_id="dsi-001",
            label_complete=True,
            missing_fields=[],
            compliant=True,
        )
        assert status.compliant is True
        assert status.label_complete is True
        assert status.missing_fields == []

    def test_construction_non_compliant(self):
        status = HTI1ComplianceStatus(
            dsi_id="dsi-002",
            label_complete=False,
            missing_fields=["developer", "funding_source"],
            compliant=False,
        )
        assert status.compliant is False
        assert "developer" in status.missing_fields

    def test_frozen(self):
        status = HTI1ComplianceStatus(
            dsi_id="x", label_complete=True, missing_fields=[], compliant=True
        )
        with pytest.raises((AttributeError, TypeError)):
            status.compliant = False  # type: ignore[misc]

    def test_to_dict_keys(self):
        status = HTI1ComplianceStatus(
            dsi_id="dsi-003", label_complete=True, missing_fields=[], compliant=True
        )
        d = status.to_dict()
        assert set(d.keys()) == {"dsi_id", "label_complete", "missing_fields", "compliant"}

    def test_to_dict_missing_fields_is_list(self):
        status = HTI1ComplianceStatus(
            dsi_id="dsi-004", label_complete=False,
            missing_fields=["developer"], compliant=False
        )
        d = status.to_dict()
        assert isinstance(d["missing_fields"], list)


# ---------------------------------------------------------------------------
# _check_label_compliance (unit)
# ---------------------------------------------------------------------------

class TestCheckLabelCompliance:
    def test_fully_compliant(self):
        label = _make_label()
        status = _check_label_compliance(label)
        assert status.compliant is True
        assert status.label_complete is True
        assert status.missing_fields == []

    def test_missing_developer(self):
        label = _make_label(developer="")
        status = _check_label_compliance(label)
        assert not status.compliant
        assert "developer" in status.missing_fields

    def test_missing_funding_source(self):
        label = _make_label(funding_source="")
        status = _check_label_compliance(label)
        assert "funding_source" in status.missing_fields

    def test_missing_training_data_description(self):
        label = _make_label(training_data_description="")
        status = _check_label_compliance(label)
        assert "training_data_description" in status.missing_fields

    def test_empty_performance_metrics(self):
        label = _make_label(performance_metrics={})
        status = _check_label_compliance(label)
        assert "performance_metrics" in status.missing_fields

    def test_empty_known_limitations(self):
        label = _make_label(known_limitations=[])
        status = _check_label_compliance(label)
        assert "known_limitations" in status.missing_fields

    def test_missing_intended_use(self):
        label = _make_label(intended_use="")
        status = _check_label_compliance(label)
        assert "intended_use" in status.missing_fields

    def test_all_required_fields_covered(self):
        """Each field in _HTI1_REQUIRED_FIELDS matches the full 31-field ONC HTI-1 schema."""
        assert len(_HTI1_REQUIRED_FIELDS) == 31
        assert "developer" in _HTI1_REQUIRED_FIELDS
        assert "funding_source" in _HTI1_REQUIRED_FIELDS
        assert "training_data_description" in _HTI1_REQUIRED_FIELDS
        assert "performance_metrics" in _HTI1_REQUIRED_FIELDS
        assert "known_limitations" in _HTI1_REQUIRED_FIELDS
        assert "intended_use" in _HTI1_REQUIRED_FIELDS

    def test_multiple_missing_reported_together(self):
        label = _make_label(developer="", funding_source="", intended_use="")
        status = _check_label_compliance(label)
        assert not status.compliant
        assert "developer" in status.missing_fields
        assert "funding_source" in status.missing_fields
        assert "intended_use" in status.missing_fields
        assert len(status.missing_fields) == 3


# ---------------------------------------------------------------------------
# ONCHTI1TransparencyEngine
# ---------------------------------------------------------------------------

class TestONCHTI1TransparencyEngine:

    # --- register_dsi ---

    def test_register_returns_dsi_id(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-reg-001")
        result = engine.register_dsi(label)
        assert result == "dsi-reg-001"

    def test_register_multiple_dsls(self):
        engine = _make_engine()
        ids = ["dsi-a", "dsi-b", "dsi-c"]
        for dsi_id in ids:
            engine.register_dsi(_make_label(dsi_id=dsi_id))
        for dsi_id in ids:
            assert engine.get_label(dsi_id).dsi_id == dsi_id

    def test_re_registration_overwrites(self):
        engine = _make_engine()
        label_v1 = _make_label(dsi_id="dsi-ver", version="1.0.0")
        label_v2 = _make_label(dsi_id="dsi-ver", version="2.0.0")
        engine.register_dsi(label_v1)
        engine.register_dsi(label_v2)
        retrieved = engine.get_label("dsi-ver")
        assert retrieved.version == "2.0.0"

    # --- get_label ---

    def test_get_label_returns_registered(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-get-001")
        engine.register_dsi(label)
        retrieved = engine.get_label("dsi-get-001")
        assert retrieved == label

    def test_get_label_unknown_raises(self):
        engine = _make_engine()
        with pytest.raises(DSINotFoundError) as exc_info:
            engine.get_label("nonexistent-dsi")
        assert "nonexistent-dsi" in str(exc_info.value)

    def test_dsi_not_found_error_attributes(self):
        engine = _make_engine()
        try:
            engine.get_label("missing-id")
        except DSINotFoundError as e:
            assert e.dsi_id == "missing-id"
        else:
            pytest.fail("DSINotFoundError not raised")

    # --- check_compliance ---

    def test_check_compliance_compliant(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-comp-001")
        engine.register_dsi(label)
        status = engine.check_compliance("dsi-comp-001")
        assert status.compliant is True
        assert status.missing_fields == []
        assert status.dsi_id == "dsi-comp-001"

    def test_check_compliance_non_compliant(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-nc-001", developer="", funding_source="")
        engine.register_dsi(label)
        status = engine.check_compliance("dsi-nc-001")
        assert status.compliant is False
        assert "developer" in status.missing_fields
        assert "funding_source" in status.missing_fields

    def test_check_compliance_unknown_raises(self):
        engine = _make_engine()
        with pytest.raises(DSINotFoundError):
            engine.check_compliance("no-such-dsi")

    def test_check_compliance_empty_performance_metrics(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-pm-empty", performance_metrics={})
        engine.register_dsi(label)
        status = engine.check_compliance("dsi-pm-empty")
        assert not status.compliant
        assert "performance_metrics" in status.missing_fields

    def test_check_compliance_empty_known_limitations(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-kl-empty", known_limitations=[])
        engine.register_dsi(label)
        status = engine.check_compliance("dsi-kl-empty")
        assert not status.compliant
        assert "known_limitations" in status.missing_fields

    # --- list_non_compliant ---

    def test_list_non_compliant_empty_registry(self):
        engine = _make_engine()
        result = engine.list_non_compliant()
        assert result == []

    def test_list_non_compliant_all_compliant(self):
        engine = _make_engine()
        for i in range(3):
            engine.register_dsi(_make_label(dsi_id=f"dsi-ok-{i}"))
        result = engine.list_non_compliant()
        assert result == []

    def test_list_non_compliant_identifies_bad(self):
        engine = _make_engine()
        engine.register_dsi(_make_label(dsi_id="dsi-good"))
        engine.register_dsi(_make_label(dsi_id="dsi-bad", developer=""))
        result = engine.list_non_compliant()
        assert "dsi-bad" in result
        assert "dsi-good" not in result

    def test_list_non_compliant_multiple_bad(self):
        engine = _make_engine()
        bad_ids = ["dsi-bad-1", "dsi-bad-2"]
        for bid in bad_ids:
            engine.register_dsi(_make_label(dsi_id=bid, funding_source=""))
        engine.register_dsi(_make_label(dsi_id="dsi-good-1"))
        result = engine.list_non_compliant()
        assert set(bad_ids).issubset(set(result))
        assert "dsi-good-1" not in result

    # --- DSI type variants ---

    def test_evidence_based_dsi_type(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-eb", dsi_type=DSIType.EVIDENCE_BASED)
        engine.register_dsi(label)
        retrieved = engine.get_label("dsi-eb")
        assert retrieved.dsi_type == DSIType.EVIDENCE_BASED

    def test_workflow_dsi_type(self):
        engine = _make_engine()
        label = _make_label(dsi_id="dsi-wf", dsi_type=DSIType.WORKFLOW)
        engine.register_dsi(label)
        retrieved = engine.get_label("dsi-wf")
        assert retrieved.dsi_type == DSIType.WORKFLOW

    # --- Framework ID ---

    def test_framework_id(self):
        engine = _make_engine()
        assert engine.FRAMEWORK_ID == "ONC-HTI1-DSI"

    # --- Thread safety smoke test ---

    def test_thread_safe_registration(self):
        engine = _make_engine()
        errors: list[Exception] = []

        def register(i: int) -> None:
            try:
                label = _make_label(dsi_id=f"dsi-thread-{i}")
                engine.register_dsi(label)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=register, args=(i,)) for i in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        # All 50 should be registered
        for i in range(50):
            engine.get_label(f"dsi-thread-{i}")

    def test_thread_safe_list_non_compliant(self):
        engine = _make_engine()
        # Register a mix of compliant and non-compliant
        for i in range(20):
            compliant = i % 2 == 0
            label = _make_label(
                dsi_id=f"dsi-ts-{i}",
                developer="" if not compliant else "Dev Corp",
            )
            engine.register_dsi(label)

        errors: list[Exception] = []
        results: list[list[str]] = []

        def list_nc() -> None:
            try:
                results.append(engine.list_non_compliant())
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=list_nc) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        # Each call should return 10 non-compliant (odd indices)
        for r in results:
            assert len(r) == 10


# ---------------------------------------------------------------------------
# WQ-ATTEST-25: onc_hti1 80% -> >=90% — registries, evaluate facade,
# _write_control_violation under a control_writer.
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.onc_hti1_dsi_transparency import (  # noqa: E402
    FAVESEvaluation, ExternalValidationRecord, DSIUpdateEntry,
)


class TestONCHTI1Attest:
    def test_faves_register_and_get(self):
        eng = ONCHTI1TransparencyEngine()
        ev = FAVESEvaluation(dsi_id="d1", fair=True, appropriate=True, valid=True,
                             effective=True, safe=True,
                             evaluated_at=datetime.now(timezone.utc).isoformat())
        assert eng.register_faves(ev) == "d1"
        assert eng.get_faves("d1") is ev
        assert eng.get_faves("missing") is None

    def test_validation_records_add_and_get(self):
        eng = ONCHTI1TransparencyEngine()
        rec = ExternalValidationRecord(record_id="r1", dsi_id="d1", validator_name="Lab",
                                       validation_date="2024-01-01", validation_type="external",
                                       outcome="pass", report_url="http://x")
        assert eng.add_validation_record(rec) == "r1"
        got = eng.get_validation_records("d1")
        assert len(got) == 1 and got[0].record_id == "r1"
        assert eng.get_validation_records("none") == []

    def test_update_history_add_and_get(self):
        eng = ONCHTI1TransparencyEngine()
        e = DSIUpdateEntry(entry_id="e1", dsi_id="d1", version="1.1",
                           updated_at="2024-02-01", change_summary="tuned", significant=True)
        assert eng.add_update_entry(e) == "e1"
        hist = eng.get_update_history("d1")
        assert len(hist) == 1 and hist[0].entry_id == "e1"
        assert eng.get_update_history("none") == []

    def test_evaluate_facade_compliant_noncompliant_notfound(self):
        eng = ONCHTI1TransparencyEngine()
        label = _make_label(dsi_id="ok-1")
        eng.register_dsi(label)
        ok = eng.evaluate("ok-1")
        assert ok.compliant is True
        # not found
        nf = eng.evaluate("does-not-exist")
        assert nf.compliant is False and "not found" in nf.reason

    def test_check_compliance_not_found_emits_violation(self):
        from unittest.mock import MagicMock
        writer = MagicMock()
        eng = ONCHTI1TransparencyEngine(control_writer=writer)
        # unregistered dsi -> DSINotFoundError + UCL violation emitted before re-raise
        with pytest.raises(DSINotFoundError):
            eng.check_compliance("never-registered")
        assert writer.write.called
        violation = writer.write.call_args.kwargs["violation"]
        assert violation.control_id == "ONC-HTI1-DSI"
        assert violation.rule_id == "hti1-dsi-not-found"

    def test_evaluate_facade_noncompliant_reason(self):
        eng = ONCHTI1TransparencyEngine()
        bad = _make_label(dsi_id="bad-1", intended_use="")
        eng.register_dsi(bad)
        res = eng.evaluate("bad-1")
        assert res.compliant is False
        assert "missing fields" in res.reason
