"""
runtime/compliance/tests/test_cra_compliance.py — Tests for WQ-UNI-083

Tests for CRAComplianceEngine: Cyber Resilience Act compliance assessment.
"""

from datetime import datetime, timezone
import pytest

from src.protocols.runtime.compliance.cra_compliance import (
    CRAComplianceEngine,
    CRAComplianceReport,
    SecurityControl,
    VulnerabilityRecord,
    CRASecurityLevel,
    VulnerabilitySeverity,
    VulnerabilityStatus,
    CRAComplianceError,
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_controls() -> list:
    """Create sample security controls."""
    return [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Secure Development Policy",
            description="Documented secure development lifecycle",
            validated=True,
            validation_evidence="SDLC-DOC-001",
        ),
        SecurityControl(
            control_id="CRA-SC-002",
            cra_article="Art. 7",
            control_name="Risk Assessment",
            description="Security risk assessment process",
            validated=True,
            validation_evidence="RISK-DOC-001",
        ),
        SecurityControl(
            control_id="CRA-SC-003",
            cra_article="Art. 7",
            control_name="Security Testing",
            description="Regular security testing program",
            validated=False,
        ),
    ]


@pytest.fixture
def sample_vulnerabilities() -> list:
    """Create sample vulnerability records."""
    return [
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-001",
            severity=VulnerabilitySeverity.HIGH,
            status=VulnerabilityStatus.IN_REMEDIATION,
            title="Buffer overflow in parser",
            description="Stack-based buffer overflow...",
            affected_component="parser.py",
            remediation="Input validation added",
        ),
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-002",
            severity=VulnerabilitySeverity.LOW,
            status=VulnerabilityStatus.RESOLVED,
            title="Information disclosure in logs",
            description="Sensitive data in debug logs",
            affected_component="logger.py",
            remediation="Log sanitization",
            remediated_at="2026-04-10T10:00:00Z",
        ),
    ]


# ---------------------------------------------------------------------------
# Test: Basic assessment
# ---------------------------------------------------------------------------

def test_assess_with_controls_and_vulnerabilities(
    sample_controls: list,
    sample_vulnerabilities: list,
) -> None:
    """Test assessment with controls and vulnerabilities."""
    engine = CRAComplianceEngine()

    report = engine.assess(
        product_id="test-product",
        controls=sample_controls,
        vulnerabilities=sample_vulnerabilities,
    )

    assert report.product_id == "test-product"
    assert report.total_controls == 3
    assert report.validated_controls == 2
    assert report.unvalidated_mandatory >= 1
    assert report.total_vulnerabilities == 2
    assert report.open_vulnerabilities == 0  # IN_REMEDIATION and RESOLVED


# ---------------------------------------------------------------------------
# Test: Error on empty product_id
# ---------------------------------------------------------------------------

def test_assess_requires_product_id() -> None:
    """Test that assess() requires non-empty product_id."""
    engine = CRAComplianceEngine()

    with pytest.raises(CRAComplianceError, match="product_id"):
        engine.assess(
            product_id="",
            controls=[],
            vulnerabilities=[],
        )

    with pytest.raises(CRAComplianceError, match="product_id"):
        engine.assess(
            product_id=None,  # type: ignore
            controls=[],
            vulnerabilities=[],
        )


# ---------------------------------------------------------------------------
# Test: is_compliant property
# ---------------------------------------------------------------------------

def test_is_compliant_property() -> None:
    """Test is_compliant property."""
    engine = CRAComplianceEngine()

    # Compliant scenario
    compliant_controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Secure Development Policy",
            description="Test",
            validated=True,
            mandatory=True,
        ),
    ]
    compliant_vulns = [
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-001",
            severity=VulnerabilitySeverity.LOW,
            status=VulnerabilityStatus.RESOLVED,
            title="Fixed bug",
            description="Test",
            affected_component="test.py",
        ),
    ]

    report_compliant = engine.assess(
        product_id="test",
        controls=compliant_controls,
        vulnerabilities=compliant_vulns,
    )
    assert report_compliant.is_compliant is True

    # Non-compliant scenario (unvalidated mandatory control)
    non_compliant_controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Secure Development Policy",
            description="Test",
            validated=False,
            mandatory=True,
        ),
    ]

    report_non_compliant = engine.assess(
        product_id="test",
        controls=non_compliant_controls,
        vulnerabilities=[],
    )
    assert report_non_compliant.is_compliant is False


# ---------------------------------------------------------------------------
# Test: Critical vulnerability blocks compliance
# ---------------------------------------------------------------------------

def test_critical_vulnerability_blocks_compliance() -> None:
    """Test that critical vulnerabilities block compliance."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Secure Development Policy",
            description="Test",
            validated=True,
            mandatory=True,
        ),
    ]

    # Critical vulnerability in OPEN status
    critical_vuln = VulnerabilityRecord(
        vulnerability_id="CRA-VULN-001",
        severity=VulnerabilitySeverity.CRITICAL,
        status=VulnerabilityStatus.OPEN,
        title="Critical RCE",
        description="Remote code execution...",
        affected_component="core.py",
    )

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=[critical_vuln],
    )

    assert report.is_compliant is False
    assert report.critical_vulnerabilities == 1
    assert report.cra_notifications_due == 1


# ---------------------------------------------------------------------------
# Test: Security level determination
# ---------------------------------------------------------------------------

def test_security_level_determination() -> None:
    """Test security level classification."""
    engine = CRAComplianceEngine()

    # BASIC level - all mandatory validated, no critical vulns
    basic_controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Basic Control",
            description="Test",
            validated=True,
            mandatory=True,
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=basic_controls,
        vulnerabilities=[],
    )
    assert report.security_level == CRASecurityLevel.BASIC


# ---------------------------------------------------------------------------
# Test: compliance_percentage property
# ---------------------------------------------------------------------------

def test_compliance_percentage_property() -> None:
    """Test compliance_percentage calculation."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Control 1",
            description="Test",
            validated=True,
            mandatory=True,
        ),
        SecurityControl(
            control_id="CRA-SC-002",
            cra_article="Art. 7",
            control_name="Control 2",
            description="Test",
            validated=False,
            mandatory=True,
        ),
        SecurityControl(
            control_id="CRA-SC-003",
            cra_article="Art. 7",
            control_name="Control 3",
            description="Test",
            validated=True,
            mandatory=False,
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=[],
    )

    assert report.total_controls == 3
    assert report.validated_controls == 2
    assert report.compliance_percentage == (2 / 3) * 100


# ---------------------------------------------------------------------------
# Test: to_dict method
# ---------------------------------------------------------------------------

def test_report_to_dict() -> None:
    """Test CRAComplianceReport.to_dict()."""
    engine = CRAComplianceEngine()
    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Test Control",
            description="Test",
            validated=True,
        ),
    ]

    report = engine.assess(
        product_id="test-product",
        controls=controls,
        vulnerabilities=[],
    )

    d = report.to_dict()
    assert d["product_id"] == "test-product"
    assert d["security_level"] == "basic"
    assert len(d["controls"]) == 1


# ---------------------------------------------------------------------------
# Test: Vulnerability CRA notification flag
# ---------------------------------------------------------------------------

def test_vulnerability_cra_notification() -> None:
    """Test that critical vulnerabilities have CRA notification flag."""
    critical_vuln = VulnerabilityRecord(
        vulnerability_id="CRA-VULN-001",
        severity=VulnerabilitySeverity.CRITICAL,
        status=VulnerabilityStatus.OPEN,
        title="Critical vulnerability",
        description="Test",
        affected_component="test.py",
    )

    assert critical_vuln.cra_notification is True

    # Non-critical should not require notification
    low_vuln = VulnerabilityRecord(
        vulnerability_id="CRA-VULN-002",
        severity=VulnerabilitySeverity.LOW,
        status=VulnerabilityStatus.OPEN,
        title="Low severity bug",
        description="Test",
        affected_component="test.py",
    )

    assert low_vuln.cra_notification is False


# ---------------------------------------------------------------------------
# Test: Vulnerability status transitions
# ---------------------------------------------------------------------------

def test_vulnerability_status_transitions() -> None:
    """Test vulnerability status tracking."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Test",
            description="Test",
            validated=True,
        ),
    ]

    vulns = [
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-001",
            severity=VulnerabilitySeverity.HIGH,
            status=VulnerabilityStatus.OPEN,
            title="Open bug",
            description="Test",
            affected_component="test.py",
        ),
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-002",
            severity=VulnerabilitySeverity.MEDIUM,
            status=VulnerabilityStatus.IN_REMEDIATION,
            title="Fixing bug",
            description="Test",
            affected_component="test.py",
        ),
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-003",
            severity=VulnerabilitySeverity.LOW,
            status=VulnerabilityStatus.RESOLVED,
            title="Fixed bug",
            description="Test",
            affected_component="test.py",
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=vulns,
    )

    assert report.total_vulnerabilities == 3
    assert report.open_vulnerabilities == 1


# ---------------------------------------------------------------------------
# Test: Empty controls list
# ---------------------------------------------------------------------------

def test_assess_with_empty_controls() -> None:
    """Test assessment with no controls."""
    engine = CRAComplianceEngine()

    report = engine.assess(
        product_id="test-product",
        controls=[],
        vulnerabilities=[],
    )

    assert report.total_controls == 0
    assert report.validated_controls == 0
    assert report.compliance_percentage == 0.0
    assert report.security_level == CRASecurityLevel.NON_COMPLIANT


# ---------------------------------------------------------------------------
# Test: Mandatory controls tracking
# ---------------------------------------------------------------------------

def test_mandatory_controls_tracking() -> None:
    """Test mandatory control counting."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Mandatory Control",
            description="Test",
            validated=True,
            mandatory=True,
        ),
        SecurityControl(
            control_id="CRA-SC-002",
            cra_article="Art. 7",
            control_name="Optional Control",
            description="Test",
            validated=False,
            mandatory=False,
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=[],
    )

    assert report.mandatory_controls == 1
    assert report.unvalidated_mandatory == 0


# ---------------------------------------------------------------------------
# Test: Determinism
# ---------------------------------------------------------------------------

def test_assess_determinism() -> None:
    """Test that assessment is deterministic."""
    engine = CRAComplianceEngine()
    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Test",
            description="Test",
            validated=True,
        ),
    ]
    vulns = [
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-001",
            severity=VulnerabilitySeverity.HIGH,
            status=VulnerabilityStatus.OPEN,
            title="Test",
            description="Test",
            affected_component="test.py",
        ),
    ]

    report1 = engine.assess(product_id="test", controls=controls, vulnerabilities=vulns)
    report2 = engine.assess(product_id="test", controls=controls, vulnerabilities=vulns)

    # assessed_at will differ, but other fields should match
    assert report1.product_id == report2.product_id
    assert report1.security_level == report2.security_level
    assert report1.total_controls == report2.total_controls
    assert report1.total_vulnerabilities == report2.total_vulnerabilities


# ---------------------------------------------------------------------------
# Test: ESSENTIAL security level
# ---------------------------------------------------------------------------

def test_essential_security_level() -> None:
    """Test ESSENTIAL security level classification."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Essential Infrastructure Control",
            description="Test",
            validated=True,
            mandatory=True,
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=[],
    )

    assert report.security_level == CRASecurityLevel.ESSENTIAL


# ---------------------------------------------------------------------------
# Test: IMPORTANT security level
# ---------------------------------------------------------------------------

def test_important_security_level() -> None:
    """Test IMPORTANT security level classification."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="High-Risk Product Control",
            description="Test",
            validated=True,
            mandatory=True,
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=[],
    )

    assert report.security_level == CRASecurityLevel.IMPORTANT


# ---------------------------------------------------------------------------
# Test: NON_COMPLIANT due to unvalidated mandatory
# ---------------------------------------------------------------------------

def test_non_compliant_unvalidated_mandatory() -> None:
    """Test NON_COMPLIANT status due to unvalidated mandatory control."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Mandatory Control",
            description="Test",
            validated=False,
            mandatory=True,
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=[],
    )

    assert report.security_level == CRASecurityLevel.NON_COMPLIANT
    assert report.is_compliant is False


# ---------------------------------------------------------------------------
# Test: Vulnerability with CVE ID
# ---------------------------------------------------------------------------

def test_vulnerability_with_cve_id() -> None:
    """Test vulnerability record with CVE identifier."""
    vuln = VulnerabilityRecord(
        vulnerability_id="CRA-VULN-001",
        severity=VulnerabilitySeverity.HIGH,
        status=VulnerabilityStatus.OPEN,
        title="CVE-2024-1234",
        description="Known vulnerability",
        affected_component="test.py",
        cve_id="CVE-2024-1234",
    )

    assert vuln.cve_id == "CVE-2024-1234"


# ---------------------------------------------------------------------------
# Test: Vulnerability auto-timestamp
# ---------------------------------------------------------------------------

def test_vulnerability_auto_timestamp() -> None:
    """Test that vulnerability gets auto timestamp."""
    vuln = VulnerabilityRecord(
        vulnerability_id="CRA-VULN-001",
        severity=VulnerabilitySeverity.HIGH,
        status=VulnerabilityStatus.OPEN,
        title="Test",
        description="Test",
        affected_component="test.py",
    )

    assert vuln.reported_at is not None


# ---------------------------------------------------------------------------
# Test: All vulnerability severities
# ---------------------------------------------------------------------------

def test_all_vulnerability_severities() -> None:
    """Test all vulnerability severity levels."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Test",
            description="Test",
            validated=True,
        ),
    ]

    vulns = [
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-CRITICAL",
            severity=VulnerabilitySeverity.CRITICAL,
            status=VulnerabilityStatus.OPEN,
            title="Critical",
            description="Test",
            affected_component="test.py",
        ),
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-HIGH",
            severity=VulnerabilitySeverity.HIGH,
            status=VulnerabilityStatus.OPEN,
            title="High",
            description="Test",
            affected_component="test.py",
        ),
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-MEDIUM",
            severity=VulnerabilitySeverity.MEDIUM,
            status=VulnerabilityStatus.OPEN,
            title="Medium",
            description="Test",
            affected_component="test.py",
        ),
        VulnerabilityRecord(
            vulnerability_id="CRA-VULN-LOW",
            severity=VulnerabilitySeverity.LOW,
            status=VulnerabilityStatus.OPEN,
            title="Low",
            description="Test",
            affected_component="test.py",
        ),
    ]

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=vulns,
    )

    assert report.critical_vulnerabilities == 1
    assert report.cra_notifications_due == 1


# ---------------------------------------------------------------------------
# Test: Resolved critical vulnerability doesn't block compliance
# ---------------------------------------------------------------------------

def test_resolved_critical_vulnerability() -> None:
    """Test that resolved critical vulnerability doesn't block compliance."""
    engine = CRAComplianceEngine()

    controls = [
        SecurityControl(
            control_id="CRA-SC-001",
            cra_article="Art. 7",
            control_name="Test",
            description="Test",
            validated=True,
            mandatory=True,
        ),
    ]

    vuln = VulnerabilityRecord(
        vulnerability_id="CRA-VULN-001",
        severity=VulnerabilitySeverity.CRITICAL,
        status=VulnerabilityStatus.RESOLVED,
        title="Fixed critical bug",
        description="Test",
        affected_component="test.py",
        remediated_at="2026-04-10T10:00:00Z",
    )

    report = engine.assess(
        product_id="test",
        controls=controls,
        vulnerabilities=[vuln],
    )

    assert report.critical_vulnerabilities == 0
    assert report.is_compliant is True
    assert report.cra_notifications_due == 0
