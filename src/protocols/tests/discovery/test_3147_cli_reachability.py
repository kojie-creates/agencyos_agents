"""WQ-UNI-3147 — /discover CLI command tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.entry import runtime_entrypoint_wired as entry
from src.protocols.runtime.router.host_router import CommandContext


def _ctx(args: str = "") -> CommandContext:
    raw = f"/discover {args}".strip()
    return CommandContext(
        raw_input=raw,
        stripped_input=raw,
        command_token="/discover",
        command_name="/discover",
        args_text=args,
    )


def test_discover_is_registered_as_executed_command() -> None:
    assert "/discover" in entry.EXECUTED_COMMANDS


def test_discover_help_returns_usage_block() -> None:
    out = entry.command_model_executor(_ctx(""))
    assert "command: /discover" in out
    assert "usage:" in out
    assert "scan <environment_id>" in out


def test_discover_explicit_help_subcommand() -> None:
    out = entry.command_model_executor(_ctx("help"))
    assert "usage:" in out


def test_discover_unknown_subcommand_blocked() -> None:
    out = entry.command_model_executor(_ctx("frobnicate"))
    assert "status: blocked" in out
    assert "unknown_subcommand:frobnicate" in out


def test_discover_scan_missing_environment_id() -> None:
    out = entry.command_model_executor(_ctx("scan"))
    assert "missing_inputs" in out
    assert "environment_id" in out


def test_discover_scan_executes_and_emits_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Redirect the witness log to tmp_path so we don't pollute runtime_state/.
    monkeypatch.setattr(entry, "RUNTIME_ROOT", tmp_path)
    out = entry.command_model_executor(_ctx("scan env-test"))
    assert "command: /discover scan env-test" in out
    assert "status: executed" in out
    assert "scan_id:" in out
    assert "total_agents_found:" in out
    assert "witness_events_emitted:" in out
