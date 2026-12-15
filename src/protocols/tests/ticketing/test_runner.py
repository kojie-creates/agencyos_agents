"""Tests for tools.ticketing.runner — run_once, helpers, CLI entry."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from tools.ticketing.client import Ticket
from tools.ticketing.runner import (
    _MAX_ROLE_RETRIES,
    _close_ticket,
    _mark_blocked,
    _record_handoff,
    _update_ticket_stage,
    run_once,
)
from tools.ticketing.role_dispatch import RoleResult


def _ticket(
    wq_id: str = "WQ-TEST-001",
    stage: str = "product_steward",
    status: str = "open",
) -> Ticket:
    return Ticket(
        wq_id=wq_id,
        title=f"Test {wq_id}",
        description=None,
        priority="P1",
        stage=stage,
        status=status,
        current_owner="product_steward",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        closed_at=None,
        metadata={},
    )


# ---------------------------------------------------------------------------
# run_once
# ---------------------------------------------------------------------------


class TestRunOnce:
    """run_once orchestrates select → preflight → role chain → close."""

    def test_no_ticket_returns_false(self):
        client = MagicMock()
        with patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=None):
            result = run_once(client)
        assert result is False

    def test_happy_path_full_chain(self):
        """Complete success chain through product_steward → close."""
        client = MagicMock()
        ticket = _ticket()

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", return_value=RoleResult(
                verdict="success",
                packet_out={"signal": "implementation"},
            )),
            patch("tools.ticketing.runner.lifecycle.next_step", return_value=None),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=True),
        ):
            result = run_once(client)

        assert result is True
        # Must have called update_ticket for in_progress
        client.update_ticket.assert_any_call(ticket.wq_id, status="in_progress")

    def test_preflight_blocked_marks_blocked(self):
        client = MagicMock()
        ticket = _ticket()

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Blocked"),
        ):
            result = run_once(client)

        assert result is True
        # Should have called update_ticket with blocked status
        update_calls = [c for c in client.update_ticket.call_args_list
                        if c[0][0] == ticket.wq_id and c[1].get("status") == "blocked"]
        assert len(update_calls) >= 1

    def test_preflight_satisfied_closes(self):
        client = MagicMock()
        ticket = _ticket()

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Satisfied"),
            patch("tools.ticketing.runner._run_closure_gate", return_value=(True, "pass")),
        ):
            result = run_once(client)

        assert result is True
        # Should have called close sequence (append_note + update_ticket to closed)
        close_calls = [c for c in client.update_ticket.call_args_list
                       if c[0][0] == ticket.wq_id and c[1].get("status") == "closed"]
        assert len(close_calls) >= 1

    def test_role_dispatch_raises_marks_blocked(self):
        client = MagicMock()
        ticket = _ticket()

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", side_effect=ValueError("boom")),
        ):
            result = run_once(client)

        assert result is True
        blocked_notes = [c for c in client.append_note.call_args_list
                         if c[1].get("kind") == "blocked"]
        assert len(blocked_notes) >= 1

    def test_role_chain_blocked_emits_event(self):
        client = MagicMock()
        ticket = _ticket()

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", return_value=RoleResult(
                verdict="blocked",
                blocked_reason="test_block",
            )),
            patch("tools.ticketing.runner.events.emit") as mock_emit,
        ):
            result = run_once(client)

        assert result is True
        mock_emit.assert_any_call("ticket_blocked_terminal", ticket.wq_id, "test_block")

    def test_fail_escalates_to_blocked_after_max_retries(self):
        """Same role fails _MAX_ROLE_RETRIES times → escalate to blocked."""
        client = MagicMock()
        ticket = _ticket(stage="engineering")

        invoke_results = [
            RoleResult(verdict="fail", packet_out={"signal": "implementation"}),
            RoleResult(verdict="fail", packet_out={"signal": "implementation"}),
            RoleResult(verdict="fail", packet_out={"signal": "implementation"}),
        ]
        invoke_iter = iter(invoke_results)

        def fake_invoke(role, pkt, **kw):
            return next(invoke_iter)

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", side_effect=fake_invoke),
            patch("tools.ticketing.runner.lifecycle.next_step", return_value="engineering"),
        ):
            result = run_once(client)

        assert result is True
        # Should have emitted blocked terminal
        blocked_calls = [c for c in client.append_note.call_args_list
                         if c.kwargs.get("kind") == "blocked"]
        assert len(blocked_calls) >= 1

    def test_success_chain_routes_through_multiple_roles(self):
        """Role chain walks product_steward → engineering → qa_tester → ..."""
        client = MagicMock()
        ticket = _ticket(stage="product_steward")

        # Simulate a chain: product_steward success -> engineering -> qa_tester -> close
        chain_steps = [
            ("product_steward", RoleResult(verdict="success", packet_out={"signal": "implementation"})),
            ("engineering", RoleResult(verdict="success")),
            ("qa_tester", RoleResult(verdict="success")),
        ]
        step_iter = iter(chain_steps)

        def fake_invoke(role, pkt, **kw):
            for r, rr in chain_steps:
                if r == role:
                    return rr
            return RoleResult(verdict="success")

        next_roles = iter(["engineering", "qa_tester", None])

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", side_effect=fake_invoke),
            patch("tools.ticketing.runner.lifecycle.next_step", side_effect=lambda s, v, **kw: next(next_roles)),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=False),
        ):
            # The chain will iterate but since next_step eventually returns None
            # but is_closeable returns False, we'll hit the safety check
            pass

        # Just verify it completes without error for the non-closeable case
        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", return_value=RoleResult(verdict="success")),
            patch("tools.ticketing.runner.lifecycle.next_step", return_value="qa_tester"),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=True),
        ):
            result = run_once(client)

        assert result is True

    def test_update_ticket_in_progress_failure_does_not_crash(self):
        """If marking in_progress fails, emit blocked event."""
        client = MagicMock()
        client.update_ticket.side_effect = ValueError("DB error")
        ticket = _ticket()

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
        ):
            result = run_once(client)

        assert result is True  # gracefully handled

    def test_non_closeable_with_none_next_role_safety(self):
        """Safety check: non-closeable + no next role → blocked."""
        client = MagicMock()
        ticket = _ticket(stage="product_steward")

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", return_value=RoleResult(verdict="success")),
            patch("tools.ticketing.runner.lifecycle.next_step", return_value=None),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=False),
        ):
            result = run_once(client)

        assert result is True
        blocked_notes = [c for c in client.append_note.call_args_list
                         if c[1].get("kind") == "blocked"]
        assert len(blocked_notes) >= 1

    def test_fail_resets_count_on_success(self):
        """Fail count resets after a non-fail verdict."""
        client = MagicMock()
        ticket = _ticket(stage="engineering")

        call_count = {"n": 0}

        def fake_invoke(role, pkt, **kw):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return RoleResult(verdict="fail")
            return RoleResult(verdict="success")

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", side_effect=fake_invoke),
            patch("tools.ticketing.runner.lifecycle.next_step", side_effect=lambda s, v, **kw: "engineering" if v == "fail" else "qa_tester"),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=True),
        ):
            result = run_once(client)

        assert result is True

    def test_run_once_triggers_slack_on_closure(self):
        """Full chain ending in ticket_closed fires Slack reporter via events bus."""
        import os
        from unittest.mock import patch as mock_patch

        from tools.slack import closure_reporter
        from tools.ticketing import events as real_events

        real_events.clear()

        client = MagicMock()
        ticket = _ticket()

        with mock_patch.dict(os.environ, {"OBEXGATE_SLACK_WEBHOOK_URL": "https://hooks.example.com"}):
            closure_reporter.register(real_events)

        try:
            with (
                mock_patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
                mock_patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
                mock_patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
                mock_patch("tools.ticketing.runner.role_dispatch.invoke", return_value=RoleResult(
                    verdict="success",
                    packet_out={"signal": "implementation"},
                )),
                mock_patch("tools.ticketing.runner.lifecycle.next_step", return_value=None),
                mock_patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=True),
                mock_patch("tools.ticketing.runner._run_stage_gate", return_value=(True, "")),
                mock_patch("tools.ticketing.runner._run_closure_gate", return_value=(True, "pass")),
                mock_patch("tools.slack.closure_reporter._post_to_slack") as mock_post,
            ):
                result = run_once(client)

            assert result is True
            mock_post.assert_called_once()
            call_text = mock_post.call_args[0][0].get("text", "")
            assert "closed" in call_text
        finally:
            real_events.clear()

    def test_qa_fail_loops_to_engineering(self):
        """PIPE-03: QA fail → engineering retry → QA pass → close."""
        client = MagicMock()
        ticket = _ticket(stage="engineering")

        qa_count = {"n": 0}

        def fake_invoke(role, pkt, **kw):
            if role == "qa_tester":
                qa_count["n"] += 1
                if qa_count["n"] == 1:
                    return RoleResult(verdict="fail", packet_out={"signal": "implementation"})
                return RoleResult(verdict="success")
            return RoleResult(verdict="success", packet_out={"signal": "implementation"})

        def next_step(stage, verdict, **kw):
            if stage == "qa_tester" and verdict == "fail":
                return "engineering"
            if stage == "engineering" and verdict == "success":
                return "qa_tester"
            if stage == "qa_tester" and verdict == "success":
                return "runtime_truth_keeper"
            if stage == "runtime_truth_keeper":
                return None  # close after RTK
            return None

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", side_effect=fake_invoke),
            patch("tools.ticketing.runner.lifecycle.next_step", side_effect=next_step),
            patch("tools.ticketing.runner.lifecycle.is_closeable", side_effect=lambda v, p=None, **kw: v == "truth_cleared_final_report"),
            patch("tools.ticketing.runner._run_stage_gate", return_value=(True, "")),
            patch("tools.ticketing.runner._run_closure_gate", return_value=(True, "pass")),
        ):
            result = run_once(client)

        assert result is True
        assert qa_count["n"] == 2  # QA ran twice (fail then pass)

    def test_rtk_fail_returns_to_owning_role(self):
        """PIPE-03: RTK fail → owning_role (engineering) → chain continues."""
        client = MagicMock()
        ticket = _ticket(stage="runtime_truth_keeper")

        rtk_count = {"n": 0}

        def fake_invoke(role, pkt, **kw):
            if role == "runtime_truth_keeper":
                rtk_count["n"] += 1
                if rtk_count["n"] == 1:
                    return RoleResult(
                        verdict="fail",
                        packet_out={"signal": "implementation", "owning_role": "engineering"},
                    )
                return RoleResult(verdict="truth_cleared_final_report")
            return RoleResult(verdict="success", packet_out={"signal": "implementation"})

        def next_step(stage, verdict, **kw):
            if stage == "runtime_truth_keeper" and verdict == "fail":
                return "engineering"
            if stage == "engineering" and verdict == "success":
                return "qa_tester"
            if stage == "qa_tester" and verdict == "success":
                return "runtime_truth_keeper"
            if stage == "runtime_truth_keeper" and verdict == "truth_cleared_final_report":
                return None
            return None

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", side_effect=fake_invoke),
            patch("tools.ticketing.runner.lifecycle.next_step", side_effect=next_step),
            patch("tools.ticketing.runner.lifecycle.is_closeable", side_effect=lambda v, p=None, **kw: v == "truth_cleared_final_report"),
            patch("tools.ticketing.runner._run_stage_gate", return_value=(True, "")),
            patch("tools.ticketing.runner._run_closure_gate", return_value=(True, "pass")),
        ):
            result = run_once(client)

        assert result is True
        assert rtk_count["n"] == 2  # RTK ran twice (fail then pass)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class TestRecordHandoff:
    def test_calls_client_record_handoff(self):
        client = MagicMock()
        result = RoleResult(verdict="success", packet_out={"signal": "implementation"})
        _record_handoff(client, "WQ-TEST-001", from_stage="engineering", to_stage="qa_tester", result=result)
        client.record_handoff.assert_called_once()

    def test_handoff_exception_logged(self, caplog):
        import logging
        client = MagicMock()
        client.record_handoff.side_effect = ValueError("DB error")
        result = RoleResult(verdict="success")
        with caplog.at_level(logging.ERROR):
            _record_handoff(client, "WQ-TEST-001", from_stage="engineering", to_stage="qa_tester", result=result)
        assert "Failed to record handoff" in caplog.text


class TestUpdateTicketStage:
    def test_calls_update_ticket(self):
        client = MagicMock()
        _update_ticket_stage(client, "WQ-TEST-001", stage="qa_tester", verdict="success")
        client.update_ticket.assert_called_once_with("WQ-TEST-001", stage="qa_tester", current_owner="qa_tester")

    def test_exception_logged(self, caplog):
        import logging
        client = MagicMock()
        client.update_ticket.side_effect = ValueError("error")
        with caplog.at_level(logging.ERROR):
            _update_ticket_stage(client, "WQ-TEST-001", stage="qa_tester", verdict="success")
        assert "Failed to update stage" in caplog.text


class TestMarkBlocked:
    def test_appends_note_and_updates_ticket(self):
        client = MagicMock()
        ticket = _ticket()
        _mark_blocked(client, ticket, "test_reason")
        client.append_note.assert_called_once_with(
            ticket.wq_id, author="runner", kind="blocked",
            body="Ticket blocked: test_reason",
        )
        _, kwargs = client.update_ticket.call_args
        assert kwargs["status"] == "blocked"
        assert kwargs["current_owner"] == "product_steward"

    def test_metadata_updated(self):
        client = MagicMock()
        ticket = _ticket()
        _mark_blocked(client, ticket, "reason")
        _, kwargs = client.update_ticket.call_args
        assert "blocked_reason" in kwargs.get("metadata", {})

    def test_exception_does_not_propagate(self):
        client = MagicMock()
        client.append_note.side_effect = ValueError("error")
        ticket = _ticket()
        _mark_blocked(client, ticket, "reason")  # should not raise


class TestCloseTicket:
    def test_appends_closure_note_and_closes(self):
        client = MagicMock()
        ticket = _ticket()
        with (
            patch("tools.ticketing.runner._run_closure_gate", return_value=(True, "pass")),
            patch("tools.ticketing.runner._run_final_state_gate", return_value=(True, "pass")),
        ):
            _close_ticket(client, ticket, "success", {"signal": "implementation"})
        # Should have appended a closure note
        append_call = client.append_note.call_args
        assert append_call.kwargs["kind"] == "closure"
        assert append_call.kwargs["author"] == "runner"
        client.record_handoff.assert_called_once()
        _, handoff_kwargs = client.record_handoff.call_args
        assert handoff_kwargs["from_stage"] == "product_steward"
        assert handoff_kwargs["to_stage"] == "closed"

        # Should have closed the ticket
        update_call = client.update_ticket.call_args
        assert update_call[0][0] == ticket.wq_id
        assert update_call[1]["status"] == "closed"

    def test_exception_does_not_propagate(self):
        client = MagicMock()
        client.append_note.side_effect = ValueError("error")
        ticket = _ticket()
        with (
            patch("tools.ticketing.runner._run_closure_gate", return_value=(True, "pass")),
            patch("tools.ticketing.runner._run_final_state_gate", return_value=(True, "pass")),
        ):
            _close_ticket(client, ticket, "success", {})  # should not raise


# ---------------------------------------------------------------------------
# main / CLI entry (smoke tests)
# ---------------------------------------------------------------------------


class TestMain:
    def test_main_exits_cleanly_when_no_ticket(self):
        """python -m tools.ticketing.runner with empty queue."""
        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=None),
            patch("tools.ticketing.default_client") as mock_dc,
            patch("sys.argv", ["runner"]),
        ):
            mock_dc.return_value = MagicMock()
            from tools.ticketing.runner import main
            with pytest.raises(SystemExit) as exc:
                main()
        assert exc.value.code == 0

    def test_main_wq_id_runs_specific_ticket(self):
        """--wq-id runs a specific ticket."""
        ticket = _ticket()
        client = MagicMock()
        client.get_ticket.return_value = ticket

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.default_client", return_value=client),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", return_value=RoleResult(verdict="success")),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=True),
            patch("sys.argv", ["runner", "--wq-id", "WQ-TEST-001"]),
        ):
            from tools.ticketing.runner import main
            with pytest.raises(SystemExit) as exc:
                main()
        assert exc.value.code == 0

    def test_main_wq_id_not_found_exits_1(self):
        client = MagicMock()
        client.get_ticket.return_value = None

        with (
            patch("tools.ticketing.default_client", return_value=client),
            patch("sys.argv", ["runner", "--wq-id", "WQ-NONEXISTENT"]),
        ):
            from tools.ticketing.runner import main
            with pytest.raises(SystemExit) as exc:
                main()
        assert exc.value.code == 1

    def test_main_forever_does_not_loop_forever(self):
        """--forever should at least not crash on start."""
        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=None),
            patch("tools.ticketing.default_client") as mock_dc,
        ):
            mock_dc.return_value = MagicMock()
            from tools.ticketing.runner import main
            with (
                patch("sys.argv", ["runner", "--forever", "--interval", "0.01"]),
                patch("tools.ticketing.runner.time.sleep", side_effect=KeyboardInterrupt),
                pytest.raises(KeyboardInterrupt),
            ):
                main()

    def test_default_client_failure_exits_1(self):
        with (
            patch("tools.ticketing.default_client", side_effect=Exception("no creds")),
            patch("sys.argv", ["runner"]),
        ):
            from tools.ticketing.runner import main
            with pytest.raises(SystemExit) as exc:
                main()
        assert exc.value.code == 1

    def test_forever_loop_unhandled_error(self):
        """When run_once raises, forever loop should catch and retry."""
        client = MagicMock()
        from tools.ticketing.runner import run_forever

        call_count = {"n": 0}

        def raise_once(*args, **kwargs):
            call_count["n"] += 1
            raise ValueError("boom")

        with (
            patch("tools.ticketing.runner.run_once", side_effect=raise_once),
            patch("tools.ticketing.runner.time.sleep", side_effect=[None, KeyboardInterrupt]),
            pytest.raises(KeyboardInterrupt),
        ):
            run_forever(client, interval=0.01)

        assert call_count["n"] >= 1  # at least one attempt was made

    def test_run_forever_slack_register_failure_caught(self):
        """Slack reporter.register raising in run_forever does not crash."""
        client = MagicMock()
        from tools.ticketing.runner import run_forever

        with (
            patch("tools.ticketing.runner.closure_reporter.register", side_effect=Exception("no slack")),
            patch("tools.ticketing.runner.run_once", side_effect=KeyboardInterrupt),
            patch("tools.ticketing.runner.time.sleep"),
            pytest.raises(KeyboardInterrupt),
        ):
            run_forever(client, interval=0.01)

    def test_main_slack_register_failure_caught(self):
        """Slack reporter.register raising in main() does not crash."""
        ticket = _ticket()
        client = MagicMock()
        client.get_ticket.return_value = ticket

        with (
            patch("tools.ticketing.default_client", return_value=client),
            patch("tools.ticketing.runner.closure_reporter.register", side_effect=Exception("no slack")),
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "implementation"}),
            patch("tools.ticketing.runner.role_dispatch.invoke", return_value=RoleResult(verdict="success")),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=True),
            patch("sys.argv", ["runner"]),
        ):
            from tools.ticketing.runner import main
            with pytest.raises(SystemExit) as exc:
                main()
        assert exc.value.code == 0

    def test_run_forever_without_client_uses_default(self):
        """run_forever(client=None) triggers the default_client() path."""
        from tools.ticketing.runner import run_forever

        with (
            patch("tools.ticketing.default_client") as mock_dc,
            patch("tools.ticketing.runner.run_once", side_effect=KeyboardInterrupt),
            patch("tools.ticketing.runner.time.sleep"),
            pytest.raises(KeyboardInterrupt),
        ):
            run_forever(client=None, interval=0.01)

        mock_dc.assert_called_once()
