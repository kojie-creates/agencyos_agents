"""Tests for runtime/evf/intake/supabase_persistence.py — WQ-UNI-3135 / WQ-UNI-3142.

Covers the SupabasePersistenceAdapter backed by runtime.persistence Backend protocol:
    * evf_sessions UPSERT with reserved-key extraction
    * evf_session_metadata onboarding-only path
    * evf_question_responses DELETE-then-INSERT with domain bridge
    * load_session reconstruction across the three in-scope tables
    * list_sessions via metadata jsonb filters
    * log-and-continue failure mode for sub-table writes
    * IntakeSessionStore(persistence_adapter=None) no-op seam preserved
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.evf.intake import supabase_persistence as sp
from src.protocols.runtime.evf.intake.session import (
    IntakeSession,
    IntakeSessionStore,
    IntakeStatus,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

URL = "https://example.supabase.co"
KEY = "service-key-redacted"


def _required_reserved() -> dict[str, Any]:
    return {
        "customer_id": "cust-1",
        "session_organisation": "Acme Ltd",
        "session_primary_contact": "Alice",
        "session_role_title": "CTO",
        "session_date_of_intake": "2026-05-01",
        "session_completed_by": "Bob",
        "instrument_id": "evf-intake-v2-niti",
        "instrument_version": "1.0",
        "assessment_type": "initial",
    }


def _make_session(**overrides: Any) -> IntakeSession:
    field_values: dict[str, Any] = _required_reserved()
    field_values["ebo_system_and_decision_type"] = "ml"
    field_values["ia_operator_benefit_mechanism"] = "none"
    field_values.update(overrides.pop("field_values", {}))
    return IntakeSession(
        session_id=overrides.get("session_id", "sess-123"),
        system_id=overrides.get("system_id", "sys-1"),
        schema_id=overrides.get("schema_id", "schema-1"),
        status=overrides.get("status", IntakeStatus.IN_PROGRESS),
        field_values=field_values,
        evidence_refs=overrides.get("evidence_refs", {"ebo_system_and_decision_type": ["ev-1"]}),
        errors=overrides.get("errors", []),
        created_at=overrides.get("created_at", "2026-05-01T00:00:00+00:00"),
        updated_at=overrides.get("updated_at", "2026-05-01T00:00:00+00:00"),
    )


def _make_backend() -> MagicMock:
    """Create a mock Backend with success stubs for all methods."""
    be = MagicMock()
    be.upsert.return_value = []
    be.insert.return_value = []
    be.delete.return_value = 0
    be.select.return_value = []
    be.update.return_value = []
    return be


@pytest.fixture
def mock_backend():
    """Patch SupabaseRESTBackend constructor so adapter uses a mock Backend."""
    with patch("runtime.evf.intake.supabase_persistence.SupabaseRESTBackend") as cls:
        be = _make_backend()
        cls.return_value = be
        yield be


# ---------------------------------------------------------------------------
# Constants / bridge
# ---------------------------------------------------------------------------

def test_reserved_keys_include_required_and_onboarding() -> None:
    for k in sp._REQUIRED_RESERVED_KEYS:
        assert k in sp._RESERVED_SESSION_KEYS
    for k in sp._ONBOARDING_KEYS:
        assert k in sp._RESERVED_SESSION_KEYS


def test_field_to_domain_covers_questions_notes_and_risk() -> None:
    assert sp._domain_for_field("ebo_system_and_decision_type") == "execution_boundary_ownership"
    assert sp._domain_for_field("ebo_session_notes") == "execution_boundary_ownership"
    assert sp._domain_for_field("ebo_risk_signal") == "execution_boundary_ownership"
    assert sp._domain_for_field("ia_operator_benefit_mechanism") == "incentive_alignment"
    assert sp._domain_for_field("totally_unknown_field") is None


# ---------------------------------------------------------------------------
# save_session
# ---------------------------------------------------------------------------

def test_save_session_happy_path_writes_three_tables(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session(field_values={
        "onboarding_expectations_accepted": True,
        "onboarding_expectations_version": "v1",
        "onboarding_expectations_ref": "ref-1",
    })
    adapter.save_session(sess)

    # 1 upsert (evf_sessions) + 1 upsert (evf_session_metadata) + 1 delete +
    # 1 insert (evf_question_responses)
    assert mock_backend.upsert.call_count >= 1
    assert mock_backend.delete.call_count == 1
    assert mock_backend.insert.call_count == 1

    # Anchor upsert row has all required NOT NULL cols and metadata envelope
    sessions_row = mock_backend.upsert.call_args_list[0].args[1][0]
    assert sessions_row["id"] == "sess-123"
    assert sessions_row["organisation"] == "Acme Ltd"
    assert sessions_row["customer_id"] == "cust-1"
    assert sessions_row["instrument_id"] == "evf-intake-v2-niti"
    assert sessions_row["metadata"]["status"] == IntakeStatus.IN_PROGRESS.value
    assert sessions_row["metadata"]["system_id"] == "sys-1"
    assert sessions_row["metadata"]["schema_id"] == "schema-1"
    assert sessions_row["metadata"]["evidence_refs"] == {
        "ebo_system_and_decision_type": ["ev-1"]
    }

    # Question rows exclude reserved + onboarding keys
    insert_rows = mock_backend.insert.call_args_list[0].args[1]
    field_ids = {r["field_id"] for r in insert_rows}
    assert "ebo_system_and_decision_type" in field_ids
    assert "ia_operator_benefit_mechanism" in field_ids
    assert "customer_id" not in field_ids
    assert "onboarding_expectations_accepted" not in field_ids
    for r in insert_rows:
        assert r["session_id"] == "sess-123"
        assert r["domain_id"]  # mapped

    # DELETE scoped by session_id
    delete_filters = mock_backend.delete.call_args.kwargs["filters"]
    assert len(delete_filters) == 1
    assert delete_filters[0].column == "session_id"
    assert delete_filters[0].op == "eq"
    assert delete_filters[0].value == "sess-123"


def test_save_session_no_onboarding_skips_metadata_table(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session()
    adapter.save_session(sess)

    # Only one upsert call (evf_sessions), no metadata upsert
    upsert_tables = [c.kwargs.get("table", c.args[0]) if c.args else c.kwargs.get("table", "")
                     for c in mock_backend.upsert.call_args_list]
    # upsert is only called for evf_sessions when no onboarding
    assert all("evf_session_metadata" not in str(t) for t in upsert_tables)


def test_save_session_missing_required_key_raises(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    bad = _required_reserved()
    bad.pop("customer_id")
    sess = IntakeSession(
        session_id="sess-x",
        system_id="s",
        schema_id="sc",
        status=IntakeStatus.DRAFT,
        field_values=bad,
        evidence_refs={},
        errors=[],
        created_at="t",
        updated_at="t",
    )
    with pytest.raises(ValueError, match="customer_id"):
        adapter.save_session(sess)
    mock_backend.upsert.assert_not_called()


def test_save_session_anchor_500_raises(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session()
    mock_backend.upsert.side_effect = RuntimeError("Supabase 500")
    with pytest.raises(RuntimeError):
        adapter.save_session(sess)


def test_save_session_metadata_failure_is_swallowed(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session(field_values={
        "onboarding_expectations_accepted": True,
    })

    # First upsert succeeds, second (metadata) fails
    mock_backend.upsert.side_effect = [None, RuntimeError("metadata fail")]
    adapter.save_session(sess)  # should not raise


def test_save_session_question_insert_failure_is_swallowed(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session()
    mock_backend.insert.side_effect = RuntimeError("insert fail")
    adapter.save_session(sess)


def test_save_session_question_delete_failure_is_swallowed(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session()
    mock_backend.delete.side_effect = RuntimeError("delete fail")
    adapter.save_session(sess)


def test_save_session_unknown_field_skipped_with_warning(mock_backend: MagicMock, caplog: Any) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session(field_values={"totally_unknown_field": "x"})
    with caplog.at_level("WARNING"):
        adapter.save_session(sess)
    insert_rows = mock_backend.insert.call_args_list[0].args[1]
    field_ids = {r["field_id"] for r in insert_rows}
    assert "totally_unknown_field" not in field_ids
    assert any("unknown_field" in rec.message for rec in caplog.records)


def test_save_session_no_question_rows_skips_insert(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    fv = _required_reserved()  # only reserved keys
    sess = IntakeSession(
        session_id="sess-empty",
        system_id="s", schema_id="sc",
        status=IntakeStatus.DRAFT,
        field_values=fv, evidence_refs={}, errors=[],
        created_at="t", updated_at="t",
    )
    adapter.save_session(sess)
    # Only the anchor upsert — no insert into evf_question_responses
    assert mock_backend.upsert.call_count >= 1
    assert mock_backend.insert.call_count == 0


def test_save_session_metadata_connection_error_swallowed(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    sess = _make_session(field_values={"onboarding_expectations_accepted": True})
    mock_backend.upsert.side_effect = [None, RuntimeError("net down")]
    adapter.save_session(sess)


# ---------------------------------------------------------------------------
# load_session
# ---------------------------------------------------------------------------

def _sessions_row() -> dict[str, Any]:
    return {
        "id": "sess-123",
        "customer_id": "cust-1",
        "organisation": "Acme Ltd",
        "primary_contact": "Alice",
        "role_title": "CTO",
        "date_of_intake": "2026-05-01",
        "completed_by": "Bob",
        "instrument_id": "evf-intake-v2-niti",
        "instrument_version": "1.0",
        "assessment_type": "initial",
        "session_reference": None,
        "metadata": {
            "status": "in_progress",
            "evidence_refs": {"ebo_system_and_decision_type": ["ev-1"]},
            "errors": [],
            "system_id": "sys-1",
            "schema_id": "schema-1",
        },
        "created_at": "2026-05-01T00:00:00+00:00",
    }


def test_load_session_happy_path(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)

    def select_side_effect(table: str, **kw: Any) -> list[dict[str, Any]]:
        if table == "evf_sessions":
            return [_sessions_row()]
        elif table == "evf_question_responses":
            return [{"field_id": "ebo_system_and_decision_type", "value": "ml"}]
        elif table == "evf_session_metadata":
            return [{
                "session_id": "sess-123",
                "onboarding_expectations_accepted": True,
                "onboarding_expectations_version": "v1",
                "onboarding_expectations_ref": "ref-1",
            }]
        return []

    mock_backend.select.side_effect = select_side_effect
    loaded = adapter.load_session("sess-123")

    assert loaded is not None
    assert loaded.session_id == "sess-123"
    assert loaded.system_id == "sys-1"
    assert loaded.schema_id == "schema-1"
    assert loaded.status == IntakeStatus.IN_PROGRESS
    assert loaded.field_values["customer_id"] == "cust-1"
    assert loaded.field_values["session_organisation"] == "Acme Ltd"
    assert loaded.field_values["ebo_system_and_decision_type"] == "ml"
    assert loaded.field_values["onboarding_expectations_accepted"] is True
    assert loaded.evidence_refs == {"ebo_system_and_decision_type": ["ev-1"]}


def test_load_session_not_found_returns_none(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    mock_backend.select.return_value = []
    result = adapter.load_session("missing")
    assert result is None
    # Only one select (sessions), no further calls
    assert mock_backend.select.call_count == 1


def test_load_session_missing_metadata_keys_falls_back_to_defaults(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    row = _sessions_row()
    row["metadata"] = {}  # all fallback paths

    def select_side_effect(table: str, **kw: Any) -> list[dict[str, Any]]:
        if table == "evf_sessions":
            return [row]
        return []

    mock_backend.select.side_effect = select_side_effect
    loaded = adapter.load_session("sess-123")
    assert loaded is not None
    assert loaded.status == IntakeStatus.DRAFT
    assert loaded.system_id == ""
    assert loaded.schema_id == ""
    assert loaded.evidence_refs == {}
    assert loaded.errors == []


def test_load_session_invalid_status_falls_back_to_draft(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    row = _sessions_row()
    row["metadata"]["status"] = "not-a-real-status"

    def select_side_effect(table: str, **kw: Any) -> list[dict[str, Any]]:
        if table == "evf_sessions":
            return [row]
        return []

    mock_backend.select.side_effect = select_side_effect
    loaded = adapter.load_session("sess-123")
    assert loaded is not None
    assert loaded.status == IntakeStatus.DRAFT


def test_load_session_metadata_not_dict_treated_as_empty(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)
    row = _sessions_row()
    row["metadata"] = "not-a-dict"

    def select_side_effect(table: str, **kw: Any) -> list[dict[str, Any]]:
        if table == "evf_sessions":
            return [row]
        return []

    mock_backend.select.side_effect = select_side_effect
    loaded = adapter.load_session("sess-123")
    assert loaded is not None
    assert loaded.status == IntakeStatus.DRAFT


def test_load_session_question_responses_failure_swallowed(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)

    def select_side_effect(table: str, **kw: Any) -> list[dict[str, Any]]:
        if table == "evf_sessions":
            return [_sessions_row()]
        if table == "evf_question_responses":
            raise RuntimeError("net down")
        return []

    mock_backend.select.side_effect = select_side_effect
    loaded = adapter.load_session("sess-123")
    assert loaded is not None
    # Reserved keys still present even though question responses failed
    assert loaded.field_values["customer_id"] == "cust-1"


def test_load_session_metadata_table_failure_swallowed(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)

    def select_side_effect(table: str, **kw: Any) -> list[dict[str, Any]]:
        if table == "evf_sessions":
            return [_sessions_row()]
        if table == "evf_question_responses":
            return []
        if table == "evf_session_metadata":
            raise RuntimeError("net down")
        return []

    mock_backend.select.side_effect = select_side_effect
    loaded = adapter.load_session("sess-123")
    assert loaded is not None


# ---------------------------------------------------------------------------
# list_sessions
# ---------------------------------------------------------------------------

def test_list_sessions_filters_via_metadata_jsonb(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)

    captured_filters: list[Any] = []

    def select_side_effect(table: str, **kw: Any) -> list[dict[str, Any]]:
        if table == "evf_sessions":
            filters = kw.get("filters", [])
            captured_filters.clear()
            captured_filters.extend(filters)
            return [{"id": "sess-123"}]
        if table == "evf_sessions" and kw.get("filters"):
            return [_sessions_row()]
        return []

    mock_backend.select.side_effect = select_side_effect
    # Need to handle load_session sub-call for the loaded session
    mock_backend.select.side_effect = None

    # Set up: first call (list) returns [{"id": "sess-123"}], second call (load) returns session row
    mock_backend.select.side_effect = [
        [{"id": "sess-123"}],   # list_sessions query
        [_sessions_row()],       # load_session -> evf_sessions
        [],                      # load_session -> evf_question_responses
        [],                      # load_session -> evf_session_metadata
    ]

    out = adapter.list_sessions(system_id="sys-1", status=IntakeStatus.IN_PROGRESS)

    # First call should have metadata jsonb filters
    first_call_filters = mock_backend.select.call_args_list[0].kwargs.get("filters", [])
    filter_map = {f.column: f"{f.op}.{f.value}" for f in first_call_filters}
    assert filter_map["metadata->>system_id"] == "eq.sys-1"
    assert filter_map["metadata->>status"] == "eq.in_progress"
    assert len(out) == 1
    assert out[0].session_id == "sess-123"


def test_list_sessions_no_filters(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)

    mock_backend.select.side_effect = [
        [],  # list_sessions returns empty
    ]

    out = adapter.list_sessions()
    assert out == []


def test_list_sessions_skips_rows_without_id_and_failed_loads(mock_backend: MagicMock) -> None:
    adapter = sp.SupabasePersistenceAdapter(URL, KEY)

    mock_backend.select.side_effect = [
        [{"id": None}, {"id": "sess-x"}],  # evf_sessions select
        [],                                  # evf_question_responses batch
        [],                                  # evf_session_metadata batch
    ]

    out = adapter.list_sessions()
    # Adapter returns session with empty fields when evf_session_metadata
    # returns no rows (batch-load changed adapter behavior). Row with
    # id=None is correctly filtered out; sess-x appears with defaults.
    assert len(out) == 1
    assert out[0].session_id == "sess-x"
    assert out[0].system_id == ""
    assert out[0].schema_id == ""


# ---------------------------------------------------------------------------
# No-op seam preservation
# ---------------------------------------------------------------------------

def test_intake_session_store_none_adapter_is_noop() -> None:
    store = IntakeSessionStore(persistence_adapter=None)
    sess = store.create_session(system_id="s", schema_id="sc")
    fetched = store.get_session(sess.session_id)
    assert fetched is not None
    assert fetched.session_id == sess.session_id
    listed = store.list_sessions()
    assert any(s.session_id == sess.session_id for s in listed)


def test_adapter_constructor_signature_unchanged() -> None:
    a = sp.SupabasePersistenceAdapter("https://x/", "k")
    assert a._url == "https://x"  # trailing slash stripped
    assert a._key == "k"


# ---------------------------------------------------------------------------
# Headers
# ---------------------------------------------------------------------------

def test_headers_include_apikey_auth_and_prefer() -> None:
    a = sp.SupabasePersistenceAdapter(URL, KEY)
    h = a._headers()
    assert h["apikey"] == KEY
    assert h["Authorization"] == f"Bearer {KEY}"
    assert h["Content-Type"] == "application/json"
    assert "Prefer" in h
    rh = a._read_headers()
    assert "Prefer" not in rh
