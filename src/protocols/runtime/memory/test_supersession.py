"""
WQ-075 — Supersession semantics tests for persistent_context.py.

Tests:
    1. topic_key replacement: writing with same topic_key supersedes prior
    2. archive retention: superseded fact remains in file
    3. retrieval default: read_facts() returns only active
    4. retrieval with history: read_facts(include_superseded=True) returns all
    5. backward compat: write without topic_key uses v1 append-only path
    6. distinct keys don't interfere: different topic_keys coexist
    7. dedup still works: duplicate fact_id skipped even with topic_key
"""

import os
import tempfile
import pytest

# Point INNERLIGHT_ROOT at a temp dir so persistent_context resolves there.
_tmpdir = tempfile.mkdtemp()
os.environ["INNERLIGHT_ROOT"] = _tmpdir

# Now import — module-level path resolution will use the env var.
from src.protocols.runtime.memory.persistent_context import (
    write_fact,
    read_facts,
    _parse_blocks,
    _CONTEXT_FILE,
    _META_FILE,
)


@pytest.fixture(autouse=True)
def _clean_files():
    """Ensure a clean state for every test."""
    if _CONTEXT_FILE.exists():
        _CONTEXT_FILE.unlink()
    if _META_FILE.exists():
        _META_FILE.unlink()
    yield
    if _CONTEXT_FILE.exists():
        _CONTEXT_FILE.unlink()
    if _META_FILE.exists():
        _META_FILE.unlink()


def test_topic_key_replacement():
    """Writing with the same topic_key supersedes the prior active fact."""
    write_fact("User's name is Alice", "s1", topic_key="user_name")
    write_fact("User's name is Bob", "s2", topic_key="user_name")

    blocks = _parse_blocks()
    assert len(blocks) == 2

    alice = blocks[0]
    bob = blocks[1]

    assert alice["status"] == "superseded"
    assert alice["superseded_at"] is not None
    assert bob["status"] == "active"
    assert bob["supersedes"] == alice["fact_id"]


def test_archive_retention():
    """Superseded facts remain in the file — no deletion."""
    write_fact("Favorite color is red", "s1", topic_key="fav_color")
    write_fact("Favorite color is blue", "s2", topic_key="fav_color")
    write_fact("Favorite color is green", "s3", topic_key="fav_color")

    blocks = _parse_blocks()
    assert len(blocks) == 3
    statuses = [b["status"] for b in blocks]
    assert statuses == ["superseded", "superseded", "active"]


def test_read_facts_active_only():
    """read_facts() returns only active facts by default."""
    write_fact("Favorite color is red", "s1", topic_key="fav_color")
    write_fact("Favorite color is blue", "s2", topic_key="fav_color")
    write_fact("Unrelated standalone fact", "s3")

    facts = read_facts()
    assert len(facts) == 2
    assert "blue" in facts[0] or "blue" in facts[1]
    assert "red" not in " ".join(facts)


def test_read_facts_include_superseded():
    """read_facts(include_superseded=True) returns all facts."""
    write_fact("Favorite color is red", "s1", topic_key="fav_color")
    write_fact("Favorite color is blue", "s2", topic_key="fav_color")

    facts = read_facts(include_superseded=True)
    assert len(facts) == 2
    assert "red" in facts[0]
    assert "blue" in facts[1]


def test_backward_compat_no_topic_key():
    """write_fact without topic_key uses v1 append-only path."""
    write_fact("Fact A", "s1")
    write_fact("Fact B", "s2")

    blocks = _parse_blocks()
    assert len(blocks) == 2
    assert all(b["topic_key"] is None for b in blocks)
    assert all(b["status"] == "active" for b in blocks)
    assert all(b["supersedes"] is None for b in blocks)


def test_distinct_keys_dont_interfere():
    """Different topic_keys coexist independently."""
    write_fact("User's name is Alice", "s1", topic_key="user_name")
    write_fact("Favorite color is red", "s1", topic_key="fav_color")
    write_fact("User's name is Bob", "s2", topic_key="user_name")

    blocks = _parse_blocks()
    active = [b for b in blocks if b["status"] == "active"]
    assert len(active) == 2
    active_texts = [b["text"] for b in active]
    assert any("Bob" in t for t in active_texts)
    assert any("red" in t for t in active_texts)


def test_dedup_with_topic_key():
    """Duplicate fact_id is skipped even when topic_key is provided."""
    result1 = write_fact("Exact same text", "s1", topic_key="key1")
    result2 = write_fact("Exact same text", "s2", topic_key="key1")

    assert result1 is True
    assert result2 is False
    assert len(_parse_blocks()) == 1
