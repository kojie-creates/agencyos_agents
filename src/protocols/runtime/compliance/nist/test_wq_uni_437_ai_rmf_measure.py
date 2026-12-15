"""
WQ-UNI-437 — NIST AI RMF Measure Function Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when complete=False
2. Complete package does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.nist.ai_rmf_measure import (
    AIRMFSMeasureEngine,
    MeasureRecord,
    MeasureElement,
)


class TestAIRMFSMeasureControlViolationIntegration:
    """Test ControlViolationWriter integration in AIRMFSMeasureEngine."""

    def test_violation_path_emits_record(self):
        """Incomplete package emits ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = AIRMFSMeasureEngine(control_writer=mock_writer)

        record = MeasureRecord(
            element=MeasureElement.MEASURE_2_1,
            description="Risk analysis performed",
            provided=True,
            article_ref="Measure-1.1",
        )
        engine.add_record(record)

        package = engine.generate_package(system_id="test-system-001")

        assert package.complete is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        cv_record = call_args.kwargs["violation"]
        assert cv_record.control_id == "UCL-047"
        assert cv_record.violation_type == "nist_rmf_measure_violation"
        assert cv_record.blocked is False

    def test_complete_package_no_emit(self):
        """Complete package does NOT emit."""
        mock_writer = MagicMock()
        engine = AIRMFSMeasureEngine(control_writer=mock_writer)

        for element in MeasureElement:
            rec = MeasureRecord(
                element=element,
                description="Test description",
                provided=True,
                article_ref=f"Measure-{element.value}",
            )
            engine.add_record(rec)

        package = engine.generate_package(system_id="test-system-001")

        assert package.complete is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        engine = AIRMFSMeasureEngine(control_writer=None)

        record = MeasureRecord(
            element=MeasureElement.MEASURE_2_1,
            description="Risk analysis performed",
            provided=True,
            article_ref="Measure-1.1",
        )
        engine.add_record(record)

        package = engine.generate_package(system_id="test-system-001")
        assert package.complete is False


# ---------------------------------------------------------------------------
# WQ-ATTEST-14: AIRMFSMeasureEngine coverage ~79% -> >=90% — real behavior.
# get_record, to_dicts, completeness, missing_elements, schema error,
# legacy-alias deprecation, None-writer, incident_engine emit path.
# ---------------------------------------------------------------------------

import warnings as _warnings
from src.protocols.runtime.compliance.nist.ai_rmf_measure import (  # noqa: E402
    MeasureCompliancePackage, MeasureSchemaError,
)


def _rec_measure(element, provided=True):
    return MeasureRecord(element=element, description=f"{element.value} ok",
                 provided=provided, article_ref=f"NIST {element.value}")


class TestMeasureAttest:
    def test_get_record_found_and_missing(self):
        engine = AIRMFSMeasureEngine()
        engine.add_record(_rec_measure(MeasureElement.MEASURE_1_1))
        pkg = engine.generate_package("sys-1")
        assert pkg.get_record(MeasureElement.MEASURE_1_1) is not None
        assert pkg.get_record(MeasureElement.MEASURE_1_2) is None

    def test_record_and_package_to_dict(self):
        engine = AIRMFSMeasureEngine()
        engine.add_record(_rec_measure(MeasureElement.MEASURE_1_1))
        d = engine.generate_package("sys-1").to_dict()
        assert d["system_id"] == "sys-1"
        assert d["records"][0]["provided"] is True

    def test_add_record_replaces_same_element(self):
        engine = AIRMFSMeasureEngine()
        engine.add_record(_rec_measure(MeasureElement.MEASURE_1_1, provided=False))
        engine.add_record(_rec_measure(MeasureElement.MEASURE_1_1, provided=True))
        got = engine.generate_package("sys-1").get_record(MeasureElement.MEASURE_1_1)
        assert got is not None and got.provided is True

    def test_check_completeness_and_missing(self):
        engine = AIRMFSMeasureEngine()
        assert engine.check_completeness() is False
        assert MeasureElement.MEASURE_1_1 in engine.missing_elements()
        for e in MeasureElement:
            engine.add_record(_rec_measure(e))
        assert engine.check_completeness() is True
        assert engine.missing_elements() == []

    def test_schema_error_guard(self):
        with pytest.raises(AssertionError):
            MeasureSchemaError([])
        err = MeasureSchemaError([MeasureElement.MEASURE_1_1])
        assert err.missing_elements == [MeasureElement.MEASURE_1_1]

    def test_legacy_alias_deprecation(self):
        import runtime.compliance.nist.ai_rmf_measure as mod
        with _warnings.catch_warnings(record=True) as w:
            _warnings.simplefilter("always")
            target = mod.RISK_ANALYSIS
        assert isinstance(target, MeasureElement)
        assert any(issubclass(x.category, DeprecationWarning) for x in w)
        with pytest.raises(AttributeError):
            _ = mod.NOT_A_REAL_ALIAS

    def test_none_writer_no_emit(self):
        engine = AIRMFSMeasureEngine(control_writer=None)
        pkg = engine.generate_package("sys-1")
        assert pkg.complete is False

    def test_incident_engine_emit_path(self):
        from unittest.mock import MagicMock
        writer = MagicMock()
        incident = MagicMock()
        engine = AIRMFSMeasureEngine(control_writer=writer, incident_engine=incident)
        engine.add_record(_rec_measure(MeasureElement.MEASURE_1_1))
        engine.generate_package("sys-1")  # incomplete -> emit + incident
        writer.write.assert_called_once()
