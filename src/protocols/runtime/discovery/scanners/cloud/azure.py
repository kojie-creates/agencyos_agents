"""
AzureCloudScanner (WQ-UNI-3210).

Read-only enumeration of Azure surfaces:

  - App Service / Functions: web apps + application settings
  - Azure OpenAI: Cognitive Services accounts where ``kind == "OpenAI"``
  - AKS clusters (cluster-level surface only; workload walk DEFERRED)

Same pattern as AwsCloudScanner / GcpCloudScanner: rate-limit + retry,
partial reasons on terminal throttling, env-var NAMES only.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import CloudWorkloadObservation
from src.protocols.runtime.discovery.scanners.cloud.auth import CloudCredentialResolver
from src.protocols.runtime.discovery.scanners.cloud.aws import (
    _AI_ENV_NAMES,
    _detect_sdk_tokens,
    _retry_with_jitter,
)
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket, default_bucket


_LOG = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _agent_id_az(resource_id: str) -> str:
    import hashlib
    h = hashlib.sha256(f"azure|{resource_id}".encode("utf-8")).hexdigest()
    return f"cloud_azure://{h[:16]}"


class AzureCloudScanner(ScannerProvider):
    def __init__(
        self,
        resolver: CloudCredentialResolver,
        tenant_id: str,
        subscription_id: str,
        rate_limit: TokenBucket | None = None,
    ) -> None:
        self._resolver = resolver
        self._tenant_id = tenant_id
        self._subscription_id = subscription_id
        self._rate_limit = rate_limit or default_bucket("azure")
        self._partial_reasons: list[str] = []

    @property
    def provider_name(self) -> str:
        return "cloud_azure"

    @property
    def partial_reasons(self) -> tuple[str, ...]:
        return tuple(self._partial_reasons)

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        agents: list[DiscoveredAgent] = []
        agents.extend(self._scan_web_apps(environment_id))
        agents.extend(self._scan_azure_openai(environment_id))
        agents.extend(self._scan_aks(environment_id))
        return agents

    # ----- App Service / Functions -----
    def _scan_web_apps(self, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "azure", "web",
                subscription_id=self._subscription_id,
            )
            self._rate_limit.acquire()
            apps = _retry_with_jitter(lambda: list(client.web_apps.list()))
        except Exception:  # noqa: BLE001
            self._partial_reasons.append("rate_limited:web_apps")
            return []
        out: list[DiscoveredAgent] = []
        for app in apps:
            self._rate_limit.acquire()
            try:
                settings_resp = _retry_with_jitter(
                    lambda a=app: client.web_apps.list_application_settings(
                        resource_group_name=getattr(a, "resource_group", ""),
                        name=getattr(a, "name", ""),
                    )
                )
            except Exception:  # noqa: BLE001
                self._partial_reasons.append("rate_limited:web_app_settings")
                continue
            settings = dict(getattr(settings_resp, "properties", {}) or {})
            env_names = tuple(n for n in settings if n in _AI_ENV_NAMES)
            blob = " ".join(settings.keys()) + " " + getattr(app, "kind", "")
            sdks = _detect_sdk_tokens(blob)
            if not (sdks or env_names):
                continue
            rid = getattr(app, "id", getattr(app, "name", "azure-app"))
            obs = CloudWorkloadObservation(
                cloud="azure", surface="app_service", resource_id=rid,
                region=getattr(app, "location", ""),
                detected_sdks=sdks, env_var_names=env_names,
                first_seen=_now_iso(), last_seen=_now_iso(),
            )
            out.append(self._make_agent(rid, getattr(app, "name", rid), "app_service",
                                        environment_id, obs))
        return out

    # ----- Azure OpenAI accounts -----
    def _scan_azure_openai(self, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "azure", "cognitive",
                subscription_id=self._subscription_id,
            )
            self._rate_limit.acquire()
            accounts = _retry_with_jitter(lambda: list(client.accounts.list()))
        except Exception:  # noqa: BLE001
            self._partial_reasons.append("rate_limited:cognitive_accounts")
            return []
        out: list[DiscoveredAgent] = []
        for acct in accounts:
            if getattr(acct, "kind", "") != "OpenAI":
                continue
            rid = getattr(acct, "id", getattr(acct, "name", "azure-openai"))
            obs = CloudWorkloadObservation(
                cloud="azure", surface="azure_openai_account", resource_id=rid,
                region=getattr(acct, "location", ""),
                detected_sdks=("azure_openai",), env_var_names=(),
                first_seen=_now_iso(), last_seen=_now_iso(),
            )
            out.append(self._make_agent(rid, getattr(acct, "name", rid),
                                        "azure_openai_account", environment_id, obs))
        return out

    # ----- AKS -----
    def _scan_aks(self, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "azure", "container",
                subscription_id=self._subscription_id,
            )
            self._rate_limit.acquire()
            clusters = _retry_with_jitter(
                lambda: list(client.managed_clusters.list())
            )
        except Exception:  # noqa: BLE001
            self._partial_reasons.append("rate_limited:aks")
            return []
        out: list[DiscoveredAgent] = []
        for cluster in clusters:
            rid = getattr(cluster, "id", getattr(cluster, "name", "aks-cluster"))
            obs = CloudWorkloadObservation(
                cloud="azure", surface="aks_cluster", resource_id=rid,
                region=getattr(cluster, "location", ""),
                detected_sdks=(), env_var_names=(),
                first_seen=_now_iso(), last_seen=_now_iso(),
            )
            out.append(self._make_agent(rid, getattr(cluster, "name", rid),
                                        "aks_cluster", environment_id, obs))
        return out

    # ------------------------------------------------------------------ #
    def _make_agent(
        self,
        resource_id: str,
        agent_name: str,
        agent_type: str,
        environment_id: str,
        obs: CloudWorkloadObservation,
    ) -> DiscoveredAgent:
        return DiscoveredAgent(
            agent_id=_agent_id_az(resource_id),
            agent_name=agent_name,
            agent_type=agent_type,
            discovered_at=_now_iso(),
            source_provider=self.provider_name,
            endpoint=None,
            metadata={
                "tenant_id": self._tenant_id,
                "environment_id": environment_id,
                "observation": obs.to_dict(),
            },
        )
