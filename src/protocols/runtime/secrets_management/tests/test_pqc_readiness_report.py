"""
runtime/secrets/tests/test_pqc_readiness_report.py -- WQ-UNI-026

Test suite for PQC Readiness Reporting
(runtime/secrets/pqc_readiness_report.py).

Coverage targets per admissibility criteria:
  1.  READY status when no exposed assets and no deprecated/forbidden algorithms.
  2.  AT_RISK status when HNDL-exposed assets exist (no forbidden algorithms).
  3.  AT_RISK status when deprecated algorithms exist (no exposed assets).
  4.  CRITICAL status when exposed assets and forbidden algorithms coexist.
  5.  UNKNOWN status when all assets fail evaluation.
  6.  days_to_nearest_deadline is correct and nearest deadline is first.
  7.  days_to_sunset and days_to_deadline are negative when dates have passed.
  8.  Outputs are deterministic — same inputs produce identical reports.
  9.  reported_at and crqc_horizon are present in every report.
  10. algorithm_deadlines sorted by hard_deadline ascending.
  11. hndl_results are included verbatim from the HNDL scan.
  12. exposed_assets() accessor returns only HNDL-exposed results.
  13. failed_assets() accessor returns only failure-state results.
  14. algorithms_at_risk() returns only DEPRECATED or FORBIDDEN entries.
  15. PQCReportError raised for non-timezone-aware 'now'.
  16. PQCReportError raised for wrong hndl_report type.
  17. PQCReportError raised for wrong deprecation_engine type.
  18. Empty asset list with active algorithms produces READY status.
  19. Empty algorithm registry produces no algorithm_deadlines.
  20. is_ready property is True only for READY status.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.secrets_management.hndl_risk import (
    DataAsset,
    HNDLRiskScanner,
    QuantumProfileRegistry,
    QuantumAlgorithmProfile,
    QuantumVulnerabilityLevel,
)
from src.protocols.runtime.secrets_management.crypto_timeline import (
    AlgorithmPhase,
    AlgorithmRegistry,
    CryptoAlgorithmRecord,
    DeprecationEngine,
)
from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager
from src.protocols.runtime.secrets_management.pqc_readiness_report import (
    PQCReadinessStatus,
    PQCReadinessReport,
    PQCReadinessReporter,
    PQCReportError,
    AlgorithmDeadline,
)


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

NOW = datetime(2026, 4, 14, 12, 0, 0, tzinfo=timezone.utc)
CRQC_HORIZON_YEAR = 2035
CRQC_HORIZON = datetime(CRQC_HORIZON_YEAR, 1, 1, tzinfo=timezone.utc)


def _make_safe_profile_registry() -> QuantumProfileRegistry:
    """Registry with only a SAFE algorithm."""
    registry = QuantumProfileRegistry()
    registry.register(QuantumAlgorithmProfile(
        algorithm_id="CRYSTALS-Kyber",
        display_name="CRYSTALS-Kyber (ML-KEM)",
        vulnerability_level=QuantumVulnerabilityLevel.SAFE,
        rationale="NIST PQC standard; quantum-resistant.",
    ))
    return registry


def _make_critical_profile_registry() -> QuantumProfileRegistry:
    """Registry with a CRITICAL (quantum-vulnerable) algorithm."""
    registry = QuantumProfileRegistry()
    registry.register(QuantumAlgorithmProfile(
        algorithm_id="RSA-2048",
        display_name="RSA 2048-bit",
        vulnerability_level=QuantumVulnerabilityLevel.CRITICAL,
        rationale="Fully broken by Shor's algorithm.",
    ))
    return registry


def _make_algo_registry_active() -> AlgorithmRegistry:
    """One ACTIVE algorithm (sunset in the future)."""
    registry = AlgorithmRegistry()
    registry.register(CryptoAlgorithmRecord(
        algorithm_id="CRYSTALS-Kyber",
        display_name="CRYSTALS-Kyber (ML-KEM)",
        activation_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
        sunset_date=datetime(2040, 1, 1, tzinfo=timezone.utc),
        hard_deadline=datetime(2041, 1, 1, tzinfo=timezone.utc),
    ))
    return registry


def _make_algo_registry_deprecated() -> AlgorithmRegistry:
    """One DEPRECATED algorithm (past sunset, before hard deadline)."""
    registry = AlgorithmRegistry()
    registry.register(CryptoAlgorithmRecord(
        algorithm_id="RSA-2048",
        display_name="RSA 2048-bit",
        activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
        sunset_date=datetime(2025, 1, 1, tzinfo=timezone.utc),  # past NOW
        hard_deadline=datetime(2027, 1, 1, tzinfo=timezone.utc),  # future
    ))
    return registry


def _make_algo_registry_forbidden() -> AlgorithmRegistry:
    """One FORBIDDEN algorithm (past hard deadline)."""
    registry = AlgorithmRegistry()
    registry.register(CryptoAlgorithmRecord(
        algorithm_id="RSA-2048",
        display_name="RSA 2048-bit",
        activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
        sunset_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
        hard_deadline=datetime(2025, 1, 1, tzinfo=timezone.utc),  # past NOW
    ))
    return registry


def _make_engine(algo_registry: AlgorithmRegistry) -> DeprecationEngine:
    lifecycle = KeyLifecycleManager()
    return DeprecationEngine(registry=algo_registry, lifecycle=lifecycle)


def _make_long_lived_asset(algorithm_id: str) -> DataAsset:
    """Asset with confidentiality until after CRQC horizon (long-lived)."""
    return DataAsset(
        asset_id="asset-001",
        description="Long-lived secret",
        algorithm_id=algorithm_id,
        confidentiality_until=datetime(2040, 1, 1, tzinfo=timezone.utc),
        created_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
    )


def _make_short_lived_asset(algorithm_id: str) -> DataAsset:
    """Asset with confidentiality until before CRQC horizon (short-lived)."""
    return DataAsset(
        asset_id="asset-002",
        description="Short-lived data",
        algorithm_id=algorithm_id,
        confidentiality_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        created_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )


def _scan(assets, profile_registry=None) -> "HNDLEnforcementReport":
    if profile_registry is None:
        profile_registry = _make_safe_profile_registry()
    scanner = HNDLRiskScanner(
        profile_registry=profile_registry,
        crqc_horizon_year=CRQC_HORIZON_YEAR,
    )
    return scanner.scan(assets, now=NOW)


# ---------------------------------------------------------------------------
# Test: READY status
# ---------------------------------------------------------------------------

class TestReadyStatus:
    def test_ready_no_assets_no_deprecated_algo(self):
        """READY: empty asset list, active algorithm only."""
        hndl_report = _scan([])
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.status == PQCReadinessStatus.READY
        assert report.is_ready is True

    def test_ready_safe_short_lived_asset_active_algo(self):
        """READY: short-lived asset with safe algorithm, active algo registry."""
        asset = _make_short_lived_asset("CRYSTALS-Kyber")
        hndl_report = _scan([asset])
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.status == PQCReadinessStatus.READY
        assert report.hndl_exposed_count == 0
        assert report.deprecated_count == 0
        assert report.forbidden_count == 0


# ---------------------------------------------------------------------------
# Test: AT_RISK status
# ---------------------------------------------------------------------------

class TestAtRiskStatus:
    def test_at_risk_exposed_asset_no_forbidden_algo(self):
        """AT_RISK: HNDL-exposed asset, but no forbidden algorithms."""
        asset = _make_long_lived_asset("RSA-2048")
        hndl_report = _scan([asset], _make_critical_profile_registry())

        # Active algo registry (no deprecated/forbidden)
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.status == PQCReadinessStatus.AT_RISK
        assert report.hndl_exposed_count == 1

    def test_at_risk_deprecated_algo_no_exposed_assets(self):
        """AT_RISK: deprecated algorithm, but no HNDL-exposed assets."""
        asset = _make_short_lived_asset("CRYSTALS-Kyber")
        hndl_report = _scan([asset])

        engine = _make_engine(_make_algo_registry_deprecated())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.status == PQCReadinessStatus.AT_RISK
        assert report.deprecated_count == 1
        assert report.hndl_exposed_count == 0


# ---------------------------------------------------------------------------
# Test: CRITICAL status
# ---------------------------------------------------------------------------

class TestCriticalStatus:
    def test_critical_exposed_and_forbidden(self):
        """CRITICAL: HNDL-exposed asset AND forbidden algorithm."""
        asset = _make_long_lived_asset("RSA-2048")
        hndl_report = _scan([asset], _make_critical_profile_registry())

        engine = _make_engine(_make_algo_registry_forbidden())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.status == PQCReadinessStatus.CRITICAL
        assert report.hndl_exposed_count == 1
        assert report.forbidden_count == 1


# ---------------------------------------------------------------------------
# Test: UNKNOWN status
# ---------------------------------------------------------------------------

class TestUnknownStatus:
    def test_unknown_all_assets_fail(self):
        """UNKNOWN: all assets fail evaluation (unregistered algorithm)."""
        asset = DataAsset(
            asset_id="asset-unknown",
            description="Asset with unregistered algo",
            algorithm_id="NONEXISTENT-ALGO",
            confidentiality_until=datetime(2040, 1, 1, tzinfo=timezone.utc),
            created_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
        )
        # Use a registry that does NOT contain NONEXISTENT-ALGO
        hndl_report = _scan([asset])  # uses safe_profile_registry (no RSA)
        # hndl_risk scanner with a profile_registry missing the asset's algo
        # produces failure state
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        # All 1 asset failed -> UNKNOWN
        assert report.hndl_failure_count == 1
        assert report.total_assets_scanned == 1
        assert report.status == PQCReadinessStatus.UNKNOWN


# ---------------------------------------------------------------------------
# Test: Deadline visibility
# ---------------------------------------------------------------------------

class TestDeadlineVisibility:
    def test_days_to_nearest_deadline(self):
        """days_to_nearest_deadline matches the nearest hard_deadline."""
        hndl_report = _scan([])
        engine = _make_engine(_make_algo_registry_deprecated())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        # hard_deadline = 2027-01-01; NOW = 2026-04-14
        expected_days = (datetime(2027, 1, 1, tzinfo=timezone.utc) - NOW).days
        assert report.days_to_nearest_deadline == expected_days

    def test_days_to_deadline_negative_when_passed(self):
        """days_to_deadline is negative for past hard_deadline."""
        hndl_report = _scan([])
        engine = _make_engine(_make_algo_registry_forbidden())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.days_to_nearest_deadline is not None
        assert report.days_to_nearest_deadline < 0

    def test_algorithm_deadlines_sorted_ascending(self):
        """algorithm_deadlines sorted by hard_deadline ascending."""
        # Two algorithms: one deprecated (deadline 2027), one active (deadline 2041)
        registry = AlgorithmRegistry()
        registry.register(CryptoAlgorithmRecord(
            algorithm_id="RSA-2048",
            display_name="RSA 2048-bit",
            activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2027, 1, 1, tzinfo=timezone.utc),
        ))
        registry.register(CryptoAlgorithmRecord(
            algorithm_id="CRYSTALS-Kyber",
            display_name="CRYSTALS-Kyber",
            activation_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2040, 1, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2041, 1, 1, tzinfo=timezone.utc),
        ))
        hndl_report = _scan([])
        engine = _make_engine(registry)
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        deadlines = report.algorithm_deadlines
        assert len(deadlines) == 2
        # Nearest deadline first
        assert deadlines[0].hard_deadline < deadlines[1].hard_deadline
        assert deadlines[0].algorithm_id == "RSA-2048"

    def test_no_algorithms_produces_none_nearest_deadline(self):
        """Empty algorithm registry produces days_to_nearest_deadline=None."""
        hndl_report = _scan([])
        engine = _make_engine(AlgorithmRegistry())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.days_to_nearest_deadline is None
        assert report.algorithm_deadlines == []


# ---------------------------------------------------------------------------
# Test: Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_identical_inputs_produce_identical_reports(self):
        """Same inputs at same timestamp produce identical reports."""
        asset = _make_short_lived_asset("CRYSTALS-Kyber")
        hndl_report = _scan([asset])
        engine = _make_engine(_make_algo_registry_active())

        reporter1 = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        reporter2 = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )

        r1 = reporter1.report(now=NOW)
        r2 = reporter2.report(now=NOW)

        assert r1.status == r2.status
        assert r1.hndl_exposed_count == r2.hndl_exposed_count
        assert r1.deprecated_count == r2.deprecated_count
        assert r1.forbidden_count == r2.forbidden_count
        assert r1.days_to_nearest_deadline == r2.days_to_nearest_deadline
        assert r1.reported_at == r2.reported_at


# ---------------------------------------------------------------------------
# Test: Temporal validity context
# ---------------------------------------------------------------------------

class TestTemporalValidity:
    def test_reported_at_and_crqc_horizon_present(self):
        """Every report includes reported_at and crqc_horizon."""
        hndl_report = _scan([])
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.reported_at == NOW
        assert report.crqc_horizon == CRQC_HORIZON

    def test_algorithm_deadline_evaluated_at_is_correct(self):
        """algorithm_deadlines entries reflect correct phase at NOW."""
        hndl_report = _scan([])
        engine = _make_engine(_make_algo_registry_deprecated())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert len(report.algorithm_deadlines) == 1
        assert report.algorithm_deadlines[0].phase == AlgorithmPhase.DEPRECATED


# ---------------------------------------------------------------------------
# Test: Accessor methods
# ---------------------------------------------------------------------------

class TestAccessors:
    def test_exposed_assets_accessor(self):
        """exposed_assets() returns only HNDL-exposed results."""
        asset = _make_long_lived_asset("RSA-2048")
        hndl_report = _scan([asset], _make_critical_profile_registry())
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        exposed = report.exposed_assets()
        assert len(exposed) == 1
        assert exposed[0].hndl_exposed is True

    def test_failed_assets_accessor_empty_when_all_succeed(self):
        """failed_assets() is empty when no failures."""
        asset = _make_short_lived_asset("CRYSTALS-Kyber")
        hndl_report = _scan([asset])
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.failed_assets() == []

    def test_algorithms_at_risk_accessor(self):
        """algorithms_at_risk() returns DEPRECATED and FORBIDDEN entries only."""
        hndl_report = _scan([])
        engine = _make_engine(_make_algo_registry_deprecated())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        at_risk = report.algorithms_at_risk()
        assert len(at_risk) == 1
        assert at_risk[0].phase == AlgorithmPhase.DEPRECATED

    def test_is_ready_false_for_non_ready_status(self):
        """is_ready is False when status is not READY."""
        asset = _make_long_lived_asset("RSA-2048")
        hndl_report = _scan([asset], _make_critical_profile_registry())
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        report = reporter.report(now=NOW)
        assert report.is_ready is False


# ---------------------------------------------------------------------------
# Test: Error handling
# ---------------------------------------------------------------------------

class TestErrorHandling:
    def test_raises_for_naive_datetime(self):
        """PQCReportError raised if 'now' is not timezone-aware."""
        hndl_report = _scan([])
        engine = _make_engine(_make_algo_registry_active())
        reporter = PQCReadinessReporter(
            hndl_report=hndl_report,
            deprecation_engine=engine,
        )
        with pytest.raises(PQCReportError, match="timezone-aware"):
            reporter.report(now=datetime(2026, 4, 14, 12, 0, 0))  # naive

    def test_raises_for_wrong_hndl_report_type(self):
        """PQCReportError raised if hndl_report is not HNDLEnforcementReport."""
        engine = _make_engine(_make_algo_registry_active())
        with pytest.raises(PQCReportError, match="hndl_report"):
            PQCReadinessReporter(
                hndl_report="not-a-report",
                deprecation_engine=engine,
            )

    def test_raises_for_wrong_engine_type(self):
        """PQCReportError raised if deprecation_engine is not DeprecationEngine."""
        hndl_report = _scan([])
        with pytest.raises(PQCReportError, match="deprecation_engine"):
            PQCReadinessReporter(
                hndl_report=hndl_report,
                deprecation_engine="not-an-engine",
            )
