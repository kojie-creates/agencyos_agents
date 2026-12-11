"""Tests for runtime.discovery.scanners.cloud.iam (WQ-UNI-3212).

Strict 100% coverage. ZERO live network — all SDK calls mocked.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.discovery.agent_registry import AgentRegistry
from src.protocols.runtime.discovery.scanners.cloud.auth import CloudCredentialResolver
from src.protocols.runtime.discovery.scanners.cloud.iam import (
    AwsIamCapabilityProvider,
    AzureIamCapabilityProvider,
    GcpIamCapabilityProvider,
    IamCapabilityOrchestrator,
    _azure_match,
    _azure_principal_kind,
    _azure_subscription,
    _gcp_member_kind,
    _gcp_project_id,
)
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _fast_bucket() -> TokenBucket:
    """A bucket that never sleeps in tests (huge burst)."""
    sleeps: list[float] = []
    return TokenBucket(
        rate_per_second=1000.0,
        burst=1000,
        clock=lambda: 0.0,
        sleep=sleeps.append,
    )


_TEST_CONFIG = {
    "tenant-a": {
        "aws": {"access_key_id": "AK", "secret_access_key": "SK"},
        "gcp": {
            "audience": "//iam.googleapis.com/x",
            "service_account_email": "x@y",
            "project_id": "proj-a",
        },
        "azure": {
            "managed_identity": True,
            "subscription_id": "sub-a",
        },
    },
    "tenant-b": {
        "aws": {"access_key_id": "AK2", "secret_access_key": "SK2"},
    },
}


# --------------------------------------------------------------------------- #
# AWS
# --------------------------------------------------------------------------- #

class TestAwsIamCapabilityProvider:

    def _resolver_with_client(self, client: MagicMock) -> CloudCredentialResolver:
        r = CloudCredentialResolver(_TEST_CONFIG)
        r.client = MagicMock(return_value=client)  # type: ignore[method-assign]
        return r

    def test_emits_armed_user_and_role(self):
        client = MagicMock()
        client.list_users.return_value = {
            "Users": [{"Arn": "arn:aws:iam::1:user/u1", "UserName": "u1"}],
        }
        client.list_roles.return_value = {
            "Roles": [{"Arn": "arn:aws:iam::1:role/r1", "RoleName": "r1"}],
        }

        def _sim(**kwargs):
            arn = kwargs["PolicySourceArn"]
            if "user/u1" in arn:
                return {
                    "EvaluationResults": [
                        {"EvalActionName": "bedrock:InvokeModel",
                         "EvalDecision": "allowed"},
                        {"EvalActionName": "sagemaker:InvokeEndpoint",
                         "EvalDecision": "implicitDeny"},
                    ],
                }
            return {
                "EvaluationResults": [
                    {"EvalActionName": "sagemaker:InvokeEndpoint",
                     "EvalDecision": "allowed"},
                ],
            }
        client.simulate_principal_policy.side_effect = _sim

        provider = AwsIamCapabilityProvider(
            self._resolver_with_client(client), bucket=_fast_bucket(),
        )
        agents = provider.scan("tenant-a", "scan-1")
        assert len(agents) == 2
        u = next(a for a in agents if a.metadata["principal_kind"] == "user")
        r = next(a for a in agents if a.metadata["principal_kind"] == "role")
        assert u.agent_id == "iam_principal:aws:arn:aws:iam::1:user/u1"
        assert u.metadata["armed_permissions"] == ["bedrock:InvokeModel"]
        assert r.metadata["armed_permissions"] == ["sagemaker:InvokeEndpoint"]
        assert u.metadata["evidence_kind"] == "iam_capability_v1"
        assert u.metadata["registered"] is False
        assert u.metadata["tenant_id"] == "tenant-a"
        assert u.metadata["scan_id"] == "scan-1"

    def test_skips_principal_with_no_allowed_actions(self):
        client = MagicMock()
        client.list_users.return_value = {
            "Users": [{"Arn": "arn:aws:iam::1:user/u1", "UserName": "u1"}],
        }
        client.list_roles.return_value = {"Roles": []}
        client.simulate_principal_policy.return_value = {
            "EvaluationResults": [
                {"EvalActionName": "bedrock:InvokeModel",
                 "EvalDecision": "explicitDeny"},
            ],
        }
        provider = AwsIamCapabilityProvider(
            self._resolver_with_client(client), bucket=_fast_bucket(),
        )
        assert provider.scan("tenant-a", "s") == ()

    def test_skips_results_without_action_name(self):
        client = MagicMock()
        client.list_users.return_value = {
            "Users": [{"Arn": "arn:aws:iam::1:user/u1", "UserName": "u1"}],
        }
        client.list_roles.return_value = {"Roles": []}
        # 'allowed' but no EvalActionName → must be ignored.
        client.simulate_principal_policy.return_value = {
            "EvaluationResults": [{"EvalDecision": "allowed"}],
        }
        provider = AwsIamCapabilityProvider(
            self._resolver_with_client(client), bucket=_fast_bucket(),
        )
        assert provider.scan("tenant-a", "s") == ()

    def test_default_bucket_used_when_none(self):
        provider = AwsIamCapabilityProvider(
            CloudCredentialResolver(_TEST_CONFIG),
        )
        # Bucket selected from defaults; just confirm the attribute is set.
        assert provider._bucket.tokens > 0


# --------------------------------------------------------------------------- #
# GCP
# --------------------------------------------------------------------------- #

class TestGcpIamCapabilityProvider:

    def _build(self, rm_policy_bindings, role_perms_map):
        rm = MagicMock()
        rm.get_iam_policy.return_value = SimpleNamespace(
            bindings=rm_policy_bindings,
        )

        iam_admin = MagicMock()

        def _get_role(name):
            return SimpleNamespace(
                included_permissions=role_perms_map.get(name, []),
            )
        iam_admin.get_role.side_effect = lambda name: _get_role(name)

        resolver = CloudCredentialResolver(_TEST_CONFIG)
        # Two .client() calls: rm first, then iam_admin
        resolver.client = MagicMock(side_effect=[rm, iam_admin])  # type: ignore[method-assign]
        return resolver, rm, iam_admin

    def test_predefined_role_expansion_and_member_kinds(self):
        bindings = [
            SimpleNamespace(
                role="roles/aiplatform.user",
                members=[
                    "user:alice@example.com",
                    "serviceAccount:sa@p.iam.gserviceaccount.com",
                    "group:eng@example.com",
                    "domain:example.com",
                ],
            ),
            SimpleNamespace(
                role="roles/storage.viewer",
                members=["user:alice@example.com"],  # no AI perms
            ),
        ]
        role_perms = {
            "roles/aiplatform.user": [
                "aiplatform.endpoints.predict",
                "aiplatform.something.else",
            ],
            "roles/storage.viewer": ["storage.objects.get"],
        }
        resolver, rm, iam_admin = self._build(bindings, role_perms)
        provider = GcpIamCapabilityProvider(resolver, bucket=_fast_bucket())
        agents = provider.scan("tenant-a", "scan-g")

        # 4 members all armed via aiplatform.user binding (storage doesn't add)
        kinds = {a.metadata["principal_kind"] for a in agents}
        assert kinds == {"user", "service_account", "group"}
        # domain: prefix falls through to "user" default
        domain_agent = next(
            a for a in agents if a.metadata["principal_id"].startswith("domain:")
        )
        assert domain_agent.metadata["principal_kind"] == "user"
        for a in agents:
            assert "aiplatform.endpoints.predict" in a.metadata["armed_permissions"]
            assert a.metadata["granting_role_ids"] == ["roles/aiplatform.user"]
        rm.get_iam_policy.assert_called_once_with(resource="projects/proj-a")

    def test_dict_shape_bindings_and_role(self):
        bindings = [
            {"role": "projects/p/roles/custom",
             "members": ["user:a@b"]},
        ]
        role_perms = {"projects/p/roles/custom": ["ml.models.predict"]}
        rm = MagicMock()
        rm.get_iam_policy.return_value = SimpleNamespace(bindings=bindings)
        iam_admin = MagicMock()
        iam_admin.get_role.return_value = {
            "included_permissions": role_perms["projects/p/roles/custom"],
        }
        resolver = CloudCredentialResolver(_TEST_CONFIG)
        resolver.client = MagicMock(side_effect=[rm, iam_admin])  # type: ignore[method-assign]
        provider = GcpIamCapabilityProvider(resolver, bucket=_fast_bucket())
        agents = provider.scan("tenant-a", "s")
        assert len(agents) == 1
        assert agents[0].metadata["armed_permissions"] == ["ml.models.predict"]

    def test_skips_binding_without_role(self):
        bindings = [SimpleNamespace(role=None, members=["user:a@b"])]
        resolver, rm, iam_admin = self._build(bindings, {})
        provider = GcpIamCapabilityProvider(resolver, bucket=_fast_bucket())
        assert provider.scan("tenant-a", "s") == ()

    def test_skips_unarmed_members(self):
        bindings = [SimpleNamespace(role="roles/x", members=["user:a@b"])]
        role_perms = {"roles/x": ["other.perm"]}
        resolver, rm, iam_admin = self._build(bindings, role_perms)
        provider = GcpIamCapabilityProvider(resolver, bucket=_fast_bucket())
        assert provider.scan("tenant-a", "s") == ()

    def test_role_with_dict_no_included_permissions(self):
        bindings = [SimpleNamespace(role="roles/x", members=["user:a@b"])]
        rm = MagicMock()
        rm.get_iam_policy.return_value = SimpleNamespace(bindings=bindings)
        iam_admin = MagicMock()
        iam_admin.get_role.return_value = {}  # dict with no included_permissions
        resolver = CloudCredentialResolver(_TEST_CONFIG)
        resolver.client = MagicMock(side_effect=[rm, iam_admin])  # type: ignore[method-assign]
        provider = GcpIamCapabilityProvider(resolver, bucket=_fast_bucket())
        assert provider.scan("tenant-a", "s") == ()

    def test_default_bucket_used_when_none(self):
        provider = GcpIamCapabilityProvider(
            CloudCredentialResolver(_TEST_CONFIG),
        )
        assert provider._bucket.tokens > 0


def test_gcp_project_id_missing_raises():
    cfg = {"t": {"gcp": {}}}
    r = CloudCredentialResolver(cfg)
    with pytest.raises(ValueError, match="project_id"):
        _gcp_project_id(r, "t")


def test_gcp_member_kind_branches():
    assert _gcp_member_kind("user:a") == "user"
    assert _gcp_member_kind("serviceAccount:a") == "service_account"
    assert _gcp_member_kind("group:a") == "group"
    assert _gcp_member_kind("domain:example.com") == "user"


# --------------------------------------------------------------------------- #
# Azure
# --------------------------------------------------------------------------- #

class TestAzureIamCapabilityProvider:

    def _resolver(self, client):
        r = CloudCredentialResolver(_TEST_CONFIG)
        r.client = MagicMock(return_value=client)  # type: ignore[method-assign]
        return r

    def test_dataaction_with_notactions_subtraction(self):
        # Role grants Microsoft.CognitiveServices/* but explicitly subtracts
        # the listKeys/action target — only the OpenAI inference target survives.
        permissions = [SimpleNamespace(
            actions=[],
            data_actions=[
                "Microsoft.CognitiveServices/accounts/OpenAI/deployments/d/inference/x",
                "Microsoft.CognitiveServices/foo",
            ],
            not_actions=[],
            not_data_actions=[
                "Microsoft.CognitiveServices/accounts/*/listKeys/action",
            ],
        )]
        role_def = SimpleNamespace(permissions=permissions)
        assignment = SimpleNamespace(
            principal_id="00000000-0000-0000-0000-000000000001",
            role_definition_id="/sub/role-1",
            principal_type="ServicePrincipal",
        )
        client = MagicMock()
        client.role_assignments.list_for_subscription.return_value = [assignment]
        client.role_definitions.get_by_id.return_value = role_def
        provider = AzureIamCapabilityProvider(
            self._resolver(client), bucket=_fast_bucket(),
        )
        agents = provider.scan("tenant-a", "scan-z")
        assert len(agents) == 1
        a = agents[0]
        assert a.metadata["principal_kind"] == "service_principal"
        # listKeys target was subtracted; OpenAI/inference + broad-match remain
        armed = a.metadata["armed_permissions"]
        assert (
            "Microsoft.CognitiveServices/accounts/OpenAI/deployments/*/inference/*"
            in armed
        )
        assert (
            "Microsoft.CognitiveServices/accounts/*/listKeys/action" not in armed
        )

    def test_role_def_cached_across_assignments(self):
        permissions = [SimpleNamespace(
            actions=["Microsoft.CognitiveServices/accounts/foo/listKeys/action"],
            data_actions=[],
            not_actions=[],
            not_data_actions=[],
        )]
        role_def = SimpleNamespace(permissions=permissions)
        a1 = SimpleNamespace(
            principal_id="p1", role_definition_id="rdef-1",
            principal_type="User",
        )
        a2 = SimpleNamespace(
            principal_id="p2", role_definition_id="rdef-1",
            principal_type="Group",
        )
        client = MagicMock()
        client.role_assignments.list_for_subscription.return_value = [a1, a2]
        client.role_definitions.get_by_id.return_value = role_def
        provider = AzureIamCapabilityProvider(
            self._resolver(client), bucket=_fast_bucket(),
        )
        agents = provider.scan("tenant-a", "s")
        assert len(agents) == 2
        # Cache: role_definitions.get_by_id called once even with two assignments
        assert client.role_definitions.get_by_id.call_count == 1
        kinds = {a.metadata["principal_kind"] for a in agents}
        assert kinds == {"user", "group"}

    def test_skips_assignment_missing_principal_or_role(self):
        a_bad1 = SimpleNamespace(
            principal_id=None, role_definition_id="r", principal_type="User",
        )
        a_bad2 = SimpleNamespace(
            principal_id="p", role_definition_id=None, principal_type="User",
        )
        client = MagicMock()
        client.role_assignments.list_for_subscription.return_value = [
            a_bad1, a_bad2,
        ]
        provider = AzureIamCapabilityProvider(
            self._resolver(client), bucket=_fast_bucket(),
        )
        assert provider.scan("tenant-a", "s") == ()

    def test_skips_when_no_armed_after_subtraction(self):
        permissions = [SimpleNamespace(
            actions=["Microsoft.CognitiveServices/accounts/x/listKeys/action"],
            data_actions=[],
            not_actions=["Microsoft.CognitiveServices/accounts/*/listKeys/action"],
            not_data_actions=[],
        )]
        role_def = SimpleNamespace(permissions=permissions)
        assignment = SimpleNamespace(
            principal_id="p", role_definition_id="r", principal_type="User",
        )
        client = MagicMock()
        client.role_assignments.list_for_subscription.return_value = [assignment]
        client.role_definitions.get_by_id.return_value = role_def
        provider = AzureIamCapabilityProvider(
            self._resolver(client), bucket=_fast_bucket(),
        )
        assert provider.scan("tenant-a", "s") == ()

    def test_role_def_with_no_permissions_attr(self):
        role_def = SimpleNamespace(permissions=None)
        assignment = SimpleNamespace(
            principal_id="p", role_definition_id="r", principal_type="User",
        )
        client = MagicMock()
        client.role_assignments.list_for_subscription.return_value = [assignment]
        client.role_definitions.get_by_id.return_value = role_def
        provider = AzureIamCapabilityProvider(
            self._resolver(client), bucket=_fast_bucket(),
        )
        assert provider.scan("tenant-a", "s") == ()

    def test_default_bucket_used_when_none(self):
        provider = AzureIamCapabilityProvider(
            CloudCredentialResolver(_TEST_CONFIG),
        )
        assert provider._bucket.tokens > 0


def test_azure_subscription_missing_raises():
    cfg = {"t": {"azure": {"managed_identity": True}}}
    r = CloudCredentialResolver(cfg)
    with pytest.raises(ValueError, match="subscription_id"):
        _azure_subscription(r, "t")


def test_azure_principal_kind_branches():
    assert _azure_principal_kind("User") == "user"
    assert _azure_principal_kind("ServicePrincipal") == "service_principal"
    assert _azure_principal_kind("Group") == "group"
    assert _azure_principal_kind(None) == "user"
    assert _azure_principal_kind("Unknown") == "user"


def test_azure_match_no_hit():
    assert _azure_match(["totally.unrelated"], ["other.target"]) == set()


# --------------------------------------------------------------------------- #
# Orchestrator
# --------------------------------------------------------------------------- #

class _StubProvider:
    def __init__(self, cloud, agents):
        self.cloud = cloud
        self._agents = agents
        self.calls: list[tuple[str, str]] = []

    def scan(self, tenant_id, scan_id):
        self.calls.append((tenant_id, scan_id))
        return tuple(self._agents)


def _agent(cloud: str, principal_id: str, tenant_id: str = "tenant-a") -> "DiscoveredAgent":
    from src.protocols.runtime.discovery.schema import DiscoveredAgent
    return DiscoveredAgent(
        agent_id=f"iam_principal:{cloud}:{principal_id}",
        agent_name=principal_id,
        agent_type="iam_principal",
        discovered_at="2026-05-08T00:00:00+00:00",
        source_provider="iam_capability",
        endpoint=None,
        metadata={
            "cloud": cloud,
            "principal_id": principal_id,
            "principal_kind": "user",
            "armed_permissions": ["x"],
            "granting_role_ids": [],
            "registered": False,
            "tenant_id": tenant_id,
            "scan_id": "scan-o",
            "evidence_kind": "iam_capability_v1",
        },
    )


class TestIamCapabilityOrchestrator:

    def test_filters_registered_emits_unregistered_persists(self, tmp_path: Path):
        a1 = _agent("aws", "arn:1")
        a2 = _agent("aws", "arn:2")
        # Witness log: register a1 only.
        log = tmp_path / "witness.jsonl"
        log.write_text(
            json.dumps({
                "kind": "agent.registered",
                "tenant_id": "tenant-a",
                "agent_id": a1.agent_id,
                "agent_name": "n",
                "agent_type": "iam_principal",
                "emitted_at": "t",
            }) + "\n",
            encoding="utf-8",
        )
        registry = AgentRegistry(log)
        bridge = MagicMock()

        provider = _StubProvider("aws", [a1, a2])
        state_root = tmp_path / "state"
        orch = IamCapabilityOrchestrator(
            providers=(provider,),
            registry=registry,
            bridge=bridge,
            state_root=state_root,
        )
        out = orch.run("tenant-a", "scan-o")
        assert tuple(a.agent_id for a in out) == (a2.agent_id,)
        bridge.publish.assert_called_once()
        assert bridge.publish.call_args.args[0].agent_id == a2.agent_id

        inv = state_root / "tenant-a" / "discovery" / "iam_capability" / "aws" / "inventory.json"
        payload = json.loads(inv.read_text(encoding="utf-8"))
        assert payload["tenant_id"] == "tenant-a"
        assert payload["cloud"] == "aws"
        assert len(payload["agents"]) == 1
        assert payload["agents"][0]["agent_id"] == a2.agent_id

    def test_cross_tenant_path_isolation(self, tmp_path: Path):
        a1 = _agent("aws", "arn:9", tenant_id="tenant-a")
        log = tmp_path / "w.jsonl"
        log.write_text("", encoding="utf-8")
        registry = AgentRegistry(log)
        provider = _StubProvider("aws", [a1])
        state_root = tmp_path / "state"
        orch = IamCapabilityOrchestrator(
            providers=(provider,),
            registry=registry,
            bridge=MagicMock(),
            state_root=state_root,
        )
        orch.run("tenant-a", "s")
        # tenant-b path was never written
        other = state_root / "tenant-b" / "discovery" / "iam_capability" / "aws" / "inventory.json"
        assert not other.exists()
        ours = state_root / "tenant-a" / "discovery" / "iam_capability" / "aws" / "inventory.json"
        assert ours.exists()

    def test_atomic_write_cleanup_on_failure(self, tmp_path: Path, monkeypatch):
        a = _agent("aws", "arn:7")
        log = tmp_path / "w.jsonl"
        log.write_text("", encoding="utf-8")
        registry = AgentRegistry(log)
        provider = _StubProvider("aws", [a])
        state_root = tmp_path / "state"

        # Force os.replace to blow up so the cleanup branch runs.
        from src.protocols.runtime.discovery.scanners.cloud import iam as iam_mod
        original_replace = os.replace

        def _boom(*args, **kwargs):
            raise RuntimeError("replace failed")
        monkeypatch.setattr(iam_mod.os, "replace", _boom)

        orch = IamCapabilityOrchestrator(
            providers=(provider,),
            registry=registry,
            bridge=MagicMock(),
            state_root=state_root,
        )
        with pytest.raises(RuntimeError, match="replace failed"):
            orch.run("tenant-a", "s")
        # No leftover tmp file in target directory.
        target_dir = state_root / "tenant-a" / "discovery" / "iam_capability" / "aws"
        leftover = [p for p in target_dir.iterdir() if p.name.startswith("inv_")]
        assert leftover == []

        # Restore replace + sanity (so test isolation is clean).
        monkeypatch.setattr(iam_mod.os, "replace", original_replace)

    def test_atomic_write_cleanup_swallows_unlink_error(
        self, tmp_path: Path, monkeypatch,
    ):
        a = _agent("aws", "arn:8")
        log = tmp_path / "w.jsonl"
        log.write_text("", encoding="utf-8")
        registry = AgentRegistry(log)
        provider = _StubProvider("aws", [a])
        state_root = tmp_path / "state"

        from src.protocols.runtime.discovery.scanners.cloud import iam as iam_mod

        def _boom_replace(*args, **kwargs):
            raise RuntimeError("replace failed")

        def _boom_unlink(*args, **kwargs):
            raise OSError("unlink failed")

        monkeypatch.setattr(iam_mod.os, "replace", _boom_replace)
        monkeypatch.setattr(iam_mod.os, "unlink", _boom_unlink)

        orch = IamCapabilityOrchestrator(
            providers=(provider,),
            registry=registry,
            bridge=MagicMock(),
            state_root=state_root,
        )
        # Both errors swallow → we still see the original RuntimeError.
        with pytest.raises(RuntimeError, match="replace failed"):
            orch.run("tenant-a", "s")

    def test_multi_cloud_persistence(self, tmp_path: Path):
        a_aws = _agent("aws", "arn:1")
        a_gcp = _agent("gcp", "user:x@y")
        log = tmp_path / "w.jsonl"
        log.write_text("", encoding="utf-8")
        registry = AgentRegistry(log)
        bridge = MagicMock()
        providers = (
            _StubProvider("aws", [a_aws]),
            _StubProvider("gcp", [a_gcp]),
        )
        state_root = tmp_path / "state"
        orch = IamCapabilityOrchestrator(
            providers=providers,
            registry=registry,
            bridge=bridge,
            state_root=state_root,
        )
        out = orch.run("tenant-a", "scan-o")
        assert {a.metadata["cloud"] for a in out} == {"aws", "gcp"}
        for cloud in ("aws", "gcp"):
            inv = state_root / "tenant-a" / "discovery" / "iam_capability" / cloud / "inventory.json"
            assert inv.exists()
        assert bridge.publish.call_count == 2
