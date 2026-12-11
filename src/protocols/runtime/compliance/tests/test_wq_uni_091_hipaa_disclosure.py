"""
Tests for WQ-UNI-091 — HIPAA Individual Disclosure Accounting Interface.

Coverage:
  - DisclosureType enum values
  - PHIDisclosureRecord frozen dataclass construction and to_dict
  - DisclosureAccountingReport frozen dataclass construction and to_dict
  - HIPAADisclosureAccountingEngine.record_disclosure — happy path and validation errors
  - HIPAADisclosureAccountingEngine.get_accounting — period filtering, isolation,
    period validation, 6-year limit enforcement
  - HIPAADisclosureAccountingEngine.list_disclosures — full history, empty result
  - Thread safety (concurrent record writes)
  - Admissibility: records from other individuals never leak into a report
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.hipaa_disclosure_accounting import (
    AccountingPeriodError,
    DisclosureAccountingReport,
    DisclosureRecordError,
    DisclosureType,
    HIPAADisclosureAccountingEngine,
    PHIDisclosureRecord,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _make_record(
    individual_id: str = "ind-001",
    disclosure_type: DisclosureType = DisclosureType.LAW_ENFORCEMENT,
    disclosed_at: str | None = None,
    disclosure_id: str | None = None,
) -> PHIDisclosureRecord:
    return PHIDisclosureRecord(
        disclosure_id=disclosure_id or str(uuid.uuid4()),
        individual_id=individual_id,
        recipient="County Health Department",
        disclosure_type=disclosure_type,
        phi_description="Patient diagnosis and treatment records",
        disclosed_at=disclosed_at or _iso(_now()),
        purpose="Mandatory public health reporting",
        regulatory_basis="45 CFR §164.512(b) — public health activities",
    )


# ---------------------------------------------------------------------------
# DisclosureType enum
# ---------------------------------------------------------------------------

class TestDisclosureType:
    def test_all_values_present(self):
        values = {dt.value for dt in DisclosureType}
        expected = {
            "treatment", "payment", "operations", "law_enforcement",
            "public_health", "research", "judicial", "other",
        }
        assert values == expected

    def test_str_enum(self):
        assert DisclosureType.TREATMENT == "treatment"
        assert DisclosureType.LAW_ENFORCEMENT == "law_enforcement"

    def test_from_value(self):
        assert DisclosureType("research") is DisclosureType.RESEARCH


# ---------------------------------------------------------------------------
# PHIDisclosureRecord
# ---------------------------------------------------------------------------

class TestPHIDisclosureRecord:
    def test_frozen(self):
        rec = _make_record()
        with pytest.raises((AttributeError, TypeError)):
            rec.individual_id = "other"  # type: ignore[misc]

    def test_to_dict_keys(self):
        rec = _make_record()
        d = rec.to_dict()
        assert set(d.keys()) == {
            "disclosure_id", "individual_id", "recipient",
            "disclosure_type", "phi_description", "disclosed_at",
            "purpose", "regulatory_basis",
        }

    def test_to_dict_disclosure_type_is_string(self):
        rec = _make_record(disclosure_type=DisclosureType.RESEARCH)
        assert rec.to_dict()["disclosure_type"] == "research"

    def test_all_disclosure_types_accepted(self):
        for dt in DisclosureType:
            rec = _make_record(disclosure_type=dt)
            assert rec.disclosure_type == dt


# ---------------------------------------------------------------------------
# DisclosureAccountingReport
# ---------------------------------------------------------------------------

class TestDisclosureAccountingReport:
    def test_frozen(self):
        rpt = DisclosureAccountingReport(
            individual_id="ind-001",
            records=[],
            period_start="2024-01-01T00:00:00+00:00",
            period_end="2025-01-01T00:00:00+00:00",
            generated_at=_iso(_now()),
        )
        with pytest.raises((AttributeError, TypeError)):
            rpt.individual_id = "other"  # type: ignore[misc]

    def test_to_dict_structure(self):
        rec = _make_record()
        rpt = DisclosureAccountingReport(
            individual_id="ind-001",
            records=[rec],
            period_start="2024-01-01T00:00:00+00:00",
            period_end="2025-01-01T00:00:00+00:00",
            generated_at=_iso(_now()),
        )
        d = rpt.to_dict()
        assert d["individual_id"] == "ind-001"
        assert len(d["records"]) == 1
        assert d["records"][0]["disclosure_id"] == rec.disclosure_id

    def test_empty_records(self):
        rpt = DisclosureAccountingReport(
            individual_id="ind-001",
            records=[],
            period_start="2024-01-01T00:00:00+00:00",
            period_end="2025-01-01T00:00:00+00:00",
            generated_at=_iso(_now()),
        )
        assert rpt.to_dict()["records"] == []


# ---------------------------------------------------------------------------
# HIPAADisclosureAccountingEngine — record_disclosure
# ---------------------------------------------------------------------------

class TestRecordDisclosure:
    def test_returns_disclosure_id(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = _make_record()
        result = engine.record_disclosure(rec)
        assert result == rec.disclosure_id

    def test_multiple_records_stored(self):
        engine = HIPAADisclosureAccountingEngine()
        for _ in range(5):
            engine.record_disclosure(_make_record())
        assert len(engine.list_disclosures("ind-001")) == 5

    def test_empty_disclosure_id_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = PHIDisclosureRecord(
            disclosure_id="",
            individual_id="ind-001",
            recipient="Hospital",
            disclosure_type=DisclosureType.TREATMENT,
            phi_description="Medication list",
            disclosed_at=_iso(_now()),
            purpose="Treatment",
            regulatory_basis="45 CFR §164.502",
        )
        with pytest.raises(DisclosureRecordError) as exc_info:
            engine.record_disclosure(rec)
        assert exc_info.value.field == "disclosure_id"

    def test_empty_individual_id_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = PHIDisclosureRecord(
            disclosure_id=str(uuid.uuid4()),
            individual_id="",
            recipient="Hospital",
            disclosure_type=DisclosureType.TREATMENT,
            phi_description="Medication list",
            disclosed_at=_iso(_now()),
            purpose="Treatment",
            regulatory_basis="45 CFR §164.502",
        )
        with pytest.raises(DisclosureRecordError) as exc_info:
            engine.record_disclosure(rec)
        assert exc_info.value.field == "individual_id"

    def test_empty_recipient_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = PHIDisclosureRecord(
            disclosure_id=str(uuid.uuid4()),
            individual_id="ind-001",
            recipient="",
            disclosure_type=DisclosureType.TREATMENT,
            phi_description="Medication list",
            disclosed_at=_iso(_now()),
            purpose="Treatment",
            regulatory_basis="45 CFR §164.502",
        )
        with pytest.raises(DisclosureRecordError) as exc_info:
            engine.record_disclosure(rec)
        assert exc_info.value.field == "recipient"

    def test_empty_phi_description_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = PHIDisclosureRecord(
            disclosure_id=str(uuid.uuid4()),
            individual_id="ind-001",
            recipient="Hospital",
            disclosure_type=DisclosureType.TREATMENT,
            phi_description="",
            disclosed_at=_iso(_now()),
            purpose="Treatment",
            regulatory_basis="45 CFR §164.502",
        )
        with pytest.raises(DisclosureRecordError) as exc_info:
            engine.record_disclosure(rec)
        assert exc_info.value.field == "phi_description"

    def test_empty_purpose_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = PHIDisclosureRecord(
            disclosure_id=str(uuid.uuid4()),
            individual_id="ind-001",
            recipient="Hospital",
            disclosure_type=DisclosureType.TREATMENT,
            phi_description="Diagnosis",
            disclosed_at=_iso(_now()),
            purpose="",
            regulatory_basis="45 CFR §164.502",
        )
        with pytest.raises(DisclosureRecordError) as exc_info:
            engine.record_disclosure(rec)
        assert exc_info.value.field == "purpose"

    def test_empty_regulatory_basis_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = PHIDisclosureRecord(
            disclosure_id=str(uuid.uuid4()),
            individual_id="ind-001",
            recipient="Hospital",
            disclosure_type=DisclosureType.TREATMENT,
            phi_description="Diagnosis",
            disclosed_at=_iso(_now()),
            purpose="Treatment",
            regulatory_basis="",
        )
        with pytest.raises(DisclosureRecordError) as exc_info:
            engine.record_disclosure(rec)
        assert exc_info.value.field == "regulatory_basis"

    def test_invalid_iso8601_disclosed_at_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = PHIDisclosureRecord(
            disclosure_id=str(uuid.uuid4()),
            individual_id="ind-001",
            recipient="Hospital",
            disclosure_type=DisclosureType.TREATMENT,
            phi_description="Diagnosis",
            disclosed_at="not-a-date",
            purpose="Treatment",
            regulatory_basis="45 CFR §164.502",
        )
        with pytest.raises(DisclosureRecordError) as exc_info:
            engine.record_disclosure(rec)
        assert exc_info.value.field == "disclosed_at"


# ---------------------------------------------------------------------------
# HIPAADisclosureAccountingEngine — get_accounting
# ---------------------------------------------------------------------------

class TestGetAccounting:
    def _engine_with_records(self) -> tuple[HIPAADisclosureAccountingEngine, list[PHIDisclosureRecord]]:
        engine = HIPAADisclosureAccountingEngine()
        base = datetime(2024, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        records = []
        for i in range(5):
            rec = _make_record(
                individual_id="ind-001",
                disclosed_at=_iso(base + timedelta(days=i * 30)),
            )
            engine.record_disclosure(rec)
            records.append(rec)
        return engine, records

    def test_returns_all_records_in_period(self):
        engine, records = self._engine_with_records()
        rpt = engine.get_accounting(
            "ind-001",
            "2024-06-01T00:00:00+00:00",
            "2024-12-31T00:00:00+00:00",
        )
        assert len(rpt.records) == 5

    def test_period_filtering_excludes_outside(self):
        engine, records = self._engine_with_records()
        # Only first record (June 1) should be in a narrow window
        rpt = engine.get_accounting(
            "ind-001",
            "2024-06-01T00:00:00+00:00",
            "2024-06-15T00:00:00+00:00",
        )
        assert len(rpt.records) == 1
        assert rpt.records[0].disclosure_id == records[0].disclosure_id

    def test_individual_isolation(self):
        """Records from other individuals must never appear in the report."""
        engine = HIPAADisclosureAccountingEngine()
        base = datetime(2024, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        base_iso = _iso(base)
        engine.record_disclosure(_make_record(individual_id="ind-001", disclosed_at=base_iso))
        engine.record_disclosure(_make_record(individual_id="ind-002", disclosed_at=base_iso))
        engine.record_disclosure(_make_record(individual_id="ind-002", disclosed_at=base_iso))

        rpt = engine.get_accounting(
            "ind-001",
            "2024-01-01T00:00:00+00:00",
            "2025-01-01T00:00:00+00:00",
        )
        assert len(rpt.records) == 1
        assert all(r.individual_id == "ind-001" for r in rpt.records)

    def test_report_individual_id_matches(self):
        engine, _ = self._engine_with_records()
        rpt = engine.get_accounting(
            "ind-001",
            "2024-01-01T00:00:00+00:00",
            "2025-01-01T00:00:00+00:00",
        )
        assert rpt.individual_id == "ind-001"

    def test_report_period_fields_preserved(self):
        engine, _ = self._engine_with_records()
        start = "2024-01-01T00:00:00+00:00"
        end = "2025-01-01T00:00:00+00:00"
        rpt = engine.get_accounting("ind-001", start, end)
        assert rpt.period_start == start
        assert rpt.period_end == end

    def test_report_generated_at_is_set(self):
        engine, _ = self._engine_with_records()
        rpt = engine.get_accounting(
            "ind-001",
            "2024-01-01T00:00:00+00:00",
            "2025-01-01T00:00:00+00:00",
        )
        # Must parse as valid ISO8601
        dt = datetime.fromisoformat(rpt.generated_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_empty_result_for_no_matching_records(self):
        engine = HIPAADisclosureAccountingEngine()
        rpt = engine.get_accounting(
            "ind-999",
            "2024-01-01T00:00:00+00:00",
            "2025-01-01T00:00:00+00:00",
        )
        assert rpt.records == []
        assert rpt.individual_id == "ind-999"

    def test_period_end_before_start_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        with pytest.raises(AccountingPeriodError):
            engine.get_accounting(
                "ind-001",
                "2025-01-01T00:00:00+00:00",
                "2024-01-01T00:00:00+00:00",
            )

    def test_period_exceeds_six_years_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        start = "2015-01-01T00:00:00+00:00"
        end = "2025-01-01T00:00:00+00:00"  # 10 years
        with pytest.raises(AccountingPeriodError):
            engine.get_accounting("ind-001", start, end)

    def test_exactly_six_years_allowed(self):
        engine = HIPAADisclosureAccountingEngine()
        start_dt = datetime(2018, 1, 1, tzinfo=timezone.utc)
        # Exactly 6*365+1 = 2191 days
        end_dt = start_dt + timedelta(days=2191)
        # Should not raise
        rpt = engine.get_accounting(
            "ind-001",
            _iso(start_dt),
            _iso(end_dt),
        )
        assert rpt.records == []

    def test_inclusive_period_boundary_start(self):
        """A record exactly at period_start should be included."""
        engine = HIPAADisclosureAccountingEngine()
        start_dt = datetime(2024, 3, 15, 0, 0, 0, tzinfo=timezone.utc)
        rec = _make_record(individual_id="ind-001", disclosed_at=_iso(start_dt))
        engine.record_disclosure(rec)
        rpt = engine.get_accounting(
            "ind-001",
            _iso(start_dt),
            _iso(start_dt + timedelta(days=1)),
        )
        assert len(rpt.records) == 1

    def test_inclusive_period_boundary_end(self):
        """A record exactly at period_end should be included."""
        engine = HIPAADisclosureAccountingEngine()
        end_dt = datetime(2024, 3, 15, 23, 59, 59, tzinfo=timezone.utc)
        rec = _make_record(individual_id="ind-001", disclosed_at=_iso(end_dt))
        engine.record_disclosure(rec)
        rpt = engine.get_accounting(
            "ind-001",
            _iso(end_dt - timedelta(days=1)),
            _iso(end_dt),
        )
        assert len(rpt.records) == 1


# ---------------------------------------------------------------------------
# HIPAADisclosureAccountingEngine — list_disclosures
# ---------------------------------------------------------------------------

class TestListDisclosures:
    def test_returns_all_for_individual(self):
        engine = HIPAADisclosureAccountingEngine()
        for _ in range(4):
            engine.record_disclosure(_make_record(individual_id="ind-A"))
        engine.record_disclosure(_make_record(individual_id="ind-B"))
        result = engine.list_disclosures("ind-A")
        assert len(result) == 4
        assert all(r.individual_id == "ind-A" for r in result)

    def test_returns_empty_for_unknown_individual(self):
        engine = HIPAADisclosureAccountingEngine()
        assert engine.list_disclosures("ind-unknown") == []

    def test_no_cross_individual_leakage(self):
        engine = HIPAADisclosureAccountingEngine()
        engine.record_disclosure(_make_record(individual_id="ind-X"))
        engine.record_disclosure(_make_record(individual_id="ind-Y"))
        result = engine.list_disclosures("ind-X")
        assert all(r.individual_id == "ind-X" for r in result)

    def test_insertion_order_preserved(self):
        engine = HIPAADisclosureAccountingEngine()
        ids = []
        for _ in range(3):
            rec = _make_record(individual_id="ind-Z")
            ids.append(rec.disclosure_id)
            engine.record_disclosure(rec)
        result = engine.list_disclosures("ind-Z")
        assert [r.disclosure_id for r in result] == ids


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestThreadSafety:
    def test_concurrent_writes(self):
        engine = HIPAADisclosureAccountingEngine()
        errors: list[Exception] = []

        def write_records(n: int) -> None:
            try:
                for _ in range(n):
                    engine.record_disclosure(_make_record(individual_id="ind-T"))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=write_records, args=(20,)) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        assert len(engine.list_disclosures("ind-T")) == 100

    def test_concurrent_reads_and_writes(self):
        engine = HIPAADisclosureAccountingEngine()
        # Pre-load some records
        for _ in range(10):
            engine.record_disclosure(_make_record(individual_id="ind-R"))

        read_results: list[int] = []
        errors: list[Exception] = []

        def read_loop() -> None:
            try:
                for _ in range(20):
                    r = engine.list_disclosures("ind-R")
                    read_results.append(len(r))
            except Exception as exc:
                errors.append(exc)

        def write_loop() -> None:
            try:
                for _ in range(10):
                    engine.record_disclosure(_make_record(individual_id="ind-R"))
            except Exception as exc:
                errors.append(exc)

        threads = (
            [threading.Thread(target=read_loop) for _ in range(3)]
            + [threading.Thread(target=write_loop) for _ in range(2)]
        )
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"


# ---------------------------------------------------------------------------
# to_dict round-trip integrity
# ---------------------------------------------------------------------------

class TestToDictRoundTrip:
    def test_record_to_dict_values(self):
        rec = PHIDisclosureRecord(
            disclosure_id="disc-123",
            individual_id="ind-001",
            recipient="State Health Board",
            disclosure_type=DisclosureType.PUBLIC_HEALTH,
            phi_description="Immunisation records",
            disclosed_at="2024-07-04T10:00:00+00:00",
            purpose="Outbreak investigation",
            regulatory_basis="45 CFR §164.512(b)",
        )
        d = rec.to_dict()
        assert d["disclosure_id"] == "disc-123"
        assert d["disclosure_type"] == "public_health"
        assert d["disclosed_at"] == "2024-07-04T10:00:00+00:00"

    def test_report_to_dict_contains_records(self):
        rec1 = _make_record(individual_id="ind-001")
        rec2 = _make_record(individual_id="ind-001")
        rpt = DisclosureAccountingReport(
            individual_id="ind-001",
            records=[rec1, rec2],
            period_start="2024-01-01T00:00:00+00:00",
            period_end="2025-01-01T00:00:00+00:00",
            generated_at="2025-01-02T00:00:00+00:00",
        )
        d = rpt.to_dict()
        assert len(d["records"]) == 2
        assert d["records"][0]["disclosure_id"] == rec1.disclosure_id
        assert d["records"][1]["disclosure_id"] == rec2.disclosure_id


# ---------------------------------------------------------------------------
# WQ-ATTEST-16: HIPAADisclosureAccountingEngine 89% -> >=90% — real behavior.
# _emit_violation (mock writer + incident engine), disclosed_at empty validation.
# ---------------------------------------------------------------------------

class TestHipaaAttest:
    def test_emit_violation_writes_record_and_promotes_incident(self):
        from unittest.mock import MagicMock
        writer = MagicMock()
        incident = MagicMock()
        engine = HIPAADisclosureAccountingEngine(control_writer=writer, incident_engine=incident)
        engine._emit_violation(
            individual_id="ind-x",
            violation_type="hipaa_disclosure_accounting_gap",
            detected_at=_iso(_now()),
        )
        writer.write.assert_called_once()
        violation = writer.write.call_args.kwargs["violation"]
        assert violation.control_id == "UCL-041"
        assert violation.actor_id == "ind-x"

    def test_emit_violation_none_writer_is_noop(self):
        engine = HIPAADisclosureAccountingEngine(control_writer=None)
        # Must not raise
        engine._emit_violation("ind-x", "vt", _iso(_now()))

    def test_record_disclosure_empty_disclosed_at_raises(self):
        engine = HIPAADisclosureAccountingEngine()
        rec = _make_record(disclosed_at="   ")  # whitespace -> empty after strip
        with pytest.raises(DisclosureRecordError) as exc:
            engine.record_disclosure(rec)
        assert exc.value.field == "disclosed_at"
