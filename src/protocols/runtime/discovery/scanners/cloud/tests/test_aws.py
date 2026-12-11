"""Tests for runtime.discovery.scanners.cloud.aws (WQ-UNI-3210).

Mocks all SDK clients via a stub resolver. No live AWS calls.
Covers: lambda, bedrock, cloudtrail invoke, ecs, eks, pagination,
throttling-with-recovery, terminal throttling -> partial reasons,
no-secret-leak in persisted JSONL, tenant isolation.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.discovery.persistence import (
    TenantIsolationError,
    read_latest_diff,
    write_inventory,
)
from src.protocols.runtime.discovery.scanners.cloud import aws as aws_mod
from src.protocols.runtime.discovery.scanners.cloud.aws import (
    AwsCloudScanner,
    _detect_sdk_tokens,
    _filter_env_names,
    _is_throttling,
    _retry_with_jitter,
)
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket


FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


class _ThrottlingException(Exception):
    pass


class _StubResolver:
    """Hand-rolled resolver stub: tests inject service clients per (cloud, service)."""

    def __init__(self) -> None:
        self.clients: dict[str, MagicMock] = {}

    def resolve(self, tenant_id, cloud):  # pragma: no cover - not used by aws scanner
        return None

    def client(self, tenant_id, cloud, service, **kwargs):
        key = f"{cloud}:{service}"
        if key not in self.clients:
            raise RuntimeError(f"no stub client for {key}")
        return self.clients[key]


def _fast_bucket(monkeypatch):
    # Replace sleep so tests are deterministic if backoff fires.
    monkeypatch.setattr(aws_mod.time, "sleep", lambda *_: None)
    return TokenBucket(1000.0, 1000)


def _build_lambda_client():
    fix = _load("aws_lambda_list.json")
    page1 = {"Functions": fix["Functions"][:1]}
    page2 = {"Functions": fix["Functions"][1:]}
    paginator = MagicMock()
    paginator.paginate.return_value = [page1, page2]
    client = MagicMock()
    client.get_paginator.return_value = paginator
    return client


def _build_bedrock_client(empty=False):
    client = MagicMock()
    if empty:
        client.list_foundation_models.return_value = {"modelSummaries": []}
    else:
        client.list_foundation_models.return_value = _load("aws_bedrock_models.json")
    return client


def _build_cloudtrail_client():
    fix = _load("aws_cloudtrail_invoke.json")
    paginator = MagicMock()
    paginator.paginate.return_value = [fix]
    client = MagicMock()
    client.get_paginator.return_value = paginator
    return client


def _build_ecs_client():
    fix = _load("aws_ecs_taskdefs.json")
    paginator = MagicMock()
    paginator.paginate.return_value = [fix]
    client = MagicMock()
    client.get_paginator.return_value = paginator
    client.describe_task_definition.return_value = {
        "taskDefinition": {
            "containerDefinitions": [
                {
                    "image": "ecr/openai-svc:1",
                    "environment": [
                        {"name": "OPENAI_API_KEY", "value": "REDACTED"},
                        {"name": "DB_URL", "value": "REDACTED"},
                    ],
                }
            ]
        }
    }
    return client


def _build_eks_client():
    fix = _load("aws_eks_clusters.json")
    paginator = MagicMock()
    paginator.paginate.return_value = [fix]
    client = MagicMock()
    client.get_paginator.return_value = paginator
    return client


# ---------------------------------------------------------------- helpers

def test_detect_sdk_tokens_match():
    assert "openai" in _detect_sdk_tokens("openai-svc")
    assert "langchain" in _detect_sdk_tokens("/layer/langchain:1")
    assert _detect_sdk_tokens("plain-image") == ()
    # llamaindex token aliases to llama_index canonical
    assert "llama_index" in _detect_sdk_tokens("llamaindex")


def test_filter_env_names_only_whitelist():
    assert _filter_env_names({"OPENAI_API_KEY": "v", "DB_URL": "v"}) == ("OPENAI_API_KEY",)


def test_is_throttling_recognises_signatures():
    class ThrottlingException(Exception):
        pass

    class TooManyRequestsException(Exception):
        pass

    assert _is_throttling(ThrottlingException("x"))
    assert _is_throttling(TooManyRequestsException("x"))
    assert _is_throttling(RuntimeError("got 429 from server"))
    assert _is_throttling(RuntimeError("Throttling occurred"))
    assert not _is_throttling(RuntimeError("ordinary"))


def test_retry_with_jitter_recovers_then_returns():
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        if calls["n"] < 2:
            raise _ThrottlingException("Throttling")
        return "ok"

    out = _retry_with_jitter(fn, max_attempts=3, base_delay=0.0,
                             sleep=lambda *_: None, rand=lambda: 0.0)
    assert out == "ok"
    assert calls["n"] == 2


def test_retry_with_jitter_terminal_raises():
    def fn():
        raise _ThrottlingException("Throttling")
    with pytest.raises(_ThrottlingException):
        _retry_with_jitter(fn, max_attempts=2, base_delay=0.0,
                           sleep=lambda *_: None, rand=lambda: 0.0)


def test_retry_with_jitter_non_throttling_propagates_immediately():
    def fn():
        raise ValueError("unrelated")
    with pytest.raises(ValueError):
        _retry_with_jitter(fn, max_attempts=3, base_delay=0.0,
                           sleep=lambda *_: None)


# ---------------------------------------------------------------- scanner

def _scanner_with_all(monkeypatch, *, lambda_client=None, bedrock_client=None,
                     ct_client=None, ecs_client=None, eks_client=None):
    res = _StubResolver()
    res.clients["aws:lambda"] = lambda_client or _build_lambda_client()
    res.clients["aws:bedrock"] = bedrock_client or _build_bedrock_client()
    res.clients["aws:cloudtrail"] = ct_client or _build_cloudtrail_client()
    res.clients["aws:ecs"] = ecs_client or _build_ecs_client()
    res.clients["aws:eks"] = eks_client or _build_eks_client()
    bucket = _fast_bucket(monkeypatch)
    return AwsCloudScanner(res, "tenant-a", regions=("us-east-1",), rate_limit=bucket)


def test_full_scan_returns_agents_and_tags_observations(monkeypatch):
    scanner = _scanner_with_all(monkeypatch)
    agents = scanner.scan("env-1")
    assert agents, "expected at least one DiscoveredAgent"
    surfaces = {a.metadata["observation"]["surface"] for a in agents}
    assert {"lambda", "bedrock_models", "bedrock_invoke", "ecs", "eks_cluster"} <= surfaces
    # Each agent carries tenant_id and environment_id.
    for a in agents:
        assert a.metadata["tenant_id"] == "tenant-a"
        assert a.metadata["environment_id"] == "env-1"
        assert a.source_provider == "cloud_aws"
    assert scanner.provider_name == "cloud_aws"
    assert scanner.partial_reasons == ()


def test_lambda_pagination_combines_pages(monkeypatch):
    scanner = _scanner_with_all(monkeypatch)
    agents = scanner.scan("env-1")
    lambdas = [a for a in agents if a.metadata["observation"]["surface"] == "lambda"]
    # Only the OPENAI-keyed function qualifies.
    assert len(lambdas) == 1
    assert "OPENAI_API_KEY" in lambdas[0].metadata["observation"]["env_var_names"]


def test_bedrock_empty_yields_no_agent(monkeypatch):
    scanner = _scanner_with_all(monkeypatch, bedrock_client=_build_bedrock_client(empty=True))
    agents = scanner.scan("env-1")
    surfaces = {a.metadata["observation"]["surface"] for a in agents}
    assert "bedrock_models" not in surfaces


def test_cloudtrail_dedups_principals(monkeypatch):
    scanner = _scanner_with_all(monkeypatch)
    agents = scanner.scan("env-1")
    ct = [a for a in agents if a.metadata["observation"]["surface"] == "bedrock_invoke"]
    assert len(ct) == 2  # alice + bob (alice appeared twice in fixture)


def test_ecs_skips_taskdef_without_ai_signals(monkeypatch):
    res = _StubResolver()
    res.clients["aws:lambda"] = _build_lambda_client()
    res.clients["aws:bedrock"] = _build_bedrock_client()
    res.clients["aws:cloudtrail"] = _build_cloudtrail_client()
    res.clients["aws:eks"] = _build_eks_client()
    # Build ECS client whose taskdef has no AI markers.
    paginator = MagicMock()
    paginator.paginate.return_value = [{"taskDefinitionArns": ["arn:plain"]}]
    ecs = MagicMock()
    ecs.get_paginator.return_value = paginator
    ecs.describe_task_definition.return_value = {
        "taskDefinition": {
            "containerDefinitions": [
                {"image": "nginx", "environment": [{"name": "DB_URL"}]}
            ]
        }
    }
    res.clients["aws:ecs"] = ecs
    bucket = _fast_bucket(monkeypatch)
    scanner = AwsCloudScanner(res, "tenant-a", regions=("us-east-1",), rate_limit=bucket)
    agents = scanner.scan("env-1")
    assert not any(a.metadata["observation"]["surface"] == "ecs" for a in agents)


def test_throttling_terminal_records_partial_reason(monkeypatch):
    res = _StubResolver()
    bedrock = MagicMock()
    bedrock.list_foundation_models.side_effect = _ThrottlingException("Throttling")
    res.clients["aws:bedrock"] = bedrock
    res.clients["aws:lambda"] = _build_lambda_client()
    res.clients["aws:cloudtrail"] = _build_cloudtrail_client()
    res.clients["aws:ecs"] = _build_ecs_client()
    res.clients["aws:eks"] = _build_eks_client()
    bucket = _fast_bucket(monkeypatch)
    scanner = AwsCloudScanner(res, "tenant-a", regions=("us-east-1",), rate_limit=bucket)
    scanner.scan("env-1")
    assert any("rate_limited:bedrock" in r for r in scanner.partial_reasons)


def test_lambda_failure_records_partial(monkeypatch):
    res = _StubResolver()
    lam = MagicMock()
    lam.get_paginator.side_effect = _ThrottlingException("Throttling")
    res.clients["aws:lambda"] = lam
    res.clients["aws:bedrock"] = _build_bedrock_client()
    res.clients["aws:cloudtrail"] = _build_cloudtrail_client()
    res.clients["aws:ecs"] = _build_ecs_client()
    res.clients["aws:eks"] = _build_eks_client()
    bucket = _fast_bucket(monkeypatch)
    s = AwsCloudScanner(res, "t", regions=("us-east-1",), rate_limit=bucket)
    s.scan("env-1")
    assert any("rate_limited:lambda" in r for r in s.partial_reasons)


def test_each_surface_failure_records_partial(monkeypatch):
    """Force each non-Lambda surface to fail in isolation."""
    base = lambda: _StubResolver()
    bucket = _fast_bucket(monkeypatch)

    # CloudTrail failure
    res = base()
    res.clients["aws:lambda"] = _build_lambda_client()
    res.clients["aws:bedrock"] = _build_bedrock_client()
    ct = MagicMock()
    ct.get_paginator.side_effect = _ThrottlingException("Throttling")
    res.clients["aws:cloudtrail"] = ct
    res.clients["aws:ecs"] = _build_ecs_client()
    res.clients["aws:eks"] = _build_eks_client()
    s = AwsCloudScanner(res, "t", regions=("us-east-1",), rate_limit=bucket)
    s.scan("env-1")
    assert any("cloudtrail" in r for r in s.partial_reasons)

    # ECS failure
    res = base()
    res.clients["aws:lambda"] = _build_lambda_client()
    res.clients["aws:bedrock"] = _build_bedrock_client()
    res.clients["aws:cloudtrail"] = _build_cloudtrail_client()
    ecs = MagicMock()
    ecs.get_paginator.side_effect = _ThrottlingException("Throttling")
    res.clients["aws:ecs"] = ecs
    res.clients["aws:eks"] = _build_eks_client()
    s = AwsCloudScanner(res, "t", regions=("us-east-1",), rate_limit=bucket)
    s.scan("env-1")
    assert any("ecs" in r for r in s.partial_reasons)

    # EKS failure
    res = base()
    res.clients["aws:lambda"] = _build_lambda_client()
    res.clients["aws:bedrock"] = _build_bedrock_client()
    res.clients["aws:cloudtrail"] = _build_cloudtrail_client()
    res.clients["aws:ecs"] = _build_ecs_client()
    eks = MagicMock()
    eks.get_paginator.side_effect = _ThrottlingException("Throttling")
    res.clients["aws:eks"] = eks
    s = AwsCloudScanner(res, "t", regions=("us-east-1",), rate_limit=bucket)
    s.scan("env-1")
    assert any("eks" in r for r in s.partial_reasons)


def test_no_secret_leak_in_persisted_jsonl(tmp_path, monkeypatch):
    scanner = _scanner_with_all(monkeypatch)
    agents = scanner.scan("env-1")
    write_inventory("tenant-a", agents, root=tmp_path)
    blob = (tmp_path / "tenant-a" / "discovery" / "inventory.jsonl").read_text()
    # The fixture used the literal string "REDACTED" as a placeholder for env-var values.
    # Even though it's not a real secret, the scanner MUST not write it into the inventory:
    # only env-var NAMES are persisted.
    assert "REDACTED" not in blob


def test_tenant_isolation_cross_read_rejected(tmp_path, monkeypatch):
    scanner = _scanner_with_all(monkeypatch)
    agents = scanner.scan("env-1")
    write_inventory("tenant-a", agents, root=tmp_path)
    # latest.json never written here; we test that read_latest_diff returns None
    # for the OTHER tenant rather than reading tenant-a's data.
    assert read_latest_diff("tenant-b", root=tmp_path) is None
    # Direct attempt to access via traversal token is rejected upstream.
    with pytest.raises(TenantIsolationError):
        write_inventory("../other", agents, root=tmp_path)


def test_default_rate_limit_used_when_none(monkeypatch):
    res = _StubResolver()
    res.clients["aws:lambda"] = _build_lambda_client()
    res.clients["aws:bedrock"] = _build_bedrock_client()
    res.clients["aws:cloudtrail"] = _build_cloudtrail_client()
    res.clients["aws:ecs"] = _build_ecs_client()
    res.clients["aws:eks"] = _build_eks_client()
    monkeypatch.setattr(aws_mod.time, "sleep", lambda *_: None)
    s = AwsCloudScanner(res, "t", regions=("us-east-1",))  # no bucket
    s.scan("env-1")  # should not raise
    assert s.partial_reasons == ()
