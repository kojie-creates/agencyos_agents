"""Tests for NetworkScanner (WQ-DISCO-P3). Fully-mocked I/O — no real network."""
import pytest

from src.protocols.runtime.discovery.activation.schema import (
    AIRuntimeInventory,
    EnvironmentScope,
    ScanAuthorization,
)
from src.protocols.runtime.discovery.scanners.network import (
    NetworkScanner,
    _authorized,
    scope_hosts,
)


def _auth(scan_mode="active", by="Kojie", role="operator", scope_limit="lan pilot"):
    return ScanAuthorization(
        scan_mode=scan_mode, authorized_by=by, authorized_role=role,
        authorized_at="2026-05-30T00:00:00Z", scope_limit=scope_limit,
    )


def _scope(*cidrs):
    return EnvironmentScope(cidr_ranges=tuple(cidrs), vpc_vnet_ids=(), envs_in_scope=("lan",))


def _inv(*ports):
    return AIRuntimeInventory(known_ports=tuple(ports), custom_endpoints=(), api_gateway_base_urls=())


# --- _authorized ---------------------------------------------------------------

def test_authorized_true_and_false():
    assert _authorized(_auth()) is True
    assert _authorized(_auth(by=" ")) is False
    assert _authorized(_auth(role="")) is False
    assert _authorized(_auth(scope_limit="")) is False


# --- scope_hosts ---------------------------------------------------------------

def test_scope_hosts_single_and_range():
    assert scope_hosts(_scope("127.0.0.1/32")) == ["127.0.0.1"]
    hosts = scope_hosts(_scope("192.168.1.0/30"))
    assert "192.168.1.1" in hosts and "192.168.1.2" in hosts


def test_scope_hosts_skips_ipv6():
    assert scope_hosts(_scope("::1/128")) == []


def test_scope_hosts_rejects_overbroad():
    with pytest.raises(ValueError):
        scope_hosts(_scope("10.0.0.0/16"))


def test_scope_hosts_rejects_too_many():
    with pytest.raises(ValueError):
        scope_hosts(_scope("10.0.1.0/24", "10.0.2.0/24", "10.0.3.0/24"))


# --- scan() guardrails ---------------------------------------------------------

def test_scan_refuses_without_authorization():
    s = NetworkScanner(_auth(by=""), _scope("127.0.0.1/32"), _inv(11434),
                       prober=lambda h, p, t: {"service": "ollama"})
    assert s.scan("env") == []


def test_scan_passive_does_nothing():
    called = []
    s = NetworkScanner(_auth(scan_mode="passive"), _scope("127.0.0.1/32"), _inv(11434),
                       prober=lambda h, p, t: called.append((h, p)) or {"service": "x"})
    assert s.scan("env") == []
    assert called == []  # no probing in passive mode


def test_scan_refuses_overbroad_scope():
    s = NetworkScanner(_auth(), _scope("10.0.0.0/8"), _inv(11434),
                       prober=lambda h, p, t: {"service": "ollama"})
    assert s.scan("env") == []


def test_scan_active_emits_on_hit():
    def prober(host, port, timeout):
        return {"service": "ollama"} if port == 11434 else None
    s = NetworkScanner(_auth(), _scope("127.0.0.1/32"), _inv(11434, 9999), prober=prober)
    agents = s.scan("env")
    assert len(agents) == 1
    a = agents[0]
    assert a.source_provider == "network"
    assert a.source_label == "live_lan"
    assert a.agent_type == "model_server"
    assert a.endpoint == "127.0.0.1:11434"
    assert a.metadata["category"] == "model_server"
    assert a.metadata["service"] == "ollama"
    assert "Kojie@" in a.metadata["authorization_ref"]


def test_scan_active_no_hits():
    s = NetworkScanner(_auth(), _scope("127.0.0.1/32"), _inv(11434),
                       prober=lambda h, p, t: None)
    assert s.scan("env") == []


def test_provider_name():
    s = NetworkScanner(_auth(), _scope("127.0.0.1/32"), _inv(11434))
    assert s.provider_name == "network"
