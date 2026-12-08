"""WQ-UNI-3136: caller-side reserved-key hoist tests for
``_persist_evf_session_mirror`` in ``tools/mcp/server/main.py``.

These tests prove non-no-op persistence: the 9 reserved keys required by
``SupabasePersistenceAdapter.save_session`` (locked by WQ-UNI-3135) are
hoisted to the top level of ``IntakeSession.field_values`` before the
adapter call, and the ``ValueError`` path now surfaces explicitly instead
of being silently swallowed.
"""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import patch

from tools.mcp.server import main as srv


def _form() -> dict[str, Any]:
    """Realistic intake_form with all 8 session reserved keys present."""
    return {
        "session": {
            "session_organisation": "Acme Health",
            "session_primary_contact": "Dr. Sam",
            "session_role_title": "Lead Clinician",
            "session_date_of_intake": "2026-05-01",
            "session_completed_by": "intake-bot",
            "instrument_id": "evf",
            "instrument_version": "v1",
            "assessment_type": "baseline",
        },
        "domains": [],
        "diagnostic": {},
    }


class _CapturingAdapter:
    """Stand-in adapter that records the session it would persist."""

    def __init__(self) -> None:
        self.saved: list[Any] = []

    def save_session(self, session: Any) -> None:
        # Mirror the real adapter's contract: reject on missing required keys.
        required = (
            "customer_id",
            "session_organisation",
            "session_primary_contact",
            "session_role_title",
            "session_date_of_intake",
            "session_completed_by",
            "instrument_id",
            "instrument_version",
            "assessment_type",
        )
        missing = [k for k in required if k not in (session.field_values or {})]
        if missing:
            raise ValueError(
                "evf_sessions missing required reserved keys: " + ", ".join(sorted(missing))
            )
        self.saved.append(session)


def test_hoists_reserved_keys_and_persists() -> None:
    adapter = _CapturingAdapter()
    with patch.object(srv, "_resolve_evf_persistence", return_value=adapter):
        srv._persist_evf_session_mirror(
            submission_id="sub-1",
            intake_session_id="sess-1",
            org_id="org-42",
            intake_form=_form(),
        )
    assert len(adapter.saved) == 1, "expected one persisted session (non-no-op)"
    fv = adapter.saved[0].field_values
    # All 9 reserved keys present at top level.
    for key in (
        "customer_id",
        "session_organisation",
        "session_primary_contact",
        "session_role_title",
        "session_date_of_intake",
        "session_completed_by",
        "instrument_id",
        "instrument_version",
        "assessment_type",
    ):
        assert key in fv, f"reserved key missing from field_values: {key}"
    # customer_id sourced from org_id when absent in form.
    assert fv["customer_id"] == "org-42"
    assert fv["session_organisation"] == "Acme Health"
    assert fv["instrument_id"] == "evf"
    # Session metadata also reflected on dataclass.
    assert adapter.saved[0].session_id == "sess-1"
    assert adapter.saved[0].schema_id == "evf"


def test_form_supplied_customer_id_wins() -> None:
    adapter = _CapturingAdapter()
    form = _form()
    form["customer_id"] = "explicit-customer"
    with patch.object(srv, "_resolve_evf_persistence", return_value=adapter):
        srv._persist_evf_session_mirror(
            submission_id="sub-2",
            intake_session_id="sess-2",
            org_id="org-fallback",
            intake_form=form,
        )
    assert adapter.saved[0].field_values["customer_id"] == "explicit-customer"


def test_no_op_when_adapter_unconfigured() -> None:
    with patch.object(srv, "_resolve_evf_persistence", return_value=None):
        # Must not raise even with empty form.
        srv._persist_evf_session_mirror(
            submission_id="sub-3",
            intake_session_id="sess-3",
            org_id="org-1",
            intake_form={},
        )


def test_value_error_surfaced_with_context(caplog) -> None:
    """Adapter ValueError must log at ERROR with reserved-key context,
    not be silently swallowed at WARNING."""

    class _RaisingAdapter:
        def save_session(self, session: Any) -> None:
            raise ValueError("evf_sessions missing required reserved keys: customer_id")

    with patch.object(srv, "_resolve_evf_persistence", return_value=_RaisingAdapter()):
        with caplog.at_level(logging.ERROR):
            srv._persist_evf_session_mirror(
                submission_id="sub-4",
                intake_session_id="sess-4",
                org_id="org-9",
                intake_form=_form(),
            )
    assert any(
        "evf_persist_value_error" in r.getMessage() and "present_reserved=" in r.getMessage()
        for r in caplog.records
    ), "ValueError must surface as evf_persist_value_error with present_reserved context"


def test_generic_exception_still_swallowed_as_warning(caplog) -> None:
    class _BoomAdapter:
        def save_session(self, session: Any) -> None:
            raise RuntimeError("boom")

    with patch.object(srv, "_resolve_evf_persistence", return_value=_BoomAdapter()):
        with caplog.at_level(logging.WARNING):
            srv._persist_evf_session_mirror(
                submission_id="sub-5",
                intake_session_id="sess-5",
                org_id="org-9",
                intake_form=_form(),
            )
    assert any("evf_persist_failed" in r.getMessage() for r in caplog.records)


def test_non_dict_intake_form_falls_back_to_org_id() -> None:
    """Defensive: if intake_form is not a dict, customer_id must still be set
    from org_id so the adapter ValueError path can be exercised cleanly."""
    captured: list[Any] = []

    class _Capture:
        def save_session(self, session: Any) -> None:
            captured.append(session)
            raise ValueError("evf_sessions missing required reserved keys: assessment_type")

    with patch.object(srv, "_resolve_evf_persistence", return_value=_Capture()):
        srv._persist_evf_session_mirror(
            submission_id="sub-6",
            intake_session_id="sess-6",
            org_id="org-fallback",
            intake_form=None,  # type: ignore[arg-type]
        )
    assert captured and captured[0].field_values.get("customer_id") == "org-fallback"


def test_non_dict_session_treated_as_empty() -> None:
    """If intake_form['session'] is not a dict, treat as empty and let adapter
    raise ValueError; customer_id still hoisted from org_id."""
    captured: list[Any] = []

    class _Capture:
        def save_session(self, session: Any) -> None:
            captured.append(session)
            raise ValueError("evf_sessions missing required reserved keys: session_organisation")

    with patch.object(srv, "_resolve_evf_persistence", return_value=_Capture()):
        srv._persist_evf_session_mirror(
            submission_id="sub-8",
            intake_session_id="sess-8",
            org_id="org-x",
            intake_form={"session": "not-a-dict", "domains": [], "diagnostic": {}},
        )
    assert captured and captured[0].field_values["customer_id"] == "org-x"


def test_session_field_with_empty_string_is_not_hoisted() -> None:
    """Empty/None values in session must NOT overwrite — adapter contract
    distinguishes 'missing' from 'present-but-blank' upstream."""
    adapter = _CapturingAdapter()
    form = _form()
    form["session"]["session_organisation"] = ""  # blank
    # Other 7 still valid; customer_id from org_id. session_organisation absent.
    with patch.object(srv, "_resolve_evf_persistence", return_value=adapter):
        srv._persist_evf_session_mirror(
            submission_id="sub-7",
            intake_session_id="sess-7",
            org_id="org-blank",
            intake_form=form,
        )
    # Adapter raised ValueError (missing session_organisation) and we surfaced
    # it; nothing was persisted.
    assert adapter.saved == []
