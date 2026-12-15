"""
Tenant-partitioned persistence for shadow-agent discovery (WQ-UNI-3209).

Storage layout:

    runtime_state/<tenant_id>/discovery/inventory.jsonl
    runtime_state/<tenant_id>/discovery/diff_<scan_id>.json
    runtime_state/<tenant_id>/discovery/latest.json   # pointer to last diff

Cross-tenant reads are rejected: callers MUST pass the tenant_id matching
the directory they want to access. Path traversal attempts (``..``, separators)
are rejected.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

from src.protocols.runtime.discovery.redaction import redact_mapping
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


_TENANT_PATTERN = re.compile(r"^[a-zA-Z0-9_\-.]+$")


class TenantIsolationError(RuntimeError):
    """Raised when a cross-tenant access is attempted."""


def _validate_tenant(tenant_id: str) -> None:
    if not tenant_id:
        raise TenantIsolationError("tenant_id is required")
    if not _TENANT_PATTERN.match(tenant_id):
        raise TenantIsolationError(
            f"tenant_id contains illegal characters: {tenant_id!r}"
        )


def tenant_dir(tenant_id: str, root: Path | None = None) -> Path:
    """Return the canonical discovery directory for a tenant.

    Created on first access. The base ``root`` defaults to ``runtime_state/``
    relative to current working directory; tests pass an explicit root.
    """
    _validate_tenant(tenant_id)
    base = (root or Path.cwd() / "runtime_state").resolve()
    target = (base / tenant_id / "discovery").resolve()
    # Ensure the resolved path stays under base (defence-in-depth against
    # symlink-style traversal, even though _validate_tenant already blocks ``..``).
    if base not in target.parents and target != base:  # pragma: no cover - defence in depth, _validate_tenant already rejects traversal tokens
        raise TenantIsolationError(
            f"resolved tenant dir escapes base: {target}"
        )
    target.mkdir(parents=True, exist_ok=True)
    return target


_LEGACY_SOURCE_DEFAULT = "host_process"
_VALID_SOURCES = {"host_process", "api_key", "sbom", "container_image", "cloud_workload"}


def _derive_source(agent: DiscoveredAgent) -> str:
    """Map a DiscoveredAgent to its inventory ``source`` field.

    Falls back to its ``source_provider`` value when it matches one of the
    canonical sources; otherwise defaults to ``host_process`` for legacy
    3209 records (back-compat per WQ-UNI-3211 design §9).
    """
    candidate = agent.source_provider
    if candidate in _VALID_SOURCES:
        return candidate
    return _LEGACY_SOURCE_DEFAULT


def write_inventory(
    tenant_id: str,
    agents: Iterable[DiscoveredAgent],
    root: Path | None = None,
) -> Path:
    """Append discovered agents to ``inventory.jsonl`` for the tenant.

    Each record carries a mandatory ``source`` field (WQ-UNI-3211).
    Returns the inventory file path.
    """
    target = tenant_dir(tenant_id, root=root)
    inventory_path = target / "inventory.jsonl"
    with open(inventory_path, "a", encoding="utf-8") as fh:
        for agent in agents:
            # Persistence redaction gate (WQ-UNI-3560, defence in depth):
            # protects agents written directly, bypassing ScannerEngine.
            payload = redact_mapping(agent.to_dict())
            payload["source"] = _derive_source(agent)
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return inventory_path


def read_inventory(
    tenant_id: str,
    root: Path | None = None,
) -> list[dict]:
    """Read ``inventory.jsonl`` for the tenant.

    Records missing the ``source`` field are treated as legacy 3209
    records and defaulted to ``host_process`` (no on-disk rewrite).
    """
    target = tenant_dir(tenant_id, root=root)
    inventory_path = target / "inventory.jsonl"
    if not inventory_path.exists():
        return []
    out: list[dict] = []
    with open(inventory_path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            record = json.loads(line)
            if "source" not in record:
                record["source"] = _LEGACY_SOURCE_DEFAULT
            out.append(record)
    return out


def write_diff(
    tenant_id: str,
    diff: ReconciliationDiff,
    root: Path | None = None,
) -> Path:
    """Persist a ReconciliationDiff for the tenant.

    Cross-tenant write attempts (``diff.tenant_id != tenant_id``) raise
    ``TenantIsolationError``.

    Returns the diff file path. Also writes ``latest.json`` pointer.
    """
    if diff.tenant_id != tenant_id:
        raise TenantIsolationError(
            f"diff.tenant_id {diff.tenant_id!r} does not match tenant_id {tenant_id!r}"
        )
    target = tenant_dir(tenant_id, root=root)
    diff_path = target / f"diff_{diff.scan_id}.json"
    payload = diff.to_dict()
    # Persistence redaction gate (WQ-UNI-3560, defence in depth): agent
    # payloads only -- tenant_id/scan_id/timestamp are identity fields.
    for partition in ("unregistered", "drifted", "clean"):
        payload[partition] = [redact_mapping(a) for a in payload[partition]]
    with open(diff_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    latest_path = target / "latest.json"
    with open(latest_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return diff_path


def read_latest_diff(
    tenant_id: str,
    root: Path | None = None,
) -> ReconciliationDiff | None:
    """Return the most-recently-written ReconciliationDiff for the tenant.

    Returns None if no diff has been written yet. Cross-tenant reads are
    impossible by construction — callers must pass the tenant_id of the
    directory they want to inspect.
    """
    target = tenant_dir(tenant_id, root=root)
    latest_path = target / "latest.json"
    if not latest_path.exists():
        return None
    with open(latest_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("tenant_id") != tenant_id:
        raise TenantIsolationError(
            f"persisted diff tenant_id {data.get('tenant_id')!r} does not match {tenant_id!r}"
        )
    return _diff_from_dict(data)


def _diff_from_dict(data: dict) -> ReconciliationDiff:
    def _agents(key: str) -> tuple[DiscoveredAgent, ...]:
        return tuple(_agent_from_dict(a) for a in data.get(key, []))

    return ReconciliationDiff(
        tenant_id=data["tenant_id"],
        scan_id=data["scan_id"],
        timestamp=data["timestamp"],
        unregistered=_agents("unregistered"),
        drifted=_agents("drifted"),
        clean=_agents("clean"),
    )


def _agent_from_dict(data: dict) -> DiscoveredAgent:
    return DiscoveredAgent(
        agent_id=data["agent_id"],
        agent_name=data["agent_name"],
        agent_type=data["agent_type"],
        discovered_at=data["discovered_at"],
        source_provider=data["source_provider"],
        endpoint=data.get("endpoint"),
        metadata=data.get("metadata", {}),
    )
