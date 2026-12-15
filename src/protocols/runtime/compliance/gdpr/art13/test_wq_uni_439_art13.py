"""
WQ-UNI-439 — GDPR Art 13 Transparency Disclosure Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when complete=False
2. Complete package does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.gdpr.art13.engine import (
    GDPRArt13Engine,
    Art13Record,
    Art13Element,
)


class TestGDPRArt13ControlViolationIntegration:
    """Test ControlViolationWriter integration in GDPRArt13Engine."""

    def test_violation_path_emits_record(self):
        """Incomplete package emits ControlViolationRecord."""
        mock_writer = MagicMock()
        engine = GDPRArt13Engine(control_writer=mock_writer)

        record = Art13Record(
            element=Art13Element.IDENTITY_OF_CONTROLLER,
            description="Controller identity disclosed",
            provided=True,
            article_ref="Art. 13(1)(a)",
        )
        engine.add_record(record)

        package = engine.generate_package(system_id="test-system-001")

        assert package.complete is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        cv_record = call_args.kwargs["violation"]
        assert cv_record.control_id == "UCL-049"
        assert cv_record.violation_type == "gdpr_art13_transparency_violation"
        assert cv_record.blocked is False

    def test_complete_package_no_emit(self):
        """Complete package does NOT emit."""
        mock_writer = MagicMock()
        engine = GDPRArt13Engine(control_writer=mock_writer)

        for element in Art13Element:
            rec = Art13Record(
                element=element,
                description="Test description",
                provided=True,
                article_ref=f"Art. 13(1)({element.value})",
            )
            engine.add_record(rec)

        package = engine.generate_package(system_id="test-system-001")

        assert package.complete is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        engine = GDPRArt13Engine(control_writer=None)

        record = Art13Record(
            element=Art13Element.IDENTITY_OF_CONTROLLER,
            description="Controller identity disclosed",
            provided=True,
            article_ref="Art. 13(1)(a)",
        )
        engine.add_record(record)

        package = engine.generate_package(system_id="test-system-001")
        assert package.complete is False


# ---------------------------------------------------------------------------
# WQ-ATTEST-12: GDPRArt13Engine coverage 79% -> >=90% — real behavior.
# add_record replace, get_record, to_dicts, completeness, missing, schema error.
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.gdpr.art13.engine import (  # noqa: E402
    Art13TransparencyPackage, Art13SchemaError,
)


def _rec(element, provided=True):
    return Art13Record(element=element, description=f"{element.value} disclosed",
                       provided=provided, article_ref=f"Art. 13 {element.value}")


class TestArt13Attest:
    def test_add_record_replaces_same_element(self):
        engine = GDPRArt13Engine()
        engine.add_record(_rec(Art13Element.LEGAL_BASIS, provided=False))
        engine.add_record(_rec(Art13Element.LEGAL_BASIS, provided=True))
        pkg = engine.generate_package("sys-1")
        got = pkg.get_record(Art13Element.LEGAL_BASIS)
        assert got is not None and got.provided is True

    def test_get_record_found_and_missing(self):
        engine = GDPRArt13Engine()
        engine.add_record(_rec(Art13Element.LEGAL_BASIS))
        pkg = engine.generate_package("sys-1")
        assert pkg.get_record(Art13Element.LEGAL_BASIS) is not None
        assert pkg.get_record(Art13Element.SOURCE_OF_DATA) is None

    def test_record_and_package_to_dict(self):
        engine = GDPRArt13Engine()
        engine.add_record(_rec(Art13Element.LEGAL_BASIS))
        pkg = engine.generate_package("sys-1")
        d = pkg.to_dict()
        assert d["system_id"] == "sys-1"
        assert d["records"][0]["element"] == "legal_basis"
        assert d["records"][0]["provided"] is True

    def test_check_completeness_and_missing_elements(self):
        engine = GDPRArt13Engine()
        assert engine.check_completeness() is False
        assert Art13Element.LEGAL_BASIS in engine.missing_elements()
        for e in Art13Element:
            engine.add_record(_rec(e))
        assert engine.check_completeness() is True
        assert engine.missing_elements() == []

    def test_schema_error_requires_missing_elements(self):
        # Constructing with empty list is itself an error (assertion guard)
        with pytest.raises(AssertionError):
            Art13SchemaError([])
        # Valid construction carries the missing element list
        err = Art13SchemaError([Art13Element.LEGAL_BASIS])
        assert err.missing_elements == [Art13Element.LEGAL_BASIS]
