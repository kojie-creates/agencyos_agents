"""Tests for WQ-UNI-346: note hygiene — sanitize_ascii, update_note, delete_note."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from tools.ticketing.client import TicketingClient, _sanitize_ascii
from src.protocols.runtime.persistence import Filter


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_client() -> TicketingClient:
    return TicketingClient("https://example.supabase.co", "test-service-key")


# ---------------------------------------------------------------------------
# _sanitize_ascii unit tests
# ---------------------------------------------------------------------------

class TestSanitizeAsciiReplacements:
    def test_em_dash(self):
        assert _sanitize_ascii("hello—world") == "hello--world"

    def test_en_dash(self):
        assert _sanitize_ascii("hello–world") == "hello-world"

    def test_left_single_curly_quote(self):
        assert _sanitize_ascii("‘hello") == "'hello"

    def test_right_single_curly_quote(self):
        assert _sanitize_ascii("hello’") == "hello'"

    def test_left_double_curly_quote(self):
        assert _sanitize_ascii("“hello") == '"hello'

    def test_right_double_curly_quote(self):
        assert _sanitize_ascii("hello”") == 'hello"'

    def test_right_arrow(self):
        assert _sanitize_ascii("A→B") == "A->B"

    def test_left_arrow(self):
        assert _sanitize_ascii("A←B") == "A<-B"

    def test_remaining_non_ascii_becomes_question_mark(self):
        assert _sanitize_ascii("é") == "?"

    def test_ascii_only_unchanged(self):
        text = "Hello, world! No changes needed."
        assert _sanitize_ascii(text) == text

    def test_multiple_replacements_in_one_string(self):
        result = _sanitize_ascii("‘hello’ — world")
        assert result == "'hello' -- world"

    def test_warning_logged_on_replacement(self, caplog):
        with caplog.at_level(logging.WARNING):
            _sanitize_ascii("em—dash")
        assert "[note-hygiene]" in caplog.text
        assert "sanitize_ascii replacements applied" in caplog.text

    def test_no_warning_when_no_replacement(self, caplog):
        with caplog.at_level(logging.WARNING):
            _sanitize_ascii("plain ascii text")
        assert "[note-hygiene]" not in caplog.text


# ---------------------------------------------------------------------------
# append_note — sanitize_ascii parameter
# ---------------------------------------------------------------------------

class TestAppendNoteSanitizeAscii:
    def _note_row(self, body: str) -> dict:
        return {
            "id": 1,
            "wq_id": "WQ-UNI-346",
            "author": "tester",
            "kind": None,
            "body": body,
            "attachments": None,
            "created_at": "2026-04-23T00:00:00+00:00",
        }

    def test_sanitize_false_passes_through_unchanged(self):
        client = _make_client()
        raw = "em—dash"
        with patch.object(client._backend, "insert", return_value=[self._note_row(raw)]) as mock_ins:
            client.append_note("WQ-UNI-346", author="tester", body=raw, sanitize_ascii=False)
            kwargs = mock_ins.call_args.kwargs
            assert kwargs["rows"][0]["body"] == raw

    def test_sanitize_true_transliterates(self):
        client = _make_client()
        raw = "em—dash"
        with patch.object(client._backend, "insert", return_value=[self._note_row("em--dash")]) as mock_ins:
            client.append_note("WQ-UNI-346", author="tester", body=raw, sanitize_ascii=True)
            kwargs = mock_ins.call_args.kwargs
            assert kwargs["rows"][0]["body"] == "em--dash"

    def test_default_sanitize_false(self):
        """Default (no sanitize_ascii kwarg) must not alter the body."""
        client = _make_client()
        raw = "no—change"
        with patch.object(client._backend, "insert", return_value=[self._note_row(raw)]) as mock_ins:
            client.append_note("WQ-UNI-346", author="tester", body=raw)
            kwargs = mock_ins.call_args.kwargs
            assert kwargs["rows"][0]["body"] == raw

    def test_env_var_orin_note_ascii_activates_sanitization(self, monkeypatch):
        monkeypatch.setenv("ORIN_NOTE_ASCII", "1")
        client = _make_client()
        raw = "arrow→here"
        with patch.object(client._backend, "insert", return_value=[self._note_row("arrow->here")]) as mock_ins:
            client.append_note("WQ-UNI-346", author="tester", body=raw)
            kwargs = mock_ins.call_args.kwargs
            assert kwargs["rows"][0]["body"] == "arrow->here"

    def test_env_var_absent_does_not_sanitize(self, monkeypatch):
        monkeypatch.delenv("ORIN_NOTE_ASCII", raising=False)
        client = _make_client()
        raw = "arrow→here"
        with patch.object(client._backend, "insert", return_value=[self._note_row(raw)]) as mock_ins:
            client.append_note("WQ-UNI-346", author="tester", body=raw)
            kwargs = mock_ins.call_args.kwargs
            assert kwargs["rows"][0]["body"] == raw

    def test_warning_logged_when_sanitize_true(self, caplog):
        client = _make_client()
        raw = "em—dash"
        with patch.object(client._backend, "insert", return_value=[self._note_row("em--dash")]):
            with caplog.at_level(logging.WARNING):
                client.append_note("WQ-UNI-346", author="tester", body=raw, sanitize_ascii=True)
        assert "[note-hygiene]" in caplog.text

    def test_backwards_compatibility_signature_unchanged(self):
        """append_note must still accept (wq_id, *, author, body, kind, attachments) without error."""
        client = _make_client()
        row = {
            "id": 2, "wq_id": "WQ-UNI-346", "author": "a", "kind": "info",
            "body": "text", "attachments": None, "created_at": "2026-04-23T00:00:00+00:00",
        }
        with patch.object(client._backend, "insert", return_value=[row]):
            note = client.append_note(
                "WQ-UNI-346", author="a", body="text", kind="info", attachments=None
            )
        assert note.id == 2


# ---------------------------------------------------------------------------
# update_note
# ---------------------------------------------------------------------------

class TestUpdateNote:
    def test_calls_patch_on_ticket_notes_with_correct_id(self):
        client = _make_client()
        with patch.object(client._backend, "update", return_value=None) as mock_upd:
            client.update_note(42, "updated body")
        mock_upd.assert_called_once()
        kwargs = mock_upd.call_args.kwargs
        assert kwargs["filters"] == [Filter("id", "eq", 42)]
        assert kwargs["values"] == {"body": "updated body"}

    def test_raises_on_error_response(self):
        from tools.ticketing.client import TicketingError
        client = _make_client()
        with patch.object(client._backend, "update", side_effect=TicketingError("not found")):
            with pytest.raises(TicketingError):
                client.update_note(99, "body")


# ---------------------------------------------------------------------------
# delete_note (soft-delete)
# ---------------------------------------------------------------------------

class TestDeleteNote:
    def test_calls_patch_with_deleted_at_not_delete(self):
        client = _make_client()
        with patch.object(client._backend, "update", return_value=None) as mock_upd:
            client.delete_note(7)
        mock_upd.assert_called_once()
        kwargs = mock_upd.call_args.kwargs
        assert kwargs["filters"] == [Filter("id", "eq", 7)]
        assert "deleted_at" in kwargs["values"]

    def test_deleted_at_is_valid_iso_timestamp(self):
        client = _make_client()
        with patch.object(client._backend, "update", return_value=None) as mock_upd:
            client.delete_note(7)
        kwargs = mock_upd.call_args.kwargs
        deleted_at = kwargs["values"]["deleted_at"]
        # Must parse as a valid ISO datetime
        parsed = datetime.fromisoformat(deleted_at)
        assert parsed.tzinfo is not None, "deleted_at must be timezone-aware"

    def test_does_not_send_http_delete(self):
        client = _make_client()
        with patch.object(client._backend, "update", return_value=None) as mock_upd:
            client.delete_note(7)
        mock_upd.assert_called_once()
        assert "deleted_at" in mock_upd.call_args.kwargs["values"]

    def test_raises_on_error_response(self):
        from tools.ticketing.client import TicketingError
        client = _make_client()
        with patch.object(client._backend, "update", side_effect=TicketingError("server error")):
            with pytest.raises(TicketingError):
                client.delete_note(7)
