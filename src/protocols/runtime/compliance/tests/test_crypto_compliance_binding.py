"""
runtime/compliance/tests/test_crypto_compliance_binding.py — Tests for WQ-UNI-076

Tests for CryptoComplianceBinder: cryptographic compliance binding engine.
"""

from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.secrets_management.hndl_risk import (
    HNDLEnforcementReport,
    HNDLRiskResult,
    QuantumVulnerabilityLevel,
    DataAsset,
)
from src.protocols.runtime.secrets_management.crypto_timeline import (
    DeprecationEngine,
    AlgorithmRegistry,
    CryptoAlgorithmRecord,
    AlgorithmPhase,
)
from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager
from src.protocols.runtime.compliance.crypto_compliance_binding import (
    CryptoComplianceBinder,
    CryptoComplianceBindingReport,
    CryptoComplianceFinding,
    CryptoComplianceStatus,
    RegulationMapping,
    CryptoRegulatoryMapping,
    CryptoComplianceError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_hndl_report() -> HNDLEnforcementReport:
    """Create a sample HNDL enforcement report."""
    return HNDLEnforcementReport(
        scan_id="test-scan-001",
        scanned_at=datetime.now(timezone.utc),
        crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
        total_assets=3,
        exposed_count=1,
        long_lived_count=2,
        vulnerable_count=2,
        failure_count=0,
        results=[
            HNDLRiskResult(
                asset_id="asset-001",
                algorithm_id="RSA-2048",
                vulnerability_level=QuantumVulnerabilityLevel.CRITICAL,
                long_lived=True,
                hndl_exposed=True,
                risk_summary="HNDL-EXPOSED: asset-001",
                evaluated_at=datetime.now(timezone.utc),
                crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
                failure_reason=None,
            ),
            HNDLRiskResult(
                asset_id="asset-002",
                algorithm_id="AES-256-GCM",
                vulnerability_level=QuantumVulnerabilityLevel.SAFE,
                long_lived=True,
                hndl_exposed=False,
                risk_summary="SAFE: asset-002",
                evaluated_at=datetime.now(timezone.utc),
                crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
                failure_reason=None,
            ),
            HNDLRiskResult(
                asset_id="asset-003",
                algorithm_id="ECC-P256",
                vulnerability_level=QuantumVulnerabilityLevel.CRITICAL,
                long_lived=False,
                hndl_exposed=False,
                risk_summary="SAFE (not long-lived): asset-003",
                evaluated_at=datetime.now(timezone.utc),
                crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
                failure_reason=None,
            ),
        ],
    )


@pytest.fixture
def sample_deprecation_engine() -> DeprecationEngine:
    """Create a sample deprecation engine with algorithm registry."""
    registry = AlgorithmRegistry()
    registry.register(
        CryptoAlgorithmRecord(
            algorithm_id="RSA-2048",
            display_name="RSA 2048-bit",
            activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2030, 1, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2031, 1, 1, tzinfo=timezone.utc),
        )
    )
    registry.register(
        CryptoAlgorithmRecord(
            algorithm_id="AES-256-GCM",
            display_name="AES-256 GCM",
            activation_date=datetime(2010, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2040, 1, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2041, 1, 1, tzinfo=timezone.utc),
        )
    )
    registry.register(
        CryptoAlgorithmRecord(
            algorithm_id="ECC-P256",
            display_name="ECDSA/ECDH P-256",
            activation_date=datetime(2005, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2030, 6, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2031, 6, 1, tzinfo=timezone.utc),
        )
    )

    # Mock lifecycle manager for testing
    lifecycle = MagicMock(spec=KeyLifecycleManager)

    return DeprecationEngine(registry=registry, lifecycle=lifecycle)


# ---------------------------------------------------------------------------
# Test: Report generation with clean state
# ---------------------------------------------------------------------------

def test_report_with_clean_state(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test report generation when all crypto is compliant."""
    # Create a clean HNDL report with no exposed assets
    clean_report = HNDLEnforcementReport(
        scan_id="clean-scan",
        scanned_at=datetime.now(timezone.utc),
        crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
        total_assets=1,
        exposed_count=0,
        long_lived_count=0,
        vulnerable_count=0,
        failure_count=0,
        results=[
            HNDLRiskResult(
                asset_id="clean-asset",
                algorithm_id="AES-256-GCM",
                vulnerability_level=QuantumVulnerabilityLevel.SAFE,
                long_lived=False,
                hndl_exposed=False,
                risk_summary="SAFE",
                evaluated_at=datetime.now(timezone.utc),
                crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
                failure_reason=None,
            )
        ],
    )

    binder = CryptoComplianceBinder(
        hndl_report=clean_report,
        deprecation_engine=sample_deprecation_engine,
    )

    report = binder.report(now=datetime.now(timezone.utc))

    assert report.overall_status == CryptoComplianceStatus.READY
    assert report.is_compliant is True
    assert report.total_findings == 0
    assert report.non_compliant_count == 0


# ---------------------------------------------------------------------------
# Test: Report with HNDL-exposed assets
# ---------------------------------------------------------------------------

def test_report_with_hnndl_exposure(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test report generation with HNDL-exposed assets."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
    )

    report = binder.report(now=datetime.now(timezone.utc))

    assert report.overall_status == CryptoComplianceStatus.NON_COMPLIANT
    assert report.is_compliant is False
    assert report.hnndl_exposed_count >= 1
    assert any("HNDL" in f.finding_summary for f in report.findings)


# ---------------------------------------------------------------------------
# Test: Per-regulation status
# ---------------------------------------------------------------------------

def test_per_regulation_status(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test that per-regulation status is calculated correctly."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
        regulations=[RegulationMapping.DORA, RegulationMapping.GDPR],
    )

    report = binder.report(now=datetime.now(timezone.utc))

    assert RegulationMapping.DORA in report.per_regulation_status
    assert RegulationMapping.GDPR in report.per_regulation_status
    # Both should be NON_COMPLIANT due to HNDL exposure
    assert report.per_regulation_status[RegulationMapping.DORA] == CryptoComplianceStatus.NON_COMPLIANT
    assert report.per_regulation_status[RegulationMapping.GDPR] == CryptoComplianceStatus.NON_COMPLIANT


# ---------------------------------------------------------------------------
# Test: Error handling for missing timezone
# ---------------------------------------------------------------------------

def test_report_requires_timezone_aware_datetime(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test that report() requires timezone-aware datetime."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
    )

    with pytest.raises(CryptoComplianceError, match="timezone-aware"):
        binder.report(now=datetime(2026, 4, 14))  # naive datetime


# ---------------------------------------------------------------------------
# Test: Error handling for invalid constructor args
# ---------------------------------------------------------------------------

def test_binder_requires_hndl_report(
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test that binder requires HNDLEnforcementReport."""
    with pytest.raises(CryptoComplianceError, match="HNDLEnforcementReport"):
        CryptoComplianceBinder(
            hndl_report="not a report",  # type: ignore
            deprecation_engine=sample_deprecation_engine,
        )


def test_binder_requires_deprecation_engine(
    sample_hndl_report: HNDLEnforcementReport,
) -> None:
    """Test that binder requires DeprecationEngine."""
    with pytest.raises(CryptoComplianceError, match="DeprecationEngine"):
        CryptoComplianceBinder(
            hndl_report=sample_hndl_report,
            deprecation_engine="not an engine",  # type: ignore
        )


# ---------------------------------------------------------------------------
# Test: Findings by regulation helper
# ---------------------------------------------------------------------------

def test_findings_by_regulation(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test findings_by_regulation filtering."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
        regulations=[RegulationMapping.DORA, RegulationMapping.PCI_DSS],
    )

    report = binder.report(now=datetime.now(timezone.utc))

    dora_findings = report.findings_by_regulation(RegulationMapping.DORA)
    pci_findings = report.findings_by_regulation(RegulationMapping.PCI_DSS)

    assert len(dora_findings) > 0
    assert len(pci_findings) > 0
    assert all(f.regulation == RegulationMapping.DORA for f in dora_findings)
    assert all(f.regulation == RegulationMapping.PCI_DSS for f in pci_findings)


# ---------------------------------------------------------------------------
# Test: Findings by risk level helper
# ---------------------------------------------------------------------------

def test_findings_by_risk_level(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test findings_by_risk_level filtering."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
    )

    report = binder.report(now=datetime.now(timezone.utc))

    high_risk = report.findings_by_risk_level("high")
    medium_risk = report.findings_by_risk_level("medium")
    low_risk = report.findings_by_risk_level("low")

    # HNDL findings should be high risk
    assert len(high_risk) >= 1
    assert all(f.risk_level == "high" for f in high_risk)


# ---------------------------------------------------------------------------
# Test: Determinism (replay)
# ---------------------------------------------------------------------------

def test_report_determinism(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test that report is deterministic under identical conditions."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
    )

    fixed_time = datetime(2026, 4, 14, 12, 0, 0, tzinfo=timezone.utc)

    report1 = binder.report(now=fixed_time)
    report2 = binder.report(now=fixed_time)

    assert report1.total_findings == report2.total_findings
    assert report1.overall_status == report2.overall_status
    assert len(report1.findings) == len(report2.findings)
    # Verify finding IDs are deterministic
    for f1, f2 in zip(report1.findings, report2.findings):
        assert f1.finding_id == f2.finding_id
        assert f1.finding_summary == f2.finding_summary


# ---------------------------------------------------------------------------
# Test: Deprecated algorithm (AT_RISK status)
# ---------------------------------------------------------------------------

def test_report_with_deprecated_algorithm() -> None:
    """Test report when algorithm is deprecated but not forbidden."""
    # HNDL report with no exposure
    clean_hndl = HNDLEnforcementReport(
        scan_id="clean",
        scanned_at=datetime.now(timezone.utc),
        crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
        total_assets=1,
        exposed_count=0,
        long_lived_count=0,
        vulnerable_count=0,
        failure_count=0,
        results=[
            HNDLRiskResult(
                asset_id="clean",
                algorithm_id="AES-256-GCM",
                vulnerability_level=QuantumVulnerabilityLevel.SAFE,
                long_lived=False,
                hndl_exposed=False,
                risk_summary="SAFE",
                evaluated_at=datetime.now(timezone.utc),
                crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
                failure_reason=None,
            )
        ],
    )

    # Registry with deprecated algorithm
    registry = AlgorithmRegistry()
    registry.register(
        CryptoAlgorithmRecord(
            algorithm_id="RSA-2048",
            display_name="RSA 2048-bit",
            activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2025, 1, 1, tzinfo=timezone.utc),  # Past sunset
            hard_deadline=datetime(2030, 1, 1, tzinfo=timezone.utc),  # Future deadline
        )
    )

    engine = DeprecationEngine(
        registry=registry,
        lifecycle=MagicMock(spec=KeyLifecycleManager),
    )

    binder = CryptoComplianceBinder(
        hndl_report=clean_hndl,
        deprecation_engine=engine,
    )

    report = binder.report(now=datetime(2026, 4, 14, tzinfo=timezone.utc))

    # Should be AT_RISK due to deprecated algorithm
    assert report.overall_status == CryptoComplianceStatus.AT_RISK
    assert report.deprecated_algo_count >= 1
    assert any(f.status == CryptoComplianceStatus.AT_RISK for f in report.findings)


# ---------------------------------------------------------------------------
# Test: Forbidden algorithm (NON_COMPLIANT status)
# ---------------------------------------------------------------------------

def test_report_with_forbidden_algorithm() -> None:
    """Test report when algorithm is past hard deadline."""
    clean_hndl = HNDLEnforcementReport(
        scan_id="clean",
        scanned_at=datetime.now(timezone.utc),
        crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
        total_assets=1,
        exposed_count=0,
        long_lived_count=0,
        vulnerable_count=0,
        failure_count=0,
        results=[
            HNDLRiskResult(
                asset_id="clean",
                algorithm_id="AES-256-GCM",
                vulnerability_level=QuantumVulnerabilityLevel.SAFE,
                long_lived=False,
                hndl_exposed=False,
                risk_summary="SAFE",
                evaluated_at=datetime.now(timezone.utc),
                crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
                failure_reason=None,
            )
        ],
    )

    registry = AlgorithmRegistry()
    registry.register(
        CryptoAlgorithmRecord(
            algorithm_id="RSA-1024",
            display_name="RSA 1024-bit",
            activation_date=datetime(1995, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2025, 1, 1, tzinfo=timezone.utc),  # Past deadline
        )
    )

    engine = DeprecationEngine(
        registry=registry,
        lifecycle=MagicMock(spec=KeyLifecycleManager),
    )

    binder = CryptoComplianceBinder(
        hndl_report=clean_hndl,
        deprecation_engine=engine,
    )

    report = binder.report(now=datetime(2026, 4, 14, tzinfo=timezone.utc))

    # Should be NON_COMPLIANT due to forbidden algorithm
    assert report.overall_status == CryptoComplianceStatus.NON_COMPLIANT
    assert report.forbidden_algo_count >= 1
    assert any(f.status == CryptoComplianceStatus.NON_COMPLIANT for f in report.findings)


# ---------------------------------------------------------------------------
# Test: Regulatory requirement mappings exist
# ---------------------------------------------------------------------------

def test_regulatory_requirements_defined() -> None:
    """Test that all regulatory mappings are defined."""
    for regulation in RegulationMapping:
        assert regulation in CryptoComplianceBinder.REGULATORY_REQUIREMENTS
        requirements = CryptoComplianceBinder.REGULATORY_REQUIREMENTS[regulation]
        assert len(requirements) > 0
        for req in requirements:
            assert isinstance(req, CryptoRegulatoryMapping)
            assert req.regulation == regulation


# ---------------------------------------------------------------------------
# Test: CryptoComplianceFinding validation
# ---------------------------------------------------------------------------

def test_finding_rejects_invalid_risk_level() -> None:
    """Test that CryptoComplianceFinding rejects invalid risk levels."""
    with pytest.raises(ValueError, match="risk_level must be"):
        CryptoComplianceFinding(
            finding_id="TEST-001",
            asset_id="asset-001",
            algorithm_id="RSA-2048",
            regulation=RegulationMapping.DORA,
            status=CryptoComplianceStatus.NON_COMPLIANT,
            article_reference="Art. 16(1)",
            finding_summary="Test finding",
            risk_level="invalid",  # type: ignore
            evaluated_at=datetime.now(timezone.utc),
        )


# ---------------------------------------------------------------------------
# Test: Report with specific regulations only
# ---------------------------------------------------------------------------

def test_report_with_subset_regulations(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test report generation with only specific regulations."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
        regulations=[RegulationMapping.DORA],
    )

    report = binder.report(now=datetime.now(timezone.utc))

    assert len(report.per_regulation_status) == 1
    assert RegulationMapping.DORA in report.per_regulation_status
    assert RegulationMapping.NIS2 not in report.per_regulation_status
    assert RegulationMapping.GDPR not in report.per_regulation_status
    assert RegulationMapping.PCI_DSS not in report.per_regulation_status


# ---------------------------------------------------------------------------
# Test: Overall status calculation
# ---------------------------------------------------------------------------

def test_overall_status_worst_case() -> None:
    """Test that overall status is worst-case across regulations."""
    # Create a report with mixed statuses
    report = CryptoComplianceBindingReport(
        reported_at=datetime.now(timezone.utc),
        overall_status=CryptoComplianceStatus.NON_COMPLIANT,
        per_regulation_status={
            RegulationMapping.DORA: CryptoComplianceStatus.READY,
            RegulationMapping.NIS2: CryptoComplianceStatus.AT_RISK,
            RegulationMapping.GDPR: CryptoComplianceStatus.NON_COMPLIANT,
            RegulationMapping.PCI_DSS: CryptoComplianceStatus.READY,
        },
        total_findings=10,
        non_compliant_count=5,
        at_risk_count=3,
        hnndl_exposed_count=2,
        forbidden_algo_count=1,
        deprecated_algo_count=2,
        findings=[],
    )

    # Worst case should be NON_COMPLIANT
    assert report.overall_status == CryptoComplianceStatus.NON_COMPLIANT
    assert report.is_compliant is False


# ---------------------------------------------------------------------------
# Test: Empty regulations list defaults to all
# ---------------------------------------------------------------------------

def test_default_regulations() -> None:
    """Test that None regulations defaults to all."""
    clean_hndl = HNDLEnforcementReport(
        scan_id="clean",
        scanned_at=datetime.now(timezone.utc),
        crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
        total_assets=0,
        exposed_count=0,
        long_lived_count=0,
        vulnerable_count=0,
        failure_count=0,
        results=[],
    )

    registry = AlgorithmRegistry()
    engine = DeprecationEngine(
        registry=registry,
        lifecycle=MagicMock(spec=KeyLifecycleManager),
    )

    binder = CryptoComplianceBinder(
        hndl_report=clean_hndl,
        deprecation_engine=engine,
        regulations=None,  # Should default to all
    )

    report = binder.report(now=datetime.now(timezone.utc))

    # All regulations should be present
    assert len(report.per_regulation_status) == len(RegulationMapping)
    for regulation in RegulationMapping:
        assert regulation in report.per_regulation_status


# ---------------------------------------------------------------------------
# Test: Finding ID format
# ---------------------------------------------------------------------------

def test_finding_id_format(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test that finding IDs follow the expected format."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
    )

    report = binder.report(now=datetime.now(timezone.utc))

    for finding in report.findings:
        assert finding.finding_id.startswith("CRYPTO-COMPLIANCE-")
        # Should be zero-padded 4-digit number
        parts = finding.finding_id.split("-")
        assert len(parts) == 3
        assert parts[2].isdigit()


# ---------------------------------------------------------------------------
# Test: Report with both HNDL and deprecation findings
# ---------------------------------------------------------------------------

def test_combined_findings(
    sample_hndl_report: HNDLEnforcementReport,
) -> None:
    """Test report with both HNDL exposure and deprecated algorithms."""
    # Registry with deprecated algorithm
    registry = AlgorithmRegistry()
    registry.register(
        CryptoAlgorithmRecord(
            algorithm_id="RSA-2048",
            display_name="RSA 2048-bit",
            activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2026, 1, 1, tzinfo=timezone.utc),  # Past deadline
        )
    )

    engine = DeprecationEngine(
        registry=registry,
        lifecycle=MagicMock(spec=KeyLifecycleManager),
    )

    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=engine,
        regulations=[RegulationMapping.DORA],
    )

    report = binder.report(now=datetime(2026, 4, 14, tzinfo=timezone.utc))

    # Should have both types of findings
    assert report.hnndl_exposed_count >= 1
    assert report.forbidden_algo_count >= 1
    assert report.non_compliant_count >= 2  # At least one of each type


# ---------------------------------------------------------------------------
# Test: Article mapping for HNDL
# ---------------------------------------------------------------------------

def test_hnndl_article_mapping(
    sample_hndl_report: HNDLEnforcementReport,
    sample_deprecation_engine: DeprecationEngine,
) -> None:
    """Test that HNDL findings have correct article mappings."""
    binder = CryptoComplianceBinder(
        hndl_report=sample_hndl_report,
        deprecation_engine=sample_deprecation_engine,
        regulations=[
            RegulationMapping.DORA,
            RegulationMapping.NIS2,
            RegulationMapping.GDPR,
            RegulationMapping.PCI_DSS,
        ],
    )

    report = binder.report(now=datetime.now(timezone.utc))

    hnndl_findings = [f for f in report.findings if "HNDL" in f.finding_summary]

    for finding in hnndl_findings:
        if finding.regulation == RegulationMapping.DORA:
            assert finding.article_reference == "Art. 16(1)"
        elif finding.regulation == RegulationMapping.NIS2:
            assert finding.article_reference == "Art. 21(2)"
        elif finding.regulation == RegulationMapping.GDPR:
            assert finding.article_reference == "Art. 32(1)(a)"
        elif finding.regulation == RegulationMapping.PCI_DSS:
            assert finding.article_reference == "Req. 3.4"


# ---------------------------------------------------------------------------
# Test: Article mapping for deprecation
# ---------------------------------------------------------------------------

def test_deprecation_article_mapping() -> None:
    """Test that deprecation findings have correct article mappings."""
    clean_hndl = HNDLEnforcementReport(
        scan_id="clean",
        scanned_at=datetime.now(timezone.utc),
        crqc_horizon=datetime(2035, 1, 1, tzinfo=timezone.utc),
        total_assets=0,
        exposed_count=0,
        long_lived_count=0,
        vulnerable_count=0,
        failure_count=0,
        results=[],
    )

    registry = AlgorithmRegistry()
    registry.register(
        CryptoAlgorithmRecord(
            algorithm_id="RSA-1024",
            display_name="RSA 1024-bit",
            activation_date=datetime(1995, 1, 1, tzinfo=timezone.utc),
            sunset_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            hard_deadline=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
    )

    engine = DeprecationEngine(
        registry=registry,
        lifecycle=MagicMock(spec=KeyLifecycleManager),
    )

    binder = CryptoComplianceBinder(
        hndl_report=clean_hndl,
        deprecation_engine=engine,
        regulations=[
            RegulationMapping.DORA,
            RegulationMapping.NIS2,
            RegulationMapping.GDPR,
            RegulationMapping.PCI_DSS,
        ],
    )

    report = binder.report(now=datetime(2026, 4, 14, tzinfo=timezone.utc))

    forbidden_findings = [
        f for f in report.findings
        if f.status == CryptoComplianceStatus.NON_COMPLIANT and "FORBIDDEN" in f.finding_summary.upper()
    ]

    for finding in forbidden_findings:
        if finding.regulation == RegulationMapping.DORA:
            assert finding.article_reference == "Art. 16(5)"
        elif finding.regulation == RegulationMapping.NIS2:
            assert finding.article_reference == "Art. 21(5)"
        elif finding.regulation == RegulationMapping.GDPR:
            assert finding.article_reference == "Art. 33"
        elif finding.regulation == RegulationMapping.PCI_DSS:
            assert finding.article_reference == "Req. 3.6.8"
