"""
Canonical signature registry for SBOM / container image LLM-SDK detection
(WQ-UNI-3211).

Loaded once at import from `signatures.json`. Frozen dataclasses; no
mutation. Aliases match case-insensitive with `_` / `-` / `.` normalised.

Public surface:
    Signature                 — frozen dataclass entry
    SIGNATURES                — tuple[Signature, ...] (all entries)
    REGISTRY_VERSION          — semver string from signatures.json
    registry_fingerprint()    — sha256 of canonicalised registry contents
    match(ecosystem, name)    — Signature | None alias-aware lookup
    make_sbom_host_id(path)   — "sbom:<sha16>" prefixed synthetic host_id
    make_image_host_id(digest)— "image:<digest>" prefixed synthetic host_id

Kojie IP only — no EVF / PRISM coupling.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

_REGISTRY_PATH = Path(__file__).with_name("signatures.json")


@dataclass(frozen=True)
class Signature:
    """Single LLM-SDK signature entry.

    ecosystem    — "python" | "javascript" | "go" | "rust"
    canonical_name — distribution name as it appears on the index
    aliases      — additional import / dist-name aliases
    provider     — "anthropic" | "openai" | "google" | ...
    sdk_kind     — "llm_client" | "agent_framework" | "model_runtime"
    min_version  — informational; matcher is name-based for MVP
    """
    ecosystem: str
    canonical_name: str
    aliases: tuple[str, ...]
    provider: str
    sdk_kind: str
    min_version: str | None


def _normalise(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-").strip()


def _load_registry() -> tuple[str, tuple[Signature, ...], str]:
    raw = _REGISTRY_PATH.read_bytes()
    data = json.loads(raw)
    version = data["registry_version"]
    sigs = tuple(
        Signature(
            ecosystem=entry["ecosystem"],
            canonical_name=entry["canonical_name"],
            aliases=tuple(entry.get("aliases", ())),
            provider=entry["provider"],
            sdk_kind=entry["sdk_kind"],
            min_version=entry.get("min_version"),
        )
        for entry in data["signatures"]
    )
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    fingerprint = hashlib.sha256(canonical).hexdigest()
    return version, sigs, fingerprint


REGISTRY_VERSION, SIGNATURES, _FINGERPRINT = _load_registry()


def registry_fingerprint() -> str:
    """sha256 of canonicalised registry contents (stable across loads)."""
    return _FINGERPRINT


def match(ecosystem: str, package_name: str) -> Signature | None:
    """Return matching Signature for (ecosystem, package_name), or None.

    Matching is case-insensitive and `_` / `-` / `.` normalised. Looks at
    canonical_name and aliases.
    """
    eco = ecosystem.lower()
    target = _normalise(package_name)
    for sig in SIGNATURES:
        if sig.ecosystem != eco:
            continue
        if _normalise(sig.canonical_name) == target:
            return sig
        for alias in sig.aliases:
            if _normalise(alias) == target:
                return sig
    return None


def make_sbom_host_id(scope_path: str | Path) -> str:
    """Return prefixed synthetic host_id for an SBOM scan scope.

    Format: ``sbom:<sha256(canonical_repo_path)[:16]>``.
    """
    canonical = str(Path(scope_path)).replace("\\", "/")
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return f"sbom:{digest}"


def make_image_host_id(image_digest: str) -> str:
    """Return prefixed synthetic host_id for a container image digest."""
    return f"image:{image_digest}"
