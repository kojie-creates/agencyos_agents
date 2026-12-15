"""Unit tests for runtime/discovery/daemon.py (WQ-UNI-3209)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.protocols.runtime.discovery.daemon import DiscoveryDaemon, PID_FILE_RELPATH
from src.protocols.runtime.discovery.scanner import ScannerEngine, ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent


class _FakeScanner(ScannerProvider):
    def __init__(self, name: str = "host_process",
                 agents: list[DiscoveredAgent] | None = None) -> None:
        self._name = name
        self._agents = agents or []

    @property
    def provider_name(self) -> str:
        return self._name

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        return list(self._agents)


def _agent(agent_id: str = "a1") -> DiscoveredAgent:
    return DiscoveredAgent(
        agent_id=agent_id, agent_name=agent_id, agent_type="host_process",
        discovered_at="2026-05-08T00:00:00+00:00",
        source_provider="host_process",
    )


def _engine() -> ScannerEngine:
    return ScannerEngine(providers=[
        _FakeScanner("host_process", [_agent("a1")]),
        _FakeScanner("api_key_inventory", []),
    ])


class TestConstruction:
    def test_rejects_zero_interval(self, tmp_path):
        with pytest.raises(ValueError):
            DiscoveryDaemon(0, ("t1",), project_root=tmp_path)

    def test_rejects_empty_tenants(self, tmp_path):
        with pytest.raises(ValueError):
            DiscoveryDaemon(1, (), project_root=tmp_path)

    def test_default_components_constructed(self, tmp_path):
        d = DiscoveryDaemon(1, ("t1",), project_root=tmp_path)
        assert d._engine is not None
        assert d._registry is not None
        assert d.stop_requested is False


class TestRunOnce:
    def test_persists_diff_and_inventory(self, tmp_path):
        daemon = DiscoveryDaemon(
            1, ("t1",),
            project_root=tmp_path,
            engine=_engine(),
        )
        diff = daemon.run_once("t1")
        assert diff.tenant_id == "t1"
        assert len(diff.unregistered) == 1
        # Inventory + diff_*.json + latest.json written
        target = tmp_path / "runtime_state" / "t1" / "discovery"
        assert (target / "inventory.jsonl").exists()
        assert (target / "latest.json").exists()
        diff_files = list(target.glob("diff_*.json"))
        assert len(diff_files) == 1

    def test_run_once_unknown_tenant_raises(self, tmp_path):
        daemon = DiscoveryDaemon(1, ("t1",),
                                 project_root=tmp_path, engine=_engine())
        with pytest.raises(ValueError):
            daemon.run_once("nope")


class TestRunForever:
    def test_stops_on_request(self, tmp_path):
        slept = []

        def _sleep(seconds):
            slept.append(seconds)
            # After first sleep call, stop the daemon
            daemon.request_stop()

        daemon = DiscoveryDaemon(
            scan_interval_seconds=2,
            tenants=("t1",),
            project_root=tmp_path,
            engine=_engine(),
            sleep_fn=_sleep,
        )
        daemon.run_forever()
        # PID file removed after exit
        assert not (tmp_path / PID_FILE_RELPATH).exists()
        # at least one scan ran
        target = tmp_path / "runtime_state" / "t1" / "discovery"
        assert (target / "latest.json").exists()
        # interruptible_sleep was used (1-second granularity)
        assert all(s == 1 for s in slept)

    def test_stop_set_during_tenant_loop(self, tmp_path):
        # Engine with two tenants; stop after first
        daemon = DiscoveryDaemon(
            scan_interval_seconds=10,
            tenants=("t1", "t2"),
            project_root=tmp_path,
            engine=_engine(),
            sleep_fn=lambda _s: None,
        )
        original_run_once = daemon.run_once
        calls: list[str] = []

        def _wrapped(tenant_id):
            calls.append(tenant_id)
            daemon.request_stop()
            return original_run_once(tenant_id)

        daemon.run_once = _wrapped  # type: ignore[assignment]
        daemon.run_forever()
        assert calls == ["t1"]

    def test_run_forever_swallows_scan_exceptions(self, tmp_path, caplog):
        class _BoomEngine(ScannerEngine):
            def run_scan(self, environment_id, *, provider_names=None):
                raise RuntimeError("boom")

        daemon = DiscoveryDaemon(
            scan_interval_seconds=1,
            tenants=("t1",),
            project_root=tmp_path,
            engine=_BoomEngine(providers=[_FakeScanner()]),
            sleep_fn=lambda _s: daemon.request_stop(),  # type: ignore[name-defined]
        )
        with caplog.at_level("ERROR"):
            daemon.run_forever()
        assert any("scan failed" in rec.message for rec in caplog.records)

    def test_signal_handler_install_failure_is_silent(self, tmp_path):
        daemon = DiscoveryDaemon(1, ("t1",),
                                 project_root=tmp_path, engine=_engine(),
                                 sleep_fn=lambda _s: daemon.request_stop())  # type: ignore[name-defined]
        with patch("runtime.discovery.daemon.signal.signal",
                   side_effect=ValueError("not main thread")):
            daemon.run_forever()
        # If we got here, ValueError was swallowed.
        assert daemon.stop_requested is True
