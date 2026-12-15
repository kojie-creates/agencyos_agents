"""
WQ-UNI-046 — Lifecycle Coverage Enforcement Engine: Test Suite.

Tests cover all 8 admissibility criteria and 3 success criteria:

Admissibility:
1. Outputs derived from validated inputs
2. All lifecycle stages explicitly enumerated
3. No implicit lifecycle assumptions
4. Missing lifecycle stages result in failure
5. All outputs deterministic and reproducible
6. Temporal lifecycle transitions validated
7. Schema contract compliance enforced
8. No downstream reliance on incomplete lifecycle data

Success:
1. All lifecycle stages explicitly covered
2. Controls enforced at each stage
3. No lifecycle phase bypass possible
"""

import pytest
from src.protocols.runtime.compliance.lifecycle_coverage_engine import (
    LifecycleStage,
    LIFECYCLE_STAGES,
    StageControl,
    StageCoverageRecord,
    LifecycleCoverageReport,
    StageMissingError,
    StageInvalidError,
    StageTransitionError,
    generate_lifecycle_coverage_report,
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def valid_stage_inputs():
    """Valid inputs covering all lifecycle stages."""
    return {
        "design": {
            "controls": [
                {"control_id": "D1", "required": True, "implemented": True, "description": "Requirements review", "evidence_refs": ["doc-001"]},
                {"control_id": "D2", "required": True, "implemented": True, "description": "Architecture review", "evidence_refs": []},
                {"control_id": "D3", "required": False, "implemented": False, "description": "Risk assessment", "evidence_refs": []},
            ],
            "bypass_blocked": True,
        },
        "training": {
            "controls": [
                {"control_id": "T1", "required": True, "implemented": True, "description": "Data validation", "evidence_refs": ["data-001"]},
                {"control_id": "T2", "required": True, "implemented": True, "description": "Model validation", "evidence_refs": []},
            ],
            "bypass_blocked": True,
        },
        "testing": {
            "controls": [
                {"control_id": "TS1", "required": True, "implemented": True, "description": "Unit tests", "evidence_refs": []},
                {"control_id": "TS2", "required": True, "implemented": False, "description": "Integration tests", "evidence_refs": []},
            ],
            "bypass_blocked": True,
        },
        "deployment": {
            "controls": [
                {"control_id": "DP1", "required": True, "implemented": True, "description": "Pre-flight gate", "evidence_refs": []},
                {"control_id": "DP2", "required": True, "implemented": True, "description": "Rollback plan", "evidence_refs": []},
            ],
            "bypass_blocked": True,
        },
        "operation": {
            "controls": [
                {"control_id": "O1", "required": True, "implemented": True, "description": "Monitoring enabled", "evidence_refs": []},
                {"control_id": "O2", "required": False, "implemented": True, "description": "Alerting configured", "evidence_refs": []},
            ],
            "bypass_blocked": True,
        },
        "monitoring": {
            "controls": [
                {"control_id": "M1", "required": True, "implemented": True, "description": "Drift detection", "evidence_refs": []},
                {"control_id": "M2", "required": True, "implemented": True, "description": "Performance tracking", "evidence_refs": []},
            ],
            "bypass_blocked": True,
        },
        "decommission": {
            "controls": [
                {"control_id": "DC1", "required": True, "implemented": True, "description": "Data deletion", "evidence_refs": []},
                {"control_id": "DC2", "required": True, "implemented": False, "description": "Handoff documentation", "evidence_refs": []},
            ],
            "bypass_blocked": True,
        },
    }


@pytest.fixture
def window_dates():
    return ("2026-04-15T00:00:00Z", "2026-04-15T23:59:59Z")


# ---------------------------------------------------------------------------
# Test LifecycleStage enum (Success Criterion 1)
# ---------------------------------------------------------------------------


class TestLifecycleStageEnum:
    """Test LifecycleStage closed taxonomy."""

    def test_all_stages_defined(self):
        """All 7 lifecycle stages are explicitly modeled."""
        assert len(LifecycleStage) == 7

    def test_design_stage_exists(self):
        """DESIGN stage exists for early-stage governance."""
        assert LifecycleStage.DESIGN.value == "design"

    def test_deployment_stage_exists(self):
        """DEPLOYMENT stage exists."""
        assert LifecycleStage.DEPLOYMENT.value == "deployment"

    def test_monitoring_stage_exists(self):
        """MONITORING stage exists for ongoing governance."""
        assert LifecycleStage.MONITORING.value == "monitoring"

    def test_decommission_stage_exists(self):
        """DECOMMISSION stage exists for end-of-life governance."""
        assert LifecycleStage.DECOMMISSION.value == "decommission"

    def test_lifecycle_stages_frozenset(self):
        """LIFECYCLE_STAGES is a frozenset for immutability."""
        assert isinstance(LIFECYCLE_STAGES, frozenset)
        assert len(LIFECYCLE_STAGES) == 7

    def test_stage_values_are_strings(self):
        """All stage values are strings."""
        for stage in LifecycleStage:
            assert isinstance(stage.value, str)


# ---------------------------------------------------------------------------
# Test StageControl
# ---------------------------------------------------------------------------


class TestStageControl:
    """Test StageControl dataclass."""

    def test_creation(self):
        """Control can be created with all fields."""
        ctrl = StageControl(
            control_id="CTRL-001",
            stage=LifecycleStage.DESIGN,
            description="Requirements review",
            required=True,
            implemented=True,
            evidence_refs=("doc-001",),
        )
        assert ctrl.control_id == "CTRL-001"
        assert ctrl.stage == LifecycleStage.DESIGN
        assert ctrl.required is True

    def test_frozen(self):
        """Control is immutable."""
        ctrl = StageControl(
            control_id="CTRL-001",
            stage=LifecycleStage.DESIGN,
            description="Test",
            required=True,
            implemented=True,
            evidence_refs=(),
        )
        with pytest.raises(AttributeError):
            ctrl.implemented = False  # type: ignore

    def test_to_dict(self):
        """to_dict() produces plain dict."""
        ctrl = StageControl(
            control_id="CTRL-001",
            stage=LifecycleStage.DEPLOYMENT,
            description="Pre-flight gate",
            required=True,
            implemented=False,
            evidence_refs=("evidence-001", "evidence-002"),
        )
        d = ctrl.to_dict()
        assert d["control_id"] == "CTRL-001"
        assert d["stage"] == "deployment"
        assert d["required"] is True
        assert d["implemented"] is False
        assert d["evidence_refs"] == ["evidence-001", "evidence-002"]


# ---------------------------------------------------------------------------
# Test StageCoverageRecord
# ---------------------------------------------------------------------------


class TestStageCoverageRecord:
    """Test StageCoverageRecord dataclass."""

    def test_creation(self):
        """Record can be created with all fields."""
        record = StageCoverageRecord(
            stage=LifecycleStage.DESIGN,
            controls_total=5,
            controls_implemented=4,
            coverage_pct=80.0,
            required_controls_met=True,
            bypass_blocked=True,
            temporal_context="2026-04-15T00:00:00Z / 2026-04-15T23:59:59Z",
            evaluated_at="2026-04-15T12:00:00Z",
        )
        assert record.stage == LifecycleStage.DESIGN
        assert record.coverage_pct == 80.0
        assert record.bypass_blocked is True

    def test_frozen(self):
        """Record is immutable."""
        record = StageCoverageRecord(
            stage=LifecycleStage.TESTING,
            controls_total=3,
            controls_implemented=2,
            coverage_pct=66.67,
            required_controls_met=False,
            bypass_blocked=False,
            temporal_context="w",
            evaluated_at="e",
        )
        with pytest.raises(AttributeError):
            record.coverage_pct = 100.0  # type: ignore

    def test_to_dict(self):
        """to_dict() produces serializable dict."""
        record = StageCoverageRecord(
            stage=LifecycleStage.OPERATION,
            controls_total=2,
            controls_implemented=2,
            coverage_pct=100.0,
            required_controls_met=True,
            bypass_blocked=True,
            temporal_context="w",
            evaluated_at="e",
        )
        d = record.to_dict()
        assert d["stage"] == "operation"
        assert d["coverage_pct"] == 100.0
        assert d["bypass_blocked"] is True


# ---------------------------------------------------------------------------
# Test LifecycleCoverageReport
# ---------------------------------------------------------------------------


class TestLifecycleCoverageReport:
    """Test LifecycleCoverageReport dataclass."""

    def test_creation(self):
        """Report can be created."""
        report = LifecycleCoverageReport(
            report_id="test-123",
            stages=(),
            overall_coverage_pct=75.0,
            uncovered_stages=("design", "testing"),
            bypass_vulnerabilities=("deployment",),
            generated_at="2026-04-15T12:00:00Z",
            temporal_context="window",
        )
        assert report.report_id == "test-123"
        assert report.overall_coverage_pct == 75.0

    def test_stage_ids(self):
        """stage_ids() returns tuple of stage values."""
        rec1 = StageCoverageRecord(
            stage=LifecycleStage.DESIGN,
            controls_total=1,
            controls_implemented=1,
            coverage_pct=100.0,
            required_controls_met=True,
            bypass_blocked=True,
            temporal_context="w",
            evaluated_at="e",
        )
        rec2 = StageCoverageRecord(
            stage=LifecycleStage.DEPLOYMENT,
            controls_total=1,
            controls_implemented=0,
            coverage_pct=0.0,
            required_controls_met=False,
            bypass_blocked=False,
            temporal_context="w",
            evaluated_at="e",
        )
        report = LifecycleCoverageReport(
            report_id="test",
            stages=(rec1, rec2),
            overall_coverage_pct=50.0,
            uncovered_stages=("deployment",),
            bypass_vulnerabilities=("deployment",),
            generated_at="now",
            temporal_context="w",
        )
        assert report.stage_ids() == ("design", "deployment")

    def test_to_dict(self):
        """to_dict() produces serializable dict."""
        report = LifecycleCoverageReport(
            report_id="test",
            stages=(),
            overall_coverage_pct=0.0,
            uncovered_stages=(),
            bypass_vulnerabilities=(),
            generated_at="now",
            temporal_context="w",
        )
        d = report.to_dict()
        assert d["report_id"] == "test"
        assert isinstance(d["stages"], list)
        assert isinstance(d["uncovered_stages"], list)
        assert isinstance(d["bypass_vulnerabilities"], list)


# ---------------------------------------------------------------------------
# Test generate_lifecycle_coverage_report — Success paths
# ---------------------------------------------------------------------------


class TestGenerateCoverageReportSuccess:
    """Test successful report generation."""

    def test_all_stages_included(self, valid_stage_inputs, window_dates):
        """All 7 lifecycle stages are included in report."""
        report = generate_lifecycle_coverage_report(
            valid_stage_inputs, *window_dates
        )
        assert len(report.stages) == 7
        assert len(report.stage_ids()) == 7

    def test_coverage_computed_correctly(self, window_dates):
        """Coverage percentage is computed from controls."""
        inputs = {
            "design": {"controls": [
                {"control_id": "D1", "required": True, "implemented": True},
                {"control_id": "D2", "required": True, "implemented": True},
                {"control_id": "D3", "required": True, "implemented": True},
                {"control_id": "D4", "required": False, "implemented": False},
            ], "bypass_blocked": True},
            "training": {"controls": [
                {"control_id": "T1", "required": True, "implemented": True},
                {"control_id": "T2", "required": True, "implemented": True},
            ], "bypass_blocked": True},
            "testing": {"controls": [
                {"control_id": "TS1", "required": True, "implemented": True},
                {"control_id": "TS2", "required": True, "implemented": False},
            ], "bypass_blocked": True},
            "deployment": {"controls": [
                {"control_id": "DP1", "required": True, "implemented": True},
                {"control_id": "DP2", "required": True, "implemented": True},
            ], "bypass_blocked": True},
            "operation": {"controls": [
                {"control_id": "O1", "required": True, "implemented": True},
                {"control_id": "O2", "required": False, "implemented": True},
            ], "bypass_blocked": True},
            "monitoring": {"controls": [
                {"control_id": "M1", "required": True, "implemented": True},
                {"control_id": "M2", "required": True, "implemented": True},
            ], "bypass_blocked": True},
            "decommission": {"controls": [
                {"control_id": "DC1", "required": True, "implemented": True},
                {"control_id": "DC2", "required": True, "implemented": True},
            ], "bypass_blocked": True},
        }
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        design = next(d for d in report.stages if d.stage == LifecycleStage.DESIGN)
        assert design.coverage_pct == 75.0  # 3/4
        assert design.controls_total == 4
        assert design.controls_implemented == 3

    def test_covered_threshold_80_percent(self, window_dates):
        """covered when coverage_pct >= 80% (not in uncovered_stages)."""
        inputs = {s.value: {"controls": [
            {"control_id": f"{s.value.upper()}-{i}", "required": True, "implemented": True}
            for i in range(5)
        ], "bypass_blocked": True} for s in LifecycleStage}
        # Make design have exactly 80%
        inputs["design"]["controls"] = [
            {"control_id": "D1", "required": True, "implemented": True},
            {"control_id": "D2", "required": True, "implemented": True},
            {"control_id": "D3", "required": True, "implemented": True},
            {"control_id": "D4", "required": True, "implemented": True},
            {"control_id": "D5", "required": False, "implemented": False},
        ]
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        design = next(d for d in report.stages if d.stage == LifecycleStage.DESIGN)
        assert design.coverage_pct == 80.0
        assert "design" not in report.uncovered_stages

    def test_uncovered_below_80_percent(self, window_dates):
        """Stage in uncovered_stages when coverage_pct < 80%."""
        inputs = {s.value: {"controls": [
            {"control_id": f"{s.value.upper()}-{i}", "required": True, "implemented": True}
            for i in range(2)
        ], "bypass_blocked": True} for s in LifecycleStage}
        # Make testing have 0%
        inputs["testing"]["controls"] = []
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        assert "testing" in report.uncovered_stages

    def test_required_controls_not_met_uncovers(self, window_dates):
        """Stage uncovered when required_controls_met=False even with high coverage."""
        inputs = {s.value: {"controls": [
            {"control_id": f"{s.value.upper()}-{i}", "required": True, "implemented": True}
            for i in range(2)
        ], "bypass_blocked": True} for s in LifecycleStage}
        # Make deployment have 100% coverage but required control not met
        inputs["deployment"]["controls"] = [
            {"control_id": "DP1", "required": True, "implemented": False},
        ]
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        assert "deployment" in report.uncovered_stages
        deploy = next(d for d in report.stages if d.stage == LifecycleStage.DEPLOYMENT)
        assert deploy.required_controls_met is False

    def test_bypass_vulnerabilities_captured(self, valid_stage_inputs, window_dates):
        """Bypass vulnerabilities are captured."""
        # Make design have bypass_blocked=False
        valid_stage_inputs["design"]["bypass_blocked"] = False
        report = generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)
        assert "design" in report.bypass_vulnerabilities
        design = next(d for d in report.stages if d.stage == LifecycleStage.DESIGN)
        assert design.bypass_blocked is False

    def test_temporal_context_present(self, valid_stage_inputs, window_dates):
        """Temporal context present on every record."""
        report = generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)
        expected = f"{window_dates[0]} / {window_dates[1]}"
        assert report.temporal_context == expected
        for stage in report.stages:
            assert stage.temporal_context == expected


# ---------------------------------------------------------------------------
# Test determinism (Admissibility Criterion 5)
# ---------------------------------------------------------------------------


class TestDeterminism:
    """Test outputs are deterministic and reproducible."""

    def test_identical_inputs_identical_outputs(self, valid_stage_inputs, window_dates):
        """Identical inputs produce identical coverage percentages."""
        r1 = generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)
        r2 = generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)
        # report_id and generated_at differ, but coverage should match
        for i, s1 in enumerate(r1.stages):
            s2 = r2.stages[i]
            assert s1.coverage_pct == s2.coverage_pct
            assert s1.required_controls_met == s2.required_controls_met
            assert s1.bypass_blocked == s2.bypass_blocked

    def test_stages_sorted_deterministically(self, valid_stage_inputs, window_dates):
        """Stages are sorted by value for deterministic ordering."""
        report = generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)
        stage_ids = report.stage_ids()
        assert stage_ids == tuple(sorted(stage_ids))


# ---------------------------------------------------------------------------
# Test error paths (Admissibility Criteria 3, 4)
# ---------------------------------------------------------------------------


class TestErrorPaths:
    """Test missing/invalid data produces failure state."""

    def test_empty_inputs_raises(self, window_dates):
        """Empty stage_inputs raises ValueError."""
        with pytest.raises(ValueError, match="stage_inputs must be non-empty"):
            generate_lifecycle_coverage_report({}, *window_dates)

    def test_missing_stage_raises(self, valid_stage_inputs, window_dates):
        """Missing required stage raises StageMissingError."""
        del valid_stage_inputs["design"]
        with pytest.raises(StageMissingError, match="design"):
            generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)

    def test_missing_decommission_raises(self, valid_stage_inputs, window_dates):
        """Missing decommission stage raises StageMissingError."""
        del valid_stage_inputs["decommission"]
        with pytest.raises(StageMissingError, match="decommission"):
            generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)

    def test_controls_not_list_raises(self, window_dates):
        """controls must be a list."""
        inputs = {s.value: {"controls": "not_a_list", "bypass_blocked": True} for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="controls must be a list"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_control_missing_control_id_raises(self, window_dates):
        """Control missing 'control_id' field raises."""
        inputs = {s.value: {"controls": [{}], "bypass_blocked": True} for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="'control_id'"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_control_missing_required_raises(self, window_dates):
        """Control missing 'required' field raises."""
        inputs = {s.value: {"controls": [{"control_id": "X", "implemented": True}], "bypass_blocked": True} for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="'required'"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_control_missing_implemented_raises(self, window_dates):
        """Control missing 'implemented' field raises."""
        inputs = {s.value: {"controls": [{"control_id": "X", "required": True}], "bypass_blocked": True} for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="'implemented'"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_required_not_bool_raises(self, window_dates):
        """Control 'required' must be boolean."""
        inputs = {s.value: {"controls": [{"control_id": "X", "required": "yes", "implemented": True}], "bypass_blocked": True} for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="must be bool"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_implemented_not_bool_raises(self, window_dates):
        """Control 'implemented' must be boolean."""
        inputs = {s.value: {"controls": [{"control_id": "X", "required": True, "implemented": "yes"}], "bypass_blocked": True} for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="must be bool"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_bypass_blocked_missing_raises(self, window_dates):
        """bypass_blocked field is required."""
        inputs = {s.value: {"controls": [], "bypass_blocked": True} for s in LifecycleStage}
        del inputs["design"]["bypass_blocked"]
        with pytest.raises(StageInvalidError, match="bypass_blocked"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_bypass_blocked_not_bool_raises(self, window_dates):
        """bypass_blocked must be boolean."""
        inputs = {s.value: {"controls": [], "bypass_blocked": "yes"} for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="bypass_blocked must be a bool"):
            generate_lifecycle_coverage_report(inputs, *window_dates)

    def test_stage_data_not_dict_raises(self, window_dates):
        """Stage data must be a dict."""
        inputs = {s.value: "not_a_dict" for s in LifecycleStage}
        with pytest.raises(StageInvalidError, match="must be a dict"):
            generate_lifecycle_coverage_report(inputs, *window_dates)


# ---------------------------------------------------------------------------
# Test overall coverage computation
# ---------------------------------------------------------------------------


class TestOverallCoverage:
    """Test overall_coverage_pct computation."""

    def test_all_100_percent_overall(self, window_dates):
        """All stages at 100% produces 100% overall."""
        inputs = {s.value: {"controls": [{"control_id": "X", "required": True, "implemented": True}], "bypass_blocked": True} for s in LifecycleStage}
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        assert report.overall_coverage_pct == 100.0
        assert len(report.uncovered_stages) == 0
        assert len(report.bypass_vulnerabilities) == 0

    def test_mixed_coverage_overall(self, window_dates):
        """Mixed coverage produces correct average."""
        # 4 stages at 100%, 3 stages at 0%
        inputs = {}
        for i, s in enumerate(LifecycleStage):
            if i < 4:
                inputs[s.value] = {"controls": [{"control_id": "X", "required": True, "implemented": True}], "bypass_blocked": True}
            else:
                inputs[s.value] = {"controls": [], "bypass_blocked": True}
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        assert report.overall_coverage_pct == pytest.approx(57.14, rel=0.1)
        assert len(report.uncovered_stages) == 3


# ---------------------------------------------------------------------------
# Test bypass prevention (Success Criterion 3)
# ---------------------------------------------------------------------------


class TestBypassPrevention:
    """Test bypass prevention enforcement."""

    def test_all_bypass_blocked(self, window_dates):
        """All stages with bypass_blocked=True produces empty bypass_vulnerabilities."""
        inputs = {s.value: {"controls": [{"control_id": "X", "required": True, "implemented": True}], "bypass_blocked": True} for s in LifecycleStage}
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        assert len(report.bypass_vulnerabilities) == 0

    def test_some_bypass_not_blocked(self, window_dates):
        """Stages with bypass_blocked=False appear in bypass_vulnerabilities."""
        inputs = {s.value: {"controls": [{"control_id": "X", "required": True, "implemented": True}], "bypass_blocked": True} for s in LifecycleStage}
        inputs["design"]["bypass_blocked"] = False
        inputs["deployment"]["bypass_blocked"] = False
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        assert "design" in report.bypass_vulnerabilities
        assert "deployment" in report.bypass_vulnerabilities

    def test_bypass_vulnerability_has_no_bypass_record(self, window_dates):
        """Stage with bypass vulnerability still produces valid record."""
        inputs = {s.value: {"controls": [{"control_id": "X", "required": True, "implemented": True}], "bypass_blocked": True} for s in LifecycleStage}
        inputs["testing"]["bypass_blocked"] = False
        report = generate_lifecycle_coverage_report(inputs, *window_dates)
        testing = next(d for d in report.stages if d.stage == LifecycleStage.TESTING)
        assert testing.bypass_blocked is False
        assert "testing" in report.bypass_vulnerabilities


# ---------------------------------------------------------------------------
# Test integration (full workflow)
# ---------------------------------------------------------------------------


class TestIntegration:
    """Full workflow integration tests."""

    def test_full_workflow(self, valid_stage_inputs, window_dates):
        """Complete workflow from inputs to report."""
        report = generate_lifecycle_coverage_report(valid_stage_inputs, *window_dates)

        # Verify report structure
        assert report.report_id is not None
        assert len(report.stages) == 7
        assert isinstance(report.overall_coverage_pct, float)
        assert isinstance(report.uncovered_stages, tuple)
        assert isinstance(report.bypass_vulnerabilities, tuple)

        # Verify all stages present
        for stage in LifecycleStage:
            stage_record = next(
                (d for d in report.stages if d.stage == stage), None
            )
            assert stage_record is not None, f"{stage.value} missing from report"

        # Verify early-stage governance (design) included
        assert "design" in report.stage_ids()

        # Verify deployment stage included (not deployment-only)
        assert "deployment" in report.stage_ids()

        # Verify monitoring stage included
        assert "monitoring" in report.stage_ids()

        # Verify decommission stage included (full lifecycle)
        assert "decommission" in report.stage_ids()
