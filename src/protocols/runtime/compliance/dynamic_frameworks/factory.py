"""Factory: select FrameworkStore implementation based on DATABASE_URL.

Caches engines and sessionmakers per URL so repeated calls (e.g., one per
HTTP request) share connection pools instead of exhausting DB connections.
"""
from os import environ

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.protocols.runtime.compliance.dynamic_frameworks.interfaces import FrameworkStore
from src.protocols.runtime.compliance.dynamic_frameworks.sqlite_store import SqliteFrameworkStore
from src.protocols.runtime.compliance.dynamic_frameworks.models import Base


# WQ-FWL-02-PERSIST-WIRE: Phase 1 is GLOBAL — there is ONE framework set shared
# across all callers. The router routes every store lookup through this constant
# instead of the request-supplied X-Org-Id. The org_id PARAMETER stays on the
# store API for forward-compat (per-org DB routing), but Phase 1 always passes
# "global".
GLOBAL_ORG_ID = "global"


_ORG_DB_URLS: dict[str, str] = {}
_ENGINE_CACHE: dict[str, Engine] = {}
_SESSIONMAKER_CACHE: dict[str, sessionmaker] = {}


def register_org_db(org_id: str, database_url: str) -> None:
    """Register an org's database URL. Called at startup from config."""
    _ORG_DB_URLS[org_id] = database_url


def _get_engine(url: str) -> Engine:
    if url not in _ENGINE_CACHE:
        _ENGINE_CACHE[url] = create_engine(url)
        Base.metadata.create_all(_ENGINE_CACHE[url])
    return _ENGINE_CACHE[url]


def _get_sessionmaker(url: str) -> sessionmaker[Session]:
    if url not in _SESSIONMAKER_CACHE:
        _SESSIONMAKER_CACHE[url] = sessionmaker(bind=_get_engine(url))
    return _SESSIONMAKER_CACHE[url]


def get_framework_store(org_id: str | None = None) -> FrameworkStore:
    """Return FrameworkStore for given org.

    Each org may route to a different database backend:
    - Māori health org → NZ-sovereign PostgreSQL
    - EU customer → Supabase Cloud (eu-central-1)
    - US customer → Supabase Cloud (us-east-1)

    If no org_id, falls back to single DATABASE_URL env var (dev/test).
    """
    Session = _get_sessionmaker(_resolve_url(org_id))
    return SqliteFrameworkStore(Session())


def _resolve_url(org_id: str | None) -> str:
    """The DB url the store would use for org_id (per-org override or DATABASE_URL)."""
    if org_id and org_id in _ORG_DB_URLS:
        return _ORG_DB_URLS[org_id]
    return environ.get("DATABASE_URL", "sqlite:///:memory:")


def resolve_backend(org_id: str | None = None) -> dict[str, object]:
    """Report the resolved DB backend for org_id WITHOUT exposing credentials.

    Returns the url SCHEME (e.g. "postgresql", "sqlite") and whether the backend
    is persistent (anything other than the in-memory sqlite default). Used by the
    diagnostic endpoint so an operator can confirm the app is on Supabase Postgres
    rather than the ephemeral in-memory fallback — without ever returning the
    connection string / credentials.
    """
    url = _resolve_url(org_id)
    scheme = url.split(":", 1)[0] if ":" in url else "unknown"
    is_in_memory = url.strip() in ("sqlite:///:memory:", "sqlite://")
    return {
        "backend_scheme": scheme,
        "persistent": not is_in_memory,
        "in_memory_fallback": is_in_memory,
    }
