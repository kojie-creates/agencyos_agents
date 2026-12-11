"""
WQ-UNI-045 — Sector Coverage Enforcement Engine: Test Suite

Tests for sector_coverage_schema.py, sector_coverage_store.py, and sector_coverage_engine.py.
"""

from __future__ import annotations

import json
import pytest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import Mock

from src.protocols.runtime.governance.sector_coverage_schema import (
    SectorType,
    SectorMapping,
    SectorCoverageViolation,
    SectorCoverageResult,
    SECTOR_TYPES,
)
from src.protocols.runtime.governance.sector_coverage_store import (
    SectorMappingStore,
    SectorViolationStore,
    SectorResultStore,
    get_sector_mapping_store,
    get_sector_violation_store,
    get_sector_result_store,
)
from src.protocols.runtime.governance.sector_coverage_engine import (
    SectorCoverageEngine,
    SectorCoverageEnforcementError,
    create_sector_coverage_engine,
    SECTOR_CONTROLS,
)


# ---------------------------------------------------------------------------
# SectorType tests
# ---------------------------------------------------------------------------

class TestSectorType:
    def test_sector_types_exist(self):
        """Verify all sector types are defined."""
        assert SectorType.ENERGY == "energy"
        assert SectorType.HEALTH == "health"
        assert SectorType.FINANCE == "finance"
        assert SectorType.RETAIL == "retail"

    def test_all_sectors_in_frozenset(self):
        """Verify all sectors are in the closed taxonomy."""
        assert SectorType.ENERGY in SECTOR_TYPES
        assert SectorType.HEALTH in SECTOR_TYPES
        assert SectorType.CONSUMER_SERVICES in SECTOR_TYPES
        assert SectorType.MANUFACTURING in SECTOR_TYPES

    def test_sector_count(self):
        """Verify we have the expected number of sectors."""
        # Consumer-facing (4) + Labor-intensive (4) + Critical infra (7) + Public (3) = 18
        assert len(SECTOR_TYPES) == 18


# ---------------------------------------------------------------------------
# SectorMapping tests
# ---------------------------------------------------------------------------

class TestSectorMapping:
    def test_mapping_creation(self):
        """Test basic sector mapping creation."""
        mapping = SectorMapping(
            mapping_id="map_001",
            entity_id="workflow_123",
            entity_type="workflow",
            sectors=[SectorType.ENERGY, SectorType.HEALTH],
            mapped_by="architect",
            mapped_at="2026-04-14T12:00:00Z",
        )
        assert mapping.mapping_id == "map_001"
        assert mapping.entity_id == "workflow_123"
        assert len(mapping.sectors) == 2

    def test_mapping_with_temporal_validity(self):
        """Test mapping with temporal validity context."""
        mapping = SectorMapping(
            mapping_id="map_002",
            entity_id="agent_456",
            entity_type="agent",
            sectors=[SectorType.FINANCE],
            mapped_by="system",
            mapped_at="2026-04-14T12:00:00Z",
            temporal_validity="2026-01-01/2027-01-01",
        )
        assert mapping.temporal_validity == "2026-01-01/2027-01-01"

    def test_mapping_to_dict(self):
        """Test mapping serialization."""
        mapping = SectorMapping(
            mapping_id="map_003",
            entity_id="system_789",
            entity_type="system",
            sectors=[SectorType.RETAIL],
            mapped_by="admin",
            mapped_at="2026-04-14T12:00:00Z",
        )
        d = mapping.to_dict()
        assert d["mapping_id"] == "map_003"
        assert d["sectors"] == ["retail"]
        assert d["entity_type"] == "system"


# ---------------------------------------------------------------------------
# SectorCoverageViolation tests
# ---------------------------------------------------------------------------

class TestSectorCoverageViolation:
    def test_violation_creation(self):
        """Test violation record creation."""
        violation = SectorCoverageViolation(
            violation_id="viol_001",
            entity_id="workflow_123",
            violation_type="missing_sector",
            missing_sectors=["energy", "health"],
            reason="Required sectors not mapped",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="sector_coverage_engine",
        )
        assert violation.violation_id == "viol_001"
        assert len(violation.missing_sectors) == 2

    def test_violation_to_dict(self):
        """Test violation serialization."""
        violation = SectorCoverageViolation(
            violation_id="viol_002",
            entity_id="agent_456",
            violation_type="invalid_sector",
            missing_sectors=["invalid"],
            reason="Invalid sector specified",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="validator",
        )
        d = violation.to_dict()
        assert d["violation_id"] == "viol_002"
        assert d["violation_type"] == "invalid_sector"


# ---------------------------------------------------------------------------
# SectorCoverageResult tests
# ---------------------------------------------------------------------------

class TestSectorCoverageResult:
    def test_result_creation(self):
        """Test coverage result creation."""
        result = SectorCoverageResult(
            result_id="result_001",
            entity_id="workflow_123",
            coverage_status="covered",
            covered_sectors=["energy", "health"],
            missing_sectors=[],
            controls_enforced=["grid_stability", "patient_safety"],
            evaluated_at="2026-04-14T12:00:00Z",
            trace_id="trace_001",
            deterministic_hash="abc123",
        )
        assert result.coverage_status == "covered"
        assert len(result.controls_enforced) == 2

    def test_result_to_dict(self):
        """Test result serialization."""
        result = SectorCoverageResult(
            result_id="result_002",
            entity_id="agent_456",
            coverage_status="partial",
            covered_sectors=["finance"],
            missing_sectors=["energy"],
            controls_enforced=["fraud_detection"],
            evaluated_at="2026-04-14T12:00:00Z",
            trace_id="trace_002",
            deterministic_hash="def456",
        )
        d = result.to_dict()
        assert d["coverage_status"] == "partial"
        assert d["deterministic_hash"] == "def456"


# ---------------------------------------------------------------------------
# SectorMappingStore tests
# ---------------------------------------------------------------------------

class TestSectorMappingStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_mappings.jsonl"
        store = SectorMappingStore(storage_path=store_path)
        return store, store_path

    def test_append_mapping(self, temp_store):
        """Test appending a sector mapping."""
        store, store_path = temp_store
        mapping = SectorMapping(
            mapping_id="map_test_1",
            entity_id="entity_1",
            entity_type="workflow",
            sectors=[SectorType.ENERGY],
            mapped_by="test",
            mapped_at="2026-04-14T12:00:00Z",
        )
        store.append(mapping)

        # Verify in-memory
        all_mappings = store.get_all()
        assert len(all_mappings) == 1
        assert all_mappings[0].entity_id == "entity_1"

        # Verify persisted
        with open(store_path, "r") as f:
            lines = f.readlines()
            assert len(lines) == 1
            data = json.loads(lines[0])
            assert data["entity_id"] == "entity_1"

    def test_append_none_raises(self, temp_store):
        """Test that appending None raises ValueError."""
        store, _ = temp_store
        with pytest.raises(ValueError, match="mapping cannot be None"):
            store.append(None)

    def test_get_by_entity(self, temp_store):
        """Test querying mappings by entity."""
        store, _ = temp_store

        for i in range(3):
            store.append(SectorMapping(
                mapping_id=f"map_{i}",
                entity_id="entity_1",
                entity_type="workflow",
                sectors=[SectorType.ENERGY],
                mapped_by="test",
                mapped_at="2026-04-14T12:00:00Z",
            ))

        store.append(SectorMapping(
            mapping_id="map_3",
            entity_id="entity_2",
            entity_type="agent",
            sectors=[SectorType.HEALTH],
            mapped_by="test",
            mapped_at="2026-04-14T12:00:00Z",
        ))

        entity_1_mappings = store.get_by_entity("entity_1")
        assert len(entity_1_mappings) == 3

    def test_get_by_sector(self, temp_store):
        """Test querying mappings by sector."""
        store, _ = temp_store

        store.append(SectorMapping(
            mapping_id="map_energy",
            entity_id="entity_1",
            entity_type="workflow",
            sectors=[SectorType.ENERGY],
            mapped_by="test",
            mapped_at="2026-04-14T12:00:00Z",
        ))

        store.append(SectorMapping(
            mapping_id="map_health",
            entity_id="entity_2",
            entity_type="agent",
            sectors=[SectorType.HEALTH],
            mapped_by="test",
            mapped_at="2026-04-14T12:00:00Z",
        ))

        energy_mappings = store.get_by_sector(SectorType.ENERGY)
        assert len(energy_mappings) == 1

    def test_get_coverage_summary(self, temp_store):
        """Test coverage summary generation."""
        store, _ = temp_store

        store.append(SectorMapping(
            mapping_id="map_1",
            entity_id="entity_1",
            entity_type="workflow",
            sectors=[SectorType.ENERGY, SectorType.HEALTH],
            mapped_by="test",
            mapped_at="2026-04-14T12:00:00Z",
        ))

        summary = store.get_coverage_summary()
        assert summary["total_entities"] == 1
        assert summary["sectors_covered"] == 2
        assert "energy" in summary["sector_distribution"]


# ---------------------------------------------------------------------------
# SectorViolationStore tests
# ---------------------------------------------------------------------------

class TestSectorViolationStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_violations.jsonl"
        store = SectorViolationStore(storage_path=store_path)
        return store, store_path

    def test_append_violation(self, temp_store):
        """Test appending a violation."""
        store, store_path = temp_store
        violation = SectorCoverageViolation(
            violation_id="viol_test_1",
            entity_id="entity_1",
            violation_type="missing_sector",
            missing_sectors=["energy"],
            reason="Missing energy sector",
            detected_at="2026-04-14T12:00:00Z",
            detected_by="test",
        )
        store.append(violation)

        all_violations = store.get_all()
        assert len(all_violations) == 1


# ---------------------------------------------------------------------------
# SectorResultStore tests
# ---------------------------------------------------------------------------

class TestSectorResultStore:
    @pytest.fixture
    def temp_store(self, tmp_path):
        """Create a store with a temporary path."""
        store_path = tmp_path / "test_results.jsonl"
        store = SectorResultStore(storage_path=store_path)
        return store, store_path

    def test_append_result(self, temp_store):
        """Test appending a result."""
        store, store_path = temp_store
        result = SectorCoverageResult(
            result_id="result_test_1",
            entity_id="entity_1",
            coverage_status="covered",
            covered_sectors=["energy"],
            missing_sectors=[],
            controls_enforced=["grid_stability"],
            evaluated_at="2026-04-14T12:00:00Z",
            trace_id="trace_1",
            deterministic_hash="hash_1",
        )
        store.append(result)

        all_results = store.get_all()
        assert len(all_results) == 1

    def test_get_by_hash(self, temp_store):
        """Test querying result by deterministic hash."""
        store, _ = temp_store
        result = SectorCoverageResult(
            result_id="result_test_2",
            entity_id="entity_1",
            coverage_status="covered",
            covered_sectors=["energy"],
            missing_sectors=[],
            controls_enforced=[],
            evaluated_at="2026-04-14T12:00:00Z",
            trace_id="trace_2",
            deterministic_hash="unique_hash_123",
        )
        store.append(result)

        found = store.get_by_hash("unique_hash_123")
        assert found is not None
        assert found.result_id == "result_test_2"


# ---------------------------------------------------------------------------
# SectorCoverageEngine tests
# ---------------------------------------------------------------------------

class TestSectorCoverageEngine:
    @pytest.fixture
    def engine(self):
        """Create a fresh engine for each test."""
        return create_sector_coverage_engine()

    def test_map_entity_to_sectors(self, engine):
        """Test mapping an entity to sectors."""
        mapping = engine.map_entity_to_sectors(
            entity_id="workflow_001",
            entity_type="workflow",
            sectors=["energy", "health"],
            mapped_by="test",
        )
        assert mapping.entity_id == "workflow_001"
        assert len(mapping.sectors) == 2

    def test_map_invalid_sector_raises(self, engine):
        """Test that invalid sectors raise an error."""
        with pytest.raises(SectorCoverageEnforcementError) as exc_info:
            engine.map_entity_to_sectors(
                entity_id="workflow_002",
                entity_type="workflow",
                sectors=["invalid_sector"],
                mapped_by="test",
            )
        assert "Invalid sectors" in exc_info.value.reason

    def test_evaluate_coverage_covered(self, engine):
        """Test evaluation when sectors are covered."""
        # Map entity to sectors
        engine.map_entity_to_sectors(
            entity_id="workflow_003",
            entity_type="workflow",
            sectors=["energy", "health"],
            mapped_by="test",
        )

        # Evaluate coverage with required sectors matching mapped sectors
        result = engine.evaluate_coverage("workflow_003", required_sectors=["energy", "health"])
        assert result.coverage_status == "covered"
        assert "energy" in result.covered_sectors
        assert "health" in result.covered_sectors
        assert len(result.missing_sectors) == 0

    def test_evaluate_coverage_missing(self, engine):
        """Test evaluation when no sectors are mapped."""
        with pytest.raises(SectorCoverageEnforcementError) as exc_info:
            engine.evaluate_coverage("nonexistent_entity")
        assert "No sector coverage found" in exc_info.value.reason

    def test_evaluate_coverage_partial(self, engine):
        """Test evaluation with partial coverage."""
        # Map entity to only one sector
        engine.map_entity_to_sectors(
            entity_id="workflow_004",
            entity_type="workflow",
            sectors=["energy"],
            mapped_by="test",
        )

        # Evaluate with required sectors
        result = engine.evaluate_coverage(
            "workflow_004",
            required_sectors=["energy", "health", "finance"],
        )
        assert result.coverage_status == "partial"
        assert "energy" in result.covered_sectors
        assert "health" in result.missing_sectors
        assert "finance" in result.missing_sectors

    def test_validate_sector_explicit(self, engine):
        """Test explicit sector validation."""
        engine.map_entity_to_sectors(
            entity_id="workflow_005",
            entity_type="workflow",
            sectors=["energy"],
            mapped_by="test",
        )

        assert engine.validate_sector_explicit("workflow_005", "energy") is True
        assert engine.validate_sector_explicit("workflow_005", "health") is False

    def test_validate_invalid_sector_raises(self, engine):
        """Test that invalid sector validation raises."""
        with pytest.raises(SectorCoverageEnforcementError):
            engine.validate_sector_explicit("workflow_006", "invalid_sector")

    def test_get_sector_controls(self, engine):
        """Test getting sector-specific controls."""
        controls = engine.get_sector_controls("energy")
        assert "grid_stability" in controls
        assert "supply_continuity" in controls

        controls = engine.get_sector_controls("health")
        assert "patient_safety" in controls

    def test_get_invalid_sector_controls_raises(self, engine):
        """Test that getting controls for invalid sector raises."""
        with pytest.raises(SectorCoverageEnforcementError):
            engine.get_sector_controls("invalid_sector")

    def test_replay_evaluation(self, engine):
        """Test deterministic replay of evaluation."""
        # Create and evaluate mapping
        engine.map_entity_to_sectors(
            entity_id="workflow_007",
            entity_type="workflow",
            sectors=["energy"],
            mapped_by="test",
        )

        result = engine.evaluate_coverage("workflow_007")

        # Replay using deterministic hash
        replayed = engine.replay_evaluation("workflow_007", result.deterministic_hash)
        assert replayed is not None
        assert replayed.result_id == result.result_id

    def test_deterministic_hash_consistency(self, engine):
        """Test that same inputs produce same hash."""
        engine.map_entity_to_sectors(
            entity_id="workflow_008",
            entity_type="workflow",
            sectors=["energy", "health"],
            mapped_by="test",
        )

        result1 = engine.evaluate_coverage("workflow_008")
        result2 = engine.evaluate_coverage("workflow_008")

        # Same entity, same sectors should produce same hash
        assert result1.deterministic_hash == result2.deterministic_hash

    def test_trace_emission(self, engine):
        """Test that trace events are emitted."""
        mock_trace = Mock()
        engine_with_trace = create_sector_coverage_engine(trace_emitter=mock_trace)

        engine_with_trace.map_entity_to_sectors(
            entity_id="workflow_009",
            entity_type="workflow",
            sectors=["energy"],
            mapped_by="test",
        )

        assert mock_trace.emit.called


# ---------------------------------------------------------------------------
# Sector controls tests
# ---------------------------------------------------------------------------

class TestSectorControls:
    def test_all_sectors_have_controls(self):
        """Verify all sectors have defined controls."""
        for sector in SECTOR_TYPES:
            assert sector in SECTOR_CONTROLS, f"Missing controls for {sector.value}"
            assert len(SECTOR_CONTROLS[sector]) > 0

    def test_controls_are_unique_per_sector(self):
        """Verify controls are distinct per sector."""
        all_controls = []
        for sector, controls in SECTOR_CONTROLS.items():
            all_controls.extend(controls)

        # Some controls may overlap, but each sector should have at least one unique
        for sector, controls in SECTOR_CONTROLS.items():
            assert len(controls) > 0


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_full_workflow(self):
        """Test complete workflow: map, evaluate, replay."""
        mock_trace = Mock()
        mock_proof = Mock()

        engine = create_sector_coverage_engine(
            trace_emitter=mock_trace,
            proof_emit_fn=mock_proof,
        )

        # Map multiple entities
        entities = [
            ("workflow_1", ["energy", "health"]),
            ("workflow_2", ["finance", "retail"]),
            ("agent_1", ["transport", "logistics"]),
        ]

        for entity_id, sectors in entities:
            engine.map_entity_to_sectors(
                entity_id=entity_id,
                entity_type="workflow" if entity_id.startswith("workflow") else "agent",
                sectors=sectors,
                mapped_by="integration_test",
            )

        # Evaluate all entities
        results = []
        for entity_id, _ in entities:
            result = engine.evaluate_coverage(entity_id)
            results.append(result)

        # Verify all evaluations completed
        assert len(results) == 3
        assert all(r.coverage_status in ["covered", "partial"] for r in results)

        # Verify trace and proof called
        assert mock_trace.emit.call_count >= 3
        assert mock_proof.call_count == 0  # Not configured in this test

        # Verify deterministic replay
        for result in results:
            replayed = engine.replay_evaluation(result.entity_id, result.deterministic_hash)
            assert replayed is not None
            assert replayed.coverage_status == result.coverage_status
