"""WQ-UNI-3140 — live SupabaseRESTBackend driver tests (no mocks).

Runs against the OBEXGATE Supabase project's ``persistence_sandbox`` table
(created by migration ``wq_uni_3140_persistence_sandbox``). Skips when
``SUPABASE_URL`` / ``SUPABASE_SECRET_KEY`` are not configured (mirrors the
WQ-UNI-3137 live-test pattern).

Covers all 7 Protocol ops + the no-op transaction context.
"""
from __future__ import annotations

import os
import uuid

import pytest

try:
    from tools.secret_loader import get_secret  # type: ignore
except Exception:  # pragma: no cover
    def get_secret(_name: str) -> str | None:
        return None


def _resolve(name: str) -> str | None:
    return os.environ.get(name) or get_secret(name)


SUPABASE_URL = _resolve("SUPABASE_URL")
SUPABASE_KEY = _resolve("SUPABASE_SECRET_KEY")

pytestmark = pytest.mark.skipif(
    not (SUPABASE_URL and SUPABASE_KEY),
    reason="SUPABASE_URL + SUPABASE_SECRET_KEY required for live driver tests",
)

from src.protocols.runtime.persistence.backend import Filter, Order  # noqa: E402
from src.protocols.runtime.persistence.drivers.supabase_rest import (  # noqa: E402
    SupabaseRESTBackend,
    _format_filter_value,
    _filters_to_params,
)

TABLE = "persistence_sandbox"


@pytest.fixture
def backend():
    be = SupabaseRESTBackend.from_env()
    return be


@pytest.fixture
def cleanup_ids():
    ids: list[str] = []
    yield ids
    if ids:
        be = SupabaseRESTBackend.from_env()
        be.delete(TABLE, filters=[Filter("id", "in", ids)])


def _new_id(prefix: str = "rest") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


# --- pure helpers (no network) -----------------------------------------

def test_format_filter_value_eq():
    assert _format_filter_value("eq", "X") == "eq.X"


def test_format_filter_value_in_list():
    out = _format_filter_value("in", ["a", "b"])
    assert out == "in.(a,b)"


def test_format_filter_value_in_quotes_special():
    out = _format_filter_value("in", ["a,b", 'c"d'])
    assert out.startswith("in.(") and '"a,b"' in out


def test_format_filter_value_in_with_none():
    assert _format_filter_value("in", [None, 1]) == "in.(null,1)"


def test_format_filter_value_in_requires_iterable():
    with pytest.raises(ValueError):
        _format_filter_value("in", "x")


def test_format_filter_value_is():
    assert _format_filter_value("is", None) == "is.null"
    assert _format_filter_value("is", True) == "is.true"
    assert _format_filter_value("is", False) == "is.false"
    assert _format_filter_value("is", "weird") == "is.weird"


def test_format_filter_value_none_default_op():
    assert _format_filter_value("eq", None) == "eq.null"


def test_filters_to_params_preserves_order():
    fs = [Filter("a", "eq", 1), Filter("b", "gt", 2)]
    assert _filters_to_params(fs) == [("a", "eq.1"), ("b", "gt.2")]


# --- live ops -----------------------------------------------------------

def test_insert_and_select(backend, cleanup_ids):
    sid = _new_id()
    cleanup_ids.append(sid)
    backend.insert(TABLE, [{"id": sid, "label": "alpha", "count": 1}])
    rows = backend.select(TABLE, filters=[Filter("id", "eq", sid)])
    assert len(rows) == 1 and rows[0]["label"] == "alpha"


def test_insert_returning(backend, cleanup_ids):
    sid = _new_id()
    cleanup_ids.append(sid)
    out = backend.insert(
        TABLE, [{"id": sid, "label": "beta"}], returning=True
    )
    assert out and out[0]["id"] == sid


def test_select_columns_order_limit(backend, cleanup_ids):
    a = _new_id("ord-a")
    b = _new_id("ord-b")
    cleanup_ids.extend([a, b])
    backend.insert(
        TABLE,
        [
            {"id": a, "label": "z", "count": 10},
            {"id": b, "label": "y", "count": 20},
        ],
    )
    rows = backend.select(
        TABLE,
        filters=[Filter("id", "in", [a, b])],
        columns=("id", "count"),
        order=(Order("count", descending=True),),
        limit=1,
    )
    assert rows == [{"id": b, "count": 20}]


def test_upsert_merges(backend, cleanup_ids):
    sid = _new_id("ups")
    cleanup_ids.append(sid)
    backend.upsert(
        TABLE, [{"id": sid, "label": "v1", "count": 1}], on_conflict=("id",)
    )
    backend.upsert(
        TABLE,
        [{"id": sid, "label": "v2", "count": 2}],
        on_conflict=("id",),
        returning=True,
    )
    rows = backend.select(TABLE, filters=[Filter("id", "eq", sid)])
    assert rows[0]["label"] == "v2" and rows[0]["count"] == 2


def test_update(backend, cleanup_ids):
    sid = _new_id("upd")
    cleanup_ids.append(sid)
    backend.insert(TABLE, [{"id": sid, "label": "old", "count": 5}])
    out = backend.update(
        TABLE,
        {"label": "new"},
        filters=[Filter("id", "eq", sid)],
        returning=True,
    )
    assert out and out[0]["label"] == "new"


def test_update_requires_filters(backend):
    with pytest.raises(ValueError):
        backend.update(TABLE, {"label": "x"}, filters=[])


def test_delete_returns_count(backend, cleanup_ids):
    sid = _new_id("del")
    backend.insert(TABLE, [{"id": sid, "label": "tbd"}])
    n = backend.delete(TABLE, filters=[Filter("id", "eq", sid)])
    assert n == 1
    # Make sure cleanup fixture doesn't try to delete an absent id.
    cleanup_ids.extend([])


def test_delete_requires_filters(backend):
    with pytest.raises(ValueError):
        backend.delete(TABLE, filters=[])


def test_filter_neq_gte_lte_like_is(backend, cleanup_ids):
    a = _new_id("flt-a")
    b = _new_id("flt-b")
    c = _new_id("flt-c")
    cleanup_ids.extend([a, b, c])
    backend.insert(
        TABLE,
        [
            {"id": a, "label": "apple", "count": 1, "flag": True},
            {"id": b, "label": "apricot", "count": 5, "flag": False},
            {"id": c, "label": "banana", "count": 9, "flag": None},
        ],
    )
    # neq + gte + lte
    rows = backend.select(
        TABLE,
        filters=[
            Filter("id", "in", [a, b, c]),
            Filter("count", "gte", 5),
            Filter("count", "lte", 9),
            Filter("label", "neq", "banana"),
        ],
    )
    assert {r["id"] for r in rows} == {b}
    # like
    rows = backend.select(
        TABLE,
        filters=[Filter("id", "in", [a, b, c]), Filter("label", "like", "ap*")],
    )
    assert {r["id"] for r in rows} == {a, b}
    # is null
    rows = backend.select(
        TABLE,
        filters=[Filter("id", "in", [a, b, c]), Filter("flag", "is", None)],
    )
    assert {r["id"] for r in rows} == {c}
    # gt + lt
    rows = backend.select(
        TABLE,
        filters=[
            Filter("id", "in", [a, b, c]),
            Filter("count", "gt", 1),
            Filter("count", "lt", 9),
        ],
    )
    assert {r["id"] for r in rows} == {b}


def test_jsonb_arrow_filter(backend, cleanup_ids):
    sid = _new_id("jsb")
    cleanup_ids.append(sid)
    backend.insert(
        TABLE,
        [{"id": sid, "label": "j", "metadata": {"system_id": "alpha"}}],
    )
    rows = backend.select(
        TABLE, filters=[Filter("metadata->>system_id", "eq", "alpha")]
    )
    assert any(r["id"] == sid for r in rows)


def test_rpc_round_trip(backend):
    # PostgREST RPC uses named-arg JSON body; sandbox fn echoes ``payload``.
    out = backend.rpc("persistence_sandbox_echo", {"payload": {"k": "v"}})
    assert out == {"k": "v"}


def test_transaction_is_noop_context(backend, cleanup_ids):
    sid = _new_id("tx")
    cleanup_ids.append(sid)
    with backend.transaction() as be2:
        assert be2 is backend
        be2.insert(TABLE, [{"id": sid, "label": "tx"}])
    rows = backend.select(TABLE, filters=[Filter("id", "eq", sid)])
    assert rows and rows[0]["label"] == "tx"
