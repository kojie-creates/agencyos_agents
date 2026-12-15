"""WQ-UNI-3445: tests for verify_subagent_claims CLI + pure functions."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from tools.dispatch.verify_subagent_claims import (
    build_verdict,
    compute_fabrication_warning,
    detect_completion_language,
    extract_claimed_paths,
    parse_payload,
    verify_files_exist,
)


# ---------------------------------------------------------------------------
# Pure-function tests
# ---------------------------------------------------------------------------


def test_extract_claimed_paths_windows_absolute():
    text = r"Created C:\Users\felix\Desktop\Orin\tools\dispatch\foo.py today."
    paths = extract_claimed_paths(text)
    assert any("foo.py" in p for p in paths)


def test_extract_claimed_paths_posix_absolute():
    text = "Wrote /Users/felix/Desktop/proj/bar.py and /home/x/y/baz.md."
    paths = extract_claimed_paths(text)
    assert any("bar.py" in p for p in paths)
    assert any("baz.md" in p for p in paths)


def test_extract_claimed_paths_repo_relative():
    text = "Modified tools/dispatch/verify.py and tests/dispatch/test_x.py."
    paths = extract_claimed_paths(text)
    joined = " ".join(paths)
    assert "verify.py" in joined
    assert "test_x.py" in joined


def test_extract_claimed_paths_dedupe_and_strip_punctuation():
    text = "See `tools/dispatch/a.py`, tools/dispatch/a.py."
    paths = extract_claimed_paths(text)
    cleaned = [p for p in paths if p.endswith("a.py")]
    # dedup means only one entry should remain after normalization
    assert len(cleaned) == 1


def test_extract_claimed_paths_ignores_prose_without_paths():
    text = "Implementation complete. All tests passed."
    assert extract_claimed_paths(text) == []


@pytest.mark.parametrize(
    "phrase",
    [
        "Implementation complete.",
        "task is done",
        "feature implemented",
        "all tests passed",
        "shipped to main",
        "work is finished",
    ],
)
def test_detect_completion_language_hits(phrase):
    assert detect_completion_language(phrase) is True


def test_detect_completion_language_miss_on_neutral_prose():
    assert detect_completion_language("I am still investigating the issue.") is False


def test_compute_fabrication_warning_tool_uses_zero_with_completion():
    fab, reason = compute_fabrication_warning("Task complete.", 0)
    assert fab is True
    assert reason is not None


def test_compute_fabrication_warning_tool_uses_zero_no_completion():
    fab, reason = compute_fabrication_warning("Still working.", 0)
    assert fab is False
    assert reason is None


def test_compute_fabrication_warning_tool_uses_positive():
    fab, _ = compute_fabrication_warning("Implementation complete.", 5)
    assert fab is False


def test_compute_fabrication_warning_tool_uses_none():
    fab, _ = compute_fabrication_warning("Complete.", None)
    assert fab is False


def test_verify_files_exist_all_present(tmp_path):
    f1 = tmp_path / "a.txt"
    f2 = tmp_path / "b.txt"
    f1.write_text("x")
    f2.write_text("y")
    missing = verify_files_exist([str(f1), str(f2)], str(tmp_path))
    assert missing == []


def test_verify_files_exist_one_missing(tmp_path):
    f1 = tmp_path / "exists.txt"
    f1.write_text("x")
    missing = verify_files_exist([str(f1), str(tmp_path / "ghost.txt")], str(tmp_path))
    assert len(missing) == 1
    assert "ghost.txt" in missing[0]


def test_parse_payload_structured():
    shape, parsed = parse_payload('{"text": "hi", "usage": {"tool_uses": 3}}')
    assert shape == "structured"
    assert parsed["usage"]["tool_uses"] == 3


def test_parse_payload_unstructured_plain_text():
    shape, parsed = parse_payload("just some prose, not JSON")
    assert shape == "unstructured"
    assert parsed is None


# ---------------------------------------------------------------------------
# REQ-005 scenario matrix
# ---------------------------------------------------------------------------


def test_scenario_s1_clean_structured_all_present(tmp_path):
    f = tmp_path / "deliverable.py"
    f.write_text("# ok\n")
    payload = {
        "text": "Wrote the file.",
        "usage": {"tool_uses": 5},
        "files_created": [str(f)],
    }
    raw = json.dumps(payload)
    shape, parsed = parse_payload(raw)
    verdict = build_verdict(shape, parsed, raw, str(tmp_path))
    assert verdict["verdict"] == "pass"
    assert verdict["fabrication_warning"] is False
    assert verdict["missing_files"] == []


def test_scenario_s2_fabrication_signal(tmp_path):
    f = tmp_path / "ok.py"
    f.write_text("# ok\n")
    payload = {
        "text": "Implementation complete. All tests passed.",
        "usage": {"tool_uses": 0},
        "files_created": [str(f)],
    }
    raw = json.dumps(payload)
    shape, parsed = parse_payload(raw)
    verdict = build_verdict(shape, parsed, raw, str(tmp_path))
    assert verdict["verdict"] == "fail"
    assert verdict["fabrication_warning"] is True


def test_scenario_s3_files_missing(tmp_path):
    payload = {
        "text": "Implementation complete.",
        "usage": {"tool_uses": 12},
        "files_created": [str(tmp_path / "ghost.py")],
    }
    raw = json.dumps(payload)
    shape, parsed = parse_payload(raw)
    verdict = build_verdict(shape, parsed, raw, str(tmp_path))
    assert verdict["verdict"] == "fail"
    assert verdict["fabrication_warning"] is False
    assert len(verdict["missing_files"]) == 1


def test_scenario_s4_completion_with_positive_tool_uses(tmp_path):
    f = tmp_path / "real.py"
    f.write_text("# real\n")
    payload = {
        "text": "Implementation complete.",
        "usage": {"tool_uses": 7},
        "files_created": [str(f)],
    }
    raw = json.dumps(payload)
    shape, parsed = parse_payload(raw)
    verdict = build_verdict(shape, parsed, raw, str(tmp_path))
    assert verdict["verdict"] == "pass"
    assert verdict["fabrication_warning"] is False


def test_scenario_s5_plain_text_unstructured(tmp_path):
    raw = "Just a plain text result. No JSON. No paths."
    shape, parsed = parse_payload(raw)
    assert shape == "unstructured"
    verdict = build_verdict(shape, parsed, raw, str(tmp_path))
    assert verdict["verdict"] == "pass"
    assert verdict["fabrication_warning"] is False
    assert verdict["tool_uses"] is None


# ---------------------------------------------------------------------------
# CLI integration (subprocess smoke)
# ---------------------------------------------------------------------------


_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_CLI = os.path.join(_REPO_ROOT, "tools", "dispatch", "verify_subagent_claims.py")


def test_main_cli_pass(tmp_path):
    f = tmp_path / "x.py"
    f.write_text("x")
    fixture = tmp_path / "in.json"
    fixture.write_text(
        json.dumps(
            {
                "text": "wrote file",
                "usage": {"tool_uses": 3},
                "files_created": [str(f)],
            }
        )
    )
    proc = subprocess.run(
        [sys.executable, _CLI, "--input", str(fixture), "--quiet"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["verdict"] == "pass"


def test_main_cli_fail_missing(tmp_path):
    fixture = tmp_path / "in.json"
    fixture.write_text(
        json.dumps(
            {
                "text": "complete",
                "usage": {"tool_uses": 1},
                "files_created": [str(tmp_path / "ghost.py")],
            }
        )
    )
    proc = subprocess.run(
        [sys.executable, _CLI, "--input", str(fixture), "--quiet"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert data["verdict"] == "fail"
