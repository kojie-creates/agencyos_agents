"""Tests for runtime/dashboard_api/shadow_agent_inventory.py (WQ-UNI-3209)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.dashboard_api import shadow_agent_inventory as endpoint
from src.protocols.runtime.discovery.persistence import write_diff
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(endpoint, "_runtime_state_root", lambda: tmp_path)
    app = FastAPI()
    app.include_router(endpoint.router)
    return TestClient(app)


def _diff(tenant_id: str, scan_id: str = "s1") -> ReconciliationDiff:
    return ReconciliationDiff(
        tenant_id=tenant_id,
        scan_id=scan_id,
        timestamp="2026-05-08T00:00:00+00:00",
        unregistered=(DiscoveredAgent(
            agent_id="u1", agent_name="u1", agent_type="host_process",
            discovered_at="t", source_provider="host_process",
        ),),
        drifted=(),
        clean=(),
    )


class TestGetInventory:
    def test_missing_tenant_id_returns_400(self, client):
        resp = client.get("/api/discovery/inventory")
        assert resp.status_code == 400

    def test_blank_tenant_id_returns_400(self, client):
        resp = client.get("/api/discovery/inventory?tenant_id=%20%20")
        assert resp.status_code == 400

    def test_no_scan_returns_404(self, client):
        resp = client.get("/api/discovery/inventory?tenant_id=t1")
        assert resp.status_code == 404

    def test_returns_latest_diff(self, client, tmp_path):
        write_diff("t1", _diff("t1"), root=tmp_path)
        resp = client.get("/api/discovery/inventory?tenant_id=t1")
        assert resp.status_code == 200
        body = resp.json()
        assert body["tenant_id"] == "t1"
        assert len(body["unregistered"]) == 1

    def test_invalid_tenant_id_returns_400(self, client):
        resp = client.get("/api/discovery/inventory?tenant_id=../etc")
        assert resp.status_code == 400


class TestListScans:
    def test_missing_tenant_id_returns_400(self, client):
        resp = client.get("/api/discovery/scans")
        assert resp.status_code == 400

    def test_invalid_tenant_id_returns_400(self, client):
        resp = client.get("/api/discovery/scans?tenant_id=../etc")
        assert resp.status_code == 400

    def test_empty_returns_empty_list(self, client):
        resp = client.get("/api/discovery/scans?tenant_id=t1")
        assert resp.status_code == 200
        assert resp.json() == {"scans": []}

    def test_lists_scans_newest_first(self, client, tmp_path):
        import time
        write_diff("t1", _diff("t1", "scan-1"), root=tmp_path)
        time.sleep(0.01)
        write_diff("t1", _diff("t1", "scan-2"), root=tmp_path)
        resp = client.get("/api/discovery/scans?tenant_id=t1&limit=10")
        assert resp.status_code == 200
        scans = resp.json()["scans"]
        assert len(scans) == 2
        assert scans[0]["scan_id"] == "scan-2"
        assert scans[0]["unregistered_count"] == 1

    def test_limit_query_param(self, client, tmp_path):
        for i in range(3):
            write_diff("t1", _diff("t1", f"scan-{i}"), root=tmp_path)
        resp = client.get("/api/discovery/scans?tenant_id=t1&limit=2")
        assert len(resp.json()["scans"]) == 2

    def test_skips_corrupt_diff_file(self, client, tmp_path):
        write_diff("t1", _diff("t1", "scan-1"), root=tmp_path)
        bad = tmp_path / "t1" / "discovery" / "diff_corrupt.json"
        bad.write_text("not json", encoding="utf-8")
        resp = client.get("/api/discovery/scans?tenant_id=t1")
        assert resp.status_code == 200
        ids = [s["scan_id"] for s in resp.json()["scans"]]
        assert ids == ["scan-1"]


def test_runtime_state_root_default():
    # _runtime_state_root() returns Path under cwd / runtime_state
    root = endpoint._runtime_state_root()
    assert root.name == "runtime_state"
