"""Tests for runtime.discovery.scanners.cloud.gcp (WQ-UNI-3210)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.discovery.persistence import (
    TenantIsolationError,
    write_inventory,
)
from src.protocols.runtime.discovery.scanners.cloud import gcp as gcp_mod
from src.protocols.runtime.discovery.scanners.cloud.gcp import GcpCloudScanner
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket


FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _ns(**kw):
    return SimpleNamespace(**kw)


def _build_run_client():
    fix = _load("gcp_run_services.json")
    services = []
    for svc in fix["services"]:
        containers = [
            _ns(image=c["image"], env=[_ns(name=e["name"]) for e in c["env"]])
            for c in svc["containers"]
        ]
        services.append(_ns(name=svc["name"], template=_ns(containers=containers)))
    # Add a noise service with no AI markers (skipped path).
    services.append(_ns(name="projects/p/locations/us-central1/services/plain",
                        template=_ns(containers=[_ns(image="nginx", env=[])])))
    client = MagicMock()
    client.list_services.return_value = services
    return client


def _build_functions_client():
    fix = _load("gcp_functions_list.json")
    fns = []
    for fn in fix["functions"]:
        fns.append(_ns(
            name=fn["name"],
            environment_variables=fn["environment_variables"],
            build_config=_ns(source=fn["build_config"]["source"]),
        ))
    # Add a plain function with no AI signals.
    fns.append(_ns(name="projects/p/locations/us-central1/functions/plain",
                   environment_variables={"DB": "x"},
                   build_config=_ns(source="gcs://b/p")))
    client = MagicMock()
    client.list_functions.return_value = fns
    return client


def _build_vertex_client():
    fix = _load("gcp_vertex_endpoints.json")
    eps = [_ns(name=ep["name"]) for ep in fix["endpoints"]]
    client = MagicMock()
    client.list_endpoints.return_value = eps
    return client


def _build_logging_client():
    fix = _load("gcp_logging_entries.json")
    entries = [_ns(principal=e["principal"], timestamp=e["timestamp"])
               for e in fix["entries"]]
    # Duplicate principal -> dedup test
    entries.append(_ns(principal="alice@example.com", timestamp="2026-05-08T01:00:00Z"))
    # Entry without principal -> "unknown"
    entries.append(_ns(timestamp="2026-05-08T02:00:00Z", principal=None))
    client = MagicMock()
    client.list_log_entries.return_value = entries
    return client


def _build_gke_client():
    fix = _load("gcp_gke_clusters.json")
    clusters = [_ns(name=c["name"]) for c in fix["clusters"]]
    client = MagicMock()
    client.list_clusters.return_value = _ns(clusters=clusters)
    return client


class _StubResolver:
    def __init__(self) -> None:
        self.clients: dict[str, MagicMock] = {}

    def resolve(self, t, c):  # pragma: no cover
        return None

    def client(self, t, cloud, service, **kw):
        return self.clients[f"{cloud}:{service}"]


def _scanner(monkeypatch, resolver):
    monkeypatch.setattr(gcp_mod.time, "sleep", lambda *_: None)
    bucket = TokenBucket(1000.0, 1000)
    return GcpCloudScanner(resolver, "tenant-a", project_id="p",
                           regions=("us-central1",), rate_limit=bucket)


def _full_resolver():
    res = _StubResolver()
    res.clients["gcp:cloud_run"] = _build_run_client()
    res.clients["gcp:cloud_functions"] = _build_functions_client()
    res.clients["gcp:vertex_endpoints"] = _build_vertex_client()
    res.clients["gcp:logging"] = _build_logging_client()
    res.clients["gcp:container"] = _build_gke_client()
    return res


def test_full_scan_covers_all_surfaces(monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    surfaces = {a.metadata["observation"]["surface"] for a in agents}
    assert {"cloud_run", "cloud_functions", "vertex_endpoint",
            "vertex_invoke", "gke_cluster"} <= surfaces
    assert s.provider_name == "cloud_gcp"
    assert s.partial_reasons == ()


def test_run_skips_service_without_ai_signals(monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    runs = [a for a in agents if a.metadata["observation"]["surface"] == "cloud_run"]
    assert len(runs) == 1  # only the OPENAI-keyed one


def test_logging_dedups_principals(monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    invocs = [a for a in agents if a.metadata["observation"]["surface"] == "vertex_invoke"]
    principals = {a.agent_name for a in invocs}
    # alice + bob + unknown (None principal) — duplicate alice deduped.
    assert principals == {"alice@example.com", "bob@example.com", "unknown"}


def test_partial_when_each_surface_throttles(monkeypatch):
    res = _StubResolver()
    bad = MagicMock()
    bad.list_services.side_effect = Exception("Throttling")
    res.clients["gcp:cloud_run"] = bad
    bad2 = MagicMock(); bad2.list_functions.side_effect = Exception("Throttling")
    res.clients["gcp:cloud_functions"] = bad2
    bad3 = MagicMock(); bad3.list_endpoints.side_effect = Exception("Throttling")
    res.clients["gcp:vertex_endpoints"] = bad3
    bad4 = MagicMock(); bad4.list_log_entries.side_effect = Exception("Throttling")
    res.clients["gcp:logging"] = bad4
    bad5 = MagicMock(); bad5.list_clusters.side_effect = Exception("Throttling")
    res.clients["gcp:container"] = bad5
    s = _scanner(monkeypatch, res)
    s.scan("env-1")
    reasons = " | ".join(s.partial_reasons)
    for tag in ("cloud_run", "cloud_functions", "vertex", "vertex_logs", "gke"):
        assert tag in reasons


def test_no_signals_skipped_in_functions(monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    fns = [a for a in agents if a.metadata["observation"]["surface"] == "cloud_functions"]
    assert len(fns) == 1


def test_default_rate_limit_when_omitted(monkeypatch):
    monkeypatch.setattr(gcp_mod.time, "sleep", lambda *_: None)
    res = _full_resolver()
    s = GcpCloudScanner(res, "t", project_id="p", regions=("us-central1",))
    s.scan("env-1")
    assert s.partial_reasons == ()


def test_no_secret_leak_in_persisted_jsonl(tmp_path, monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    write_inventory("tenant-a", agents, root=tmp_path)
    blob = (tmp_path / "tenant-a" / "discovery" / "inventory.jsonl").read_text()
    assert "REDACTED" not in blob


def test_tenant_isolation_traversal_rejected(tmp_path, monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    with pytest.raises(TenantIsolationError):
        write_inventory("../escape", agents, root=tmp_path)


def test_service_without_template_yields_no_containers(monkeypatch):
    """Defensive: a Cloud Run service with no template returns []."""
    res = _StubResolver()
    res.clients["gcp:cloud_run"] = MagicMock()
    res.clients["gcp:cloud_run"].list_services.return_value = [
        _ns(name="x", template=None),
    ]
    res.clients["gcp:cloud_functions"] = _build_functions_client()
    res.clients["gcp:vertex_endpoints"] = _build_vertex_client()
    res.clients["gcp:logging"] = _build_logging_client()
    res.clients["gcp:container"] = _build_gke_client()
    s = _scanner(monkeypatch, res)
    agents = s.scan("env-1")
    surfaces = [a.metadata["observation"]["surface"] for a in agents]
    assert "cloud_run" not in surfaces
