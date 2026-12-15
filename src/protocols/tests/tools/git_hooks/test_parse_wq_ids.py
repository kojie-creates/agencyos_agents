"""REQ-3430-002: commit message parsing for WQ-UNI-NNNN ids."""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "_hook_mod_parse",
    REPO_ROOT / "tools" / "git-hooks" / "pre_commit_lifecycle.py",
)
_mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(_mod)  # type: ignore[union-attr]
parse_wq_ids = _mod.parse_wq_ids


def test_subject_only():
    assert parse_wq_ids("feat(WQ-UNI-3430): add gate") == ["WQ-UNI-3430"]


def test_body_only():
    msg = "fix: regression in evf parse\n\nFollow-up to WQ-UNI-3210."
    assert parse_wq_ids(msg) == ["WQ-UNI-3210"]


def test_multiple_ids_in_scope():
    msg = "chore(WQ-UNI-3430, WQ-UNI-3431): batched fix"
    assert parse_wq_ids(msg) == ["WQ-UNI-3430", "WQ-UNI-3431"]


def test_merge_subject_has_no_ids():
    assert parse_wq_ids("Merge branch 'main' into feature/x") == []


def test_revert_keeps_id():
    assert parse_wq_ids('Revert "feat(WQ-UNI-3376): drift"') == ["WQ-UNI-3376"]


def test_docs_typo_no_ids():
    assert parse_wq_ids("docs: typo fix") == []


def test_dedup_preserves_order():
    msg = "feat(WQ-UNI-3430): touch up\n\nSee WQ-UNI-3431 and WQ-UNI-3430 again."
    assert parse_wq_ids(msg) == ["WQ-UNI-3430", "WQ-UNI-3431"]


def test_empty_message():
    assert parse_wq_ids("") == []


def test_none_message():
    assert parse_wq_ids(None) == []  # type: ignore[arg-type]


def test_footer_only():
    msg = "fix: tweak\n\nSigned-off-by: x\nRefs: WQ-UNI-9999"
    assert parse_wq_ids(msg) == ["WQ-UNI-9999"]
