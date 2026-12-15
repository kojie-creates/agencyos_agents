#!/usr/bin/env python3
"""
WQ-195 — Tests for silent failure path hardening.

Verifies that previously-silent exception handlers now emit logger.warning()
calls while preserving graceful return behavior.
"""

from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# 1. hook_dispatcher: fire_pre_model_hook logs on failure
# ---------------------------------------------------------------------------

class TestHookDispatcherWarning:
    def test_fire_pre_model_hook_logs_warning_on_failure(self, tmp_path):
        """When _write_hook_record raises, fire_pre_model_hook logs a warning and returns ''."""
        from src.protocols.runtime.entry.hook_dispatcher import fire_pre_model_hook

        mock_router = MagicMock()
        mock_router.last_event_state = {}

        with patch(
            "runtime.entry.hook_dispatcher._write_hook_record",
            side_effect=OSError("disk full"),
        ), patch("runtime.entry.hook_dispatcher.logger") as mock_logger:
            result = fire_pre_model_hook(
                state_root=tmp_path,
                router=mock_router,
                raw_user_input="hello",
                turn_id="t1",
            )

        assert result == ""
        mock_logger.warning.assert_called_once()
        assert "fire_pre_model_hook failed" in mock_logger.warning.call_args[0][0]

    def test_fire_post_turn_hook_logs_warning_on_failure(self, tmp_path):
        """When the outer try block raises, fire_post_turn_hook logs a warning and returns ''."""
        from src.protocols.runtime.entry.hook_dispatcher import fire_post_turn_hook

        mock_router = MagicMock()
        mock_router.last_event_state = {}

        with patch(
            "runtime.entry.hook_dispatcher._write_hook_record",
            side_effect=RuntimeError("write error"),
        ), patch("runtime.entry.hook_dispatcher.logger") as mock_logger:
            result = fire_post_turn_hook(
                state_root=tmp_path,
                router=mock_router,
                output="output text",
                command_name=None,
                execution_status="complete",
                mode="conversation",
                blocked_stage="",
                target_slug="",
                turn_id="t2",
            )

        assert result == ""
        mock_logger.warning.assert_called_once()
        assert "fire_post_turn_hook failed" in mock_logger.warning.call_args[0][0]


# ---------------------------------------------------------------------------
# 2. execution_proof: _clean_stale_if_needed logs on OSError
# ---------------------------------------------------------------------------

class TestExecutionProofWarning:
    def test_proof_dir_creation_failure_logs_warning(self, tmp_path):
        """When proof_dir.mkdir raises OSError, a warning is logged and function returns."""
        import runtime.entry.execution_proof as ep

        # Reset the one-shot flag so _clean_stale_if_needed will run.
        original = ep._STALE_CLEANED
        ep._STALE_CLEANED = False

        try:
            with patch.object(
                Path, "mkdir", side_effect=OSError("permission denied")
            ), patch("runtime.entry.execution_proof.logger") as mock_logger:
                ep._clean_stale_if_needed(tmp_path)

            mock_logger.warning.assert_called_once()
            assert "proof directory creation failed" in mock_logger.warning.call_args[0][0]
        finally:
            ep._STALE_CLEANED = original

    def test_session_marker_write_failure_logs_warning(self, tmp_path):
        """When marker_path.write_text raises OSError, a warning is logged."""
        import runtime.entry.execution_proof as ep

        original = ep._STALE_CLEANED
        ep._STALE_CLEANED = False

        proof_dir = tmp_path / ep._PROOF_SUBDIR
        proof_dir.mkdir(parents=True, exist_ok=True)

        try:
            with patch.object(
                Path,
                "write_text",
                side_effect=OSError("read-only filesystem"),
            ), patch("runtime.entry.execution_proof.logger") as mock_logger:
                ep._clean_stale_if_needed(tmp_path)

            # Should have logged the session marker write failure.
            warning_messages = [
                call[0][0] for call in mock_logger.warning.call_args_list
            ]
            assert any(
                "session marker write failed" in msg for msg in warning_messages
            )
        finally:
            ep._STALE_CLEANED = original


# ---------------------------------------------------------------------------
# 3. runtime_entrypoint_wired: _finalize_artifact_handoff logs on handler error
# ---------------------------------------------------------------------------

class TestRuntimeEntrypointWiredWarning:
    def test_artifact_handoff_handler_failure_logs_warning(self, tmp_path):
        """When artifact_handoff_handler raises, a warning is logged and handed_off stays False."""
        from src.protocols.runtime.entry.runtime_entrypoint_wired import _finalize_artifact_handoff

        # Create a fake bundle file so the handler is actually called.
        bundle = tmp_path / "test_bundle.zip"
        bundle.write_text("fake", encoding="utf-8")

        # Build output text that triggers the handoff path.
        output = (
            "status: blocked\n"
            "blocked_stage: artifact_handoff\n"
            f"delivery_bundle: {bundle}\n"
        )

        def bad_handler(path):
            raise RuntimeError("handler boom")

        with patch("runtime.entry.runtime_entrypoint_wired.logger") as mock_logger:
            result = _finalize_artifact_handoff(
                output,
                artifact_handoff_handler=bad_handler,
            )

        # Output should be returned unchanged (handoff failed).
        assert result == output
        mock_logger.warning.assert_called_once()
        assert "artifact handoff failed" in mock_logger.warning.call_args[0][0]

    def test_health_state_update_failure_logs_warning(self, tmp_path):
        """When health state update raises, a warning is logged."""
        from src.protocols.runtime.entry.runtime_entrypoint_wired import _finalize_artifact_handoff
        import runtime.entry.runtime_entrypoint_wired as rew

        bundle = tmp_path / "test_bundle.zip"
        bundle.write_text("fake", encoding="utf-8")

        output = (
            "status: blocked\n"
            "blocked_stage: artifact_handoff\n"
            f"delivery_bundle: {bundle}\n"
        )

        # Handler succeeds but health state update fails.
        def ok_handler(path):
            return True

        broken_health = MagicMock()
        broken_health.setdefault.side_effect = RuntimeError("state broken")

        with patch.object(
            rew.router, "runtime_health_state", broken_health
        ), patch("runtime.entry.runtime_entrypoint_wired.logger") as mock_logger:
            _finalize_artifact_handoff(
                output,
                artifact_handoff_handler=ok_handler,
            )

        warning_messages = [
            call[0][0] for call in mock_logger.warning.call_args_list
        ]
        assert any(
            "health state update failed" in msg for msg in warning_messages
        )
