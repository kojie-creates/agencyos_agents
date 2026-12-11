# WQ-UNI-095
"""
WQ-UNI-095 — Tests for SEC Reg SCI Capacity & Availability Testing.

Covers:
  - Schema types: instantiation, frozen immutability, to_dict serialization.
  - Enumerations: all values present, string enum behavior.
  - SLATarget: instantiation and serialization.
  - CapacityTestEngine.run_capacity_test(): happy path, validation errors.
  - CapacityTestEngine.record_availability(): happy path, validation errors.
  - CapacityTestEngine.check_sla_compliance(): compliance logic, edge cases.
  - CapacityTestEngine.get_test_history(): filtering, sorting, limiting.
  - CapacityTestStore: CRUD operations for all record types.
  - Capacity status derivation logic: adequate, degraded, insufficient thresholds.
  - ISO8601 timestamp validation on all records.
  - UCL control ID traceability on all records.

Depends on:
  - WQ-UNI-013 (US Financial Compliance Layer)
  - WQ-UNI-006 (Drift Detection)
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.sec_reg_sci.capacity_testing import (
    AvailabilityRecord,
    AvailabilityStatus,
    CapacityStatus,
    CapacityTestEngine,
    CapacityTestResult,
    CapacityTestStore,
    SLAComplianceResult,
    SLATarget,
    TestType,
    create_capacity_test_engine,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store() -> CapacityTestStore:
    return CapacityTestStore()


@pytest.fixture
def engine(store: CapacityTestStore) -> CapacityTestEngine:
    return CapacityTestEngine(store)


@pytest.fixture
def sample_sla_target() -> SLATarget:
    return SLATarget(
        target_id="sla-001",
        system_id="sys-trading-001",
        availability_pct=99.9,
        response_time_ms=200.0,
        throughput_tps=1000.0,
        capacity_buffer=20.0,
        measurement_window=24,
        effective_date="2026-01-01",
    )


# ---------------------------------------------------------------------------
# Enumeration tests
# ---------------------------------------------------------------------------

class TestCapacityStatus:
    def test_all_values_present(self):
        values = {s.value for s in CapacityStatus}
        assert values == {"adequate", "insufficient", "degraded", "unknown"}

    def test_is_str_enum(self):
        assert isinstance(CapacityStatus.adequate, str)
        assert CapacityStatus.adequate == "adequate"

    def test_membership(self):
        assert CapacityStatus.adequate in CapacityStatus


class TestAvailabilityStatus:
    def test_all_values_present(self):
        values = {s.value for s in AvailabilityStatus}
        assert values == {"available", "unavailable", "degraded", "maintenance"}

    def test_is_str_enum(self):
        assert isinstance(AvailabilityStatus.available, str)
        assert AvailabilityStatus.available == "available"


class TestTestType:
    def test_all_values_present(self):
        values = {t.value for t in TestType}
        expected = {
            "load_test", "stress_test", "spike_test",
            "endurance_test", "scalability_test"
        }
        assert values == expected

    def test_is_str_enum(self):
        assert isinstance(TestType.load_test, str)
        assert TestType.load_test == "load_test"


# ---------------------------------------------------------------------------
# SLATarget tests
# ---------------------------------------------------------------------------

class TestSLATarget:
    def test_instantiation(self):
        target = SLATarget(
            target_id="sla-001",
            system_id="sys-001",
            availability_pct=99.9,
            response_time_ms=100.0,
            throughput_tps=500.0,
            capacity_buffer=25.0,
            measurement_window=12,
            effective_date="2026-04-14",
        )
        assert target.target_id == "sla-001"
        assert target.system_id == "sys-001"
        assert target.availability_pct == 99.9

    def test_frozen(self):
        target = SLATarget(
            target_id="sla-001",
            system_id="sys-001",
            availability_pct=99.9,
            response_time_ms=100.0,
            throughput_tps=500.0,
            capacity_buffer=25.0,
            measurement_window=12,
            effective_date="2026-04-14",
        )
        with pytest.raises((AttributeError, TypeError)):
            target.availability_pct = 99.99  # type: ignore[misc]

    def test_to_dict(self):
        target = SLATarget(
            target_id="sla-001",
            system_id="sys-001",
            availability_pct=99.9,
            response_time_ms=100.0,
            throughput_tps=500.0,
            capacity_buffer=25.0,
            measurement_window=12,
            effective_date="2026-04-14",
        )
        d = target.to_dict()
        assert d["target_id"] == "sla-001"
        assert d["system_id"] == "sys-001"
        assert d["availability_pct"] == 99.9
        assert d["response_time_ms"] == 100.0


# ---------------------------------------------------------------------------
# CapacityTestResult tests
# ---------------------------------------------------------------------------

class TestCapacityTestResult:
    def _make_result(self, status: CapacityStatus = CapacityStatus.adequate) -> CapacityTestResult:
        return CapacityTestResult(
            test_id="test-001",
            system_id="sys-001",
            test_type=TestType.load_test,
            status=status,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=950.0,
            capacity_utilized=60.0,
            capacity_remaining=40.0,
            ucl_control_id="ucl-014-001",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
            recorded_at="2026-04-14T10:30:01+00:00",
            notes="Test run",
        )

    def test_instantiation(self):
        result = self._make_result()
        assert result.test_id == "test-001"
        assert result.system_id == "sys-001"
        assert result.status == CapacityStatus.adequate
        assert result.peak_load == 1000.0

    def test_frozen(self):
        result = self._make_result()
        with pytest.raises((AttributeError, TypeError)):
            result.status = CapacityStatus.insufficient  # type: ignore[misc]

    def test_to_dict(self):
        result = self._make_result()
        d = result.to_dict()
        assert d["test_id"] == "test-001"
        assert d["system_id"] == "sys-001"
        assert d["test_type"] == "load_test"
        assert d["status"] == "adequate"
        assert d["ucl_control_id"] == "ucl-014-001"

    def test_all_fields_present(self):
        result = self._make_result()
        assert result.notes == "Test run"
        assert result.capacity_remaining == 40.0
        assert result.error_rate_pct == 0.1


# ---------------------------------------------------------------------------
# AvailabilityRecord tests
# ---------------------------------------------------------------------------

class TestAvailabilityRecord:
    def _make_record(self, status: AvailabilityStatus = AvailabilityStatus.available) -> AvailabilityRecord:
        return AvailabilityRecord(
            record_id="avail-001",
            system_id="sys-001",
            status=status,
            is_available=(status == AvailabilityStatus.available),
            response_time_ms=45.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
            recorded_at="2026-04-14T10:00:01+00:00",
            notes="Measurement",
        )

    def test_instantiation(self):
        record = self._make_record()
        assert record.record_id == "avail-001"
        assert record.system_id == "sys-001"
        assert record.is_available is True

    def test_frozen(self):
        record = self._make_record()
        with pytest.raises((AttributeError, TypeError)):
            record.status = AvailabilityStatus.unavailable  # type: ignore[misc]

    def test_to_dict(self):
        record = self._make_record()
        d = record.to_dict()
        assert d["record_id"] == "avail-001"
        assert d["system_id"] == "sys-001"
        assert d["status"] == "available"
        assert d["is_available"] is True

    def test_unavailable_status(self):
        record = self._make_record(AvailabilityStatus.unavailable)
        assert record.status == AvailabilityStatus.unavailable
        assert record.is_available is False


# ---------------------------------------------------------------------------
# SLAComplianceResult tests
# ---------------------------------------------------------------------------

class TestSLAComplianceResult:
    def _make_result(self, is_compliant: bool = True) -> SLAComplianceResult:
        return SLAComplianceResult(
            compliance_id="compliance-001",
            system_id="sys-001",
            sla_target_id="sla-001",
            is_compliant=is_compliant,
            availability_pct=99.95,
            availability_target=99.9,
            response_time_avg=45.0,
            response_time_target=100.0,
            throughput_avg=980.0,
            throughput_target=950.0,
            capacity_status=CapacityStatus.adequate,
            evaluation_window=24,
            ucl_control_id="ucl-014-001",
            evaluated_at="2026-04-14T11:00:00+00:00",
        )

    def test_instantiation(self):
        result = self._make_result()
        assert result.is_compliant is True
        assert result.availability_pct == 99.95

    def test_frozen(self):
        result = self._make_result()
        with pytest.raises((AttributeError, TypeError)):
            result.is_compliant = False  # type: ignore[misc]

    def test_to_dict(self):
        result = self._make_result()
        d = result.to_dict()
        assert d["compliance_id"] == "compliance-001"
        assert d["is_compliant"] is True
        assert d["capacity_status"] == "adequate"


# ---------------------------------------------------------------------------
# CapacityTestStore tests
# ---------------------------------------------------------------------------

class TestCapacityTestStore:
    def test_register_sla_target(self, store: CapacityTestStore):
        target = SLATarget(
            target_id="sla-001",
            system_id="sys-001",
            availability_pct=99.9,
            response_time_ms=100.0,
            throughput_tps=500.0,
            capacity_buffer=20.0,
            measurement_window=24,
            effective_date="2026-01-01",
        )
        store.register_sla_target(target)
        retrieved = store.get_sla_target("sla-001")
        assert retrieved is not None
        assert retrieved.target_id == "sla-001"

    def test_get_sla_target_not_found(self, store: CapacityTestStore):
        result = store.get_sla_target("nonexistent")
        assert result is None

    def test_get_sla_targets_by_system(self, store: CapacityTestStore):
        for i in range(3):
            store.register_sla_target(SLATarget(
                target_id=f"sla-{i:03d}",
                system_id="sys-001",
                availability_pct=99.9,
                response_time_ms=100.0,
                throughput_tps=500.0,
                capacity_buffer=20.0,
                measurement_window=24,
                effective_date="2026-01-01",
            ))
        targets = store.get_sla_targets_by_system("sys-001")
        assert len(targets) == 3

    def test_record_test_result(self, store: CapacityTestStore):
        result = CapacityTestResult(
            test_id="test-001",
            system_id="sys-001",
            test_type=TestType.load_test,
            status=CapacityStatus.adequate,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=950.0,
            capacity_utilized=60.0,
            capacity_remaining=40.0,
            ucl_control_id="ucl-014-001",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
            recorded_at="2026-04-14T10:30:01+00:00",
            notes=None,
        )
        store.record_test_result(result)
        retrieved = store.get_test_result("test-001")
        assert retrieved is not None
        assert retrieved.test_id == "test-001"

    def test_get_test_result_not_found(self, store: CapacityTestStore):
        result = store.get_test_result("nonexistent")
        assert result is None

    def test_get_test_results_by_system(self, store: CapacityTestStore):
        for i in range(3):
            store.record_test_result(CapacityTestResult(
                test_id=f"test-{i:03d}",
                system_id="sys-001",
                test_type=TestType.load_test,
                status=CapacityStatus.adequate,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                capacity_remaining=40.0,
                ucl_control_id="ucl-014-001",
                test_started_at="2026-04-14T10:00:00+00:00",
                test_completed_at="2026-04-14T10:30:00+00:00",
                recorded_at="2026-04-14T10:30:01+00:00",
                notes=None,
            ))
        results = store.get_test_results_by_system("sys-001")
        assert len(results) == 3

    def test_record_availability(self, store: CapacityTestStore):
        record = AvailabilityRecord(
            record_id="avail-001",
            system_id="sys-001",
            status=AvailabilityStatus.available,
            is_available=True,
            response_time_ms=45.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
            recorded_at="2026-04-14T10:00:01+00:00",
            notes=None,
        )
        store.record_availability(record)
        retrieved = store.get_availability_record("avail-001")
        assert retrieved is not None
        assert retrieved.record_id == "avail-001"

    def test_get_availability_by_system(self, store: CapacityTestStore):
        for i in range(3):
            store.record_availability(AvailabilityRecord(
                record_id=f"avail-{i:03d}",
                system_id="sys-001",
                status=AvailabilityStatus.available,
                is_available=True,
                response_time_ms=45.0,
                sla_target_id="sla-001",
                ucl_control_id="ucl-014-001",
                measured_at=f"2026-04-14T10:0{i}:00+00:00",
                recorded_at=f"2026-04-14T10:0{i}:01+00:00",
                notes=None,
            ))
        records = store.get_availability_by_system("sys-001")
        assert len(records) == 3

    def test_record_sla_compliance(self, store: CapacityTestStore):
        result = SLAComplianceResult(
            compliance_id="compliance-001",
            system_id="sys-001",
            sla_target_id="sla-001",
            is_compliant=True,
            availability_pct=99.95,
            availability_target=99.9,
            response_time_avg=45.0,
            response_time_target=100.0,
            throughput_avg=980.0,
            throughput_target=950.0,
            capacity_status=CapacityStatus.adequate,
            evaluation_window=24,
            ucl_control_id="ucl-014-001",
            evaluated_at="2026-04-14T11:00:00+00:00",
        )
        store.record_sla_compliance(result)
        results = store.get_sla_compliance_results("sys-001")
        assert len(results) == 1


# ---------------------------------------------------------------------------
# run_capacity_test() tests
# ---------------------------------------------------------------------------

class TestRunCapacityTest:
    def test_happy_path(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=950.0,
            capacity_utilized=60.0,
            ucl_control_id="ucl-014-001",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
        )
        assert result.test_id is not None
        assert result.system_id == "sys-001"
        assert result.test_type == TestType.load_test
        assert result.status == CapacityStatus.adequate
        assert result.ucl_control_id == "ucl-014-001"

    def test_capacity_utilized_high_returns_insufficient(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.stress_test,
            peak_load=1500.0,
            avg_response_ms=200.0,
            p95_response_ms=350.0,
            p99_response_ms=500.0,
            error_rate_pct=0.5,
            throughput_tps=800.0,
            capacity_utilized=90.0,  # > 85%
            ucl_control_id="ucl-014-002",
            test_started_at="2026-04-14T11:00:00+00:00",
            test_completed_at="2026-04-14T11:30:00+00:00",
        )
        assert result.status == CapacityStatus.insufficient
        assert result.capacity_remaining == 10.0

    def test_error_rate_high_returns_insufficient(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.stress_test,
            peak_load=1200.0,
            avg_response_ms=150.0,
            p95_response_ms=250.0,
            p99_response_ms=400.0,
            error_rate_pct=6.0,  # > 5%
            throughput_tps=900.0,
            capacity_utilized=75.0,
            ucl_control_id="ucl-014-003",
            test_started_at="2026-04-14T12:00:00+00:00",
            test_completed_at="2026-04-14T12:30:00+00:00",
        )
        assert result.status == CapacityStatus.insufficient

    def test_moderate_utilization_returns_degraded(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1100.0,
            avg_response_ms=80.0,
            p95_response_ms=150.0,
            p99_response_ms=200.0,
            error_rate_pct=0.5,
            throughput_tps=920.0,
            capacity_utilized=75.0,  # 70% < x <= 85%
            ucl_control_id="ucl-014-004",
            test_started_at="2026-04-14T13:00:00+00:00",
            test_completed_at="2026-04-14T13:30:00+00:00",
        )
        assert result.status == CapacityStatus.degraded

    def test_moderate_error_rate_returns_degraded(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1000.0,
            avg_response_ms=60.0,
            p95_response_ms=120.0,
            p99_response_ms=180.0,
            error_rate_pct=2.0,  # 1% < x <= 5%
            throughput_tps=940.0,
            capacity_utilized=65.0,
            ucl_control_id="ucl-014-005",
            test_started_at="2026-04-14T14:00:00+00:00",
            test_completed_at="2026-04-14T14:30:00+00:00",
        )
        assert result.status == CapacityStatus.degraded

    def test_invalid_capacity_utilized_negative_raises(self, engine: CapacityTestEngine):
        with pytest.raises(ValueError, match="capacity_utilized"):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=-10.0,
                ucl_control_id="ucl-014-006",
                test_started_at="2026-04-14T15:00:00+00:00",
                test_completed_at="2026-04-14T15:30:00+00:00",
            )

    def test_invalid_capacity_utilized_over_100_raises(self, engine: CapacityTestEngine):
        with pytest.raises(ValueError, match="capacity_utilized"):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=150.0,
                ucl_control_id="ucl-014-007",
                test_started_at="2026-04-14T16:00:00+00:00",
                test_completed_at="2026-04-14T16:30:00+00:00",
            )

    def test_invalid_error_rate_negative_raises(self, engine: CapacityTestEngine):
        with pytest.raises(ValueError, match="error_rate_pct"):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=-1.0,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id="ucl-014-008",
                test_started_at="2026-04-14T17:00:00+00:00",
                test_completed_at="2026-04-14T17:30:00+00:00",
            )

    def test_invalid_peak_load_negative_raises(self, engine: CapacityTestEngine):
        with pytest.raises(ValueError, match="peak_load"):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=-100.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id="ucl-014-009",
                test_started_at="2026-04-14T18:00:00+00:00",
                test_completed_at="2026-04-14T18:30:00+00:00",
            )

    def test_invalid_throughput_negative_raises(self, engine: CapacityTestEngine):
        with pytest.raises(ValueError, match="throughput_tps"):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=-500.0,
                capacity_utilized=60.0,
                ucl_control_id="ucl-014-010",
                test_started_at="2026-04-14T19:00:00+00:00",
                test_completed_at="2026-04-14T19:30:00+00:00",
            )

    def test_result_has_uuid(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=950.0,
            capacity_utilized=60.0,
            ucl_control_id="ucl-014-011",
            test_started_at="2026-04-14T20:00:00+00:00",
            test_completed_at="2026-04-14T20:30:00+00:00",
        )
        # Should be a valid UUID format
        assert len(result.test_id) == 36  # UUID4 string length


# ---------------------------------------------------------------------------
# record_availability() tests
# ---------------------------------------------------------------------------

class TestRecordAvailability:
    def test_happy_path(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=45.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        assert record.record_id is not None
        assert record.system_id == "sys-001"
        assert record.is_available is True
        assert record.ucl_control_id == "ucl-014-001"

    def test_unavailable_status(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.unavailable,
            response_time_ms=0.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-002",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        assert record.status == AvailabilityStatus.unavailable
        assert record.is_available is False

    def test_maintenance_status(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.maintenance,
            response_time_ms=0.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-003",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        assert record.status == AvailabilityStatus.maintenance

    def test_invalid_response_time_negative_raises(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        with pytest.raises(ValueError, match="response_time_ms"):
            engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=-10.0,
                sla_target_id="sla-001",
                ucl_control_id="ucl-014-004",
                measured_at="2026-04-14T10:00:00+00:00",
            )

    def test_sla_target_not_found_raises(self, engine: CapacityTestEngine):
        with pytest.raises(ValueError, match="SLA target"):
            engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=45.0,
                sla_target_id="nonexistent",
                ucl_control_id="ucl-014-005",
                measured_at="2026-04-14T10:00:00+00:00",
            )

    def test_record_has_uuid(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=45.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-006",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        assert len(record.record_id) == 36  # UUID4 string length


# ---------------------------------------------------------------------------
# check_sla_compliance() tests
# ---------------------------------------------------------------------------

class TestCheckSLACompliance:
    def _setup_test_data(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        # Add some availability records
        for i in range(10):
            engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=40.0 + i,
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-{i:03d}",
                measured_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
            )
        # Add a capacity test result
        engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=1100.0,  # Above target
            capacity_utilized=60.0,
            ucl_control_id="ucl-014-cap",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
        )

    def test_compliant_system(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        self._setup_test_data(engine, sample_sla_target)
        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=engine._store.list_all_availability_records(),
            capacity_status=CapacityStatus.adequate,
            ucl_control_id="ucl-014-check",
            evaluation_window=24,
        )
        assert result.is_compliant is True
        assert result.availability_pct == 100.0

    def test_non_compliant_availability_below_target(
        self, engine: CapacityTestEngine, sample_sla_target: SLATarget
    ):
        engine._store.register_sla_target(sample_sla_target)
        # Add records with some unavailable periods
        records = []
        for i in range(10):
            status = AvailabilityStatus.available if i < 9 else AvailabilityStatus.unavailable
            record = engine.record_availability(
                system_id="sys-001",
                status=status,
                response_time_ms=40.0,
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-{i:03d}",
                measured_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
            )
            records.append(record)

        engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=1100.0,
            capacity_utilized=60.0,
            ucl_control_id="ucl-014-cap",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
        )

        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=records,
            capacity_status=CapacityStatus.adequate,
            ucl_control_id="ucl-014-check",
            evaluation_window=24,
        )
        # 9/10 = 90% availability, target is 99.9%
        assert result.availability_pct == 90.0
        assert result.is_compliant is False

    def test_non_compliant_response_time_exceeds_target(
        self, engine: CapacityTestEngine, sample_sla_target: SLATarget
    ):
        engine._store.register_sla_target(sample_sla_target)
        # Add records with high response times
        records = []
        for i in range(5):
            record = engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=300.0,  # Above 200ms target
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-{i:03d}",
                measured_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
            )
            records.append(record)

        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=records,
            capacity_status=CapacityStatus.adequate,
            ucl_control_id="ucl-014-check",
            evaluation_window=24,
        )
        assert result.response_time_avg == 300.0
        assert result.is_compliant is False

    def test_non_compliant_throughput_below_target(
        self, engine: CapacityTestEngine, sample_sla_target: SLATarget
    ):
        engine._store.register_sla_target(sample_sla_target)
        # Add availability record
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        # Add capacity test with low throughput
        engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=500.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=400.0,  # Below 1000 target
            capacity_utilized=60.0,
            ucl_control_id="ucl-014-cap",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
        )

        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=[record],
            capacity_status=CapacityStatus.adequate,
            ucl_control_id="ucl-014-check",
            evaluation_window=24,
        )
        assert result.is_compliant is False

    def test_non_compliant_capacity_insufficient(
        self, engine: CapacityTestEngine, sample_sla_target: SLATarget
    ):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )

        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=[record],
            capacity_status=CapacityStatus.insufficient,
            ucl_control_id="ucl-014-check",
            evaluation_window=24,
        )
        assert result.is_compliant is False

    def test_sla_target_not_found_raises(self, engine: CapacityTestEngine):
        with pytest.raises(ValueError, match="SLA target"):
            engine.check_sla_compliance(
                system_id="sys-001",
                sla_target_id="nonexistent",
                availability_records=[],
                capacity_status=CapacityStatus.adequate,
                ucl_control_id="ucl-014-check",
                evaluation_window=24,
            )

    def test_no_availability_records_raises(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        with pytest.raises(ValueError, match="availability record"):
            engine.check_sla_compliance(
                system_id="sys-001",
                sla_target_id="sla-001",
                availability_records=[],
                capacity_status=CapacityStatus.adequate,
                ucl_control_id="ucl-014-check",
                evaluation_window=24,
            )

    def test_no_matching_records_raises(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        # Register SLA target for sys-001
        engine._store.register_sla_target(sample_sla_target)
        # Register a different SLA target for sys-other
        other_sla = SLATarget(
            target_id="sla-other",
            system_id="sys-other",
            availability_pct=99.0,
            response_time_ms=300.0,
            throughput_tps=500.0,
            capacity_buffer=15.0,
            measurement_window=12,
            effective_date="2026-01-01",
        )
        engine._store.register_sla_target(other_sla)
        # Add record for different system with different SLA target
        engine.record_availability(
            system_id="sys-other",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-other",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        with pytest.raises(ValueError, match="No availability records found"):
            engine.check_sla_compliance(
                system_id="sys-001",
                sla_target_id="sla-001",
                availability_records=engine._store.list_all_availability_records(),
                capacity_status=CapacityStatus.adequate,
                ucl_control_id="ucl-014-check",
                evaluation_window=24,
            )

    def test_result_has_uuid(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        self._setup_test_data(engine, sample_sla_target)
        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=engine._store.list_all_availability_records(),
            capacity_status=CapacityStatus.adequate,
            ucl_control_id="ucl-014-check",
            evaluation_window=24,
        )
        assert len(result.compliance_id) == 36  # UUID4 string length


# ---------------------------------------------------------------------------
# get_test_history() tests
# ---------------------------------------------------------------------------

class TestGetTestHistory:
    def test_returns_all_tests(self, engine: CapacityTestEngine):
        for i in range(5):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id=f"ucl-014-{i:03d}",
                test_started_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
                test_completed_at=f"2026-04-14T{10+i:02d}:30:00+00:00",
            )
        history = engine.get_test_history()
        assert len(history) == 5

    def test_filter_by_system_id(self, engine: CapacityTestEngine):
        for i in range(3):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id=f"ucl-014-{i:03d}",
                test_started_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
                test_completed_at=f"2026-04-14T{10+i:02d}:30:00+00:00",
            )
        for i in range(2):
            engine.run_capacity_test(
                system_id="sys-002",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id=f"ucl-014-1{i:02d}",
                test_started_at=f"2026-04-14T{13+i:02d}:00:00+00:00",
                test_completed_at=f"2026-04-14T{13+i:02d}:30:00+00:00",
            )
        history = engine.get_test_history(system_id="sys-001")
        assert len(history) == 3
        assert all(r.system_id == "sys-001" for r in history)

    def test_filter_by_test_type(self, engine: CapacityTestEngine):
        for i in range(3):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id=f"ucl-014-{i:03d}",
                test_started_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
                test_completed_at=f"2026-04-14T{10+i:02d}:30:00+00:00",
            )
        for i in range(2):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.stress_test,
                peak_load=1500.0,
                avg_response_ms=100.0,
                p95_response_ms=200.0,
                p99_response_ms=300.0,
                error_rate_pct=0.5,
                throughput_tps=800.0,
                capacity_utilized=80.0,
                ucl_control_id=f"ucl-014-1{i:02d}",
                test_started_at=f"2026-04-14T{13+i:02d}:00:00+00:00",
                test_completed_at=f"2026-04-14T{13+i:02d}:30:00+00:00",
            )
        history = engine.get_test_history(test_type=TestType.load_test)
        assert len(history) == 3
        assert all(r.test_type == TestType.load_test for r in history)

    def test_limit_applied(self, engine: CapacityTestEngine):
        for i in range(10):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id=f"ucl-014-{i:03d}",
                test_started_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
                test_completed_at=f"2026-04-14T{10+i:02d}:30:00+00:00",
            )
        history = engine.get_test_history(limit=5)
        assert len(history) == 5

    def test_sorted_by_completed_at_descending(self, engine: CapacityTestEngine):
        for i in range(5):
            engine.run_capacity_test(
                system_id="sys-001",
                test_type=TestType.load_test,
                peak_load=1000.0,
                avg_response_ms=50.0,
                p95_response_ms=100.0,
                p99_response_ms=150.0,
                error_rate_pct=0.1,
                throughput_tps=950.0,
                capacity_utilized=60.0,
                ucl_control_id=f"ucl-014-{i:03d}",
                test_started_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
                test_completed_at=f"2026-04-14T{10+i:02d}:30:00+00:00",
            )
        history = engine.get_test_history()
        # Most recent should be first
        assert history[0].test_completed_at > history[-1].test_completed_at

    def test_empty_history(self, engine: CapacityTestEngine):
        history = engine.get_test_history()
        assert len(history) == 0


# ---------------------------------------------------------------------------
# get_availability_history() tests
# ---------------------------------------------------------------------------

class TestGetAvailabilityHistory:
    def test_returns_all_records(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        for i in range(5):
            engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=40.0 + i,
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-{i:03d}",
                measured_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
            )
        history = engine.get_availability_history()
        assert len(history) == 5

    def test_filter_by_system_id(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        for i in range(3):
            engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=40.0,
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-{i:03d}",
                measured_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
            )
        for i in range(2):
            engine.record_availability(
                system_id="sys-002",
                status=AvailabilityStatus.available,
                response_time_ms=40.0,
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-1{i:02d}",
                measured_at=f"2026-04-14T{13+i:02d}:00:00+00:00",
            )
        history = engine.get_availability_history(system_id="sys-001")
        assert len(history) == 3

    def test_limit_applied(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        for i in range(10):
            engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=40.0,
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-{i:03d}",
                measured_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
            )
        history = engine.get_availability_history(limit=5)
        assert len(history) == 5

    def test_sorted_by_measured_at_descending(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        for i in range(5):
            engine.record_availability(
                system_id="sys-001",
                status=AvailabilityStatus.available,
                response_time_ms=40.0,
                sla_target_id="sla-001",
                ucl_control_id=f"ucl-014-{i:03d}",
                measured_at=f"2026-04-14T{10+i:02d}:00:00+00:00",
            )
        history = engine.get_availability_history()
        assert history[0].measured_at > history[-1].measured_at


# ---------------------------------------------------------------------------
# get_sla_compliance_history() tests
# ---------------------------------------------------------------------------

class TestGetSLAComplianceHistory:
    def test_returns_all_results(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        for i in range(3):
            engine.check_sla_compliance(
                system_id="sys-001",
                sla_target_id="sla-001",
                availability_records=[record],
                capacity_status=CapacityStatus.adequate,
                ucl_control_id=f"ucl-014-check-{i}",
                evaluation_window=24,
            )
        history = engine.get_sla_compliance_history()
        assert len(history) == 3

    def test_filter_by_system_id(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record1 = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        record2 = engine.record_availability(
            system_id="sys-002",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-002",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        for i in range(2):
            engine.check_sla_compliance(
                system_id="sys-001",
                sla_target_id="sla-001",
                availability_records=[record1],
                capacity_status=CapacityStatus.adequate,
                ucl_control_id=f"ucl-014-check-1{i}",
                evaluation_window=24,
            )
        for i in range(1):
            engine.check_sla_compliance(
                system_id="sys-002",
                sla_target_id="sla-001",
                availability_records=[record2],
                capacity_status=CapacityStatus.adequate,
                ucl_control_id=f"ucl-014-check-2{i}",
                evaluation_window=24,
            )
        history = engine.get_sla_compliance_history(system_id="sys-001")
        assert len(history) == 2

    def test_limit_applied(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        for i in range(10):
            engine.check_sla_compliance(
                system_id="sys-001",
                sla_target_id="sla-001",
                availability_records=[record],
                capacity_status=CapacityStatus.adequate,
                ucl_control_id=f"ucl-014-check-{i}",
                evaluation_window=24,
            )
        history = engine.get_sla_compliance_history(limit=5)
        assert len(history) == 5


# ---------------------------------------------------------------------------
# Factory function tests
# ---------------------------------------------------------------------------

class TestCreateCapacityTestEngine:
    def test_creates_engine_and_store(self):
        engine, store = create_capacity_test_engine()
        assert isinstance(engine, CapacityTestEngine)
        assert isinstance(store, CapacityTestStore)

    def test_engine_uses_provided_store(self):
        engine, store = create_capacity_test_engine()
        # Verify engine can access store
        target = SLATarget(
            target_id="sla-001",
            system_id="sys-001",
            availability_pct=99.9,
            response_time_ms=100.0,
            throughput_tps=500.0,
            capacity_buffer=20.0,
            measurement_window=24,
            effective_date="2026-01-01",
        )
        store.register_sla_target(target)
        retrieved = engine._store.get_sla_target("sla-001")
        assert retrieved is not None


# ---------------------------------------------------------------------------
# ISO8601 timestamp validation tests
# ---------------------------------------------------------------------------

class TestISO8601Timestamps:
    def test_capacity_test_result_timestamps_parseable(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=950.0,
            capacity_utilized=60.0,
            ucl_control_id="ucl-014-001",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
        )
        # All timestamps should be parseable
        datetime.fromisoformat(result.test_started_at)
        datetime.fromisoformat(result.test_completed_at)
        datetime.fromisoformat(result.recorded_at)

    def test_availability_record_timestamps_parseable(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        datetime.fromisoformat(record.measured_at)
        datetime.fromisoformat(record.recorded_at)

    def test_sla_compliance_result_timestamp_parseable(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=[record],
            capacity_status=CapacityStatus.adequate,
            ucl_control_id="ucl-014-check",
            evaluation_window=24,
        )
        datetime.fromisoformat(result.evaluated_at)


# ---------------------------------------------------------------------------
# UCL control ID traceability tests
# ---------------------------------------------------------------------------

class TestUCLControlTraceability:
    def test_capacity_test_result_has_ucl_control_id(self, engine: CapacityTestEngine):
        result = engine.run_capacity_test(
            system_id="sys-001",
            test_type=TestType.load_test,
            peak_load=1000.0,
            avg_response_ms=50.0,
            p95_response_ms=100.0,
            p99_response_ms=150.0,
            error_rate_pct=0.1,
            throughput_tps=950.0,
            capacity_utilized=60.0,
            ucl_control_id="ucl-014-test",
            test_started_at="2026-04-14T10:00:00+00:00",
            test_completed_at="2026-04-14T10:30:00+00:00",
        )
        assert result.ucl_control_id == "ucl-014-test"

    def test_availability_record_has_ucl_control_id(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-avail",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        assert record.ucl_control_id == "ucl-014-avail"

    def test_sla_compliance_result_has_ucl_control_id(self, engine: CapacityTestEngine, sample_sla_target: SLATarget):
        engine._store.register_sla_target(sample_sla_target)
        record = engine.record_availability(
            system_id="sys-001",
            status=AvailabilityStatus.available,
            response_time_ms=40.0,
            sla_target_id="sla-001",
            ucl_control_id="ucl-014-001",
            measured_at="2026-04-14T10:00:00+00:00",
        )
        result = engine.check_sla_compliance(
            system_id="sys-001",
            sla_target_id="sla-001",
            availability_records=[record],
            capacity_status=CapacityStatus.adequate,
            ucl_control_id="ucl-014-compliance",
            evaluation_window=24,
        )
        assert result.ucl_control_id == "ucl-014-compliance"
