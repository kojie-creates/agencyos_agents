"""WQ-FWL-02-PERSIST-WIRE — the dynamic framework store persists to DATABASE_URL
and Phase-1 routing is GLOBAL.

Proves:
  1. Persistence round-trip on a REAL file-backed DB (NOT in-memory): a framework
     + article written through one store/session are READ BACK through a SECOND
     session opened against the SAME db url — i.e. the data survives a new
     connection. (In-memory would lose it; the whole point of this sub-ticket.)
  2. GLOBAL_ORG_ID == "global" and the router's store-resolution path uses it,
     ignoring any request-supplied org id.
  3. create_all against an already-provisioned DB is a no-op (idempotent), so the
     factory's create_all does not fight the Supabase migration.
"""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.protocols.runtime.compliance.dynamic_frameworks.factory import GLOBAL_ORG_ID
from src.protocols.runtime.compliance.dynamic_frameworks.models import Base
from src.protocols.runtime.compliance.dynamic_frameworks.sqlite_store import SqliteFrameworkStore


def _session_for(url: str):
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_persistence_survives_new_connection(tmp_path):
    """Write via one session; read back via a SECOND session on the same file db."""
    db_url = f"sqlite:///{tmp_path / 'fw.db'}"

    # First connection: write a framework + article.
    store1 = SqliteFrameworkStore(_session_for(db_url))
    store1.create_framework(
        GLOBAL_ORG_ID, "TEST_FW", "Test Framework", "EU", version="1.0"
    )
    store1.create_article(
        GLOBAL_ORG_ID, "TEST_FW", "Art1", "Test Article", severity="high"
    )

    # Second connection (fresh session/engine on the SAME file): must read it back.
    store2 = SqliteFrameworkStore(_session_for(db_url))
    fw = store2.get_framework(GLOBAL_ORG_ID, "TEST_FW")
    assert fw is not None
    assert fw.framework_id == "TEST_FW"

    articles = store2.get_articles(GLOBAL_ORG_ID, "TEST_FW")
    assert len(articles) == 1
    assert articles[0].article_ref == "Art1"
    # Data persisted across the connection boundary — NOT in-memory.


def test_global_org_constant_is_global():
    """Phase-1 constant is exactly 'global'."""
    assert GLOBAL_ORG_ID == "global"


def test_router_route_resolves_store_through_global_org(monkeypatch, tmp_path):
    """Drive a REAL route through the router and assert its _get_store closure
    fetched the store for GLOBAL_ORG_ID, even when the request sends a DIFFERENT
    X-Org-Id header. This exercises the actual router wiring (not a restatement)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import runtime.compliance.dynamic_frameworks.factory as factory_mod
    from src.protocols.runtime.compliance.dynamic_frameworks.router import create_router

    captured = {}
    # back the spy with a real file-backed store so the route returns cleanly
    backing = SqliteFrameworkStore(_session_for(f"sqlite:///{tmp_path / 'r.db'}"))

    def _spy(org_id=None):
        captured["org_id"] = org_id
        return backing

    monkeypatch.setattr(factory_mod, "get_framework_store", _spy)

    app = FastAPI()
    app.include_router(create_router())
    client = TestClient(app)

    # Send a request with a NON-global X-Org-Id; the closure must still resolve "global".
    resp = client.get("/api/v1/frameworks", headers={"X-Org-Id": "some-other-org"})

    assert resp.status_code == 200
    assert captured["org_id"] == "global"  # request org ignored; global enforced


def test_create_all_idempotent_on_existing_db(tmp_path):
    """Running create_all twice against the same db does not error (so the
    factory's create_all is safe against the already-migrated Supabase tables)."""
    db_url = f"sqlite:///{tmp_path / 'idem.db'}"
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    # second run — must be a no-op, no exception
    Base.metadata.create_all(engine)
    # store still usable
    store = SqliteFrameworkStore(sessionmaker(bind=engine)())
    store.create_framework(GLOBAL_ORG_ID, "IDEM_FW", "Idem", "US")
    assert store.get_framework(GLOBAL_ORG_ID, "IDEM_FW") is not None
