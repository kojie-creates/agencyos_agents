"""
Container image scanner — hybrid syft-default + in-house OCI tarball walker
fallback (WQ-UNI-3211).

Adapter selection:
  - SyftAdapter (default) — subprocess `syft <ref> -o json`, parse JSON
  - OciTarballWalker (fallback) — read OCI tarball, walk layers for
    *.dist-info/METADATA, package.json, go.mod inside each layer tarball

Selection rules:
  1. If env OBEXGATE_CONTAINER_SCANNER == "oci_walker", use walker
  2. Else if syft is on PATH, use SyftAdapter
  3. Else fall back to OciTarballWalker

Both implement the same `extract(scope) -> tuple[PackageRecord, ...]`
contract.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Iterable, Protocol

from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.scanners.signatures import (
    Signature,
    make_image_host_id,
    match,
)


# ---------------------------------------------------------------------------
# Public dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PackageRecord:
    """Canonical package record returned by both adapters."""
    ecosystem: str
    package_name: str
    installed_version: str | None
    layer_digest: str | None


@dataclass(frozen=True)
class ContainerScanInput:
    """Scope passed to ContainerImageScanner.scan().

    Either ``image_ref`` (delegated to syft) or ``oci_tarball`` (walked
    in-house) must be provided. ``image_digest`` carries through to
    output records; if omitted, a synthetic digest derived from the
    input is used.
    """
    image_ref: str | None = None
    oci_tarball: str | None = None
    image_digest: str | None = None


@dataclass(frozen=True)
class ContainerImageObservation:
    """Evidence of an LLM-SDK package inside a container image."""
    host_id: str
    image_ref: str
    image_digest: str
    layer_digest: str | None
    ecosystem: str
    package_name: str
    installed_version: str | None
    matched_signature: str
    adapter: str       # "syft" | "oci_walker"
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


# ---------------------------------------------------------------------------
# Adapter protocol
# ---------------------------------------------------------------------------

class ContainerAdapter(Protocol):
    name: str

    def extract(self, scope: ContainerScanInput) -> tuple[PackageRecord, ...]:
        ...


# ---------------------------------------------------------------------------
# Syft adapter (subprocess delegate)
# ---------------------------------------------------------------------------

_SYFT_TYPE_TO_ECOSYSTEM = {
    "python": "python",
    "npm": "javascript",
    "go-module": "go",
    "rust-crate": "rust",
}


def parse_syft_json(payload: str) -> tuple[PackageRecord, ...]:
    """Parse a syft JSON output blob into PackageRecord tuples.

    Tested directly without invoking syft.
    """
    data = json.loads(payload)
    records: list[PackageRecord] = []
    for artifact in data.get("artifacts") or []:
        kind = artifact.get("type")
        ecosystem = _SYFT_TYPE_TO_ECOSYSTEM.get(kind)
        if ecosystem is None:
            continue
        name = artifact.get("name")
        if not name:
            continue
        version = artifact.get("version")
        layer_digest = None
        locations = artifact.get("locations") or []
        if locations and isinstance(locations[0], dict):
            layer_digest = locations[0].get("layerID") or locations[0].get("layer_digest")
        records.append(
            PackageRecord(
                ecosystem=ecosystem,
                package_name=name,
                installed_version=version,
                layer_digest=layer_digest,
            )
        )
    return tuple(records)


class SyftAdapter:
    """Default adapter — delegates to `syft` via subprocess."""

    name = "syft"

    def __init__(self, syft_binary: str = "syft") -> None:
        self._binary = syft_binary

    def extract(self, scope: ContainerScanInput) -> tuple[PackageRecord, ...]:
        target = scope.image_ref or scope.oci_tarball
        if target is None:
            raise ValueError("SyftAdapter requires image_ref or oci_tarball")
        payload = self._run_syft(target)
        return parse_syft_json(payload)

    def _run_syft(self, target: str) -> str:  # pragma: no cover - subprocess spawn boundary
        result = subprocess.run(
            [self._binary, target, "-o", "json"],
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
        return result.stdout


# ---------------------------------------------------------------------------
# OCI tarball walker (in-house fallback)
# ---------------------------------------------------------------------------

_METADATA_NAME_RE = re.compile(r"^Name:\s*(.+)$", re.MULTILINE)
_METADATA_VERSION_RE = re.compile(r"^Version:\s*(.+)$", re.MULTILINE)
_GO_REQUIRE_LINE_RE = re.compile(r"^\s*([\w./\-]+)\s+(v[\w.\-+]+)")


def _walk_layer(layer_bytes: bytes, layer_digest: str | None) -> Iterable[PackageRecord]:
    try:
        layer = tarfile.open(fileobj=BytesIO(layer_bytes), mode="r:*")
    except tarfile.TarError:
        return
    for member in layer.getmembers():
        if not member.isfile():
            continue
        name = member.name
        try:
            payload = layer.extractfile(member)
            if payload is None:
                continue
            content = payload.read().decode("utf-8", errors="replace")
        except (KeyError, OSError):
            continue
        if name.endswith(".dist-info/METADATA") or name.endswith(".egg-info/PKG-INFO"):
            n = _METADATA_NAME_RE.search(content)
            v = _METADATA_VERSION_RE.search(content)
            if n:
                yield PackageRecord(
                    ecosystem="python",
                    package_name=n.group(1).strip(),
                    installed_version=v.group(1).strip() if v else None,
                    layer_digest=layer_digest,
                )
        elif name.endswith("/package.json") or name == "package.json":
            try:
                pkg = json.loads(content)
            except json.JSONDecodeError:
                continue
            pkg_name = pkg.get("name")
            if pkg_name:
                yield PackageRecord(
                    ecosystem="javascript",
                    package_name=pkg_name,
                    installed_version=pkg.get("version"),
                    layer_digest=layer_digest,
                )
        elif name.endswith("/go.mod") or name == "go.mod":
            for raw_line in content.splitlines():
                line = raw_line.strip()
                if line.startswith("module") or line.startswith("//") or not line:
                    continue
                if line.startswith("require"):
                    line = line[len("require"):].strip()
                    if line.startswith("(") or not line:
                        continue
                m = _GO_REQUIRE_LINE_RE.match(line)
                if m:
                    yield PackageRecord(
                        ecosystem="go",
                        package_name=m.group(1),
                        installed_version=m.group(2),
                        layer_digest=layer_digest,
                    )


class OciTarballWalker:
    """In-house OCI tarball walker — air-gapped fallback for SyftAdapter."""

    name = "oci_walker"

    def extract(self, scope: ContainerScanInput) -> tuple[PackageRecord, ...]:
        if scope.oci_tarball is None:
            raise ValueError("OciTarballWalker requires oci_tarball")
        records: list[PackageRecord] = []
        with tarfile.open(scope.oci_tarball, mode="r:*") as outer:
            manifest_member = None
            for member in outer.getmembers():
                if member.name == "manifest.json":
                    manifest_member = member
                    break
            if manifest_member is None:
                return ()
            payload = outer.extractfile(manifest_member)
            if payload is None:
                return ()
            manifest = json.loads(payload.read().decode("utf-8"))
            layer_paths: list[str] = []
            for entry in manifest:
                for layer in entry.get("Layers", []) or []:
                    layer_paths.append(layer)
            for layer_path in layer_paths:
                try:
                    layer_member = outer.getmember(layer_path)
                except KeyError:
                    continue
                fp = outer.extractfile(layer_member)
                if fp is None:
                    continue
                layer_bytes = fp.read()
                records.extend(_walk_layer(layer_bytes, layer_path))
        return tuple(records)


# ---------------------------------------------------------------------------
# Adapter selection
# ---------------------------------------------------------------------------

def select_adapter(env: dict[str, str] | None = None) -> ContainerAdapter:
    """Return an adapter instance based on env + binary availability."""
    env = env if env is not None else os.environ
    explicit = (env.get("OBEXGATE_CONTAINER_SCANNER") or "").strip().lower()
    if explicit == "oci_walker":
        return OciTarballWalker()
    if explicit == "syft":
        return SyftAdapter()
    if shutil.which("syft"):
        return SyftAdapter()
    return OciTarballWalker()


# ---------------------------------------------------------------------------
# Scanner provider
# ---------------------------------------------------------------------------

class ContainerImageScanner(ScannerProvider):
    """Hybrid container image scanner."""

    def __init__(
        self,
        scope: ContainerScanInput,
        adapter: ContainerAdapter | None = None,
    ) -> None:
        self._scope = scope
        self._adapter = adapter or select_adapter()

    @property
    def provider_name(self) -> str:
        return "container_image"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        now = datetime.now(timezone.utc).isoformat()
        digest = self._scope.image_digest or self._derive_digest()
        host_id = make_image_host_id(digest)
        records = self._adapter.extract(self._scope)
        results: list[DiscoveredAgent] = []
        for record in records:
            sig: Signature | None = match(record.ecosystem, record.package_name)
            if sig is None:
                continue
            obs = ContainerImageObservation(
                host_id=host_id,
                image_ref=self._scope.image_ref or self._scope.oci_tarball or "",
                image_digest=digest,
                layer_digest=record.layer_digest,
                ecosystem=record.ecosystem,
                package_name=record.package_name,
                installed_version=record.installed_version,
                matched_signature=sig.canonical_name,
                adapter=self._adapter.name,
                first_seen=now,
            )
            agent_id = f"image://{digest}/{record.ecosystem}/{sig.canonical_name}"
            results.append(
                DiscoveredAgent(
                    agent_id=agent_id,
                    agent_name=f"{sig.canonical_name} ({record.ecosystem})",
                    agent_type="container_image_dependency",
                    discovered_at=now,
                    source_provider=self.provider_name,
                    source_label="live_local",
                    endpoint=None,
                    metadata={
                        "host_id": host_id,
                        "ecosystem": record.ecosystem,
                        "matched_signature": sig.canonical_name,
                        "provider": sig.provider,
                        "sdk_kind": sig.sdk_kind,
                        "adapter": self._adapter.name,
                        "observation": obs.to_dict(),
                    },
                )
            )
        return results

    def _derive_digest(self) -> str:
        import hashlib
        seed = (self._scope.image_ref or self._scope.oci_tarball or "unknown").encode("utf-8")
        return "sha256:" + hashlib.sha256(seed).hexdigest()


__all__ = [
    "ContainerImageScanner",
    "ContainerScanInput",
    "ContainerImageObservation",
    "PackageRecord",
    "SyftAdapter",
    "OciTarballWalker",
    "parse_syft_json",
    "select_adapter",
]
