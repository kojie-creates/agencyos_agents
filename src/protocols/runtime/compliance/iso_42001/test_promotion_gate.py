"""Tests for ISO 42001 Promotion Gate (WQ-UNI-3535)."""

from __future__ import annotations

from src.protocols.runtime.compliance.iso_42001.promotion_gate import (
    GateFinding,
    GateResult,
    PromotionGate,
    REPO_ROOT,
    run_promotion_gate,
)
from src.protocols.runtime.compliance.iso_42001.requirement_matrix import ApplicabilityRegister


def test_gate_instantiation() -> None:
    gate = PromotionGate()
    assert gate._matrix is not None
    assert gate._root == REPO_ROOT


def test_gate_accepts_custom_matrix() -> None:
    custom = ApplicabilityRegister()
    gate = PromotionGate(matrix=custom)
    assert gate._matrix is custom


def test_gate_result_defaults() -> None:
    result = GateResult()
    assert result.gate_name == "iso_42001_promotion_gate"
    assert result.passed is False
    assert result.gate_ready is False
    assert result.findings == []
    assert result.rationale == ""


def test_gate_result_to_dict() -> None:
    result = GateResult(
        passed=True,
        findings=[GateFinding(check_name="test", passed=True, detail="ok")],
        rationale="all good",
    )
    d = result.to_dict()
    assert d["passed"] is True
    assert d["gate_name"] == "iso_42001_promotion_gate"
    assert len(d["findings"]) == 1


def test_gate_returns_structured_result() -> None:
    gate = PromotionGate()
    result = gate.run()
    assert isinstance(result, GateResult)
    assert result.gate_name == "iso_42001_promotion_gate"
    assert result.gate_ready is False
    assert len(result.findings) == 6


def test_gate_finds_all_six_checks() -> None:
    gate = PromotionGate()
    result = gate.run()
    check_names = {f.check_name for f in result.findings}
    expected = {
        "clause_4_10_no_gaps",
        "evidence_files_exist",
        "no_certification_claims",
        "matrix_honesty",
        "engine_wiring",
        "workflow_engines",
    }
    assert check_names == expected


def test_gate_honest_about_gaps() -> None:
    gate = PromotionGate()
    result = gate.run()
    # All clauses 4-10 now have coverage (10.1 promoted from GAP to DOCUMENTED)
    gaps_finding = [f for f in result.findings if f.check_name == "clause_4_10_no_gaps"][0]
    assert gaps_finding.passed is True
    assert "All clauses 4-10 have coverage" in gaps_finding.detail


def test_evidence_files_check_passes_for_real_matrix() -> None:
    gate = PromotionGate()
    result = gate.run()
    ev = [f for f in result.findings if f.check_name == "evidence_files_exist"][0]
    assert ev.passed is True


def test_no_certification_claims_passes() -> None:
    gate = PromotionGate()
    result = gate.run()
    nc = [f for f in result.findings if f.check_name == "no_certification_claims"][0]
    assert nc.passed is True


def test_matrix_honesty_passes() -> None:
    gate = PromotionGate()
    result = gate.run()
    mh = [f for f in result.findings if f.check_name == "matrix_honesty"][0]
    assert mh.passed is True


def test_engine_wiring_passes() -> None:
    gate = PromotionGate()
    result = gate.run()
    ew = [f for f in result.findings if f.check_name == "engine_wiring"][0]
    assert ew.passed is True


def test_workflow_engines_passes() -> None:
    gate = PromotionGate()
    result = gate.run()
    we = [f for f in result.findings if f.check_name == "workflow_engines"][0]
    assert we.passed is True


def test_convenience_function_works() -> None:
    result = run_promotion_gate()
    assert isinstance(result, GateResult)
    assert len(result.findings) == 6


def test_gate_run_and_report_returns_string() -> None:
    gate = PromotionGate()
    report = gate.run_and_report()
    assert isinstance(report, str)
    assert "ISO 42001 Promotion Gate" in report
    assert "PASS" in report or "FAIL" in report


def test_gate_result_rationale_set_on_fail() -> None:
    gate = PromotionGate()
    result = gate.run()
    assert len(result.rationale) > 0
    assert "gate ready" in result.rationale.lower()
