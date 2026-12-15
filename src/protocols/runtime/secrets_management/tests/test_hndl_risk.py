"""
runtime/secrets/tests/test_hndl_risk.py -- WQ-UNI-020

Test suite for the HNDL (Harvest-Now-Decrypt-Later) Risk Detection and
Enforcement module (runtime/secrets/hndl_risk.py).

Coverage targets per admissibility criteria:
  1. Long-lived data identified correctly.
  2. Quantum-vulnerable encryption flagged correctly.
  3. HNDL-exposed = quantum_vulnerable AND long_lived.
  4. Non-exposed assets (safe algorithm OR short-lived) produce correct results.
  5. Unregistered algorithm produces failure state (not silent pass).
  6. UNKNOWN vulnerability level produces failure state.
  7. All outputs carry temporal validity context (evaluated_at, crqc_horizon).
  8. Outputs are deterministic — identical inputs produce identical outputs.
  9. Missing timezone-aware 'now' raises HNDLScanError.
  10. Invalid crqc_horizon_year raises HNDLScanError.
  11. Aggregate counts in HNDLEnforcementReport are correct.
  12. Empty asset list returns a valid empty report.
  13. DataAsset construction validates timezone-awareness.
  14. DataAsset construction validates temporal ordering.
  15. QuantumProfileRegistry raises on duplicate registration.
  16. with_defaults() populates canonical well-known algorithms.
  17. exposed_assets() and failed_assets() accessors are correct.
  18. Vulnerability level classifications for CRITICAL algorithms.
  19. Vulnerability level classifications for VULNERABLE algorithms.
  20. Vulnerability level classifications for SAFE algorithms.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.secrets_management.hndl_risk import (
    QuantumVulnerabilityLevel,
    QuantumAlgorithmProfile,
    QuantumProfileRegistry,
    DataAsset,
    HNDLRiskResult,
    HNDLEnforcementReport,
    HNDLRiskScanner,
    HNDLScanError,
    DEFAULT_CRQC_HORIZON_YEAR,
)


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

CRQC_YEAR = 2035

# Fixed evaluation timestamp for deterministic tests
NOW = datetime(2026, 4, 14, 0, 0, 0, tzinfo=timezone.utc)
CRQC_HORIZON = datetime(CRQC_YEAR, 1, 1, tzinfo=timezone.utc)

# Datetime after CRQC horizon (long-lived)
AFTER_CRQC = datetime(2036, 1, 1, tzinfo=timezone.utc)
# Datetime before CRQC horizon (not long-lived)
BEFORE_CRQC = datetime(2030, 1, 1, tzinfo=timezone.utc)


def _registry_with(*profiles: QuantumAlgorithmProfile) -> QuantumProfileRegistry:
    """Build a QuantumProfileRegistry from explicit profiles."""
    reg = QuantumProfileRegistry()
    for p in profiles:
        reg.register(p)
    return reg


def _profile(
    algorithm_id: str,
    level: QuantumVulnerabilityLevel = QuantumVulnerabilityLevel.CRITICAL,
) -> QuantumAlgorithmProfile:
    return QuantumAlgorithmProfile(
        algorithm_id=algorithm_id,
        display_name=algorithm_id,
        vulnerability_level=level,
        rationale="test profile",
    )


def _asset(
    asset_id: str,
    algorithm_id: str,
    confidentiality_until: datetime,
) -> DataAsset:
    return DataAsset(
        asset_id=asset_id,
        description=f"test asset {asset_id}",
        algorithm_id=algorithm_id,
        confidentiality_until=confidentiality_until,
        created_at=NOW - timedelta(days=1),
    )


def _scanner(
    registry: QuantumProfileRegistry,
    horizon_year: int = CRQC_YEAR,
) -> HNDLRiskScanner:
    return HNDLRiskScanner(profile_registry=registry, crqc_horizon_year=horizon_year)


# ---------------------------------------------------------------------------
# 1. Long-lived data identification
# ---------------------------------------------------------------------------

class TestLongLivedIdentification:

    def test_asset_after_crqc_horizon_is_long_lived(self):
        reg = _registry_with(_profile("ALG-A", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        asset = _asset("a1", "ALG-A", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        assert report.results[0].long_lived is True

    def test_asset_before_crqc_horizon_is_not_long_lived(self):
        reg = _registry_with(_profile("ALG-A", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        asset = _asset("a1", "ALG-A", BEFORE_CRQC)
        report = scanner.scan([asset], now=NOW)
        assert report.results[0].long_lived is False

    def test_asset_exactly_at_crqc_horizon_is_not_long_lived(self):
        """confidentiality_until == crqc_horizon is NOT long-lived (strictly greater required)."""
        reg = _registry_with(_profile("ALG-A", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        asset = _asset("a1", "ALG-A", CRQC_HORIZON)
        report = scanner.scan([asset], now=NOW)
        assert report.results[0].long_lived is False

    def test_long_lived_count_in_report(self):
        reg = _registry_with(
            _profile("ALG-A", QuantumVulnerabilityLevel.SAFE),
            _profile("ALG-B", QuantumVulnerabilityLevel.SAFE),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("a1", "ALG-A", AFTER_CRQC),
            _asset("a2", "ALG-B", BEFORE_CRQC),
        ]
        report = scanner.scan(assets, now=NOW)
        assert report.long_lived_count == 1


# ---------------------------------------------------------------------------
# 2. Quantum-vulnerable encryption flagged
# ---------------------------------------------------------------------------

class TestQuantumVulnerableFlag:

    def test_critical_algorithm_is_quantum_vulnerable(self):
        profile = _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL)
        assert profile.quantum_vulnerable is True

    def test_vulnerable_algorithm_is_quantum_vulnerable(self):
        profile = _profile("AES-128-CBC", QuantumVulnerabilityLevel.VULNERABLE)
        assert profile.quantum_vulnerable is True

    def test_safe_algorithm_is_not_quantum_vulnerable(self):
        profile = _profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE)
        assert profile.quantum_vulnerable is False

    def test_unknown_algorithm_is_not_quantum_vulnerable_property(self):
        """UNKNOWN level: quantum_vulnerable property returns False (not safe — failure state)."""
        profile = _profile("UNKNOWN-ALG", QuantumVulnerabilityLevel.UNKNOWN)
        assert profile.quantum_vulnerable is False

    def test_vulnerable_count_in_report(self):
        reg = _registry_with(
            _profile("ALG-CRIT", QuantumVulnerabilityLevel.CRITICAL),
            _profile("ALG-VULN", QuantumVulnerabilityLevel.VULNERABLE),
            _profile("ALG-SAFE", QuantumVulnerabilityLevel.SAFE),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("a1", "ALG-CRIT", BEFORE_CRQC),
            _asset("a2", "ALG-VULN", BEFORE_CRQC),
            _asset("a3", "ALG-SAFE", BEFORE_CRQC),
        ]
        report = scanner.scan(assets, now=NOW)
        assert report.vulnerable_count == 2


# ---------------------------------------------------------------------------
# 3. HNDL-exposed: quantum_vulnerable AND long_lived
# ---------------------------------------------------------------------------

class TestHNDLExposure:

    def test_critical_long_lived_is_exposed(self):
        reg = _registry_with(_profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL))
        scanner = _scanner(reg)
        asset = _asset("a1", "RSA-2048", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        result = report.results[0]
        assert result.hndl_exposed is True
        assert "HNDL-EXPOSED" in result.risk_summary

    def test_vulnerable_long_lived_is_exposed(self):
        reg = _registry_with(_profile("AES-128-GCM", QuantumVulnerabilityLevel.VULNERABLE))
        scanner = _scanner(reg)
        asset = _asset("a1", "AES-128-GCM", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        assert report.results[0].hndl_exposed is True

    def test_exposed_count_in_report(self):
        reg = _registry_with(
            _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL),
            _profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("a1", "RSA-2048", AFTER_CRQC),   # exposed
            _asset("a2", "AES-256-GCM", AFTER_CRQC), # not exposed (safe)
            _asset("a3", "RSA-2048", BEFORE_CRQC),   # not exposed (not long-lived)
        ]
        report = scanner.scan(assets, now=NOW)
        assert report.exposed_count == 1

    def test_exposed_assets_accessor(self):
        reg = _registry_with(
            _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL),
            _profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("exposed-1", "RSA-2048", AFTER_CRQC),
            _asset("safe-1", "AES-256-GCM", AFTER_CRQC),
        ]
        report = scanner.scan(assets, now=NOW)
        exposed = report.exposed_assets()
        assert len(exposed) == 1
        assert exposed[0].asset_id == "exposed-1"


# ---------------------------------------------------------------------------
# 4. Non-exposed assets
# ---------------------------------------------------------------------------

class TestNonExposedAssets:

    def test_safe_algorithm_long_lived_not_exposed(self):
        reg = _registry_with(_profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        asset = _asset("a1", "AES-256-GCM", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        result = report.results[0]
        assert result.hndl_exposed is False
        assert "No HNDL risk" in result.risk_summary

    def test_critical_short_lived_not_exposed(self):
        reg = _registry_with(_profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL))
        scanner = _scanner(reg)
        asset = _asset("a1", "RSA-2048", BEFORE_CRQC)
        report = scanner.scan([asset], now=NOW)
        result = report.results[0]
        assert result.hndl_exposed is False
        assert "low HNDL risk" in result.risk_summary

    def test_safe_algorithm_short_lived_fully_safe(self):
        reg = _registry_with(_profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        asset = _asset("a1", "AES-256-GCM", BEFORE_CRQC)
        report = scanner.scan([asset], now=NOW)
        result = report.results[0]
        assert result.hndl_exposed is False
        assert "SAFE" in result.risk_summary


# ---------------------------------------------------------------------------
# 5. Unregistered algorithm produces failure state
# ---------------------------------------------------------------------------

class TestUnregisteredAlgorithm:

    def test_unknown_algorithm_produces_failure(self):
        reg = QuantumProfileRegistry()  # empty
        scanner = _scanner(reg)
        asset = _asset("a1", "UNKNOWN-ALG-XYZ", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        result = report.results[0]
        assert result.failure_reason is not None
        assert result.hndl_exposed is False
        assert result.vulnerability_level == QuantumVulnerabilityLevel.UNKNOWN

    def test_unknown_algorithm_failure_count(self):
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        assets = [
            _asset("a1", "GHOST-ALG", AFTER_CRQC),
            _asset("a2", "GHOST-ALG", BEFORE_CRQC),
        ]
        report = scanner.scan(assets, now=NOW)
        assert report.failure_count == 2

    def test_unknown_algorithm_still_reports_long_lived(self):
        """Even on failure, long_lived flag is set correctly (informational)."""
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        asset = _asset("a1", "GHOST-ALG", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        assert report.results[0].long_lived is True

    def test_failed_assets_accessor(self):
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        assets = [_asset("fail-1", "NO-SUCH-ALG", AFTER_CRQC)]
        report = scanner.scan(assets, now=NOW)
        failed = report.failed_assets()
        assert len(failed) == 1
        assert failed[0].asset_id == "fail-1"


# ---------------------------------------------------------------------------
# 6. UNKNOWN vulnerability level produces failure state
# ---------------------------------------------------------------------------

class TestUnknownVulnerabilityLevel:

    def test_unknown_level_profile_produces_failure(self):
        reg = _registry_with(_profile("ALG-X", QuantumVulnerabilityLevel.UNKNOWN))
        scanner = _scanner(reg)
        asset = _asset("a1", "ALG-X", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        result = report.results[0]
        assert result.failure_reason is not None
        assert result.hndl_exposed is False

    def test_unknown_level_not_counted_as_exposed(self):
        reg = _registry_with(_profile("ALG-X", QuantumVulnerabilityLevel.UNKNOWN))
        scanner = _scanner(reg)
        asset = _asset("a1", "ALG-X", AFTER_CRQC)
        report = scanner.scan([asset], now=NOW)
        assert report.exposed_count == 0


# ---------------------------------------------------------------------------
# 7. Temporal validity context
# ---------------------------------------------------------------------------

class TestTemporalValidity:

    def test_result_carries_evaluated_at(self):
        reg = _registry_with(_profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        asset = _asset("a1", "AES-256-GCM", BEFORE_CRQC)
        report = scanner.scan([asset], now=NOW)
        assert report.results[0].evaluated_at == NOW

    def test_result_carries_crqc_horizon(self):
        reg = _registry_with(_profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        asset = _asset("a1", "AES-256-GCM", BEFORE_CRQC)
        report = scanner.scan([asset], now=NOW)
        assert report.results[0].crqc_horizon == CRQC_HORIZON

    def test_report_carries_scanned_at(self):
        reg = _registry_with(_profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        report = scanner.scan([], now=NOW)
        assert report.scanned_at == NOW

    def test_report_carries_crqc_horizon(self):
        reg = _registry_with(_profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        report = scanner.scan([], now=NOW)
        assert report.crqc_horizon == CRQC_HORIZON


# ---------------------------------------------------------------------------
# 8. Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:

    def test_identical_inputs_produce_identical_results(self):
        reg = _registry_with(
            _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL),
            _profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("a1", "RSA-2048", AFTER_CRQC),
            _asset("a2", "AES-256-GCM", BEFORE_CRQC),
        ]
        report1 = scanner.scan(assets, now=NOW)
        report2 = scanner.scan(assets, now=NOW)
        for r1, r2 in zip(report1.results, report2.results):
            assert r1.asset_id == r2.asset_id
            assert r1.hndl_exposed == r2.hndl_exposed
            assert r1.vulnerability_level == r2.vulnerability_level
            assert r1.long_lived == r2.long_lived
            assert r1.risk_summary == r2.risk_summary
            assert r1.evaluated_at == r2.evaluated_at

    def test_output_order_matches_input_order(self):
        reg = _registry_with(
            _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL),
            _profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE),
            _profile("ECC-P256", QuantumVulnerabilityLevel.CRITICAL),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("z3", "ECC-P256", AFTER_CRQC),
            _asset("a1", "RSA-2048", BEFORE_CRQC),
            _asset("m2", "AES-256-GCM", AFTER_CRQC),
        ]
        report = scanner.scan(assets, now=NOW)
        assert [r.asset_id for r in report.results] == ["z3", "a1", "m2"]


# ---------------------------------------------------------------------------
# 9. Timezone-aware 'now' enforcement
# ---------------------------------------------------------------------------

class TestTimezoneEnforcement:

    def test_naive_now_raises_hndl_scan_error(self):
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        with pytest.raises(HNDLScanError, match="timezone-aware"):
            scanner.scan([], now=datetime(2026, 1, 1))  # naive datetime

    def test_aware_now_is_accepted(self):
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        # Should not raise
        report = scanner.scan([], now=NOW)
        assert report.total_assets == 0


# ---------------------------------------------------------------------------
# 10. Invalid crqc_horizon_year raises HNDLScanError
# ---------------------------------------------------------------------------

class TestInvalidHorizonYear:

    def test_horizon_year_below_2024_raises(self):
        reg = QuantumProfileRegistry()
        with pytest.raises(HNDLScanError, match="crqc_horizon_year"):
            HNDLRiskScanner(profile_registry=reg, crqc_horizon_year=2023)

    def test_horizon_year_2024_is_accepted(self):
        reg = QuantumProfileRegistry()
        scanner = HNDLRiskScanner(profile_registry=reg, crqc_horizon_year=2024)
        assert scanner.crqc_horizon.year == 2024

    def test_custom_horizon_year_affects_long_lived_classification(self):
        """Raising the horizon year means fewer assets are long-lived."""
        reg = _registry_with(_profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL))
        # 2030 asset is long-lived under horizon=2029 but NOT under horizon=2031
        asset = _asset("a1", "RSA-2048", datetime(2030, 6, 1, tzinfo=timezone.utc))
        scanner_low = HNDLRiskScanner(profile_registry=reg, crqc_horizon_year=2029)
        scanner_high = HNDLRiskScanner(profile_registry=reg, crqc_horizon_year=2031)
        report_low = scanner_low.scan([asset], now=NOW)
        report_high = scanner_high.scan([asset], now=NOW)
        assert report_low.results[0].long_lived is True
        assert report_high.results[0].long_lived is False


# ---------------------------------------------------------------------------
# 11. Aggregate counts
# ---------------------------------------------------------------------------

class TestAggregateCounts:

    def test_total_assets_count(self):
        reg = _registry_with(_profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE))
        scanner = _scanner(reg)
        assets = [_asset(f"a{i}", "AES-256-GCM", BEFORE_CRQC) for i in range(5)]
        report = scanner.scan(assets, now=NOW)
        assert report.total_assets == 5

    def test_all_exposed(self):
        reg = _registry_with(_profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL))
        scanner = _scanner(reg)
        assets = [_asset(f"a{i}", "RSA-2048", AFTER_CRQC) for i in range(3)]
        report = scanner.scan(assets, now=NOW)
        assert report.exposed_count == 3
        assert report.all_succeeded is True

    def test_mixed_counts(self):
        reg = _registry_with(
            _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL),
            _profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("exp1", "RSA-2048", AFTER_CRQC),    # exposed
            _asset("exp2", "RSA-2048", AFTER_CRQC),    # exposed
            _asset("safe1", "AES-256-GCM", AFTER_CRQC), # not exposed
            _asset("safe2", "AES-256-GCM", BEFORE_CRQC), # not exposed
        ]
        report = scanner.scan(assets, now=NOW)
        assert report.total_assets == 4
        assert report.exposed_count == 2
        assert report.long_lived_count == 3
        assert report.vulnerable_count == 2
        assert report.failure_count == 0
        assert report.all_succeeded is True


# ---------------------------------------------------------------------------
# 12. Empty asset list
# ---------------------------------------------------------------------------

class TestEmptyAssetList:

    def test_empty_scan_returns_valid_report(self):
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        report = scanner.scan([], now=NOW)
        assert report.total_assets == 0
        assert report.exposed_count == 0
        assert report.long_lived_count == 0
        assert report.vulnerable_count == 0
        assert report.failure_count == 0
        assert report.results == []
        assert report.all_succeeded is True


# ---------------------------------------------------------------------------
# 13. DataAsset construction validation
# ---------------------------------------------------------------------------

class TestDataAssetConstruction:

    def test_naive_confidentiality_until_raises(self):
        with pytest.raises(ValueError, match="timezone-aware"):
            DataAsset(
                asset_id="a1",
                description="test",
                algorithm_id="RSA-2048",
                confidentiality_until=datetime(2040, 1, 1),  # naive
                created_at=NOW,
            )

    def test_naive_created_at_raises(self):
        with pytest.raises(ValueError, match="timezone-aware"):
            DataAsset(
                asset_id="a1",
                description="test",
                algorithm_id="RSA-2048",
                confidentiality_until=AFTER_CRQC,
                created_at=datetime(2020, 1, 1),  # naive
            )


# ---------------------------------------------------------------------------
# 14. DataAsset temporal ordering
# ---------------------------------------------------------------------------

class TestDataAssetTemporalOrdering:

    def test_confidentiality_before_created_raises(self):
        with pytest.raises(ValueError, match="after created_at"):
            DataAsset(
                asset_id="a1",
                description="test",
                algorithm_id="RSA-2048",
                confidentiality_until=NOW - timedelta(days=1),  # before created_at
                created_at=NOW,
            )

    def test_confidentiality_equal_to_created_raises(self):
        with pytest.raises(ValueError, match="after created_at"):
            DataAsset(
                asset_id="a1",
                description="test",
                algorithm_id="RSA-2048",
                confidentiality_until=NOW,
                created_at=NOW,
            )


# ---------------------------------------------------------------------------
# 15. QuantumProfileRegistry duplicate registration
# ---------------------------------------------------------------------------

class TestRegistryDuplicateRegistration:

    def test_duplicate_algorithm_id_raises(self):
        reg = QuantumProfileRegistry()
        profile = _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL)
        reg.register(profile)
        with pytest.raises(ValueError, match="already registered"):
            reg.register(profile)

    def test_all_profiles_sorted_by_algorithm_id(self):
        reg = _registry_with(
            _profile("Z-ALG", QuantumVulnerabilityLevel.SAFE),
            _profile("A-ALG", QuantumVulnerabilityLevel.CRITICAL),
            _profile("M-ALG", QuantumVulnerabilityLevel.VULNERABLE),
        )
        ids = [p.algorithm_id for p in reg.all_profiles()]
        assert ids == sorted(ids)


# ---------------------------------------------------------------------------
# 16. with_defaults() canonical algorithm coverage
# ---------------------------------------------------------------------------

class TestWithDefaults:

    def test_defaults_registry_not_empty(self):
        reg = QuantumProfileRegistry.with_defaults()
        assert len(reg.all_profiles()) > 0

    def test_rsa_2048_present_and_critical(self):
        reg = QuantumProfileRegistry.with_defaults()
        profile = reg.get("RSA-2048")
        assert profile is not None
        assert profile.vulnerability_level == QuantumVulnerabilityLevel.CRITICAL

    def test_aes_256_gcm_present_and_safe(self):
        reg = QuantumProfileRegistry.with_defaults()
        profile = reg.get("AES-256-GCM")
        assert profile is not None
        assert profile.vulnerability_level == QuantumVulnerabilityLevel.SAFE

    def test_crystals_kyber_present_and_safe(self):
        reg = QuantumProfileRegistry.with_defaults()
        profile = reg.get("CRYSTALS-Kyber")
        assert profile is not None
        assert profile.vulnerability_level == QuantumVulnerabilityLevel.SAFE

    def test_aes_128_gcm_present_and_vulnerable(self):
        reg = QuantumProfileRegistry.with_defaults()
        profile = reg.get("AES-128-GCM")
        assert profile is not None
        assert profile.vulnerability_level == QuantumVulnerabilityLevel.VULNERABLE

    def test_custom_horizon_year_stored_in_rationale(self):
        reg = QuantumProfileRegistry.with_defaults(crqc_horizon_year=2040)
        profile = reg.get("RSA-2048")
        assert "2040" in profile.rationale


# ---------------------------------------------------------------------------
# 17. exposed_assets() and failed_assets() accessors
# ---------------------------------------------------------------------------

class TestReportAccessors:

    def test_exposed_assets_returns_only_exposed(self):
        reg = _registry_with(
            _profile("RSA-2048", QuantumVulnerabilityLevel.CRITICAL),
            _profile("AES-256-GCM", QuantumVulnerabilityLevel.SAFE),
        )
        scanner = _scanner(reg)
        assets = [
            _asset("exposed", "RSA-2048", AFTER_CRQC),
            _asset("not-exposed", "AES-256-GCM", AFTER_CRQC),
        ]
        report = scanner.scan(assets, now=NOW)
        exposed = report.exposed_assets()
        assert all(r.hndl_exposed for r in exposed)

    def test_failed_assets_returns_only_failures(self):
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        assets = [_asset("fail", "GHOST-ALG", AFTER_CRQC)]
        report = scanner.scan(assets, now=NOW)
        failed = report.failed_assets()
        assert all(not r.succeeded for r in failed)

    def test_all_succeeded_false_when_failures_present(self):
        reg = QuantumProfileRegistry()
        scanner = _scanner(reg)
        assets = [_asset("fail", "GHOST-ALG", AFTER_CRQC)]
        report = scanner.scan(assets, now=NOW)
        assert report.all_succeeded is False


# ---------------------------------------------------------------------------
# 18-20. Vulnerability level classifications (well-known algorithm profiles)
# ---------------------------------------------------------------------------

class TestVulnerabilityLevelClassifications:

    @pytest.mark.parametrize("algorithm_id", [
        "RSA-1024", "RSA-2048", "RSA-4096",
        "ECC-P256", "ECC-P384", "ECC-P521",
        "DH-2048", "DSA-2048",
    ])
    def test_critical_algorithms(self, algorithm_id: str):
        """Test 18: CRITICAL algorithms are correctly classified."""
        reg = QuantumProfileRegistry.with_defaults()
        profile = reg.get(algorithm_id)
        assert profile is not None, f"{algorithm_id} not found in defaults"
        assert profile.vulnerability_level == QuantumVulnerabilityLevel.CRITICAL
        assert profile.quantum_vulnerable is True

    @pytest.mark.parametrize("algorithm_id", [
        "AES-128-CBC", "AES-128-GCM", "3DES", "SHA-1", "SHA-256",
    ])
    def test_vulnerable_algorithms(self, algorithm_id: str):
        """Test 19: VULNERABLE algorithms are correctly classified."""
        reg = QuantumProfileRegistry.with_defaults()
        profile = reg.get(algorithm_id)
        assert profile is not None, f"{algorithm_id} not found in defaults"
        assert profile.vulnerability_level == QuantumVulnerabilityLevel.VULNERABLE
        assert profile.quantum_vulnerable is True

    @pytest.mark.parametrize("algorithm_id", [
        "AES-256-GCM", "AES-256-CBC", "SHA-384", "SHA-512",
        "CRYSTALS-Kyber", "CRYSTALS-Dilithium", "SPHINCS+", "FALCON",
    ])
    def test_safe_algorithms(self, algorithm_id: str):
        """Test 20: SAFE algorithms are correctly classified."""
        reg = QuantumProfileRegistry.with_defaults()
        profile = reg.get(algorithm_id)
        assert profile is not None, f"{algorithm_id} not found in defaults"
        assert profile.vulnerability_level == QuantumVulnerabilityLevel.SAFE
        assert profile.quantum_vulnerable is False
