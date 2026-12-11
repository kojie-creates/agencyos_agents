"""WQ-UNI-3565 — /api/discovery/store/{inventory,latest} route tests.

Daemon-persisted discovery store read endpoints (REQ-3565-001..005).
Reuses the _FakeHandler pattern from test_3147_discovery_routes.py.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds
from src.protocols.runtime.discovery.persistence import write_diff, write_inventory
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


class _FakeHeaders(dict):
    def get(self, name, default=None):
        for k, v in self.items():
            if k.lower() == name.lower():
                return v
        return default


class _FakeHandler:
    """Stand-in for BaseHTTPRequestHandler exercising daemon-store routes."""

    def __init__(self, path: str = "/", session=object()):
        self.path = path
        self.headers = _FakeHeaders()
        self.rfile = io.BytesIO(b"")
        self.wfile = io.BytesIO()
        self._sent_status: Optional[int] = None
        self._session = session
        self._json_payload: Optional[dict] = None
        self._error_payload: Optional[tuple] = None

    def send_response(self, status: int) -> None:
        self._sent_status = status

    def send_header(self, k: str, v: str) -> None:
        pass

    def end_headers(self) -> None:
        pass

    def _cors(self) -> None:
        pass

    def _authenticate_session(self):
        return self._session

    def _serve_error(self, status: int, payload: dict) -> None:
        self._sent_status = status
        self._error_payload = (status, payload)

    def _serve_json(self, payload: dict) -> None:
        self._sent_status = 200
        self._json_payload = payload


_FakeHandler._validate_store_tenant = ds.Handler._validate_store_tenant  # type: ignore[attr-defined]
_FakeHandler._handle_discovery_store_inventory = ds.Handler._handle_discovery_store_inventory  # type: ignore[attr-defined]
_FakeHandler._handle_discovery_store_latest = ds.Handler._handle_discovery_store_latest  # type: ignore[attr-defined]
_FakeHandler.do_GET = ds.Handler.do_GET  # type: ignore[attr-defined]


def _agent(agent_id: str, name: str = "Agent") -> DiscoveredAgent:
    return DiscoveredAgent(
        agent_id=agent_id,
        agent_name=name,
        agent_type="llm",
        discovered_at="2026-07-02T00:00:00Z",
        source_provider="host_process",
    )


def _diff(tenant_id: str, agents: tuple[DiscoveredAgent, ...] = ()) -> ReconciliationDiff:
    return ReconciliationDiff(
        tenant_id=tenant_id,
        scan_id="scan-1",
        timestamp="2026-07-02T00:00:00Z",
        unregistered=agents,
        drifted=(),
        clean=(),
    )


@pytest.fixture()
def store_root(tmp_path, monkeypatch):
    """Point the handlers' daemon-store root at a temp dir."""
    monkeypatch.setattr(ds, "_DISCOVERY_STORE_ROOT", tmp_path)
    return tmp_path


def _get_inventory(tenant: Optional[str], session=object()):
    query = f"?tenant={tenant}" if tenant is not None else ""
    h = _FakeHandler(session=session)
    h._handle_discovery_store_inventory(
        urlparse(f"/api/discovery/store/inventory{query}")
    )
    return h


def _get_latest(tenant: Optional[str], session=object()):
    query = f"?tenant={tenant}" if tenant is not None else ""
    h = _FakeHandler(session=session)
    h._handle_discovery_store_latest(
        urlparse(f"/api/discovery/store/latest{query}")
    )
    return h


# ── REQ-3565-001 — inventory served from the daemon store ─────────────


def test_inventory_returns_seeded_records(store_root):
    agents = [_agent("a-1", "One"), _agent("a-2", "Two")]
    write_inventory("tenant-a", agents, root=store_root)
    h = _get_inventory("tenant-a")
    assert h._sent_status == 200
    assert h._json_payload["tenant_id"] == "tenant-a"
    assert h._json_payload["provenance"] == "daemon_scan"
    assert h._json_payload["count"] == 2
    assert [r["agent_id"] for r in h._json_payload["agents"]] == ["a-1", "a-2"]
    for record in h._json_payload["agents"]:
        assert record["source"] == "host_process"


def test_inventory_empty_store_returns_200_empty_list(store_root):
    h = _get_inventory("tenant-empty")
    assert h._sent_status == 200
    assert h._json_payload == {
        "tenant_id": "tenant-empty",
        "provenance": "daemon_scan",
        "agents": [],
        "count": 0,
    }


# ── REQ-3565-002 — latest diff served, 404 when absent ────────────────


def test_latest_returns_seeded_diff(store_root):
    write_diff("tenant-a", _diff("tenant-a", (_agent("a-1"),)), root=store_root)
    h = _get_latest("tenant-a")
    assert h._sent_status == 200
    assert h._json_payload["tenant_id"] == "tenant-a"
    assert h._json_payload["provenance"] == "daemon_scan"
    diff = h._json_payload["diff"]
    assert diff["scan_id"] == "scan-1"
    assert [a["agent_id"] for a in diff["unregistered"]] == ["a-1"]
    assert diff["drifted"] == []
    assert diff["clean"] == []


def test_latest_missing_returns_404_not_found(store_root):
    h = _get_latest("tenant-a")
    assert h._sent_status == 404
    status, payload = h._error_payload
    assert status == 404
    assert payload["code"] == "ERR_NOT_FOUND_RESOURCE"
    assert "daemon discovery diff" in payload["message"]


# ── REQ-3565-003 — auth + tenant validation ───────────────────────────


def test_inventory_unauthenticated_returns_401(store_root):
    h = _get_inventory("tenant-a", session=None)
    assert h._sent_status == 401
    assert h._json_payload is None


def test_latest_unauthenticated_returns_401(store_root):
    h = _get_latest("tenant-a", session=None)
    assert h._sent_status == 401
    assert h._json_payload is None


def test_inventory_missing_tenant_returns_400(store_root):
    h = _get_inventory(None)
    assert h._sent_status == 400
    assert h._error_payload[1]["message"] == "tenant is required"


def test_latest_missing_tenant_returns_400(store_root):
    h = _get_latest(None)
    assert h._sent_status == 400
    assert h._error_payload[1]["message"] == "tenant is required"


def test_inventory_traversal_tenant_returns_400(store_root):
    h = _get_inventory("../x")
    assert h._sent_status == 400
    assert "illegal characters" in h._error_payload[1]["message"]


def test_latest_traversal_tenant_returns_400(store_root):
    h = _get_latest("../x")
    assert h._sent_status == 400
    assert "illegal characters" in h._error_payload[1]["message"]


def test_latest_persisted_tenant_mismatch_returns_400(store_root):
    # Simulate a corrupted store: latest.json written under tenant-a's dir
    # but carrying tenant-b's id (persistence.py re-checks on read).
    diff_dir = store_root / "tenant-a" / "discovery"
    diff_dir.mkdir(parents=True)
    (diff_dir / "latest.json").write_text(
        '{"tenant_id": "tenant-b", "scan_id": "s", "timestamp": "t",'
        ' "unregistered": [], "drifted": [], "clean": []}',
        encoding="utf-8",
    )
    h = _get_latest("tenant-a")
    assert h._sent_status == 400
    assert "does not match" in h._error_payload[1]["message"]


# ── REQ-3565-004 — DEMO_MODE agnosticism ──────────────────────────────


def test_endpoints_ignore_demo_mode_and_stamp_no_data_provenance(
    store_root, monkeypatch
):
    monkeypatch.setattr(ds, "DEMO_MODE", True)
    write_inventory("tenant-a", [_agent("a-1")], root=store_root)
    write_diff("tenant-a", _diff("tenant-a", (_agent("a-1"),)), root=store_root)

    h = _get_inventory("tenant-a")
    assert h._sent_status == 200
    assert h._json_payload["count"] == 1
    for record in h._json_payload["agents"]:
        assert "data_provenance" not in record

    h = _get_latest("tenant-a")
    assert h._sent_status == 200
    for partition in ("unregistered", "drifted", "clean"):
        for record in h._json_payload["diff"][partition]:
            assert "data_provenance" not in record


# ── REQ-3565-005 — tenant isolation ───────────────────────────────────


def test_tenant_isolation_b_never_sees_a(store_root):
    write_inventory("tenant-a", [_agent("a-1", "A")], root=store_root)
    write_inventory("tenant-b", [_agent("b-1", "B")], root=store_root)
    h = _get_inventory("tenant-b")
    assert h._sent_status == 200
    assert [r["agent_id"] for r in h._json_payload["agents"]] == ["b-1"]


# ── Routing table dispatch (do_GET arms) ──────────────────────────────


def test_do_get_routes_store_inventory(store_root):
    h = _FakeHandler(path="/api/discovery/store/inventory?tenant=tenant-a")
    h.do_GET()
    assert h._sent_status == 200
    assert h._json_payload["provenance"] == "daemon_scan"
    assert h._json_payload["agents"] == []


def test_do_get_routes_store_latest(store_root):
    h = _FakeHandler(path="/api/discovery/store/latest?tenant=tenant-a")
    h.do_GET()
    assert h._sent_status == 404
