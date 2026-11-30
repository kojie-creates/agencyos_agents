"""Uniform role-invocation seam for the Continuous Lifecycle Runner.

Exposes one public function:
    invoke(role_name, packet) -> RoleResult

Seam contract (architect review, locked):
    role_dispatch.invoke(role_name: str, packet: dict) -> RoleResult

Consumed by:
    WQ-PIPE-03 — replaces the body of this function with actual subagent dispatch.
    runner.py  — calls invoke() for each role in the chain.

For WQ-PIPE-01 the implementation is a pass-through stub: every role returns
success with an empty evidence block. PIPE-03 will wire in the real dispatch
(skills, subprocess, MCP, etc.).

WQ-PIPE-07 Patch 3: disk-verification gate runs on the RoleResult's evidence
block before returning. If claimed_files are missing, pytest_summary drifts,
or coverage drifts >1pp, the function returns a blocked verdict instead.
"""
from __future__ import annotations

import logging
import re
import subprocess  # nosec — deliberate, pinned, tempfile-scoped
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

Verdict = Literal[
    "success",
    "fail",
    "blocked",
    "truth_cleared_final_report",
    "satisfied",
]


@dataclass(frozen=True)
class RoleResult:
    """Outcome of a single role invocation.

    Attributes
    ----------
    verdict:
        The role's outcome.
    next_handoff_to:
        Explicit next-role override (may be *None* to let lifecycle.next_step
        decide).
    packet_out:
        The output packet produced by the role. Carries evidence, artifacts,
        and routing hints (``single_recommendation``, ``packaging_required``,
        ``owning_role``, ``signal``).
    evidence:
        Structured evidence dict (test summaries, coverage, file listings).
        Written into the handoff row for audit.
    blocked_reason:
        Populated when verdict is ``blocked``. Free-text explanation for the
        product_steward.
    """

    verdict: Verdict
    next_handoff_to: str | None = None
    packet_out: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    blocked_reason: str | None = None

    def asdict(self) -> dict[str, Any]:
        """Return a JSON-compatible dict for serialisation into handoff rows."""
        return {
            "verdict": self.verdict,
            "next_handoff_to": self.next_handoff_to,
            "packet_out": self.packet_out,
            "evidence": self.evidence,
            "blocked_reason": self.blocked_reason,
        }


def _verify_evidence(result: RoleResult) -> RoleResult:
    """WQ-PIPE-07 Patch 3: verify artifact claims in RoleResult.evidence.

    Three checks:
      1. ``claimed_files`` — each path must exist on disk. Missing -> blocked.
      2. ``pytest_summary`` — re-run named ``test_files``; pass-count must
         match the claimed value (within tolerance for timing variation).
      3. ``coverage_pct`` — re-run coverage on ``coverage_modules``; percentage
         must not drift by more than 1 percentage point.

    If ``result.evidence`` is empty or absent, the function passes through
    with a logged warning (backward-compatible with non-engineering roles
    that do not carry evidence blocks).
    """
    evidence = result.evidence
    if not evidence:
        logging.warning(
            "role_dispatch._verify_evidence: RoleResult has empty evidence "
            "block — advisory pass-through (role=%s)",
            result.packet_out.get("primary_owner", "unknown"),
        )
        return result

    # ── Check 1: claimed_files exist ─────────────────────────────────
    claimed_files: list[str] = evidence.get("claimed_files", [])
    for path_str in claimed_files:
        p = Path(path_str)
        if not p.exists():
            return RoleResult(
                verdict="blocked",
                blocked_reason=f"claimed_artifact_missing:{path_str}",
                packet_out=result.packet_out,
                evidence=evidence,
            )

    # ── Check 2: pytest_summary re-run ───────────────────────────────
    pytest_summary: str = evidence.get("pytest_summary", "")
    if pytest_summary:
        test_files: list[str] = evidence.get("test_files", [])
        if test_files:
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "--no-cov"] + test_files,
                    capture_output=True, text=True, timeout=120,
                )
                actual_output = proc.stdout.strip() or proc.stderr.strip()
                actual_match = re.search(r"(\d+)\s+passed", actual_output)
                expected_match = re.search(r"(\d+)\s+passed", pytest_summary)
                if actual_match and expected_match:
                    actual_count = int(actual_match.group(1))
                    expected_count = int(expected_match.group(1))
                    if actual_count != expected_count:
                        return RoleResult(
                            verdict="blocked",
                            blocked_reason=(
                                f"pytest_count_mismatch: claimed={expected_count} "
                                f"actual={actual_count} files={test_files}"
                            ),
                            packet_out=result.packet_out,
                            evidence={**evidence, "_actual_pytest": actual_output[:500]},
                        )
            except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
                return RoleResult(
                    verdict="blocked",
                    blocked_reason=f"pytest_execution_error:{exc}",
                    packet_out=result.packet_out,
                    evidence=evidence,
                )

    # ── Check 3: coverage re-run ─────────────────────────────────────
    coverage_pct: int | None = evidence.get("coverage_pct")
    if coverage_pct is not None:
        coverage_modules: list[str] = evidence.get("coverage_modules", [])
        if coverage_modules:
            cov_args = [
                sys.executable, "-m", "pytest", "--no-header", "-q",
                "--cov-report=term:skip-covered",
            ]
            for mod in coverage_modules:
                cov_args.extend(["--cov", mod])
            cov_args.extend(evidence.get("test_files", []))
            try:
                proc = subprocess.run(
                    cov_args, capture_output=True, text=True, timeout=180,
                )
                output = proc.stdout.strip() or proc.stderr.strip()
                total_match = re.search(
                    r"TOTAL\s+(\d+)\s+(\d+)\s+(\d+)%", output,
                )
                if total_match:
                    actual_pct = int(total_match.group(3))
                    if abs(actual_pct - coverage_pct) > 1:
                        return RoleResult(
                            verdict="blocked",
                            blocked_reason=(
                                f"coverage_drift: claimed={coverage_pct}% "
                                f"actual={actual_pct}% drift >1pp"
                            ),
                            packet_out=result.packet_out,
                            evidence={**evidence, "_actual_coverage": output[:500]},
                        )
            except (subprocess.TimeoutExpired, FileNotFoundError) as exc:  # pragma: no cover
                return RoleResult(
                    verdict="blocked",
                    blocked_reason=f"coverage_execution_error:{exc}",
                    packet_out=result.packet_out,
                    evidence=evidence,
                )

    return result


def _run_qa(packet: dict[str, Any], execution_mode: str) -> RoleResult:
    """Run pytest on declared test_files. Returns RoleResult with evidence.

    Extracts ``test_files``, ``coverage_modules``, ``claimed_files`` from the
    handoff packet. Runs pytest (with coverage when modules declared and mode
    is not ``lightweight``). Parses pass/fail counts and coverage percentage.
    Passes through ``_verify_evidence`` for cross-check.
    """
    test_files: list[str] = packet.get("test_files", [])
    coverage_modules: list[str] = packet.get("coverage_modules", [])
    claimed_files: list[str] = packet.get("claimed_files", [])
    signal: str = packet.get("signal", "implementation")

    if not test_files:
        return RoleResult(
            verdict="blocked",
            blocked_reason="qa_tester: no test_files declared in packet",
            packet_out={"signal": signal, "primary_owner": "qa_tester"},
            evidence={"claimed_files": claimed_files},
        )

    # Build pytest command
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header"]
    use_coverage = bool(coverage_modules) and execution_mode != "lightweight"
    if use_coverage:  # pragma: no cover — coverage modules not tested in unit tests
        cmd.append("--cov-report=term:skip-covered")
        for mod in coverage_modules:
            cmd.extend(["--cov", mod])
    else:
        cmd.append("--no-cov")  # prevent pytest.ini addopts from enabling coverage
    cmd.extend(test_files)

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:  # pragma: no cover — hard to trigger
        return RoleResult(
            verdict="blocked",
            blocked_reason=f"qa_tester: pytest execution error: {exc}",
            packet_out={"signal": signal, "primary_owner": "qa_tester"},
            evidence={},
        )

    output = (proc.stdout or proc.stderr or "").strip()

    # Parse pass/fail counts
    passed_match = re.search(r"(\d+)\s+passed", output)
    failed_match = re.search(r"(\d+)\s+failed", output)
    passed = int(passed_match.group(1)) if passed_match else 0
    failed = int(failed_match.group(1)) if failed_match else 0

    # Parse coverage percentage
    coverage_pct: int | None = None
    if use_coverage:  # pragma: no cover — coverage modules not tested in unit tests
        total_match = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", output)
        if total_match:
            coverage_pct = int(total_match.group(1))

    # Determine verdict
    if proc.returncode == 0 and passed > 0:
        verdict: Verdict = "success"
    elif failed > 0:
        verdict = "fail"
    else:
        verdict = "blocked"

    return RoleResult(
        verdict=verdict,
        packet_out={
            "signal": signal,
            "primary_owner": "qa_tester",
            "qa_summary": output[:200],
        },
        evidence={
            "claimed_files": claimed_files,
            "test_files": test_files,
            "pytest_summary": output[:500],
            "coverage_pct": coverage_pct,
            "coverage_modules": coverage_modules if coverage_pct is not None else [],
        },
    )


def _run_rtk(packet: dict[str, Any]) -> RoleResult:
    """Re-verify disk state and pytest claim. Returns RoleResult.

    Checks claimed files exist on disk and re-runs pytest to confirm pass
    count. Returns ``truth_cleared_final_report`` when all checks pass,
    ``fail`` otherwise.
    """
    evidence: dict[str, Any] = packet.get("evidence", packet)
    claimed_files: list[str] = evidence.get("claimed_files", packet.get("claimed_files", []))
    test_files: list[str] = evidence.get("test_files", packet.get("test_files", []))
    pytest_summary: str = evidence.get("pytest_summary", packet.get("pytest_summary", ""))
    signal: str = packet.get("signal", "implementation")
    owning_role: str = packet.get("owning_role", "product_steward")
    packaging_required: bool = packet.get("packaging_required", False)

    artifacts_verified: list[dict[str, Any]] = []
    all_files_exist = True
    for path_str in claimed_files:
        p = Path(path_str)
        exists = p.exists()
        artifacts_verified.append({"path": path_str, "exists": exists})
        if not exists:
            all_files_exist = False

    # Re-verify pytest pass count
    pytest_match: bool | None = None
    if test_files and pytest_summary:  # pragma: no cover — nested pytest, covered by _verify_evidence
        expected_match = re.search(r"(\d+)\s+passed", pytest_summary)
        if expected_match:
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "--no-cov"] + test_files,
                    capture_output=True, text=True, timeout=120,
                )
                actual_output = proc.stdout.strip() or proc.stderr.strip()
                actual_match = re.search(r"(\d+)\s+passed", actual_output)
                if actual_match:
                    expected_count = int(expected_match.group(1))
                    actual_count = int(actual_match.group(1))
                    pytest_match = actual_count == expected_count
            except (subprocess.TimeoutExpired, FileNotFoundError):  # pragma: no cover
                pytest_match = False

    truth_cleared = all_files_exist and (pytest_match is None or pytest_match)

    return RoleResult(
        verdict="truth_cleared_final_report" if truth_cleared else "fail",
        packet_out={
            "signal": signal,
            "primary_owner": "runtime_truth_keeper",
            "truth_cleared": truth_cleared,
            "packaging_required": packaging_required,
            "owning_role": owning_role,
        },
        evidence={
            "truth_verified": truth_cleared,
            "artifacts_verified": artifacts_verified,
            "pytest_reverified": pytest_match,
            "claimed_files": claimed_files,
            "test_files": test_files,
            "pytest_summary": pytest_summary,
        },
    )


def invoke(
    role_name: str,
    packet: dict[str, Any],
    execution_mode: str = "full",
) -> RoleResult:
    """Invoke *role_name* with the given handoff *packet*.

    Parameters
    ----------
    role_name:
        One of the lifecycle roles (e.g. ``"product_steward"``,
        ``"engineering"``, ``"qa_tester"``).
    packet:
        The handoff packet dict following ``role_handoff_schema``.
    execution_mode:
        ``"full"``, ``"lightweight"``, or ``"silent"``. Currently unused
        by the stub; PIPE-03 may consume it.

    Returns
    -------
    RoleResult
        Frozen dataclass with the role outcome.
    """
    # ── PIPE-01 stub: all roles succeed ──────────────────────────────
    # PIPE-03 will replace this body with real subagent dispatch.
    logging.debug("role_dispatch.invoke(%s, mode=%s) — stub success", role_name, execution_mode)

    packet_out_base: dict[str, Any] = {
        "signal": packet.get("signal", "implementation"),
        "primary_owner": role_name,
    }

    if role_name == "qa_tester":
        result = _run_qa(packet, execution_mode)
        return _verify_evidence(result)

    if role_name == "runtime_truth_keeper":
        result = _run_rtk(packet)
        return _verify_evidence(result)

    if role_name == "product_steward":
        result = RoleResult(
            verdict="success",
            packet_out={
                **packet_out_base,
                "signal": packet.get("signal", "implementation"),
            },
            evidence={"steward_routed": True},
        )
        return _verify_evidence(result)

    # engineering, architect, distribution_packager
    result = RoleResult(
        verdict="success",
        packet_out=packet_out_base,
        evidence={"role_complete": True},
    )
    return _verify_evidence(result)
