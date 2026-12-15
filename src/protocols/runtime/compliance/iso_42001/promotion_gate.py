"""ISO 42001 Promotion Gate -- WQ-UNI-3535.

Final claim-control gate preventing ISO 42001 from being labeled
full/certification-ready unless all checks pass. Gate structure is
in place; does not itself claim certification readiness.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from src.protocols.runtime.compliance.iso_42001.requirement_matrix import (
    ApplicabilityRegister,
    ClauseStatus,
    register,
)


REPO_ROOT = Path(__file__).resolve().parents[3]

CLAUSE_4_10_IDS = {
    "4.1", "4.2", "4.3", "4.4",
    "5.1", "5.2", "5.3",
    "6.1", "6.2", "6.3",
    "7.1", "7.2", "7.3", "7.4", "7.5",
    "8.1", "8.2", "8.3", "8.4",
    "9.1", "9.2", "9.3",
    "10.1", "10.2",
}

REQUIRED_ENGINE_ATTRS = [
    "risk_assessment",
    "personnel_competence",
    "lifecycle_documentation",
    "ai_objectives",
    "change_planning",
    "impact_assessment",
    "resources",
    "communication",
    "documented_info",
    "operational_controls",
    "monitoring",
    "internal_audit",
    "management_review",
    "improvement",
]


@dataclass
class GateFinding:
    check_name: str
    passed: bool
    detail: str


@dataclass
class GateResult:
    gate_name: str = "iso_42001_promotion_gate"
    passed: bool = False
    findings: List[GateFinding] = field(default_factory=list)
    gate_ready: bool = False
    rationale: str = ""

    def to_dict(self) -> dict:
        return {
            "gate_name": self.gate_name,
            "passed": self.passed,
            "gate_ready": self.gate_ready,
            "rationale": self.rationale,
            "findings": [
                {"check": f.check_name, "passed": f.passed, "detail": f.detail}
                for f in self.findings
            ],
        }


class PromotionGate:
    """Validates prerequisites for ISO 42001 full-coverage claims.

    All checks must pass for the gate to return passed=True.
    Even when passed=True, gate_ready remains False per ticket scope --
    full certification readiness requires external audit evidence.
    """

    def __init__(
        self,
        matrix: Optional[ApplicabilityRegister] = None,
        repo_root: Optional[Path] = None,
    ) -> None:
        self._matrix = matrix or register
        self._root = repo_root or REPO_ROOT

    def run(self) -> GateResult:
        result = GateResult()
        self._check_matrix_clause_coverage(result)
        self._check_evidence_files_exist(result)
        self._check_no_certification_claims(result)
        self._check_matrix_honesty(result)
        self._check_engine_wiring(result)
        self._check_workflow_engines(result)
        result.passed = all(f.passed for f in result.findings)
        result.gate_ready = False
        if result.passed:
            result.rationale = (
                "Promotion gate structure is in place and all checks pass. "
                "Gate ready = False: full certification requires external "
                "audit evidence, not self-attestation."
            )
        else:
            failures = [f for f in result.findings if not f.passed]
            result.rationale = (
                f"Promotion gate failed: {len(failures)} check(s) did not pass. "
                "See findings for details."
            )
        return result

    def _check_matrix_clause_coverage(self, result: GateResult) -> None:
        """Verify all clauses 4-10 have at least DOCUMENTED status (no GAP)."""
        clause_map = {e.clause_id: e for e in self._matrix.entries
                      if not e.clause_id.startswith("A.")}
        gaps = []
        for cid in sorted(CLAUSE_4_10_IDS):
            entry = clause_map.get(cid)
            if entry is None:
                gaps.append(f"{cid}: missing from matrix")
            elif entry.status == ClauseStatus.GAP:
                gaps.append(f"{cid}: GAP")
        result.findings.append(GateFinding(
            check_name="clause_4_10_no_gaps",
            passed=len(gaps) == 0,
            detail=f"Clause 4-10 gaps: {gaps}" if gaps else "All clauses 4-10 have coverage",
        ))

    def _check_evidence_files_exist(self, result: GateResult) -> None:
        """Verify all DOCUMENTED/IMPLEMENTED entries have existing evidence files."""
        missing = []
        for entry in self._matrix.entries:
            if entry.status in (ClauseStatus.DOCUMENTED, ClauseStatus.IMPLEMENTED):
                if entry.evidence_path is None:
                    missing.append(f"{entry.clause_id}: evidence_path is None")
                else:
                    full_path = self._root / entry.evidence_path
                    if not full_path.exists():
                        missing.append(f"{entry.clause_id}: {entry.evidence_path} not found")
                    elif full_path.stat().st_size == 0:
                        missing.append(f"{entry.clause_id}: {entry.evidence_path} is empty")
        result.findings.append(GateFinding(
            check_name="evidence_files_exist",
            passed=len(missing) == 0,
            detail=f"Missing evidence: {missing}" if missing else "All evidence files exist and non-empty",
        ))

    def _check_no_certification_claims(self, result: GateResult) -> None:
        """Verify no entry contains certification-ready language."""
        bad = []
        for entry in self._matrix.entries:
            combined = (
                entry.notes + entry.claim_guardrail + entry.applicability_rationale
            ).lower()
            if "certification-ready" in combined or "certification_ready" in combined:
                bad.append(entry.clause_id)
        result.findings.append(GateFinding(
            check_name="no_certification_claims",
            passed=len(bad) == 0,
            detail=f"Certification claims in: {bad}" if bad else "No certification-ready language found",
        ))

    def _check_matrix_honesty(self, result: GateResult) -> None:
        """Verify matrix certification_readiness() returns honest assessment."""
        cr = self._matrix.certification_readiness()
        honest = (
            cr["certification_ready"] is False
            and cr["gap_count"] == self._matrix.summary[ClauseStatus.GAP.value]
            and cr["partial_count"] == self._matrix.summary[ClauseStatus.PARTIAL.value]
            and cr["total_entries"] == self._matrix.summary["total"]
        )
        result.findings.append(GateFinding(
            check_name="matrix_honesty",
            passed=honest,
            detail=(
                f"Matrix honest: certification_ready={cr['certification_ready']}, "
                f"gaps={cr['gap_count']}, partials={cr['partial_count']}"
                if honest
                else "Matrix certification_readiness() reports dishonestly"
            ),
        ))

    def _check_engine_wiring(self, result: GateResult) -> None:
        """Verify ISO42001Engine exposes all required sub-engines."""
        try:
            from src.protocols.runtime.compliance.iso_42001 import ISO42001Engine
            engine = ISO42001Engine()
            missing = []
            for attr in REQUIRED_ENGINE_ATTRS:
                if not hasattr(engine, attr):
                    missing.append(attr)
            result.findings.append(GateFinding(
                check_name="engine_wiring",
                passed=len(missing) == 0,
                detail=f"Missing engines: {missing}" if missing else f"All {len(REQUIRED_ENGINE_ATTRS)} sub-engines wired",
            ))
        except Exception as exc:
            result.findings.append(GateFinding(
                check_name="engine_wiring",
                passed=False,
                detail=f"Engine instantiation failed: {exc}",
            ))

    def _check_workflow_engines(self, result: GateResult) -> None:
        """Verify clause 8/9 workflow engines (operational_controls,
        monitoring, internal_audit, management_review) exist and are
        functional."""
        try:
            from src.protocols.runtime.compliance.iso_42001.operational_controls import OperationalControlsEngine
            from src.protocols.runtime.compliance.iso_42001.monitoring import MonitoringEngine
            from src.protocols.runtime.compliance.iso_42001.internal_audit import InternalAuditEngine
            from src.protocols.runtime.compliance.iso_42001.management_review import ManagementReviewEngine

            oc = OperationalControlsEngine()
            mon = MonitoringEngine()
            ia = InternalAuditEngine()
            mr = ManagementReviewEngine()

            issues = []
            if not hasattr(oc, "define_lifecycle_control"):
                issues.append("OperationalControlsEngine missing define_lifecycle_control")
            if not hasattr(mon, "define_metric"):
                issues.append("MonitoringEngine missing define_metric")
            if not hasattr(ia, "establish_audit_program"):
                issues.append("InternalAuditEngine missing establish_audit_program")
            if not hasattr(mr, "schedule_review"):
                issues.append("ManagementReviewEngine missing schedule_review")

            result.findings.append(GateFinding(
                check_name="workflow_engines",
                passed=len(issues) == 0,
                detail=f"Workflow issues: {issues}" if issues else "All clause 8/9 workflow engines functional",
            ))
        except Exception as exc:
            result.findings.append(GateFinding(
                check_name="workflow_engines",
                passed=False,
                detail=f"Workflow engine check failed: {exc}",
            ))

    def run_and_report(self) -> str:
        """Run gate and return a human-readable report string."""
        result = self.run()
        lines = [
            f"ISO 42001 Promotion Gate (WQ-UNI-3535)",
            f"Gate ready: {result.gate_ready}",
            f"Overall: {'PASS' if result.passed else 'FAIL'}",
            f"Rationale: {result.rationale}",
            "",
        ]
        for f in result.findings:
            status = "PASS" if f.passed else "FAIL"
            lines.append(f"  [{status}] {f.check_name}: {f.detail}")
        return "\n".join(lines)


def run_promotion_gate(
    matrix: Optional[ApplicabilityRegister] = None,
    repo_root: Optional[Path] = None,
) -> GateResult:
    """Convenience: run the promotion gate and return the result."""
    gate = PromotionGate(matrix=matrix, repo_root=repo_root)
    return gate.run()
