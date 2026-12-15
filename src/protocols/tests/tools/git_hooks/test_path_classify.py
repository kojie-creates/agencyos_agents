"""REQ-3430-003: gated/non-gated path classification."""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "_hook_mod_paths",
    REPO_ROOT / "tools" / "git-hooks" / "pre_commit_lifecycle.py",
)
_mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(_mod)  # type: ignore[union-attr]
is_gated_path = _mod.is_gated_path
classify_staged_paths = _mod.classify_staged_paths


def test_runtime_is_gated():
    assert is_gated_path("runtime/foo.py") is True


def test_dashboard_is_gated():
    assert is_gated_path("dashboard/app/x.tsx") is True


def test_tests_is_gated():
    assert is_gated_path("tests/x/test_y.py") is True


def test_docs_not_gated():
    assert is_gated_path("docs/anything.md") is False


def test_knowledge_not_gated():
    assert is_gated_path("knowledge/wiki/x.md") is False


def test_handoff_not_gated():
    assert is_gated_path("team/handoffs/WQ-UNI-3430_x.md") is False


def test_context_not_gated():
    assert is_gated_path("context/agents/x.md") is False


def test_backslashes_normalized():
    assert is_gated_path("runtime\\continuity\\store.py") is True


def test_leading_dot_slash():
    assert is_gated_path("./runtime/x.py") is True


def test_empty_path():
    assert is_gated_path("") is False


def test_none_path_safe():
    assert is_gated_path(None) is False  # type: ignore[arg-type]


def test_classify_mixed():
    gated, non = classify_staged_paths(
        ["runtime/x.py", "docs/y.md", "tests/test_z.py", "knowledge/a.md"]
    )
    assert gated == ["runtime/x.py", "tests/test_z.py"]
    assert non == ["docs/y.md", "knowledge/a.md"]


def test_classify_all_gated():
    gated, non = classify_staged_paths(["runtime/a.py", "dashboard/b.tsx"])
    assert gated == ["runtime/a.py", "dashboard/b.tsx"]
    assert non == []


def test_classify_all_non_gated():
    gated, non = classify_staged_paths(["docs/a.md", "team/handoffs/x.md"])
    assert gated == []
    assert non == ["docs/a.md", "team/handoffs/x.md"]


def test_classify_skips_empty():
    gated, non = classify_staged_paths(["", "runtime/a.py", ""])
    assert gated == ["runtime/a.py"]
    assert non == []
