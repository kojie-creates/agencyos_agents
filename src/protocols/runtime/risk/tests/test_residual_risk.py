"""
Tests for ResidualRiskCalculator — composite risk scoring.

REQ IDs: 001, 002, 003, 004, 022
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import pytest

from src.protocols.runtime.risk import RiskLevel, RiskScore
from src.protocols.runtime.risk.residual_risk import ResidualRiskCalculator


# ---------------------------------------------------------------------------
# Mock compliance data objects (minimal stubs matching real interfaces)
# ---------------------------------------------------------------------------

@dataclass
class MockControlEntry:
    control_id: str
    name: str = ""
    framework_refs: list[str] | None = None
    gap_score: float | None = None
    excluded: bool = False
    exclusion_rationale: str = ""
    status: str = "active"
    last_updated: str = ""
    version: str = "1.0.0"
    framework_mappings: list[dict] | None = None


@dataclass
class MockViolation:
    violation_id: str = "v-001"
    org_id: str = "org-1"
    procedure_id: str = "CTRL-001"
    violation_kind: str = "step_skip"
    detected_step_id: str = ""
    expected_step_id: str = ""
    actor_id: str = ""
    reason: str = ""
    emitted_at: str = ""
    procedure_version: str = ""


@dataclass
class MockRequirementEvidence:
    req_id: str
    title: str
    status: str
    artifacts: list = field(default_factory=list)


@dataclass
class MockEvidenceManifest:
    framework_id: str
    generated_at: str
    requirements: list[MockRequirementEvidence]


@dataclass
class MockComplianceScore:
    org_id: str = "org-1"
    procedure_id: str = "proc-1"
    score: float = 1.0
    level: str = "full"
    completed_steps: int = 5
    total_steps: int = 5
    violation_count: int = 0
    last_updated_at: str = ""
    history: list | None = None


# ---------------------------------------------------------------------------
# Mock stores
# ---------------------------------------------------------------------------

class MockControlInventoryStore:
    """Stand-in for ControlInventoryStore with configurable control entries."""

    def __init__(self, entries: list[MockControlEntry] | None = None) -> None:
        self._entries = {e.control_id: e for e in (entries or [])}

    def get(self, control_id: str) -> MockControlEntry | None:
        return self._entries.get(control_id)

    def list_all(self) -> list[MockControlEntry]:
        return list(self._entries.values())


class MockComplianceMonitor:
    """Stand-in for ComplianceMonitor with configurable violations and scores."""

    def __init__(
        self,
        violations: list[MockViolation] | None = None,
        scores: list[MockComplianceScore] | None = None,
    ) -> None:
        self._violations = violations or []
        self._scores = scores or []

    def get_violations(self) -> list[MockViolation]:
        return self._violations

    def get_all_scores(self) -> list[MockComplianceScore]:
        return self._scores


class MockManifestEngine:
    """Stand-in for ManifestEngine with configurable manifests."""

    def __init__(
        self,
        manifests: dict[str, MockEvidenceManifest] | None = None,
    ) -> None:
        self._manifests = manifests or {}

    def generate(self, framework_id: str) -> MockEvidenceManifest:
        if framework_id not in self._manifests:
            raise ValueError(f"Unknown framework '{framework_id}'")
        return self._manifests[framework_id]


class MockShadowRegistry:
    """Stand-in for ShadowControlRegistry."""

    def __init__(self, modes: dict[str, str] | None = None) -> None:
        self._modes = modes or {}

    def get_mode(self, control_id: str) -> str:
        return self._modes.get(control_id, "enforced")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def no_violations_monitor() -> MockComplianceMonitor:
    return MockComplianceMonitor(violations=[])


@pytest.fixture
def simple_control() -> MockControlEntry:
    return MockControlEntry(
        control_id="CTRL-001",
        name="Access Control",
        framework_refs=["SOC2_TSC"],
        gap_score=0.2,
    )


@pytest.fixture
def full_coverage_manifest() -> MockEvidenceManifest:
    return MockEvidenceManifest(
        framework_id="SOC2_TSC",
        generated_at=datetime.now(timezone.utc).isoformat(),
        requirements=[
            MockRequirementEvidence(req_id="CC1.1", title="Control Environment", status="satisfied"),
            MockRequirementEvidence(req_id="CC6.1", title="Logical Access", status="satisfied"),
        ],
    )


@pytest.fixture
def poor_coverage_manifest() -> MockEvidenceManifest:
    return MockEvidenceManifest(
        framework_id="SOC2_TSC",
        generated_at=datetime.now(timezone.utc).isoformat(),
        requirements=[
            MockRequirementEvidence(req_id="CC1.1", title="Control Environment", status="missing"),
            MockRequirementEvidence(req_id="CC6.1", title="Logical Access", status="missing"),
        ],
    )


@pytest.fixture
def calculator(
    simple_control: MockControlEntry,
    no_violations_monitor: MockComplianceMonitor,
    full_coverage_manifest: MockEvidenceManifest,
) -> ResidualRiskCalculator:
    store = MockControlInventoryStore(entries=[simple_control])
    engine = MockManifestEngine(manifests={"SOC2_TSC": full_coverage_manifest})
    return ResidualRiskCalculator(
        store=store,
        compliance_monitor=no_violations_monitor,
        manifest_engine=engine,
    )


# ---------------------------------------------------------------------------
# REQ-0004-001: Composite risk from gap_score, compliance results, violations,
#               and attestation freshness
# ---------------------------------------------------------------------------

class TestCompositeRisk:
    """REQ-0004-001: ResidualRiskCalculator computes composite risk."""

    def test_returns_riskscore(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert isinstance(score, RiskScore)
        assert score.control_id == "CTRL-001"
        assert score.framework_id == "SOC2_TSC"

    def test_effectiveness_inverted_from_gap(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        # gap_score=0.2 -> effectiveness=0.8
        assert score.effectiveness_score == pytest.approx(0.8, abs=1e-4)

    def test_composite_in_range(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert 0.0 <= score.composite_risk <= 1.0

    def test_high_gap_raises_composite(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-BAD", gap_score=0.9),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="missing")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-BAD", "SOC2_TSC")
        assert score.composite_risk > 0.5

    def test_low_gap_low_composite(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-GOOD", gap_score=0.1),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-GOOD", "SOC2_TSC")
        assert score.composite_risk < 0.5

    def test_violations_increase_composite(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-V", gap_score=0.0),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[
                MockViolation(procedure_id="CTRL-V"),
                MockViolation(procedure_id="CTRL-V"),
            ]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-V", "SOC2_TSC")
        assert score.composite_risk > 0.0
        assert score.violation_severity == pytest.approx(0.5, abs=1e-4)


# ---------------------------------------------------------------------------
# REQ-0004-002: Explainable attribution trace
# ---------------------------------------------------------------------------

class TestExplainableAttribution:
    """REQ-0004-002: RiskScore includes explainable attribution trace."""

    def test_explanation_is_present(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert len(score.explanation) > 0

    def test_explanation_contains_terms(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert "effectiveness" in score.explanation
        assert "composite" in score.explanation

    def test_to_dict_contains_explanation(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        d = score.to_dict()
        assert "explanation" in d
        assert len(d["explanation"]) > 0

    def test_to_dict_json_serialisable(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        d = score.to_dict()
        # Must not raise
        json.dumps(d)


# ---------------------------------------------------------------------------
# REQ-0004-003: Shadow mode flag
# ---------------------------------------------------------------------------

class TestShadowMode:
    """REQ-0004-003: RiskScore flags shadow_mode=True when in shadow mode."""

    def test_shadow_mode_false_by_default(self, calculator: ResidualRiskCalculator) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert score.shadow_mode is False

    def test_shadow_mode_true_with_shadow_registry(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-S", gap_score=0.5),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
            shadow_registry=MockShadowRegistry(modes={"CTRL-S": "shadow"}),
        )
        score = calc.compute("CTRL-S", "SOC2_TSC")
        assert score.shadow_mode is True

    def test_shadow_mode_candidate_also_true(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-C", gap_score=0.5),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
            shadow_registry=MockShadowRegistry(modes={"CTRL-C": "candidate"}),
        )
        score = calc.compute("CTRL-C", "SOC2_TSC")
        assert score.shadow_mode is True

    def test_explanation_includes_shadow_flag(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-S2", gap_score=0.3),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
            shadow_registry=MockShadowRegistry(modes={"CTRL-S2": "shadow"}),
        )
        score = calc.compute("CTRL-S2", "SOC2_TSC")
        assert "shadow_mode=True" in score.explanation


# ---------------------------------------------------------------------------
# REQ-0004-004: RiskLevel threshold mapping
# ---------------------------------------------------------------------------

class TestRiskLevelThresholds:
    """REQ-0004-004: RiskLevel thresholds map correctly."""

    def test_low_threshold(self) -> None:
        assert RiskLevel.from_composite(0.0) == RiskLevel.LOW
        assert RiskLevel.from_composite(0.24) == RiskLevel.LOW

    def test_medium_threshold(self) -> None:
        assert RiskLevel.from_composite(0.25) == RiskLevel.MEDIUM
        assert RiskLevel.from_composite(0.49) == RiskLevel.MEDIUM

    def test_high_threshold(self) -> None:
        assert RiskLevel.from_composite(0.50) == RiskLevel.HIGH
        assert RiskLevel.from_composite(0.74) == RiskLevel.HIGH

    def test_critical_threshold(self) -> None:
        assert RiskLevel.from_composite(0.75) == RiskLevel.CRITICAL
        assert RiskLevel.from_composite(1.0) == RiskLevel.CRITICAL

    def test_boundary_transition(self) -> None:
        assert RiskLevel.from_composite(0.249) == RiskLevel.LOW
        assert RiskLevel.from_composite(0.250) == RiskLevel.MEDIUM
        assert RiskLevel.from_composite(0.499) == RiskLevel.MEDIUM
        assert RiskLevel.from_composite(0.500) == RiskLevel.HIGH
        assert RiskLevel.from_composite(0.749) == RiskLevel.HIGH
        assert RiskLevel.from_composite(0.750) == RiskLevel.CRITICAL


# ---------------------------------------------------------------------------
# REQ-0004-022: Witness tetrad compatible — each dimension independently
#               traceable to an underlying compliance evaluation
# ---------------------------------------------------------------------------

class TestWitnessTetradCompatibility:
    """REQ-0004-022: Scores are Witness tetrad compatible."""

    def test_explanation_traces_effectiveness_source(
        self, calculator: ResidualRiskCalculator
    ) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert "gap_score" in score.explanation

    def test_explanation_traces_violation_source(
        self, calculator: ResidualRiskCalculator
    ) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert "violation" in score.explanation.lower()

    def test_to_dict_preserves_all_dimensions(
        self, calculator: ResidualRiskCalculator
    ) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        d = score.to_dict()
        assert "effectiveness_score" in d
        assert "coverage_gap_risk" in d
        assert "violation_severity" in d
        assert "attestation_freshness" in d
        assert "composite_risk" in d
        assert "risk_level" in d

    def test_riskscore_carries_control_and_framework(
        self, calculator: ResidualRiskCalculator
    ) -> None:
        score = calculator.compute("CTRL-001", "SOC2_TSC")
        assert score.control_id == "CTRL-001"
        assert score.framework_id == "SOC2_TSC"


# ---------------------------------------------------------------------------
# compute_all / compute_by_framework
# ---------------------------------------------------------------------------

class TestComputeAll:
    """ResidualRiskCalculator.compute_all() and compute_by_framework()."""

    def test_compute_all_multiple_controls(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-A", gap_score=0.1, framework_refs=["SOC2_TSC"]),
            MockControlEntry(control_id="CTRL-B", gap_score=0.9, framework_refs=["SOC2_TSC"]),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        scores = calc.compute_all()
        assert len(scores) == 2
        assert {s.control_id for s in scores} == {"CTRL-A", "CTRL-B"}

    def test_compute_by_framework_filters(self) -> None:
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-A", gap_score=0.1, framework_refs=["SOC2_TSC"]),
            MockControlEntry(control_id="CTRL-B", gap_score=0.5, framework_refs=["HIPAA"]),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        scores = calc.compute_by_framework("SOC2_TSC")
        assert len(scores) == 1
        assert scores[0].control_id == "CTRL-A"

    def test_control_not_found(self, calculator: ResidualRiskCalculator) -> None:
        with pytest.raises(ValueError):
            calculator.compute("CTRL-NONEXISTENT", "SOC2_TSC")


# ---------------------------------------------------------------------------
# Coverage: edge cases and exception handlers
# ---------------------------------------------------------------------------

class TestCoverageEdgeCases:
    """Cover edge cases to reach 100%."""

    def test_bypass_violation(self) -> None:
        """Bypass kind returns severity 1.0 (line 269)."""
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-BP", gap_score=0.0),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[
                MockViolation(procedure_id="CTRL-BP", violation_kind="bypass"),
            ]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-BP", "SOC2_TSC")
        assert score.composite_risk > 0.0
        assert score.violation_severity == pytest.approx(1.0, abs=1e-4)

    def test_single_violation(self) -> None:
        """Exactly 1 violation (line 273)."""
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-1V", gap_score=0.0),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[
                MockViolation(procedure_id="CTRL-1V"),
            ]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-1V", "SOC2_TSC")
        assert score.composite_risk > 0.0
        assert score.violation_severity == pytest.approx(0.3, abs=1e-4)

    def test_five_violations(self) -> None:
        """5+ violations returns 1.0 severity (lines 276-278)."""
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-5V", gap_score=0.0),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[
                MockViolation(procedure_id="CTRL-5V", violation_id=f"v-{i}") for i in range(5)
            ]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-5V", "SOC2_TSC")
        assert score.composite_risk > 0.0
        assert score.violation_severity == pytest.approx(1.0, abs=1e-4)

    def test_empty_requirements(self) -> None:
        """No requirements -> freshness returns 0.5 (line 290)."""
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-ER", gap_score=0.5),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[],  # empty
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-ER", "SOC2_TSC")
        assert 0.0 <= score.composite_risk <= 1.0

    def test_stale_requirements(self) -> None:
        """Stale requirements reduce freshness (line 297)."""
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-ST", gap_score=0.0),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[
                MockRequirementEvidence(req_id="CC1.1", title="A", status="stale"),
                MockRequirementEvidence(req_id="CC6.1", title="B", status="satisfied"),
            ],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-ST", "SOC2_TSC")
        assert 0.0 <= score.composite_risk <= 1.0

    def test_compute_all_skips_failing_controls(self) -> None:
        """compute_all handles controls that fail to compute (lines 196-197)."""
        # Use a store where list_all() works but get() returns None for one control
        class PartialStore(MockControlInventoryStore):
            def get(self, control_id: str) -> MockControlEntry | None:
                if control_id == "CTRL-BAD":
                    return None  # This will cause ValueError in compute()
                return self._entries.get(control_id)

        store = PartialStore(entries=[
            MockControlEntry(control_id="CTRL-OK", gap_score=0.1, framework_refs=["SOC2_TSC"]),
            MockControlEntry(control_id="CTRL-BAD", gap_score=0.5, framework_refs=["SOC2_TSC"]),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        # Should not raise; the bad control is skipped
        scores = calc.compute_all()
        assert len(scores) >= 1
        assert all(s.control_id == "CTRL-OK" for s in scores)

    def test_compute_by_framework_skips_failing(self) -> None:
        """compute_by_framework handles controls that fail (lines 220-221)."""
        # Use a store where get() returns None for one control
        class PartialStore(MockControlInventoryStore):
            def get(self, control_id: str) -> MockControlEntry | None:
                if control_id == "CTRL-BAD":
                    return None
                return self._entries.get(control_id)

        store = PartialStore(entries=[
            MockControlEntry(control_id="CTRL-OK", gap_score=0.1, framework_refs=["SOC2_TSC"]),
            MockControlEntry(control_id="CTRL-BAD", gap_score=0.5, framework_refs=["SOC2_TSC"]),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        scores = calc.compute_by_framework("SOC2_TSC")
        assert len(scores) >= 1
        assert all(s.control_id == "CTRL-OK" for s in scores)

    def test_three_violations_returns_0_8_severity(self) -> None:
        """3-4 violations -> severity 0.8 (line 278)."""
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-3V", gap_score=0.0),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[
                MockViolation(procedure_id="CTRL-3V", violation_id=f"v-{i}") for i in range(3)
            ]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-3V", "SOC2_TSC")
        assert score.composite_risk > 0.0
        assert score.violation_severity == pytest.approx(0.8, abs=1e-4)

    def test_unknown_framework_propagates_valueerror(self) -> None:
        """Unknown framework propagates ValueError (line 294)."""
        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-UF", gap_score=0.0),
        ])
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={}),
        )
        with pytest.raises(ValueError):
            calc.compute("CTRL-UF", "UNKNOWN_FW")

    def test_manifest_engine_generic_error(self) -> None:
        """Generic error in manifest generation returns 0.5 (lines 295-296)."""
        class BrokenManifestEngine:
            def generate(self, framework_id: str):
                raise RuntimeError("unexpected error")

        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-BME", gap_score=0.0),
        ])
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=BrokenManifestEngine(),
        )
        # Should not raise; caught by exception handler
        score = calc.compute("CTRL-BME", "SOC2_TSC")
        assert 0.0 <= score.composite_risk <= 1.0

    def test_coverage_gap_no_match_returns_zero(self) -> None:
        """Gap analysis with no matching framework returns 0.0 (line 247)."""
        class MockMapper:
            def get_gap_analysis(self):
                return [
                    {"framework_id": "OTHER_FW", "total_requirements": 5, "requirement_ids": ["R1"]},
                ]

        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-NM", gap_score=0.5),
        ])
        store._mapper = MockMapper()
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-NM", "SOC2_TSC")
        # No gap matches SOC2_TSC -> coverage_gap_risk = 0.0
        assert score.coverage_gap_risk == 0.0

    def test_coverage_gap_real_mapper(self) -> None:
        """Coverage gap loop with matching framework_id (lines 241-247)."""
        class MockMapper:
            def get_gap_analysis(self):
                return [
                    {"framework_id": "SOC2_TSC", "total_requirements": 10, "requirement_ids": ["CC1.1", "CC6.1"]},
                ]

        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-CG", gap_score=0.5),
        ])
        store._mapper = MockMapper()  # CoverageMapper-like interface
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
        )
        score = calc.compute("CTRL-CG", "SOC2_TSC")
        # Should have non-zero coverage_gap_risk (2/10 = 0.2)
        assert score.coverage_gap_risk > 0.0
        assert score.coverage_gap_risk == pytest.approx(0.2, abs=0.01)

    def test_shadow_registry_get_mode_raises(self) -> None:
        """Exception in shadow_registry.get_mode is caught (lines 321-322)."""
        class BrokenShadowRegistry:
            def get_mode(self, control_id: str):
                raise RuntimeError("broken")

        store = MockControlInventoryStore(entries=[
            MockControlEntry(control_id="CTRL-BSR", gap_score=0.0),
        ])
        manifest = MockEvidenceManifest(
            framework_id="SOC2_TSC",
            generated_at=datetime.now(timezone.utc).isoformat(),
            requirements=[MockRequirementEvidence(req_id="CC1.1", title="X", status="satisfied")],
        )
        calc = ResidualRiskCalculator(
            store=store,
            compliance_monitor=MockComplianceMonitor(violations=[]),
            manifest_engine=MockManifestEngine(manifests={"SOC2_TSC": manifest}),
            shadow_registry=BrokenShadowRegistry(),
        )
        # Should not raise
        score = calc.compute("CTRL-BSR", "SOC2_TSC")
        assert score.shadow_mode is False
