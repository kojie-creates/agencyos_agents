# WQ-UNI-010
"""
WQ-UNI-010 — External System Compliance Ingestion.

Pytest test suite covering:
  - IngestionStatus enum values
  - ExternalComplianceRecord and IngestionResult dataclass construction
  - ExternalRecordNormalizer: happy path and all validation errors
  - ExternalComplianceStore: ingest, get_by_framework, get_by_source, deduplication
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.ingestion.schema import (
    ExternalComplianceRecord,
    IngestionResult,
    IngestionStatus,
)
from src.protocols.runtime.ingestion.normalizer import ExternalRecordNormalizer
from src.protocols.runtime.ingestion.store import ExternalComplianceStore


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def normalizer() -> ExternalRecordNormalizer:
    return ExternalRecordNormalizer()


@pytest.fixture
def store() -> ExternalComplianceStore:
    return ExternalComplianceStore()


@pytest.fixture
def valid_raw() -> dict:
    return {
        "source_id": "CHG-001",
        "framework_id": "SOC2",
        "control_id": "CC6.1",
        "status": "passed",
        "evidence": {"ticket_url": "https://example.com/CHG-001"},
        "ingested_at": "2026-04-14T00:00:00+00:00",
    }


@pytest.fixture
def sample_record(normalizer, valid_raw) -> ExternalComplianceRecord:
    return normalizer.normalize(valid_raw, source_system="servicenow")


# ---------------------------------------------------------------------------
# IngestionStatus tests
# ---------------------------------------------------------------------------

class TestIngestionStatus:
    def test_passed_value(self):
        assert IngestionStatus.PASSED.value == "passed"

    def test_failed_value(self):
        assert IngestionStatus.FAILED.value == "failed"

    def test_partial_value(self):
        assert IngestionStatus.PARTIAL.value == "partial"

    def test_from_string_passed(self):
        assert IngestionStatus("passed") is IngestionStatus.PASSED

    def test_from_string_invalid_raises(self):
        with pytest.raises(ValueError):
            IngestionStatus("unknown")


# ---------------------------------------------------------------------------
# ExternalComplianceRecord tests
# ---------------------------------------------------------------------------

class TestExternalComplianceRecord:
    def test_construction(self):
        rec = ExternalComplianceRecord(
            source_system="jira",
            source_id="JIRA-42",
            framework_id="ISO27001",
            control_id="A.9.1.1",
            status=IngestionStatus.FAILED,
            evidence={"notes": "missing policy"},
            ingested_at="2026-04-14T00:00:00+00:00",
        )
        assert rec.source_system == "jira"
        assert rec.status is IngestionStatus.FAILED

    def test_frozen(self):
        rec = ExternalComplianceRecord(
            source_system="jira",
            source_id="JIRA-42",
            framework_id="ISO27001",
            control_id="A.9.1.1",
            status=IngestionStatus.PASSED,
            evidence={},
            ingested_at="2026-04-14T00:00:00+00:00",
        )
        with pytest.raises(Exception):
            rec.source_system = "mutated"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# IngestionResult tests
# ---------------------------------------------------------------------------

class TestIngestionResult:
    def test_success_result(self):
        result = IngestionResult(record_id="sn:CHG-001", success=True)
        assert result.success is True
        assert result.errors == []

    def test_failure_result(self):
        result = IngestionResult(record_id="", success=False, errors=["missing field"])
        assert result.success is False
        assert "missing field" in result.errors

    def test_frozen(self):
        result = IngestionResult(record_id="x", success=True)
        with pytest.raises(Exception):
            result.success = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ExternalRecordNormalizer tests
# ---------------------------------------------------------------------------

class TestExternalRecordNormalizer:
    def test_happy_path(self, normalizer, valid_raw):
        rec = normalizer.normalize(valid_raw, source_system="servicenow")
        assert rec.source_system == "servicenow"
        assert rec.source_id == "CHG-001"
        assert rec.framework_id == "SOC2"
        assert rec.control_id == "CC6.1"
        assert rec.status is IngestionStatus.PASSED
        assert rec.evidence == {"ticket_url": "https://example.com/CHG-001"}
        assert rec.ingested_at == "2026-04-14T00:00:00+00:00"

    def test_defaults_evidence_to_empty_dict(self, normalizer, valid_raw):
        raw = {**valid_raw}
        del raw["evidence"]
        rec = normalizer.normalize(raw, source_system="servicenow")
        assert rec.evidence == {}

    def test_defaults_ingested_at_when_missing(self, normalizer, valid_raw):
        raw = {**valid_raw}
        del raw["ingested_at"]
        rec = normalizer.normalize(raw, source_system="servicenow")
        assert rec.ingested_at  # non-empty
        assert "T" in rec.ingested_at  # ISO8601 format

    def test_missing_source_id_raises(self, normalizer, valid_raw):
        raw = {**valid_raw, "source_id": ""}
        with pytest.raises(ValueError, match="source_id"):
            normalizer.normalize(raw, source_system="servicenow")

    def test_missing_framework_id_raises(self, normalizer, valid_raw):
        raw = {**valid_raw}
        del raw["framework_id"]
        with pytest.raises(ValueError, match="framework_id"):
            normalizer.normalize(raw, source_system="servicenow")

    def test_missing_control_id_raises(self, normalizer, valid_raw):
        raw = {**valid_raw}
        del raw["control_id"]
        with pytest.raises(ValueError, match="control_id"):
            normalizer.normalize(raw, source_system="servicenow")

    def test_missing_status_raises(self, normalizer, valid_raw):
        raw = {**valid_raw}
        del raw["status"]
        with pytest.raises(ValueError, match="status"):
            normalizer.normalize(raw, source_system="servicenow")

    def test_invalid_status_value_raises(self, normalizer, valid_raw):
        raw = {**valid_raw, "status": "unknown_status"}
        with pytest.raises(ValueError, match="Invalid status"):
            normalizer.normalize(raw, source_system="servicenow")

    def test_empty_source_system_raises(self, normalizer, valid_raw):
        with pytest.raises(ValueError, match="source_system"):
            normalizer.normalize(valid_raw, source_system="")

    def test_whitespace_source_system_raises(self, normalizer, valid_raw):
        with pytest.raises(ValueError, match="source_system"):
            normalizer.normalize(valid_raw, source_system="   ")

    def test_evidence_non_dict_raises(self, normalizer, valid_raw):
        raw = {**valid_raw, "evidence": ["not", "a", "dict"]}
        with pytest.raises(ValueError, match="evidence must be a dict"):
            normalizer.normalize(raw, source_system="servicenow")

    def test_status_partial(self, normalizer, valid_raw):
        raw = {**valid_raw, "status": "partial"}
        rec = normalizer.normalize(raw, source_system="servicenow")
        assert rec.status is IngestionStatus.PARTIAL

    def test_status_failed(self, normalizer, valid_raw):
        raw = {**valid_raw, "status": "failed"}
        rec = normalizer.normalize(raw, source_system="servicenow")
        assert rec.status is IngestionStatus.FAILED

    def test_source_system_stripped(self, normalizer, valid_raw):
        rec = normalizer.normalize(valid_raw, source_system="  jira  ")
        assert rec.source_system == "jira"


# ---------------------------------------------------------------------------
# ExternalComplianceStore tests
# ---------------------------------------------------------------------------

class TestExternalComplianceStore:
    def test_ingest_returns_success(self, store, sample_record):
        result = store.ingest(sample_record)
        assert result.success is True
        assert result.errors == []

    def test_ingest_record_id_format(self, store, sample_record):
        result = store.ingest(sample_record)
        assert result.record_id == "servicenow:CHG-001"

    def test_ingest_wrong_type_returns_failure(self, store):
        result = store.ingest("not-a-record")  # type: ignore[arg-type]
        assert result.success is False
        assert result.errors

    def test_get_by_framework_returns_matching(self, store, sample_record):
        store.ingest(sample_record)
        records = store.get_by_framework("SOC2")
        assert len(records) == 1
        assert records[0].framework_id == "SOC2"

    def test_get_by_framework_no_match_returns_empty(self, store, sample_record):
        store.ingest(sample_record)
        records = store.get_by_framework("ISO27001")
        assert records == []

    def test_get_by_source_returns_matching(self, store, sample_record):
        store.ingest(sample_record)
        records = store.get_by_source("servicenow")
        assert len(records) == 1
        assert records[0].source_system == "servicenow"

    def test_get_by_source_no_match_returns_empty(self, store, sample_record):
        store.ingest(sample_record)
        records = store.get_by_source("jira")
        assert records == []

    def test_ingest_multiple_records(self, store, normalizer):
        raw1 = {
            "source_id": "CHG-001", "framework_id": "SOC2",
            "control_id": "CC6.1", "status": "passed",
            "evidence": {}, "ingested_at": "2026-04-14T00:00:00+00:00",
        }
        raw2 = {
            "source_id": "INC-002", "framework_id": "ISO27001",
            "control_id": "A.9.1.1", "status": "failed",
            "evidence": {}, "ingested_at": "2026-04-14T01:00:00+00:00",
        }
        store.ingest(normalizer.normalize(raw1, source_system="servicenow"))
        store.ingest(normalizer.normalize(raw2, source_system="jira"))

        soc2_records = store.get_by_framework("SOC2")
        iso_records = store.get_by_framework("ISO27001")
        assert len(soc2_records) == 1
        assert len(iso_records) == 1

    def test_deduplication_overwrites_on_reingest(self, store, normalizer):
        raw = {
            "source_id": "CHG-001", "framework_id": "SOC2",
            "control_id": "CC6.1", "status": "passed",
            "evidence": {}, "ingested_at": "2026-04-14T00:00:00+00:00",
        }
        r1 = normalizer.normalize(raw, source_system="servicenow")
        store.ingest(r1)

        raw_updated = {**raw, "status": "failed"}
        r2 = normalizer.normalize(raw_updated, source_system="servicenow")
        store.ingest(r2)

        records = store.get_by_framework("SOC2")
        assert len(records) == 1
        assert records[0].status is IngestionStatus.FAILED

    def test_list_all(self, store, normalizer):
        raw1 = {
            "source_id": "A1", "framework_id": "SOC2",
            "control_id": "CC1.1", "status": "passed",
            "evidence": {}, "ingested_at": "2026-04-14T00:00:00+00:00",
        }
        raw2 = {
            "source_id": "A2", "framework_id": "SOC2",
            "control_id": "CC1.2", "status": "partial",
            "evidence": {}, "ingested_at": "2026-04-14T00:00:00+00:00",
        }
        store.ingest(normalizer.normalize(raw1, source_system="jira"))
        store.ingest(normalizer.normalize(raw2, source_system="jira"))
        assert len(store.list_all()) == 2

    def test_get_by_source_multiple_frameworks(self, store, normalizer):
        """Same source system, different frameworks — both returned by get_by_source."""
        raw1 = {
            "source_id": "T-01", "framework_id": "SOC2",
            "control_id": "CC1.1", "status": "passed",
            "evidence": {}, "ingested_at": "2026-04-14T00:00:00+00:00",
        }
        raw2 = {
            "source_id": "T-02", "framework_id": "ISO27001",
            "control_id": "A.9.2", "status": "passed",
            "evidence": {}, "ingested_at": "2026-04-14T00:00:00+00:00",
        }
        store.ingest(normalizer.normalize(raw1, source_system="jira"))
        store.ingest(normalizer.normalize(raw2, source_system="jira"))

        records = store.get_by_source("jira")
        assert len(records) == 2
