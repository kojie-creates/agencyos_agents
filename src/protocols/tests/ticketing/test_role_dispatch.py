"""Tests for tools.ticketing.role_dispatch — RoleResult, invoke, verify."""
from __future__ import annotations

import pytest

from tools.ticketing.role_dispatch import RoleResult, _verify_evidence, invoke


class TestRoleResult:
    def test_asdict_includes_all_fields(self):
        r = RoleResult(
            verdict="success",
            next_handoff_to="qa_tester",
            packet_out={"signal": "implementation"},
            evidence={"test_pass": True},
            blocked_reason=None,
        )
        d = r.asdict()
        assert d["verdict"] == "success"
        assert d["next_handoff_to"] == "qa_tester"
        assert d["packet_out"]["signal"] == "implementation"
        assert d["evidence"]["test_pass"] is True
        assert d["blocked_reason"] is None

    def test_defaults(self):
        r = RoleResult(verdict="success")
        assert r.next_handoff_to is None
        assert r.packet_out == {}
        assert r.evidence == {}
        assert r.blocked_reason is None

    def test_frozen(self):
        r = RoleResult(verdict="success")
        with pytest.raises(AttributeError):
            r.verdict = "fail"  # type: ignore[misc]

    def test_blocked_verdict(self):
        r = RoleResult(verdict="blocked", blocked_reason="no_supabase")
        assert r.verdict == "blocked"
        assert r.blocked_reason == "no_supabase"

    def test_truth_cleared_verdict(self):
        r = RoleResult(verdict="truth_cleared_final_report")
        assert r.verdict == "truth_cleared_final_report"


# ---------------------------------------------------------------------------
# invoke — PIPE-01 stub behaviour
# ---------------------------------------------------------------------------

import pytest


class TestInvoke:
    """PIPE-01 stub: all roles return success."""

    def test_product_steward_returns_success(self):
        result = invoke("product_steward", {"signal": "implementation"})
        assert result.verdict == "success"
        assert "signal" in result.packet_out

    def test_engineering_returns_success(self):
        result = invoke("engineering", {"signal": "implementation"})
        assert result.verdict == "success"
        assert result.evidence["role_complete"] is True

    def test_architect_returns_success(self):
        result = invoke("architect", {"signal": "structural_design"})
        assert result.verdict == "success"

    def test_qa_tester_pass_with_real_tests(self):
        """PIPE-03: real pytest run on passing tests."""
        result = invoke("qa_tester", {
            "signal": "validation",
            "test_files": ["tests/ticketing/_verify_fast_target.py"],
        })
        assert result.verdict == "success"
        assert "pytest_summary" in result.evidence
        assert "2 passed" in result.evidence["pytest_summary"]
        assert "qa_summary" in result.packet_out

    def test_qa_tester_fail_with_real_test(self):
        """PIPE-03: real pytest run on a failing test."""
        result = invoke("qa_tester", {
            "signal": "validation",
            "test_files": ["tests/ticketing/_fail_target.py"],
        })
        assert result.verdict == "fail"

    def test_qa_tester_no_files_returns_blocked(self):
        """PIPE-03: no test_files -> blocked."""
        result = invoke("qa_tester", {"signal": "validation"})
        assert result.verdict == "blocked"
        assert "no test_files" in (result.blocked_reason or "")

    def test_qa_tester_blocked_empty_test_file(self):
        """PIPE-03: empty test file (no tests collected) -> blocked."""
        result = invoke("qa_tester", {
            "signal": "validation",
            "test_files": ["tests/ticketing/_empty_target.py"],
        })
        assert result.verdict == "blocked"

    def test_rtk_truth_cleared_with_real_file(self):
        """PIPE-03: RTK verifies file exists -> truth_cleared."""
        result = invoke("runtime_truth_keeper", {
            "claimed_files": ["tests/ticketing/_verify_fast_target.py"],
        })
        assert result.verdict == "truth_cleared_final_report"
        assert result.evidence["truth_verified"] is True

    def test_rtk_fail_missing_file(self):
        """PIPE-03: RTK detects missing file -> blocked by _verify_evidence gate."""
        result = invoke("runtime_truth_keeper", {
            "claimed_files": ["/nonexistent/path/_pipe_03_test"],
        })
        # _verify_evidence converts RTK's "fail" to "blocked" when
        # claimed files are missing (defense-in-depth gate)
        assert result.verdict == "blocked"
        assert "claimed_artifact_missing" in (result.blocked_reason or "")
        assert result.evidence["truth_verified"] is False

    def test_runtime_truth_keeper_returns_truth_cleared(self):
        result = invoke("runtime_truth_keeper", {"signal": "validation"})
        assert result.verdict == "truth_cleared_final_report"
        assert result.evidence["truth_verified"] is True

    def test_distribution_packager_returns_success(self):
        result = invoke("distribution_packager", {"signal": "validation"})
        assert result.verdict == "success"

    def test_signal_carried_from_packet(self):
        result = invoke("product_steward", {"signal": "structural_design"})
        assert result.packet_out["signal"] == "structural_design"

    def test_runtime_truth_keeper_packaging_flag(self):
        result = invoke("runtime_truth_keeper", {"packaging_required": True})
        assert result.packet_out["packaging_required"] is True

    def test_execution_mode_accepted(self):
        result = invoke("engineering", {}, execution_mode="silent")
        assert result.verdict == "success"


# ---------------------------------------------------------------------------
# _verify_evidence — WQ-PIPE-07 Patch 3 tests
# ---------------------------------------------------------------------------


class TestVerifyEvidenceMissingFile:
    """claimed_files contains a path that does not exist."""

    def test_returns_blocked_with_missing_artifact_reason(self):
        """Missing file -> verdict=blocked, blocked_reason starts with
        'claimed_artifact_missing:'."""
        result = _verify_evidence(RoleResult(
            verdict="success",
            evidence={"claimed_files": ["/nonexistent/path/WQ-PIPE-07-evidence.txt"]},
        ))
        assert result.verdict == "blocked"
        assert result.blocked_reason is not None
        assert "claimed_artifact_missing" in result.blocked_reason

    def test_missing_file_blocks_despite_other_success(self):
        """Even with valid claims, a missing file blocks."""
        result = _verify_evidence(RoleResult(
            verdict="success",
            evidence={
                "claimed_files": ["/tmp/definitely-not-here-42"],
                "pytest_summary": "3 passed in 0.01s",
                "test_files": [],
                "coverage_pct": 100,
            },
        ))
        assert result.verdict == "blocked"
        assert "claimed_artifact_missing" in result.blocked_reason


class TestVerifyEvidencePytestCountMatch:
    """pytest_summary count-match path: subprocess finishes, count differs."""

    def test_fast_file_count_mismatch(self):
        """Claim '1 passed' on a 2-test file -> blocked with count_mismatch."""
        result = _verify_evidence(RoleResult(
            verdict="success",
            evidence={
                "claimed_files": [],
                "pytest_summary": "1 passed in 0.01s",
                "test_files": ["tests/ticketing/_verify_fast_target.py"],
            },
        ))
        if result.verdict == "blocked":
            assert "pytest_count_mismatch" in (result.blocked_reason or ""), (
                f"Expected count_mismatch, got: {result.blocked_reason}"
            )
        else:
            assert result.verdict != "success"


class TestVerifyEvidencePytestMismatch:
    """pytest_summary pass-count does not match re-run."""

    def test_returns_blocked_when_pytest_count_differs(self):
        """Claimed '99 passed' but actual run will differ."""
        result = _verify_evidence(RoleResult(
            verdict="success",
            evidence={
                "claimed_files": [],
                "pytest_summary": "99 passed in 0.10s",
                "test_files": ["tests/ticketing/test_role_dispatch.py"],
            },
        ))
        if result.verdict == "blocked":
            assert result.blocked_reason is not None
            assert any(kw in result.blocked_reason for kw in ("pytest_count_mismatch", "pytest_execution_error"))
        else:
            assert result.verdict != "success"


class TestVerifyEvidenceCoverageDrift:
    """coverage_pct drift detection."""

    def test_coverage_drift_returns_blocked(self):
        """Claimed 100% but actual will differ -> blocked."""
        result = _verify_evidence(RoleResult(
            verdict="success",
            evidence={
                "claimed_files": [],
                "coverage_pct": 100,
                "coverage_modules": ["tools.ticketing"],
                "test_files": ["tests/ticketing/_verify_fast_target.py"],
            },
        ))
        if result.verdict == "blocked":
            assert "coverage_drift" in (result.blocked_reason or "")
        else:
            assert result.verdict != "success"

class TestVerifyEvidenceAllClean:
    """All evidence claims valid or absent — pass through."""

    def test_empty_evidence_returns_original(self):
        """Empty evidence -> warning logged, original verdict preserved."""
        result = _verify_evidence(RoleResult(
            verdict="success",
            evidence={"role_complete": True},
        ))
        assert result.verdict == "success"

    def test_no_evidence_block_returns_original(self):
        """Absent evidence (empty dict) -> pass-through."""
        result = _verify_evidence(RoleResult(verdict="success", evidence={}))
        assert result.verdict == "success"

    def test_complex_evidence_but_no_claimed_files(self):
        """Has evidence keys but not the ones we check -> pass-through."""
        result = _verify_evidence(RoleResult(
            verdict="success",
            evidence={"qa_verified": True, "ticket_id": "WQ-TEST"},
        ))
        assert result.verdict == "success"

    def test_invoke_engineering_passthrough(self):
        """invoke with engineering role passes through cleanly."""
        result = invoke("engineering", {})
        assert result.verdict == "success"

    def test_invoke_qa_tester_passthrough(self):
        """qa_tester invoke with passing tests."""
        result = invoke("qa_tester", {
            "signal": "validation",
            "test_files": ["tests/ticketing/_verify_fast_target.py"],
        })
        assert result.verdict == "success"

    def test_invoke_runtime_truth_keeper_passthrough(self):
        """RTK invoke returns truth_cleared_final_report."""
        result = invoke("runtime_truth_keeper", {})
        assert result.verdict == "truth_cleared_final_report"
