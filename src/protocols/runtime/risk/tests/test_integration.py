"""Integration test — full risk measurement pipeline (MOCK-BR-004).

Tests wiring correctness: do ResidualRiskCalculator, DriftDetector,
RiskSnapshotStore, and DashboardPipeline connect properly when assembled
with minimal mocks for their dependencies?

REQ IDs: 001, 002, 003, 004, 005, 006, 007, 008, 009, 010, 013, 014, 015, 022
"""
from __future__ import annotations

from typing import Any

from src.protocols.runtime.compliance.control_inventory import (
    ControlEntry,
    ControlStatus,
)
from src.protocols.runtime.compliance.evidence_manifest.manifest import (
    EvidenceManifest,
    RequirementEvidence,
)
from src.protocols.runtime.dashboard_api.pipeline import DashboardPipeline
from src.protocols.runtime.risk import (
    DriftDetector,
    ResidualRiskCalculator,
    RiskLevel,
    RiskScore,
    RiskSnapshotStore,
)


# ---------------------------------------------------------------------------
# Mock classes
# ---------------------------------------------------------------------------


class MockControlInventoryStore:
    """In-memory store pre-loaded with test ControlEntry objects.

    Matches the ``get(control_id)`` / ``list_all()`` / ``list_by_framework()``
    interface that ResidualRiskCalculator and CoverageMapper expect.
    """

    def __init__(self) -> None:
        self._records: dict[str, ControlEntry] = {}

    def add_control(self, entry: ControlEntry) -> None:
        self._records[entry.control_id] = entry

    def get(self, control_id: str) -> ControlEntry | None:
        return self._records.get(control_id)

    def list_all(self) -> list[ControlEntry]:
        return sorted(self._records.values(), key=lambda e: e.control_id)

    def list_by_framework(self, framework_id: str) -> list[ControlEntry]:
        return [
            e for e in self._records.values() if framework_id in e.framework_refs
        ]


class MockComplianceMonitor:
    """Stand-in returning empty violations / scores."""

    def get_violations(self) -> list:
        return []

    def get_all_scores(self) -> list:
        return []


class MockManifestEngine:
    """Stand-in returning a single satisfied requirement per framework."""

    def generate(self, framework_id: str) -> EvidenceManifest:
        return EvidenceManifest(
            framework_id=framework_id,
            generated_at="2026-05-05T00:00:00Z",
            requirements=[
                RequirementEvidence(
                    req_id="REQ-1",
                    title="Test Req",
                    status="satisfied",
                    artifacts=[],
                )
            ],
        )

    def supported_frameworks(self) -> list[str]:
        return ["SOC2_TSC", "HIPAA"]


class MockCoverageMapper:
    """Stand-in returning empty coverage / gaps."""

    def map_coverage(self) -> dict[str, Any]:
        return {}

    def get_gap_analysis(self) -> list[dict[str, Any]]:
        return []


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestRiskPipelineIntegration:
    """End-to-end wiring test for the risk measurement pipeline."""

    def setup_method(self) -> None:
        """Create mock dependencies and real risk components."""

        # --- In-memory snapshot store (REAL) ---
        self.snapshot_store = RiskSnapshotStore(db_path=":memory:")

        # --- Mock ControlInventoryStore with sample controls ---
        self.mock_store = MockControlInventoryStore()
        self.mock_store.add_control(ControlEntry(
            control_id="CTRL-001",
            name="Access Control",
            framework_refs=["SOC2_TSC", "HIPAA"],
            last_updated="2026-05-05T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            gap_score=0.2,
        ))
        self.mock_store.add_control(ControlEntry(
            control_id="CTRL-002",
            name="Audit Logging",
            framework_refs=["SOC2_TSC"],
            last_updated="2026-05-05T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            gap_score=0.0,
        ))

        # --- Mock dependencies ---
        self.mock_monitor = MockComplianceMonitor()
        self.mock_manifest = MockManifestEngine()

        # --- REAL ResidualRiskCalculator (wired to mocks) ---
        self.calculator = ResidualRiskCalculator(
            store=self.mock_store,
            compliance_monitor=self.mock_monitor,
            manifest_engine=self.mock_manifest,
        )

        # --- REAL DriftDetector (wired to REAL snapshot store) ---
        self.drift_detector = DriftDetector(
            snapshot_store=self.snapshot_store,
        )

        # --- REAL DashboardPipeline (wired to everything above) ---
        self.pipeline = DashboardPipeline(
            store=self.mock_store,
            mapper=MockCoverageMapper(),
            manifest_engine=self.mock_manifest,
            risk_calculator=self.calculator,
            drift_detector=self.drift_detector,
        )

    # ------------------------------------------------------------------
    # Test: single compute
    # ------------------------------------------------------------------

    def test_compute_returns_risk_score(self) -> None:
        """Verify calculator.compute() returns a well-formed RiskScore."""
        score = self.calculator.compute("CTRL-001", "SOC2_TSC")
        assert score.control_id == "CTRL-001"
        assert score.framework_id == "SOC2_TSC"
        assert 0.0 <= score.composite_risk <= 1.0
        assert isinstance(score.risk_level, RiskLevel)
        assert score.shadow_mode is False
        assert score.explanation != ""

    # ------------------------------------------------------------------
    # Test: compute_all with multiple controls and frameworks
    # ------------------------------------------------------------------

    def test_compute_all_returns_all_scores(self) -> None:
        """Verify compute_all() covers all control-framework pairs.

        CTRL-001 has refs [SOC2_TSC, HIPAA] -> 2 scores
        CTRL-002 has refs [SOC2_TSC]         -> 1 score
        Total                                -> 3 scores
        """
        scores = self.calculator.compute_all()
        assert len(scores) == 3
        fw_pairs = {(s.control_id, s.framework_id) for s in scores}
        assert ("CTRL-001", "SOC2_TSC") in fw_pairs
        assert ("CTRL-001", "HIPAA") in fw_pairs
        assert ("CTRL-002", "SOC2_TSC") in fw_pairs

    # ------------------------------------------------------------------
    # Test: snapshot persistence
    # ------------------------------------------------------------------

    def test_snapshot_persistence(self) -> None:
        """Verify scores are persisted and retrievable via RiskSnapshotStore."""
        scores = self.calculator.compute_all()
        snapshot_id = self.snapshot_store.save_snapshot(
            [s.to_dict() for s in scores]
        )
        assert snapshot_id is not None

        latest = self.snapshot_store.get_latest()
        assert latest is not None
        assert len(latest) == len(scores)

    # ------------------------------------------------------------------
    # Test: drift detection
    # ------------------------------------------------------------------

    def test_drift_detection(self) -> None:
        """Verify DriftDetector catches effectiveness decay across snapshots."""
        # First snapshot — baseline (gap_score=0.2, effectiveness=0.8)
        scores1 = self.calculator.compute_all()
        self.snapshot_store.save_snapshot([s.to_dict() for s in scores1])

        # Simulate drift: increase CTRL-001 gap_score to 0.8
        self.mock_store._records["CTRL-001"] = ControlEntry(
            control_id="CTRL-001",
            name="Access Control",
            framework_refs=["SOC2_TSC", "HIPAA"],
            last_updated="2026-05-05T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            gap_score=0.8,
        )

        # Second snapshot (gap_score=0.8 -> effectiveness=0.2)
        scores2 = self.calculator.compute_all()
        self.snapshot_store.save_snapshot([s.to_dict() for s in scores2])

        # Detect drift
        alerts = self.drift_detector.detect()
        assert len(alerts) > 0

        # At least one alert should be EFFECTIVENESS_DECAY for CTRL-001
        eff_alerts = [
            a for a in alerts
            if a.control_id == "CTRL-001"
            and a.drift_type.name == "EFFECTIVENESS_DECAY"
        ]
        assert len(eff_alerts) > 0

    # ------------------------------------------------------------------
    # Test: dashboard pipeline risk overview
    # ------------------------------------------------------------------

    def test_dashboard_pipeline_integration(self) -> None:
        """Verify DashboardPipeline.get_risk_overview() aggregates correctly."""
        scores = self.calculator.compute_all()
        self.snapshot_store.save_snapshot([s.to_dict() for s in scores])

        overview = self.pipeline.get_risk_overview()
        assert "frameworks" in overview
        assert "total_scores" in overview
        assert overview["total_scores"] == len(scores)
        # Should contain SOC2_TSC and HIPAA frameworks
        assert "SOC2_TSC" in overview["frameworks"]
        assert "HIPAA" in overview["frameworks"]

    # ------------------------------------------------------------------
    # Test: drift alerts via pipeline
    # ------------------------------------------------------------------

    def test_drift_alerts_via_pipeline(self) -> None:
        """Verify DashboardPipeline.get_drift_alerts() returns alerts."""
        scores1 = self.calculator.compute_all()
        self.snapshot_store.save_snapshot([s.to_dict() for s in scores1])

        # Modify CTRL-001 to trigger drift
        self.mock_store._records["CTRL-001"] = ControlEntry(
            control_id="CTRL-001",
            name="Access Control",
            framework_refs=["SOC2_TSC", "HIPAA"],
            last_updated="2026-05-05T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            gap_score=0.8,
        )

        scores2 = self.calculator.compute_all()
        self.snapshot_store.save_snapshot([s.to_dict() for s in scores2])

        alerts = self.pipeline.get_drift_alerts()
        assert len(alerts) > 0
        # Each alert should be a dict with expected keys
        for alert in alerts:
            assert "alert_id" in alert
            assert "control_id" in alert
            assert "drift_type" in alert
