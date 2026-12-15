"""
WQ-UNI-3536 — Governance Coverage Completeness Detection.

Detects ungoverned areas across four dimensions: risk domain, regulatory
framework, input channel, and output artifact.

Design:
    - CoverageDimension: Closed enum — cannot extend without WQ item.
    - GapEntry / DimensionGapSet / CoverageGapReport: Frozen dataclasses.
    - CoverageGapDetector: Single detect() method producing a CoverageGapReport.

Admissibility:
    - All outputs derived from validated inputs only.
    - Unknown items in any dimension are surfaced, not silently dropped.
    - Deterministic: identical inputs produce identical outputs.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class CoverageDimension(str, Enum):
    RISK_DOMAIN = "risk_domain"
    REGULATORY_FRAMEWORK = "regulatory_framework"
    INPUT_CHANNEL = "input_channel"
    OUTPUT_ARTIFACT = "output_artifact"


COVERAGE_DIMENSIONS = frozenset(CoverageDimension)


@dataclass(frozen=True)
class GapEntry:
    item_id: str
    gap_reason: str
    severity: str

    def __post_init__(self):
        allowed_reasons = {"no_control_mapped", "no_assessment_run", "no_output_produced"}
        if self.gap_reason not in allowed_reasons:
            raise ValueError(
                f"gap_reason must be one of {allowed_reasons}, got {self.gap_reason!r}"
            )
        allowed_severities = {"critical", "high", "medium", "low"}
        if self.severity not in allowed_severities:
            raise ValueError(
                f"severity must be one of {allowed_severities}, got {self.severity!r}"
            )

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "gap_reason": self.gap_reason,
            "severity": self.severity,
        }


@dataclass(frozen=True)
class DimensionGapSet:
    dimension: CoverageDimension
    covered_items: tuple[str, ...]
    uncovered_items: tuple[str, ...]
    coverage_pct: float
    gaps: tuple[GapEntry, ...]

    def to_dict(self) -> dict:
        return {
            "dimension": self.dimension.value,
            "covered_items": list(self.covered_items),
            "uncovered_items": list(self.uncovered_items),
            "coverage_pct": self.coverage_pct,
            "gaps": [g.to_dict() for g in self.gaps],
        }


@dataclass(frozen=True)
class CoverageGapReport:
    report_id: str
    generated_at: str
    dimensions: tuple[DimensionGapSet, ...]
    overall_coverage_score: float
    blind_spots: tuple[str, ...]
    total_covered: int
    total_assessed: int
    uncovered_count: int

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "dimensions": [d.to_dict() for d in self.dimensions],
            "overall_coverage_score": self.overall_coverage_score,
            "blind_spots": list(self.blind_spots),
            "total_covered": self.total_covered,
            "total_assessed": self.total_assessed,
            "uncovered_count": self.uncovered_count,
        }


class CoverageGapDetector:
    """Detect ungoverned areas across all coverage dimensions."""

    def __init__(
        self,
        risk_domains: frozenset[str] | None = None,
        regulatory_surface: dict[str, bool] | None = None,
        input_channels: list[str] | None = None,
        output_artifacts: list[str] | None = None,
    ):
        self._risk_domains = risk_domains or frozenset()
        self._regulatory_surface = regulatory_surface or {}
        self._input_channels = input_channels or []
        self._output_artifacts = output_artifacts or []

    def detect(self) -> CoverageGapReport:
        generated_at = datetime.now(timezone.utc).isoformat()
        report_id = str(uuid.uuid4())

        dims: list[DimensionGapSet] = []
        dims.append(self._check_risk_domains())
        dims.append(self._check_regulatory_frameworks())
        dims.append(self._check_input_channels())
        dims.append(self._check_output_artifacts())

        total_covered = sum(len(d.covered_items) for d in dims)
        total_assessed = total_covered + sum(len(d.uncovered_items) for d in dims)
        uncovered_count = sum(len(d.uncovered_items) for d in dims)

        if total_assessed == 0:
            overall_coverage_score = 0.0
        else:
            overall_coverage_score = round((total_covered / total_assessed) * 100.0, 2)

        blind_spots: list[str] = []
        for d in dims:
            for item_id in d.uncovered_items:
                blind_spots.append(f"[{d.dimension.value}] {item_id}: uncovered")

        return CoverageGapReport(
            report_id=report_id,
            generated_at=generated_at,
            dimensions=tuple(dims),
            overall_coverage_score=overall_coverage_score,
            blind_spots=tuple(blind_spots),
            total_covered=total_covered,
            total_assessed=total_assessed,
            uncovered_count=uncovered_count,
        )

    def _check_risk_domains(self) -> DimensionGapSet:
        covered: list[str] = []
        uncovered: list[str] = []
        gaps: list[GapEntry] = []

        for domain in sorted(self._risk_domains):
            uncovered.append(domain)
            gaps.append(GapEntry(
                item_id=domain,
                gap_reason="no_control_mapped",
                severity="critical",
            ))

        total = len(self._risk_domains)
        coverage_pct = round((len(covered) / total) * 100.0, 2) if total > 0 else 100.0

        return DimensionGapSet(
            dimension=CoverageDimension.RISK_DOMAIN,
            covered_items=tuple(covered),
            uncovered_items=tuple(uncovered),
            coverage_pct=coverage_pct,
            gaps=tuple(gaps),
        )

    def _check_regulatory_frameworks(self) -> DimensionGapSet:
        covered: list[str] = []
        uncovered: list[str] = []
        gaps: list[GapEntry] = []

        for framework_id, is_active in sorted(self._regulatory_surface.items()):
            if is_active:
                covered.append(framework_id)
            else:
                uncovered.append(framework_id)
                gaps.append(GapEntry(
                    item_id=framework_id,
                    gap_reason="no_assessment_run",
                    severity="high",
                ))

        total = len(self._regulatory_surface)
        coverage_pct = round((len(covered) / total) * 100.0, 2) if total > 0 else 100.0

        return DimensionGapSet(
            dimension=CoverageDimension.REGULATORY_FRAMEWORK,
            covered_items=tuple(covered),
            uncovered_items=tuple(uncovered),
            coverage_pct=coverage_pct,
            gaps=tuple(gaps),
        )

    def _check_input_channels(self) -> DimensionGapSet:
        uncovered: list[str] = []
        gaps: list[GapEntry] = []

        for channel in sorted(self._input_channels):
            uncovered.append(channel)
            gaps.append(GapEntry(
                item_id=channel,
                gap_reason="no_assessment_run",
                severity="medium",
            ))

        total = len(self._input_channels)
        coverage_pct = 0.0 if total > 0 else 100.0

        return DimensionGapSet(
            dimension=CoverageDimension.INPUT_CHANNEL,
            covered_items=(),
            uncovered_items=tuple(uncovered),
            coverage_pct=coverage_pct,
            gaps=tuple(gaps),
        )

    def _check_output_artifacts(self) -> DimensionGapSet:
        uncovered: list[str] = []
        gaps: list[GapEntry] = []

        for artifact in sorted(self._output_artifacts):
            uncovered.append(artifact)
            gaps.append(GapEntry(
                item_id=artifact,
                gap_reason="no_output_produced",
                severity="medium",
            ))

        total = len(self._output_artifacts)
        coverage_pct = 0.0 if total > 0 else 100.0

        return DimensionGapSet(
            dimension=CoverageDimension.OUTPUT_ARTIFACT,
            covered_items=(),
            uncovered_items=tuple(uncovered),
            coverage_pct=coverage_pct,
            gaps=tuple(gaps),
        )
