"""WQ-UNI-3029 — lifecycle tooling fixes (closed_at stamping + gate alignment).

Covers three architect-design fixes in tools/ticketing/client.py:
  - Fix A (§2.1): auto-stamp closed_at on status='closed'/'open' in update_ticket
  - Fix B (§2.2): broaden qa_tester -> runtime_truth_keeper evidence gate
  - Fix C (§2.3): truth_keeper -> product_steward gate + legacy truth -> closed gate

All HTTP is mocked. No live Supabase calls.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from tools.ticketing.client import (  # noqa: E402
    Note,
    StageTransitionEvidenceError,
    Ticket,
    TicketingClient,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


def _fake_ticket(wq_id: str, stage: str, status: str = "open") -> Ticket:
    return Ticket(
        wq_id=wq_id,
        title="Test",
        description=None,
        priority=None,
        stage=stage,
        status=status,
        current_owner=None,
        created_at=None,  # type: ignore[arg-type]
        updated_at=None,  # type: ignore[arg-type]
        closed_at=None,
        metadata={},
    )


def _fake_row(stage: str = "engineering", status: str = "open") -> dict:
    return {
        "wq_id": "WQ-UNI-3029",
        "title": "Test",
        "description": None,
        "priority": None,
        "stage": stage,
        "status": status,
        "current_owner": None,
        "created_at": None,
        "updated_at": None,
        "closed_at": None,
        "metadata": {},
    }


def _patch_response(stage: str = "engineering", status: str = "open") -> MagicMock:
    return MagicMock(
        status_code=200,
        json=MagicMock(
            return_value=[
                {
                    "wq_id": "WQ-UNI-3029",
                    "title": "Test",
                    "description": None,
                    "priority": None,
                    "stage": stage,
                    "status": status,
                    "current_owner": None,
                    "created_at": None,
                    "updated_at": None,
                    "closed_at": None,
                    "metadata": {},
                }
            ]
        ),
        text="",
    )


def _enforce_on():
    return patch.dict(os.environ, {"LIFECYCLE_EVIDENCE_GATE_ENFORCE": "1"})


def _enforce_off():
    return patch.dict(os.environ, {"LIFECYCLE_EVIDENCE_GATE_ENFORCE": "0"})


# ---------------------------------------------------------------------------
# Fix A — closed_at stamping (6 cases)
# ---------------------------------------------------------------------------


class TestFixAClosedAtStamping:
    """update_ticket auto-stamps closed_at when caller does not supply it."""

    def _build_client(self, current_stage: str = "product_steward"):
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(  # type: ignore[method-assign]
            return_value=_fake_ticket("WQ-UNI-3029", current_stage)
        )
        client.list_handoffs = MagicMock(  # type: ignore[method-assign]
            return_value=[MagicMock()]
        )
        return client

    def test_closed_status_no_explicit_closed_at_injects_iso(self):
        """Case 1: status='closed', no closed_at -> ISO string injected."""
        client = self._build_client()
        with patch.object(client._backend, "update") as mock_update:
            mock_update.return_value = [_fake_row(stage="product_steward", status="closed")]
            client.update_ticket("WQ-UNI-3029", status="closed")
            values = mock_update.call_args.kwargs["values"]
        assert "closed_at" in values
        assert isinstance(values["closed_at"], str)
        assert values["closed_at"]  # non-empty
        # Loose ISO sanity check (YYYY-MM-DD prefix)
        assert values["closed_at"][:4].isdigit()
        assert values["closed_at"][4] == "-"

    def test_closed_status_with_explicit_closed_at_preserved(self):
        """Case 2: caller-supplied closed_at is preserved verbatim."""
        client = self._build_client()
        explicit = "2026-04-25T12:00:00Z"
        with patch.object(client._backend, "update") as mock_update:
            mock_update.return_value = [_fake_row(stage="product_steward", status="closed")]
            client.update_ticket("WQ-UNI-3029", status="closed", closed_at=explicit)
            values = mock_update.call_args.kwargs["values"]
        assert values["closed_at"] == explicit

    def test_open_status_no_explicit_closed_at_injects_none(self):
        """Case 3: status='open' (reopen) clears closed_at to None."""
        client = self._build_client()
        with patch.object(client._backend, "update") as mock_update:
            mock_update.return_value = [_fake_row(stage="product_steward", status="open")]
            client.update_ticket("WQ-UNI-3029", status="open")
            values = mock_update.call_args.kwargs["values"]
        assert "closed_at" in values
        assert values["closed_at"] is None

    def test_open_status_with_explicit_closed_at_preserved(self):
        """Case 4: caller-supplied closed_at on reopen is preserved."""
        client = self._build_client()
        explicit = "2026-04-25T12:00:00Z"
        with patch.object(client._backend, "update") as mock_update:
            mock_update.return_value = [_fake_row(stage="product_steward", status="open")]
            client.update_ticket("WQ-UNI-3029", status="open", closed_at=explicit)
            values = mock_update.call_args.kwargs["values"]
        assert values["closed_at"] == explicit

    def test_other_status_no_injection(self):
        """Case 5: status not in {closed, open} -> no closed_at injection."""
        client = self._build_client()
        with patch.object(client._backend, "update") as mock_update:
            mock_update.return_value = [_fake_row(stage="product_steward", status="blocked")]
            client.update_ticket("WQ-UNI-3029", status="blocked")
            values = mock_update.call_args.kwargs["values"]
        assert "closed_at" not in values

    def test_no_status_no_injection(self):
        """Case 6: no status field -> no closed_at injection."""
        client = self._build_client()
        with patch.object(client._backend, "update") as mock_update:
            mock_update.return_value = [_fake_row(stage="product_steward", status="open")]
            client.update_ticket("WQ-UNI-3029", title="New Title")
            args = mock_update.call_args
            # title-only update: no status, no closed_at injection needed
            assert "closed_at" not in args.kwargs.get("values", {})


# ---------------------------------------------------------------------------
# Fix B — qa_tester -> runtime_truth_keeper gate (4 cases)
# ---------------------------------------------------------------------------


class TestFixBQaToTruthGate:
    """qa_tester -> runtime_truth_keeper accepts modern + legacy evidence."""

    def _build_client(self):
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(  # type: ignore[method-assign]
            return_value=_fake_ticket("WQ-UNI-3029", "qa_tester")
        )
        return client

    def test_modern_qa_validation_complete_allowed(self):
        """Case 1: kind='qa_validation_complete' -> transition allowed."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[_fake_note("WQ-UNI-3029", "qa_validation_complete", "any body")]
        )
        with _enforce_on():
            with patch.object(client._backend, "update") as mock_upd:
                mock_upd.return_value = [_fake_row(stage="runtime_truth_keeper")]
                result = client.update_ticket("WQ-UNI-3029", stage="runtime_truth_keeper")
        assert result.stage == "runtime_truth_keeper"

    def test_legacy_qa_gate_pass_allowed(self):
        """Case 2: legacy kind='qa' + 'QA GATE PASS' -> transition allowed."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[_fake_note("WQ-UNI-3029", "qa", "QA GATE PASS — all green")]
        )
        with _enforce_on():
            with patch.object(client._backend, "update") as mock_upd:
                mock_upd.return_value = [_fake_row(stage="runtime_truth_keeper")]
                result = client.update_ticket("WQ-UNI-3029", stage="runtime_truth_keeper")
        assert result.stage == "runtime_truth_keeper"

    def test_qa_without_gate_pass_raises_in_enforce_mode(self):
        """Case 3a: kind='qa' without 'QA GATE PASS' -> raises in enforce mode."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[_fake_note("WQ-UNI-3029", "qa", "QA GATE FAIL — bounced")]
        )
        with _enforce_on():
            with pytest.raises(StageTransitionEvidenceError) as exc_info:
                client.update_ticket("WQ-UNI-3029", stage="runtime_truth_keeper")
        assert exc_info.value.missing_field == "qa_validation_evidence_missing"

    def test_no_eligible_note_warns_in_shadow_mode(self, caplog):
        """Case 4: no qa-related note -> warns in shadow mode, no raise."""
        import logging

        caplog.set_level(logging.WARNING)
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[_fake_note("WQ-UNI-3029", "ps_handoff", "unrelated")]
        )
        with _enforce_off():
            with patch.object(client._backend, "update") as mock_upd:
                mock_upd.return_value = [_fake_row(stage="runtime_truth_keeper")]
                # Must not raise — shadow mode
                client.update_ticket("WQ-UNI-3029", stage="runtime_truth_keeper")
        assert any("lifecycle-evidence-gate" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Fix C — runtime_truth_keeper -> product_steward + legacy -> closed (5 cases)
# ---------------------------------------------------------------------------


class TestFixCTruthKeeperGates:
    """truth_keeper -> product_steward (modern) and -> closed (legacy)."""

    def _build_client(self):
        client = TicketingClient("http://localhost", "fake-key")
        client.get_ticket = MagicMock(  # type: ignore[method-assign]
            return_value=_fake_ticket("WQ-UNI-3029", "runtime_truth_keeper")
        )
        return client

    # truth -> product_steward

    def test_truth_to_ps_modern_allowed(self):
        """Case 1: truth->PS, kind='truth_validation_complete' -> allowed."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[
                _fake_note("WQ-UNI-3029", "truth_validation_complete", "any body")
            ]
        )
        with _enforce_on():
            with patch.object(client._backend, "update") as mock_upd:
                mock_upd.return_value = [_fake_row(stage="product_steward")]
                result = client.update_ticket("WQ-UNI-3029", stage="product_steward")
        assert result.stage == "product_steward"

    def test_truth_to_ps_legacy_allowed(self):
        """Case 2: truth->PS, legacy kind='rtk_audit' + 'truth_cleared' -> allowed."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[
                _fake_note("WQ-UNI-3029", "rtk_audit", "truth_cleared: ok")
            ]
        )
        with _enforce_on():
            with patch.object(client._backend, "update") as mock_upd:
                mock_upd.return_value = [_fake_row(stage="product_steward")]
                result = client.update_ticket("WQ-UNI-3029", stage="product_steward")
        assert result.stage == "product_steward"

    def test_truth_to_ps_no_evidence_raises(self):
        """Case 3: truth->PS, no eligible note -> raises in enforce mode."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[_fake_note("WQ-UNI-3029", "rtk_audit", "verdict=pass")]
        )
        with _enforce_on():
            with pytest.raises(StageTransitionEvidenceError) as exc_info:
                client.update_ticket("WQ-UNI-3029", stage="product_steward")
        assert exc_info.value.missing_field == "truth_validation_evidence_missing"

    # truth -> closed (legacy)

    def test_truth_to_closed_modern_kind_allowed(self):
        """Case 4: truth->closed (legacy), kind='truth_validation_complete' -> allowed."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[
                _fake_note("WQ-UNI-3029", "truth_validation_complete", "any body")
            ]
        )
        with _enforce_on():
            with patch.object(client._backend, "update") as mock_upd:
                mock_upd.return_value = [_fake_row(stage="closed", status="closed")]
                result = client.update_ticket("WQ-UNI-3029", stage="closed")
        assert result.stage == "closed"

    def test_truth_to_closed_no_evidence_raises(self):
        """Case 5: truth->closed (legacy), no eligible note -> raises in enforce mode."""
        client = self._build_client()
        client.list_notes = MagicMock(  # type: ignore[method-assign]
            return_value=[_fake_note("WQ-UNI-3029", "rtk_audit", "verdict=pass")]
        )
        with _enforce_on():
            with pytest.raises(StageTransitionEvidenceError) as exc_info:
                client.update_ticket("WQ-UNI-3029", stage="closed")
        assert exc_info.value.missing_field == "rtk_truth_cleared_note_missing"
