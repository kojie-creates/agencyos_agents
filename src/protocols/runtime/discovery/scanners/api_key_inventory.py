"""
ApiKeyInventoryScanner (WQ-UNI-3209).

Inspects the process environment for known LLM provider API key env-vars
and emits DiscoveredAgent records.

Strict guarantees:
  - Raw key VALUES are never logged, never returned, and never persisted.
    Only an 8-char sha256 hex prefix is exposed for dedup.
  - Only env-var NAMES from a fixed allowlist are inspected.
  - Read-only: os.environ is never mutated.
"""

from __future__ import annotations

import hashlib
import os
import socket
from datetime import datetime, timezone

from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import ApiKeyObservation


# Env-var name → provider canonical name. Substring suffix matches handled
# in scan() via the explicit prefix lists.
_KEY_VARS: tuple[tuple[str, str], ...] = (
    ("OPENAI_API_KEY", "openai"),
    ("ANTHROPIC_API_KEY", "anthropic"),
    ("GOOGLE_API_KEY", "google"),
    ("GOOGLE_GENERATIVE_AI_API_KEY", "google"),
    ("COHERE_API_KEY", "cohere"),
    ("MISTRAL_API_KEY", "mistral"),
)

# Prefix-based providers (e.g. AZURE_OPENAI_*, AWS_BEDROCK_*).
_KEY_PREFIXES: tuple[tuple[str, str], ...] = (
    ("AZURE_OPENAI_", "azure_openai"),
    ("AWS_BEDROCK_", "aws_bedrock"),
)


def _hash_prefix(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:8]


def _resolve_provider(env_var_name: str) -> str | None:
    for name, provider in _KEY_VARS:
        if env_var_name == name:
            return provider
    for prefix, provider in _KEY_PREFIXES:
        if env_var_name.startswith(prefix):
            return provider
    return None


class ApiKeyInventoryScanner(ScannerProvider):
    """Scanner provider that discovers shadow agents via env-bound API keys."""

    def __init__(
        self,
        host_id: str | None = None,
        environ: dict[str, str] | None = None,
    ) -> None:
        self._host_id = host_id or socket.gethostname()
        # Tests inject; production reads live os.environ at scan time.
        self._environ_override = environ

    @property
    def provider_name(self) -> str:
        return "api_key_inventory"

    def _environ(self) -> dict[str, str]:
        if self._environ_override is not None:
            return dict(self._environ_override)
        return dict(os.environ)

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        now = datetime.now(timezone.utc).isoformat()
        results: list[DiscoveredAgent] = []
        env = self._environ()

        # Build the full set of (name, provider) pairs to consider.
        candidates: list[tuple[str, str]] = []
        for name, provider in _KEY_VARS:
            if name in env:
                candidates.append((name, provider))
        for env_name in env:
            provider = _resolve_provider(env_name)
            if provider is None:
                continue
            # Skip exact-match duplicates already added above.
            if any(env_name == n for n, _ in candidates):
                continue
            candidates.append((env_name, provider))

        for env_var_name, provider in candidates:
            value = env.get(env_var_name, "")
            if not value:
                continue
            key_hash_prefix = _hash_prefix(value)

            observation = ApiKeyObservation(
                host_id=self._host_id,
                env_var_name=env_var_name,
                key_hash_prefix=key_hash_prefix,
                provider=provider,
                first_seen=now,
                last_seen=now,
            )

            agent_id = (
                f"api_key_inventory://{self._host_id}/{provider}/{key_hash_prefix}"
            )
            results.append(
                DiscoveredAgent(
                    agent_id=agent_id,
                    agent_name=f"{provider} key on {self._host_id}",
                    agent_type="api_key_inventory",
                    discovered_at=now,
                    source_provider=self.provider_name,
                    source_label="live_local",
                    endpoint=None,
                    metadata={
                        "host_id": self._host_id,
                        "provider": provider,
                        "env_var_name": env_var_name,
                        "key_hash_prefix": key_hash_prefix,
                        "observation": observation.to_dict(),
                    },
                )
            )

        return results
