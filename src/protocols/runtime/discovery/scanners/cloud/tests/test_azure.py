"""Tests for runtime.discovery.scanners.cloud.azure (WQ-UNI-3210)."""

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
from src.protocols.runtime.discovery.scanners.cloud import azure as azure_mod
from src.protocols.runtime.discovery.scanners.cloud.azure import AzureCloudScanner
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket


FIXTURES = Path(__file__).parent / "fixtures"


def _load(name):
    return json.loads((FIXTURES / name).read_text())


def _ns(**kw):
    return SimpleNamespace(**kw)


def _build_web_client():
    fix = _load("azure_webapps_list.json")
    apps = [_ns(**a) for a in fix["apps"]]
    # Plain web app to exercise the "no AI markers, skip" path.
    apps.append(_ns(id="/subs/sub/plain", name="plain", resource_group="rg",
                    kind="webapp", location="westeurope"))
    settings_fix = _load("azure_webapp_appsettings.json")
    settings_resp_ai = _ns(properties=settings_fix["properties"])
    settings_resp_plain = _ns(properties={"DB": "x"})
    web_apps = MagicMock()
    web_apps.list.return_value = apps

    def _settings(resource_group_name, name):
        return settings_resp_ai if name == "llm-app" else settings_resp_plain

    web_apps.list_application_settings.side_effect = _settings
    client = MagicMock()
    client.web_apps = web_apps
    return client


def _build_cognitive_client():
    fix = _load("azure_cognitive_accounts.json")
    accts = [_ns(**a) for a in fix["accounts"]]
    accounts = MagicMock()
    accounts.list.return_value = accts
    client = MagicMock()
    client.accounts = accounts
    return client


def _build_aks_client():
    fix = _load("azure_aks_clusters.json")
    clusters = [_ns(**c) for c in fix["clusters"]]
    mc = MagicMock()
    mc.list.return_value = clusters
    client = MagicMock()
    client.managed_clusters = mc
    return client


class _StubResolver:
    def __init__(self):
        self.clients = {}

    def resolve(self, t, c):  # pragma: no cover
        return None

    def client(self, t, cloud, service, **kw):
        return self.clients[f"{cloud}:{service}"]


def _scanner(monkeypatch, resolver):
    monkeypatch.setattr(azure_mod, "_now_iso", lambda: "2026-05-08T00:00:00+00:00")
    bucket = TokenBucket(1000.0, 1000)
    return AzureCloudScanner(resolver, "tenant-a", subscription_id="sub",
                             rate_limit=bucket)


def _full_resolver():
    r = _StubResolver()
    r.clients["azure:web"] = _build_web_client()
    r.clients["azure:cognitive"] = _build_cognitive_client()
    r.clients["azure:container"] = _build_aks_client()
    return r


def test_full_scan_covers_all_surfaces(monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    surfaces = {a.metadata["observation"]["surface"] for a in agents}
    assert {"app_service", "azure_openai_account", "aks_cluster"} <= surfaces
    assert s.provider_name == "cloud_azure"
    assert s.partial_reasons == ()


def test_app_service_filters_non_ai_apps(monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    apps = [a for a in agents if a.metadata["observation"]["surface"] == "app_service"]
    assert len(apps) == 1
    assert "OPENAI_API_KEY" in apps[0].metadata["observation"]["env_var_names"]


def test_cognitive_kind_filter(monkeypatch):
    s = _scanner(monkeypatch, _full_resolver())
    agents = s.scan("env-1")
    coa = [a for a in agents if a.metadata["observation"]["surface"] == "azure_openai_account"]
    assert len(coa) == 1


def test_partial_when_web_apps_throttle(monkeypatch):
    r = _StubResolver()
    bad = MagicMock()
    bad.web_apps.list.side_effect = Exception("Throttling")
    r.clients["azure:web"] = bad
    r.clients["azure:cognitive"] = _build_cognitive_client()
    r.clients["azure:container"] = _build_aks_client()
    s = _scanner(monkeypatch, r)
    s.scan("env-1")
    assert any("web_apps" in p for p in s.partial_reasons)


def test_partial_when_settings_throttle(monkeypatch):
    """list() succeeds but list_application_settings raises."""
    web = MagicMock()
    web.web_apps.list.return_value = [_ns(id="/x", name="llm-app",
                                          resource_group="rg", kind="webapp",
                                          location="westeurope")]
    web.web_apps.list_application_settings.side_effect = Exception("Throttling")
    r = _StubResolver()
    r.clients["azure:web"] = web
    r.clients["azure:cognitive"] = _build_cognitive_client()
    r.clients["azure:container"] = _build_aks_client()
    s = _scanner(monkeypatch, r)
    s.scan("env-1")
    assert any("web_app_settings" in p for p in s.partial_reasons)


def test_partial_when_cognitive_throttles(monkeypatch):
    r = _StubResolver()
    r.clients["azure:web"] = _build_web_client()
    bad = MagicMock(); bad.accounts.list.side_effect = Exception("Throttling")
    r.clients["azure:cognitive"] = bad
    r.clients["azure:container"] = _build_aks_client()
    s = _scanner(monkeypatch, r)
    s.scan("env-1")
    assert any("cognitive_accounts" in p for p in s.partial_reasons)


def test_partial_when_aks_throttles(monkeypatch):
    r = _StubResolver()
    r.clients["azure:web"] = _build_web_client()
    r.clients["azure:cognitive"] = _build_cognitive_client()
    bad = MagicMock(); bad.managed_clusters.list.side_effect = Exception("Throttling")
    r.clients["azure:container"] = bad
    s = _scanner(monkeypatch, r)
    s.scan("env-1")
    assert any("aks" in p for p in s.partial_reasons)


def test_default_rate_limit_when_omitted(monkeypatch):
    s = AzureCloudScanner(_full_resolver(), "t", subscription_id="sub")
    agents = s.scan("env-1")
    assert agents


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
