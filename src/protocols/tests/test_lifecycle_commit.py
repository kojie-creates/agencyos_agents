"""Hermetic tests for tools/lifecycle_commit.py.

Stubs `tools.ticketing.default_client` to avoid hitting Supabase and
verifies commit message format and Ticket-dataclass attribute access.
"""

from __future__ import annotations

import io
from contextlib import redirect_stdout
from dataclasses import dataclass
from typing import Any
from unittest.mock import patch

from tools import lifecycle_commit


@dataclass(frozen=True)
class _StubTicket:
    """Minimal stand-in matching the production Ticket dataclass shape."""
    wq_id: str
    title: str
    metadata: dict[str, Any]


def _run_main_with_stub(ticket: _StubTicket, wq_id: str) -> tuple[int, str]:
    class _StubClient:
        def get_ticket(self, _wq_id: str):
            return ticket

    with patch.object(lifecycle_commit, "fetch_ticket", return_value=ticket):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = lifecycle_commit.main(["--wq-id", wq_id, "--dry-run"])
        return rc, buf.getvalue().strip()


def test_format_message_lowercases_title():
    msg = lifecycle_commit.format_message("WQ-UNI-3003", "Fix THIS Thing", "fix")
    assert msg == "fix(WQ-UNI-3003): fix this thing"


def test_infer_type_from_title_fix():
    assert lifecycle_commit.infer_type_from_title("Fix the broken thing") == "fix"


def test_infer_type_from_title_feat():
    assert lifecycle_commit.infer_type_from_title("Add new dashboard widget") == "feat"


def test_infer_type_from_title_default_chore():
    assert lifecycle_commit.infer_type_from_title("Migrate config layout") == "chore"


def test_resolve_type_prefers_metadata_hint():
    t = _StubTicket(
        wq_id="WQ-UNI-9999",
        title="Add new dashboard widget",
        metadata={"commit_type": "chore"},
    )
    assert lifecycle_commit.resolve_type(t) == "chore"


def test_resolve_type_falls_back_to_title():
    t = _StubTicket(
        wq_id="WQ-UNI-9999",
        title="Fix tools/lifecycle_commit.py Ticket-as-dict bug",
        metadata={},
    )
    assert lifecycle_commit.resolve_type(t) == "fix"


def test_main_prints_formatted_message_for_fix_ticket():
    ticket = _StubTicket(
        wq_id="WQ-UNI-3003",
        title="Fix tools/lifecycle_commit.py Ticket-as-dict bug",
        metadata={},
    )
    rc, out = _run_main_with_stub(ticket, "WQ-UNI-3003")
    assert rc == 0
    assert out == "fix(WQ-UNI-3003): fix tools/lifecycle_commit.py ticket-as-dict bug"


def test_main_uses_dataclass_attribute_access_not_dict_get():
    """Regression: previously called ticket.get('title') which crashes on dataclass."""
    ticket = _StubTicket(
        wq_id="WQ-UNI-9999",
        title="Add widget",
        metadata={},
    )
    rc, out = _run_main_with_stub(ticket, "WQ-UNI-9999")
    assert rc == 0
    assert out == "feat(WQ-UNI-9999): add widget"
