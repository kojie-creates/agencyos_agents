"""Tests for tools.validate.closure_gate — WQ-UNI-3479 closure enforcement.

Verifies that the closure gate correctly blocks close when evidence is missing
and passes when evidence is complete.
"""
from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from tools.ticketing.client import (
    Filter,
    Handoff,
    Note,
    Ticket,
    TicketingClient,
)
from tools.validate.closure_gate import check as closure_check


# ---------------------------------------------------------------------------
# Fake backend — in-memory storage for tickets, notes, handoffs
# ---------------------------------------------------------------------------


class FakeBackend:
    """In-memory backend supporting tickets, ticket_notes, and handoffs tables."""

    def __init__(self) -> None:
        self.tickets: dict[str, dict[str, Any]] = {}
        self.notes: list[dict[str, Any]] = []
        self.handoffs: list[dict[str, Any]] = []
        self._next_id = 1

    def _next(self) -> int:
        nid = self._next_id
        self._next_id += 1
        return nid

    def insert(self, table: str, rows: list[dict], *, returning: bool = False) -> list[dict]:
        out: list[dict] = []
        for r in rows:
            row = dict(r)
            if table == "tickets":
                self.tickets[r["wq_id"]] = row
                out.append(row)
            elif table in ("ticket_notes", "notes"):
                row["id"] = self._next()
                row["created_at"] = datetime.now(timezone.utc).isoformat()
                self.notes.append(row)
                out.append(row)
            elif table == "handoffs":
                row["id"] = self._next()
                row["created_at"] = datetime.now(timezone.utc).isoformat()
                self.handoffs.append(row)
                out.append(row)
        return out

    def select(
        self,
        table: str,
        *,
        filters: tuple = (),
        columns: list | None = None,
        order: tuple = (),
        limit: int | None = None,
    ) -> list[dict]:
        if table == "tickets":
            results = list(self.tickets.values())
        elif table in ("ticket_notes", "notes"):
            results = list(self.notes)
        elif table == "handoffs":
            results = list(self.handoffs)
        else:
            return []
        for f in filters:
            results = [r for r in results if _apply_filter(r, f)]
        if limit is not None:
            results = results[:limit]
        return results

    def update(self, *a: Any, **kw: Any) -> list[dict]:
        return []

    def upsert(self, *a: Any, **kw: Any) -> list[dict]:
        return []

    def delete(self, *a: Any, **kw: Any) -> None:
        pass

    # Unused
    def rpc(self, *a: Any, **kw: Any) -> Any: raise NotImplementedError
    def execute_raw(self, *a: Any, **kw: Any) -> Any: raise NotImplementedError
    def transaction(self) -> Any: raise NotImplementedError


def _apply_filter(row: dict, f: Filter) -> bool:
    if f.op == "eq":
        return row.get(f.column) == f.value
    return True


def _make_client(backend: FakeBackend) -> TicketingClient:
    c = TicketingClient.__new__(TicketingClient)
    c._backend = backend
    return c


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

WQ_ID = "WQ-UNI-3479"

_REQUIRED_EDGES = [
    ("product_steward", "architect"),
    ("architect", "engineering"),
    ("engineering", "qa_tester"),
    ("qa_tester", "runtime_truth_keeper"),
    ("runtime_truth_keeper", "product_steward"),
    ("product_steward", "closed"),
]

_REQUIRED_NOTES = [
    ("ps_handoff", "Product Steward routing note"),
    ("engineering_approval_requested", "Engineering approval requested"),
    ("qa_promotion_attestation", "QA attestation body"),
    ("qa_validation_complete", "QA validation passed"),
    ("truth_validation_complete", "RTK truth validation passed"),
]


def _setup_complete_backend() -> FakeBackend:
    """Build a backend with all evidence present."""
    backend = FakeBackend()
    backend.insert("tickets", [{
        "wq_id": WQ_ID,
        "title": "Test Ticket",
        "description": None,
        "priority": "P1",
        "stage": "closed",
            "status": "closed",
        "current_owner": "product_steward",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
            "closed_at": datetime.now(timezone.utc).isoformat(),
        "metadata": {},
        "active_coordinator": None,
        "coordinator_lock_expires_at": None,
    }])
    for kind, body in _REQUIRED_NOTES:
        backend.insert("ticket_notes", [{
            "wq_id": WQ_ID,
            "author": "test",
            "kind": kind,
            "body": body,
        }])
    for from_s, to_s in _REQUIRED_EDGES:
        backend.insert("handoffs", [{
            "wq_id": WQ_ID,
            "from_stage": from_s,
            "to_stage": to_s,
            "packet": {},
            "created_by": "test",
            "from_owner": from_s,
            "to_owner": to_s,
        }])
    return backend


def _setup_handoff_files(wq_id: str, repo_root: Path) -> list[Path]:
    """Create all 4 required handoff artifact files under repo_root/team/handoffs/."""
    handoff_dir = repo_root / "team" / "handoffs"
    handoff_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for suffix in [
        "_architect_design.md",
        "_engineering_to_qa.md",
        "_qa_to_truth_keeper.md",
        "_truth_keeper_validation.md",
    ]:
        p = handoff_dir / f"{wq_id}{suffix}"
        p.write_text(f"# {wq_id} {suffix}\n\nTest content.")
        files.append(p)
    return files


def _mock_git_run(stdout: str = "abc1234 feat(WQ-UNI-3479): test commit\n") -> MagicMock:
    """Return a mock CompletedProcess for subprocess.run."""
    m = MagicMock()
    m.returncode = 0
    m.stdout = stdout
    m.stderr = ""
    return m


# ---------------------------------------------------------------------------
# Unit tests — individual checks
# ---------------------------------------------------------------------------


class TestClosureGateAllPresent:
    """Closure gate passes when all evidence is present."""

    def test_all_evidence_present(self, tmp_path: Path):
        backend = _setup_complete_backend()
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is True, f"Expected pass, got: {messages}"
        assert any("COMMIT PASS" in m for m in messages)
        assert any("QA PASS" in m for m in messages)
        assert any("RTK PASS" in m for m in messages)
        assert any("HANDOFFS PASS" in m for m in messages)
        assert any("NOTES PASS" in m for m in messages)
        assert any("ARTIFACTS PASS" in m for m in messages)

    def test_skip_commit_bypasses_git_check(self, tmp_path: Path):
        backend = _setup_complete_backend()
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with patch("tools.validate.closure_gate.REPO_ROOT", tmp_path):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=True)

        assert passed is True
        # COMMIT check should not appear in messages
        assert not any("COMMIT" in m for m in messages)


class TestClosureGateMissingEvidence:
    """Each missing evidence type causes closure gate to fail."""

    def test_missing_commit(self, tmp_path: Path):
        backend = _setup_complete_backend()
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr="")),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is False
        assert any("COMMIT FAIL" in m for m in messages)

    def test_missing_qa_note(self, tmp_path: Path):
        backend = _setup_complete_backend()
        # Remove QA notes
        backend.notes = [n for n in backend.notes
                         if n["kind"] not in ("qa_validation_complete",)]
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is False
        assert any("QA FAIL" in m for m in messages)

    def test_missing_rtk_note(self, tmp_path: Path):
        backend = _setup_complete_backend()
        backend.notes = [n for n in backend.notes
                         if n["kind"] != "truth_validation_complete"]
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is False
        assert any("RTK FAIL" in m for m in messages)

    def test_missing_handoff_edges(self, tmp_path: Path):
        backend = _setup_complete_backend()
        # Remove the QA→RTK handoff edge
        backend.handoffs = [
            h for h in backend.handoffs
            if not (h["from_stage"] == "qa_tester" and h["to_stage"] == "runtime_truth_keeper")
        ]
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is False
        assert any("FAIL:" in m and "handoff" in m.lower() for m in messages)

    def test_missing_required_notes(self, tmp_path: Path):
        backend = _setup_complete_backend()
        # Remove ps_handoff note
        backend.notes = [n for n in backend.notes if n["kind"] != "ps_handoff"]
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is False
        assert any("NOTES FAIL" in m for m in messages)

    def test_ps_routing_accepted_as_ps_handoff(self, tmp_path: Path):
        """ps_routing note kind is accepted as alternate for ps_handoff."""
        backend = _setup_complete_backend()
        backend.notes = [n for n in backend.notes if n["kind"] != "ps_handoff"]
        backend.insert("ticket_notes", [{
            "wq_id": WQ_ID,
            "author": "test",
            "kind": "ps_routing",
            "body": "Product Steward routing",
        }])
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is True

    def test_missing_artifacts(self, tmp_path: Path):
        backend = _setup_complete_backend()
        client = _make_client(backend)
        handoff_dir = tmp_path / "team" / "handoffs"
        handoff_dir.mkdir(parents=True)
        # Only create 2 of 4 files
        (handoff_dir / f"{WQ_ID}_architect_design.md").write_text("test")
        (handoff_dir / f"{WQ_ID}_engineering_to_qa.md").write_text("test")
        # qa_to_truth_keeper.md and truth_keeper_validation.md are missing

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(WQ_ID, client_factory=lambda: client, skip_commit=False)

        assert passed is False
        assert any("ARTIFACTS FAIL" in m for m in messages)

    def test_ticket_not_found(self):
        backend = FakeBackend()
        backend.insert("tickets", [{
            "wq_id": "WQ-OTHER-000", "title": "x", "description": None,
            "priority": "P1", "stage": "open", "status": "open",
            "current_owner": "ps",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "closed_at": None, "metadata": {},
            "active_coordinator": None, "coordinator_lock_expires_at": None,
        }])
        client = _make_client(backend)

        passed, messages = closure_check(WQ_ID, client_factory=lambda: client)
        assert passed is False
        assert any("not found" in m for m in messages)


class TestHandoffCountCheck:
    """WQ-UNI-3414: HANDOFF_COUNT check blocks closure when too few handoffs."""

    def test_pass_when_handoff_count_meets_minimum(self, tmp_path: Path):
        """6 handoffs meets default minimum=6."""
        backend = _setup_complete_backend()
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(
                WQ_ID, client_factory=lambda: client, skip_commit=False
            )

        assert passed is True
        assert any("HANDOFF_COUNT PASS" in m for m in messages)
        assert any("6 handoff(s)" in m for m in messages)

    def test_fail_when_handoff_count_below_minimum(self, tmp_path: Path):
        """Fewer than 6 handoffs should fail HANDOFF_COUNT."""
        backend = _setup_complete_backend()
        # Remove 2 handoffs, leaving 3 — below minimum 5
        backend.handoffs = backend.handoffs[:3]
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with (
            patch("tools.validate.closure_gate.REPO_ROOT", tmp_path),
            patch("subprocess.run", return_value=_mock_git_run()),
        ):
            passed, messages = closure_check(
                WQ_ID, client_factory=lambda: client, skip_commit=False
            )

        assert passed is False
        assert any("HANDOFF_COUNT FAIL" in m for m in messages)
        assert any("3 handoff(s)" in m for m in messages)

    def test_handoff_count_with_skip_commit(self, tmp_path: Path):
        """HANDOFF_COUNT is still checked when COMMIT is skipped."""
        backend = _setup_complete_backend()
        client = _make_client(backend)
        _setup_handoff_files(WQ_ID, tmp_path)

        with patch("tools.validate.closure_gate.REPO_ROOT", tmp_path):
            passed, messages = closure_check(
                WQ_ID, client_factory=lambda: client, skip_commit=True
            )

        assert passed is True
        assert any("HANDOFF_COUNT PASS" in m for m in messages)


# ---------------------------------------------------------------------------
# Runner integration tests — closure gate blocks close when incomplete
# ---------------------------------------------------------------------------


class TestRunnerClosureIntegration:
    """Runner's _close_ticket blocks when closure gate fails."""

    def test_close_ticket_blocked_when_gate_fails(self):
        """_close_ticket should call _mark_blocked when closure gate fails."""
        from tools.ticketing.runner import _close_ticket, _mark_blocked

        client = MagicMock()
        ticket = Ticket(
            wq_id=WQ_ID,
            title="Test",
            description=None,
            priority="P1",
            stage="runtime_truth_keeper",
            status="in_progress",
            current_owner="runtime_truth_keeper",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )

        with patch(
            "tools.ticketing.runner._run_closure_gate",
            return_value=(False, "Closure gate FAIL: missing evidence"),
        ):
            _close_ticket(client, ticket, "truth_cleared_final_report", {})

        # Should NOT have updated ticket to closed
        close_calls = [
            c for c in client.update_ticket.call_args_list
            if c[1].get("status") == "closed"
        ]
        assert len(close_calls) == 0, "Should not close when gate fails"

        # Should have appended gate_failed note
        note_calls = client.append_note.call_args_list
        assert any(
            "Closure gate failed" in (c[1].get("body", ""))
            for c in note_calls
        ), "Should append gate_failed note"

    def test_close_ticket_proceeds_when_gate_passes(self):
        """_close_ticket should update to closed when closure gate passes."""
        from tools.ticketing.runner import _close_ticket

        client = MagicMock()
        ticket = Ticket(
            wq_id=WQ_ID,
            title="Test",
            description=None,
            priority="P1",
            stage="runtime_truth_keeper",
            status="in_progress",
            current_owner="runtime_truth_keeper",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )

        with patch(
            "tools.ticketing.runner._run_closure_gate",
            return_value=(True, "All checks pass"),
        ):
            _close_ticket(client, ticket, "truth_cleared_final_report", {})

        # Should have updated ticket to closed
        close_calls = [
            c for c in client.update_ticket.call_args_list
            if c[1].get("status") == "closed"
        ]
        assert len(close_calls) == 1


class TestRunnerPreflightSatisfied:
    """Preflight Satisfied path runs closure gate before close."""

    def test_satisfied_gate_fail_routes_to_ps(self):
        """When preflight is Satisfied but closure gate fails,
        ticket is routed to product_steward, not closed."""
        from tools.ticketing.runner import run_once

        client = MagicMock()
        ticket = Ticket(
            wq_id=WQ_ID,
            title="Test",
            description=None,
            priority="P1",
            stage="product_steward",
            status="open",
            current_owner="product_steward",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Satisfied"),
            patch(
                "tools.ticketing.runner._run_closure_gate",
                return_value=(False, "FAIL: missing evidence"),
            ),
        ):
            result = run_once(client)

        assert result is True
        # Should have called update_ticket with stage=product_steward (routing back)
        # NOT with status=closed
        update_calls = client.update_ticket.call_args_list
        close_calls = [
            c for c in update_calls
            if c[1].get("status") == "closed"
        ]
        ps_calls = [
            c for c in update_calls
            if c[1].get("stage") == "product_steward"
        ]
        assert len(close_calls) == 0, "Should NOT close when gate fails"
        assert len(ps_calls) >= 1, "Should route back to product_steward"

    def test_satisfied_gate_pass_closes(self):
        """When preflight is Satisfied and closure gate passes, ticket closes."""
        from tools.ticketing.runner import run_once

        client = MagicMock()
        ticket = Ticket(
            wq_id=WQ_ID,
            title="Test",
            description=None,
            priority="P1",
            stage="product_steward",
            status="open",
            current_owner="product_steward",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Satisfied"),
            patch(
                "tools.ticketing.runner._run_closure_gate",
                return_value=(True, "All checks pass"),
            ),
        ):
            result = run_once(client)

        assert result is True
        update_calls = client.update_ticket.call_args_list
        close_calls = [
            c for c in update_calls
            if c[1].get("status") == "closed"
        ]
        assert len(close_calls) == 1, "Should close when gate passes"


class TestRunnerStageGate:
    """Runner invokes stage gates before dispatching roles."""

    def test_gate_failure_blocks_ticket(self):
        """When stage gate fails, ticket is blocked before dispatch."""
        from tools.ticketing.runner import run_once

        client = MagicMock()
        ticket = Ticket(
            wq_id=WQ_ID,
            title="Test",
            description=None,
            priority="P1",
            stage="product_steward",
            status="open",
            current_owner="product_steward",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )

        # Gate passes for product_steward (ungated stage), fails for architect
        def _staged_gate(stage, _handoff_file):
            if stage == "product_steward":
                return (True, "")
            return (False, "FAIL: structural sanity check")

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "structural_design"}),
            patch("tools.ticketing.runner._run_stage_gate", side_effect=_staged_gate),
        ):
            result = run_once(client)

        assert result is True
        blocked_calls = [
            c for c in client.update_ticket.call_args_list
            if c[1].get("status") == "blocked"
        ]
        assert len(blocked_calls) >= 1, "Should mark ticket blocked"

    def test_gate_pass_dispatches_normally(self):
        """When stage gate passes, role dispatch proceeds."""
        from tools.ticketing.runner import run_once
        from tools.ticketing.role_dispatch import RoleResult

        client = MagicMock()
        ticket = Ticket(
            wq_id=WQ_ID,
            title="Test",
            description=None,
            priority="P1",
            stage="product_steward",
            status="open",
            current_owner="product_steward",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            closed_at=None,
            metadata={},
        )

        mock_invoke = MagicMock(return_value=RoleResult(
            verdict="success",
            packet_out={"signal": "structural_design"},
        ))

        # Gate fails for non-product_steward stages to prevent infinite loop
        def _staged_gate(stage, _handoff_file):
            if stage in ("product_steward", "architect"):
                return (True, "")
            return (False, "stop loop")

        with (
            patch("tools.ticketing.runner.lifecycle.select_next_ticket", return_value=ticket),
            patch("tools.ticketing.runner.preflight.check", return_value="Continue"),
            patch("tools.ticketing.runner.packet_builder.build", return_value={"signal": "structural_design"}),
            patch("tools.ticketing.runner._run_stage_gate", side_effect=_staged_gate),
            patch("tools.ticketing.runner.role_dispatch.invoke", mock_invoke),
            patch("tools.ticketing.runner.lifecycle.next_step", return_value="engineering"),
            patch("tools.ticketing.runner._record_handoff"),
            patch("tools.ticketing.runner._update_ticket_stage"),
            patch("tools.ticketing.runner.lifecycle.is_closeable", return_value=False),
        ):
            run_once(client)

        # Role should have been dispatched
        assert mock_invoke.called, "Role dispatch should have been called"
