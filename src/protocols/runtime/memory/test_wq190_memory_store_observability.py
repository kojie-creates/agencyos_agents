"""
WQ-190 — Tests for observable failure records in memory_store.py.

Verifies that silent pass blocks have been replaced with logger.warning()
calls while preserving fail-safe (non-raising) behavior.
"""

from __future__ import annotations

import importlib
import json
import logging
import types
from pathlib import Path
from unittest.mock import MagicMock, mock_open, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers — we need to reload the module per-test to exercise _load_store()
# which runs at import time.
# ---------------------------------------------------------------------------


def _fresh_module():
    """Import a fresh copy of memory_store with an isolated _store list."""
    import runtime.memory.memory_store as mod

    return importlib.reload(mod)


# ---------------------------------------------------------------------------
# 1. _load_store — unreadable file emits warning, returns gracefully
# ---------------------------------------------------------------------------


class TestLoadStoreWarning:
    """_load_store logs a warning when the file cannot be read."""

    def test_load_store_logs_warning_on_read_failure(self, tmp_path, caplog):
        """
        When _STORE_FILE.exists() is True but open() raises, _load_store
        should log a warning containing 'memory_store load failed' and
        must NOT raise.
        """
        fake_file = tmp_path / "memory_events.jsonl"
        fake_file.write_text("")  # file exists

        import runtime.memory.memory_store as mod

        # Preserve original state
        original_store = mod._store
        original_file = mod._STORE_FILE

        try:
            mod._store = []
            mod._STORE_FILE = fake_file

            # Make open() raise after exists() returns True
            real_open = fake_file.open

            def _exploding_open(*args, **kwargs):
                raise PermissionError("disk on fire")

            with patch.object(type(fake_file), "open", _exploding_open):
                with caplog.at_level(
                    logging.WARNING, logger="runtime.memory.memory_store"
                ):
                    # Should NOT raise
                    mod._load_store()

            # Store should remain empty (graceful degradation)
            assert mod._store == []

            # Warning must have been emitted
            assert any(
                "memory_store load failed" in rec.message for rec in caplog.records
            ), f"Expected 'memory_store load failed' warning, got: {[r.message for r in caplog.records]}"
        finally:
            mod._store = original_store
            mod._STORE_FILE = original_file


# ---------------------------------------------------------------------------
# 2. append — write failure emits warning, event stays in memory
# ---------------------------------------------------------------------------


class TestAppendWriteWarning:
    """append() logs a warning when persistence fails but keeps the event in memory."""

    def test_append_logs_warning_on_write_failure(self, tmp_path, caplog):
        """
        When the file write in append() raises, the function should:
        - NOT raise
        - Keep the event in _store (in-memory)
        - Log a warning containing 'memory_store append write failed'
        """
        import runtime.memory.memory_store as mod

        original_store = mod._store
        original_file = mod._STORE_FILE

        try:
            mod._store = []
            mod._STORE_FILE = tmp_path / "no_exist_dir" / "memory_events.jsonl"

            event = {
                "what": "test event",
                "when": "2026-04-07T00:00:00+00:00",
                "why": "testing observability",
                "who": ["qa-tester"],
                "where": "test suite",
                "how": "direct call",
                "memory_admissibility_marker": {
                    "admissible": True,
                    "source_turn_id": "test-turn-001",
                    "admitted_at": "2026-04-07T00:00:00+00:00",
                    "authority_class": "context",
                },
            }

            # Patch mkdir to succeed but open to fail
            with patch.object(Path, "mkdir"):
                with patch.object(
                    Path, "open", side_effect=PermissionError("read-only fs")
                ):
                    with caplog.at_level(
                        logging.WARNING, logger="runtime.memory.memory_store"
                    ):
                        # Should NOT raise
                        mod.append(event)

            # Event must still be in memory
            assert len(mod._store) == 1
            assert mod._store[0]["what"] == "test event"

            # Warning must have been emitted
            assert any(
                "memory_store append write failed" in rec.message
                for rec in caplog.records
            ), f"Expected 'memory_store append write failed' warning, got: {[r.message for r in caplog.records]}"
        finally:
            mod._store = original_store
            mod._STORE_FILE = original_file
