# tests/tools/ticketing/conftest.py
"""Integration test fixtures for the ticketing client.

Isolates test data via a per-session unique wq_id prefix; teardown
removes any tickets starting with that prefix (FK cascades clean notes,
handoffs, links).
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
import requests

# Project root on sys.path so `tools.*` imports work.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.secret_loader import get_secret  # noqa: E402


@pytest.fixture(scope="session")
def supabase_url() -> str:
    url = get_secret("SUPABASE_URL")
    if not url:
        pytest.skip("SUPABASE_URL not configured")
    return url.rstrip("/")


@pytest.fixture(scope="session")
def supabase_key() -> str:
    key = get_secret("SUPABASE_SECRET_KEY")
    if not key:
        pytest.skip("SUPABASE_SECRET_KEY not configured")
    return key


@pytest.fixture(scope="session")
def test_prefix() -> str:
    """Unique per-session prefix so concurrent runs don't collide."""
    return f"PYTEST-{uuid.uuid4().hex[:8]}-"


@pytest.fixture(autouse=True)
def _cleanup(request, supabase_url, supabase_key, test_prefix):
    """After each test, delete any tickets that start with the session prefix."""
    yield
    if not supabase_url or not supabase_key:
        return
    # Skip cleanup when using placeholder URLs (CI/dry-run)
    if "placeholder" in supabase_url or "localhost" in supabase_url:
        return
    headers = {
        "apikey": supabase_key,
        "Authorization": f"Bearer {supabase_key}",
        "Prefer": "return=minimal",
    }
    # PostgREST: delete where wq_id like prefix%  (escape % as %25 in URL).
    resp = requests.delete(
        f"{supabase_url}/rest/v1/tickets",
        headers=headers,
        params={"wq_id": f"like.{test_prefix}%"},
        timeout=30,
    )
    # 204 on success; 404 acceptable if nothing matched.
    assert resp.status_code in (204, 404), f"cleanup failed: {resp.status_code} {resp.text[:200]}"


@pytest.fixture
def wq(test_prefix) -> callable:
    """Factory producing unique wq_ids within this test."""
    counter = {"n": 0}

    def _mk(tag: str = "t") -> str:
        counter["n"] += 1
        return f"{test_prefix}{tag}-{counter['n']:03d}"

    return _mk
