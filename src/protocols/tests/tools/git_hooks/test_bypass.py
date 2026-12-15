"""REQ-3430-005: bypass mechanism with audit JSONL."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "_hook_mod_bypass",
    REPO_ROOT / "tools" / "git-hooks" / "pre_commit_lifecycle.py",
)
_mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(_mod)  # type: ignore[union-attr]


def test_bypass_writes_audit_row(tmp_path):
    audit = tmp_path / "audit.jsonl"
    rc = _mod.bypass_with_audit(
        wq_ids=["WQ-UNI-3430"],
        staged_paths_count=3,
        commit_msg_subject="feat(WQ-UNI-3430): test",
        audit_path=audit,
    )
    assert rc == 0
    assert audit.exists()
    lines = audit.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["wq_ids"] == ["WQ-UNI-3430"]
    assert rec["staged_paths_count"] == 3
    assert rec["reason_env"] == "OBEXGATE_BYPASS_LIFECYCLE_GATE=1"
    assert rec["commit_msg_subject"] == "feat(WQ-UNI-3430): test"
    assert "ts" in rec and "user" in rec and "host" in rec


def test_bypass_appends_multiple(tmp_path):
    audit = tmp_path / "audit.jsonl"
    for _ in range(3):
        rc = _mod.bypass_with_audit(["WQ-UNI-1"], 1, "x", audit_path=audit)
        assert rc == 0
    assert len(audit.read_text(encoding="utf-8").strip().splitlines()) == 3


def test_bypass_fails_closed_on_write_error(tmp_path, capsys):
    # Use a path whose parent cannot be created (a file in place of dir).
    blocking = tmp_path / "blocker"
    blocking.write_text("x", encoding="utf-8")
    audit = blocking / "subdir" / "audit.jsonl"  # mkdir will fail
    rc = _mod.bypass_with_audit(["WQ-UNI-1"], 1, "x", audit_path=audit)
    assert rc == 1
    err = capsys.readouterr().err
    assert "BYPASS FAILED CLOSED" in err


def test_main_bypass_passes(tmp_path, monkeypatch, capsys):
    # Force the hook to see one gated staged file + a WQ id in the message,
    # then set the bypass env and ensure exit 0 with audit row.
    audit = tmp_path / "audit.jsonl"
    monkeypatch.setattr(_mod, "AUDIT_PATH", audit)
    monkeypatch.setattr(_mod, "_staged_paths", lambda: ["runtime/x.py"])
    monkeypatch.setattr(_mod, "_read_commit_msg", lambda argv: "feat(WQ-UNI-3430): x")
    monkeypatch.setattr(_mod, "_is_merge_commit", lambda: False)
    monkeypatch.setenv("OBEXGATE_BYPASS_LIFECYCLE_GATE", "1")
    rc = _mod.main([])
    assert rc == 0
    assert audit.exists()
    assert "WARNING: OBEXGATE lifecycle gate bypassed" in capsys.readouterr().err


def test_main_no_gated_paths_passes(monkeypatch):
    monkeypatch.setattr(_mod, "_staged_paths", lambda: ["docs/x.md"])
    monkeypatch.setattr(_mod, "_read_commit_msg", lambda argv: "docs: x")
    monkeypatch.setattr(_mod, "_is_merge_commit", lambda: False)
    monkeypatch.delenv("OBEXGATE_BYPASS_LIFECYCLE_GATE", raising=False)
    assert _mod.main([]) == 0


def test_main_no_wq_ids_passes(monkeypatch):
    monkeypatch.setattr(_mod, "_staged_paths", lambda: ["runtime/x.py"])
    monkeypatch.setattr(_mod, "_read_commit_msg", lambda argv: "chore: tweak")
    monkeypatch.setattr(_mod, "_is_merge_commit", lambda: False)
    monkeypatch.delenv("OBEXGATE_BYPASS_LIFECYCLE_GATE", raising=False)
    assert _mod.main([]) == 0


def test_main_merge_commit_exempt(monkeypatch):
    monkeypatch.setattr(_mod, "_is_merge_commit", lambda: True)
    # Even if everything else is bad, merge exempts.
    monkeypatch.setattr(_mod, "_staged_paths", lambda: ["runtime/x.py"])
    monkeypatch.setattr(_mod, "_read_commit_msg", lambda argv: "feat(WQ-UNI-9999): x")
    monkeypatch.delenv("OBEXGATE_BYPASS_LIFECYCLE_GATE", raising=False)
    assert _mod.main([]) == 0


def test_main_blocks_when_subprocess_nonzero(monkeypatch, capsys):
    monkeypatch.setattr(_mod, "_is_merge_commit", lambda: False)
    monkeypatch.setattr(_mod, "_staged_paths", lambda: ["runtime/x.py"])
    monkeypatch.setattr(_mod, "_read_commit_msg", lambda argv: "feat(WQ-UNI-9999): x")
    monkeypatch.delenv("OBEXGATE_BYPASS_LIFECYCLE_GATE", raising=False)
    monkeypatch.setattr(_mod, "_run_gate_subprocess", lambda wq: 10)
    rc = _mod.main([])
    assert rc == 1
    err = capsys.readouterr().err
    assert "OBEXGATE LIFECYCLE GATE" in err
    assert "WQ-UNI-9999" in err


def test_main_passes_when_subprocess_zero(monkeypatch):
    monkeypatch.setattr(_mod, "_is_merge_commit", lambda: False)
    monkeypatch.setattr(_mod, "_staged_paths", lambda: ["runtime/x.py"])
    monkeypatch.setattr(_mod, "_read_commit_msg", lambda argv: "feat(WQ-UNI-3430): x")
    monkeypatch.delenv("OBEXGATE_BYPASS_LIFECYCLE_GATE", raising=False)
    monkeypatch.setattr(_mod, "_run_gate_subprocess", lambda wq: 0)
    assert _mod.main([]) == 0


def test_read_commit_msg_from_arg(tmp_path):
    msg_file = tmp_path / "MSG"
    msg_file.write_text("feat(WQ-UNI-3430): hi", encoding="utf-8")
    assert _mod._read_commit_msg([str(msg_file)]) == "feat(WQ-UNI-3430): hi"


def test_read_commit_msg_missing_arg_no_fallback(monkeypatch, tmp_path):
    # Point REPO_ROOT to an empty dir so .git/COMMIT_EDITMSG can't exist.
    monkeypatch.setattr(_mod, "REPO_ROOT", tmp_path)
    assert _mod._read_commit_msg([]) == ""


def test_read_commit_msg_fallback(monkeypatch, tmp_path):
    fallback = tmp_path / ".git"
    fallback.mkdir()
    (fallback / "COMMIT_EDITMSG").write_text("body", encoding="utf-8")
    monkeypatch.setattr(_mod, "REPO_ROOT", tmp_path)
    assert _mod._read_commit_msg([]) == "body"


def test_read_commit_msg_unreadable(monkeypatch, tmp_path):
    # Pass a directory as msg path -> open raises OSError -> return ""
    d = tmp_path / "a_dir"
    d.mkdir()
    assert _mod._read_commit_msg([str(d)]) == ""


def test_read_commit_msg_relative_path_resolved(monkeypatch, tmp_path):
    # Exercise the "relative path -> join REPO_ROOT" branch.
    monkeypatch.setattr(_mod, "REPO_ROOT", tmp_path)
    (tmp_path / "msg").write_text("feat(WQ-UNI-1): rel", encoding="utf-8")
    assert _mod._read_commit_msg(["msg"]) == "feat(WQ-UNI-1): rel"


def test_read_commit_msg_relative_path_not_found_falls_through(monkeypatch, tmp_path):
    # Relative path that does not exist and no fallback -> "".
    monkeypatch.setattr(_mod, "REPO_ROOT", tmp_path)
    assert _mod._read_commit_msg(["does_not_exist"]) == ""


def test_staged_paths_returns_list(monkeypatch):
    class R:
        returncode = 0
        stdout = "runtime/x.py\ndocs/y.md\n\n"
    monkeypatch.setattr(_mod.subprocess, "run", lambda *a, **k: R())
    assert _mod._staged_paths() == ["runtime/x.py", "docs/y.md"]


def test_staged_paths_handles_failure(monkeypatch):
    def raise_(*a, **k):
        raise FileNotFoundError
    monkeypatch.setattr(_mod.subprocess, "run", raise_)
    assert _mod._staged_paths() == []


def test_staged_paths_nonzero_rc(monkeypatch):
    class R:
        returncode = 128
        stdout = ""
    monkeypatch.setattr(_mod.subprocess, "run", lambda *a, **k: R())
    assert _mod._staged_paths() == []


def test_is_merge_commit_true(monkeypatch, tmp_path):
    g = tmp_path / ".git"
    g.mkdir()
    (g / "MERGE_MSG").write_text("merging", encoding="utf-8")
    monkeypatch.setattr(_mod, "REPO_ROOT", tmp_path)
    assert _mod._is_merge_commit() is True


def test_is_merge_commit_false(monkeypatch, tmp_path):
    monkeypatch.setattr(_mod, "REPO_ROOT", tmp_path)
    assert _mod._is_merge_commit() is False


def test_git_user_email_success(monkeypatch):
    class R:
        stdout = "x@y.z\n"
    monkeypatch.setattr(_mod.subprocess, "run", lambda *a, **k: R())
    assert _mod._git_user_email() == "x@y.z"


def test_git_user_email_blank_falls_to_unknown(monkeypatch):
    class R:
        stdout = "   \n"
    monkeypatch.setattr(_mod.subprocess, "run", lambda *a, **k: R())
    assert _mod._git_user_email() == "unknown"


def test_git_user_email_subprocess_error(monkeypatch):
    def raise_(*a, **k):
        raise FileNotFoundError
    monkeypatch.setattr(_mod.subprocess, "run", raise_)
    assert _mod._git_user_email() == "unknown"


def test_run_gate_subprocess_success(monkeypatch):
    class R:
        returncode = 0
        stdout = "PASS"
        stderr = ""
    monkeypatch.setattr(_mod.subprocess, "run", lambda *a, **k: R())
    assert _mod._run_gate_subprocess("WQ-UNI-3430") == 0


def test_run_gate_subprocess_nonzero(monkeypatch):
    class R:
        returncode = 13
        stdout = ""
        stderr = "missing eng handoff"
    monkeypatch.setattr(_mod.subprocess, "run", lambda *a, **k: R())
    assert _mod._run_gate_subprocess("WQ-UNI-3430") == 13


def test_run_gate_subprocess_error(monkeypatch):
    def raise_(*a, **k):
        raise FileNotFoundError
    monkeypatch.setattr(_mod.subprocess, "run", raise_)
    assert _mod._run_gate_subprocess("WQ-UNI-3430") == 20


def test_print_block_includes_all_codes(capsys):
    for code in (10, 11, 12, 13, 20, 999):
        _mod._print_block("WQ-UNI-1", code, ["runtime/x.py"], 1)
    err = capsys.readouterr().err
    assert "ticket NOT FOUND" in err
    assert "stage too early" in err
    assert "architect handoff row missing" in err
    assert "engineering handoff row missing" in err
    assert "Supabase unreachable" in err
    assert "gate returned 999" in err
