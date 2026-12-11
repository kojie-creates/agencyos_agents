"""
Tests for WQ-385 — Multi-Jurisdiction Compliance Support.

Covers:
  - Multi-jurisdiction upsert and retrieval
  - Per-jurisdiction lookup (list_by_jurisdiction)
  - Per-framework lookup across jurisdictions (list_by_framework)
  - Per-rule lookup across jurisdictions (list_by_rule)
  - Divergent compliance states per region for the same rule_id
  - Upsert overwrites existing state for the same triple
  - to_dict serialisation
  - Thread-safety smoke test (concurrent upserts)
"""

from __future__ import annotations

import threading
from datetime import date

import pytest

from src.protocols.runtime.compliance import JurisdictionComplianceState, JurisdictionComplianceStore
from src.protocols.runtime.compliance.compliance_schema import ComplianceLevel


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _state(
    jurisdiction: str,
    framework_id: str,
    rule_id: str,
    level: ComplianceLevel = ComplianceLevel.FULL,
    effective_date: str = "2026-04-13",
    notes: str | None = None,
) -> JurisdictionComplianceState:
    return JurisdictionComplianceState(
        jurisdiction=jurisdiction,
        framework_id=framework_id,
        rule_id=rule_id,
        compliance_level=level,
        effective_date=effective_date,
        notes=notes,
    )


# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------

class TestJurisdictionComplianceState:
    def test_frozen(self):
        s = _state("EU", "EU-AI-ACT", "GOV-R001")
        with pytest.raises((AttributeError, TypeError)):
            s.jurisdiction = "US"  # type: ignore[misc]

    def test_to_dict_full(self):
        s = _state(
            "EU", "EU-AI-ACT", "GOV-R001",
            level=ComplianceLevel.PARTIAL,
            notes="Article 9 partial gap",
        )
        d = s.to_dict()
        assert d["jurisdiction"] == "EU"
        assert d["framework_id"] == "EU-AI-ACT"
        assert d["rule_id"] == "GOV-R001"
        assert d["compliance_level"] == "partial"
        assert d["effective_date"] == "2026-04-13"
        assert d["notes"] == "Article 9 partial gap"

    def test_to_dict_no_notes(self):
        s = _state("US-CA", "NIST-AI-RMF", "GOV-R002")
        d = s.to_dict()
        assert d["notes"] is None

    def test_compliance_level_values(self):
        for level in ComplianceLevel:
            s = _state("SG", "MAS-FSG", "GOV-R003", level=level)
            assert s.to_dict()["compliance_level"] == level.value


# ---------------------------------------------------------------------------
# Store — basic CRUD
# ---------------------------------------------------------------------------

class TestJurisdictionComplianceStoreBasic:
    def test_get_missing(self):
        store = JurisdictionComplianceStore()
        assert store.get("EU", "EU-AI-ACT", "GOV-R001") is None

    def test_upsert_and_get(self):
        store = JurisdictionComplianceStore()
        s = _state("EU", "EU-AI-ACT", "GOV-R001", level=ComplianceLevel.FULL)
        store.upsert(s)
        result = store.get("EU", "EU-AI-ACT", "GOV-R001")
        assert result is not None
        assert result.compliance_level == ComplianceLevel.FULL

    def test_upsert_overwrites(self):
        store = JurisdictionComplianceStore()
        store.upsert(_state("EU", "EU-AI-ACT", "GOV-R001", level=ComplianceLevel.FULL))
        store.upsert(_state("EU", "EU-AI-ACT", "GOV-R001", level=ComplianceLevel.NON_COMPLIANT))
        result = store.get("EU", "EU-AI-ACT", "GOV-R001")
        assert result is not None
        assert result.compliance_level == ComplianceLevel.NON_COMPLIANT

    def test_list_all_empty(self):
        store = JurisdictionComplianceStore()
        assert store.list_all() == []

    def test_list_all(self):
        store = JurisdictionComplianceStore()
        store.upsert(_state("EU", "EU-AI-ACT", "GOV-R001"))
        store.upsert(_state("US-CA", "NIST-AI-RMF", "GOV-R002"))
        assert len(store.list_all()) == 2


# ---------------------------------------------------------------------------
# Store — divergent compliance states per region (core WQ-385 requirement)
# ---------------------------------------------------------------------------

class TestDivergentComplianceStates:
    def test_same_rule_different_jurisdictions_divergent_levels(self):
        """
        The same rule_id can hold different compliance levels in different
        jurisdictions simultaneously — this is the primary WQ-385 capability.
        """
        store = JurisdictionComplianceStore()
        store.upsert(_state("EU", "EU-AI-ACT", "GOV-R001", level=ComplianceLevel.FULL))
        store.upsert(_state("US-CA", "NIST-AI-RMF", "GOV-R001", level=ComplianceLevel.PARTIAL))
        store.upsert(_state("SG", "MAS-FSG", "GOV-R001", level=ComplianceLevel.NON_COMPLIANT))

        eu = store.get("EU", "EU-AI-ACT", "GOV-R001")
        us = store.get("US-CA", "NIST-AI-RMF", "GOV-R001")
        sg = store.get("SG", "MAS-FSG", "GOV-R001")

        assert eu is not None and eu.compliance_level == ComplianceLevel.FULL
        assert us is not None and us.compliance_level == ComplianceLevel.PARTIAL
        assert sg is not None and sg.compliance_level == ComplianceLevel.NON_COMPLIANT

    def test_same_rule_same_framework_different_jurisdictions(self):
        """
        The same (framework_id, rule_id) can carry different states in different
        jurisdictions — e.g. EU and UK both under EU-AI-ACT post-divergence.
        """
        store = JurisdictionComplianceStore()
        store.upsert(_state("EU", "EU-AI-ACT", "GOV-R002", level=ComplianceLevel.FULL))
        store.upsert(_state("UK", "EU-AI-ACT", "GOV-R002", level=ComplianceLevel.PARTIAL))

        eu = store.get("EU", "EU-AI-ACT", "GOV-R002")
        uk = store.get("UK", "EU-AI-ACT", "GOV-R002")

        assert eu is not None and eu.compliance_level == ComplianceLevel.FULL
        assert uk is not None and uk.compliance_level == ComplianceLevel.PARTIAL

    def test_multiple_frameworks_per_rule_per_jurisdiction(self):
        """
        A single rule can have multiple framework mappings in the same jurisdiction
        — one per (framework_id, rule_id) triple.
        """
        store = JurisdictionComplianceStore()
        store.upsert(_state("EU", "EU-AI-ACT", "GOV-R003", level=ComplianceLevel.FULL))
        store.upsert(_state("EU", "ISO-42001", "GOV-R003", level=ComplianceLevel.PARTIAL))

        act = store.get("EU", "EU-AI-ACT", "GOV-R003")
        iso = store.get("EU", "ISO-42001", "GOV-R003")

        assert act is not None and act.compliance_level == ComplianceLevel.FULL
        assert iso is not None and iso.compliance_level == ComplianceLevel.PARTIAL


# ---------------------------------------------------------------------------
# Store — lookup filters
# ---------------------------------------------------------------------------

class TestJurisdictionComplianceStoreLookups:
    def _populated_store(self) -> JurisdictionComplianceStore:
        store = JurisdictionComplianceStore()
        store.upsert(_state("EU", "EU-AI-ACT", "GOV-R001", level=ComplianceLevel.FULL))
        store.upsert(_state("EU", "ISO-42001", "GOV-R002", level=ComplianceLevel.PARTIAL))
        store.upsert(_state("US-CA", "NIST-AI-RMF", "GOV-R001", level=ComplianceLevel.NON_COMPLIANT))
        store.upsert(_state("US-CA", "EU-AI-ACT", "GOV-R003", level=ComplianceLevel.FULL))
        store.upsert(_state("SG", "MAS-FSG", "GOV-R002", level=ComplianceLevel.PARTIAL))
        return store

    def test_list_by_jurisdiction(self):
        store = self._populated_store()
        eu_states = store.list_by_jurisdiction("EU")
        assert len(eu_states) == 2
        assert all(s.jurisdiction == "EU" for s in eu_states)

    def test_list_by_jurisdiction_empty(self):
        store = self._populated_store()
        assert store.list_by_jurisdiction("BR") == []

    def test_list_by_framework(self):
        store = self._populated_store()
        eu_act_states = store.list_by_framework("EU-AI-ACT")
        assert len(eu_act_states) == 2
        jurisdictions = {s.jurisdiction for s in eu_act_states}
        assert jurisdictions == {"EU", "US-CA"}

    def test_list_by_rule(self):
        store = self._populated_store()
        r001_states = store.list_by_rule("GOV-R001")
        assert len(r001_states) == 2
        jurisdictions = {s.jurisdiction for s in r001_states}
        assert jurisdictions == {"EU", "US-CA"}

    def test_list_by_jurisdiction_and_framework(self):
        store = self._populated_store()
        results = store.list_by_jurisdiction_and_framework("EU", "EU-AI-ACT")
        assert len(results) == 1
        assert results[0].rule_id == "GOV-R001"

    def test_list_by_jurisdiction_and_framework_no_match(self):
        store = self._populated_store()
        assert store.list_by_jurisdiction_and_framework("SG", "EU-AI-ACT") == []

    def test_list_by_rule_divergent_levels(self):
        store = self._populated_store()
        # GOV-R001 appears in EU (FULL) and US-CA (NON_COMPLIANT)
        r001_states = store.list_by_rule("GOV-R001")
        levels = {s.compliance_level for s in r001_states}
        assert ComplianceLevel.FULL in levels
        assert ComplianceLevel.NON_COMPLIANT in levels


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestJurisdictionComplianceStoreThreadSafety:
    def test_concurrent_upserts(self):
        """
        100 concurrent upserts across 10 distinct triples should not raise
        and the store should contain exactly 10 entries.
        """
        store = JurisdictionComplianceStore()
        errors: list[Exception] = []

        def worker(i: int) -> None:
            try:
                jurisdiction = f"J-{i % 10}"
                framework_id = f"FW-{i % 10}"
                rule_id = f"GOV-R{i % 10:03d}"
                store.upsert(
                    _state(jurisdiction, framework_id, rule_id, level=ComplianceLevel.FULL)
                )
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(100)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        assert len(store.list_all()) == 10
