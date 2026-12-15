"""Tests for WQ-UNI-281 — Stage-transition evidence gate in TicketingClient.

Covers 12 invariants:
  1.  PS->architect without ps_handoff/ps_routing note  -> ps_handoff_note_missing
  2.  architect->engineering without design file          -> architect_design_file_missing
  3.  architect->engineering without approval note       -> engineering_approval_requested_note_missing
  4.  engineering->qa_tester without attestation        -> qa_promotion_attestation_note_missing
  5.  engineering->qa_tester with nonzero exit code       -> test_exit_code_nonzero
  6.  engineering->qa_tester coverage<90 no waiver       -> coverage_below_threshold_no_waiver
  7.  engineering->qa_tester with valid attestation     -> no raise
  8.  qa_tester->runtime_truth_keeper without QA PASS    -> qa_gate_pass_note_missing
  9.  runtime_truth_keeper->closed without truth_cleared -> rtk_truth_cleared_note_missing
  10. Non-stage updates unaffected by enforcement
  11. Self-transitions unaffected by enforcement
  12. LIFECYCLE_EVIDENCE_GATE_ENFORCE=0: violations log, do not raise
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from tools.ticketing.client import (
    StageTransitionEvidenceError,
    TicketingClient,
    Handoff,
    Note,
    Ticket,
    TicketingError,
    DuplicateTicketError,
    HandoffMissingError,
    InvalidFieldError,
    TicketNotFoundError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _stage_handoff(wq_id: str, from_stage: str, to_stage: str) -> Handoff:
    """WQ-UNI-3382: stub handoff row so the new per-transition gate passes."""
    return Handoff(
        id=1,
        wq_id=wq_id,
        from_stage=from_stage,
        to_stage=to_stage,
        from_owner=None,
        to_owner=None,
        packet={},
        created_at=None,  # type: ignore[arg-type]
        created_by="test",
    )


def _fake_note(wq_id: str, kind: str | None, body: str) -> Note:
    return Note(
        id=1,
        wq_id=wq_id,
        author="test",
        kind=kind,
        body=body,
        attachments=None,
        created_at=None,  # type: ignore[arg-type]
    )


def _fake_ticket(wq_id: str, stage: str) -> Ticket:
    return Ticket(
        wq_id=wq_id,
        title="Test",
        description=None,
        priority=None,
        stage=stage,
        status="open",
        current_owner=None,
        created_at=None,  # type: ignore[arg-type]
        updated_at=None,  # type: ignore[arg-type]
        closed_at=None,
        metadata={},
    )


def _backend_ticket_row(wq_id: str, stage: str) -> dict:
    return {
        "wq_id": wq_id,
        "title": "Test",
        "description": None,
        "priority": None,
        "stage": stage,
        "status": "open",
        "current_owner": "harness-A-compliance",
        "created_at": None,
        "updated_at": None,
        "closed_at": None,
        "metadata": {},
    }


def _enforce_on():
    return patch.dict(os.environ, {"LIFECYCLE_EVIDENCE_GATE_ENFORCE": "1"})


# ---------------------------------------------------------------------------
# Invariant 1: PS->architect requires ps_handoff OR ps_routing note
# ---------------------------------------------------------------------------

def test_ps_to_architect_raises_without_handoff_note():
    """Invariant 1: Missing both ps_handoff and ps_routing notes blocks PS->architect."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "product_steward"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "routing", "some routing note"),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="architect")

    assert exc_info.value.missing_field == "ps_handoff_note_missing"
    assert exc_info.value.from_stage == "product_steward"
    assert exc_info.value.to_stage == "architect"


def test_ps_to_architect_succeeds_with_ps_routing():
    """Invariant 1 variant: ps_routing note is also accepted at PS->architect."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "product_steward"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "ps_routing", "PS routing evidence"),
    ])
    client.list_handoffs = MagicMock(return_value=[
        _stage_handoff("WQ-UNI-281", "product_steward", "architect"),
    ])

    with _enforce_on():
        with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "architect")]):
            result = client.update_ticket("WQ-UNI-281", stage="architect")
            assert result.stage == "architect"


# ---------------------------------------------------------------------------
# Invariant 2: architect->engineering requires design file on disk
# ---------------------------------------------------------------------------

def test_architect_to_engineering_raises_without_design_file():
    """Invariant 2: Missing design file blocks architect->engineering."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "architect"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "engineering_approval_requested", "approval note"),
    ])

    with _enforce_on():
        with patch("tools.ticketing.client.Path.exists", return_value=False):
            with pytest.raises(StageTransitionEvidenceError) as exc_info:
                client.update_ticket("WQ-UNI-281", stage="engineering")

    assert exc_info.value.missing_field == "architect_design_file_missing"


def test_architect_to_engineering_accepts_review_file():
    """Invariant 2 variant: _architect_review.md is accepted alongside _architect_design.md."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "architect"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "engineering_approval_requested", "approval note"),
    ])
    client.list_handoffs = MagicMock(return_value=[
        _stage_handoff("WQ-UNI-281", "architect", "engineering"),
    ])

    def exists_side_effect(self):
        return self.name.endswith("_architect_review.md")

    with _enforce_on():
        with patch("tools.ticketing.client.Path.exists", new=exists_side_effect):
            with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "engineering")]):
                result = client.update_ticket("WQ-UNI-281", stage="engineering")
                assert result.stage == "engineering"


# ---------------------------------------------------------------------------
# Invariant 3: architect->engineering requires engineering_approval_requested note
# ---------------------------------------------------------------------------

def test_architect_to_engineering_raises_without_approval_note():
    """Invariant 3: Missing approval note blocks architect->engineering."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "architect"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "ps_handoff", "some note"),
    ])

    with _enforce_on():
        with patch("tools.ticketing.client.Path.exists", return_value=True):
            with pytest.raises(StageTransitionEvidenceError) as exc_info:
                client.update_ticket("WQ-UNI-281", stage="engineering")

    assert exc_info.value.missing_field == "engineering_approval_requested_note_missing"


# ---------------------------------------------------------------------------
# Invariant 4: engineering->qa_tester requires qa_promotion_attestation note
# ---------------------------------------------------------------------------

def test_engineering_to_qa_raises_without_attestation_note():
    """Invariant 4: Missing qa_promotion_attestation note blocks engineering->qa_tester."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "engineering"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "ps_handoff", "some note"),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="qa_tester")

    assert exc_info.value.missing_field == "qa_promotion_attestation_note_missing"


# ---------------------------------------------------------------------------
# Invariant 5: engineering->qa_tester with nonzero exit code raises
# ---------------------------------------------------------------------------

def test_engineering_to_qa_raises_with_nonzero_exit_code():
    """Invariant 5: Nonzero test_exit_code blocks engineering->qa_tester."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "engineering"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "qa_promotion_attestation",
            "wq_id: WQ-UNI-281\n"
            "attested_by: harness-A-compliance\n"
            "attested_at: 2026-04-18T10:00:00Z\n"
            "architect_design: team/handoffs/WQ-UNI-281_architect_design.md\n"
            "test_files: ['tests/unit/test_ticketing_client.py']\n"
            "test_command: python -m pytest tests/unit/test_ticketing_client.py\n"
            "test_run_at: 2026-04-18T10:00:00Z\n"
            "test_exit_code: 1\n"
            "test_stdout_tail: 1 failed\n"
            "coverage_pct: 95\n"
            "coverage_report: coverage/.coverage\n"
        ),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="qa_tester")

    assert exc_info.value.missing_field == "test_exit_code_nonzero"


# ---------------------------------------------------------------------------
# Invariant 6: engineering->qa_tester with coverage<90 and no waiver raises
# ---------------------------------------------------------------------------

def test_engineering_to_qa_raises_coverage_below_threshold_no_waiver():
    """Invariant 6: coverage_pct < 90 with no waiver file blocks engineering->qa_tester."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "engineering"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "qa_promotion_attestation",
            "wq_id: WQ-UNI-281\n"
            "attested_by: harness-A-compliance\n"
            "attested_at: 2026-04-18T10:00:00Z\n"
            "architect_design: team/handoffs/WQ-UNI-281_architect_design.md\n"
            "test_files: ['tests/unit/test_ticketing_client.py']\n"
            "test_command: python -m pytest tests/unit/test_ticketing_client.py\n"
            "test_run_at: 2026-04-18T10:00:00Z\n"
            "test_exit_code: 0\n"
            "test_stdout_tail: passed\n"
            "coverage_pct: 75\n"
            "coverage_report: coverage/.coverage\n"
        ),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="qa_tester")

    assert exc_info.value.missing_field == "coverage_below_threshold_no_waiver"


# ---------------------------------------------------------------------------
# Invariant 7: Valid attestation -> no raise
# ---------------------------------------------------------------------------

def test_engineering_to_qa_succeeds_with_valid_attestation():
    """Invariant 7: Valid attestation (all fields, exit_code=0, coverage>=90) passes."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "engineering"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "qa_promotion_attestation",
            "wq_id: WQ-UNI-281\n"
            "attested_by: harness-A-compliance\n"
            "attested_at: 2026-04-18T10:00:00Z\n"
            "architect_design: team/handoffs/WQ-UNI-281_architect_design.md\n"
            "test_files: ['tests/unit/test_ticketing_client.py']\n"
            "test_command: python -m pytest tests/unit/test_ticketing_client.py\n"
            "test_run_at: 2026-04-18T10:00:00Z\n"
            "test_exit_code: 0\n"
            "test_stdout_tail: passed\n"
            "coverage_pct: 95\n"
            "coverage_report: coverage/.coverage\n"
        ),
    ])
    client.list_handoffs = MagicMock(return_value=[
        _stage_handoff("WQ-UNI-281", "engineering", "qa_tester"),
    ])

    with _enforce_on():
        with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "qa_tester")]):
            result = client.update_ticket("WQ-UNI-281", stage="qa_tester")
            assert result.stage == "qa_tester"


# ---------------------------------------------------------------------------
# Invariant 8: qa_tester->runtime_truth_keeper requires qa note with "QA GATE PASS"
# ---------------------------------------------------------------------------

def test_qa_to_rtk_raises_without_qa_gate_pass_note():
    """Invariant 8: Missing qa note with 'QA GATE PASS' blocks qa_tester->rtk."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "qa_tester"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "qa", "QA GATE FAIL — bounced"),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="runtime_truth_keeper")

    assert exc_info.value.missing_field == "qa_validation_evidence_missing"


def test_qa_to_rtk_succeeds_with_qa_gate_pass():
    """Invariant 8 variant: 'QA GATE PASS' note allows qa_tester->rtk."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "qa_tester"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "qa",
            "QA GATE PASS. 5/5 tests passed. test_files: tests/unit/test_ticketing_client.py."),
    ])
    client.list_handoffs = MagicMock(return_value=[
        _stage_handoff("WQ-UNI-281", "qa_tester", "runtime_truth_keeper"),
    ])

    with _enforce_on():
        with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "runtime_truth_keeper")]):
            result = client.update_ticket("WQ-UNI-281", stage="runtime_truth_keeper")
            assert result.stage == "runtime_truth_keeper"


# ---------------------------------------------------------------------------
# Invariant 9: runtime_truth_keeper->closed requires rtk_audit note with "truth_cleared"
# ---------------------------------------------------------------------------

def test_rtk_to_closed_raises_without_truth_cleared_note():
    """Invariant 9: Missing rtk_audit note with 'truth_cleared' blocks rtk->closed."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "runtime_truth_keeper"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "rtk_audit", "Audit complete, verdict=pass"),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="closed")

    assert exc_info.value.missing_field == "rtk_truth_cleared_note_missing"


def test_rtk_to_closed_succeeds_with_truth_cleared():
    """Invariant 9 variant: 'truth_cleared' note allows rtk->closed."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "runtime_truth_keeper"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "rtk_audit",
            "truth_cleared: all claims verified. PR: https://github.com/..."),
    ])
    client.list_handoffs = MagicMock(return_value=[
        _stage_handoff("WQ-UNI-281", "runtime_truth_keeper", "closed"),
    ])

    with _enforce_on():
        with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "closed")]):
            result = client.update_ticket("WQ-UNI-281", stage="closed")
            assert result.stage == "closed"


# ---------------------------------------------------------------------------
# Invariant 10: Non-stage field updates are unaffected by enforcement
# ---------------------------------------------------------------------------

def test_non_stage_field_updates_unaffected():
    """Invariant 10: Updating title/current_owner skips stage validation."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "product_steward"))

    with patch.object(client._backend, "update", return_value=[{
        "wq_id": "WQ-UNI-281",
        "title": "Updated Title",
        "description": None,
        "priority": None,
        "stage": "product_steward",
        "status": "open",
        "current_owner": "harness-A-compliance",
        "created_at": None,
        "updated_at": None,
        "closed_at": None,
        "metadata": {},
    }]):
        result = client.update_ticket("WQ-UNI-281", title="Updated Title")
        assert result.title == "Updated Title"


# ---------------------------------------------------------------------------
# Invariant 11: Self-transitions are unaffected by enforcement
# ---------------------------------------------------------------------------

def test_self_transition_unaffected():
    """Invariant 11: Same-stage transition always allowed."""
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "architect"))

    with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "architect")]):
        result = client.update_ticket("WQ-UNI-281", stage="architect")
        assert result.stage == "architect"


# ---------------------------------------------------------------------------
# Additional coverage tests — parsing, error paths, and uncovered methods
# ---------------------------------------------------------------------------

def _fake_response(status_code: int, json_data: Any) -> MagicMock:
    m = MagicMock()
    m.status_code = status_code
    m.text = ""
    m.json = MagicMock(return_value=json_data)
    m.request = MagicMock()
    m.request.method = "PATCH"
    m.request.url = "http://localhost/rest/v1/tickets"
    return m


class TestParseFunctions:
    """Exercise _parse_ticket / _parse_note / _parse_handoff / _parse_link directly."""

    def test_parse_ticket_with_all_fields(self):
        """Full ticket row produces a valid Ticket."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "wq_id": "WQ-UNI-999",
            "title": "Coverage Test",
            "description": "Test desc",
            "priority": "P1",
            "stage": "engineering",
            "status": "open",
            "current_owner": "test-user",
            "created_at": "2026-04-21T10:00:00Z",
            "updated_at": "2026-04-21T12:00:00Z",
            "closed_at": None,
            "metadata": {"key": "val"},
        }]):
            result = client.get_ticket("WQ-UNI-999")
        assert result.wq_id == "WQ-UNI-999"
        assert result.stage == "engineering"
        assert result.metadata == {"key": "val"}

    def test_parse_note(self):
        """Note parsing produces valid Note."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "id": 42,
            "wq_id": "WQ-UNI-999",
            "author": "tester",
            "kind": "ps_handoff",
            "body": "handoff body",
            "attachments": None,
            "created_at": "2026-04-21T10:00:00Z",
        }]):
            notes = client.list_notes("WQ-UNI-999")
        assert len(notes) == 1
        assert notes[0].id == 42
        assert notes[0].kind == "ps_handoff"

    def test_parse_handoff(self):
        """Handoff parsing produces valid Handoff."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "id": 7,
            "wq_id": "WQ-UNI-999",
            "from_stage": "architect",
            "to_stage": "engineering",
            "from_owner": "arch-user",
            "to_owner": "eng-user",
            "packet": {"key": "val"},
            "created_at": "2026-04-21T10:00:00Z",
            "created_by": "system",
        }]):
            handoffs = client.list_handoffs("WQ-UNI-999")
        assert len(handoffs) == 1
        assert handoffs[0].id == 7
        assert handoffs[0].from_stage == "architect"

    def test_parse_link(self):
        """Link parsing produces valid Link."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "from_id": "WQ-UNI-001",
            "to_id": "WQ-UNI-002",
            "kind": "blocks",
        }]):
            links = client.list_links("WQ-UNI-001")
        assert len(links) == 1
        assert links[0].from_id == "WQ-UNI-001"
        assert links[0].kind == "blocks"


class TestErrorPaths:
    """Exercise error paths."""

    def test_create_ticket_raises_on_409(self):
        """Duplicate ticket raises DuplicateTicketError."""
        client = TicketingClient("http://localhost", "fake-key")
        exc = Exception("duplicate key")
        exc.response = MagicMock(status_code=409, text="23505 duplicate key")
        with patch.object(client._backend, "insert", side_effect=exc):
            with pytest.raises(DuplicateTicketError):
                client.create_ticket("WQ-UNI-999", "Title", stage="product_steward")

    def test_update_ticket_unknown_field_raises(self):
        """Unknown field in update_ticket raises InvalidFieldError."""
        client = TicketingClient("http://localhost", "fake-key")
        with pytest.raises(InvalidFieldError) as exc_info:
            client.update_ticket("WQ-UNI-999", unknown_field="val")
        assert "unknown_field" in str(exc_info.value)

    def test_update_ticket_no_fields_raises(self):
        """Empty update_ticket raises InvalidFieldError."""
        client = TicketingClient("http://localhost", "fake-key")
        with pytest.raises(InvalidFieldError) as exc_info:
            client.update_ticket("WQ-UNI-999")
        assert "no fields provided" in str(exc_info.value)

    def test_update_ticket_ticket_not_found_raises(self):
        """Updating non-existent ticket raises TicketNotFoundError."""
        client = TicketingClient("http://localhost", "fake-key")
        # get_ticket returns None for unknown ticket
        with patch.object(client, "get_ticket", return_value=None):
            with pytest.raises(TicketNotFoundError):
                client.update_ticket("WQ-UNI-999", stage="architect")

    def test_update_ticket_empty_response_raises(self):
        """Backend returns empty rows despite returning=True raises TicketNotFoundError."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client, "get_ticket", return_value=_fake_ticket("WQ-UNI-999", "product_steward")):
            with patch.object(client._backend, "update", return_value=[]):
                with patch.object(client, "_validate_stage_transition"):
                    with pytest.raises(TicketNotFoundError):
                        client.update_ticket("WQ-UNI-999", title="New Title")

    def test_create_ticket_empty_response_raises(self):
        """create_ticket with empty backend response raises TicketingError."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "insert", return_value=[]):
            with pytest.raises(TicketingError) as exc_info:
                client.create_ticket("WQ-UNI-999", "Title", stage="product_steward")
            assert "empty response" in str(exc_info.value)

    def test_append_note_empty_response_raises(self):
        """append_note with empty response raises TicketingError."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "insert", return_value=[]):
            with pytest.raises(TicketingError) as exc_info:
                client.append_note("WQ-UNI-999", author="test", body="note body", kind="ps_handoff")
            assert "empty response" in str(exc_info.value)

    def test_append_note_success_returns_note(self):
        """append_note returns the created Note."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "insert", return_value=[{
            "id": 99, "wq_id": "WQ-UNI-999", "author": "tester",
            "kind": "ps_handoff", "body": "note body", "attachments": None,
            "created_at": "2026-04-21T10:00:00Z",
        }]):
            note = client.append_note("WQ-UNI-999", author="tester", body="note body", kind="ps_handoff")
        assert note.id == 99
        assert note.kind == "ps_handoff"

    def test_record_handoff_empty_response_raises(self):
        """record_handoff with empty response raises TicketingError."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "insert", return_value=[]):
            with pytest.raises(TicketingError) as exc_info:
                client.record_handoff(
                    "WQ-UNI-999",
                    from_stage="architect",
                    to_stage="engineering",
                    packet={"key": "val"},
                )
            assert "empty response" in str(exc_info.value)

    def test_record_handoff_success_returns_handoff(self):
        """record_handoff returns the created Handoff."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "insert", return_value=[{
            "id": 55, "wq_id": "WQ-UNI-999", "from_stage": "architect",
            "to_stage": "engineering", "from_owner": None, "to_owner": None,
            "packet": {"key": "val"}, "created_at": "2026-04-21T10:00:00Z",
            "created_by": "system",
        }]):
            handoff = client.record_handoff(
                "WQ-UNI-999",
                from_stage="architect",
                to_stage="engineering",
                packet={"key": "val"},
            )
        assert handoff.id == 55
        assert handoff.to_stage == "engineering"


class TestUncoveredPublicMethods:
    """Exercise methods not covered by the 12 invariant tests."""

    def test_add_link(self):
        """add_link returns a Link."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "upsert", return_value=[{
            "from_id": "WQ-UNI-001",
            "to_id": "WQ-UNI-002",
            "kind": "blocks",
        }]):
            link = client.add_link("WQ-UNI-001", "WQ-UNI-002", "blocks")
        assert link.from_id == "WQ-UNI-001"
        assert link.to_id == "WQ-UNI-002"
        assert link.kind == "blocks"

    def test_delete_link(self):
        """delete_link succeeds without raising (idempotent)."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "delete", return_value=None):
            # Should not raise
            client.delete_link("WQ-UNI-001", "WQ-UNI-002", "blocks")

    def test_list_links_invalid_direction_raises(self):
        """Invalid direction to list_links raises ValueError."""
        client = TicketingClient("http://localhost", "fake-key")
        with pytest.raises(ValueError) as exc_info:
            client.list_links("WQ-UNI-001", direction="both")
        assert "direction must be 'out' or 'in'" in str(exc_info.value)

    def test_list_links_out_direction(self):
        """list_links with direction='out' uses from_id filter."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "from_id": "WQ-UNI-001",
            "to_id": "WQ-UNI-002",
            "kind": "blocks",
        }]) as mock_select:
            links = client.list_links("WQ-UNI-001", direction="out")
            filters = mock_select.call_args.kwargs.get("filters", [])
            assert any(f.column == "from_id" for f in filters)

    def test_list_links_in_direction(self):
        """list_links with direction='in' uses to_id filter."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "from_id": "WQ-UNI-001",
            "to_id": "WQ-UNI-002",
            "kind": "blocks",
        }]) as mock_select:
            links = client.list_links("WQ-UNI-002", direction="in")
            filters = mock_select.call_args.kwargs.get("filters", [])
            assert any(f.column == "to_id" for f in filters)

    def test_get_ticket_full(self):
        """get_ticket_full returns TicketBundle with all relations."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client, "get_ticket", return_value=_fake_ticket("WQ-UNI-999", "engineering")):
            with patch.object(client, "list_notes", return_value=[]):
                with patch.object(client, "list_handoffs", return_value=[]):
                    with patch.object(client, "list_links", return_value=[]):
                        bundle = client.get_ticket_full("WQ-UNI-999")
        assert bundle.ticket.wq_id == "WQ-UNI-999"
        assert bundle.notes == []
        assert bundle.handoffs == []
        assert bundle.outbound_links == []
        assert bundle.inbound_links == []

    def test_get_ticket_full_ticket_not_found(self):
        """get_ticket_full raises TicketNotFoundError when ticket missing."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client, "get_ticket", return_value=None):
            with pytest.raises(TicketNotFoundError):
                client.get_ticket_full("WQ-UNI-999")


class TestQueryTickets:
    """Exercise query_tickets with various filter combinations."""

    def test_query_tickets_with_status_filter(self):
        """query_tickets filters by status."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "wq_id": "WQ-UNI-001", "title": "Test", "description": None, "priority": None,
            "stage": "product_steward", "status": "open", "current_owner": None,
            "created_at": None, "updated_at": None, "closed_at": None, "metadata": {},
        }]) as mock_select:
            result = client.query_tickets(status="open")
            filters = mock_select.call_args.kwargs.get("filters", [])
            assert any(f.column == "status" and f.value == "open" for f in filters)

    def test_query_tickets_with_stage_filter(self):
        """query_tickets filters by stage."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[]) as mock_select:
            client.query_tickets(stage="engineering")
            filters = mock_select.call_args.kwargs.get("filters", [])
            assert any(f.column == "stage" and f.value == "engineering" for f in filters)

    def test_query_tickets_with_multiple_filters(self):
        """query_tickets supports multiple filters simultaneously."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[]) as mock_select:
            client.query_tickets(status="open", stage="engineering", current_owner="test-user", priority="P1")
            filters = mock_select.call_args.kwargs.get("filters", [])
            cols = {f.column for f in filters}
            assert cols == {"status", "stage", "current_owner", "priority"}

    def test_query_tickets_with_limit(self):
        """query_tickets respects the limit parameter."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[]) as mock_select:
            client.query_tickets(limit=5)
            assert mock_select.call_args.kwargs.get("limit") == 5

    def test_query_tickets_no_filters(self):
        """query_tickets with no filters returns all matching rows."""
        client = TicketingClient("http://localhost", "fake-key")
        with patch.object(client._backend, "select", return_value=[{
            "wq_id": "WQ-UNI-001", "title": "Test", "description": None, "priority": None,
            "stage": "product_steward", "status": "open", "current_owner": None,
            "created_at": None, "updated_at": None, "closed_at": None, "metadata": {},
        }]):
            result = client.query_tickets()
        assert len(result) == 1
        assert result[0].wq_id == "WQ-UNI-001"


class TestWaiverAttestation:
    """Invariant 6 edge case: coverage >= 90 without waiver (valid)."""

    def test_attestation_with_coverage_90_no_waiver_passes(self):
        """coverage_pct exactly 90 without waiver is accepted."""
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "engineering"))
        client.list_notes = MagicMock(return_value=[
            _fake_note("WQ-UNI-281", "qa_promotion_attestation",
                "wq_id: WQ-UNI-281\n"
                "attested_by: harness-A-compliance\n"
                "attested_at: 2026-04-18T10:00:00Z\n"
                "architect_design: team/handoffs/WQ-UNI-281_architect_design.md\n"
                "test_files: ['tests/unit/test_ticketing_client.py']\n"
                "test_command: python -m pytest tests/unit/test_ticketing_client.py\n"
                "test_run_at: 2026-04-18T10:00:00Z\n"
                "test_exit_code: 0\n"
                "test_stdout_tail: passed\n"
                "coverage_pct: 90\n"
            ),
        ])
        client.list_handoffs = MagicMock(return_value=[
            _stage_handoff("WQ-UNI-281", "engineering", "qa_tester"),
        ])

        with _enforce_on():
            with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "qa_tester")]):
                result = client.update_ticket("WQ-UNI-281", stage="qa_tester")
                assert result.stage == "qa_tester"


# ---------------------------------------------------------------------------
# Invariant 13: attestation note missing a required field raises
# (covers line 308 in client.py — _raise() call inside the field-presence loop)
# ---------------------------------------------------------------------------

def test_engineering_to_qa_raises_when_attestation_missing_required_field():
    """Invariant 13: Attestation note missing a required field blocks engineering->qa_tester.

    Exercises line 308: the _raise() call inside the 'if field not in body' branch.
    The note body deliberately omits 'coverage_pct' so the loop triggers on that field.
    """
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "engineering"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "qa_promotion_attestation",
            # All required fields except coverage_pct
            "wq_id: WQ-UNI-281\n"
            "attested_by: harness-A-compliance\n"
            "attested_at: 2026-04-21T10:00:00Z\n"
            "architect_design: team/handoffs/WQ-UNI-281_architect_design.md\n"
            "test_files: ['tests/unit/test_ticketing_client.py']\n"
            "test_command: python -m pytest tests/unit/test_ticketing_client.py\n"
            "test_run_at: 2026-04-21T10:00:00Z\n"
            "test_exit_code: 0\n"
            "test_stdout_tail: passed\n"
            # coverage_pct intentionally omitted
        ),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="qa_tester")

    assert "qa_promotion_attestation_field_missing_coverage_pct" == exc_info.value.missing_field


# ---------------------------------------------------------------------------
# Invariant 14: attestation note field contains a placeholder value raises
# (covers line 325 in client.py — _raise() call inside the placeholder-check loop)
# ---------------------------------------------------------------------------

def test_engineering_to_qa_raises_when_attestation_field_has_placeholder_value():
    """Invariant 14: Attestation note field set to placeholder 'TBD' blocks engineering->qa_tester.

    Exercises line 325: the _raise() call inside the 'if val in placeholders' branch.
    The note body sets test_command to 'TBD', which matches the placeholder sentinel list.
    """
    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "engineering"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "qa_promotion_attestation",
            "wq_id: WQ-UNI-281\n"
            "attested_by: harness-A-compliance\n"
            "attested_at: 2026-04-21T10:00:00Z\n"
            "architect_design: team/handoffs/WQ-UNI-281_architect_design.md\n"
            "test_files: ['tests/unit/test_ticketing_client.py']\n"
            "test_command: TBD\n"  # placeholder value — triggers line 325
            "test_run_at: 2026-04-21T10:00:00Z\n"
            "test_exit_code: 0\n"
            "test_stdout_tail: passed\n"
            "coverage_pct: 95\n"
        ),
    ])

    with _enforce_on():
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-281", stage="qa_tester")

    assert "qa_promotion_attestation_placeholder_test_command" == exc_info.value.missing_field


# ---------------------------------------------------------------------------
# Invariant 12: LIFECYCLE_EVIDENCE_GATE_ENFORCE=0: violations log, do not raise
# ---------------------------------------------------------------------------

def test_enforce_off_violations_log_but_do_not_raise(caplog):
    """Invariant 12: LIFECYCLE_EVIDENCE_GATE_ENFORCE=0: violations log but do not raise."""
    import logging
    caplog.set_level(logging.WARNING)

    client = TicketingClient("http://localhost", "fake-key")
    client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-281", "product_steward"))
    client.list_notes = MagicMock(return_value=[
        _fake_note("WQ-UNI-281", "routing", "some note"),
    ])
    client.list_handoffs = MagicMock(return_value=[])

    with patch.dict(os.environ, {"LIFECYCLE_EVIDENCE_GATE_ENFORCE": "0"}):
        with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-281", "architect")]):
            # Must not raise — shadow mode
            result = client.update_ticket("WQ-UNI-281", stage="architect")
            assert result.stage == "architect"

    # Warning log must have been emitted
    assert any("lifecycle-evidence-gate" in r.message or "ps_handoff" in r.message
              for r in caplog.records)


# ---------------------------------------------------------------------------
# WQ-UNI-3112 — Handoff closure gate
# ---------------------------------------------------------------------------

class TestHandoffClosureGate:
    """WQ-UNI-3112 — handoff existence enforcement before ticket closure."""

    def test_close_without_handoff_raises(self):
        """REQ-3112-004: update_ticket(status='closed') without handoff raises HandoffMissingError."""
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-3112", "engineering"))
        client.list_handoffs = MagicMock(return_value=[])

        with patch.dict(os.environ, {"ORIN_HANDOFF_CLOSURE_ENFORCE": "1"}):
            with pytest.raises(HandoffMissingError) as exc_info:
                client.update_ticket("WQ-UNI-3112", status="closed")

        assert "no handoff rows" in str(exc_info.value)
        assert "WQ-UNI-3112" in str(exc_info.value)

    def test_close_with_handoff_succeeds(self):
        """REQ-3112-006: record_handoff() then update_ticket(status='closed') succeeds."""
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-3112", "engineering"))
        client.list_handoffs = MagicMock(return_value=[
            Handoff(
                id=1, wq_id="WQ-UNI-3112",
                from_stage="product_steward", to_stage="engineering",
                from_owner=None, to_owner=None,
                packet={}, created_at=None, created_by="test",
            ),
        ])

        with patch.dict(os.environ, {"LIFECYCLE_EVIDENCE_GATE_ENFORCE": "0"}), \
             patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-3112", "engineering")]):
            # Must not raise HandoffMissingError
            result = client.update_ticket("WQ-UNI-3112", status="closed")
            assert result.stage == "engineering"

    def test_close_already_closed_ticket_succeeds(self):
        """REQ-3112-007: update_ticket(status='closed') on already-closed ticket skips handoff check."""
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(return_value=Ticket(
            wq_id="WQ-UNI-3112", title="Test", description=None, priority=None,
            stage="closed", status="closed", current_owner=None,
            created_at=None, updated_at=None, closed_at=None, metadata={},
        ))
        # Even with empty handoffs — the check is skipped because status is already closed
        client.list_handoffs = MagicMock(return_value=[])

        with patch.object(client._backend, "update", return_value=[{
            "wq_id": "WQ-UNI-3112", "title": "Test", "description": None,
            "priority": None, "stage": "closed", "status": "closed",
            "current_owner": None, "created_at": None, "updated_at": None,
            "closed_at": None, "metadata": {},
        }]):
            # Must not raise HandoffMissingError
            result = client.update_ticket("WQ-UNI-3112", status="closed", title="Metadata Update")
            assert result.title == "Test"

    def test_close_with_handoff_env_bypass(self, caplog):
        """REQ-3112-007: ORIN_HANDOFF_CLOSURE_ENFORCE=0 allows close without handoff (shadow mode)."""
        import logging
        caplog.set_level(logging.WARNING)

        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-3112", "engineering"))
        client.list_handoffs = MagicMock(return_value=[])

        with patch.dict(os.environ, {"ORIN_HANDOFF_CLOSURE_ENFORCE": "0"}):
            with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-3112", "engineering")]):
                # Must not raise — shadow mode
                result = client.update_ticket("WQ-UNI-3112", status="closed")
                assert result.stage == "engineering"

        # Warning log must have been emitted
        assert any("handoff-closure-gate" in r.message for r in caplog.records)

    def test_stage_transition_only_not_affected(self):
        """REQ-3112-007: update_ticket(stage=...) without status is unaffected by handoff check."""
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(return_value=_fake_ticket("WQ-UNI-3112", "product_steward"))
        # _validate_stage_transition needs list_notes and Path.exists to pass
        client.list_notes = MagicMock(return_value=[
            _fake_note("WQ-UNI-3112", "ps_handoff", "PS routing evidence"),
        ])
        client.list_handoffs = MagicMock(return_value=[
            _stage_handoff("WQ-UNI-3112", "product_steward", "architect"),
        ])

        with patch("tools.ticketing.client.Path.exists", return_value=True):
            with patch.object(client._backend, "update", return_value=[_backend_ticket_row("WQ-UNI-3112", "architect")]):
                result = client.update_ticket("WQ-UNI-3112", stage="architect")
                assert result.stage == "architect"

    def test_trigger_rejects_direct_sql(self):
        """REQ-3112-005: Verify migration SQL creates expected function and trigger.

        Reads the migration file and validates its structure covers the required
        trigger behavior for direct SQL paths.
        """
        from pathlib import Path

        migration_path = (
            Path(__file__).resolve().parent.parent.parent
            / "tools" / "ticketing" / "migrations"
            / "005_enforce_handoff_before_close.sql"
        )
        assert migration_path.exists(), f"Migration file not found: {migration_path}"

        sql = migration_path.read_text(encoding="utf-8")
        # UP migration — function definition
        assert "create or replace function enforce_handoff_before_close" in sql
        assert "not exists (select 1 from handoffs where wq_id = NEW.wq_id)" in sql
        assert "raise exception" in sql
        # UP migration — trigger creation
        assert "create trigger enforce_handoff_before_close" in sql
        assert "before update on tickets" in sql
        assert "NEW.status IS DISTINCT FROM OLD.status" in sql
        # DOWN migration — reversibility (REQ-3112-010)
        assert "DOWN" in sql
        assert "drop trigger if exists enforce_handoff_before_close" in sql
        assert "drop function if exists enforce_handoff_before_close" in sql


# ---------------------------------------------------------------------------
# WQ-UNI-3202 — Default enforcement (no env var = enforcing)
# ---------------------------------------------------------------------------


def test_default_enforcement_no_env_var_set():
    """REQ-3202-001: no LIFECYCLE_EVIDENCE_GATE_ENFORCE defaults to enforcing."""
    saved = os.environ.pop("LIFECYCLE_EVIDENCE_GATE_ENFORCE", None)
    try:
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(
            return_value=_fake_ticket("WQ-UNI-3202", "engineering")
        )
        client.list_notes = MagicMock(
            return_value=[_fake_note("WQ-UNI-3202", "ps_handoff", "unrelated")]
        )
        with pytest.raises(StageTransitionEvidenceError) as exc_info:
            client.update_ticket("WQ-UNI-3202", stage="qa_tester")
        assert "qa_promotion_attestation_note_missing" == exc_info.value.missing_field
    finally:
        if saved is not None:
            os.environ["LIFECYCLE_EVIDENCE_GATE_ENFORCE"] = saved