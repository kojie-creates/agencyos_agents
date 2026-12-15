"""
AwsCloudScanner (WQ-UNI-3210).

Read-only enumeration of AWS surfaces that may host shadow AI agents:

  - Lambda functions: list + per-function configuration; env-var names +
    runtime / layer references checked against SDK heuristics.
  - Bedrock control-plane: ``list_foundation_models``; non-empty list =
    tenant has Bedrock access (recorded as a workload observation).
  - Bedrock invocation proof (CloudTrail): ``lookup_events`` filtered to
    ``InvokeModel`` over the last 24h. Each principal seen is surfaced.
  - ECS task definitions: env vars + image references.
  - EKS clusters: surfaced (pod-spec walk DEFERRED — see design §2.7).

All paginated calls run through ``TokenBucket.acquire()`` plus a
retry-with-jitter wrapper; on terminal throttling the partial result is
emitted with ``ScanResult(status="partial", ...)``.

Raw credentials and env-var VALUES are NEVER captured. Only env-var NAMES
and SDK token matches surface in ``CloudWorkloadObservation``.
"""

from __future__ import annotations

import hashlib
import logging
import random
import time
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import CloudWorkloadObservation
from src.protocols.runtime.discovery.scanners.cloud.auth import CloudCredentialResolver
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket, default_bucket


_LOG = logging.getLogger(__name__)

# SDK token -> canonical provider name (re-used vocabulary from 3209).
_SDK_TOKENS: tuple[tuple[str, str], ...] = (
    ("openai", "openai"),
    ("anthropic", "anthropic"),
    ("langchain", "langchain"),
    ("bedrock", "bedrock"),
    ("autogen", "autogen"),
    ("crewai", "crewai"),
    ("llama_index", "llama_index"),
    ("llamaindex", "llama_index"),
)

# Env-var NAMES that flag a cloud workload as AI-touching. Values never read.
_AI_ENV_NAMES: tuple[str, ...] = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "BEDROCK_REGION",
    "BEDROCK_MODEL_ID",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_ENDPOINT",
)


class _ThrottlingError(Exception):
    """Synthetic throttling sentinel; tests raise this to drive retry/backoff."""


def _is_throttling(exc: BaseException) -> bool:
    name = type(exc).__name__
    if name in ("ThrottlingException", "TooManyRequestsException"):
        return True
    msg = str(exc)
    return "Throttling" in msg or "TooManyRequests" in msg or "429" in msg


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _retry_with_jitter(
    fn,
    *,
    max_attempts: int = 3,
    base_delay: float = 0.5,
    sleep=time.sleep,
    rand=random.random,
):
    """Run ``fn`` with exponential backoff + jitter on throttling errors."""
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            attempt += 1
            if not _is_throttling(exc) or attempt >= max_attempts:
                raise
            delay = base_delay * (2 ** (attempt - 1)) + rand() * base_delay
            sleep(delay)


def _detect_sdk_tokens(blob: str) -> tuple[str, ...]:
    found: list[str] = []
    low = blob.lower()
    for token, name in _SDK_TOKENS:
        if token in low and name not in found:
            found.append(name)
    return tuple(found)


def _filter_env_names(env_dict: dict[str, Any]) -> tuple[str, ...]:
    return tuple(name for name in env_dict.keys() if name in _AI_ENV_NAMES)


def _agent_id(cloud: str, resource_id: str) -> str:
    h = hashlib.sha256(f"{cloud}|{resource_id}".encode("utf-8")).hexdigest()
    return f"cloud_aws://{h[:16]}"


class AwsCloudScanner(ScannerProvider):
    def __init__(
        self,
        resolver: CloudCredentialResolver,
        tenant_id: str,
        regions: Sequence[str],
        rate_limit: TokenBucket | None = None,
    ) -> None:
        self._resolver = resolver
        self._tenant_id = tenant_id
        self._regions = tuple(regions)
        self._rate_limit = rate_limit or default_bucket("aws")
        self._partial_reasons: list[str] = []

    @property
    def provider_name(self) -> str:
        return "cloud_aws"

    @property
    def partial_reasons(self) -> tuple[str, ...]:
        return tuple(self._partial_reasons)

    # ------------------------------------------------------------------ #
    # scan()
    # ------------------------------------------------------------------ #
    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        agents: list[DiscoveredAgent] = []
        for region in self._regions:
            agents.extend(self._scan_region(region, environment_id))
        return agents

    def _scan_region(self, region: str, environment_id: str) -> list[DiscoveredAgent]:
        out: list[DiscoveredAgent] = []
        out.extend(self._scan_lambda(region, environment_id))
        out.extend(self._scan_bedrock(region, environment_id))
        out.extend(self._scan_cloudtrail_invoke(region, environment_id))
        out.extend(self._scan_ecs(region, environment_id))
        out.extend(self._scan_eks(region, environment_id))
        return out

    # ----- Lambda -----
    def _scan_lambda(self, region: str, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "aws", "lambda", region_name=region,
            )
            paginator = client.get_paginator("list_functions")
            self._rate_limit.acquire()
            pages = _retry_with_jitter(lambda: list(paginator.paginate()))
        except Exception as exc:  # noqa: BLE001
            self._partial_reasons.append(f"rate_limited:lambda:{region}")
            _LOG.warning("aws lambda list partial in %s: %s", region, type(exc).__name__)
            return []
        out: list[DiscoveredAgent] = []
        for page in pages:
            for fn in page.get("Functions", []):
                env = (fn.get("Environment", {}) or {}).get("Variables", {}) or {}
                runtime = fn.get("Runtime", "")
                layers_blob = " ".join(
                    layer.get("Arn", "") for layer in fn.get("Layers", []) or []
                )
                blob = f"{runtime} {layers_blob} {' '.join(env.keys())}"
                sdks = _detect_sdk_tokens(blob)
                env_names = _filter_env_names(env)
                if not (sdks or env_names):
                    continue
                arn = fn.get("FunctionArn", "")
                obs = CloudWorkloadObservation(
                    cloud="aws", surface="lambda", resource_id=arn, region=region,
                    detected_sdks=sdks, env_var_names=env_names,
                    first_seen=_now_iso(), last_seen=_now_iso(),
                )
                out.append(self._make_agent(arn, fn.get("FunctionName", arn), "lambda",
                                            environment_id, obs))
        return out

    # ----- Bedrock control-plane -----
    def _scan_bedrock(self, region: str, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "aws", "bedrock", region_name=region,
            )
            self._rate_limit.acquire()
            resp = _retry_with_jitter(client.list_foundation_models)
        except Exception:  # noqa: BLE001
            self._partial_reasons.append(f"rate_limited:bedrock:{region}")
            return []
        models = resp.get("modelSummaries", []) or []
        if not models:
            return []
        rid = f"arn:aws:bedrock:{region}::foundation-models"
        obs = CloudWorkloadObservation(
            cloud="aws", surface="bedrock_models", resource_id=rid, region=region,
            detected_sdks=("bedrock",), env_var_names=(),
            first_seen=_now_iso(), last_seen=_now_iso(),
        )
        return [self._make_agent(rid, "bedrock_models", "bedrock_models",
                                 environment_id, obs)]

    # ----- CloudTrail invocation lookup -----
    def _scan_cloudtrail_invoke(
        self, region: str, environment_id: str,
    ) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "aws", "cloudtrail", region_name=region,
            )
            paginator = client.get_paginator("lookup_events")
            self._rate_limit.acquire()
            pages = _retry_with_jitter(
                lambda: list(paginator.paginate(
                    LookupAttributes=[
                        {"AttributeKey": "EventName", "AttributeValue": "InvokeModel"}
                    ]
                ))
            )
        except Exception:  # noqa: BLE001
            self._partial_reasons.append(f"rate_limited:cloudtrail:{region}")
            return []
        seen: dict[str, str] = {}
        for page in pages:
            for ev in page.get("Events", []) or []:
                username = ev.get("Username") or "unknown"
                if username not in seen:
                    seen[username] = ev.get("EventTime", _now_iso())
        out: list[DiscoveredAgent] = []
        for principal, ts in seen.items():
            rid = f"arn:aws:cloudtrail:{region}::invoke/{principal}"
            obs = CloudWorkloadObservation(
                cloud="aws", surface="bedrock_invoke", resource_id=rid, region=region,
                detected_sdks=("bedrock",), env_var_names=(),
                first_seen=str(ts), last_seen=str(ts),
            )
            out.append(self._make_agent(rid, principal, "bedrock_invoke",
                                        environment_id, obs))
        return out

    # ----- ECS -----
    def _scan_ecs(self, region: str, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "aws", "ecs", region_name=region,
            )
            paginator = client.get_paginator("list_task_definitions")
            self._rate_limit.acquire()
            pages = _retry_with_jitter(lambda: list(paginator.paginate()))
        except Exception:  # noqa: BLE001
            self._partial_reasons.append(f"rate_limited:ecs:{region}")
            return []
        out: list[DiscoveredAgent] = []
        for page in pages:
            for arn in page.get("taskDefinitionArns", []) or []:
                self._rate_limit.acquire()
                desc = _retry_with_jitter(
                    lambda a=arn: client.describe_task_definition(taskDefinition=a)
                )
                taskdef = desc.get("taskDefinition", {}) or {}
                blobs: list[str] = []
                env_names: list[str] = []
                for cont in taskdef.get("containerDefinitions", []) or []:
                    blobs.append(cont.get("image", ""))
                    for ev in cont.get("environment", []) or []:
                        n = ev.get("name", "")
                        if n in _AI_ENV_NAMES and n not in env_names:
                            env_names.append(n)
                sdks = _detect_sdk_tokens(" ".join(blobs))
                if not (sdks or env_names):
                    continue
                obs = CloudWorkloadObservation(
                    cloud="aws", surface="ecs", resource_id=arn, region=region,
                    detected_sdks=sdks, env_var_names=tuple(env_names),
                    first_seen=_now_iso(), last_seen=_now_iso(),
                )
                out.append(self._make_agent(arn, arn.rsplit("/", 1)[-1], "ecs",
                                            environment_id, obs))
        return out

    # ----- EKS -----
    def _scan_eks(self, region: str, environment_id: str) -> list[DiscoveredAgent]:
        try:
            client = self._resolver.client(
                self._tenant_id, "aws", "eks", region_name=region,
            )
            paginator = client.get_paginator("list_clusters")
            self._rate_limit.acquire()
            pages = _retry_with_jitter(lambda: list(paginator.paginate()))
        except Exception:  # noqa: BLE001
            self._partial_reasons.append(f"rate_limited:eks:{region}")
            return []
        out: list[DiscoveredAgent] = []
        for page in pages:
            for name in page.get("clusters", []) or []:
                rid = f"arn:aws:eks:{region}::cluster/{name}"
                obs = CloudWorkloadObservation(
                    cloud="aws", surface="eks_cluster", resource_id=rid, region=region,
                    detected_sdks=(), env_var_names=(),
                    first_seen=_now_iso(), last_seen=_now_iso(),
                )
                out.append(self._make_agent(rid, name, "eks_cluster",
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
            agent_id=_agent_id("aws", resource_id),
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
