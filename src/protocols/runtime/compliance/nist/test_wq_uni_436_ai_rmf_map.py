"""
WQ-UNI-436 — NIST AI RMF Map Function Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when complete=False
2. Complete package does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.nist.ai_rmf_map import (
    AIRMFSMapEngine,
    MapRecord,
    MapElement,
)


class TestAIRMFSMapControlViolationIntegration:
    """Test ControlViolationWriter integration in AIRMFSMapEngine."""

    def test_violation_path_emits_record(self):
        """Incomplete package emits ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = AIRMFSMapEngine(control_writer=mock_writer)

        record = MapRecord(
            element=MapElement.MAP_1_1,
            description="Context established for AI system",
            provided=True,
            article_ref="Map-1.1",
        )
        engine.add_record(record)

        package = engine.generate_package(system_id="test-system-001")

        assert package.complete is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        cv_record = call_args.kwargs["violation"]
        assert cv_record.control_id == "UCL-046"
        assert cv_record.violation_type == "nist_rmf_map_violation"
        assert cv_record.blocked is False

    def test_complete_package_no_emit(self):
        """Complete package does NOT emit."""
        mock_writer = MagicMock()
        engine = AIRMFSMapEngine(control_writer=mock_writer)

        for element in MapElement:
            rec = MapRecord(
                element=element,
                description="Test description",
                provided=True,
                article_ref=f"Map-{element.value}",
            )
            engine.add_record(rec)

        package = engine.generate_package(system_id="test-system-001")

        assert package.complete is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        engine = AIRMFSMapEngine(control_writer=None)

        record = MapRecord(
            element=MapElement.MAP_1_1,
            description="Context established",
            provided=True,
            article_ref="Map-1.1",
        )
        engine.add_record(record)

        package = engine.generate_package(system_id="test-system-001")
        assert package.complete is False


# ---------------------------------------------------------------------------
# WQ-ATTEST-14: AIRMFSMapEngine coverage ~79% -> >=90% — real behavior.
# get_record, to_dicts, completeness, missing_elements, schema error,
# legacy-alias deprecation, None-writer, incident_engine emit path.
# ---------------------------------------------------------------------------

import warnings as _warnings
from src.protocols.runtime.compliance.nist.ai_rmf_map import (  # noqa: E402
    MapCompliancePackage, MapSchemaError,
)


def _rec_map(element, provided=True):
    return MapRecord(element=element, description=f"{element.value} ok",
                 provided=provided, article_ref=f"NIST {element.value}")


class TestMapAttest:
    def test_get_record_found_and_missing(self):
        engine = AIRMFSMapEngine()
        engine.add_record(_rec_map(MapElement.MAP_1_1))
        pkg = engine.generate_package("sys-1")
        assert pkg.get_record(MapElement.MAP_1_1) is not None
        assert pkg.get_record(MapElement.MAP_1_2) is None

    def test_record_and_package_to_dict(self):
        engine = AIRMFSMapEngine()
        engine.add_record(_rec_map(MapElement.MAP_1_1))
        d = engine.generate_package("sys-1").to_dict()
        assert d["system_id"] == "sys-1"
        assert d["records"][0]["provided"] is True

    def test_add_record_replaces_same_element(self):
        engine = AIRMFSMapEngine()
        engine.add_record(_rec_map(MapElement.MAP_1_1, provided=False))
        engine.add_record(_rec_map(MapElement.MAP_1_1, provided=True))
        got = engine.generate_package("sys-1").get_record(MapElement.MAP_1_1)
        assert got is not None and got.provided is True

    def test_check_completeness_and_missing(self):
        engine = AIRMFSMapEngine()
        assert engine.check_completeness() is False
        assert MapElement.MAP_1_1 in engine.missing_elements()
        for e in MapElement:
            engine.add_record(_rec_map(e))
        assert engine.check_completeness() is True
        assert engine.missing_elements() == []

    def test_schema_error_guard(self):
        with pytest.raises(AssertionError):
            MapSchemaError([])
        err = MapSchemaError([MapElement.MAP_1_1])
        assert err.missing_elements == [MapElement.MAP_1_1]

    def test_legacy_alias_deprecation(self):
        import runtime.compliance.nist.ai_rmf_map as mod
        with _warnings.catch_warnings(record=True) as w:
            _warnings.simplefilter("always")
            target = mod.CONTEXT_ESTABLISHMENT
        assert isinstance(target, MapElement)
        assert any(issubclass(x.category, DeprecationWarning) for x in w)
        with pytest.raises(AttributeError):
            _ = mod.NOT_A_REAL_ALIAS

    def test_none_writer_no_emit(self):
        engine = AIRMFSMapEngine(control_writer=None)
        pkg = engine.generate_package("sys-1")
        assert pkg.complete is False

    def test_incident_engine_emit_path(self):
        from unittest.mock import MagicMock
        writer = MagicMock()
        incident = MagicMock()
        engine = AIRMFSMapEngine(control_writer=writer, incident_engine=incident)
        engine.add_record(_rec_map(MapElement.MAP_1_1))
        engine.generate_package("sys-1")  # incomplete -> emit + incident
        writer.write.assert_called_once()
