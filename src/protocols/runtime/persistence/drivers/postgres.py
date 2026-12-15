"""Postgres backend driver (WQ-UNI-3140).

psycopg3 + ``psycopg_pool.ConnectionPool`` over ``DATABASE_URL``. Functionally
equivalent to :class:`SupabaseRESTBackend` for the 7-op surface; the same
:class:`runtime.persistence.backend.Filter` triples that the REST driver maps
to ``?col=op.value`` query strings, this driver maps to parameterised SQL.

jsonb path filters: per architect design §3.1 option A, ``Filter.column`` may
contain a PostgREST-style jsonb path (``metadata->>system_id``). That syntax
is *already valid Postgres*, so the driver lifts it through unmodified into
the WHERE clause. Other column references are double-quoted as plain
identifiers.

Transactions: real. ``transaction()`` opens a psycopg connection scoped
context that surfaces the same backend; nested calls within an outer
transaction reuse that connection's ``BEGIN`` (psycopg autocommit toggling
is handled by the pool wrapper).
"""
from __future__ import annotations

import logging
import os
import threading
from contextlib import AbstractContextManager
from typing import Any, Sequence

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from ..backend import Backend, Filter, Order

logger = logging.getLogger(__name__)


# PostgREST op -> SQL operator (literal "%s" placeholders supplied by caller).
_OP_TO_SQL: dict[str, str] = {
    "eq": "=",
    "neq": "<>",
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
    "like": "LIKE",
}


def _column_sql(column: str) -> sql.Composable:
    """Render a column reference, passing through jsonb arrow paths verbatim.

    Plain identifiers are double-quoted via :class:`psycopg.sql.Identifier`.
    Anything containing ``->`` is treated as a jsonb-path expression and
    composed as a literal SQL fragment (the path itself contains no
    user-supplied data — it comes from code, mirroring the existing REST
    convention).
    """
    if "->" in column:
        # Split on the arrow and quote only the leading identifier; the rest
        # (``->>'system_id'``-style) is structural SQL.
        head, sep, tail = column.partition("->")
        head = head.strip()
        head_sql = sql.Identifier(head).as_string(None)
        return sql.SQL(f"{head_sql}{sep}{tail}")
    return sql.Identifier(column)


def _filter_clause(f: Filter) -> tuple[sql.Composable, list[Any]]:
    """Render a single Filter as a (composable_sql, bind_params) pair."""
    col = _column_sql(f.column)
    if f.op == "in":
        if not isinstance(f.value, (list, tuple, set)):
            raise ValueError("in filter requires a list/tuple/set value")
        values = list(f.value)
        if not values:
            # Empty IN — match nothing.
            return sql.SQL("FALSE"), []
        placeholders = sql.SQL(", ").join(sql.Placeholder() * len(values))
        return sql.SQL("{} IN ({})").format(col, placeholders), values
    if f.op == "is":
        if f.value is None:
            return sql.SQL("{} IS NULL").format(col), []
        if f.value is True:
            return sql.SQL("{} IS TRUE").format(col), []
        if f.value is False:
            return sql.SQL("{} IS FALSE").format(col), []
        return sql.SQL("{} IS {}").format(col, sql.Literal(f.value)), []
    op_sql = _OP_TO_SQL.get(f.op)
    if op_sql is None:
        raise ValueError(f"unsupported filter op: {f.op}")
    return sql.SQL("{} " + op_sql + " {}").format(col, sql.Placeholder()), [f.value]


def _where_clause(filters: Sequence[Filter]) -> tuple[sql.Composable, list[Any]]:
    if not filters:
        return sql.SQL(""), []
    parts: list[sql.Composable] = []
    binds: list[Any] = []
    for f in filters:
        clause, params = _filter_clause(f)
        parts.append(clause)
        binds.extend(params)
    return sql.SQL(" WHERE ") + sql.SQL(" AND ").join(parts), binds


class PostgresBackend:
    """psycopg3-backed :class:`Backend` implementation.

    WQ-UNI-3178: Accepts an optional TenantResourcePoolManager. When set,
    :meth:`_get_pool` routes to per-tenant connection pools for isolation.
    Without it, the single shared :class:`ConnectionPool` is used (existing
    behaviour preserved).
    """

    def __init__(
        self,
        dsn: str,
        *,
        min_size: int = 1,
        max_size: int = 4,
        tenant_pool_manager: Any = None,
    ) -> None:
        self._dsn = dsn
        self._pool = ConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            kwargs={"row_factory": dict_row, "autocommit": True},
            open=True,
        )
        # Per-thread active transaction connection (when transaction() is held).
        self._tls = threading.local()
        # WQ-UNI-3178: Optional per-tenant pool manager
        self._tenant_pool_manager = tenant_pool_manager

    @classmethod
    def from_env(cls) -> "PostgresBackend":
        try:
            from tools.secret_loader import get_secret  # type: ignore
        except Exception:  # pragma: no cover - defensive
            get_secret = None  # type: ignore[assignment]
        dsn = os.environ.get("DATABASE_URL")
        if not dsn and get_secret is not None:
            dsn = get_secret("DATABASE_URL")
        if not dsn:
            raise RuntimeError(
                "DATABASE_URL must be configured for PostgresBackend"
            )
        return cls(dsn)

    def close(self) -> None:
        self._pool.close()

    # -- connection acquisition ------------------------------------------

    def _active_conn(self):
        """Return the in-flight transaction connection, if any."""
        return getattr(self._tls, "conn", None)

    def _get_pool(self, tenant_id: str | None = None) -> ConnectionPool:
        """Return the appropriate connection pool for a tenant.

        When ``tenant_pool_manager`` is set and ``tenant_id`` is provided,
        returns the per-tenant connection pool from the manager. Otherwise
        returns the shared ``self._pool``.
        """
        if tenant_id is not None and self._tenant_pool_manager is not None:
            try:
                return self._tenant_pool_manager.get_connection_pool(
                    tenant_id=tenant_id,
                    dsn=self._dsn,
                    max_size=self._tenant_pool_manager._max_connections,
                )
            except Exception:
                logger.warning(
                    "Failed to get per-tenant pool for %s; falling back to shared pool",
                    tenant_id,
                )
        return self._pool

    def _execute(
        self,
        statement: sql.Composable,
        params: Sequence[Any],
        *,
        fetch: bool,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        conn = self._active_conn()
        if conn is not None:
            with conn.cursor() as cur:
                cur.execute(statement, params)
                if fetch and cur.description is not None:
                    return list(cur.fetchall())
                return []
        pool = self._get_pool(tenant_id)
        with pool.connection() as conn2:
            with conn2.cursor() as cur:
                cur.execute(statement, params)
                if fetch and cur.description is not None:
                    return list(cur.fetchall())
                return []

    # -- ops --------------------------------------------------------------

    def select(
        self,
        table: str,
        *,
        filters: Sequence[Filter] = (),
        columns: Sequence[str] | None = None,
        order: Sequence[Order] = (),
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        cols_sql: sql.Composable
        if columns:
            cols_sql = sql.SQL(", ").join(_column_sql(c) for c in columns)
        else:
            cols_sql = sql.SQL("*")
        where_sql, binds = _where_clause(filters)
        stmt = sql.SQL("SELECT {} FROM {}{}").format(
            cols_sql, sql.Identifier(table), where_sql
        )
        if order:
            order_parts = [
                sql.SQL("{} {}").format(
                    _column_sql(o.column),
                    sql.SQL("DESC") if o.descending else sql.SQL("ASC"),
                )
                for o in order
            ]
            stmt = stmt + sql.SQL(" ORDER BY ") + sql.SQL(", ").join(order_parts)
        if limit is not None:
            stmt = stmt + sql.SQL(" LIMIT {}").format(sql.Literal(int(limit)))
        return self._execute(stmt, binds, fetch=True)

    def _insert_core(
        self,
        table: str,
        rows: Sequence[dict[str, Any]],
        *,
        on_conflict: Sequence[str] | None,
        returning: bool,
    ) -> list[dict[str, Any]]:
        if not rows:
            return []
        # Union of all keys across rows so missing values become NULL.
        all_keys: list[str] = []
        seen: set[str] = set()
        for r in rows:
            for k in r:
                if k not in seen:
                    seen.add(k)
                    all_keys.append(k)
        col_idents = sql.SQL(", ").join(sql.Identifier(k) for k in all_keys)
        from psycopg.types.json import Jsonb

        def _coerce(v: Any) -> Any:
            if isinstance(v, (dict, list)):
                return Jsonb(v)
            return v

        rows_values: list[sql.Composable] = []
        binds: list[Any] = []
        ph = sql.SQL(", ").join(sql.Placeholder() * len(all_keys))
        for r in rows:
            rows_values.append(sql.SQL("({})").format(ph))
            for k in all_keys:
                binds.append(_coerce(r.get(k)))
        values_sql = sql.SQL(", ").join(rows_values)
        stmt = sql.SQL("INSERT INTO {} ({}) VALUES {}").format(
            sql.Identifier(table), col_idents, values_sql
        )
        if on_conflict is not None:
            conflict_idents = sql.SQL(", ").join(
                sql.Identifier(c) for c in on_conflict
            )
            update_assignments = sql.SQL(", ").join(
                sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(k))
                for k in all_keys
                if k not in on_conflict
            )
            if update_assignments.as_string(None).strip():
                stmt = stmt + sql.SQL(" ON CONFLICT ({}) DO UPDATE SET {}").format(
                    conflict_idents, update_assignments
                )
            else:
                stmt = stmt + sql.SQL(" ON CONFLICT ({}) DO NOTHING").format(
                    conflict_idents
                )
        if returning:
            stmt = stmt + sql.SQL(" RETURNING *")
        return self._execute(stmt, binds, fetch=returning)

    def insert(
        self,
        table: str,
        rows: Sequence[dict[str, Any]],
        *,
        returning: bool = False,
    ) -> list[dict[str, Any]]:
        return self._insert_core(table, rows, on_conflict=None, returning=returning)

    def upsert(
        self,
        table: str,
        rows: Sequence[dict[str, Any]],
        *,
        on_conflict: Sequence[str],
        returning: bool = False,
    ) -> list[dict[str, Any]]:
        if not on_conflict:
            raise ValueError("upsert requires non-empty on_conflict")
        return self._insert_core(
            table, rows, on_conflict=on_conflict, returning=returning
        )

    def update(
        self,
        table: str,
        values: dict[str, Any],
        *,
        filters: Sequence[Filter],
        returning: bool = False,
    ) -> list[dict[str, Any]]:
        if not filters:
            raise ValueError("update requires at least one Filter")
        if not values:
            raise ValueError("update requires at least one value")
        from psycopg.types.json import Jsonb

        keys = list(values.keys())

        def _coerce(v: Any) -> Any:
            if isinstance(v, (dict, list)):
                return Jsonb(v)
            return v

        set_sql = sql.SQL(", ").join(
            sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder())
            for k in keys
        )
        binds: list[Any] = [_coerce(values[k]) for k in keys]
        where_sql, where_binds = _where_clause(filters)
        binds.extend(where_binds)
        stmt = sql.SQL("UPDATE {} SET {}{}").format(
            sql.Identifier(table), set_sql, where_sql
        )
        if returning:
            stmt = stmt + sql.SQL(" RETURNING *")
        return self._execute(stmt, binds, fetch=returning)

    def delete(
        self,
        table: str,
        *,
        filters: Sequence[Filter],
        tenant_id: str | None = None,
    ) -> int:
        if not filters:
            raise ValueError("delete requires at least one Filter")
        where_sql, binds = _where_clause(filters)
        stmt = sql.SQL("DELETE FROM {}{}").format(sql.Identifier(table), where_sql)
        # Need rowcount, not fetched rows — bypass _execute to read cur.rowcount.
        conn = self._active_conn()
        if conn is not None:
            with conn.cursor() as cur:
                cur.execute(stmt, binds)
                return cur.rowcount or 0
        pool = self._get_pool(tenant_id)
        with pool.connection() as conn2:
            with conn2.cursor() as cur:
                cur.execute(stmt, binds)
                return cur.rowcount or 0

    def execute_raw(
        self,
        statement: str,
        params: Sequence[Any] = (),
        *,
        fetch: bool = False,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Execute raw SQL with positional parameters.

        This is the escape-hatch for operations the typed API does not
        directly support (e.g. ``INSERT ... ON CONFLICT DO UPDATE SET
        count = count + 1``).  Callers MUST use parameterised placeholders
        (``%s``) to prevent SQL injection.

        Args:
            statement: SQL string with ``%s`` placeholders.
            params:    Parameter values for placeholders.
            fetch:     True to return result rows; False for write-only.
            tenant_id: Optional tenant ID for per-tenant connection pool routing.

        Returns:
            List of result rows (empty if fetch=False or no results).
        """
        from psycopg import sql as psycopg_sql

        composed = psycopg_sql.SQL(statement)
        return self._execute(composed, list(params), fetch=fetch, tenant_id=tenant_id)

    def rpc(self, name: str, payload: dict[str, Any] | None = None) -> Any:
        # Treat as a stored function call: SELECT name(%s::jsonb) AS result.
        from psycopg.types.json import Jsonb

        stmt = sql.SQL("SELECT {}({}) AS result").format(
            sql.Identifier(name), sql.Placeholder()
        )
        rows = self._execute(stmt, [Jsonb(payload or {})], fetch=True)
        if not rows:
            return None
        return rows[0].get("result")

    def transaction(
        self,
        tenant_id: str | None = None,
    ) -> AbstractContextManager["Backend"]:
        return _PgTransaction(self, tenant_id=tenant_id)


class _PgTransaction(AbstractContextManager):
    """Real Postgres transaction. Reuses an outer transaction if held."""

    def __init__(
        self,
        backend: "PostgresBackend",
        tenant_id: str | None = None,
    ) -> None:
        self._backend = backend
        self._owns_conn = False
        self._conn: psycopg.Connection | None = None
        self._tx_cm = None
        self._reused = False
        self._tenant_id = tenant_id

    def __enter__(self) -> Backend:
        existing = self._backend._active_conn()
        if existing is not None:
            self._reused = True
            return self._backend
        pool = self._backend._get_pool(self._tenant_id)
        conn = pool.getconn()
        conn.autocommit = False
        self._conn = conn
        self._owns_conn = True
        self._backend._tls.conn = conn
        return self._backend

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._reused:
            return None
        try:
            if exc is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.autocommit = True
            self._backend._tls.conn = None
            pool = self._backend._get_pool(self._tenant_id)
            pool.putconn(self._conn)
        return None
