"""
Tests for WQ-UNI-088 — ART-13 Transparency & Instructions for Use.

Covers:
  - TransparencyElement enum completeness
  - InstructionsForUseRecord frozen dataclass construction and to_dict
  - ART13TransparencyPackage frozen dataclass construction, get_record, to_dict
  - ART13TransparencyEngine.add_instruction
  - ART13TransparencyEngine.generate_package (complete and incomplete)
  - ART13TransparencyEngine.check_completeness
  - ART13TransparencyEngine.missing_elements
  - ART13SchemaError construction and attributes
  - Element replacement semantics (latest value wins)
  - provided=False records do not contribute to completeness
"""

# WQ-UNI-088

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art13_transparency import (
    ART13SchemaError,
    ART13TransparencyEngine,
    ART13TransparencyPackage,
    InstructionsForUseRecord,
    TransparencyElement,
    _ALL_ELEMENTS,
    _evaluate_completeness,
    _find_missing,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_record(
    element: TransparencyElement,
    provided: bool = True,
    description: str = "Test description.",
    article_ref: str = "Art. 13(3)(a)",
) -> InstructionsForUseRecord:
    return InstructionsForUseRecord(
        element=element,
        description=description,
        provided=provided,
        article_ref=article_ref,
    )


def _all_records(provided: bool = True) -> list[InstructionsForUseRecord]:
    """Return one record per TransparencyElement."""
    refs = {
        TransparencyElement.INTENDED_PURPOSE: "Art. 13(3)(a)",
        TransparencyElement.CAPABILITIES: "Art. 13(3)(b)",
        TransparencyElement.LIMITATIONS: "Art. 13(3)(b)(i)",
        TransparencyElement.HUMAN_OVERSIGHT_MEASURES: "Art. 13(3)(d)",
        TransparencyElement.ACCURACY_LEVELS: "Art. 13(3)(b)(ii)",
        TransparencyElement.KNOWN_RISKS: "Art. 13(3)(b)(iii)",
        TransparencyElement.TECHNICAL_MEASURES: "Art. 13(3)(e)",
    }
    return [
        InstructionsForUseRecord(
            element=e,
            description=f"Description for {e.value}.",
            provided=provided,
            article_ref=refs[e],
        )
        for e in TransparencyElement
    ]


# ---------------------------------------------------------------------------
# TransparencyElement
# ---------------------------------------------------------------------------

class TestTransparencyElement:
    def test_all_required_elements_present(self) -> None:
        values = {e.value for e in TransparencyElement}
        assert "intended_purpose" in values
        assert "capabilities" in values
        assert "limitations" in values
        assert "human_oversight_measures" in values
        assert "accuracy_levels" in values
        assert "known_risks" in values
        assert "technical_measures" in values

    def test_element_count(self) -> None:
        assert len(list(TransparencyElement)) == 7

    def test_all_elements_frozenset_matches_enum(self) -> None:
        assert _ALL_ELEMENTS == frozenset(TransparencyElement)

    def test_str_values(self) -> None:
        assert TransparencyElement.INTENDED_PURPOSE == "intended_purpose"
        assert TransparencyElement.HUMAN_OVERSIGHT_MEASURES == "human_oversight_measures"


# ---------------------------------------------------------------------------
# InstructionsForUseRecord
# ---------------------------------------------------------------------------

class TestInstructionsForUseRecord:
    def test_construction(self) -> None:
        r = _make_record(TransparencyElement.CAPABILITIES)
        assert r.element == TransparencyElement.CAPABILITIES
        assert r.description == "Test description."
        assert r.provided is True
        assert r.article_ref == "Art. 13(3)(a)"

    def test_frozen(self) -> None:
        r = _make_record(TransparencyElement.LIMITATIONS)
        with pytest.raises(Exception):
            r.provided = False  # type: ignore[misc]

    def test_to_dict(self) -> None:
        r = InstructionsForUseRecord(
            element=TransparencyElement.KNOWN_RISKS,
            description="Risk of bias.",
            provided=True,
            article_ref="Art. 13(3)(b)(iii)",
        )
        d = r.to_dict()
        assert d["element"] == "known_risks"
        assert d["description"] == "Risk of bias."
        assert d["provided"] is True
        assert d["article_ref"] == "Art. 13(3)(b)(iii)"

    def test_provided_false(self) -> None:
        r = _make_record(TransparencyElement.ACCURACY_LEVELS, provided=False)
        assert r.provided is False
        assert r.to_dict()["provided"] is False


# ---------------------------------------------------------------------------
# ART13TransparencyPackage
# ---------------------------------------------------------------------------

class TestART13TransparencyPackage:
    def _make_package(self, complete: bool = True) -> ART13TransparencyPackage:
        instructions = tuple(_all_records(provided=complete))
        return ART13TransparencyPackage(
            system_id="sys-001",
            instructions=instructions,
            complete=complete,
            generated_at="2026-04-14T00:00:00+00:00",
        )

    def test_construction(self) -> None:
        pkg = self._make_package(complete=True)
        assert pkg.system_id == "sys-001"
        assert pkg.complete is True
        assert len(pkg.instructions) == 7

    def test_frozen(self) -> None:
        pkg = self._make_package()
        with pytest.raises(Exception):
            pkg.complete = False  # type: ignore[misc]

    def test_get_record_found(self) -> None:
        pkg = self._make_package()
        r = pkg.get_record(TransparencyElement.CAPABILITIES)
        assert r is not None
        assert r.element == TransparencyElement.CAPABILITIES

    def test_get_record_not_found(self) -> None:
        pkg = ART13TransparencyPackage(
            system_id="sys-002",
            instructions=(),
            complete=False,
            generated_at="2026-04-14T00:00:00+00:00",
        )
        assert pkg.get_record(TransparencyElement.LIMITATIONS) is None

    def test_to_dict(self) -> None:
        pkg = self._make_package(complete=True)
        d = pkg.to_dict()
        assert d["system_id"] == "sys-001"
        assert d["complete"] is True
        assert len(d["instructions"]) == 7
        assert "generated_at" in d

    def test_incomplete_package_to_dict(self) -> None:
        pkg = ART13TransparencyPackage(
            system_id="sys-003",
            instructions=(),
            complete=False,
            generated_at="2026-04-14T00:00:00+00:00",
        )
        d = pkg.to_dict()
        assert d["complete"] is False
        assert d["instructions"] == []


# ---------------------------------------------------------------------------
# ART13SchemaError
# ---------------------------------------------------------------------------

class TestART13SchemaError:
    def test_construction(self) -> None:
        err = ART13SchemaError([TransparencyElement.LIMITATIONS])
        assert TransparencyElement.LIMITATIONS in err.missing_elements
        assert "limitations" in str(err)

    def test_multiple_missing(self) -> None:
        missing = [TransparencyElement.CAPABILITIES, TransparencyElement.KNOWN_RISKS]
        err = ART13SchemaError(missing)
        assert len(err.missing_elements) == 2
        assert "capabilities" in str(err)
        assert "known_risks" in str(err)

    def test_empty_list_raises(self) -> None:
        with pytest.raises(AssertionError):
            ART13SchemaError([])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

class TestInternalHelpers:
    def test_evaluate_completeness_all_provided(self) -> None:
        records = tuple(_all_records(provided=True))
        assert _evaluate_completeness(records) is True

    def test_evaluate_completeness_none_provided(self) -> None:
        records = tuple(_all_records(provided=False))
        assert _evaluate_completeness(records) is False

    def test_evaluate_completeness_partial(self) -> None:
        records = (
            _make_record(TransparencyElement.INTENDED_PURPOSE, provided=True),
            _make_record(TransparencyElement.CAPABILITIES, provided=False),
        )
        assert _evaluate_completeness(records) is False

    def test_find_missing_all_present(self) -> None:
        records = tuple(_all_records(provided=True))
        assert _find_missing(records) == []

    def test_find_missing_none_present(self) -> None:
        missing = _find_missing(())
        assert set(missing) == set(TransparencyElement)

    def test_find_missing_partial(self) -> None:
        records = (
            _make_record(TransparencyElement.INTENDED_PURPOSE, provided=True),
            _make_record(TransparencyElement.LIMITATIONS, provided=True),
        )
        missing = _find_missing(records)
        assert TransparencyElement.INTENDED_PURPOSE not in missing
        assert TransparencyElement.LIMITATIONS not in missing
        assert TransparencyElement.CAPABILITIES in missing

    def test_provided_false_counted_as_missing(self) -> None:
        records = (
            _make_record(TransparencyElement.CAPABILITIES, provided=False),
        )
        missing = _find_missing(records)
        assert TransparencyElement.CAPABILITIES in missing


# ---------------------------------------------------------------------------
# ART13TransparencyEngine
# ---------------------------------------------------------------------------

class TestART13TransparencyEngine:
    def test_empty_engine_not_complete(self) -> None:
        engine = ART13TransparencyEngine()
        assert engine.check_completeness() is False

    def test_empty_engine_all_missing(self) -> None:
        engine = ART13TransparencyEngine()
        missing = engine.missing_elements()
        assert set(missing) == set(TransparencyElement)

    def test_add_single_instruction(self) -> None:
        engine = ART13TransparencyEngine()
        r = _make_record(TransparencyElement.INTENDED_PURPOSE)
        engine.add_instruction(r)
        missing = engine.missing_elements()
        assert TransparencyElement.INTENDED_PURPOSE not in missing

    def test_add_all_instructions_complete(self) -> None:
        engine = ART13TransparencyEngine()
        for r in _all_records(provided=True):
            engine.add_instruction(r)
        assert engine.check_completeness() is True
        assert engine.missing_elements() == []

    def test_add_all_provided_false_not_complete(self) -> None:
        engine = ART13TransparencyEngine()
        for r in _all_records(provided=False):
            engine.add_instruction(r)
        assert engine.check_completeness() is False
        assert len(engine.missing_elements()) == 7

    def test_replacement_semantics_latest_wins(self) -> None:
        engine = ART13TransparencyEngine()
        r1 = _make_record(TransparencyElement.CAPABILITIES, provided=False)
        r2 = _make_record(TransparencyElement.CAPABILITIES, provided=True)
        engine.add_instruction(r1)
        engine.add_instruction(r2)
        # Only one record for CAPABILITIES, and it should be provided=True
        missing = engine.missing_elements()
        assert TransparencyElement.CAPABILITIES not in missing

    def test_replacement_semantics_overwrite_to_false(self) -> None:
        engine = ART13TransparencyEngine()
        r1 = _make_record(TransparencyElement.LIMITATIONS, provided=True)
        r2 = _make_record(TransparencyElement.LIMITATIONS, provided=False)
        engine.add_instruction(r1)
        engine.add_instruction(r2)
        missing = engine.missing_elements()
        assert TransparencyElement.LIMITATIONS in missing

    def test_generate_package_complete(self) -> None:
        engine = ART13TransparencyEngine()
        for r in _all_records(provided=True):
            engine.add_instruction(r)
        pkg = engine.generate_package("system-alpha")
        assert pkg.system_id == "system-alpha"
        assert pkg.complete is True
        assert len(pkg.instructions) == 7
        assert pkg.generated_at  # non-empty ISO8601 timestamp

    def test_generate_package_incomplete(self) -> None:
        engine = ART13TransparencyEngine()
        engine.add_instruction(_make_record(TransparencyElement.INTENDED_PURPOSE))
        pkg = engine.generate_package("system-beta")
        assert pkg.complete is False
        assert pkg.system_id == "system-beta"

    def test_generate_package_system_id_preserved(self) -> None:
        engine = ART13TransparencyEngine()
        pkg = engine.generate_package("unique-system-id-xyz")
        assert pkg.system_id == "unique-system-id-xyz"

    def test_generate_package_get_record(self) -> None:
        engine = ART13TransparencyEngine()
        for r in _all_records(provided=True):
            engine.add_instruction(r)
        pkg = engine.generate_package("sys-get-record")
        r = pkg.get_record(TransparencyElement.HUMAN_OVERSIGHT_MEASURES)
        assert r is not None
        assert r.element == TransparencyElement.HUMAN_OVERSIGHT_MEASURES
        assert r.provided is True

    def test_generate_package_is_frozen(self) -> None:
        engine = ART13TransparencyEngine()
        pkg = engine.generate_package("sys-frozen")
        with pytest.raises(Exception):
            pkg.complete = True  # type: ignore[misc]

    def test_generate_package_snapshot_isolation(self) -> None:
        """Adding instructions after generate_package does not mutate the package."""
        engine = ART13TransparencyEngine()
        engine.add_instruction(_make_record(TransparencyElement.INTENDED_PURPOSE))
        pkg = engine.generate_package("sys-snapshot")
        # Add more instructions after generating
        for r in _all_records(provided=True):
            engine.add_instruction(r)
        # Original package should still reflect the state at generation time
        assert pkg.complete is False

    def test_framework_id(self) -> None:
        assert ART13TransparencyEngine.FRAMEWORK_ID == "EU-AI-ACT"

    def test_missing_elements_returns_list(self) -> None:
        engine = ART13TransparencyEngine()
        result = engine.missing_elements()
        assert isinstance(result, list)

    def test_partial_completeness_reports_exact_missing(self) -> None:
        engine = ART13TransparencyEngine()
        provided_elements = [
            TransparencyElement.INTENDED_PURPOSE,
            TransparencyElement.CAPABILITIES,
            TransparencyElement.LIMITATIONS,
        ]
        for e in provided_elements:
            engine.add_instruction(_make_record(e, provided=True))
        missing = set(engine.missing_elements())
        expected_missing = set(TransparencyElement) - set(provided_elements)
        assert missing == expected_missing


# ---------------------------------------------------------------------------
# WQ-UNI-175: ControlViolationWriter Integration
# ---------------------------------------------------------------------------

class TestART13ControlViolationWriterIntegration:
    """WQ-UNI-175: ART-13 emits ControlViolationRecord when package is incomplete."""

    def test_incomplete_package_emits_violation(self) -> None:
        """generate_package with incomplete package calls control_writer.write with UCL-017."""
        from unittest.mock import MagicMock
        from src.protocols.runtime.compliance.eu_ai_act.art13_transparency import ART13TransparencyEngine
        from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

        mock_writer = MagicMock()
        engine = ART13TransparencyEngine(control_writer=mock_writer)

        # Add only one element — package will be incomplete
        engine.add_instruction(
            InstructionsForUseRecord(
                element=TransparencyElement.INTENDED_PURPOSE,
                description="Provided.",
                provided=True,
                article_ref="Art. 13(3)(a)",
            )
        )

        pkg = engine.generate_package("test-system-001")

        assert pkg.complete is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        violation: ControlViolationRecord = call_args.kwargs["violation"]
        assert violation.control_id == "UCL-017"
        assert violation.rule_id == "art13-transparency-gap"
        assert violation.actor_id == "test-system-001"
        assert violation.violation_type == "art13_transparency_violation"
        assert violation.blocked is False
        assert violation.consequence_owner == "Engineering"
        assert violation.accountable_role == "Architect"

    def test_complete_package_does_not_emit_violation(self) -> None:
        """generate_package with complete package does NOT call control_writer.write."""
        from unittest.mock import MagicMock
        from src.protocols.runtime.compliance.eu_ai_act.art13_transparency import (
            ART13TransparencyEngine,
            TransparencyElement,
            InstructionsForUseRecord,
        )

        mock_writer = MagicMock()
        engine = ART13TransparencyEngine(control_writer=mock_writer)

        # Add all elements, all provided
        for element in TransparencyElement:
            engine.add_instruction(
                InstructionsForUseRecord(
                    element=element,
                    description=f"Complete description for {element.value}.",
                    provided=True,
                    article_ref="Art. 13(3)",
                )
            )

        pkg = engine.generate_package("complete-system")

        assert pkg.complete is True
        mock_writer.write.assert_not_called()

    def test_violation_contains_correct_trace_context(self) -> None:
        """The emitted violation carries a trace_id and sequence from write()."""
        from unittest.mock import MagicMock
        from src.protocols.runtime.compliance.eu_ai_act.art13_transparency import (
            ART13TransparencyEngine,
            TransparencyElement,
            InstructionsForUseRecord,
        )

        mock_writer = MagicMock()
        engine = ART13TransparencyEngine(control_writer=mock_writer)
        engine.add_instruction(
            InstructionsForUseRecord(
                element=TransparencyElement.INTENDED_PURPOSE,
                description="Partial.",
                provided=True,
                article_ref="Art. 13(3)(a)",
            )
        )

        engine.generate_package("trace-test-system")

        call_args = mock_writer.write.call_args
        violation = call_args.kwargs["violation"]
        trace_id = call_args.kwargs["trace_id"]
        turn_number = call_args.kwargs["turn_number"]
        sequence = call_args.kwargs["sequence"]

        assert trace_id.startswith("art13-violation-")
        assert turn_number == 1
        assert sequence == 1

    def test_no_writer_configured_does_not_raise(self) -> None:
        """Engine without control_writer does not raise when package is incomplete."""
        from src.protocols.runtime.compliance.eu_ai_act.art13_transparency import (
            ART13TransparencyEngine,
            TransparencyElement,
            InstructionsForUseRecord,
        )

        engine = ART13TransparencyEngine(control_writer=None)
        engine.add_instruction(
            InstructionsForUseRecord(
                element=TransparencyElement.INTENDED_PURPOSE,
                description="Only one.",
                provided=True,
                article_ref="Art. 13(3)(a)",
            )
        )

        # Must not raise
        pkg = engine.generate_package("no-writer-system")
        assert pkg.complete is False