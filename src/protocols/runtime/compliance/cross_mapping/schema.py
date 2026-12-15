"""
Cross-Mapping Schema — WQ-UNI-3090.

Frozen dataclasses for the customer-facing cross-framework mapping surface.
All result types are frozen and serializable via to_dict().
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from src.protocols.runtime.compliance.frameworks.schema import ComplianceFramework


@dataclass(frozen=True)
class CrossMappingQuery:
    """
    A query for cross-framework control references.

    Fields:
        framework  -- The source ComplianceFramework.
        control_id -- The framework-specific control identifier (clause_ref).
    """
    framework: ComplianceFramework
    control_id: str

    def to_dict(self) -> dict:
        return {
            "framework": self.framework.value,
            "control_id": self.control_id,
        }


@dataclass(frozen=True)
class CrossMappingReference:
    """
    A single cross-reference from one framework control to another.

    Two controls are cross-referenced when they share the same
    internal_control_id — meaning they address the same underlying
    control requirement even though they belong to different frameworks.

    Fields:
        source_framework           -- The source ComplianceFramework.
        source_control_id          -- The source control identifier (clause_ref).
        target_framework           -- The target ComplianceFramework.
        target_control_id          -- The target control identifier (clause_ref).
        shared_internal_control_id -- The internal_control_id that bridges them.
        target_description         -- Human-readable description of the target control.
    """
    source_framework: ComplianceFramework
    source_control_id: str
    target_framework: ComplianceFramework
    target_control_id: str
    shared_internal_control_id: str
    target_description: str

    def to_dict(self) -> dict:
        return {
            "source_framework": self.source_framework.value,
            "source_control_id": self.source_control_id,
            "target_framework": self.target_framework.value,
            "target_control_id": self.target_control_id,
            "shared_internal_control_id": self.shared_internal_control_id,
            "target_description": self.target_description,
        }


@dataclass(frozen=True)
class CrossMappingResult:
    """
    Complete cross-mapping result for a given control query.

    Fields:
        query             -- The original query that produced this result.
        direct_references -- Cross-references to controls in other frameworks
                             sharing the same internal_control_id.
        framework_count   -- Number of frameworks providing references
                             (excluding the source framework).
        generated_at      -- ISO8601 UTC timestamp of result generation.
    """
    query: CrossMappingQuery
    direct_references: Tuple[CrossMappingReference, ...]
    framework_count: int
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "query": self.query.to_dict(),
            "direct_references": [r.to_dict() for r in self.direct_references],
            "framework_count": self.framework_count,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# WQ-UNI-3208 — coverage report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CrossMappingCoverageEntry:
    """
    Per-source-control coverage entry produced by
    CrossMappingSurface.coverage_report().

    Fields:
        source_framework   -- Source ComplianceFramework.
        source_control_id  -- Source clause_ref.
        target_framework   -- Target ComplianceFramework being assessed for coverage.
        satisfied_by       -- Tuple of target clause_refs that share the source
                              control's internal_control_id (i.e. controls in the
                              target framework that semantically satisfy this source).
        coverage_status    -- "covered" iff satisfied_by is non-empty,
                              "uncovered" iff empty,
                              "partial" reserved for forward extension (not emitted in v1).
    """
    source_framework: ComplianceFramework
    source_control_id: str
    target_framework: ComplianceFramework
    satisfied_by: Tuple[str, ...]
    coverage_status: str

    def to_dict(self) -> dict:
        return {
            "source_framework": self.source_framework.value,
            "source_control_id": self.source_control_id,
            "target_framework": self.target_framework.value,
            "satisfied_by": list(self.satisfied_by),
            "coverage_status": self.coverage_status,
        }


@dataclass(frozen=True)
class CrossMappingCoverageReport:
    """
    Aggregate coverage report for a (source, target) framework pair.

    Fields:
        source_framework  -- Source ComplianceFramework.
        target_framework  -- Target ComplianceFramework.
        entries           -- One CrossMappingCoverageEntry per source control.
        covered_count     -- Number of entries with status "covered".
        uncovered_count   -- Number of entries with status "uncovered".
        generated_at      -- ISO8601 UTC timestamp.
    """
    source_framework: ComplianceFramework
    target_framework: ComplianceFramework
    entries: Tuple[CrossMappingCoverageEntry, ...]
    covered_count: int
    uncovered_count: int
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "source_framework": self.source_framework.value,
            "target_framework": self.target_framework.value,
            "entries": [e.to_dict() for e in self.entries],
            "covered_count": self.covered_count,
            "uncovered_count": self.uncovered_count,
            "generated_at": self.generated_at,
        }
