"""
WQ-UNI-137 — Governance Gap Clustering Engine.

Implements a governance gap clustering engine that groups identified gaps
by theme and severity for prioritized remediation planning.

Admissibility rules enforced:
  1. All dataclasses frozen (immutable) — no post-construction mutation.
  2. Deterministic clustering — same inputs produce same clusters.
  3. All records carry ISO8601 UTC timestamps where applicable.
  4. No inference — explicit theme assignment only.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Gap Severity Enumeration
# ---------------------------------------------------------------------------

class GapSeverity(str, Enum):
    """
    Enumeration of gap severity levels.

    Severity ordering (lowest to highest):
        low < medium < high < critical
    """
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# Severity ordering for comparison and sorting
_SEVERITY_ORDER: Dict[GapSeverity, int] = {
    GapSeverity.LOW: 0,
    GapSeverity.MEDIUM: 1,
    GapSeverity.HIGH: 2,
    GapSeverity.CRITICAL: 3,
}


# ---------------------------------------------------------------------------
# Gap Cluster Dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GapCluster:
    """
    Immutable cluster of governance gaps grouped by theme and severity.

    Fields:
        cluster_id:   Unique identifier for this cluster (uuid4).
        theme:        The theme grouping these gaps (explicit assignment).
        gap_ids:      Tuple of gap identifiers belonging to this cluster.
        severity:     The severity level of this cluster (highest among gaps).
        count:        Number of gaps in this cluster.
        created_at:   ISO8601 UTC timestamp of cluster creation.
    """
    cluster_id: str
    theme: str
    gap_ids: tuple[str, ...]
    severity: GapSeverity
    count: int
    created_at: str

    def to_dict(self) -> dict:
        """Convert to dictionary representation."""
        return {
            "cluster_id": self.cluster_id,
            "theme": self.theme,
            "gap_ids": list(self.gap_ids),
            "severity": self.severity.value,
            "count": self.count,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Gap Clustering Engine
# ---------------------------------------------------------------------------

class GapClusteringEngine:
    """
    Deterministic engine for clustering governance gaps by theme and severity.

    Responsibilities:
      - cluster(): Group gaps by theme and severity into GapCluster objects.
      - top_clusters(): Return top N clusters by severity/count.

    All clustering is deterministic — identical inputs produce identical clusters.
    Theme assignment is explicit only — no inference from gap content.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clusters: List[GapCluster] = []

    def cluster(self, gaps: list[dict]) -> list[GapCluster]:
        """
        Group gaps by theme and severity into GapCluster objects.

        Each gap dict must contain:
          - gap_id: str — unique identifier
          - theme: str — explicit theme assignment
          - severity: str — one of "low", "medium", "high", "critical"

        Args:
            gaps: List of gap dictionaries with gap_id, theme, severity.

        Returns:
            List of GapCluster objects, sorted deterministically by
            (severity DESC, count DESC, theme ASC) for reproducibility.

        Raises:
            ValueError: If any gap is missing required fields or has invalid severity.
        """
        with self._lock:
            # Validate and normalize gaps
            normalized = self._normalize_gaps(gaps)

            # Group by (theme, severity)
            groups: Dict[tuple[str, GapSeverity], List[str]] = {}
            for gap in normalized:
                key = (gap["theme"], gap["severity"])
                if key not in groups:
                    groups[key] = []
                groups[key].append(gap["gap_id"])

            # Build clusters
            clusters = []
            created_at = datetime.now(timezone.utc).isoformat()

            for (theme, severity), gap_ids in groups.items():
                # Sort gap_ids for determinism
                sorted_gap_ids = tuple(sorted(gap_ids))
                cluster = GapCluster(
                    cluster_id=self._generate_cluster_id(theme, severity, sorted_gap_ids),
                    theme=theme,
                    gap_ids=sorted_gap_ids,
                    severity=severity,
                    count=len(sorted_gap_ids),
                    created_at=created_at,
                )
                clusters.append(cluster)

            # Sort deterministically: severity DESC, count DESC, theme ASC
            clusters.sort(key=lambda c: (
                -_SEVERITY_ORDER[c.severity],
                -c.count,
                c.theme,
            ))

            self._clusters = clusters
            return list(clusters)

    def top_clusters(self, n: int) -> list[GapCluster]:
        """
        Return the top N clusters by severity and count.

        Clusters are ordered by:
          1. Severity (critical > high > medium > low)
          2. Count (descending)
          3. Theme (alphabetical, for determinism)

        Args:
            n: Number of top clusters to return.

        Returns:
            List of up to N GapCluster objects, ordered by priority.
        """
        with self._lock:
            return self._clusters[:n]

    def _normalize_gaps(self, gaps: list[dict]) -> list[dict]:
        """
        Validate and normalize gap dictionaries.

        Raises:
            ValueError: If any gap is missing required fields or has invalid severity.
        """
        normalized = []
        for i, gap in enumerate(gaps):
            # Validate required fields
            if "gap_id" not in gap:
                raise ValueError(f"Gap at index {i} missing required field 'gap_id'")
            if "theme" not in gap:
                raise ValueError(f"Gap at index {i} missing required field 'theme'")
            if "severity" not in gap:
                raise ValueError(f"Gap at index {i} missing required field 'severity'")

            gap_id = str(gap["gap_id"])
            theme = str(gap["theme"])
            severity_str = str(gap["severity"]).lower()

            # Validate severity
            try:
                severity = GapSeverity(severity_str)
            except ValueError:
                valid = ", ".join(s.value for s in GapSeverity)
                raise ValueError(
                    f"Gap at index {i} has invalid severity '{severity_str}'; "
                    f"must be one of: {valid}"
                )

            normalized.append({
                "gap_id": gap_id,
                "theme": theme,
                "severity": severity,
            })

        return normalized

    def _generate_cluster_id(
        self,
        theme: str,
        severity: GapSeverity,
        gap_ids: tuple[str, ...],
    ) -> str:
        """
        Generate a deterministic cluster ID from theme, severity, and gap_ids.

        Uses a hash of the sorted components for reproducibility.
        """
        import hashlib

        # Build deterministic string from components
        components = f"{theme}:{severity.value}:{','.join(gap_ids)}"
        hash_digest = hashlib.sha256(components.encode("utf-8")).hexdigest()[:12]
        return f"cluster_{theme}_{severity.value}_{hash_digest}"

    def list_all_clusters(self) -> list[GapCluster]:
        """Return all clusters from the last clustering operation."""
        with self._lock:
            return list(self._clusters)

    def get_cluster_by_id(self, cluster_id: str) -> Optional[GapCluster]:
        """Return a specific cluster by ID, or None if not found."""
        with self._lock:
            for cluster in self._clusters:
                if cluster.cluster_id == cluster_id:
                    return cluster
            return None

    def clear(self) -> None:
        """Clear all stored clusters."""
        with self._lock:
            self._clusters = []
