"""
WQ-UNI-137 — Governance Gap Clustering Engine Tests.

Tests for:
  - GapSeverity enum: ordering and values
  - GapCluster dataclass: frozen immutability, to_dict
  - GapClusteringEngine: cluster(), top_clusters(), empty input handling
"""

from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError

from src.protocols.runtime.onboarding.gap_clustering import (
    GapClusteringEngine,
    GapCluster,
    GapSeverity,
    _SEVERITY_ORDER,
)


# ---------------------------------------------------------------------------
# GapSeverity Enum Tests
# ---------------------------------------------------------------------------

class TestGapSeverity:
    def test_severity_values(self) -> None:
        """Test that severity enum has correct values."""
        assert GapSeverity.LOW.value == "low"
        assert GapSeverity.MEDIUM.value == "medium"
        assert GapSeverity.HIGH.value == "high"
        assert GapSeverity.CRITICAL.value == "critical"

    def test_severity_ordering(self) -> None:
        """Test that severity ordering is correct."""
        assert _SEVERITY_ORDER[GapSeverity.LOW] == 0
        assert _SEVERITY_ORDER[GapSeverity.MEDIUM] == 1
        assert _SEVERITY_ORDER[GapSeverity.HIGH] == 2
        assert _SEVERITY_ORDER[GapSeverity.CRITICAL] == 3

    def test_severity_comparison(self) -> None:
        """Test severity comparison via order dict."""
        assert _SEVERITY_ORDER[GapSeverity.LOW] < _SEVERITY_ORDER[GapSeverity.MEDIUM]
        assert _SEVERITY_ORDER[GapSeverity.MEDIUM] < _SEVERITY_ORDER[GapSeverity.HIGH]
        assert _SEVERITY_ORDER[GapSeverity.HIGH] < _SEVERITY_ORDER[GapSeverity.CRITICAL]

    def test_severity_from_string(self) -> None:
        """Test creating severity from string values."""
        assert GapSeverity("low") == GapSeverity.LOW
        assert GapSeverity("medium") == GapSeverity.MEDIUM
        assert GapSeverity("high") == GapSeverity.HIGH
        assert GapSeverity("critical") == GapSeverity.CRITICAL

    def test_invalid_severity_raises(self) -> None:
        """Test that invalid severity raises ValueError."""
        with pytest.raises(ValueError):
            GapSeverity("invalid")


# ---------------------------------------------------------------------------
# GapCluster Dataclass Tests
# ---------------------------------------------------------------------------

class TestGapCluster:
    def test_create_cluster(self) -> None:
        """Test creating a GapCluster."""
        cluster = GapCluster(
            cluster_id="cluster_001",
            theme="access_control",
            gap_ids=("gap_1", "gap_2", "gap_3"),
            severity=GapSeverity.HIGH,
            count=3,
            created_at="2026-04-14T10:00:00+00:00",
        )
        assert cluster.cluster_id == "cluster_001"
        assert cluster.theme == "access_control"
        assert cluster.gap_ids == ("gap_1", "gap_2", "gap_3")
        assert cluster.severity == GapSeverity.HIGH
        assert cluster.count == 3

    def test_cluster_frozen(self) -> None:
        """Test that GapCluster is frozen (immutable)."""
        cluster = GapCluster(
            cluster_id="cluster_001",
            theme="access_control",
            gap_ids=("gap_1",),
            severity=GapSeverity.LOW,
            count=1,
            created_at="2026-04-14T10:00:00+00:00",
        )
        with pytest.raises(FrozenInstanceError):
            cluster.theme = "new_theme"

    def test_cluster_to_dict(self) -> None:
        """Test GapCluster to_dict conversion."""
        cluster = GapCluster(
            cluster_id="cluster_001",
            theme="access_control",
            gap_ids=("gap_1", "gap_2"),
            severity=GapSeverity.MEDIUM,
            count=2,
            created_at="2026-04-14T10:00:00+00:00",
        )
        d = cluster.to_dict()
        assert d["cluster_id"] == "cluster_001"
        assert d["theme"] == "access_control"
        assert d["gap_ids"] == ["gap_1", "gap_2"]
        assert d["severity"] == "medium"
        assert d["count"] == 2
        assert d["created_at"] == "2026-04-14T10:00:00+00:00"


# ---------------------------------------------------------------------------
# GapClusteringEngine Tests
# ---------------------------------------------------------------------------

class TestGapClusteringEngineCluster:
    def test_cluster_basic(self) -> None:
        """Test basic clustering of gaps."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "gap_1", "theme": "access_control", "severity": "high"},
            {"gap_id": "gap_2", "theme": "access_control", "severity": "high"},
            {"gap_id": "gap_3", "theme": "audit_logging", "severity": "medium"},
        ]
        clusters = engine.cluster(gaps)
        assert len(clusters) == 2

        # First cluster should be high severity access_control
        assert clusters[0].theme == "access_control"
        assert clusters[0].severity == GapSeverity.HIGH
        assert clusters[0].count == 2

        # Second cluster should be medium severity audit_logging
        assert clusters[1].theme == "audit_logging"
        assert clusters[1].severity == GapSeverity.MEDIUM
        assert clusters[1].count == 1

    def test_cluster_deterministic(self) -> None:
        """Test that clustering is deterministic — same input, same output."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "gap_3", "theme": "audit", "severity": "low"},
            {"gap_id": "gap_1", "theme": "access", "severity": "high"},
            {"gap_id": "gap_2", "theme": "access", "severity": "high"},
        ]

        clusters1 = engine.cluster(gaps)
        clusters2 = engine.cluster(gaps)

        assert len(clusters1) == len(clusters2)
        for c1, c2 in zip(clusters1, clusters2):
            assert c1.cluster_id == c2.cluster_id
            assert c1.theme == c2.theme
            assert c1.severity == c2.severity
            assert c1.gap_ids == c2.gap_ids
            assert c1.count == c2.count

    def test_cluster_severity_ordering(self) -> None:
        """Test that clusters are ordered by severity (descending)."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "gap_1", "theme": "low_theme", "severity": "low"},
            {"gap_id": "gap_2", "theme": "critical_theme", "severity": "critical"},
            {"gap_id": "gap_3", "theme": "medium_theme", "severity": "medium"},
            {"gap_id": "gap_4", "theme": "high_theme", "severity": "high"},
        ]
        clusters = engine.cluster(gaps)

        assert len(clusters) == 4
        assert clusters[0].severity == GapSeverity.CRITICAL
        assert clusters[1].severity == GapSeverity.HIGH
        assert clusters[2].severity == GapSeverity.MEDIUM
        assert clusters[3].severity == GapSeverity.LOW

    def test_cluster_same_severity_count_ordering(self) -> None:
        """Test that clusters with same severity are ordered by count (descending)."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "small", "severity": "high"},
            {"gap_id": "g2", "theme": "large", "severity": "high"},
            {"gap_id": "g3", "theme": "large", "severity": "high"},
            {"gap_id": "g4", "theme": "large", "severity": "high"},
            {"gap_id": "g5", "theme": "medium", "severity": "high"},
            {"gap_id": "g6", "theme": "medium", "severity": "high"},
        ]
        clusters = engine.cluster(gaps)

        # All high severity, ordered by count DESC
        assert clusters[0].theme == "large"
        assert clusters[0].count == 3

        assert clusters[1].theme == "medium"
        assert clusters[1].count == 2

        assert clusters[2].theme == "small"
        assert clusters[2].count == 1

    def test_cluster_same_severity_count_alphabetical(self) -> None:
        """Test that clusters with same severity and count are ordered alphabetically."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "zebra", "severity": "high"},
            {"gap_id": "g2", "theme": "alpha", "severity": "high"},
            {"gap_id": "g3", "theme": "beta", "severity": "high"},
        ]
        clusters = engine.cluster(gaps)

        assert len(clusters) == 3
        assert clusters[0].theme == "alpha"
        assert clusters[1].theme == "beta"
        assert clusters[2].theme == "zebra"

    def test_cluster_empty_input(self) -> None:
        """Test clustering with empty input."""
        engine = GapClusteringEngine()
        clusters = engine.cluster([])
        assert clusters == []
        assert engine.list_all_clusters() == []

    def test_cluster_missing_field_raises(self) -> None:
        """Test that missing required fields raise ValueError."""
        engine = GapClusteringEngine()

        # Missing gap_id
        with pytest.raises(ValueError, match="missing required field 'gap_id'"):
            engine.cluster([{"theme": "test", "severity": "high"}])

        # Missing theme
        with pytest.raises(ValueError, match="missing required field 'theme'"):
            engine.cluster([{"gap_id": "g1", "severity": "high"}])

        # Missing severity
        with pytest.raises(ValueError, match="missing required field 'severity'"):
            engine.cluster([{"gap_id": "g1", "theme": "test"}])

    def test_cluster_invalid_severity_raises(self) -> None:
        """Test that invalid severity raises ValueError."""
        engine = GapClusteringEngine()
        with pytest.raises(ValueError, match="invalid severity"):
            engine.cluster([{"gap_id": "g1", "theme": "test", "severity": "extreme"}])


class TestGapClusteringEngineTopClusters:
    def test_top_clusters_basic(self) -> None:
        """Test getting top N clusters."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "t1", "severity": "low"},
            {"gap_id": "g2", "theme": "t2", "severity": "medium"},
            {"gap_id": "g3", "theme": "t3", "severity": "high"},
            {"gap_id": "g4", "theme": "t4", "severity": "critical"},
        ]
        engine.cluster(gaps)

        top2 = engine.top_clusters(2)
        assert len(top2) == 2
        assert top2[0].severity == GapSeverity.CRITICAL
        assert top2[1].severity == GapSeverity.HIGH

    def test_top_clusters_more_than_available(self) -> None:
        """Test getting more clusters than available."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "t1", "severity": "high"},
        ]
        engine.cluster(gaps)

        top10 = engine.top_clusters(10)
        assert len(top10) == 1
        assert top10[0].severity == GapSeverity.HIGH

    def test_top_clusters_zero(self) -> None:
        """Test getting zero clusters."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "t1", "severity": "high"},
        ]
        engine.cluster(gaps)

        top0 = engine.top_clusters(0)
        assert top0 == []

    def test_top_clusters_empty_engine(self) -> None:
        """Test top_clusters with no clustering performed."""
        engine = GapClusteringEngine()
        top5 = engine.top_clusters(5)
        assert top5 == []


class TestGapClusteringEngineAdditional:
    def test_list_all_clusters(self) -> None:
        """Test listing all clusters."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "t1", "severity": "high"},
            {"gap_id": "g2", "theme": "t2", "severity": "medium"},
        ]
        engine.cluster(gaps)

        all_clusters = engine.list_all_clusters()
        assert len(all_clusters) == 2

    def test_get_cluster_by_id_found(self) -> None:
        """Test getting a cluster by ID."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "t1", "severity": "high"},
        ]
        clusters = engine.cluster(gaps)
        cluster_id = clusters[0].cluster_id

        found = engine.get_cluster_by_id(cluster_id)
        assert found is not None
        assert found.cluster_id == cluster_id
        assert found.theme == "t1"

    def test_get_cluster_by_id_not_found(self) -> None:
        """Test getting a non-existent cluster by ID."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "t1", "severity": "high"},
        ]
        engine.cluster(gaps)

        found = engine.get_cluster_by_id("nonexistent")
        assert found is None

    def test_clear_clusters(self) -> None:
        """Test clearing all clusters."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "g1", "theme": "t1", "severity": "high"},
        ]
        engine.cluster(gaps)
        assert len(engine.list_all_clusters()) == 1

        engine.clear()
        assert len(engine.list_all_clusters()) == 0
        assert engine.top_clusters(10) == []

    def test_cluster_id_deterministic(self) -> None:
        """Test that cluster IDs are deterministically generated."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "gap_a", "theme": "theme_x", "severity": "high"},
            {"gap_id": "gap_b", "theme": "theme_x", "severity": "high"},
        ]

        clusters1 = engine.cluster(gaps)
        cluster_id_1 = clusters1[0].cluster_id

        engine.clear()
        clusters2 = engine.cluster(gaps)
        cluster_id_2 = clusters2[0].cluster_id

        assert cluster_id_1 == cluster_id_2

    def test_cluster_gap_ids_sorted(self) -> None:
        """Test that gap_ids within a cluster are sorted."""
        engine = GapClusteringEngine()
        gaps = [
            {"gap_id": "gap_z", "theme": "theme", "severity": "high"},
            {"gap_id": "gap_a", "theme": "theme", "severity": "high"},
            {"gap_id": "gap_m", "theme": "theme", "severity": "high"},
        ]
        clusters = engine.cluster(gaps)

        assert clusters[0].gap_ids == ("gap_a", "gap_m", "gap_z")
