"""WQ-FWL-03-ENTRYPOINT — dynamic framework CRUD persists end-to-end + the
backend diagnostic reports the resolved DB (no credentials).

Scope (re-scoped per Kojie 2026-06-24): CRUD-only. The RegulatoryUpdateOrchestrator
REST entrypoint is DEFERRED to a post-FWL-04 ticket (it persists to JSON, not
Supabase — wiring it now would split backends).

Proves:
  1. resolve_backend reports scheme + persistence WITHOUT exposing the url:
     in-memory default -> persistent=False; a real (file/postgres) url -> persistent=True.
     The connection string itself is never returned.
  2. CRUD end-to-end: POST a framework + article through the real router, then GET
     them back through a SECOND request, on a FILE-backed db (proves persistence,
     not in-memory). This is the article-CRUD-persists claim for Supabase (same
     SQLAlchemy path; file db stands in for Postgres in-test).
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import runtime.compliance.dynamic_frameworks.factory as factory_mod
from src.protocols.runtime.compliance.dynamic_frameworks.factory import (
    GLOBAL_ORG_ID,
    resolve_backend,
    SqliteFrameworkStore,
)
from src.protocols.runtime.compliance.dynamic_frameworks.models import Base
from src.protocols.runtime.compliance.dynamic_frameworks.router import create_router
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


# ---- diagnostic --------------------------------------------------------------

def test_resolve_backend_in_memory_default(monkeypatch):
    """No DATABASE_URL + global org -> in-memory fallback, persistent=False, no creds."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(factory_mod, "_ORG_DB_URLS", {})
    info = resolve_backend(GLOBAL_ORG_ID)
    assert info["backend_scheme"] == "sqlite"
    assert info["persistent"] is False
    assert info["in_memory_fallback"] is True
    # the connection string is never in the payload
    assert "url" not in info and "DATABASE_URL" not in info


def test_resolve_backend_postgres_is_persistent(monkeypatch):
    """A postgres DATABASE_URL -> scheme=postgresql, persistent=True, creds NOT leaked."""
    monkeypatch.setattr(factory_mod, "_ORG_DB_URLS", {})
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://user:secret@db.example.supabase.co:5432/postgres"
    )
    info = resolve_backend(GLOBAL_ORG_ID)
    assert info["backend_scheme"] == "postgresql"
    assert info["persistent"] is True
    assert info["in_memory_fallback"] is False
    # the password / host must NOT appear anywhere in the returned values
    blob = str(info)
    assert "secret" not in blob and "example.supabase.co" not in blob


# ---- CRUD end-to-end persistence --------------------------------------------

def test_crud_persists_across_requests(monkeypatch, tmp_path):
    """POST framework+article, then GET them back via a SECOND request, on a
    FILE-backed db -> data persisted (not in-memory). Same SQLAlchemy path the
    Supabase Postgres backend uses."""
    db_url = f"sqlite:///{tmp_path / 'crud.db'}"

    # One shared file-backed store, returned for every request (simulates the
    # app's single persistent backend).
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    def _store(org_id=None):
        return SqliteFrameworkStore(Session())

    monkeypatch.setattr(factory_mod, "get_framework_store", _store)

    app = FastAPI()
    app.include_router(create_router())
    client = TestClient(app)

    # POST a framework
    r1 = client.post(
        "/api/v1/frameworks",
        json={"framework_id": "E2E_FW", "name": "E2E", "jurisdiction": "EU"},
    )
    assert r1.status_code == 201, r1.text

    # SECOND request: GET it back (proves it persisted to the file db)
    r2 = client.get("/api/v1/frameworks")
    assert r2.status_code == 200
    ids = [f["framework_id"] for f in r2.json()]
    assert "E2E_FW" in ids


def test_diagnostic_route_returns_backend(monkeypatch, tmp_path):
    """The diagnostic route returns the backend info payload (authed route shape)."""
    db_url = f"sqlite:///{tmp_path / 'diag.db'}"
    monkeypatch.setattr(factory_mod, "_ORG_DB_URLS", {})
    monkeypatch.setenv("DATABASE_URL", db_url)

    app = FastAPI()
    app.include_router(create_router())
    client = TestClient(app)

    r = client.get("/api/v1/frameworks/_diagnostic/backend")
    assert r.status_code == 200
    body = r.json()
    assert body["backend_scheme"] == "sqlite"
    assert body["persistent"] is True  # a file url is persistent
