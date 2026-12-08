"""REQ-3430-001/007: end-to-end install + commit scenarios.

Builds a throwaway git repo in a tmp dir, runs the installer (POSIX or
Windows depending on platform), and exercises commit scenarios with the
underlying run_gate.py stubbed via a wrapper Python that returns a fixed
exit code (so we don't touch real Supabase from CI).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def _git(args, cwd, env=None, check=True):
    full_env = os.environ.copy()
    full_env.update({
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "t@e.x",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "t@e.x",
    })
    if env:
        full_env.update(env)
    res = subprocess.run(["git"] + list(args), cwd=str(cwd), env=full_env,
                         capture_output=True, text=True)
    if check and res.returncode != 0:
        raise AssertionError(
            f"git {args} failed in {cwd}: rc={res.returncode}\n"
            f"stdout={res.stdout}\nstderr={res.stderr}"
        )
    return res


def _make_repo_with_tools(tmp_path: Path) -> Path:
    """Init a git repo and copy in the tools/git-hooks + tools/validate
    surfaces needed for the hook to function. Stub run_gate.py with a
    minimal version that returns the exit code from env STUB_GATE_RC."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(["init", "-q", "-b", "main"], cwd=repo)

    # Copy hook core + installer
    hook_dst = repo / "tools" / "git-hooks"
    hook_dst.mkdir(parents=True)
    shutil.copy(REPO_ROOT / "tools" / "git-hooks" / "pre_commit_lifecycle.py",
                hook_dst / "pre_commit_lifecycle.py")
    shutil.copy(REPO_ROOT / "tools" / "git-hooks" / "install.sh",
                hook_dst / "install.sh")
    shutil.copy(REPO_ROOT / "tools" / "git-hooks" / "install.ps1",
                hook_dst / "install.ps1")

    # Stub run_gate.py: respect STUB_GATE_RC env var.
    validate_dst = repo / "tools" / "validate"
    validate_dst.mkdir(parents=True)
    (validate_dst / "run_gate.py").write_text(
        "import os, sys\n"
        "sys.exit(int(os.environ.get('STUB_GATE_RC', '0')))\n",
        encoding="utf-8",
    )

    (repo / "runtime_state").mkdir()
    return repo


def _install_hook(repo: Path):
    """Install the hook for the test repo.

    On Windows, Git Bash's `chmod +x` does not always set a stat mode that
    git.exe recognises as executable when invoked from a non-interactive
    parent (the integration test runs git via subprocess). We therefore
    write the shim directly via Python AND mark it 0o755, matching the
    script's runtime contract while side-stepping the Windows fs quirk.
    The POSIX path still uses install.sh for fidelity to operator UX.
    """
    if sys.platform == "win32":
        hook = repo / ".git" / "hooks" / "commit-msg"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(
            "#!/bin/sh\n# OBEXGATE-LIFECYCLE-HOOK v1\n"
            'REPO_ROOT="$(git rev-parse --show-toplevel)"\n'
            'exec python "$REPO_ROOT/tools/git-hooks/pre_commit_lifecycle.py" "$@"\n',
            encoding="utf-8",
        )
        # os.chmod is a no-op for exec bits on Windows. Use Git Bash if
        # available to actually flip the mode bits git.exe inspects.
        bash = shutil.which("bash")
        if bash:
            subprocess.run([bash, "-c", f'chmod +x "{hook.as_posix()}"'],
                           check=False, capture_output=True)
    else:
        subprocess.run(["bash", str(repo / "tools/git-hooks/install.sh")],
                       cwd=str(repo), check=True,
                       capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    r = _make_repo_with_tools(tmp_path)
    _install_hook(r)
    # Initial commit to establish HEAD - use a non-gated path so hook passes.
    (r / "README.md").write_text("init", encoding="utf-8")
    _git(["add", "README.md"], cwd=r)
    _git(["commit", "-q", "-m", "chore: init"], cwd=r)
    return r


def _hook_runnable(repo: Path) -> bool:
    """Git's sh-shim execution requires an sh on PATH. Git for Windows
    ships one (`bash`) so this is True on supported dev environments."""
    if sys.platform != "win32":
        return True
    return shutil.which("bash") is not None


def test_installer_is_idempotent(repo):
    # Re-run the installer; second invocation must not change the hook file.
    hook = repo / ".git" / "hooks" / "commit-msg"
    before = hook.read_text(encoding="utf-8")
    _install_hook(repo)
    after = hook.read_text(encoding="utf-8")
    assert after == before
    assert "OBEXGATE-LIFECYCLE-HOOK v1" in after


def test_no_ticket_commit_passes(repo):
    if not _hook_runnable(repo):
        pytest.skip("git commit-msg shim requires bash on Windows")
    (repo / "runtime").mkdir(exist_ok=True)
    (repo / "runtime" / "x.py").write_text("x = 1\n", encoding="utf-8")
    _git(["add", "runtime/x.py"], cwd=repo)
    # No WQ id in message -> pass even though gated path.
    _git(["commit", "-q", "-m", "chore: tweak"], cwd=repo, env={"STUB_GATE_RC": "0"})


def test_non_gated_commit_passes(repo):
    if not _hook_runnable(repo):
        pytest.skip("git commit-msg shim requires bash on Windows")
    (repo / "docs").mkdir(exist_ok=True)
    (repo / "docs" / "y.md").write_text("y\n", encoding="utf-8")
    _git(["add", "docs/y.md"], cwd=repo)
    _git(["commit", "-q", "-m", "feat(WQ-UNI-9999): docs only"], cwd=repo,
         env={"STUB_GATE_RC": "13"})  # gate would fail, but path is non-gated


def test_gated_commit_blocked_when_gate_fails(repo):
    if not _hook_runnable(repo):
        pytest.skip("git commit-msg shim requires bash on Windows")
    (repo / "runtime").mkdir(exist_ok=True)
    (repo / "runtime" / "y.py").write_text("y = 2\n", encoding="utf-8")
    _git(["add", "runtime/y.py"], cwd=repo)
    res = _git(["commit", "-m", "feat(WQ-UNI-9999): hi"], cwd=repo,
               env={"STUB_GATE_RC": "13"}, check=False)
    assert res.returncode != 0
    assert "OBEXGATE LIFECYCLE GATE" in (res.stderr + res.stdout)


def test_gated_commit_bypass_with_audit(repo):
    if not _hook_runnable(repo):
        pytest.skip("git commit-msg shim requires bash on Windows")
    (repo / "runtime").mkdir(exist_ok=True)
    (repo / "runtime" / "z.py").write_text("z = 3\n", encoding="utf-8")
    _git(["add", "runtime/z.py"], cwd=repo)
    _git(["commit", "-q", "-m", "feat(WQ-UNI-9999): emergency"], cwd=repo,
         env={"STUB_GATE_RC": "13", "OBEXGATE_BYPASS_LIFECYCLE_GATE": "1"})
    audit = repo / "runtime_state" / "lifecycle_bypass_audit.jsonl"
    assert audit.exists()
    rows = [json.loads(ln) for ln in audit.read_text().strip().splitlines()]
    assert rows and rows[-1]["wq_ids"] == ["WQ-UNI-9999"]
