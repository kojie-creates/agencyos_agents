# WQ-UNI-087
"""
Tests for art11_technical_documentation.py — EU AI Act Article 11 Technical
Documentation Package engine.

Coverage:
  - DocumentationSection enum completeness
  - TechnicalDocumentRecord frozen dataclass construction and to_dict()
  - ART11TechnicalDocPackage frozen dataclass construction and to_dict()
  - ART11TechnicalDocEngine.add_section() — add, replace, isolation
  - ART11TechnicalDocEngine.check_completeness() — True/False cases
  - ART11TechnicalDocEngine.missing_sections() — partial and full coverage
  - ART11TechnicalDocEngine.generate_package() — complete and incomplete
  - Thread-safety of engine operations
"""

from __future__ import annotations

import threading
from datetime import timezone, datetime

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art11_technical_documentation import (
    ART11TechnicalDocEngine,
    ART11TechnicalDocPackage,
    DocumentationSection,
    TechnicalDocumentRecord,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ANNEX_REF_MAP = {
    DocumentationSection.GENERAL_DESCRIPTION:  "Annex IV, Section 1",
    DocumentationSection.DETAILED_DESCRIPTION: "Annex IV, Section 2",
    DocumentationSection.MONITORING:           "Annex IV, Section 3",
    DocumentationSection.LOGGING:              "Annex IV, Section 4",
    DocumentationSection.HUMAN_OVERSIGHT:      "Annex IV, Section 5",
    DocumentationSection.ACCURACY_METRICS:     "Annex IV, Section 6(a)",
    DocumentationSection.CYBERSECURITY:        "Annex IV, Section 6(b)",
    DocumentationSection.RISK_MANAGEMENT:      "Annex IV, Section 7",
}


def _make_record(
    section: DocumentationSection,
    complete: bool = True,
    content: str = "Summary content for section.",
) -> TechnicalDocumentRecord:
    return TechnicalDocumentRecord(
        section=section,
        content_summary=content,
        last_updated="2026-04-14T00:00:00+00:00",
        complete=complete,
        article_ref=_ANNEX_REF_MAP[section],
    )


def _make_all_complete_records() -> list[TechnicalDocumentRecord]:
    return [_make_record(s) for s in DocumentationSection]


def _add_all_records(engine: ART11TechnicalDocEngine) -> None:
    for record in _make_all_complete_records():
        engine.add_section(record)


# ---------------------------------------------------------------------------
# DocumentationSection
# ---------------------------------------------------------------------------

class TestDocumentationSection:
    def test_all_required_sections_present(self) -> None:
        """All eight Annex IV sections must be defined."""
        expected = {
            "general_description",
            "detailed_description",
            "monitoring",
            "logging",
            "human_oversight",
            "accuracy_metrics",
            "cybersecurity",
            "risk_management",
        }
        actual = {s.value for s in DocumentationSection}
        assert actual == expected

    def test_section_count(self) -> None:
        assert len(DocumentationSection) == 8

    def test_section_values_are_strings(self) -> None:
        for section in DocumentationSection:
            assert isinstance(section.value, str)


# ---------------------------------------------------------------------------
# TechnicalDocumentRecord
# ---------------------------------------------------------------------------

class TestTechnicalDocumentRecord:
    def test_construction(self) -> None:
        record = _make_record(DocumentationSection.GENERAL_DESCRIPTION)
        assert record.section == DocumentationSection.GENERAL_DESCRIPTION
        assert record.content_summary == "Summary content for section."
        assert record.last_updated == "2026-04-14T00:00:00+00:00"
        assert record.complete is True
        assert record.article_ref == "Annex IV, Section 1"

    def test_frozen(self) -> None:
        record = _make_record(DocumentationSection.GENERAL_DESCRIPTION)
        with pytest.raises((AttributeError, TypeError)):
            record.complete = False  # type: ignore[misc]

    def test_to_dict(self) -> None:
        record = _make_record(DocumentationSection.LOGGING)
        d = record.to_dict()
        assert d["section"] == "logging"
        assert d["content_summary"] == "Summary content for section."
        assert d["last_updated"] == "2026-04-14T00:00:00+00:00"
        assert d["complete"] is True
        assert d["article_ref"] == "Annex IV, Section 4"

    def test_to_dict_complete_false(self) -> None:
        record = _make_record(DocumentationSection.RISK_MANAGEMENT, complete=False)
        d = record.to_dict()
        assert d["complete"] is False


# ---------------------------------------------------------------------------
# ART11TechnicalDocPackage
# ---------------------------------------------------------------------------

class TestART11TechnicalDocPackage:
    def test_construction(self) -> None:
        records = _make_all_complete_records()
        pkg = ART11TechnicalDocPackage(
            system_id="sys-001",
            records=records,
            package_complete=True,
            generated_at="2026-04-14T00:00:00+00:00",
        )
        assert pkg.system_id == "sys-001"
        assert len(pkg.records) == 8
        assert pkg.package_complete is True

    def test_frozen(self) -> None:
        pkg = ART11TechnicalDocPackage(
            system_id="sys-001",
            records=[],
            package_complete=False,
            generated_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            pkg.package_complete = True  # type: ignore[misc]

    def test_get_record_found(self) -> None:
        records = _make_all_complete_records()
        pkg = ART11TechnicalDocPackage(
            system_id="sys-001",
            records=records,
            package_complete=True,
            generated_at="2026-04-14T00:00:00+00:00",
        )
        r = pkg.get_record(DocumentationSection.MONITORING)
        assert r is not None
        assert r.section == DocumentationSection.MONITORING

    def test_get_record_not_found(self) -> None:
        pkg = ART11TechnicalDocPackage(
            system_id="sys-001",
            records=[],
            package_complete=False,
            generated_at="2026-04-14T00:00:00+00:00",
        )
        assert pkg.get_record(DocumentationSection.LOGGING) is None

    def test_to_dict(self) -> None:
        records = [_make_record(DocumentationSection.CYBERSECURITY)]
        pkg = ART11TechnicalDocPackage(
            system_id="sys-002",
            records=records,
            package_complete=False,
            generated_at="2026-04-14T00:00:00+00:00",
        )
        d = pkg.to_dict()
        assert d["system_id"] == "sys-002"
        assert d["package_complete"] is False
        assert len(d["records"]) == 1
        assert d["records"][0]["section"] == "cybersecurity"


# ---------------------------------------------------------------------------
# ART11TechnicalDocEngine — add_section
# ---------------------------------------------------------------------------

class TestART11TechnicalDocEngineAddSection:
    def test_add_single_section(self) -> None:
        engine = ART11TechnicalDocEngine()
        record = _make_record(DocumentationSection.GENERAL_DESCRIPTION)
        engine.add_section(record)
        pkg = engine.generate_package("sys-001")
        assert len(pkg.records) == 1
        assert pkg.records[0].section == DocumentationSection.GENERAL_DESCRIPTION

    def test_add_replaces_existing(self) -> None:
        engine = ART11TechnicalDocEngine()
        old = _make_record(
            DocumentationSection.MONITORING,
            complete=False,
            content="Old content",
        )
        engine.add_section(old)
        new = _make_record(
            DocumentationSection.MONITORING,
            complete=True,
            content="New content",
        )
        engine.add_section(new)
        pkg = engine.generate_package("sys-001")
        assert len(pkg.records) == 1
        r = pkg.get_record(DocumentationSection.MONITORING)
        assert r is not None
        assert r.content_summary == "New content"
        assert r.complete is True

    def test_add_all_sections(self) -> None:
        engine = ART11TechnicalDocEngine()
        _add_all_records(engine)
        pkg = engine.generate_package("sys-001")
        assert len(pkg.records) == 8


# ---------------------------------------------------------------------------
# ART11TechnicalDocEngine — check_completeness
# ---------------------------------------------------------------------------

class TestART11TechnicalDocEngineCheckCompleteness:
    def test_empty_engine_not_complete(self) -> None:
        engine = ART11TechnicalDocEngine()
        assert engine.check_completeness() is False

    def test_partial_sections_not_complete(self) -> None:
        engine = ART11TechnicalDocEngine()
        engine.add_section(_make_record(DocumentationSection.GENERAL_DESCRIPTION))
        engine.add_section(_make_record(DocumentationSection.DETAILED_DESCRIPTION))
        assert engine.check_completeness() is False

    def test_all_sections_complete(self) -> None:
        engine = ART11TechnicalDocEngine()
        _add_all_records(engine)
        assert engine.check_completeness() is True

    def test_one_incomplete_record_blocks_completeness(self) -> None:
        engine = ART11TechnicalDocEngine()
        for section in DocumentationSection:
            if section == DocumentationSection.RISK_MANAGEMENT:
                engine.add_section(_make_record(section, complete=False))
            else:
                engine.add_section(_make_record(section, complete=True))
        assert engine.check_completeness() is False

    def test_completing_last_section_makes_complete(self) -> None:
        engine = ART11TechnicalDocEngine()
        for section in DocumentationSection:
            if section == DocumentationSection.HUMAN_OVERSIGHT:
                engine.add_section(_make_record(section, complete=False))
            else:
                engine.add_section(_make_record(section, complete=True))
        assert engine.check_completeness() is False
        # Now complete the last one
        engine.add_section(_make_record(DocumentationSection.HUMAN_OVERSIGHT, complete=True))
        assert engine.check_completeness() is True


# ---------------------------------------------------------------------------
# ART11TechnicalDocEngine — missing_sections
# ---------------------------------------------------------------------------

class TestART11TechnicalDocEngineMissingSections:
    def test_empty_engine_all_missing(self) -> None:
        engine = ART11TechnicalDocEngine()
        missing = engine.missing_sections()
        assert set(missing) == set(DocumentationSection)
        assert len(missing) == 8

    def test_no_missing_when_all_complete(self) -> None:
        engine = ART11TechnicalDocEngine()
        _add_all_records(engine)
        assert engine.missing_sections() == []

    def test_incomplete_record_appears_in_missing(self) -> None:
        engine = ART11TechnicalDocEngine()
        _add_all_records(engine)
        engine.add_section(
            _make_record(DocumentationSection.CYBERSECURITY, complete=False)
        )
        missing = engine.missing_sections()
        assert DocumentationSection.CYBERSECURITY in missing
        assert len(missing) == 1

    def test_unregistered_section_appears_in_missing(self) -> None:
        engine = ART11TechnicalDocEngine()
        # Add all except LOGGING
        for section in DocumentationSection:
            if section != DocumentationSection.LOGGING:
                engine.add_section(_make_record(section))
        missing = engine.missing_sections()
        assert DocumentationSection.LOGGING in missing
        assert len(missing) == 1


# ---------------------------------------------------------------------------
# ART11TechnicalDocEngine — generate_package
# ---------------------------------------------------------------------------

class TestART11TechnicalDocEngineGeneratePackage:
    def test_empty_package_not_complete(self) -> None:
        engine = ART11TechnicalDocEngine()
        pkg = engine.generate_package("sys-empty")
        assert pkg.system_id == "sys-empty"
        assert pkg.package_complete is False
        assert pkg.records == []

    def test_complete_package(self) -> None:
        engine = ART11TechnicalDocEngine()
        _add_all_records(engine)
        pkg = engine.generate_package("sys-high-risk-001")
        assert pkg.system_id == "sys-high-risk-001"
        assert pkg.package_complete is True
        assert len(pkg.records) == 8

    def test_generated_at_is_iso8601_utc(self) -> None:
        engine = ART11TechnicalDocEngine()
        pkg = engine.generate_package("sys-001")
        # Should be parseable as an ISO8601 datetime
        dt = datetime.fromisoformat(pkg.generated_at)
        assert dt.tzinfo is not None

    def test_package_system_id_preserved(self) -> None:
        engine = ART11TechnicalDocEngine()
        pkg = engine.generate_package("my-unique-system-id")
        assert pkg.system_id == "my-unique-system-id"

    def test_package_is_snapshot(self) -> None:
        """Mutating the engine after generate_package does not affect the package."""
        engine = ART11TechnicalDocEngine()
        pkg1 = engine.generate_package("sys-001")
        _add_all_records(engine)
        pkg2 = engine.generate_package("sys-001")
        # pkg1 reflects empty state, pkg2 reflects full state
        assert len(pkg1.records) == 0
        assert len(pkg2.records) == 8
        assert pkg1.package_complete is False
        assert pkg2.package_complete is True

    def test_to_dict_round_trip(self) -> None:
        engine = ART11TechnicalDocEngine()
        _add_all_records(engine)
        pkg = engine.generate_package("sys-dict-test")
        d = pkg.to_dict()
        assert d["system_id"] == "sys-dict-test"
        assert d["package_complete"] is True
        assert len(d["records"]) == 8
        for r in d["records"]:
            assert "section" in r
            assert "content_summary" in r
            assert "last_updated" in r
            assert "complete" in r
            assert "article_ref" in r


# ---------------------------------------------------------------------------
# Thread-safety
# ---------------------------------------------------------------------------

class TestART11TechnicalDocEngineThreadSafety:
    def test_concurrent_add_section(self) -> None:
        """Multiple threads adding sections must not corrupt state."""
        engine = ART11TechnicalDocEngine()
        errors: list[Exception] = []

        def add_section(section: DocumentationSection) -> None:
            try:
                engine.add_section(_make_record(section))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [
            threading.Thread(target=add_section, args=(s,))
            for s in DocumentationSection
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        pkg = engine.generate_package("sys-concurrent")
        assert len(pkg.records) == 8

    def test_concurrent_generate_package(self) -> None:
        """Concurrent generate_package calls must each return valid snapshots."""
        engine = ART11TechnicalDocEngine()
        _add_all_records(engine)
        packages: list[ART11TechnicalDocPackage] = []
        lock = threading.Lock()

        def gen() -> None:
            pkg = engine.generate_package("sys-concurrent")
            with lock:
                packages.append(pkg)

        threads = [threading.Thread(target=gen) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(packages) == 10
        for pkg in packages:
            assert pkg.package_complete is True
            assert len(pkg.records) == 8
