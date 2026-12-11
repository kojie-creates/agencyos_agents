"""
WQ-UNI-044 — Risk Domain Coverage Engine: Test Suite.

Tests cover all 8 admissibility criteria and 3 success criteria:

Admissibility:
1. Outputs derived from validated inputs
2. Deterministic and reproducible
3. No implicit assumptions
4. All states explicitly validated
5. Missing data = failure state
6. All risk domains explicitly enumerated
7. Temporal validity context
8. Schema contract conformance

Success:
1. All known risk domains explicitly modeled
2. Emerging risk categories continuously incorporated
3. No uncovered governance domains remain
"""

import pytest
from src.protocols.runtime.compliance.risk_domain_coverage import (
    RiskDomain,
    RISK_DOMAINS,
    DomainCoverageRecord,
    RiskDomainCoverageReport,
    DomainMissingError,
    DomainInvalidError,
    generate_coverage_report,
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def valid_domain_inputs():
    """Valid inputs covering all risk domains."""
    return {
        "cybersecurity": {
            "controls": [
                {"implemented": True},
                {"implemented": True},
                {"implemented": True},
                {"implemented": False},
            ],
            "gaps": ["Encryption at rest not implemented"],
        },
        "data_privacy": {
            "controls": [
                {"implemented": True},
                {"implemented": True},
            ],
            "gaps": [],
        },
        "algorithmic_bias": {
            "controls": [
                {"implemented": True},
                {"implemented": False},
            ],
            "gaps": ["Bias testing not automated"],
        },
        "operational_resilience": {
            "controls": [
                {"implemented": True},
                {"implemented": True},
                {"implemented": True},
            ],
            "gaps": [],
        },
        "third_party_risk": {
            "controls": [
                {"implemented": False},
                {"implemented": False},
            ],
            "gaps": ["Vendor assessments not performed", "No SLA monitoring"],
        },
        "regulatory_compliance": {
            "controls": [
                {"implemented": True},
                {"implemented": True},
            ],
            "gaps": [],
        },
        "reputational": {
            "controls": [
                {"implemented": True},
            ],
            "gaps": [],
        },
        "financial": {
            "controls": [
                {"implemented": True},
                {"implemented": True},
            ],
            "gaps": [],
        },
        "socioeconomic": {
            "controls": [
                {"implemented": False},
            ],
            "gaps": ["No socioeconomic impact assessment"],
        },
        "emerging_technology": {
            "controls": [
                {"implemented": True},
                {"implemented": True},
            ],
            "gaps": [],
        },
    }


@pytest.fixture
def window_dates():
    return ("2026-04-15T00:00:00Z", "2026-04-15T23:59:59Z")


# ---------------------------------------------------------------------------
# Test RiskDomain enum (Success Criterion 1)
# ---------------------------------------------------------------------------


class TestRiskDomainEnum:
    """Test RiskDomain closed taxonomy."""

    def test_all_domains_defined(self):
        """All 10 risk domains are explicitly modeled."""
        assert len(RiskDomain) == 10

    def test_socioeconomic_domain_exists(self):
        """Socioeconomic domain exists (MIT gap closure)."""
        assert RiskDomain.SOCIOECONOMIC.value == "socioeconomic"

    def test_emerging_technology_domain_exists(self):
        """Emerging technology domain exists for continuous incorporation."""
        assert RiskDomain.EMERGING_TECHNOLOGY.value == "emerging_technology"

    def test_risk_domains_frozenset(self):
        """RISK_DOMAINS is a frozenset for immutability."""
        assert isinstance(RISK_DOMAINS, frozenset)
        assert len(RISK_DOMAINS) == 10

    def test_domain_values_are_strings(self):
        """All domain values are strings."""
        for domain in RiskDomain:
            assert isinstance(domain.value, str)


# ---------------------------------------------------------------------------
# Test DomainCoverageRecord
# ---------------------------------------------------------------------------


class TestDomainCoverageRecord:
    """Test DomainCoverageRecord dataclass."""

    def test_creation(self):
        """Record can be created with all fields."""
        record = DomainCoverageRecord(
            domain=RiskDomain.CYBERSECURITY,
            covered=True,
            coverage_pct=75.0,
            controls_count=4,
            gaps=["Gap 1"],
            temporal_context="2026-04-15T00:00:00Z / 2026-04-15T23:59:59Z",
            evaluated_at="2026-04-15T12:00:00Z",
        )
        assert record.domain == RiskDomain.CYBERSECURITY
        assert record.covered is True
        assert record.coverage_pct == 75.0

    def test_frozen(self):
        """Record is immutable."""
        record = DomainCoverageRecord(
            domain=RiskDomain.DATA_PRIVACY,
            covered=False,
            coverage_pct=50.0,
            controls_count=2,
            gaps=[],
            temporal_context="window",
            evaluated_at="now",
        )
        with pytest.raises(AttributeError):
            record.covered = True  # type: ignore

    def test_to_dict(self):
        """to_dict() produces plain dict."""
        record = DomainCoverageRecord(
            domain=RiskDomain.FINANCIAL,
            covered=True,
            coverage_pct=100.0,
            controls_count=2,
            gaps=[],
            temporal_context="w",
            evaluated_at="e",
        )
        d = record.to_dict()
        assert d["domain"] == "financial"
        assert d["covered"] is True
        assert d["coverage_pct"] == 100.0
        assert d["gaps"] == []


# ---------------------------------------------------------------------------
# Test RiskDomainCoverageReport
# ---------------------------------------------------------------------------


class TestRiskDomainCoverageReport:
    """Test RiskDomainCoverageReport dataclass."""

    def test_creation(self):
        """Report can be created."""
        report = RiskDomainCoverageReport(
            report_id="test-123",
            domains=(),
            overall_coverage_pct=75.0,
            uncovered_domains=("socioeconomic",),
            generated_at="2026-04-15T12:00:00Z",
            temporal_context="window",
        )
        assert report.report_id == "test-123"
        assert report.overall_coverage_pct == 75.0

    def test_domain_ids(self):
        """domain_ids() returns tuple of domain values."""
        rec1 = DomainCoverageRecord(
            domain=RiskDomain.CYBERSECURITY,
            covered=True,
            coverage_pct=100.0,
            controls_count=1,
            gaps=(),
            temporal_context="w",
            evaluated_at="e",
        )
        rec2 = DomainCoverageRecord(
            domain=RiskDomain.SOCIOECONOMIC,
            covered=False,
            coverage_pct=0.0,
            controls_count=0,
            gaps=("gap",),
            temporal_context="w",
            evaluated_at="e",
        )
        report = RiskDomainCoverageReport(
            report_id="test",
            domains=(rec1, rec2),
            overall_coverage_pct=50.0,
            uncovered_domains=("socioeconomic",),
            generated_at="now",
            temporal_context="w",
        )
        assert report.domain_ids() == ("cybersecurity", "socioeconomic")

    def test_to_dict(self):
        """to_dict() produces serializable dict."""
        report = RiskDomainCoverageReport(
            report_id="test",
            domains=(),
            overall_coverage_pct=0.0,
            uncovered_domains=(),
            generated_at="now",
            temporal_context="w",
        )
        d = report.to_dict()
        assert d["report_id"] == "test"
        assert isinstance(d["domains"], list)
        assert isinstance(d["uncovered_domains"], list)


# ---------------------------------------------------------------------------
# Test generate_coverage_report — Success paths
# ---------------------------------------------------------------------------


class TestGenerateCoverageReportSuccess:
    """Test successful report generation."""

    def test_all_domains_included(self, valid_domain_inputs, window_dates):
        """All 10 risk domains are included in report."""
        report = generate_coverage_report(
            valid_domain_inputs, *window_dates
        )
        assert len(report.domains) == 10
        assert len(report.domain_ids()) == 10

    def test_coverage_computed_correctly(self, window_dates):
        """Coverage percentage is computed from controls."""
        inputs = {
            "cybersecurity": {"controls": [
                {"implemented": True},
                {"implemented": True},
                {"implemented": True},
                {"implemented": False},
            ], "gaps": []},
            "data_privacy": {"controls": [
                {"implemented": True}, {"implemented": True}
            ], "gaps": []},
            "algorithmic_bias": {"controls": [
                {"implemented": True}, {"implemented": False}
            ], "gaps": []},
            "operational_resilience": {"controls": [
                {"implemented": True}, {"implemented": True}, {"implemented": True}
            ], "gaps": []},
            "third_party_risk": {"controls": [
                {"implemented": False}, {"implemented": False}
            ], "gaps": []},
            "regulatory_compliance": {"controls": [
                {"implemented": True}, {"implemented": True}
            ], "gaps": []},
            "reputational": {"controls": [
                {"implemented": True}
            ], "gaps": []},
            "financial": {"controls": [
                {"implemented": True}, {"implemented": True}
            ], "gaps": []},
            "socioeconomic": {"controls": [
                {"implemented": False}
            ], "gaps": []},
            "emerging_technology": {"controls": [
                {"implemented": True}, {"implemented": True}
            ], "gaps": []},
        }
        report = generate_coverage_report(inputs, *window_dates)
        cyber = next(d for d in report.domains if d.domain == RiskDomain.CYBERSECURITY)
        assert cyber.coverage_pct == 75.0  # 3/4
        assert cyber.controls_count == 4

    def test_covered_threshold_80_percent(self, window_dates):
        """covered=True when coverage_pct >= 80%."""
        inputs = {d.value: {"controls": [
            {"implemented": True} for _ in range(5)
        ], "gaps": []} for d in RiskDomain}
        # Make one domain have exactly 80%
        inputs["cybersecurity"]["controls"] = [
            {"implemented": True},
            {"implemented": True},
            {"implemented": True},
            {"implemented": True},
            {"implemented": False},
        ]
        report = generate_coverage_report(inputs, *window_dates)
        cyber = next(d for d in report.domains if d.domain == RiskDomain.CYBERSECURITY)
        assert cyber.coverage_pct == 80.0
        assert cyber.covered is True

    def test_uncovered_below_80_percent(self, window_dates):
        """covered=False when coverage_pct < 80%."""
        inputs = {d.value: {"controls": [
            {"implemented": True} for _ in range(5)
        ], "gaps": []} for d in RiskDomain}
        # Make socioeconomic have 0%
        inputs["socioeconomic"]["controls"] = []
        report = generate_coverage_report(inputs, *window_dates)
        socio = next(d for d in report.domains if d.domain == RiskDomain.SOCIOECONOMIC)
        assert socio.coverage_pct == 0.0
        assert socio.covered is False
        assert "socioeconomic" in report.uncovered_domains

    def test_gaps_captured(self, valid_domain_inputs, window_dates):
        """Gaps are captured in record."""
        report = generate_coverage_report(valid_domain_inputs, *window_dates)
        cyber = next(d for d in report.domains if d.domain == RiskDomain.CYBERSECURITY)
        assert "Encryption at rest not implemented" in cyber.gaps

    def test_temporal_context_present(self, valid_domain_inputs, window_dates):
        """Temporal context present on every record."""
        report = generate_coverage_report(valid_domain_inputs, *window_dates)
        expected = f"{window_dates[0]} / {window_dates[1]}"
        assert report.temporal_context == expected
        for domain in report.domains:
            assert domain.temporal_context == expected


# ---------------------------------------------------------------------------
# Test determinism (Admissibility Criterion 2)
# ---------------------------------------------------------------------------


class TestDeterminism:
    """Test outputs are deterministic and reproducible."""

    def test_identical_inputs_identical_outputs(self, valid_domain_inputs, window_dates):
        """Identical inputs produce identical coverage percentages."""
        r1 = generate_coverage_report(valid_domain_inputs, *window_dates)
        r2 = generate_coverage_report(valid_domain_inputs, *window_dates)
        # report_id and generated_at differ, but coverage should match
        for i, d1 in enumerate(r1.domains):
            d2 = r2.domains[i]
            assert d1.coverage_pct == d2.coverage_pct
            assert d1.covered == d2.covered
            assert d1.gaps == d2.gaps

    def test_domains_sorted_deterministically(self, valid_domain_inputs, window_dates):
        """Domains are sorted by value for deterministic ordering."""
        report = generate_coverage_report(valid_domain_inputs, *window_dates)
        domain_ids = report.domain_ids()
        assert domain_ids == tuple(sorted(domain_ids))


# ---------------------------------------------------------------------------
# Test error paths (Admissibility Criteria 3, 4, 5)
# ---------------------------------------------------------------------------


class TestErrorPaths:
    """Test missing/invalid data produces failure state."""

    def test_empty_inputs_raises(self, window_dates):
        """Empty domain_inputs raises ValueError."""
        with pytest.raises(ValueError, match="domain_inputs must be non-empty"):
            generate_coverage_report({}, *window_dates)

    def test_missing_domain_raises(self, valid_domain_inputs, window_dates):
        """Missing required domain raises DomainMissingError."""
        del valid_domain_inputs["socioeconomic"]
        with pytest.raises(DomainMissingError, match="socioeconomic"):
            generate_coverage_report(valid_domain_inputs, *window_dates)

    def test_missing_emerging_tech_raises(self, valid_domain_inputs, window_dates):
        """Missing emerging_technology raises DomainMissingError."""
        del valid_domain_inputs["emerging_technology"]
        with pytest.raises(DomainMissingError, match="emerging_technology"):
            generate_coverage_report(valid_domain_inputs, *window_dates)

    def test_controls_not_list_raises(self, window_dates):
        """controls must be a list."""
        inputs = {d.value: {"controls": "not_a_list"} for d in RiskDomain}
        with pytest.raises(DomainInvalidError, match="controls must be a list"):
            generate_coverage_report(inputs, *window_dates)

    def test_control_missing_implemented_raises(self, window_dates):
        """Control missing 'implemented' field raises."""
        inputs = {d.value: {"controls": [{}], "gaps": []} for d in RiskDomain}
        with pytest.raises(DomainInvalidError, match="'implemented'"):
            generate_coverage_report(inputs, *window_dates)

    def test_implemented_not_bool_raises(self, window_dates):
        """Control 'implemented' must be boolean."""
        inputs = {d.value: {"controls": [{"implemented": "yes"}], "gaps": []} for d in RiskDomain}
        with pytest.raises(DomainInvalidError, match="must be bool"):
            generate_coverage_report(inputs, *window_dates)

    def test_gaps_not_list_raises(self, window_dates):
        """gaps must be a list if present."""
        inputs = {d.value: {"controls": [], "gaps": "not_a_list"} for d in RiskDomain}
        with pytest.raises(DomainInvalidError, match="gaps must be a list"):
            generate_coverage_report(inputs, *window_dates)

    def test_domain_data_not_dict_raises(self, window_dates):
        """Domain data must be a dict."""
        inputs = {d.value: "not_a_dict" for d in RiskDomain}
        with pytest.raises(DomainInvalidError, match="must be a dict"):
            generate_coverage_report(inputs, *window_dates)


# ---------------------------------------------------------------------------
# Test overall coverage computation
# ---------------------------------------------------------------------------


class TestOverallCoverage:
    """Test overall_coverage_pct computation."""

    def test_all_100_percent_overall(self, window_dates):
        """All domains at 100% produces 100% overall."""
        inputs = {d.value: {"controls": [{"implemented": True}], "gaps": []} for d in RiskDomain}
        report = generate_coverage_report(inputs, *window_dates)
        assert report.overall_coverage_pct == 100.0
        assert len(report.uncovered_domains) == 0

    def test_mixed_coverage_overall(self, window_dates):
        """Mixed coverage produces correct average."""
        # 5 domains at 100%, 5 domains at 0%
        inputs = {}
        for i, d in enumerate(RiskDomain):
            if i < 5:
                inputs[d.value] = {"controls": [{"implemented": True}], "gaps": []}
            else:
                inputs[d.value] = {"controls": [], "gaps": ["missing"]}
        report = generate_coverage_report(inputs, *window_dates)
        assert report.overall_coverage_pct == 50.0
        assert len(report.uncovered_domains) == 5


# ---------------------------------------------------------------------------
# Test integration (full workflow)
# ---------------------------------------------------------------------------


class TestIntegration:
    """Full workflow integration tests."""

    def test_full_workflow(self, valid_domain_inputs, window_dates):
        """Complete workflow from inputs to report."""
        report = generate_coverage_report(valid_domain_inputs, *window_dates)

        # Verify report structure
        assert report.report_id is not None
        assert len(report.domains) == 10
        assert isinstance(report.overall_coverage_pct, float)
        assert isinstance(report.uncovered_domains, tuple)

        # Verify all domains present
        for domain in RiskDomain:
            domain_record = next(
                (d for d in report.domains if d.domain == domain), None
            )
            assert domain_record is not None, f"{domain.value} missing from report"

        # Verify socioeconomic and emerging_technology included
        assert "socioeconomic" in report.domain_ids()
        assert "emerging_technology" in report.domain_ids()

        # Verify uncovered domains match < 80% coverage
        for domain_id in report.uncovered_domains:
            domain_record = next(d for d in report.domains if d.domain.value == domain_id)
            assert domain_record.coverage_pct < 80.0
