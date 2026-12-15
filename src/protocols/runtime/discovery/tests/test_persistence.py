"""Unit tests for runtime/discovery/persistence.py (WQ-UNI-3209)."""

from __future__ import annotations

import json

import pytest

from src.protocols.runtime.discovery.persistence import (
    TenantIsolationError,
    read_latest_diff,
    tenant_dir,
    write_diff,
    write_inventory,
)
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


def _agent(agent_id: str = "a1") -> DiscoveredAgent:
    return DiscoveredAgent(
        agent_id=agent_id,
        agent_name=agent_id,
        agent_type="host_process",
        discovered_at="2026-05-08T00:00:00+00:00",
        source_provider="host_process",
        endpoint="tcp://x:1",
        metadata={"k": "v"},
    )


def _diff(tenant_id: str, scan_id: str = "s1") -> ReconciliationDiff:
    return ReconciliationDiff(
        tenant_id=tenant_id,
        scan_id=scan_id,
        timestamp="2026-05-08T00:00:00+00:00",
        unregistered=(_agent("u1"),),
        drifted=(),
        clean=(),
    )


class TestTenantDir:
    def test_rejects_empty(self, tmp_path):
        with pytest.raises(TenantIsolationError):
            tenant_dir("", root=tmp_path)

    def test_rejects_path_traversal(self, tmp_path):
        with pytest.raises(TenantIsolationError):
            tenant_dir("../etc", root=tmp_path)
        with pytest.raises(TenantIsolationError):
            tenant_dir("a/b", root=tmp_path)

    def test_creates_directory(self, tmp_path):
        target = tenant_dir("t1", root=tmp_path)
        assert target.exists()
        assert target.name == "discovery"
        assert target.parent.name == "t1"


class TestWriteInventory:
    def test_writes_jsonl_lines(self, tmp_path):
        path = write_inventory("t1", [_agent("a1"), _agent("a2")], root=tmp_path)
        assert path.name == "inventory.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 2
        assert json.loads(lines[0])["agent_id"] == "a1"

    def test_appends_to_existing(self, tmp_path):
        write_inventory("t1", [_agent("a1")], root=tmp_path)
        path = write_inventory("t1", [_agent("a2")], root=tmp_path)
        lines = path.read_text(encoding="utf-8").splitlines()
        assert [json.loads(line)["agent_id"] for line in lines] == ["a1", "a2"]


class TestWriteDiff:
    def test_round_trip_via_read_latest(self, tmp_path):
        diff = _diff("t1")
        write_diff("t1", diff, root=tmp_path)
        result = read_latest_diff("t1", root=tmp_path)
        assert result is not None
        assert result.tenant_id == "t1"
        assert result.scan_id == "s1"
        assert len(result.unregistered) == 1
        assert result.unregistered[0].agent_id == "u1"
        assert result.unregistered[0].endpoint == "tcp://x:1"

    def test_diff_tenant_mismatch_rejected(self, tmp_path):
        with pytest.raises(TenantIsolationError):
            write_diff("t1", _diff("t2"), root=tmp_path)

    def test_persisted_diff_tenant_mismatch_rejected(self, tmp_path):
        # Manually corrupt the latest.json to spoof tenant id
        diff = _diff("t1")
        write_diff("t1", diff, root=tmp_path)
        latest = tenant_dir("t1", root=tmp_path) / "latest.json"
        data = json.loads(latest.read_text(encoding="utf-8"))
        data["tenant_id"] = "attacker"
        latest.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(TenantIsolationError):
            read_latest_diff("t1", root=tmp_path)


class TestReadLatestDiff:
    def test_returns_none_when_absent(self, tmp_path):
        assert read_latest_diff("t1", root=tmp_path) is None

    def test_tenant_isolation_two_tenants(self, tmp_path):
        # Tenant 1 cannot read tenant 2's data via shared root.
        write_diff("t1", _diff("t1", "scan-t1"), root=tmp_path)
        write_diff("t2", _diff("t2", "scan-t2"), root=tmp_path)
        d1 = read_latest_diff("t1", root=tmp_path)
        d2 = read_latest_diff("t2", root=tmp_path)
        assert d1.scan_id == "scan-t1"
        assert d2.scan_id == "scan-t2"
        assert d1.tenant_id == "t1" and d2.tenant_id == "t2"
        # Tenant 1 directory should NOT contain tenant 2 file
        t1_dir = tenant_dir("t1", root=tmp_path)
        t2_files = list((tmp_path / "t2" / "discovery").glob("diff_*.json"))
        assert all(not str(f).startswith(str(t1_dir)) for f in t2_files)
