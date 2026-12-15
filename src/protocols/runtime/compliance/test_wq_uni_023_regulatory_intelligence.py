"""
Tests for RegulatoryIntelligenceAgent — WQ-UNI-023.

Covers:
- process_change for each severity level (critical / major / minor)
- batch_process with multiple records
- impact_level is "none" when no rules are impacted
- impacted_rules populated when matching rules exist in registry
"""
# WQ-UNI-023
from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.regulatory_intelligence import (
    RegulatoryChangeRecord,
    RegulatoryChangeType,
    RegulatoryIntelligenceAgent,
    RegulatoryIntelligenceReport,
    Severity,
)
from src.protocols.runtime.compliance.regulatory_framework import RegulatoryFramework, RegulatoryFrameworkStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_store_with_framework(framework_id: str) -> RegulatoryFrameworkStore:
    """Return an in-memory RegulatoryFrameworkStore containing one framework."""
    store = RegulatoryFrameworkStore(data_path=MagicMock(exists=lambda: False))
    # Bypass persistence by directly populating the internal dict
    store._current[framework_id] = {
        "framework_id": framework_id,
        "name": "Test Framework",
        "version": "1.0",
        "effective_date": "2026-01-01",
        "ingested_at": "2026-01-01T00:00:00+00:00",
        "source_url": None,
        "expires_at": None,
        "last_validated_at": None,
        "dispute_id": None,
        "revalidation_triggered_at": None,
    }
    return store


@dataclass
class _FakeRule:
    framework_tags: list[str]


def _make_record(
    change_id: str = "chg-001",
    framework_id: str = "fw-test",
    change_type: RegulatoryChangeType = RegulatoryChangeType.amendment,
    severity: Severity = Severity.major,
) -> RegulatoryChangeRecord:
    return RegulatoryChangeRecord(
        change_id=change_id,
        framework_id=framework_id,
        change_type=change_type,
        description="Test change description",
        effective_date="2026-06-01",
        severity=severity,
        source_ref="https://example.com/reg/chg-001",
    )


# ---------------------------------------------------------------------------
# Tests: recommended_actions by severity
# ---------------------------------------------------------------------------

class TestRecommendedActions:
    def test_critical_actions(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        record = _make_record(severity=Severity.critical)
        report = agent.process_change(record)
        assert "Immediate review required" in report.recommended_actions
        assert "Suspend affected operations" in report.recommended_actions

    def test_major_actions(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        record = _make_record(severity=Severity.major)
        report = agent.process_change(record)
        assert report.recommended_actions == ["Review within 30 days"]

    def test_minor_actions(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        record = _make_record(severity=Severity.minor)
        report = agent.process_change(record)
        assert report.recommended_actions == ["Review at next cycle"]


# ---------------------------------------------------------------------------
# Tests: impact_level
# ---------------------------------------------------------------------------

class TestImpactLevel:
    def test_impact_level_none_when_no_rules(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store, rules_registry={})
        record = _make_record(severity=Severity.critical)
        report = agent.process_change(record)
        assert report.impact_level == "none"
        assert report.impacted_rules == []

    def test_impact_level_matches_severity_when_rules_impacted(self):
        store = _make_store_with_framework("fw-test")
        registry = {"rule-1": _FakeRule(framework_tags=["fw-test"])}
        agent = RegulatoryIntelligenceAgent(store=store, rules_registry=registry)
        record = _make_record(severity=Severity.major)
        report = agent.process_change(record)
        assert report.impact_level == "major"
        assert "rule-1" in report.impacted_rules


# ---------------------------------------------------------------------------
# Tests: report structure
# ---------------------------------------------------------------------------

class TestReportStructure:
    def test_report_ids_match_record(self):
        store = _make_store_with_framework("fw-abc")
        agent = RegulatoryIntelligenceAgent(store=store)
        record = _make_record(change_id="chg-xyz", framework_id="fw-abc")
        report = agent.process_change(record)
        assert report.change_id == "chg-xyz"
        assert report.framework_id == "fw-abc"

    def test_processed_at_is_iso8601(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        record = _make_record()
        report = agent.process_change(record)
        # Should parse without error
        from datetime import datetime
        dt = datetime.fromisoformat(report.processed_at)
        assert dt is not None

    def test_report_is_frozen(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        record = _make_record()
        report = agent.process_change(record)
        with pytest.raises((AttributeError, TypeError)):
            report.change_id = "mutated"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Tests: batch_process
# ---------------------------------------------------------------------------

class TestBatchProcess:
    def test_batch_returns_same_count(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        records = [
            _make_record(change_id="c1", severity=Severity.critical),
            _make_record(change_id="c2", severity=Severity.major),
            _make_record(change_id="c3", severity=Severity.minor),
        ]
        reports = agent.batch_process(records)
        assert len(reports) == 3

    def test_batch_preserves_order(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        records = [
            _make_record(change_id="first"),
            _make_record(change_id="second"),
        ]
        reports = agent.batch_process(records)
        assert reports[0].change_id == "first"
        assert reports[1].change_id == "second"

    def test_batch_empty_list(self):
        store = _make_store_with_framework("fw-test")
        agent = RegulatoryIntelligenceAgent(store=store)
        assert agent.batch_process([]) == []


# ---------------------------------------------------------------------------
# Tests: unknown framework (store returns None)
# ---------------------------------------------------------------------------

class TestUnknownFramework:
    def test_no_impacted_rules_for_unknown_framework(self):
        store = RegulatoryFrameworkStore(data_path=MagicMock(exists=lambda: False))
        # store is empty — framework_id not registered
        agent = RegulatoryIntelligenceAgent(store=store)
        record = _make_record(framework_id="fw-unknown")
        report = agent.process_change(record)
        assert report.impacted_rules == []
        assert report.impact_level == "none"


# ---------------------------------------------------------------------------
# Tests: RegulatoryChangeType enum values
# ---------------------------------------------------------------------------

class TestEnums:
    def test_change_type_values(self):
        assert RegulatoryChangeType.new_requirement.value == "new_requirement"
        assert RegulatoryChangeType.amendment.value == "amendment"
        assert RegulatoryChangeType.repeal.value == "repeal"
        assert RegulatoryChangeType.guidance.value == "guidance"

    def test_severity_values(self):
        assert Severity.critical.value == "critical"
        assert Severity.major.value == "major"
        assert Severity.minor.value == "minor"
