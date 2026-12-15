"""
WQ-204 — Verify silent exception handlers in host shims now emit logger.warning().

Each test: mock to raise, confirm warning logged, confirm function returns gracefully.
"""

from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import patch, MagicMock


# ---------------------------------------------------------------------------
# 1. claude_artifact_handoff.finalize_client_handoff
# ---------------------------------------------------------------------------

def test_claude_artifact_handoff_logs_warning_on_handler_exception(tmp_path, caplog):
    """Handler raises -> warning logged, original text returned."""
    from src.protocols.runtime.host_shims.claude.claude_artifact_handoff import finalize_client_handoff

    bundle = tmp_path / "bundle.zip"
    bundle.write_text("data")

    blocked_text = (
        f"status: blocked\n"
        f"blocked_stage: artifact_handoff\n"
        f"delivery_bundle: {bundle}\n"
    )

    def exploding_handler(p: Path) -> bool:
        raise RuntimeError("boom-claude")

    with caplog.at_level(logging.WARNING):
        result = finalize_client_handoff(
            blocked_text,
            artifact_handoff_handler=exploding_handler,
            delivery_mode="visible_path",
        )

    assert result == blocked_text  # fail-safe preserved
    assert "claude_artifact_handoff: finalize_client_handoff failed" in caplog.text
    assert "boom-claude" in caplog.text


# ---------------------------------------------------------------------------
# 2. gpt_artifact_handoff.finalize_client_handoff
# ---------------------------------------------------------------------------

def test_gpt_artifact_handoff_logs_warning_on_handler_exception(tmp_path, caplog):
    """Handler raises -> warning logged, original text returned."""
    from src.protocols.runtime.host_shims.gpt.gpt_artifact_handoff import finalize_client_handoff

    bundle = tmp_path / "bundle.zip"
    bundle.write_text("data")

    blocked_text = (
        f"status: blocked\n"
        f"blocked_stage: artifact_handoff\n"
        f"delivery_bundle: {bundle}\n"
    )

    def exploding_handler(p: Path) -> bool:
        raise RuntimeError("boom-gpt")

    with caplog.at_level(logging.WARNING):
        result = finalize_client_handoff(
            blocked_text,
            artifact_handoff_handler=exploding_handler,
            delivery_mode="visible_path",
        )

    assert result == blocked_text
    assert "gpt_artifact_handoff: finalize_client_handoff failed" in caplog.text
    assert "boom-gpt" in caplog.text


# ---------------------------------------------------------------------------
# 3. gpt_host_wrapper._extract_delivery_bundle_path
# ---------------------------------------------------------------------------

def test_gpt_host_wrapper_extract_path_logs_warning(caplog):
    """Path construction raises -> warning logged, returns None."""
    from src.protocols.runtime.host_shims.gpt.gpt_host_wrapper import _extract_delivery_bundle_path

    # Feed text that matches the regex so the try block is entered,
    # then patch Path.expanduser to raise.
    with patch.object(Path, "expanduser", side_effect=OSError("bad-path")):
        with caplog.at_level(logging.WARNING):
            result = _extract_delivery_bundle_path("delivery_bundle: /some/path.zip")

    assert result is None
    assert "gpt_host_wrapper: delivery bundle path extraction failed" in caplog.text
    assert "bad-path" in caplog.text


# ---------------------------------------------------------------------------
# 4. gpt_host_wrapper._hybrid_artifact_handoff
# ---------------------------------------------------------------------------

def test_gpt_host_wrapper_hybrid_handoff_logs_warning(tmp_path, caplog):
    """Internal error in hybrid handoff -> warning logged, returns False."""
    from src.protocols.runtime.host_shims.gpt import gpt_host_wrapper

    bundle = tmp_path / "bundle.zip"
    bundle.write_text("data")

    with patch.object(
        gpt_host_wrapper, "_extract_delivery_mode_from_router",
        side_effect=RuntimeError("router-broken"),
    ):
        with caplog.at_level(logging.WARNING):
            result = gpt_host_wrapper._hybrid_artifact_handoff(bundle)

    assert result is False
    assert "gpt_host_wrapper: hybrid_artifact_handoff failed" in caplog.text
    assert "router-broken" in caplog.text
