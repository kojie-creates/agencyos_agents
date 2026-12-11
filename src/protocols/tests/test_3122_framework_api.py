"""Tests for WQ-UNI-3122: Dynamic Frameworks REST API."""
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.compliance.dynamic_frameworks.router import create_router


@pytest.fixture
def client(tmp_path):
    """Each test gets its own file-based SQLite DB so the factory's
    create-a-new-store-per-call pattern still resolves to the same DB."""
    db_path = tmp_path / "test.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
    app = FastAPI()
    app.include_router(create_router())
    yield TestClient(app)
    os.environ.pop("DATABASE_URL", None)


class TestFrameworkAPI:
    """CRUD endpoint tests for dynamic frameworks."""

    def test_create_framework(self, client):
        resp = client.post("/api/v1/frameworks", json={
            "framework_id": "TEST_API", "name": "API Test", "jurisdiction": "XX",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["framework_id"] == "TEST_API"
        assert data["name"] == "API Test"
        assert data["jurisdiction"] == "XX"

    def test_list_frameworks(self, client):
        client.post("/api/v1/frameworks", json={
            "framework_id": "L1", "name": "List1", "jurisdiction": "EU",
        })
        client.post("/api/v1/frameworks", json={
            "framework_id": "L2", "name": "List2", "jurisdiction": "BR",
        })
        resp = client.get("/api/v1/frameworks")
        assert resp.status_code == 200
        ids = [f["framework_id"] for f in resp.json()]
        assert "L1" in ids
        assert "L2" in ids

    def test_get_framework_not_found(self, client):
        resp = client.get("/api/v1/frameworks/NONEXISTENT")
        assert resp.status_code == 404

    def test_list_articles(self, client):
        client.post("/api/v1/frameworks", json={
            "framework_id": "ART_API", "name": "Art", "jurisdiction": "XX",
        })
        from src.protocols.runtime.compliance.dynamic_frameworks.factory import get_framework_store
        store = get_framework_store()
        store.create_article("default", "ART_API", "A1", "First", sort_order=10)
        store.create_article("default", "ART_API", "A2", "Second", sort_order=20)

        resp = client.get("/api/v1/frameworks/ART_API/articles")
        assert resp.status_code == 200
        articles = resp.json()
        assert len(articles) == 2
        refs = [a["article_ref"] for a in articles]
        assert "A1" in refs
        assert "A2" in refs

    def test_update_article_creates_version(self, client):
        client.post("/api/v1/frameworks", json={
            "framework_id": "VER_API", "name": "Ver", "jurisdiction": "XX",
        })
        from src.protocols.runtime.compliance.dynamic_frameworks.factory import get_framework_store
        store = get_framework_store()
        store.create_article("default", "VER_API", "A1", "Original", body="v1")

        resp = client.put("/api/v1/frameworks/VER_API/articles/A1", json={
            "title": "Updated", "body": "v2 content", "change_summary": "Edited",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["version"] == 2

        # Check versions
        vr = client.get("/api/v1/frameworks/VER_API/articles/A1/versions")
        assert vr.status_code == 200
        assert len(vr.json()) == 2
