"""
SBOM scanner — walks a repository scope for known lockfiles / manifests
and emits DiscoveredAgent records for top-level dependencies that match
the canonical signature registry (WQ-UNI-3211).

Supports (MVP):
    Python      requirements.txt, requirements*.lock, Pipfile.lock,
                pyproject.toml (PEP 621 + Poetry)
    JavaScript  package.json, package-lock.json, yarn.lock,
                pnpm-lock.yaml
    Go          go.mod
    Rust        Cargo.toml

Skips: node_modules/, .venv/, vendor/, target/.

Non-LLM deps are silently dropped.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.scanners.signatures import (
    SIGNATURES,
    Signature,
    make_sbom_host_id,
    match,
)


_SKIP_DIRS = {"node_modules", ".venv", "vendor", "target", ".git"}

_REQ_LINE_RE = re.compile(
    r"^\s*([A-Za-z0-9_.\-]+)\s*(==|>=|~=|<=|<|>|@)?\s*([^\s;#]+)?",
)
_GO_REQUIRE_RE = re.compile(r"^require\s+([\w./\-]+)\s+(v[\w.\-+]+)")
_YARN_HEADER_RE = re.compile(r'^"?(@?[^"@\s][^"@]*)@')


@dataclass(frozen=True)
class SbomObservation:
    """Evidence of an LLM-SDK dependency declared in a manifest."""
    host_id: str            # "sbom:<hash>"
    manifest_path: str      # repo-relative
    ecosystem: str
    package_name: str
    declared_version: str | None
    matched_signature: str  # canonical_name
    first_seen: str         # ISO8601 UTC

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


# ---------------------------------------------------------------------------
# Per-format parsers — each returns iterable of (ecosystem, name, version|None)
# ---------------------------------------------------------------------------

def _parse_requirements(text: str) -> list[tuple[str, str, str | None]]:
    out: list[tuple[str, str, str | None]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-") or line.startswith("--"):
            continue
        m = _REQ_LINE_RE.match(line)
        if not m:
            continue
        name = m.group(1)
        version = m.group(3)
        out.append(("python", name, version))
    return out


def _parse_pipfile_lock(text: str) -> list[tuple[str, str, str | None]]:
    data = json.loads(text)
    out: list[tuple[str, str, str | None]] = []
    for section in ("default", "develop"):
        for name, meta in (data.get(section) or {}).items():
            version = None
            if isinstance(meta, dict):
                ver = meta.get("version")
                if isinstance(ver, str):
                    version = ver.lstrip("=")
            out.append(("python", name, version))
    return out


def _parse_pyproject(text: str) -> list[tuple[str, str, str | None]]:
    data = tomllib.loads(text)
    out: list[tuple[str, str, str | None]] = []
    # PEP 621
    project = data.get("project") or {}
    for dep in project.get("dependencies", []) or []:
        m = _REQ_LINE_RE.match(dep.strip())
        if m:
            out.append(("python", m.group(1), m.group(3)))
    # Poetry
    tool = (data.get("tool") or {}).get("poetry") or {}
    for name, spec in (tool.get("dependencies") or {}).items():
        if name == "python":
            continue
        version = spec if isinstance(spec, str) else (
            spec.get("version") if isinstance(spec, dict) else None
        )
        out.append(("python", name, version))
    return out


def _parse_package_json(text: str) -> list[tuple[str, str, str | None]]:
    data = json.loads(text)
    out: list[tuple[str, str, str | None]] = []
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        for name, version in (data.get(key) or {}).items():
            out.append(("javascript", name, version))
    return out


def _parse_package_lock(text: str) -> list[tuple[str, str, str | None]]:
    data = json.loads(text)
    out: list[tuple[str, str, str | None]] = []
    packages = data.get("packages") or {}
    for key, meta in packages.items():
        if not key or key == "":
            continue
        # node_modules/foo or node_modules/@scope/foo
        name = key.split("node_modules/", 1)[-1]
        version = meta.get("version") if isinstance(meta, dict) else None
        out.append(("javascript", name, version))
    return out


def _parse_yarn_lock(text: str) -> list[tuple[str, str, str | None]]:
    out: list[tuple[str, str, str | None]] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.startswith(" ") or line.startswith("#"):
            continue
        # Strip trailing colon
        if line.endswith(":"):
            line = line[:-1]
        # Multi-spec lines split on commas: "a@1, a@2"
        for spec in line.split(","):
            spec = spec.strip().strip('"')
            m = _YARN_HEADER_RE.match('"' + spec + '"')
            if not m:
                continue
            name = m.group(1)
            if name in seen:
                continue
            seen.add(name)
            out.append(("javascript", name, None))
    return out


def _parse_pnpm_lock(text: str) -> list[tuple[str, str, str | None]]:
    out: list[tuple[str, str, str | None]] = []
    in_packages = False
    for raw in text.splitlines():
        if raw.startswith("packages:"):
            in_packages = True
            continue
        if not in_packages:
            continue
        if raw and not raw.startswith(" ") and not raw.startswith("\t"):
            in_packages = False
            continue
        stripped = raw.strip()
        if not stripped.startswith("/"):
            continue
        # /pkg@1.2.3:  or /@scope/pkg@1.2.3:
        body = stripped.lstrip("/")
        if body.endswith(":"):
            body = body[:-1]
        # Find last @ for version separator
        at_idx = body.rfind("@")
        if at_idx <= 0:
            continue
        name = body[:at_idx]
        version = body[at_idx + 1:] or None
        out.append(("javascript", name, version))
    return out


def _parse_go_mod(text: str) -> list[tuple[str, str, str | None]]:
    out: list[tuple[str, str, str | None]] = []
    in_block = False
    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("require ("):
            in_block = True
            continue
        if in_block:
            if stripped == ")":
                in_block = False
                continue
            if not stripped or stripped.startswith("//"):
                continue
            parts = stripped.split()
            if len(parts) >= 2:
                out.append(("go", parts[0], parts[1]))
            continue
        m = _GO_REQUIRE_RE.match(stripped)
        if m:
            out.append(("go", m.group(1), m.group(2)))
    return out


def _parse_cargo_toml(text: str) -> list[tuple[str, str, str | None]]:
    data = tomllib.loads(text)
    out: list[tuple[str, str, str | None]] = []
    for section in ("dependencies", "dev-dependencies"):
        for name, spec in (data.get(section) or {}).items():
            version = spec if isinstance(spec, str) else (
                spec.get("version") if isinstance(spec, dict) else None
            )
            out.append(("rust", name, version))
    return out


_PARSERS: dict[str, callable] = {
    "requirements.txt": _parse_requirements,
    "Pipfile.lock": _parse_pipfile_lock,
    "pyproject.toml": _parse_pyproject,
    "package.json": _parse_package_json,
    "package-lock.json": _parse_package_lock,
    "yarn.lock": _parse_yarn_lock,
    "pnpm-lock.yaml": _parse_pnpm_lock,
    "go.mod": _parse_go_mod,
    "Cargo.toml": _parse_cargo_toml,
}


def _select_parser(filename: str):
    if filename in _PARSERS:
        return _PARSERS[filename]
    if filename.startswith("requirements") and filename.endswith((".txt", ".lock")):
        return _parse_requirements
    return None


def _iter_manifests(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        if _select_parser(path.name) is not None:
            yield path


# ---------------------------------------------------------------------------
# Scanner provider
# ---------------------------------------------------------------------------

class SbomScanner(ScannerProvider):
    """Walks a repository scope for lockfiles and emits LLM-SDK matches."""

    def __init__(self, scope: str | Path) -> None:
        self._scope = Path(scope)

    @property
    def provider_name(self) -> str:
        return "sbom"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        now = datetime.now(timezone.utc).isoformat()
        host_id = make_sbom_host_id(self._scope)
        results: list[DiscoveredAgent] = []
        for manifest in _iter_manifests(self._scope):
            parser = _select_parser(manifest.name)
            text = manifest.read_text(encoding="utf-8", errors="replace")
            try:
                deps = parser(text)
            except Exception:  # malformed manifest — skip silently
                continue
            try:
                rel = str(manifest.relative_to(self._scope)).replace("\\", "/")
            except ValueError:
                rel = manifest.name
            for ecosystem, name, version in deps:
                sig: Signature | None = match(ecosystem, name)
                if sig is None:
                    continue
                obs = SbomObservation(
                    host_id=host_id,
                    manifest_path=rel,
                    ecosystem=ecosystem,
                    package_name=name,
                    declared_version=version,
                    matched_signature=sig.canonical_name,
                    first_seen=now,
                )
                agent_id = f"sbom://{host_id}/{ecosystem}/{sig.canonical_name}"
                results.append(
                    DiscoveredAgent(
                        agent_id=agent_id,
                        agent_name=f"{sig.canonical_name} ({ecosystem})",
                        agent_type="sbom_dependency",
                        discovered_at=now,
                        source_provider=self.provider_name,
                        source_label="live_local",
                        endpoint=None,
                        metadata={
                            "host_id": host_id,
                            "ecosystem": ecosystem,
                            "matched_signature": sig.canonical_name,
                            "provider": sig.provider,
                            "sdk_kind": sig.sdk_kind,
                            "observation": obs.to_dict(),
                        },
                    )
                )
        return results


__all__ = ["SbomScanner", "SbomObservation"]
