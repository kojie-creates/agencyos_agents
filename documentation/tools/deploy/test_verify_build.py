"""Tests for tools/deploy/verify_build.py"""
import subprocess
import sys
from pathlib import Path
import pytest

SCRIPT = Path(__file__).resolve().parent / "verify_build.py"


def run_verify(project_root: Path, *extra_args: str):
    """Run verify_build.py with --project-root pointing to an isolated tmpdir."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--project-root", str(project_root)] + list(extra_args),
        capture_output=True,
        text=True,
    )


def test_verify_build_no_runpacks_dir(tmp_path):
    """When distributions/runpacks/ does not exist, exit code 2."""
    result = run_verify(tmp_path)
    assert result.returncode == 2
    assert "does not exist" in (result.stdout + result.stderr)


def test_verify_build_empty_runpacks_dir(tmp_path):
    """When distributions/runpacks/ exists but is empty, exit code 3."""
    runpacks = tmp_path / "distributions" / "runpacks"
    runpacks.mkdir(parents=True)
    result = run_verify(tmp_path)
    assert result.returncode == 3
    assert "empty" in (result.stdout + result.stderr)


def test_verify_build_single_pack_missing(tmp_path):
    """--pack with non-existent runpack exits 1."""
    runpacks = tmp_path / "distributions" / "runpacks"
    runpacks.mkdir(parents=True)
    (runpacks / "test_pack").mkdir()
    result = run_verify(tmp_path, "--pack", "nonexistent_pack")
    assert result.returncode == 1


def test_verify_build_valid_runpack(tmp_path):
    """Valid runpack with .py files passes verification."""
    runpacks = tmp_path / "distributions" / "runpacks"
    runpacks.mkdir(parents=True)
    rp = runpacks / "v1_test_runpack"
    rp.mkdir()
    (rp / "__init__.py").write_text("# test")
    (rp / "main.py").write_text("print('hello')")
    result = run_verify(tmp_path)
    assert result.returncode == 0
    assert "PASS" in result.stdout
    assert "commit:" in result.stdout


def test_verify_build_empty_file_detected(tmp_path):
    """Runpack with an empty file fails verification."""
    runpacks = tmp_path / "distributions" / "runpacks"
    runpacks.mkdir(parents=True)
    rp = runpacks / "v1_broken_runpack"
    rp.mkdir()
    (rp / "__init__.py").write_text("")
    (rp / "main.py").write_text("print('ok')")
    result = run_verify(tmp_path)
    assert result.returncode == 1
    assert "empty file" in result.stdout


def test_verify_build_no_py_files(tmp_path):
    """Runpack with no .py files fails verification."""
    runpacks = tmp_path / "distributions" / "runpacks"
    runpacks.mkdir(parents=True)
    rp = runpacks / "v1_txt_only"
    rp.mkdir()
    (rp / "readme.md").write_text("hello")
    result = run_verify(tmp_path)
    assert result.returncode == 1
    assert "no .py files" in result.stdout
