"""
WQ-189 — Observable Failure Records for persistent_context.py silent I/O.

Tests that each formerly-silent except block now emits a logger.warning
and that fail-safe semantics are preserved (no exception escapes).
"""

import json
import logging
from unittest import mock

import pytest

from src.protocols.runtime.memory import persistent_context as pc

LOGGER_NAME = "runtime.memory.persistent_context"


class TestParseBlocksReadFailure:
    """_parse_blocks: file read raises -> warning logged, returns []."""

    def test_read_failure_logs_warning(self, tmp_path, caplog):
        ctx_file = tmp_path / "persistent_context.md"
        ctx_file.write_text("---\nfact_id: abc\n---\nsome fact\n")

        with mock.patch.object(pc, "_CONTEXT_FILE", ctx_file):
            with mock.patch.object(
                type(ctx_file), "read_text", side_effect=OSError("disk error")
            ):
                with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
                    result = pc._parse_blocks()

        assert result == []
        assert any("persistent_context read failed" in r.message for r in caplog.records)


class TestMarkSupersededWriteFailure:
    """_mark_superseded: write raises -> warning logged, no exception escapes."""

    def test_write_failure_logs_warning(self, tmp_path, caplog):
        ctx_file = tmp_path / "persistent_context.md"
        ctx_file.write_text(
            "---\nfact_id: target123\ntopic_key: null\nextracted_at: t\n"
            "source_session: s\nsupersedes: null\nstatus: active\nsuperseded_at: null\n"
            "---\nsome fact\n"
        )

        with mock.patch.object(pc, "_CONTEXT_FILE", ctx_file):
            with mock.patch.object(
                type(ctx_file), "write_text", side_effect=OSError("disk full")
            ):
                with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
                    pc._mark_superseded("target123")  # should not raise

        assert any(
            "persistent_context supersession write failed" in r.message
            for r in caplog.records
        )


class TestLoadMetaReadFailure:
    """_load_meta: read raises -> warning logged, returns {}."""

    def test_read_failure_logs_warning(self, tmp_path, caplog):
        meta_file = tmp_path / "persistent_context_meta.json"
        meta_file.write_text("{}")

        with mock.patch.object(pc, "_META_FILE", meta_file):
            with mock.patch.object(
                type(meta_file), "read_text", side_effect=OSError("read error")
            ):
                with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
                    result = pc._load_meta()

        assert result == {}
        assert any(
            "persistent_context_meta read failed" in r.message for r in caplog.records
        )


class TestSaveMetaWriteFailure:
    """_save_meta: write raises -> warning logged, no exception escapes."""

    def test_write_failure_logs_warning(self, tmp_path, caplog):
        meta_file = tmp_path / "persistent_context_meta.json"

        with mock.patch.object(pc, "_META_FILE", meta_file):
            with mock.patch.object(
                type(meta_file), "write_text", side_effect=OSError("write error")
            ):
                with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
                    pc._save_meta({"key": "value"})  # should not raise

        assert any(
            "persistent_context_meta write failed" in r.message
            for r in caplog.records
        )


class TestMarkSessionExtractedFailure:
    """mark_session_extracted: internal failure -> warning logged, no exception escapes."""

    def test_failure_logs_warning(self, tmp_path, caplog):
        # Force _load_meta to raise inside mark_session_extracted
        with mock.patch.object(pc, "_load_meta", side_effect=RuntimeError("boom")):
            with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
                pc.mark_session_extracted("session-xyz")  # should not raise

        assert any(
            "mark_session_extracted failed" in r.message for r in caplog.records
        )
