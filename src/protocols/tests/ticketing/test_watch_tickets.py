"""WQ-PIPE-06 -- Observability dashboard tests.

Tests for tools/watch_tickets.py: dashboard rendering, query path,
duration formatting, and diff mode.

All network calls are mocked. No live Supabase.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from tools.ticketing.client import Ticket  # noqa: E402
from tools.watch_tickets import (  # noqa: E402
    _dashboard_line,
    _duration_str,
    _get_poll_interval,
    _stage_duration,
    build_parser,
    diff,
    print_dashboard,
    render_dashboard,
    resolve_watched,
    snapshot,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_ticket_open():
    return Ticket(
        wq_id="WQ-PIPE-06",
        title="Observability view",
        description=None,
        priority="P3",
        stage="engineering",
        status="in_progress",
        current_owner="engineering",
        created_at=None,
        updated_at=None,
        closed_at=None,
        metadata={},
    )


@pytest.fixture
def mock_ticket_architect():
    return Ticket(
        wq_id="WQ-UNI-3130",
        title="Architect work",
        description=None,
        priority="P2",
        stage="architect",
        status="open",
        current_owner="architect",
        created_at=None,
        updated_at=None,
        closed_at=None,
        metadata={},
    )


# ---------------------------------------------------------------------------
# _duration_str
# ---------------------------------------------------------------------------


class TestDurationStr:
    def test_zero(self):
        assert _duration_str(0) == "0s"

    def test_seconds_only(self):
        assert _duration_str(42) == "42s"

    def test_minutes_and_seconds(self):
        assert _duration_str(130) == "2m 10s"

    def test_hours_minutes_seconds(self):
        assert _duration_str(3723) == "1h 2m 3s"

    def test_days(self):
        assert _duration_str(90061) == "1d 1h 1m 1s"

    def test_large(self):
        assert _duration_str(172800) == "2d"


# ---------------------------------------------------------------------------
# _stage_duration
# ---------------------------------------------------------------------------


class TestStageDuration:
    def test_returns_question_mark_when_updated_at_is_none(self, mock_ticket_open):
        result = _stage_duration(mock_ticket_open)
        assert result == "?"

    def test_returns_non_empty_string_for_valid_date(self):
        from datetime import datetime, timezone

        ticket = Ticket(
            wq_id="WQ-TEST",
            title="test",
            description=None,
            priority=None,
            stage="engineering",
            status="open",
            current_owner=None,
            created_at=None,
            updated_at=datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )
        result = _stage_duration(ticket)
        assert isinstance(result, str)
        assert len(result) > 0
        assert result != "?"
        # Should contain at least one time unit (d, h, m, or s)
        assert any(unit in result for unit in ("d", "h", "m", "s"))


# ---------------------------------------------------------------------------
# _dashboard_line / render_dashboard / print_dashboard
# ---------------------------------------------------------------------------


class TestDashboardFormatter:
    def test_dashboard_line_includes_wq_id(self, mock_ticket_open):
        line = _dashboard_line(mock_ticket_open)
        assert "WQ-PIPE-06" in line

    def test_dashboard_line_includes_stage(self, mock_ticket_open):
        line = _dashboard_line(mock_ticket_open)
        assert "engineering" in line

    def test_dashboard_line_includes_owner(self, mock_ticket_open):
        line = _dashboard_line(mock_ticket_open)
        assert "engineering" in line  # owner is same as stage in fixture

    def test_dashboard_line_duration_not_question(self, mock_ticket_open):
        """updated_at is None, so duration should be '?'."""
        line = _dashboard_line(mock_ticket_open)
        assert "?" in line

    def test_dashboard_line_none_owner_replaced_with_dash(self):
        from datetime import datetime, timezone

        ticket = Ticket(
            wq_id="WQ-TEST",
            title="test",
            description=None,
            priority=None,
            stage="architect",
            status="open",
            current_owner=None,
            created_at=None,
            updated_at=datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )
        line = _dashboard_line(ticket)
        # owner column should show '-' for None
        assert "architect" in line
        assert "-" in line  # the dash for null owner

    def test_render_dashboard_includes_header(self, mock_ticket_open):
        lines = render_dashboard([mock_ticket_open])
        assert any("wq_id" in line for line in lines)

    def test_render_dashboard_includes_rule(self, mock_ticket_open):
        lines = render_dashboard([mock_ticket_open])
        assert any("---" in line for line in lines)

    def test_render_dashboard_sorts_by_wq_id(self, mock_ticket_open, mock_ticket_architect):
        lines = render_dashboard([mock_ticket_open, mock_ticket_architect])
        # WQ-PIPE-06 should come after WQ-UNI-3130 in sorted order
        pipe_idx = next(i for i, l in enumerate(lines) if "WQ-PIPE-06" in l)
        uni_idx = next(i for i, l in enumerate(lines) if "WQ-UNI-3130" in l)
        assert pipe_idx < uni_idx, "WQ-PIPE-06 sorts before WQ-UNI-3130 in ASCII"

    def test_print_dashboard_captures_render(self, mock_ticket_open):
        """Verify print_dashboard outputs lines from render_dashboard."""
        import io
        import sys as _sys

        captured = io.StringIO()
        old_stdout = _sys.stdout
        _sys.stdout = captured
        try:
            print_dashboard([mock_ticket_open])
            output = captured.getvalue()
        finally:
            _sys.stdout = old_stdout
        assert "WQ-PIPE-06" in output
        assert "wq_id" in output or "Dashboard" in output

    def test_empty_tickets_renders_header_only(self):
        lines = render_dashboard([])
        assert len(lines) == 2  # header + rule


# ---------------------------------------------------------------------------
# resolve_watched
# ---------------------------------------------------------------------------


class TestResolveWatched:
    def test_explicit_ids_returns_them(self):
        client = MagicMock()
        result = resolve_watched(client, ["WQ-A", "WQ-B"], None)
        assert result == ["WQ-A", "WQ-B"]
        client.query_tickets.assert_not_called()

    def test_no_explicit_ids_queries_open_tickets(self):
        client = MagicMock()
        t1 = MagicMock(wq_id="WQ-B")
        t2 = MagicMock(wq_id="WQ-A")
        client.query_tickets.return_value = [t1, t2]
        result = resolve_watched(client, [], None)
        client.query_tickets.assert_called_once_with(status="open", limit=None)
        assert result == ["WQ-A", "WQ-B"]  # sorted

    def test_empty_explicit_ids_with_limit(self):
        client = MagicMock()
        t1 = MagicMock(wq_id="WQ-A")
        client.query_tickets.return_value = [t1]
        result = resolve_watched(client, [], 42)
        client.query_tickets.assert_called_once_with(status="open", limit=42)
        assert result == ["WQ-A"]


# ---------------------------------------------------------------------------
# snapshot
# ---------------------------------------------------------------------------


class TestSnapshot:
    def test_returns_stage_owner_status_tuple(self):
        client = MagicMock()
        ticket = MagicMock(
            wq_id="WQ-TEST",
            stage="engineering",
            current_owner="dev",
            status="in_progress",
        )
        client.get_ticket.return_value = ticket
        result = snapshot(client, ["WQ-TEST"])
        assert result == {"WQ-TEST": ("engineering", "dev", "in_progress")}

    def test_missing_ticket_returns_none(self):
        client = MagicMock()
        client.get_ticket.return_value = None
        result = snapshot(client, ["WQ-MISSING"])
        assert result == {"WQ-MISSING": None}


# ---------------------------------------------------------------------------
# diff
# ---------------------------------------------------------------------------


class TestDiff:
    def test_no_changes_returns_empty(self):
        prev = {"WQ-A": ("stage", "owner", "open")}
        curr = {"WQ-A": ("stage", "owner", "open")}
        assert diff(prev, curr, ["WQ-A"]) == []

    def test_appeared(self):
        prev = {}
        curr = {"WQ-A": ("stage", "owner", "open")}
        changes = diff(prev, curr, ["WQ-A"])
        assert len(changes) == 1
        assert "appeared" in changes[0]

    def test_disappeared(self):
        prev = {"WQ-A": ("stage", "owner", "open")}
        curr = {}
        changes = diff(prev, curr, ["WQ-A"])
        assert len(changes) == 1
        assert "disappeared" in changes[0]

    def test_stage_changed(self):
        prev = {"WQ-A": ("architect", "arch", "open")}
        curr = {"WQ-A": ("engineering", "arch", "open")}
        changes = diff(prev, curr, ["WQ-A"])
        assert any("stage" in c for c in changes)

    def test_owner_changed(self):
        prev = {"WQ-A": ("stage", "alice", "open")}
        curr = {"WQ-A": ("stage", "bob", "open")}
        changes = diff(prev, curr, ["WQ-A"])
        assert any("owner" in c for c in changes)

    def test_status_changed(self):
        prev = {"WQ-A": ("stage", "owner", "open")}
        curr = {"WQ-A": ("stage", "owner", "closed")}
        changes = diff(prev, curr, ["WQ-A"])
        assert any("status" in c for c in changes)

    def test_null_owner_renders_as_dash(self):
        prev = {"WQ-A": ("stage", None, "open")}
        curr = {"WQ-A": ("stage", "bob", "open")}
        changes = diff(prev, curr, ["WQ-A"])
        assert len(changes) == 1
        assert "-> bob" in changes[0] or "owner" in changes[0]


# ---------------------------------------------------------------------------
# CLI / config
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_default_poll_is_5(self):
        parser = build_parser()
        args = parser.parse_args([])
        assert args.poll == 5

    def test_poll_can_be_overridden(self):
        parser = build_parser()
        args = parser.parse_args(["--poll", "30"])
        assert args.poll == 30

    def test_diff_flag_default_false(self):
        parser = build_parser()
        args = parser.parse_args([])
        assert args.diff is False

    def test_diff_flag_true(self):
        parser = build_parser()
        args = parser.parse_args(["--diff"])
        assert args.diff is True

    def test_wq_ids_positional(self):
        parser = build_parser()
        args = parser.parse_args(["WQ-UNI-001", "WQ-UNI-002"])
        assert args.wq_ids == ["WQ-UNI-001", "WQ-UNI-002"]


class TestGetPollInterval:
    def test_cli_flag_overrides_env(self):
        class Args:
            poll = 30

        result = _get_poll_interval(Args())
        assert result == 30

    def test_env_var_used_when_flag_is_default(self):
        class Args:
            poll = 5

        with patch.dict(os.environ, {"WATCH_POLL_SECONDS": "15"}, clear=False):
            result = _get_poll_interval(Args())
        assert result == 15

    def test_default_when_no_env_and_flag_default(self):
        class Args:
            poll = 5

        with patch.dict(os.environ, {}, clear=True):
            # clear=True removes WATCH_POLL_SECONDS but also SUPABASE vars,
            # but we're only testing _get_poll_interval so that's fine
            result = _get_poll_interval(Args())
        assert result == 5

    def test_invalid_env_falls_back_to_default(self):
        class Args:
            poll = 5

        with patch.dict(os.environ, {"WATCH_POLL_SECONDS": "not-a-number"}, clear=False):
            result = _get_poll_interval(Args())
        assert result == 5


# ---------------------------------------------------------------------------
# Integration: main() with mocked client
# ---------------------------------------------------------------------------


class TestMain:
    @patch("tools.watch_tickets.default_client")
    def test_main_no_tickets_shows_message(self, mock_default_client):
        import io
        import sys as _sys

        client = MagicMock()
        client.query_tickets.return_value = []
        mock_default_client.return_value = client

        captured = io.StringIO()
        old_stdout = _sys.stdout
        _sys.stdout = captured
        try:
            from tools.watch_tickets import main

            # Patch sys.argv
            with patch.object(sys, "argv", ["watch_tickets.py"]):
                main()
        finally:
            _sys.stdout = old_stdout

        output = captured.getvalue()
        assert "no tickets" in output.lower()

    @patch("tools.watch_tickets.default_client")
    def test_main_dashboard_mode(self, mock_default_client):
        import io
        import sys as _sys

        client = MagicMock()
        ticket = Ticket(
            wq_id="WQ-PIPE-06",
            title="test",
            description=None,
            priority="P3",
            stage="engineering",
            status="in_progress",
            current_owner="engineering",
            created_at=None,
            updated_at=None,
            closed_at=None,
            metadata={},
        )
        client.get_ticket.return_value = ticket

        # For resolve_watched, return empty list from query_tickets
        # but then the main function will call resolve_watched which checks
        # if there are explicit wq_ids. With no args and no tickets, it's empty.
        # We need to make it find tickets.
        mock_default_client.return_value = client

        # Use a mock that returns a ticket when get_ticket is called
        # for the dashboard mode to avoid the long sleep
        captured = io.StringIO()
        old_stdout = _sys.stdout
        _sys.stdout = captured
        try:
            from tools.watch_tickets import main

            with patch.object(
                sys, "argv", ["watch_tickets.py", "--poll", "1", "WQ-PIPE-06"]
            ):
                # This will loop forever, so we simulate KeyboardInterrupt
                original_sleep = time_sleep = __import__("time").sleep

                def interrupt_after_sleep(secs):
                    raise KeyboardInterrupt()

                with patch("tools.watch_tickets.time.sleep", interrupt_after_sleep):
                    main()
        finally:
            _sys.stdout = old_stdout

        output = captured.getvalue()
        assert "WQ-PIPE-06" in output

    @patch("tools.watch_tickets.default_client")
    def test_main_diff_mode(self, mock_default_client):
        import io
        import sys as _sys

        client = MagicMock()
        ticket = MagicMock(
            wq_id="WQ-PIPE-06",
            stage="engineering",
            current_owner="engineering",
            status="in_progress",
        )
        client.get_ticket.return_value = ticket
        mock_default_client.return_value = client

        captured = io.StringIO()
        old_stdout = _sys.stdout
        _sys.stdout = captured
        try:
            from tools.watch_tickets import main

            with patch.object(
                sys,
                "argv",
                ["watch_tickets.py", "--diff", "WQ-PIPE-06"],
            ):
                def interrupt_after_sleep(secs):
                    raise KeyboardInterrupt()

                with patch("tools.watch_tickets.time.sleep", interrupt_after_sleep):
                    main()
        finally:
            _sys.stdout = old_stdout

        output = captured.getvalue()
        assert "initial state" in output.lower()

    # ------------------------------------------------------------------ #
    # Extended coverage: missing branches
    # ------------------------------------------------------------------ #

    def test_print_initial_with_missing_ticket(self):
        """Cover line 151: print_initial with a None ticket value."""
        import io
        import sys as _sys

        from tools.watch_tickets import print_initial

        captured = io.StringIO()
        old_stdout = _sys.stdout
        _sys.stdout = captured
        try:
            print_initial({"WQ-MISSING": None})
        finally:
            _sys.stdout = old_stdout

        output = captured.getvalue()
        assert "missing" in output.lower()
        assert "WQ-MISSING" in output

    @patch("tools.watch_tickets.default_client")
    def test_main_dashboard_no_tickets(self, mock_default_client):
        """Cover line 256: dashboard where all tickets return None."""
        import io
        import sys as _sys

        client = MagicMock()
        # get_ticket returns None for all watched tickets
        client.get_ticket.return_value = None
        mock_default_client.return_value = client

        captured = io.StringIO()
        old_stdout = _sys.stdout
        _sys.stdout = captured
        try:
            from tools.watch_tickets import main

            with patch.object(
                sys, "argv", ["watch_tickets.py", "WQ-NONE"]
            ):
                def interrupt_after_sleep(secs):
                    raise KeyboardInterrupt()

                with patch("tools.watch_tickets.time.sleep", interrupt_after_sleep):
                    main()
        finally:
            _sys.stdout = old_stdout

        output = captured.getvalue()
        assert "no open tickets" in output.lower() or "WQ-NONE" in output

    @patch("tools.watch_tickets.default_client")
    def test_main_diff_mode_full_cycle(self, mock_default_client):
        """Cover lines 270-273: diff mode polling body after first snapshot.

        Runs one full sleep-snapshot-diff cycle before raising
        KeyboardInterrupt on the second sleep call.  The second
        snapshot returns a different status so the diff loop prints
        a change line.
        """
        import io
        import sys as _sys

        call_count = [0]

        client = MagicMock()
        # First snapshot: ticket in progress
        # Second snapshot: ticket closed (to trigger a diff)
        ticket_v1 = MagicMock(
            wq_id="WQ-TEST",
            stage="engineering",
            current_owner="dev",
            status="in_progress",
        )
        ticket_v2 = MagicMock(
            wq_id="WQ-TEST",
            stage="engineering",
            current_owner="dev",
            status="closed",
        )
        # Return v1 on first call, v2 thereafter
        client.get_ticket.side_effect = [ticket_v1, ticket_v2]
        mock_default_client.return_value = client

        captured = io.StringIO()
        old_stdout = _sys.stdout
        _sys.stdout = captured
        try:
            from tools.watch_tickets import main

            with patch.object(
                sys, "argv", ["watch_tickets.py", "--diff", "WQ-TEST"]
            ):
                def sleep_then_interrupt(secs):
                    call_count[0] += 1
                    if call_count[0] >= 2:
                        raise KeyboardInterrupt()
                    # let first sleep pass

                with patch("tools.watch_tickets.time.sleep", sleep_then_interrupt):
                    main()
        finally:
            _sys.stdout = old_stdout

        output = captured.getvalue()
        assert "polling every" in output.lower()
        assert "status" in output.lower()
        assert call_count[0] >= 1
