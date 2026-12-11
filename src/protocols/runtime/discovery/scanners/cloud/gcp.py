"""
GcpCloudScanner (WQ-UNI-3210).

Read-only enumeration of GCP surfaces:

  - Cloud Run services (per region)
  - Cloud Functions
  - Vertex AI endpoints (control plane)
  - Vertex AI invocation log filter (logging entries)
  - GKE clusters (cluster-level surface only; workload walk DEFERRED)

Pattern matches AwsCloudScanner: per-call rate-limit + retry-with-jitter,
partial result on terminal throttling, env-var NAMES never values, raw
credentials never persisted.
"""

from __future__ import annotations

import logging
import random
import time
from datetime import datetime, timezone
from typing import Sequence

from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import CloudWorkloadObservation
from src.protocols.runtime.discovery.scanners.cloud.auth import CloudCredentialResolver
from src.protocols.runtime.discovery.scanners.cloud.aws import (
    _AI_ENV_NAMES,
    _SDK_TOKENS,
    _detect_sdk_tokens,
    _is_throttling,
    _retry_with_jitter,
)
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket, default_bucket


_LOG = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _agent_id_gcp(resource_id: str) -> str:
    import hashlib
    h = hashlib.sha256(f"gcp|{resource_id}".encode("utf-8")).hexdigest()
    return f"cloud_gcp://{h[:16]}"


class GcpCloudScanner(ScannerProvider):
    def __init__(
        self,
        resolver: CloudCredentialResolver,
        tenant_id: str,
        project_id: str,
        regions: Sequence[str],
        rate_limit: TokenBucket | None = None,
    ) -> None:
        self._resolver = resolver
        self._tenant_id = tenant_id
        self._project_id = project_id
        self._regions = tuple(regions)
        self._rate_limit = rate_limit or default_bucket("gcp")
        self._partial_reasons: list[str] = []

    @property
    def provider_name(self) -> str:
        return "cloud_gcp"

    @property
    def partial_reasons(self) -> tuple[str, ...]:
        return tuple(self._partial_reasons)

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        agents: list[DiscoveredAgent] = []
        agents.extend(self._scan_cloud_run(environment_id))
        agents.extend(self._scan_cloud_functions(environment_id))
        agents.extend(self._scan_vertex_endpoints(environment_id))
        agents.extend(self._scan_vertex_invoke(environment_id))
        agents.extend(self._scan_gke(environment_id))
        return agents

    # ----- Cloud Run -----
    def _scan_cloud_run(self, environment_id: str) -> list[DiscoveredAgent]:
        out: list[DiscoveredAgent] = []
        for region in self._regions:
            try:
                client = self._resolver.client(self._tenant_id, "gcp", "cloud_run")
                self._rate_limit.acquire()
                parent = f"projects/{self._project_id}/locations/{region}"
                services = _retry_with_jitter(
                    lambda p=parent: list(client.list_services(parent=p))
                )
            except Exception:  # noqa: BLE001
                self._partial_reasons.append(f"rate_limited:cloud_run:{region}")
                continue
            for svc in services:
                env_blob, env_names = self._extract_run_env(svc)
                blob = f"{getattr(svc, 'name', '')} {env_blob}"
                for cont in self._service_containers(svc):
                    blob += " " + getattr(cont, "image", "")
                sdks = _detect_sdk_tokens(blob)
                if not (sdks or env_names):
                    continue
                rid = getattr(svc, "name", f"projects/{self._project_id}/svc/{region}")
                obs = CloudWorkloadObservation(
                    cloud="gcp", surface="cloud_run", resource_id=rid, region=region,
                    detected_sdks=sdks, env_var_names=env_names,
                    first_seen=_now_iso(), last_seen=_now_iso(),
                )
                out.append(self._make_agent(rid, rid.rsplit("/", 1)[-1], "cloud_run",
                                            environment_id, obs))
        return out

    @staticmethod
    def _service_containers(svc) -> list:
        template = getattr(svc, "template", None)
        if template is None:
            return []
        return list(getattr(template, "containers", []) or [])

    def _extract_run_env(self, svc) -> tuple[str, tuple[str, ...]]:
        names: list[str] = []
        keys: list[str] = []
        for cont in self._service_containers(svc):
            for ev in getattr(cont, "env", []) or []:
                n = getattr(ev, "name", "")
                keys.append(n)
                if n in _AI_ENV_NAMES and n not in names:
                    names.append(n)
        return " ".join(keys), tuple(names)

    # ----- Cloud Functions -----
    def _scan_cloud_functions(self, environment_id: str) -> list[DiscoveredAgent]:
        out: list[DiscoveredAgent] = []
        for region in self._regions:
            try:
                client = self._resolver.client(
                    self._tenant_id, "gcp", "cloud_functions",
                )
                self._rate_limit.acquire()
                parent = f"projects/{self._project_id}/locations/{region}"
                fns = _retry_with_jitter(
                    lambda p=parent: list(client.list_functions(parent=p))
                )
            except Exception:  # noqa: BLE001
                self._partial_reasons.append(f"rate_limited:cloud_functions:{region}")
                continue
            for fn in fns:
                env = dict(getattr(fn, "environment_variables", {}) or {})
                source_blob = getattr(fn, "build_config", None)
                source = getattr(source_blob, "source", "") if source_blob else ""
                blob = f"{source} {' '.join(env.keys())}"
                sdks = _detect_sdk_tokens(blob)
                env_names = tuple(n for n in env if n in _AI_ENV_NAMES)
                if not (sdks or env_names):
                    continue
                rid = getattr(fn, "name", f"functions/{region}")
                obs = CloudWorkloadObservation(
                    cloud="gcp", surface="cloud_functions", resource_id=rid,
                    region=region, detected_sdks=sdks, env_var_names=env_names,
                    first_seen=_now_iso(), last_seen=_now_iso(),
                )
                out.append(self._make_agent(rid, rid.rsplit("/", 1)[-1],
                                            "cloud_functions", environment_id, obs))
        return out

    # ----- Vertex endpoints -----
    def _scan_vertex_endpoints(self, environment_id: str) -> list[DiscoveredAgent]:
        out: list[DiscoveredAgent] = []
        for region in self._regions:
            try:
                client = self._resolver.client(
                    self._tenant_id, "gcp", "vertex_endpoints",
                )
                self._rate_limit.acquire()
                parent = f"projects/{self._project_id}/locations/{region}"
                eps = _retry_with_jitter(
                    lambda p=parent: list(client.list_endpoints(parent=p))
                )
            except Exception:  # noqa: BLE001
                self._partial_reasons.append(f"rate_limited:vertex:{region}")
                continue
            for ep in eps:
                rid = getattr(ep, "name", f"endpoints/{region}")
                obs = CloudWorkloadObservation(
                    cloud="gcp", surface="vertex_endpoint", resource_id=rid,
                    region=region, detected_sdks=("vertex",), env_var_names=(),
                    first_seen=_now_iso(), last_seen=_now_iso(),
                )
                out.append(self._make_agent(rid, rid.rsplit("/", 1)[-1],
                                            "vertex_endpoint", environment_id, obs))
        return out

    # ----- Vertex invocation logs -----
    def _scan_vertex_invoke(self, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(self._tenant_id, "gcp", "logging")
            self._rate_limit.acquire()
            entries = _retry_with_jitter(
                lambda: list(client.list_log_entries(
                    resource_names=[f"projects/{self._project_id}"],
                    filter='resource.type="aiplatform.googleapis.com/Endpoint"',
                ))
            )
        except Exception:  # noqa: BLE001
            self._partial_reasons.append("rate_limited:vertex_logs")
            return []
        seen: dict[str, str] = {}
        for entry in entries:
            principal = getattr(entry, "principal", None) or "unknown"
            ts = getattr(entry, "timestamp", _now_iso())
            if principal not in seen:
                seen[principal] = str(ts)
        out: list[DiscoveredAgent] = []
        for principal, ts in seen.items():
            rid = f"projects/{self._project_id}/vertex_invoke/{principal}"
            obs = CloudWorkloadObservation(
                cloud="gcp", surface="vertex_invoke", resource_id=rid,
                region="global", detected_sdks=("vertex",), env_var_names=(),
                first_seen=ts, last_seen=ts,
            )
            out.append(self._make_agent(rid, principal, "vertex_invoke",
                                        environment_id, obs))
        return out

    # ----- GKE -----
    def _scan_gke(self, environment_id: str) -> list[DiscoveredAgent]:
        out: list[DiscoveredAgent] = []
        for region in self._regions:
            try:
                client = self._resolver.client(self._tenant_id, "gcp", "container")
                self._rate_limit.acquire()
                parent = f"projects/{self._project_id}/locations/{region}"
                resp = _retry_with_jitter(
                    lambda p=parent: client.list_clusters(parent=p)
                )
            except Exception:  # noqa: BLE001
                self._partial_reasons.append(f"rate_limited:gke:{region}")
                continue
            for cluster in getattr(resp, "clusters", []) or []:
                name = getattr(cluster, "name", "")
                rid = f"projects/{self._project_id}/locations/{region}/clusters/{name}"
                obs = CloudWorkloadObservation(
                    cloud="gcp", surface="gke_cluster", resource_id=rid,
                    region=region, detected_sdks=(), env_var_names=(),
                    first_seen=_now_iso(), last_seen=_now_iso(),
                )
                out.append(self._make_agent(rid, name, "gke_cluster",
                                            environment_id, obs))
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
            agent_id=_agent_id_gcp(resource_id),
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
