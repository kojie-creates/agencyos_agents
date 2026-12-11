"""Protocol/factory shape tests (originally WQ-UNI-3139, updated for 3140).

Asserts the Backend Protocol surface, dataclass shapes, FilterOp literal,
factory dispatch, and singleton caching. Driver bodies are implemented in
WQ-UNI-3140; live-driver behaviour is covered in
``test_supabase_rest_driver.py`` and ``test_postgres_driver.py``.
"""
from __future__ import annotations

import inspect
from typing import get_args

import pytest

from src.protocols.runtime.persistence import Backend, Filter, FilterOp, Order, get_backend
from src.protocols.runtime.persistence import factory as _factory
from src.protocols.runtime.persistence.drivers.postgres import PostgresBackend
from src.protocols.runtime.persistence.drivers.supabase_rest import SupabaseRESTBackend


PROTOCOL_METHODS = (
    "select",
    "insert",
    "upsert",
    "update",
    "delete",
    "rpc",
    "transaction",
    "execute_raw",
)


@pytest.fixture(autouse=True)
def _reset_backend_singletons():
    _factory._reset_for_tests()
    yield
    _factory._reset_for_tests()


# --- Protocol shape -----------------------------------------------------

def test_backend_has_eight_protocol_methods():
    for name in PROTOCOL_METHODS:
        assert hasattr(Backend, name), f"Backend missing method: {name}"
    user_methods = [
        n for n in vars(Backend) if not n.startswith("_") and callable(vars(Backend)[n])
    ]
    assert sorted(user_methods) == sorted(PROTOCOL_METHODS)


def test_filter_dataclass_shape():
    f = Filter(column="organisation", op="eq", value="ACME")
    assert f.column == "organisation"
    assert f.op == "eq"
    assert f.value == "ACME"
    with pytest.raises(Exception):
        f.column = "x"  # type: ignore[misc]


def test_filter_op_literal_set():
    expected = {"eq", "neq", "in", "gt", "gte", "lt", "lte", "like", "is"}
    assert set(get_args(FilterOp)) == expected


def test_order_dataclass_defaults():
    o = Order(column="created_at")
    assert o.column == "created_at"
    assert o.descending is False
    o2 = Order(column="created_at", descending=True)
    assert o2.descending is True


# --- Factory dispatch ---------------------------------------------------

def test_get_backend_signature():
    sig = inspect.signature(get_backend)
    assert list(sig.parameters) == ["driver"]


def test_get_backend_unknown_driver_raises_value_error():
    with pytest.raises(ValueError, match="unknown PERSISTENCE_DRIVER"):
        get_backend("not_a_real_driver")


def test_driver_classes_resolve_via_factory(monkeypatch):
    """Factory must resolve real driver classes (not stubs)."""
    fake = object()

    class _Fake:
        @classmethod
        def from_env(cls):
            return fake

    import runtime.persistence.drivers.supabase_rest as sr_mod
    import runtime.persistence.drivers.postgres as pg_mod

    monkeypatch.setattr(sr_mod, "SupabaseRESTBackend", _Fake)
    monkeypatch.setattr(pg_mod, "PostgresBackend", _Fake)

    assert get_backend("supabase_rest") is fake
    _factory._reset_for_tests()
    assert get_backend("postgres") is fake


def test_get_backend_env_resolution(monkeypatch):
    fake = object()

    class _Fake:
        @classmethod
        def from_env(cls):
            return fake

    import runtime.persistence.drivers.postgres as pg_mod

    monkeypatch.setattr(pg_mod, "PostgresBackend", _Fake)
    monkeypatch.setenv("PERSISTENCE_DRIVER", "postgres")
    assert get_backend() is fake


# --- Singleton caching --------------------------------------------------

def test_factory_caches_after_successful_construction():
    sentinel = object()
    _factory._BACKENDS["sentinel_driver"] = sentinel  # type: ignore[assignment]
    assert get_backend("sentinel_driver") is sentinel


def test_get_backend_caches_successful_construction(monkeypatch):
    fake = object()

    class _FakeDriver:
        @classmethod
        def from_env(cls):
            return fake

    import runtime.persistence.drivers.supabase_rest as sr_mod

    monkeypatch.setattr(sr_mod, "SupabaseRESTBackend", _FakeDriver)
    first = get_backend("supabase_rest")
    second = get_backend("supabase_rest")
    assert first is fake
    assert second is fake


def test_reset_for_tests_clears_cache():
    _factory._BACKENDS["x"] = object()  # type: ignore[assignment]
    _factory._reset_for_tests()
    assert _factory._BACKENDS == {}


# --- from_env env-canonicalization (no creds path) ----------------------

def test_supabase_rest_from_env_requires_credentials(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    import runtime.persistence.drivers.supabase_rest as sr_mod

    monkeypatch.setattr(sr_mod, "get_secret", None, raising=False)
    # Re-import path: patch the lookup helper used inside from_env by
    # substituting the secrets module entirely.
    import sys
    import types as _types

    fake_secrets = _types.ModuleType("tools.secret_loader")
    fake_secrets.get_secret = lambda name: None  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tools.secret_loader", fake_secrets)
    with pytest.raises(RuntimeError, match="SUPABASE_URL"):
        SupabaseRESTBackend.from_env()


def test_postgres_from_env_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    import sys
    import types as _types

    fake_secrets = _types.ModuleType("tools.secret_loader")
    fake_secrets.get_secret = lambda name: None  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tools.secret_loader", fake_secrets)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        PostgresBackend.from_env()
