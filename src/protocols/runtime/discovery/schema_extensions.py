"""
Shadow AI Agent Discovery — schema extensions (WQ-UNI-3209).

Adds host-process / API-key observation evidence subtypes and the
ReconciliationDiff dataclass produced by `runtime.discovery.reconciliation.Reconciler`.

Admissibility rules mirror runtime/discovery/schema.py:
  1. All dataclasses are frozen — no mutation after construction.
  2. All timestamps are ISO8601 UTC strings.
  3. Raw secrets / argv values MUST NEVER be stored — hash only.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.protocols.runtime.discovery.schema import DiscoveredAgent


@dataclass(frozen=True)
class CloudWorkloadObservation:
    """Evidence of a cloud workload that may host a shadow AI agent (WQ-UNI-3210).

    Captures the *names* of provider-side environment variables observed on
    the workload but NEVER their values. Raw credentials, secret-manager
    references, or SDK access tokens MUST NEVER be persisted via this record.

    Fields:
        cloud           -- "aws" | "gcp" | "azure"
        surface         -- e.g. "lambda", "cloud_run", "azure_openai_account"
        resource_id     -- ARN / fully-qualified resource name / Azure resource ID
        region          -- cloud region; "global" for resources without one
        detected_sdks   -- canonical SDK provider names (e.g. "openai", "anthropic")
        env_var_names   -- env-var NAMES observed on the workload (no values)
        first_seen      -- ISO8601 UTC
        last_seen       -- ISO8601 UTC
    """
    cloud: str
    surface: str
    resource_id: str
    region: str
    detected_sdks: tuple[str, ...]
    env_var_names: tuple[str, ...]
    first_seen: str
    last_seen: str

    def to_dict(self) -> dict:
        return {
            "cloud": self.cloud,
            "surface": self.surface,
            "resource_id": self.resource_id,
            "region": self.region,
            "detected_sdks": list(self.detected_sdks),
            "env_var_names": list(self.env_var_names),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


@dataclass(frozen=True)
class HostProcessObservation:
    """Evidence of a process running an LLM SDK on a host.

    Raw argv is NEVER stored. ``argv_hash`` is the sha256 of the joined
    argv string and is the only egressable fingerprint.
    """
    host_id: str
    pid: int
    process_name: str
    argv_hash: str
    detected_sdks: tuple[str, ...]
    user: str
    first_seen: str
    last_seen: str

    def to_dict(self) -> dict:
        return {
            "host_id": self.host_id,
            "pid": self.pid,
            "process_name": self.process_name,
            "argv_hash": self.argv_hash,
            "detected_sdks": list(self.detected_sdks),
            "user": self.user,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


@dataclass(frozen=True)
class ApiKeyObservation:
    """Evidence of an LLM provider API key bound to a host environment.

    Raw key values are NEVER stored. ``key_hash_prefix`` is the first 8
    hex chars of sha256 of the key value, used only for dedup.
    """
    host_id: str
    env_var_name: str
    key_hash_prefix: str
    provider: str
    first_seen: str
    last_seen: str

    def to_dict(self) -> dict:
        return {
            "host_id": self.host_id,
            "env_var_name": self.env_var_name,
            "key_hash_prefix": self.key_hash_prefix,
            "provider": self.provider,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


@dataclass(frozen=True)
class SbomObservation:
    """Evidence of an LLM-SDK dependency declared in a manifest (WQ-UNI-3211).

    Mirrors ``runtime.discovery.scanners.sbom.SbomObservation`` and is exposed
    here for consumers that import only ``schema_extensions``. Frozen;
    ISO8601 ``first_seen``.
    """
    host_id: str            # "sbom:<hash>"
    manifest_path: str
    ecosystem: str
    package_name: str
    declared_version: str | None
    matched_signature: str
    first_seen: str

    def to_dict(self) -> dict:
        return {
            "host_id": self.host_id,
            "manifest_path": self.manifest_path,
            "ecosystem": self.ecosystem,
            "package_name": self.package_name,
            "declared_version": self.declared_version,
            "matched_signature": self.matched_signature,
            "first_seen": self.first_seen,
        }


@dataclass(frozen=True)
class ContainerImageObservation:
    """Evidence of an LLM-SDK package inside a container image (WQ-UNI-3211)."""
    host_id: str
    image_ref: str
    image_digest: str
    layer_digest: str | None
    ecosystem: str
    package_name: str
    installed_version: str | None
    matched_signature: str
    adapter: str   # "syft" | "oci_walker"
    first_seen: str

    def to_dict(self) -> dict:
        return {
            "host_id": self.host_id,
            "image_ref": self.image_ref,
            "image_digest": self.image_digest,
            "layer_digest": self.layer_digest,
            "ecosystem": self.ecosystem,
            "package_name": self.package_name,
            "installed_version": self.installed_version,
            "matched_signature": self.matched_signature,
            "adapter": self.adapter,
            "first_seen": self.first_seen,
        }


@dataclass(frozen=True)
class ReconciliationDiff:
    """Result of reconciling discovered agents against the witness registry.

    Partitions:
      unregistered — discovered ∧ ¬registered
      drifted      — discovered ∧ registered ∧ fingerprint mismatch
      clean        — discovered ∧ registered ∧ fingerprint matches
    """
    tenant_id: str
    scan_id: str
    timestamp: str
    unregistered: tuple[DiscoveredAgent, ...]
    drifted: tuple[DiscoveredAgent, ...]
    clean: tuple[DiscoveredAgent, ...]

    def to_dict(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "scan_id": self.scan_id,
            "timestamp": self.timestamp,
            "unregistered": [a.to_dict() for a in self.unregistered],
            "drifted": [a.to_dict() for a in self.drifted],
            "clean": [a.to_dict() for a in self.clean],
        }
