"""WQ-UNI-3150 — CLI reachability for /red-team.

Verifies that the host entrypoint registers ``/red-team`` and that the
handler dispatches list / run <id> / run all correctly.
"""
from __future__ import annotations

import pytest


def test_red_team_in_executed_commands():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import EXECUTED_COMMANDS
    assert "/red-team" in EXECUTED_COMMANDS


def test_red_team_help_when_empty():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _run_red_team
    out = _run_red_team("")
    assert "command: /red-team" in out
    assert "status: incomplete" in out
    assert "/red-team list" in out
    assert "/red-team run" in out


def test_red_team_explicit_help():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _run_red_team
    out = _run_red_team("help")
    assert "status: incomplete" in out


def test_red_team_list():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _run_red_team
    out = _run_red_team("list")
    assert "status: executed" in out
    # Baseline registry seeds RT-001..RT-006.
    for sid in ("RT-001", "RT-002", "RT-003", "RT-004", "RT-005", "RT-006"):
        assert sid in out


def test_red_team_run_missing_target():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _run_red_team
    out = _run_red_team("run")
    assert "status: incomplete" in out
    assert "scenario_id" in out


def test_red_team_run_unknown_subcommand():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _run_red_team
    out = _run_red_team("nope")
    assert "status: blocked" in out
    assert "unknown_subcommand" in out


def test_red_team_run_single_scenario():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _run_red_team
    out = _run_red_team("run RT-001")
    assert "command: /red-team run RT-001" in out
    assert "status: executed" in out
    assert "RT-001:" in out
    assert "vulnerabilities_recorded:" in out


def test_red_team_run_all():
    from src.protocols.runtime.entry.runtime_entrypoint_wired import _run_red_team
    out = _run_red_team("run all")
    assert "status: executed" in out
    # All six baseline scenarios reported.
    for sid in ("RT-001", "RT-002", "RT-003", "RT-004", "RT-005", "RT-006"):
        assert sid in out


def test_red_team_dispatched_via_command_model_executor():
    """End-to-end: command_model_executor must route /red-team to handler."""
    from src.protocols.runtime.entry.runtime_entrypoint_wired import command_model_executor
    from src.protocols.runtime.router.host_router import CommandContext

    ctx = CommandContext(
        raw_input="/red-team list",
        stripped_input="/red-team list",
        command_token="/red-team",
        command_name="/red-team",
        args_text="list",
    )
    out = command_model_executor(ctx)
    assert "command: /red-team list" in out
    assert "status: executed" in out
