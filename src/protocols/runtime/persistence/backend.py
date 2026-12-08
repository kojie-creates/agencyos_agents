"""Persistence Backend Protocol (WQ-UNI-3139).

Storage substrate abstraction. Maps cleanly onto PostgREST and plain Postgres.
Driver implementations land in WQ-UNI-3140; caller migrations in 3141/3142.
"""
from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Literal, Protocol, Sequence

FilterOp = Literal["eq", "neq", "in", "gt", "gte", "lt", "lte", "like", "is"]


@dataclass(frozen=True)
class Filter:
    """Single ``WHERE``-style predicate.

    ``value`` is a scalar for most ops, a list for ``in``, a pattern (with
    ``%`` wildcards) for ``like``, and ``None``/``True``/``False`` for ``is``
    (mirrors PostgREST ``is.null``).
    """

    column: str
    op: FilterOp
    value: Any


@dataclass(frozen=True)
class Order:
    """Ordering clause."""

    column: str
    descending: bool = False


class Backend(Protocol):
    """Storage substrate. Maps cleanly to PostgREST and to plain Postgres."""

    def select(
        self,
        table: str,
        *,
        filters: Sequence[Filter] = (),
        columns: Sequence[str] | None = None,
        order: Sequence[Order] = (),
        limit: int | None = None,
    ) -> list[dict[str, Any]]: ...

    def insert(
        self,
        table: str,
        rows: Sequence[dict[str, Any]],
        *,
        returning: bool = False,
    ) -> list[dict[str, Any]]: ...

    def upsert(
        self,
        table: str,
        rows: Sequence[dict[str, Any]],
        *,
        on_conflict: Sequence[str],
        returning: bool = False,
    ) -> list[dict[str, Any]]: ...

    def update(
        self,
        table: str,
        values: dict[str, Any],
        *,
        filters: Sequence[Filter],
        returning: bool = False,
    ) -> list[dict[str, Any]]: ...

    def delete(
        self,
        table: str,
        *,
        filters: Sequence[Filter],
    ) -> int: ...

    def rpc(self, name: str, payload: dict[str, Any] | None = None) -> Any: ...

    def execute_raw(
        self,
        statement: str,
        params: Sequence[Any] = (),
        *,
        fetch: bool = False,
    ) -> list[dict[str, Any]]: ...

    def transaction(self) -> AbstractContextManager["Backend"]: ...
