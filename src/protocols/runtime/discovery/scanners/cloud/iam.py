"""
Cloud IAM capability lookup (WQ-UNI-3212).

Three providers + orchestrator that enumerate cloud IAM principals holding
effective permissions to invoke LLM endpoints, cross-reference the
AgentRegistry, and emit DiscoveredAgent records (via an injected
witness-bridge publisher) for principals that are armed but unregistered.

Compliance framing
------------------
- SOC 2 CC6.1 (least-privilege): authoritative list of identities with
  armed AI-invocation capability for periodic access review.
- EU AI Act Art 26 (deployer due-diligence): which principals can invoke
  deployed AI systems.

Reuse
-----
- ``CloudCredentialResolver`` — auth (extended additively for new services).
- ``TokenBucket`` / ``default_bucket`` — per-cloud rate gating.
- ``DiscoveredAgent`` — output schema (NO new dataclass).
- ``AgentRegistry.list_registered`` — registration cross-reference.

Read-only IAM API surface only. ZERO Create/Update/Delete/Attach calls.
"""

from __future__ import annotations

import fnmatch
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Protocol

from src.protocols.runtime.discovery.agent_registry import AgentRegistry
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.scanners.cloud.auth import CloudCredentialResolver
from src.protocols.runtime.discovery.scanners.cloud.iam_targets import (
    AWS_TARGETS,
    AZURE_TARGETS,
    GCP_TARGETS,
)
from src.protocols.runtime.discovery.scanners.cloud.rate_limit import TokenBucket, default_bucket


SOURCE_PROVIDER = "iam_capability"
EVIDENCE_KIND = "iam_capability_v1"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class _BridgePublisher(Protocol):
    """Duck-typed witness-bridge publisher.

    The orchestrator calls ``publish(agent)`` for each unregistered armed
    principal. Tests inject a ``MagicMock``; in production the caller
    supplies an object whose ``publish`` routes to the witness emitter.
    Kept as a Protocol because design §13 forbids modifying ``WitnessBridge``
    and forbids new event kinds.
    """

    def publish(self, agent: DiscoveredAgent) -> Any: ...


# --------------------------------------------------------------------------- #
# AWS provider
# --------------------------------------------------------------------------- #

class AwsIamCapabilityProvider:
    """AWS IAM capability provider.

    Enumerates users + roles, then resolves effective capability via
    ``iam:SimulatePrincipalPolicy`` against the canonical AWS_TARGETS set.
    """

    cloud = "aws"

    def __init__(
        self,
        resolver: CloudCredentialResolver,
        bucket: TokenBucket | None = None,
    ) -> None:
        self._resolver = resolver
        self._bucket = bucket or default_bucket("aws")

    def scan(self, tenant_id: str, scan_id: str) -> tuple[DiscoveredAgent, ...]:
        client = self._resolver.client(tenant_id, "aws", "iam")

        principals: list[tuple[str, str, str]] = []  # (arn, name, kind)

        self._bucket.acquire()
        users_resp = client.list_users()
        for u in users_resp.get("Users", ()):
            principals.append((u["Arn"], u.get("UserName", u["Arn"]), "user"))

        self._bucket.acquire()
        roles_resp = client.list_roles()
        for r in roles_resp.get("Roles", ()):
            principals.append((r["Arn"], r.get("RoleName", r["Arn"]), "role"))

        out: list[DiscoveredAgent] = []
        for arn, name, kind in principals:
            self._bucket.acquire()
            sim = client.simulate_principal_policy(
                PolicySourceArn=arn,
                ActionNames=list(AWS_TARGETS),
            )
            allowed: list[str] = []
            for er in sim.get("EvaluationResults", ()):
                if er.get("EvalDecision") == "allowed":
                    action = er.get("EvalActionName")
                    if action:
                        allowed.append(action)
            if not allowed:
                continue
            out.append(
                DiscoveredAgent(
                    agent_id=f"iam_principal:aws:{arn}",
                    agent_name=name,
                    agent_type="iam_principal",
                    discovered_at=_now_iso(),
                    source_provider=SOURCE_PROVIDER,
                    endpoint=None,
                    metadata={
                        "cloud": "aws",
                        "principal_id": arn,
                        "principal_kind": kind,
                        "armed_permissions": sorted(set(allowed)),
                        "granting_role_ids": [],
                        "registered": False,
                        "tenant_id": tenant_id,
                        "scan_id": scan_id,
                        "evidence_kind": EVIDENCE_KIND,
                    },
                )
            )
        return tuple(out)


# --------------------------------------------------------------------------- #
# GCP provider
# --------------------------------------------------------------------------- #

def _gcp_member_kind(member: str) -> str:
    if member.startswith("user:"):
        return "user"
    if member.startswith("serviceAccount:"):
        return "service_account"
    if member.startswith("group:"):
        return "group"
    return "user"


def _gcp_project_id(resolver: CloudCredentialResolver, tenant_id: str) -> str:
    cfg = resolver._config.get(tenant_id, {}).get("gcp", {})
    project = cfg.get("project_id")
    if not project:
        raise ValueError(
            f"no gcp.project_id configured for tenant_id={tenant_id!r}"
        )
    return project


class GcpIamCapabilityProvider:
    """GCP IAM capability provider.

    Reads project-scope IAM policy; expands each unique role via
    ``IAMClient.get_role`` and intersects ``includedPermissions`` with
    GCP_TARGETS.
    """

    cloud = "gcp"

    def __init__(
        self,
        resolver: CloudCredentialResolver,
        bucket: TokenBucket | None = None,
    ) -> None:
        self._resolver = resolver
        self._bucket = bucket or default_bucket("gcp")

    def scan(self, tenant_id: str, scan_id: str) -> tuple[DiscoveredAgent, ...]:
        project_id = _gcp_project_id(self._resolver, tenant_id)
        rm = self._resolver.client(tenant_id, "gcp", "resource_manager")
        iam_admin = self._resolver.client(tenant_id, "gcp", "iam_admin")

        self._bucket.acquire()
        policy = rm.get_iam_policy(resource=f"projects/{project_id}")

        bindings = getattr(policy, "bindings", [])

        role_to_perms: dict[str, set[str]] = {}
        member_to_roles: dict[str, set[str]] = {}

        for b in bindings:
            role = getattr(b, "role", None) or (
                b.get("role") if isinstance(b, dict) else None
            )
            members = getattr(b, "members", None) or (
                b.get("members") if isinstance(b, dict) else ()
            ) or ()
            if not role:
                continue
            if role not in role_to_perms:
                self._bucket.acquire()
                role_obj = iam_admin.get_role(name=role)
                included = getattr(role_obj, "included_permissions", None)
                if included is None and isinstance(role_obj, dict):
                    included = role_obj.get("included_permissions", ())
                role_to_perms[role] = set(included or ())
            for m in members:
                member_to_roles.setdefault(m, set()).add(role)

        targets = set(GCP_TARGETS)
        out: list[DiscoveredAgent] = []
        for member, roles in sorted(member_to_roles.items()):
            armed: set[str] = set()
            granting: list[str] = []
            for role in sorted(roles):
                hit = role_to_perms.get(role, set()) & targets
                if hit:
                    armed |= hit
                    granting.append(role)
            if not armed:
                continue
            out.append(
                DiscoveredAgent(
                    agent_id=f"iam_principal:gcp:{member}",
                    agent_name=member.split(":", 1)[-1],
                    agent_type="iam_principal",
                    discovered_at=_now_iso(),
                    source_provider=SOURCE_PROVIDER,
                    endpoint=None,
                    metadata={
                        "cloud": "gcp",
                        "principal_id": member,
                        "principal_kind": _gcp_member_kind(member),
                        "armed_permissions": sorted(armed),
                        "granting_role_ids": sorted(granting),
                        "registered": False,
                        "tenant_id": tenant_id,
                        "scan_id": scan_id,
                        "evidence_kind": EVIDENCE_KIND,
                    },
                )
            )
        return tuple(out)


# --------------------------------------------------------------------------- #
# Azure provider
# --------------------------------------------------------------------------- #

def _azure_principal_kind(principal_type: str | None) -> str:
    pt = (principal_type or "").lower()
    if pt == "user":
        return "user"
    if pt == "serviceprincipal":
        return "service_principal"
    if pt == "group":
        return "group"
    return "user"


def _azure_subscription(resolver: CloudCredentialResolver, tenant_id: str) -> str:
    cfg = resolver._config.get(tenant_id, {}).get("azure", {})
    sub = cfg.get("subscription_id")
    if not sub:
        raise ValueError(
            f"no azure.subscription_id configured for tenant_id={tenant_id!r}"
        )
    return sub


def _azure_match(actions: Iterable[str], targets: Iterable[str]) -> set[str]:
    """Return the subset of ``targets`` matched by ``actions`` via fnmatch."""
    hits: set[str] = set()
    for tgt in targets:
        for act in actions:
            if fnmatch.fnmatchcase(tgt, act) or fnmatch.fnmatchcase(act, tgt):
                hits.add(tgt)
                break
    return hits


class AzureIamCapabilityProvider:
    """Azure IAM capability provider.

    Enumerates role assignments at subscription scope, resolves each role
    definition, applies ``notActions``/``notDataActions`` subtraction, and
    fnmatch-globs against AZURE_TARGETS.
    """

    cloud = "azure"

    def __init__(
        self,
        resolver: CloudCredentialResolver,
        bucket: TokenBucket | None = None,
    ) -> None:
        self._resolver = resolver
        self._bucket = bucket or default_bucket("azure")

    def scan(self, tenant_id: str, scan_id: str) -> tuple[DiscoveredAgent, ...]:
        subscription = _azure_subscription(self._resolver, tenant_id)
        client = self._resolver.client(
            tenant_id, "azure", "authorization", subscription_id=subscription,
        )

        self._bucket.acquire()
        assignments = list(
            client.role_assignments.list_for_subscription(filter="atScope()")
        )

        # Resolve unique role-definition ids once.
        role_def_cache: dict[str, set[str]] = {}

        def _effective(role_def_id: str) -> set[str]:
            if role_def_id in role_def_cache:
                return role_def_cache[role_def_id]
            self._bucket.acquire()
            rd = client.role_definitions.get_by_id(role_def_id)
            perms = getattr(rd, "permissions", None) or []
            actions: set[str] = set()
            not_actions: set[str] = set()
            for p in perms:
                actions |= set(getattr(p, "actions", ()) or ())
                actions |= set(getattr(p, "data_actions", ()) or ())
                not_actions |= set(getattr(p, "not_actions", ()) or ())
                not_actions |= set(getattr(p, "not_data_actions", ()) or ())

            target_set = set(AZURE_TARGETS)
            matched = _azure_match(actions, target_set)
            subtracted = _azure_match(not_actions, matched)
            effective = matched - subtracted
            role_def_cache[role_def_id] = effective
            return effective

        out: list[DiscoveredAgent] = []
        for a in assignments:
            principal_id = getattr(a, "principal_id", None)
            role_def_id = getattr(a, "role_definition_id", None)
            principal_type = getattr(a, "principal_type", None)
            if not principal_id or not role_def_id:
                continue
            armed = _effective(role_def_id)
            if not armed:
                continue
            out.append(
                DiscoveredAgent(
                    agent_id=f"iam_principal:azure:{principal_id}",
                    agent_name=principal_id,
                    agent_type="iam_principal",
                    discovered_at=_now_iso(),
                    source_provider=SOURCE_PROVIDER,
                    endpoint=None,
                    metadata={
                        "cloud": "azure",
                        "principal_id": principal_id,
                        "principal_kind": _azure_principal_kind(principal_type),
                        "armed_permissions": sorted(armed),
                        "granting_role_ids": [role_def_id],
                        "registered": False,
                        "tenant_id": tenant_id,
                        "scan_id": scan_id,
                        "evidence_kind": EVIDENCE_KIND,
                    },
                )
            )
        return tuple(out)


# --------------------------------------------------------------------------- #
# Orchestrator
# --------------------------------------------------------------------------- #

ProviderUnion = (
    "AwsIamCapabilityProvider | GcpIamCapabilityProvider | AzureIamCapabilityProvider"
)


@dataclass
class IamCapabilityOrchestrator:
    """Composes providers, cross-references AgentRegistry, persists output."""

    providers: tuple[Any, ...]
    registry: AgentRegistry
    bridge: _BridgePublisher
    state_root: Path

    def run(self, tenant_id: str, scan_id: str) -> tuple[DiscoveredAgent, ...]:
        registered = {ra.agent_id for ra in self.registry.list_registered(tenant_id)}

        unregistered: list[DiscoveredAgent] = []
        per_cloud: dict[str, list[DiscoveredAgent]] = {}

        for provider in self.providers:
            cloud = provider.cloud
            agents = provider.scan(tenant_id, scan_id)
            kept: list[DiscoveredAgent] = []
            for a in agents:
                if a.agent_id in registered:
                    continue
                kept.append(a)
                self.bridge.publish(a)
            unregistered.extend(kept)
            per_cloud[cloud] = kept

        for cloud, agents in per_cloud.items():
            self._persist(tenant_id, cloud, agents)

        return tuple(unregistered)

    def _persist(
        self,
        tenant_id: str,
        cloud: str,
        agents: list[DiscoveredAgent],
    ) -> None:
        target_dir = (
            Path(self.state_root)
            / tenant_id
            / "discovery"
            / "iam_capability"
            / cloud
        )
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / "inventory.json"
        payload = {
            "tenant_id": tenant_id,
            "cloud": cloud,
            "generated_at": _now_iso(),
            "agents": [a.to_dict() for a in agents],
        }
        # Atomic write: tmp + rename (mirror 3210).
        fd, tmp_path = tempfile.mkstemp(
            prefix="inv_", suffix=".json", dir=str(target_dir),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, sort_keys=True)
            os.replace(tmp_path, target)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
