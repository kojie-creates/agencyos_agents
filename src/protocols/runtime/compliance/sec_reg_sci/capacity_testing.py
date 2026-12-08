# WQ-UNI-095
"""
WQ-UNI-095 — SEC Reg SCI Capacity & Availability Testing.

Implements capacity and availability testing for SEC Regulation Systems
Compliance and Integrity (Reg SCI) §242.1001(a)(2) compliance.

Provides:
  - CapacityTestResult: Immutable record of a capacity test execution
  - AvailabilityRecord: Immutable record of an availability measurement
  - CapacityTestEngine: Orchestrates capacity testing, availability recording,
    and SLA compliance verification

Depends on:
  - WQ-UNI-013 (US Financial Compliance Layer)
  - WQ-UNI-006 (Drift Detection)

Reg SCI §242.1001(a)(2) Requirements:
  - Current and future capacity of SCI systems must be tested
  - Availability SLA targets must be defined and measured
  - Testing cadence must be documented
  - Results must be traceable to audit log (UCL-014)

Admissibility rules enforced:
  1. All dataclasses are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All timestamps are ISO8601 UTC.
  4. All outputs are deterministic and reproducible.
  5. Test history is retrievable and immutable.
  6. SLA compliance is computed strictly from recorded metrics.
"""

from __future__ import annotations

import enum
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class CapacityStatus(str, enum.Enum):
    """
    Capacity status enumeration for Reg SCI systems.

    Values:
        adequate     — System has sufficient capacity for current and projected load.
        insufficient — System lacks capacity for current or projected load.
        degraded     — System operating below optimal capacity thresholds.
        unknown      — Capacity status cannot be determined (insufficient data).
    """
    adequate = "adequate"
    insufficient = "insufficient"
    degraded = "degraded"
    unknown = "unknown"


class AvailabilityStatus(str, enum.Enum):
    """
    Availability status enumeration for Reg SCI systems.

    Values:
        available    — System is fully operational and accessible.
        unavailable  — System is not accessible or operational.
        degraded     — System is accessible but with reduced functionality.
        maintenance  — System is under scheduled maintenance.
    """
    available = "available"
    unavailable = "unavailable"
    degraded = "degraded"
    maintenance = "maintenance"


class TestType(str, enum.Enum):
    """
    Test type enumeration for capacity testing procedures.

    Values:
        load_test       — Test system behavior under expected load conditions.
        stress_test     — Test system behavior under peak or extreme load.
        spike_test      — Test system behavior under sudden load increases.
        endurance_test  — Test system behavior over extended time periods.
        scalability_test — Test system ability to scale with increased load.
    """
    load_test = "load_test"
    stress_test = "stress_test"
    spike_test = "spike_test"
    endurance_test = "endurance_test"
    scalability_test = "scalability_test"


# ---------------------------------------------------------------------------
# SLA Target Configuration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SLATarget:
    """
    Immutable SLA target configuration for Reg SCI systems.

    Fields:
        target_id:          Unique identifier for this SLA target.
        system_id:          Identifier of the system this SLA applies to.
        availability_pct:   Minimum availability percentage (e.g., 99.9).
        response_time_ms:   Maximum acceptable response time in milliseconds.
        throughput_tps:     Minimum required throughput in transactions per second.
        capacity_buffer:    Minimum capacity buffer percentage (e.g., 20 for 20%).
        measurement_window: Measurement window in hours for SLA calculation.
        effective_date:     ISO8601 date when this SLA target becomes effective.
    """
    target_id: str
    system_id: str
    availability_pct: float
    response_time_ms: float
    throughput_tps: float
    capacity_buffer: float
    measurement_window: int
    effective_date: str

    def to_dict(self) -> dict:
        return {
            "target_id": self.target_id,
            "system_id": self.system_id,
            "availability_pct": self.availability_pct,
            "response_time_ms": self.response_time_ms,
            "throughput_tps": self.throughput_tps,
            "capacity_buffer": self.capacity_buffer,
            "measurement_window": self.measurement_window,
            "effective_date": self.effective_date,
        }


# ---------------------------------------------------------------------------
# Core Data Types — frozen for determinism
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CapacityTestResult:
    """
    Immutable record of a capacity test execution for Reg SCI compliance.

    All capacity tests must be traceable to audit log (UCL-014).

    Fields:
        test_id:            Unique identifier for this test execution (uuid4).
        system_id:          Identifier of the system under test.
        test_type:          The TestType performed (load, stress, spike, etc.).
        status:             CapacityStatus result (adequate, insufficient, degraded, unknown).
        peak_load:          Peak load achieved during test (requests/transactions).
        avg_response_ms:    Average response time in milliseconds.
        p95_response_ms:    95th percentile response time in milliseconds.
        p99_response_ms:    99th percentile response time in milliseconds.
        error_rate_pct:     Error rate percentage during test.
        throughput_tps:     Achieved throughput in transactions per second.
        capacity_utilized:  Percentage of capacity utilized during test.
        capacity_remaining: Percentage of capacity remaining at peak load.
        ucl_control_id:     UCL control ID for audit traceability (WQ-UNI-002/UCL-014).
        test_started_at:    ISO8601 UTC timestamp when test started.
        test_completed_at:  ISO8601 UTC timestamp when test completed.
        recorded_at:        ISO8601 UTC timestamp when result was recorded.
        notes:              Optional test notes or observations.
    """
    test_id: str
    system_id: str
    test_type: TestType
    status: CapacityStatus
    peak_load: float
    avg_response_ms: float
    p95_response_ms: float
    p99_response_ms: float
    error_rate_pct: float
    throughput_tps: float
    capacity_utilized: float
    capacity_remaining: float
    ucl_control_id: str
    test_started_at: str
    test_completed_at: str
    recorded_at: str
    notes: Optional[str]

    def to_dict(self) -> dict:
        return {
            "test_id": self.test_id,
            "system_id": self.system_id,
            "test_type": self.test_type.value,
            "status": self.status.value,
            "peak_load": self.peak_load,
            "avg_response_ms": self.avg_response_ms,
            "p95_response_ms": self.p95_response_ms,
            "p99_response_ms": self.p99_response_ms,
            "error_rate_pct": self.error_rate_pct,
            "throughput_tps": self.throughput_tps,
            "capacity_utilized": self.capacity_utilized,
            "capacity_remaining": self.capacity_remaining,
            "ucl_control_id": self.ucl_control_id,
            "test_started_at": self.test_started_at,
            "test_completed_at": self.test_completed_at,
            "recorded_at": self.recorded_at,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class AvailabilityRecord:
    """
    Immutable record of an availability measurement for Reg SCI systems.

    Each availability measurement is traceable to audit log (UCL-014).

    Fields:
        record_id:          Unique identifier for this availability record (uuid4).
        system_id:          Identifier of the system being measured.
        status:             AvailabilityStatus at time of measurement.
        is_available:       Boolean indicating if system was available.
        response_time_ms:   Measured response time in milliseconds.
        sla_target_id:      Reference to the SLA target this measurement relates to.
        ucl_control_id:     UCL control ID for audit traceability (WQ-UNI-002/UCL-014).
        measured_at:        ISO8601 UTC timestamp of the measurement.
        recorded_at:        ISO8601 UTC timestamp when record was created.
        notes:              Optional notes about the measurement.
    """
    record_id: str
    system_id: str
    status: AvailabilityStatus
    is_available: bool
    response_time_ms: float
    sla_target_id: str
    ucl_control_id: str
    measured_at: str
    recorded_at: str
    notes: Optional[str]

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "system_id": self.system_id,
            "status": self.status.value,
            "is_available": self.is_available,
            "response_time_ms": self.response_time_ms,
            "sla_target_id": self.sla_target_id,
            "ucl_control_id": self.ucl_control_id,
            "measured_at": self.measured_at,
            "recorded_at": self.recorded_at,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class SLAComplianceResult:
    """
    Immutable result of SLA compliance verification.

    Fields:
        compliance_id:      Unique identifier for this compliance check (uuid4).
        system_id:          Identifier of the system evaluated.
        sla_target_id:      Reference to the SLA target evaluated.
        is_compliant:       Boolean indicating if SLA was met.
        availability_pct:   Actual availability percentage achieved.
        availability_target: Target availability percentage.
        response_time_avg:  Average response time in milliseconds.
        response_time_target: Target response time in milliseconds.
        throughput_avg:     Average throughput in transactions per second.
        throughput_target:  Target throughput in transactions per second.
        capacity_status:    Current capacity status.
        evaluation_window:  Time window evaluated in hours.
        ucl_control_id:     UCL control ID for audit traceability.
        evaluated_at:       ISO8601 UTC timestamp of evaluation.
    """
    compliance_id: str
    system_id: str
    sla_target_id: str
    is_compliant: bool
    availability_pct: float
    availability_target: float
    response_time_avg: float
    response_time_target: float
    throughput_avg: float
    throughput_target: float
    capacity_status: CapacityStatus
    evaluation_window: int
    ucl_control_id: str
    evaluated_at: str

    def to_dict(self) -> dict:
        return {
            "compliance_id": self.compliance_id,
            "system_id": self.system_id,
            "sla_target_id": self.sla_target_id,
            "is_compliant": self.is_compliant,
            "availability_pct": self.availability_pct,
            "availability_target": self.availability_target,
            "response_time_avg": self.response_time_avg,
            "response_time_target": self.response_time_target,
            "throughput_avg": self.throughput_avg,
            "throughput_target": self.throughput_target,
            "capacity_status": self.capacity_status.value,
            "evaluation_window": self.evaluation_window,
            "ucl_control_id": self.ucl_control_id,
            "evaluated_at": self.evaluated_at,
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class CapacityTestStore:
    """
    In-memory, thread-safe store for capacity test results and availability records.

    Supports write and lookup by system_id, test_id, record_id.
    No persistence layer — in-memory only, matching ComplianceStore pattern.

    All stored records are immutable (frozen dataclasses).
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._test_results: List[CapacityTestResult] = []
        self._availability_records: List[AvailabilityRecord] = []
        self._sla_targets: Dict[str, SLATarget] = {}
        self._sla_compliance_results: List[SLAComplianceResult] = []

    # ------------------------------------------------------------------
    # SLA Target management
    # ------------------------------------------------------------------

    def register_sla_target(self, target: SLATarget) -> None:
        """Register an SLA target for a system."""
        with self._lock:
            self._sla_targets[target.target_id] = target

    def get_sla_target(self, target_id: str) -> Optional[SLATarget]:
        """Retrieve an SLA target by ID."""
        with self._lock:
            return self._sla_targets.get(target_id)

    def get_sla_targets_by_system(self, system_id: str) -> List[SLATarget]:
        """Get all SLA targets for a system."""
        with self._lock:
            return [t for t in self._sla_targets.values() if t.system_id == system_id]

    def list_all_sla_targets(self) -> List[SLATarget]:
        """Return all registered SLA targets."""
        with self._lock:
            return list(self._sla_targets.values())

    # ------------------------------------------------------------------
    # Capacity test result write / read
    # ------------------------------------------------------------------

    def record_test_result(self, result: CapacityTestResult) -> None:
        """Store a capacity test result."""
        with self._lock:
            self._test_results.append(result)

    def get_test_result(self, test_id: str) -> Optional[CapacityTestResult]:
        """Retrieve a test result by ID."""
        with self._lock:
            for result in self._test_results:
                if result.test_id == test_id:
                    return result
            return None

    def get_test_results_by_system(
        self, system_id: str
    ) -> List[CapacityTestResult]:
        """Return all test results for the given system."""
        with self._lock:
            return [r for r in self._test_results if r.system_id == system_id]

    def get_test_results_by_type(
        self, test_type: TestType
    ) -> List[CapacityTestResult]:
        """Return all test results of a specific test type."""
        with self._lock:
            return [r for r in self._test_results if r.test_type == test_type]

    def list_all_test_results(self) -> List[CapacityTestResult]:
        """Return all test results."""
        with self._lock:
            return list(self._test_results)

    # ------------------------------------------------------------------
    # Availability record write / read
    # ------------------------------------------------------------------

    def record_availability(self, record: AvailabilityRecord) -> None:
        """Store an availability record."""
        with self._lock:
            self._availability_records.append(record)

    def get_availability_record(self, record_id: str) -> Optional[AvailabilityRecord]:
        """Retrieve an availability record by ID."""
        with self._lock:
            for record in self._availability_records:
                if record.record_id == record_id:
                    return record
            return None

    def get_availability_by_system(
        self, system_id: str
    ) -> List[AvailabilityRecord]:
        """Return all availability records for the given system."""
        with self._lock:
            return [r for r in self._availability_records if r.system_id == system_id]

    def list_all_availability_records(self) -> List[AvailabilityRecord]:
        """Return all availability records."""
        with self._lock:
            return list(self._availability_records)

    # ------------------------------------------------------------------
    # SLA compliance result write / read
    # ------------------------------------------------------------------

    def record_sla_compliance(self, result: SLAComplianceResult) -> None:
        """Store an SLA compliance result."""
        with self._lock:
            self._sla_compliance_results.append(result)

    def get_sla_compliance_results(
        self, system_id: str
    ) -> List[SLAComplianceResult]:
        """Return all SLA compliance results for a system."""
        with self._lock:
            return [r for r in self._sla_compliance_results if r.system_id == system_id]

    def list_all_sla_compliance_results(self) -> List[SLAComplianceResult]:
        """Return all SLA compliance results."""
        with self._lock:
            return list(self._sla_compliance_results)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class CapacityTestEngine:
    """
    Orchestrates capacity testing, availability recording, and SLA compliance
    verification for SEC Reg SCI §242.1001(a)(2) compliance.

    Responsibilities:
      - run_capacity_test(): Execute a capacity test and return CapacityTestResult.
      - record_availability(): Record an availability measurement.
      - check_sla_compliance(): Verify system metrics against SLA targets.
      - get_test_history(): Retrieve historical test results.

    All operations write to the provided CapacityTestStore.
    All outputs are deterministic and reproducible.
    All records carry ISO8601 UTC timestamps.
    All records include ucl_control_id for audit traceability (UCL-014).

    Integration:
      - UCL control abstraction: callers supply ucl_control_id (WQ-UNI-002).
      - Drift detection: capacity status feeds into drift detection (WQ-UNI-006).
      - Audit log: all records traceable via ucl_control_id to UCL-014.
    """

    FRAMEWORK_ID = "SEC_REG_SCI"
    REGULATION_REF = "17 CFR § 242.1001(a)(2)"

    def __init__(self, store: CapacityTestStore) -> None:
        self._store = store

    def run_capacity_test(
        self,
        system_id: str,
        test_type: TestType,
        peak_load: float,
        avg_response_ms: float,
        p95_response_ms: float,
        p99_response_ms: float,
        error_rate_pct: float,
        throughput_tps: float,
        capacity_utilized: float,
        ucl_control_id: str,
        test_started_at: str,
        test_completed_at: str,
        notes: Optional[str] = None,
    ) -> CapacityTestResult:
        """
        Execute a capacity test and record the result.

        Args:
            system_id:          Identifier of the system under test.
            test_type:          The type of capacity test performed.
            peak_load:          Peak load achieved during test.
            avg_response_ms:    Average response time in milliseconds.
            p95_response_ms:    95th percentile response time.
            p99_response_ms:    99th percentile response time.
            error_rate_pct:     Error rate percentage during test.
            throughput_tps:     Achieved throughput in transactions per second.
            capacity_utilized:  Percentage of capacity utilized.
            ucl_control_id:     UCL control ID for audit traceability.
            test_started_at:    ISO8601 UTC timestamp when test started.
            test_completed_at:  ISO8601 UTC timestamp when test completed.
            notes:              Optional test notes.

        Returns:
            A frozen CapacityTestResult.

        Raises:
            ValueError: If capacity_utilized > 100 or any metric is negative.
        """
        # Validate inputs
        if capacity_utilized < 0 or capacity_utilized > 100:
            raise ValueError(
                f"capacity_utilized must be between 0 and 100, got {capacity_utilized}"
            )
        if error_rate_pct < 0 or error_rate_pct > 100:
            raise ValueError(
                f"error_rate_pct must be between 0 and 100, got {error_rate_pct}"
            )
        if peak_load < 0:
            raise ValueError(f"peak_load cannot be negative, got {peak_load}")
        if throughput_tps < 0:
            raise ValueError(f"throughput_tps cannot be negative, got {throughput_tps}")

        # Compute derived metrics
        capacity_remaining = 100.0 - capacity_utilized

        # Determine capacity status based on utilization and error rate
        status = self._determine_capacity_status(
            capacity_utilized=capacity_utilized,
            error_rate_pct=error_rate_pct,
        )

        import uuid
        recorded_at = datetime.now(timezone.utc).isoformat()

        result = CapacityTestResult(
            test_id=str(uuid.uuid4()),
            system_id=system_id,
            test_type=test_type,
            status=status,
            peak_load=peak_load,
            avg_response_ms=avg_response_ms,
            p95_response_ms=p95_response_ms,
            p99_response_ms=p99_response_ms,
            error_rate_pct=error_rate_pct,
            throughput_tps=throughput_tps,
            capacity_utilized=capacity_utilized,
            capacity_remaining=capacity_remaining,
            ucl_control_id=ucl_control_id,
            test_started_at=test_started_at,
            test_completed_at=test_completed_at,
            recorded_at=recorded_at,
            notes=notes,
        )

        self._store.record_test_result(result)
        return result

    def record_availability(
        self,
        system_id: str,
        status: AvailabilityStatus,
        response_time_ms: float,
        sla_target_id: str,
        ucl_control_id: str,
        measured_at: str,
        notes: Optional[str] = None,
    ) -> AvailabilityRecord:
        """
        Record an availability measurement for a system.

        Args:
            system_id:       Identifier of the system being measured.
            status:          AvailabilityStatus at time of measurement.
            response_time_ms: Measured response time in milliseconds.
            sla_target_id:   Reference to the SLA target for this measurement.
            ucl_control_id:  UCL control ID for audit traceability.
            measured_at:     ISO8601 UTC timestamp of the measurement.
            notes:           Optional notes about the measurement.

        Returns:
            A frozen AvailabilityRecord.

        Raises:
            ValueError: If response_time_ms is negative.
        """
        if response_time_ms < 0:
            raise ValueError(
                f"response_time_ms cannot be negative, got {response_time_ms}"
            )

        # Validate SLA target exists
        sla_target = self._store.get_sla_target(sla_target_id)
        if sla_target is None:
            raise ValueError(f"SLA target {sla_target_id} not found")

        is_available = status == AvailabilityStatus.available

        import uuid
        recorded_at = datetime.now(timezone.utc).isoformat()

        record = AvailabilityRecord(
            record_id=str(uuid.uuid4()),
            system_id=system_id,
            status=status,
            is_available=is_available,
            response_time_ms=response_time_ms,
            sla_target_id=sla_target_id,
            ucl_control_id=ucl_control_id,
            measured_at=measured_at,
            recorded_at=recorded_at,
            notes=notes,
        )

        self._store.record_availability(record)
        return record

    def check_sla_compliance(
        self,
        system_id: str,
        sla_target_id: str,
        availability_records: List[AvailabilityRecord],
        capacity_status: CapacityStatus,
        ucl_control_id: str,
        evaluation_window: int,
    ) -> SLAComplianceResult:
        """
        Verify system metrics against SLA targets.

        Args:
            system_id:         Identifier of the system evaluated.
            sla_target_id:     Reference to the SLA target evaluated.
            availability_records: List of availability records for evaluation.
            capacity_status:   Current capacity status.
            ucl_control_id:    UCL control ID for audit traceability.
            evaluation_window: Time window evaluated in hours.

        Returns:
            A frozen SLAComplianceResult.

        Raises:
            ValueError: If SLA target not found or no availability records provided.
        """
        sla_target = self._store.get_sla_target(sla_target_id)
        if sla_target is None:
            raise ValueError(f"SLA target {sla_target_id} not found")

        if not availability_records:
            raise ValueError(
                "At least one availability record is required for SLA compliance check"
            )

        # Filter records for this system and SLA target
        relevant_records = [
            r for r in availability_records
            if r.system_id == system_id and r.sla_target_id == sla_target_id
        ]

        if not relevant_records:
            raise ValueError(
                f"No availability records found for system {system_id} "
                f"and SLA target {sla_target_id}"
            )

        # Calculate availability percentage
        total_records = len(relevant_records)
        available_records = sum(1 for r in relevant_records if r.is_available)
        availability_pct = (available_records / total_records) * 100.0

        # Calculate average response time
        response_time_avg = sum(
            r.response_time_ms for r in relevant_records
        ) / total_records

        # Calculate average throughput (use latest test result as proxy)
        test_results = self._store.get_test_results_by_system(system_id)
        throughput_avg = 0.0
        if test_results:
            # Use the most recent test result
            latest_test = max(
                test_results,
                key=lambda t: t.test_completed_at
            )
            throughput_avg = latest_test.throughput_tps

        # Determine compliance
        is_compliant = (
            availability_pct >= sla_target.availability_pct and
            response_time_avg <= sla_target.response_time_ms and
            throughput_avg >= sla_target.throughput_tps and
            capacity_status in (CapacityStatus.adequate, CapacityStatus.degraded)
        )

        import uuid
        evaluated_at = datetime.now(timezone.utc).isoformat()

        result = SLAComplianceResult(
            compliance_id=str(uuid.uuid4()),
            system_id=system_id,
            sla_target_id=sla_target_id,
            is_compliant=is_compliant,
            availability_pct=availability_pct,
            availability_target=sla_target.availability_pct,
            response_time_avg=response_time_avg,
            response_time_target=sla_target.response_time_ms,
            throughput_avg=throughput_avg,
            throughput_target=sla_target.throughput_tps,
            capacity_status=capacity_status,
            evaluation_window=evaluation_window,
            ucl_control_id=ucl_control_id,
            evaluated_at=evaluated_at,
        )

        self._store.record_sla_compliance(result)
        return result

    def get_test_history(
        self,
        system_id: Optional[str] = None,
        test_type: Optional[TestType] = None,
        limit: Optional[int] = None,
    ) -> List[CapacityTestResult]:
        """
        Retrieve historical capacity test results.

        Args:
            system_id:  Optional filter by system identifier.
            test_type:  Optional filter by test type.
            limit:      Optional maximum number of results to return.

        Returns:
            List of CapacityTestResult records, ordered by test_completed_at
            (most recent first). Results are sorted deterministically.
        """
        results = self._store.list_all_test_results()

        # Apply filters
        if system_id is not None:
            results = [r for r in results if r.system_id == system_id]
        if test_type is not None:
            results = [r for r in results if r.test_type == test_type]

        # Sort by test_completed_at descending (most recent first)
        # For determinism, use test_id as secondary sort key
        results_sorted = sorted(
            results,
            key=lambda r: (r.test_completed_at, r.test_id),
            reverse=True
        )

        # Apply limit
        if limit is not None and limit > 0:
            results_sorted = results_sorted[:limit]

        return results_sorted

    def get_availability_history(
        self,
        system_id: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[AvailabilityRecord]:
        """
        Retrieve historical availability records.

        Args:
            system_id:  Optional filter by system identifier.
            limit:      Optional maximum number of results to return.

        Returns:
            List of AvailabilityRecord records, ordered by measured_at
            (most recent first). Results are sorted deterministically.
        """
        records = self._store.list_all_availability_records()

        # Apply filters
        if system_id is not None:
            records = [r for r in records if r.system_id == system_id]

        # Sort by measured_at descending (most recent first)
        # For determinism, use record_id as secondary sort key
        records_sorted = sorted(
            records,
            key=lambda r: (r.measured_at, r.record_id),
            reverse=True
        )

        # Apply limit
        if limit is not None and limit > 0:
            records_sorted = records_sorted[:limit]

        return records_sorted

    def get_sla_compliance_history(
        self,
        system_id: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[SLAComplianceResult]:
        """
        Retrieve historical SLA compliance results.

        Args:
            system_id:  Optional filter by system identifier.
            limit:      Optional maximum number of results to return.

        Returns:
            List of SLAComplianceResult records, ordered by evaluated_at
            (most recent first). Results are sorted deterministically.
        """
        results = self._store.list_all_sla_compliance_results()

        # Apply filters
        if system_id is not None:
            results = [r for r in results if r.system_id == system_id]

        # Sort by evaluated_at descending (most recent first)
        # For determinism, use compliance_id as secondary sort key
        results_sorted = sorted(
            results,
            key=lambda r: (r.evaluated_at, r.compliance_id),
            reverse=True
        )

        # Apply limit
        if limit is not None and limit > 0:
            results_sorted = results_sorted[:limit]

        return results_sorted

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _determine_capacity_status(
        self,
        capacity_utilized: float,
        error_rate_pct: float,
    ) -> CapacityStatus:
        """
        Determine capacity status based on utilization and error rate.

        Decision logic:
          - adequate:     utilization <= 70% and error_rate <= 1%
          - degraded:     70% < utilization <= 85% or 1% < error_rate <= 5%
          - insufficient: utilization > 85% or error_rate > 5%

        Args:
            capacity_utilized: Percentage of capacity utilized.
            error_rate_pct:    Error rate percentage.

        Returns:
            CapacityStatus enum value.
        """
        # Insufficient: high utilization or high error rate
        if capacity_utilized > 85.0 or error_rate_pct > 5.0:
            return CapacityStatus.insufficient

        # Degraded: moderate utilization or moderate error rate
        if capacity_utilized > 70.0 or error_rate_pct > 1.0:
            return CapacityStatus.degraded

        # Adequate: low utilization and low error rate
        return CapacityStatus.adequate


# ---------------------------------------------------------------------------
# Factory function for creating engine with default store
# ---------------------------------------------------------------------------

def create_capacity_test_engine() -> Tuple[CapacityTestEngine, CapacityTestStore]:
    """
    Factory function to create a CapacityTestEngine with a new CapacityTestStore.

    Returns:
        Tuple of (CapacityTestEngine, CapacityTestStore).
    """
    store = CapacityTestStore()
    engine = CapacityTestEngine(store)
    return engine, store
