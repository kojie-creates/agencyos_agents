"""Supabase PostgREST backend driver (WQ-UNI-3140).

Wraps the existing in-house ``requests``-over-PostgREST convention used by
``runtime/evf/intake/supabase_persistence.py`` and ``tools/ticketing/client.py``
behind the :class:`runtime.persistence.backend.Backend` Protocol.

Filter mapping (architect design WQ-UNI-3139 §1 Q4):

    ("col", "eq", v)      -> ?col=eq.<v>
    ("col", "neq", v)     -> ?col=neq.<v>
    ("col", "gt|gte|lt|lte", v) -> ?col=op.<v>
    ("col", "in", [..])   -> ?col=in.(a,b,c)
    ("col", "like", "%x%")-> ?col=like.%x%
    ("col", "is", None|True|False) -> ?col=is.null|true|false

``Filter.column`` may include a PostgREST jsonb path (``metadata->>system_id``)
per design §3.1 option A — passed through verbatim.

Transactions: REST has no transaction surface. ``transaction()`` returns a
no-op context manager that yields ``self`` (documented limitation).
"""
from __future__ import annotations

import logging
import os
from contextlib import AbstractContextManager
from typing import Any, Sequence

import requests

from ..backend import Backend, Filter, Order

logger = logging.getLogger(__name__)


def _format_filter_value(op: str, value: Any) -> str:
    """Serialize a Python ``value`` as a PostgREST RHS for the given op."""
    if op == "in":
        if not isinstance(value, (list, tuple, set)):
            raise ValueError("in filter requires a list/tuple/set value")
        # PostgREST: in.(a,b,c). Quote strings that contain commas/parens.
        parts: list[str] = []
        for v in value:
            s = "null" if v is None else str(v)
            if any(ch in s for ch in (",", "(", ")", '"')):
                s = '"' + s.replace('"', '\\"') + '"'
            parts.append(s)
        return f"in.({','.join(parts)})"
    if op == "is":
        if value is None:
            rhs = "null"
        elif value is True:
            rhs = "true"
        elif value is False:
            rhs = "false"
        else:
            rhs = str(value)
        return f"is.{rhs}"
    if value is None:
        return f"{op}.null"
    return f"{op}.{value}"


def _filters_to_params(filters: Sequence[Filter]) -> list[tuple[str, str]]:
    """Convert Filter sequence to a list of ``(column, rhs)`` query params.

    A list of tuples (not a dict) so duplicate columns (rare but legal in
    PostgREST AND-chains) are preserved.
    """
    out: list[tuple[str, str]] = []
    for f in filters:
        out.append((f.column, _format_filter_value(f.op, f.value)))
    return out


class SupabaseRESTBackend:
    """PostgREST-over-``requests`` :class:`Backend` implementation."""

    def __init__(self, url: str, service_key: str) -> None:
        self._url = url.rstrip("/")
        self._key = service_key
        self._session = requests.Session()

    @classmethod
    def from_env(cls) -> "SupabaseRESTBackend":
        """Build from ``SUPABASE_URL`` + ``SUPABASE_SECRET_KEY`` env.

        Per WQ-UNI-3137 env-canonicalization decision and the convention
        already in use by ``tools/ticketing/client.py``.
        """
        try:
            from tools.secret_loader import get_secret  # type: ignore
        except Exception:  # pragma: no cover - defensive
            get_secret = None  # type: ignore[assignment]

        def _resolve(name: str) -> str | None:
            v = os.environ.get(name)
            if v:
                return v
            if get_secret is not None:
                return get_secret(name)
            return None

        url = _resolve("SUPABASE_URL")
        key = _resolve("SUPABASE_SECRET_KEY")
        if not url or not key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SECRET_KEY must be configured "
                "for SupabaseRESTBackend"
            )
        return cls(url, key)

    # -- internals --------------------------------------------------------

    def _headers(self, *, prefer: str | None = None) -> dict[str, str]:
        h = {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
        }
        if prefer:
            h["Prefer"] = prefer
        return h

    def _endpoint(self, table: str) -> str:
        return f"{self._url}/rest/v1/{table}"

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
        params: list[tuple[str, str]] = list(_filters_to_params(filters))
        if columns:
            params.append(("select", ",".join(columns)))
        if order:
            params.append(
                (
                    "order",
                    ",".join(
                        f"{o.column}.desc" if o.descending else f"{o.column}.asc"
                        for o in order
                    ),
                )
            )
        if limit is not None:
            params.append(("limit", str(limit)))
        resp = self._session.get(
            self._endpoint(table), headers=self._headers(), params=params
        )
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def insert(
        self,
        table: str,
        rows: Sequence[dict[str, Any]],
        *,
        returning: bool = False,
    ) -> list[dict[str, Any]]:
        prefer = "return=representation" if returning else "return=minimal"
        resp = self._session.post(
            self._endpoint(table),
            headers=self._headers(prefer=prefer),
            json=list(rows),
        )
        resp.raise_for_status()
        if not returning:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def upsert(
        self,
        table: str,
        rows: Sequence[dict[str, Any]],
        *,
        on_conflict: Sequence[str],
        returning: bool = False,
    ) -> list[dict[str, Any]]:
        prefer_parts = ["resolution=merge-duplicates"]
        prefer_parts.append(
            "return=representation" if returning else "return=minimal"
        )
        params: list[tuple[str, str]] = []
        if on_conflict:
            params.append(("on_conflict", ",".join(on_conflict)))
        resp = self._session.post(
            self._endpoint(table),
            headers=self._headers(prefer=",".join(prefer_parts)),
            params=params,
            json=list(rows),
        )
        resp.raise_for_status()
        if not returning:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def update(
        self,
        table: str,
        values: dict[str, Any],
        *,
        filters: Sequence[Filter],
        returning: bool = False,
    ) -> list[dict[str, Any]]:
        if not filters:
            raise ValueError("update requires at least one Filter (PostgREST safety)")
        prefer = "return=representation" if returning else "return=minimal"
        params = _filters_to_params(filters)
        resp = self._session.patch(
            self._endpoint(table),
            headers=self._headers(prefer=prefer),
            params=params,
            json=values,
        )
        resp.raise_for_status()
        if not returning:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def delete(
        self,
        table: str,
        *,
        filters: Sequence[Filter],
    ) -> int:
        if not filters:
            raise ValueError("delete requires at least one Filter (PostgREST safety)")
        params = _filters_to_params(filters)
        # Ask for representation so we can count affected rows.
        resp = self._session.delete(
            self._endpoint(table),
            headers=self._headers(prefer="return=representation"),
            params=params,
        )
        resp.raise_for_status()
        try:
            data = resp.json()
        except ValueError:
            return 0
        if isinstance(data, list):
            return len(data)
        return 1 if data else 0

    def rpc(self, name: str, payload: dict[str, Any] | None = None) -> Any:
        resp = self._session.post(
            f"{self._url}/rest/v1/rpc/{name}",
            headers=self._headers(),
            json=payload or {},
        )
        resp.raise_for_status()
        if resp.status_code == 204 or not resp.content:
            return None
        try:
            return resp.json()
        except ValueError:
            return resp.text

    def transaction(self) -> AbstractContextManager["Backend"]:
        """No-op context manager.

        PostgREST does not expose multi-statement transactions over HTTP.
        Code that requires atomicity must run on the :class:`PostgresBackend`
        driver. Documented limitation per architect design §1 Q5.
        """
        return _NoopTransaction(self)


class _NoopTransaction(AbstractContextManager):
    """Trivial context manager that yields the backend unchanged."""

    def __init__(self, backend: Backend) -> None:
        self._backend = backend

    def __enter__(self) -> Backend:
        return self._backend

    def __exit__(self, exc_type, exc, tb) -> None:
        return None
