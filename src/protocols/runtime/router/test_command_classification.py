"""
Command Classification Boundaries and Kernel State Packet tests.

Validates:
  - Schema-missing commands return invalid_command (not blocked)
  - Multiline input routes first slash-prefixed line as command
  - last_state_packet is populated on inadmissible (invalid_command) paths
  - _is_inadmissible_result returns True only for invalid_command status
"""
from __future__ import annotations

import pytest
from pathlib import Path

from .host_router import HostRouter, RouteResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_router(**kwargs) -> HostRouter:
    """Construct a minimal HostRouter for classification tests."""
    return HostRouter(
        runtime_root=Path("."),
        model_executor=lambda ctx: (
            f"command: {ctx.command_name}\nstatus: executed\n\nDone."
        ),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Change 1: Schema-missing → invalid_command
# ---------------------------------------------------------------------------

class TestSchemaMissingClassification:

    def test_schema_missing_returns_invalid_command(self):
        router = _make_router()
        # Pick a command in the registry but remove its schema.
        if not router.registry["public"]:
            pytest.skip("No public commands in registry")
        cmd = next(iter(router.registry["public"]))  # e.g. "/reveal"
        # Remove schema to simulate schema-missing condition.
        router.schemas.pop(cmd, None)
        result = router.route(cmd)  # cmd already has "/" prefix
        assert result.payload.get("status") == "invalid_command"
        assert result.payload.get("reason") == "schema_missing_or_unusable"

    def test_schema_missing_does_not_return_blocked(self):
        router = _make_router()
        if not router.registry["public"]:
            pytest.skip("No public commands in registry")
        cmd = next(iter(router.registry["public"]))
        router.schemas.pop(cmd, None)
        result = router.route(cmd)
        assert result.payload.get("status") != "blocked"

    def test_unrecognized_command_returns_invalid_command(self):
        router = _make_router()
        result = router.route("/nonexistent_xyz_command")
        assert result.payload.get("status") == "invalid_command"


# ---------------------------------------------------------------------------
# Change 2: Multiline boundary resolution
# ---------------------------------------------------------------------------

class TestMultilineBoundary:

    def test_single_line_command_unchanged(self):
        router = _make_router()
        result = router._resolve_multiline_boundary("/help")
        _stripped, _first, _cmd, _args, _mode = result
        assert _mode == "slash_prefixed"
        assert _cmd == "/help"

    def test_single_line_conversation_unchanged(self):
        router = _make_router()
        result = router._resolve_multiline_boundary("hello world")
        _stripped, _first, _cmd, _args, _mode = result
        assert _mode == "conversation"

    def test_multiline_with_slash_on_second_line(self):
        router = _make_router()
        raw = "some preamble\n/help\nmore text"
        _stripped, _first, _cmd, _args, _mode = router._resolve_multiline_boundary(raw)
        assert _mode == "slash_prefixed"
        assert _cmd == "/help"

    def test_multiline_continuation_args(self):
        router = _make_router()
        raw = "preamble\n/help extra\ntrailing line"
        _stripped, _first, _cmd, _args, _mode = router._resolve_multiline_boundary(raw)
        assert _mode == "slash_prefixed"
        assert "trailing line" in _args

    def test_multiline_first_slash_wins(self):
        router = _make_router()
        raw = "text\n/help\n/verify"
        _stripped, _first, _cmd, _args, _mode = router._resolve_multiline_boundary(raw)
        assert _cmd == "/help"

    def test_multiline_no_slash_is_conversation(self):
        router = _make_router()
        raw = "line one\nline two\nline three"
        _stripped, _first, _cmd, _args, _mode = router._resolve_multiline_boundary(raw)
        assert _mode == "conversation"

    def test_empty_input(self):
        router = _make_router()
        _stripped, _first, _cmd, _args, _mode = router._resolve_multiline_boundary("")
        assert _mode == "none"


# ---------------------------------------------------------------------------
# Change 3: last_state_packet populated on inadmissible paths
# ---------------------------------------------------------------------------

class TestStatePacketOnInadmissiblePaths:

    def test_invalid_command_populates_last_state_packet(self):
        router = _make_router()
        assert router.last_state_packet == {}
        router.route("/nonexistent_xyz_command")
        assert router.last_state_packet != {}
        assert router.last_state_packet["execution_status"] == "invalid_command"
        assert router.last_state_packet["validation_status"] == "invalid_command"
        assert router.last_state_packet["command_category"] == "invalid"

    def test_schema_missing_populates_last_state_packet(self):
        router = _make_router()
        if not router.registry["public"]:
            pytest.skip("No public commands in registry")
        cmd = next(iter(router.registry["public"]))
        router.schemas.pop(cmd, None)
        router.route(cmd)
        assert router.last_state_packet != {}
        assert router.last_state_packet["execution_status"] == "invalid_command"

    def test_state_packet_has_required_fields(self):
        router = _make_router()
        router.route("/nonexistent_xyz_command")
        pkt = router.last_state_packet
        required = [
            "mode", "command", "command_category", "validation_status",
            "execution_status", "blocked_stage", "execution_readiness",
            "packaging_readiness", "host_probe_results", "last_stable_event",
        ]
        for field in required:
            assert field in pkt, f"Missing field: {field}"

    def test_valid_command_still_populates_state_packet(self):
        router = _make_router()
        # /help should be a valid public command with a schema.
        result = router.route("/help")
        if result.payload.get("status") == "invalid_command":
            pytest.skip("/help not available in test registry")
        assert router.last_state_packet != {}


# ---------------------------------------------------------------------------
# Change 4: _is_inadmissible_result simplification
# ---------------------------------------------------------------------------

class TestIsInadmissibleResult:

    def test_invalid_command_is_inadmissible(self):
        result = RouteResult(
            mode="command",
            response_text="",
            payload={"status": "invalid_command"},
        )
        assert HostRouter._is_inadmissible_result(result) is True

    def test_blocked_is_not_inadmissible(self):
        result = RouteResult(
            mode="command",
            response_text="",
            payload={"status": "blocked", "reason": "permission_denied"},
        )
        assert HostRouter._is_inadmissible_result(result) is False

    def test_executed_is_not_inadmissible(self):
        result = RouteResult(
            mode="command",
            response_text="",
            payload={"status": "executed"},
        )
        assert HostRouter._is_inadmissible_result(result) is False

    def test_incomplete_is_not_inadmissible(self):
        result = RouteResult(
            mode="command",
            response_text="",
            payload={"status": "incomplete"},
        )
        assert HostRouter._is_inadmissible_result(result) is False

    def test_conversation_is_not_inadmissible(self):
        result = RouteResult(
            mode="conversation",
            response_text="",
            payload={"status": "conversation"},
        )
        assert HostRouter._is_inadmissible_result(result) is False
