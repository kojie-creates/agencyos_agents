"""WQ-UNI-3140 — live PostgresBackend driver tests (no mocks).

Uses the same OBEXGATE Postgres (Supabase-managed) instance as the REST
driver via direct ``DATABASE_URL`` (psycopg3 connection string). Skips
when ``DATABASE_URL`` is not configured. Targets the same
``persistence_sandbox`` table created by migration
``wq_uni_3140_persistence_sandbox``, so the two drivers are functionally
verified against the same schema.

Covers all 7 Protocol ops + real transaction (commit + rollback +
nested) + jsonb arrow filter translation.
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


DATABASE_URL = _resolve("DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL, reason="DATABASE_URL required for live PostgresBackend tests"
)

from src.protocols.runtime.persistence.backend import Filter, Order  # noqa: E402
from src.protocols.runtime.persistence.drivers.postgres import (  # noqa: E402
    PostgresBackend,
    _column_sql,
    _filter_clause,
)

TABLE = "persistence_sandbox"


@pytest.fixture(scope="module")
def backend():
    be = PostgresBackend.from_env()
    yield be
    be.close()


@pytest.fixture
def cleanup_ids(backend):
    ids: list[str] = []
    yield ids
    if ids:
        backend.delete(TABLE, filters=[Filter("id", "in", ids)])


def _new_id(prefix: str = "pg") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


# --- pure helpers (no DB) ----------------------------------------------

def test_column_sql_plain():
    assert "label" in _column_sql("label").as_string(None)


def test_column_sql_jsonb_arrow():
    out = _column_sql("metadata->>'system_id'").as_string(None)
    assert "metadata" in out and "->>" in out


def test_filter_clause_in_empty():
    clause, binds = _filter_clause(Filter("id", "in", []))
    assert "FALSE" in clause.as_string(None) and binds == []


def test_filter_clause_in_requires_iterable():
    with pytest.raises(ValueError):
        _filter_clause(Filter("id", "in", "x"))


def test_filter_clause_unsupported_op():
    with pytest.raises(ValueError):
        _filter_clause(Filter("id", "weird", 1))  # type: ignore[arg-type]


def test_filter_clause_is_variants():
    for v, frag in ((None, "IS NULL"), (True, "IS TRUE"), (False, "IS FALSE")):
        clause, _ = _filter_clause(Filter("flag", "is", v))
        assert frag in clause.as_string(None)


# --- live ops ----------------------------------------------------------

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


def test_insert_empty_rows_noop(backend):
    assert backend.insert(TABLE, [], returning=True) == []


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
    )
    rows = backend.select(TABLE, filters=[Filter("id", "eq", sid)])
    assert rows[0]["label"] == "v2" and rows[0]["count"] == 2


def test_upsert_requires_on_conflict(backend):
    with pytest.raises(ValueError):
        backend.upsert(TABLE, [{"id": "x"}], on_conflict=())


def test_update(backend, cleanup_ids):
    sid = _new_id("upd")
    cleanup_ids.append(sid)
    backend.insert(TABLE, [{"id": sid, "label": "old"}])
    out = backend.update(
        TABLE,
        {"label": "new", "metadata": {"k": "v"}},
        filters=[Filter("id", "eq", sid)],
        returning=True,
    )
    assert out and out[0]["label"] == "new" and out[0]["metadata"] == {"k": "v"}


def test_update_validation(backend):
    with pytest.raises(ValueError):
        backend.update(TABLE, {"label": "x"}, filters=[])
    with pytest.raises(ValueError):
        backend.update(TABLE, {}, filters=[Filter("id", "eq", "x")])


def test_delete_returns_rowcount(backend):
    sid = _new_id("del")
    backend.insert(TABLE, [{"id": sid, "label": "tbd"}])
    n = backend.delete(TABLE, filters=[Filter("id", "eq", sid)])
    assert n == 1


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
    rows = backend.select(
        TABLE,
        filters=[Filter("id", "in", [a, b, c]), Filter("label", "like", "ap%")],
    )
    assert {r["id"] for r in rows} == {a, b}
    rows = backend.select(
        TABLE,
        filters=[Filter("id", "in", [a, b, c]), Filter("flag", "is", None)],
    )
    assert {r["id"] for r in rows} == {c}
    rows = backend.select(
        TABLE,
        filters=[Filter("id", "in", [a, b, c]), Filter("flag", "is", True)],
    )
    assert {r["id"] for r in rows} == {a}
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
        TABLE, [{"id": sid, "label": "j", "metadata": {"system_id": "alpha"}}]
    )
    rows = backend.select(
        TABLE, filters=[Filter("metadata->>'system_id'", "eq", "alpha")]
    )
    assert any(r["id"] == sid for r in rows)


def test_rpc_round_trip(backend):
    out = backend.rpc("persistence_sandbox_echo", {"k": "v"})
    assert out == {"k": "v"}


def test_transaction_commits(backend, cleanup_ids):
    sid = _new_id("tx-commit")
    cleanup_ids.append(sid)
    with backend.transaction() as be2:
        assert be2 is backend
        be2.insert(TABLE, [{"id": sid, "label": "t1"}])
    rows = backend.select(TABLE, filters=[Filter("id", "eq", sid)])
    assert rows and rows[0]["label"] == "t1"


def test_transaction_rolls_back_on_error(backend):
    sid = _new_id("tx-roll")
    with pytest.raises(RuntimeError):
        with backend.transaction() as be2:
            be2.insert(TABLE, [{"id": sid, "label": "t2"}])
            raise RuntimeError("boom")
    rows = backend.select(TABLE, filters=[Filter("id", "eq", sid)])
    assert rows == []


def test_transaction_nested_reuses_outer(backend, cleanup_ids):
    sid = _new_id("tx-nest")
    cleanup_ids.append(sid)
    with backend.transaction():
        with backend.transaction():
            backend.insert(TABLE, [{"id": sid, "label": "n"}])
    rows = backend.select(TABLE, filters=[Filter("id", "eq", sid)])
    assert rows and rows[0]["label"] == "n"
