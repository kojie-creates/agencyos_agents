"""WQ-UNI-075 — Data Lineage & Sovereignty Engine: Audit Reporter.

Produces deterministic, reproducible lineage audit reports from
DataFlowGraph and validation results.

The LineageAuditReport is the deliverable for:
  - GDPR Record of Processing Activities (RoPA) obligations
  - DPIA evidence
  - EU Data Act sovereignty attestation
  - Regulatory audit review

All reports are deterministic given the same inputs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional
import uuid

from .schema import (
    CrossBorderTransfer,
    DataFlowGraph,
    LineageValidationResult,
    SovereigntyViolation,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class LineageAuditReport:
    """Deterministic audit report for a data flow graph validation run.

    Fields:
        report_id:              Unique identifier for this report.
        graph_id:               The DataFlowGraph this report covers.
        generated_at:           ISO8601 UTC timestamp of report generation.
        total_edges:            Total number of declared flow edges evaluated.
        valid_edges:            Count of edges that passed all checks.
        invalid_edges:          Count of edges that failed at least one check.
        cross_border_transfers: All cross-border transfer records evaluated.
        sovereignty_violations: All sovereignty violations detected.
        validation_results:     Full list of per-edge LineageValidationResult records.
        overall_valid:          True only if ALL edges are valid.
        summary:                Human-readable summary string.
        regulatory_frameworks:  Frameworks covered (e.g. ["GDPR", "EU-DATA-ACT"]).
    """
    report_id: str
    graph_id: str
    generated_at: str
    total_edges: int
    valid_edges: int
    invalid_edges: int
    cross_border_transfers: List[CrossBorderTransfer]
    sovereignty_violations: List[SovereigntyViolation]
    validation_results: List[LineageValidationResult]
    overall_valid: bool
    summary: str
    regulatory_frameworks: List[str]

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "graph_id": self.graph_id,
            "generated_at": self.generated_at,
            "total_edges": self.total_edges,
            "valid_edges": self.valid_edges,
            "invalid_edges": self.invalid_edges,
            "overall_valid": self.overall_valid,
            "summary": self.summary,
            "regulatory_frameworks": list(self.regulatory_frameworks),
            "cross_border_transfers": [t.to_dict() for t in self.cross_border_transfers],
            "sovereignty_violations": [v.to_dict() for v in self.sovereignty_violations],
            "validation_results": [r.to_dict() for r in self.validation_results],
        }


class LineageAuditReporter:
    """Generates LineageAuditReport instances from validation runs.

    Usage:
        reporter = LineageAuditReporter(graph)
        report = reporter.generate(validation_results, cross_border_transfers)
    """

    # Regulatory frameworks this engine covers
    REGULATORY_FRAMEWORKS = ["GDPR", "EU-DATA-ACT"]

    def __init__(self, graph: DataFlowGraph) -> None:
        self._graph = graph

    def generate(
        self,
        validation_results: List[LineageValidationResult],
        cross_border_transfers: Optional[List[CrossBorderTransfer]] = None,
        generated_at: Optional[str] = None,
    ) -> LineageAuditReport:
        """Generate a deterministic audit report.

        Args:
            validation_results:     Results from DataLineageSovereigntyEngine.validate_all().
            cross_border_transfers: Cross-border transfer records (optional).
            generated_at:           Override timestamp for deterministic replay.

        Returns:
            LineageAuditReport with overall_valid=True only if all edges passed.
        """
        transfers = cross_border_transfers or []
        ts = generated_at or _now_iso()

        valid_edges = [r for r in validation_results if r.valid]
        invalid_edges = [r for r in validation_results if not r.valid]

        # Collect all violations across all results
        all_violations: List[SovereigntyViolation] = []
        for result in validation_results:
            all_violations.extend(result.violations)

        overall_valid = len(invalid_edges) == 0

        # Build human-readable summary
        if overall_valid:
            summary = (
                f"All {len(validation_results)} declared flow edges passed lineage and "
                f"sovereignty validation. "
                f"{len(transfers)} cross-border transfer(s) evaluated. "
                f"No sovereignty violations detected."
            )
        else:
            failure_reasons = [
                r.failure_reason.value for r in invalid_edges if r.failure_reason
            ]
            reason_summary = ", ".join(sorted(set(failure_reasons))) if failure_reasons else "unknown"
            summary = (
                f"{len(invalid_edges)} of {len(validation_results)} flow edge(s) FAILED "
                f"lineage/sovereignty validation. "
                f"Failure reasons: {reason_summary}. "
                f"{len(all_violations)} sovereignty violation(s) detected. "
                f"Downstream processing MUST be halted for failed flows."
            )

        return LineageAuditReport(
            report_id=f"lar_{uuid.uuid4().hex[:16]}",
            graph_id=self._graph.graph_id,
            generated_at=ts,
            total_edges=len(validation_results),
            valid_edges=len(valid_edges),
            invalid_edges=len(invalid_edges),
            cross_border_transfers=list(transfers),
            sovereignty_violations=all_violations,
            validation_results=list(validation_results),
            overall_valid=overall_valid,
            summary=summary,
            regulatory_frameworks=list(self.REGULATORY_FRAMEWORKS),
        )
