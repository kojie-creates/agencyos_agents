"""WQ-UNI-3111 Step 0 — IP boundary lint (warn-mode) tests."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LINT_SCRIPT = REPO_ROOT / "tools" / "lint" / "ip_boundary_lint.py"
ALLOWLIST = REPO_ROOT / "tools" / "lint" / "ip_boundary_allowlist.txt"


def _run_lint(extra_env=None, args=None):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    if extra_env:
        env.update(extra_env)
    cmd = [sys.executable, str(LINT_SCRIPT)]
    if args:
        cmd.extend(args)
    return subprocess.run(
        cmd, capture_output=True, text=True, env=env, cwd=str(REPO_ROOT)
    )


def test_lint_script_exists():
    assert LINT_SCRIPT.is_file()
    assert ALLOWLIST.is_file()


def test_lint_warn_mode_exits_zero():
    """Warn-mode: lint must exit 0 even if violations exist."""
    result = _run_lint()
    assert result.returncode == 0, (
        f"warn-mode must exit 0; stdout={result.stdout!r} stderr={result.stderr!r}"
    )


def test_lint_allowlist_suppresses_known_offenders():
    """Known offenders (4 seeded paths) must NOT appear as warnings."""
    result = _run_lint()
    output = (result.stdout or "") + (result.stderr or "")
    known = [
        "runtime/compliance/gdpr/art5/domain_completion.py",
        "runtime/compliance/gdpr/art5/submission_validator.py",
        "runtime/compliance/invariant/bandwidth_admission.py",
        "runtime/state/witness_bandwidth.py",
    ]
    for path in known:
        # warning lines start with "WARN" in our format; allowlisted paths must not appear in WARN lines
        warn_lines = [l for l in output.splitlines() if l.startswith("WARN")]
        for line in warn_lines:
            assert path not in line, (
                f"allowlisted path {path} surfaced as WARN: {line}"
            )


def test_lint_detects_planted_offender(tmp_path, monkeypatch):
    """When a non-allowlisted Kojie file imports runtime.evf or runtime.prism,
    lint must emit a WARN line referencing it."""
    # Plant a temporary offender in a non-enclave Kojie path
    planted = REPO_ROOT / "runtime" / "compliance" / "_3111_planted_offender.py"
    planted.write_text(
        "from src.protocols.runtime.evf.schema import EVFDomain  # planted by test\n",
        encoding="utf-8",
    )
    try:
        result = _run_lint()
        output = (result.stdout or "") + (result.stderr or "")
        assert result.returncode == 0  # still warn-mode
        # Path string normalised; accept either separator
        rel = "runtime/compliance/_3111_planted_offender.py"
        rel_win = rel.replace("/", "\\")
        assert (rel in output) or (rel_win in output), (
            f"planted offender not detected; output={output!r}"
        )
    finally:
        if planted.exists():
            planted.unlink()
